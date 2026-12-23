# -*- coding: utf-8 -*-
"""画布的控件后端: 把 CanvasLogic.Canvas 记录的一组图元映射到 JSON UI 控件 (原型与组面板在 [Dependency]RP/ui/immersive_aircraft/flight_hud.json).

每组一个面板, 组内第 i 个图元固定用第 i 个槽位. 槽位第一次要用图片 (图集 hud/atlas 的实心矩形, 旋转的细线, 虚线, 缺字符号;
或仪表盘面贴图) 或标签时从原型克隆一个; 要分先后的组 (Config.ORDERED_GROUPS) 再设层级 i, 遮挡同原作绘制顺序;
其余的组图片与标签各用各的槽位, 免得图元增减时同一槽位来回换原型.
槽位里没用的控件与多出来的槽位移到屏幕外, 不切显隐; 之后每帧只改变了的属性.
控件数决定引擎每帧的开销 (约 7.5 us / 个, 屏幕外的也算, 实测), 所以只按需克隆, 不预建. 图片与标签都不接收点击, 不挡触屏按钮.
"""
import time

from ..Config import Hud as Config
from . import CanvasLogic

_POS, _SIZE, _ANGLE, _RGB, _ALPHA, _CONTENT = range(6)
_PARK = Config.PARK_POS
_ATLAS = "textures/ui/immersive_aircraft/hud/atlas"
_created = [0]  # 这一帧新建了几个控件
_deadline = [0.0]  # 这一帧新建控件到这个时刻为止 (至少建一个)


class CanvasPanel(object):
    """界面上的一张画布 (flight_hud.json 的 canvas): 每帧往 groups 里记图元, 再 Apply 映射到控件."""

    def __init__(self, screen, path=Config.CANVAS_PATH):
        self.screen = screen
        self.path = path
        self.groups = dict((name, CanvasLogic.Canvas()) for name in Config.CANVAS_GROUPS)
        self.canvases = [(name, ControlCanvas(screen, path, name, text)) for name in Config.CANVAS_GROUPS
                         for text in ((None,) if name in Config.ORDERED_GROUPS else (False, True))]
        self.origins = {}  # 组名 -> 面板现在的平移 (Canvas.origin), 没平移过的不在里面

    def Clear(self):
        for group in self.groups.values():
            group.prims = []

    def Apply(self):
        """把记录的各组图元交给控件池 (没画的组为空, 隐藏), 再平移挪了的组. 克隆与设层级都不单独刷新界面, 有新控件时最后一起刷一次,
        标签要刷新过才显示文字 (实测)."""
        _created[0] = 0
        _deadline[0] = time.time() + Config.CREATE_SECONDS
        for name, canvas in self.canvases:
            canvas.Apply(self.groups[name].prims)
        for name, group in self.groups.items():
            if group.prims and group.origin != self.origins.get(name, (0, 0)):
                self.origins[name] = group.origin
                self.screen.GetBaseUIControl(self.path + "/" + name).SetPosition(group.origin)
        if _created[0]:
            self.screen.UpdateScreen(False)

    def Place(self, target, offset, opacity):
        """自定义控件: 把 target (Config.CANVAS_TARGETS) 的各组整体平移并设透明度, 图元仍按默认位置画."""
        for name in Config.CANVAS_TARGETS[target]:
            panel = self.screen.GetBaseUIControl(self.path + "/" + name)
            panel.SetPosition(offset)
            panel.SetAlpha(opacity)


def _Rgb(color):
    return ((color >> 16) & 0xFF) / 255.0, ((color >> 8) & 0xFF) / 255.0, (color & 0xFF) / 255.0


class ControlCanvas(object):
    """一组图元的控件池. text 为 None 时管整组并按槽位号设层级 (要分先后的组), 为真 / 假时只管组里的标签 / 图片."""

    def __init__(self, screen, root, group, text):
        self.screen = screen
        self.root = root
        self.path = root + "/" + group
        self.text = text
        self.slots = []  # 每个槽位: {原型名: [控件, 状态]}, "active": 正在用的原型名
        self.source = []  # 上一次交来的图元
        self.last = []  # 上一次各槽位显示的图元, 没建出控件的为 None

    def Apply(self, prims):
        """显示这一帧的图元 (列表之后不能再改); 这一帧建不出控件的图元记为 None, 下一帧再画."""
        last = self.last
        if prims == self.source and None not in last:
            return
        self.source = prims
        if self.text is not None:
            prims = [prim for prim in prims if (prim[0] == "text") == self.text]
        if len(prims) >= Config.GROUP_LAYER_STEP:  # 组内层级不能越过下一组
            prims = prims[:Config.GROUP_LAYER_STEP - 1]
        shown = prims
        count = len(last)
        for i, prim in enumerate(prims):
            if (i >= count or last[i] != prim) and not self._Set(i, prim):
                if shown is prims:
                    shown = list(prims)
                shown[i] = None
        for i in range(len(prims), count):
            slot = self.slots[i] if i < len(self.slots) else None
            if slot and slot["active"]:
                self._Park(*slot[slot["active"]])
                slot["active"] = None
        self.last = shown

    def _Control(self, i, proto):
        """第 i 个槽位的原型 proto 的控件 [控件, 状态], 没有就克隆; 这一帧的新建时间用完时返回 None."""
        while len(self.slots) <= i:
            self.slots.append({"active": None})
        slot = self.slots[i]
        entry = slot.get(proto)
        if entry is None:
            if _created[0] and time.time() >= _deadline[0]:
                if slot["active"]:  # 不留着上一帧的内容
                    self._Park(*slot[slot["active"]])
                    slot["active"] = None
                return None
            _created[0] += 1
            name = "%s%d" % (proto, i)
            self.screen.Clone(self.root + "/" + proto, self.path, name, False, False)
            control = self.screen.GetBaseUIControl(self.path + "/" + name)
            if self.text is None:
                control.SetLayer(i, False, False)
            entry = slot[proto] = [control.asLabel() if proto == Config.TEXT_PROTO else control.asImage(),
                                   [_PARK, None, 0.0, None, None, None]]
        active = slot["active"]
        if active != proto:
            if active is not None:
                self._Park(*slot[active])
            slot["active"] = proto
        return entry

    @staticmethod
    def _Park(control, state):
        if state[_POS] != _PARK:
            control.SetPosition(_PARK)
            state[_POS] = _PARK

    def _Set(self, i, prim):
        """把第 i 个槽位设成图元 prim; 这一帧建不出控件时返回 False."""
        kind = prim[0]
        isText = kind == "text"
        entry = self._Control(i, Config.TEXT_PROTO if isText else Config.IMAGE_PROTO)
        if entry is None:
            return False
        control, state = entry
        if isText:
            _, x, y, content, color = prim
            pos, size, angle = (float(x), float(y)), None, None
        elif kind == "rect":
            _, x, y, w, h, color = prim
            pos, size, angle, content = (float(x), float(y)), (float(w), float(h)), 0.0, (_ATLAS,) + Config.ATLAS_WHITE
        elif kind == "glyph":
            _, x, y, index, color = prim
            pos, size, angle = (float(x), float(y)), (Config.GLYPH_SIZE, Config.GLYPH_SIZE), 0.0
            content = (_ATLAS, (index * Config.GLYPH_UV, Config.ATLAS_GLYPH_ROW), (Config.GLYPH_UV, Config.GLYPH_UV))
        elif kind == "face":
            _, x, y, w, h, texture = prim
            pos, size, angle, color = (float(x), float(y)), (float(w), float(h)), 0.0, 0xFFFFFFFF
            content = (texture, (0, 0), (w, h))
        else:
            _, cx, cy, length, angle, color = prim
            pos, size = (cx - length * 0.5, cy - 0.5), (length, 1.0)
            # 虚线从图集虚线条的第 0 列 (不透明) 起, 1 个 UV 像素对 1 个 GUI 像素
            content = (_ATLAS,) + Config.ATLAS_WHITE if kind == "line" else \
                (_ATLAS, (0, Config.ATLAS_DOTS_ROW), (min(length, Config.ATLAS_DOTS_LENGTH), 1))
        if pos != state[_POS]:
            control.SetPosition(pos)
            state[_POS] = pos
        if size is not None and size != state[_SIZE]:
            control.SetSize(size, False)
            state[_SIZE] = size
        if angle is not None and angle != state[_ANGLE]:
            control.Rotate(angle)
            state[_ANGLE] = angle
        rgb, alpha = color & 0xFFFFFF, color >> 24
        if rgb != state[_RGB]:
            if isText:
                control.SetTextColor(_Rgb(rgb))
            else:
                control.SetSpriteColor(_Rgb(rgb))
            state[_RGB] = rgb
        if alpha != state[_ALPHA]:
            control.SetAlpha(alpha / 255.0)
            state[_ALPHA] = alpha
        if content != state[_CONTENT]:
            if isText:
                control.SetText(content.encode("utf-8"))
            else:
                old = state[_CONTENT]
                if (old[0] if old else _ATLAS) != content[0]:  # 原型的贴图是图集
                    control.SetSprite(content[0])
                control.SetSpriteUV(content[1])
                control.SetSpriteUVSize(content[2])
            state[_CONTENT] = content
        return True
