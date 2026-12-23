# -*- coding: utf-8 -*-
"""手柄输入: 按键与扳机写进 InputClient 的逻辑按键层 (原作经 Controllable / Controlify 实现, 默认映射照它们).

左摇杆经原版移动输入 (InputClient), 左扳机是原版使用键 (InputClient 的右键事件), B 是原版潜行下车, 都不在这里处理.
A = 原版跳跃 (上 / 油门加); 其余键取原版手柄设置页里的自定义映射 (Config/Input.py).
"""
from ..QuModLibs.Client import *
from ..Config import Input as Config
from . import InputClient

_TRIGGER_RIGHT = 0x101  # GamepadKeyType.TRIGGER_RIGHT

_viewComp = compFactory.CreatePlayerView(levelId)
_binds = {}  # 逻辑键 -> 手柄键码 (0 为未绑定)


@Listen("OnGamepadControllerLayoutChangeClientEvent")
def RefreshBinds(args=None):
    jump = _viewComp.GetControllerLayout(1).get("jump", 0)
    _binds.clear()
    _binds.update(up=jump, throttleUp=jump)
    for name, (label, _, _) in Config.CUSTOM_KEYS.items():
        _binds[name] = _viewComp.GetGamepadKeyMappings(label)


RefreshBinds()


@Listen("OnGamepadKeyPressClientEvent")
def OnGamepadKeyPressClientEvent(args):
    down = args["isDown"] == "1"
    for name, key in _binds.items():
        if key and key == args["key"]:
            InputClient.SetHeld("gamepad", name, 1.0 if down else 0.0)
            if down and name in Config.CLICK_KEYS:
                InputClient.Click(name)


@Listen("OnGamepadTriggerClientEvent")
def OnGamepadTriggerClientEvent(args):
    """右扳机 (原版攻击键) 力度: 飞机驾驶员的模拟油门 (原作 ControllableInput 取扳机值)."""
    if args["key"] == _TRIGGER_RIGHT:
        InputClient.SetRightTrigger(args["magnitude"])
