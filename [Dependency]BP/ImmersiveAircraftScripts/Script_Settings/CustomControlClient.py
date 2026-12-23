# -*- coding: utf-8 -*-
"""自定义控件布局的读取: 实际 HUD 与触屏按钮从这里取当前生效的布局, 编辑界面打开期间让出画面."""
from ..QuModLibs.Client import *
from ..Config import CustomControl as Config
from . import CustomControlLogic, SettingsClient

_viewComp = compFactory.CreatePlayerView(levelId)
_editing = [False]


def Profile():
    """当前 UI 档案的布局键 (经典 / 口袋), 认不出时为 None."""
    return Config.PROFILES.get(_viewComp.GetUIProfile())


def ActiveLayout():
    """当前生效的布局 {控件: 条目}, 用 CustomControlLogic.Entry 取条目."""
    return CustomControlLogic.ActiveLayout(SettingsClient.Get("customControlsEnabled"), SettingsClient.Get("customLayouts"), Profile())


def SetEditing(editing):
    _editing[0] = editing


def IsEditing():
    """编辑界面开着: 实际的 HUD 与触屏按钮要隐藏, 由编辑界面画预览."""
    return _editing[0]
