# -*- coding: utf-8 -*-
"""冷汗的体温组与饮水的口渴条 (都注入在原版 HUD 里) 显示着的实际范围, 供本模组 HUD 的默认位置让开它们 (HudLogic.DefaultRect).

直接量控件, 不依赖那两个模组的接口: 没装, 隐藏, 创造模式不显示时没有对应的键; 玩家在那两个模组里挪动或缩放过也照实际的算.
"""
from ..QuModLibs.Client import *
from ..Config import Hud as Config
from ..Script_Input import InputClient

_state = {"rects": {}, "wait": 0}


def Rects():
    """最近一次量到的 {Config.NEIGHBORS 的键: (左, 上, 宽, 高)}, 全屏坐标; 只在骑乘时更新, 本次进入世界还没骑乘过时为空."""
    return _state["rects"]


def Measure():
    """骑乘时每帧调用, 隔几帧真正量一次. 打开别的界面时口渴条会隐藏, 沿用打开前的范围; 关掉后它晚一两帧才重新出现, 所以隔几帧再量."""
    _state["wait"] -= 1
    if clientApi.GetTopScreen() is not None or not InputClient.InGame():
        _state["wait"] = Config.NEIGHBOR_INTERVAL
    elif _state["wait"] <= 0:
        _state["wait"] = Config.NEIGHBOR_INTERVAL
        node = clientApi.GetTopUINode()
        viewport = node and node.GetBaseUIControl(Config.NATIVE_VIEWPORT)
        if viewport:
            origin = viewport.GetGlobalPosition()
            rects = dict((name, _Rect(node, origin, name)) for name in Config.NEIGHBORS)
            _state["rects"] = dict((name, rect) for name, rect in rects.items() if rect)
    return _state["rects"]


def _Shown(node, base, path):
    """从 base 往下逐层找, 中途不存在或没显示时为 None, 否则为完整路径 (直接读不存在的路径每次约 0.4 ms, 实测)."""
    for name in path.split("/"):
        if name not in (node.GetChildrenName(base) or ()):
            return None
        base += "/" + name
        control = node.GetBaseUIControl(base)
        if not (control and control.GetVisible()):
            return None
    return base


def _Rect(node, origin, name):
    panels, children = Config.NEIGHBORS[name]
    corners = []
    for panel in panels:
        base = _Shown(node, Config.NATIVE_HUD, panel)
        for child in children if base else ():
            path = _Shown(node, base, child)
            if path:
                control = node.GetBaseUIControl(path)
                (x, y), (width, height) = control.GetGlobalPosition(), control.GetSize()
                corners.append((x - origin[0], y - origin[1], x - origin[0] + width, y - origin[1] + height))
    if not corners:
        return None
    left, top, right, bottom = (pick(values) for pick, values in zip((min, min, max, max), zip(*corners)))
    rect = (left, top, right - left, bottom - top)
    old = _state["rects"].get(name)
    return old if old and max(abs(a - b) for a, b in zip(old, rect)) <= Config.NEIGHBOR_DEADBAND else rect
