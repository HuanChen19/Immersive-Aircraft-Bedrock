# -*- coding: utf-8 -*-
"""Ore UI 展开收起的尺寸动画控制器 (ore-ui-preferences skill 的 OreExpandableControls), 设置页的数据表分组使用."""
import math
from functools import partial
from ..QuModLibs.Client import *
from ..Config import Expandable as Config


class OreExpansionController(object):
    """使用原生 size / alpha 动画, 让高度参与栈布局并隔离过期回调."""

    def __init__(self, screen):
        self.screen = screen
        self.is_destroying = False
        self.paths = {}
        self.dropdown_paths = []
        self.header_paths = []
        self.animation_namespaces = {}
        self.next_namespace_index = 0
        self.animation_versions = {}
        self.opacity_states = {}
        self.control_animations = set()

    def Register(self, path, mode="options"):
        """options 使用弹性高度, dropdown / header 使用高度与透明度同步变化."""
        if self.is_destroying or mode not in ("options", "dropdown", "header"):
            raise ValueError("Invalid expandable mode or destroyed controller")
        if path in self.paths or self.screen.GetBaseUIControl(path) is None:
            raise ValueError("Expandable path is duplicate or missing: " + path)
        self.paths[path] = mode
        if mode == "dropdown":
            self.dropdown_paths.append(path)
        elif mode == "header":
            self.header_paths.append(path)

    def RemoveControlAnimation(self, path, control, propertyName):
        animKey = (path, propertyName)
        if animKey in self.control_animations:
            control.RemoveAnimation(propertyName)
            self.control_animations.discard(animKey)

    def Unregister(self, path):
        """移除动画和定义, 递增版本使未完成的旧回调失效."""
        if path in self.paths:
            self.animation_versions[path] = self.animation_versions.get(path, 0) + 1
            control = self.screen.GetBaseUIControl(path)
            if control is not None:
                for propertyName in ("size", "alpha"):
                    self.RemoveControlAnimation(path, control, propertyName)
            namespace = self.animation_namespaces.pop(path, None)
            if namespace is not None:
                for name in Config.ANIMATION_NAMES:
                    clientApi.UnregisterUIAnimation(namespace, name)
            self.opacity_states.pop(path, None)
            for paths in (self.dropdown_paths, self.header_paths):
                if path in paths:
                    paths.remove(path)
            del self.paths[path]

    def Destroy(self):
        self.is_destroying = True
        for path in list(self.paths):
            self.Unregister(path)
        self.control_animations.clear()
        self.animation_versions.clear()
        self.screen = None

    def PlaySize(self, path, target, animate=True):
        """下拉框与滑条共用尺寸动画, 打断时从当前高度继续并隔离旧回调."""
        if path not in self.paths or self.is_destroying:
            raise ValueError("Expandable control is not registered: " + path)
        valid = isinstance(target, (int, long, float)) and not isinstance(target, bool)
        if not valid or math.isnan(target) or math.isinf(target) or target < 0.0:
            raise ValueError("Expandable height must be finite and non-negative")
        target = float(target)
        control = self.screen.GetBaseUIControl(path)
        if control is None:
            return
        current = max(0.0, control.GetSize()[1])
        isDropdown = path in self.dropdown_paths
        isHeader = path in self.header_paths
        fades = isDropdown or isHeader
        currentAlpha = 1.0 if current > 0.0 else 0.0
        opacityState = self.opacity_states.get(path)
        if opacityState is not None:
            beginHeight, endHeight, beginAlpha, endAlpha = opacityState
            if endHeight != beginHeight:
                progress = max(0.0, min(1.0, (current - beginHeight) / (endHeight - beginHeight)))
                currentAlpha = beginAlpha + (endAlpha - beginAlpha) * progress
        version = self.animation_versions.get(path, 0) + 1
        self.animation_versions[path] = version
        self.RemoveControlAnimation(path, control, "size")
        if fades:
            self.RemoveControlAnimation(path, control, "alpha")
        if not animate or abs(current - target) <= 0.1:
            self.OnSizeAnimationEnd(path, target, version)
            return
        namespace, animations, properties, endName = self._BuildSizeAnimations(
            path, current, target, currentAlpha, fades)
        if isHeader:
            control.SetClipsChildren(True)
        control.SetVisible(True)
        registered = clientApi.RegisterUIAnimations(animations, True)
        added = [(path, propertyName) for propertyName, name in properties
                 if registered and control.SetAnimation(propertyName, namespace, name, False)]
        self.control_animations.update(added)
        callback = partial(self.OnSizeAnimationEnd, path, target, version)
        callbackSet = len(added) == len(properties) and control.SetAnimEndCallback(endName, callback)
        started = callbackSet and all([control.PlayAnimation(propertyName)
                                      for propertyName, name in properties])
        if not started:
            self.OnSizeAnimationEnd(path, target, version)

    def _BuildSizeAnimations(self, path, current, target, currentAlpha, fades):
        """按当前高度构造尺寸与透明度动画, 播放和结束回调仍由调用方处理."""
        namespace = self.animation_namespaces.get(path)
        if namespace is None:
            namespace = "%s_%x_%d" % (
                Config.ANIM_NAMESPACE,
                id(self), self.next_namespace_index)
            self.next_namespace_index += 1
            self.animation_namespaces[path] = namespace
        expanding = target > current
        animName = "expand" if expanding else "collapse"
        endName = animName
        first = dict(Config.SIZE_ANIMATIONS[
            "dropdown" if fades else animName])
        first.update({"anim_type": "size", "from": ["100%", "%spx" % current],
                      "to": ["100%", "%spx" % target]})
        animations = {"namespace": namespace, animName: first}
        properties = [("size", animName)]
        if fades:
            fade = dict(Config.SIZE_ANIMATIONS["dropdown"])
            fade.update({"anim_type": "alpha", "from": currentAlpha,
                         "to": 1.0 if target > 0.0 else 0.0})
            animations["fade"] = fade
            properties.append(("alpha", "fade"))
            self.opacity_states[path] = (current, target, fade["from"], fade["to"])
        elif expanding:
            overshoot = target + Config.OVERSHOOT
            first.update({"to": ["100%", "%spx" % overshoot], "next": "@%s.settle" % namespace})
            last = dict(Config.SETTLE_ANIMATION)
            last.update({"anim_type": "size", "from": ["100%", "%spx" % overshoot],
                         "to": ["100%", "%spx" % target]})
            animations["settle"] = last
            endName = "settle"
        return namespace, animations, properties, endName

    def OnSizeAnimationEnd(self, path, target, version):
        # 连续勾选时旧动画的回调不能覆盖新状态, 界面销毁后也不再访问控件.
        if not self.is_destroying and self.animation_versions.get(path) == version:
            control = self.screen.GetBaseUIControl(path)
            if control is not None:
                self.RemoveControlAnimation(path, control, "size")
                if path in self.dropdown_paths or path in self.header_paths:
                    self.RemoveControlAnimation(path, control, "alpha")
                    self.opacity_states.pop(path, None)
                    control.SetAlpha(1.0 if target > 0.0 else 0.0)
                control.SetFullSize("y", {
                    "followType": "none", "relativeValue": 0.0,
                    "absoluteValue": target,
                })
                if path in self.header_paths:
                    # 展开后解除父级裁剪, 避免按钮底线被裁掉半个像素.
                    control.SetClipsChildren(target <= 0.0)
                control.SetVisible(target > 0.0)
