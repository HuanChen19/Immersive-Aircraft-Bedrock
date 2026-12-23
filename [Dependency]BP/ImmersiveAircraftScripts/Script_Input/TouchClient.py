# -*- coding: utf-8 -*-
"""触屏操控: 骑乘载具时显示按钮组 (上 / 下, 开火, 助推, 轮换座位, 鼠标转向), 写进 InputClient 的逻辑按键层.

方向用原版移动轮盘 (InputClient 读原版移动输入), 下车用原版下车按钮, 都不遮挡; 按钮显隐照原作 AircraftGuide.
鼠标转向按钮是开关: 开着时没按住也画按下的贴图.
每个按钮的位置, 大小, 透明度, 隐藏可以自定义 (CustomControlClient), 没自定义的用默认布局 (TouchLogic);
屏幕尺寸, 原版的控制模式, UI 档案或布局变化时重新套用. 编辑期间隐藏.
"""
import time

from ..QuModLibs.Client import *
from ..QuModLibs.UI import ScreenNodeWrapper
from .. import clientUtil
from ..Config import Camera as CameraConfig
from ..Config import Touch as Config
from ..Script_Settings import CustomControlClient, CustomControlLogic, SettingsClient
from ..Script_Vehicle import SeatLogic
from . import InputClient, InputLogic, TouchLogic

_ROOT = "/buttons"
# 按住类按钮 -> 写的逻辑键 (上 / 下同时写飞机与旋翼的键, 由驾驶输入按载具取用)
_HOLD = {"up": ("up", "throttleUp"), "down": ("down", "throttleDown"), "fire": ("use",)}
# 点击类按钮 -> 逻辑键
_CLICK = {"boost": "boost", "seat": "nextSeat", "mouse": "mouseControl"}
# 显隐每 tick 刷新一次, 不逐帧
_REFRESH = 0.05
_uiReady = False
_viewComp = compFactory.CreatePlayerView(levelId)
_TRADITION_CONTROLS = clientApi.GetMinecraftEnum().OptionId.TRADITION_CONTROLS


def ControlScheme():
    """原版触控设置的控制模式 (Config.NATIVE_SCALES 的键); 读不到时按方向键模式."""
    return "joystick" if _viewComp.GetToggleOption(_TRADITION_CONTROLS) == 0 else "dpad"


def SetMouseLook(screen, path, on):
    """鼠标转向按钮 (path 处的 touch_button) 没按住时的贴图: 开着画按下的, 关着画普通的."""
    texture = Config.MOUSE_TEXTURES[on]
    for image in ("default", "hover"):
        screen.GetBaseUIControl(path + "/" + image).asImage().SetSprite(texture)


def IsTouch():
    """手机 (iOS 1, Android 2) 或 PC 用鼠标模拟触屏."""
    return clientApi.GetPlatform() in (1, 2) or clientApi.IsTouchWithMouse()


def _Hold(name, value):
    for key in _HOLD.get(name, ()):
        InputClient.SetHeld("touch", key, value)


def _VisibleButtons(entityId, vehicleId):
    """当前应显示的按钮名集合 (AircraftGuide 规则; 轮换座位在多座载具上, 鼠标转向给能用它的驾驶员 (四轴不能, 原作 MouseFlight))."""
    context = InputClient.GuideContext(entityId)
    pilot, airplane = context[0], context[1]
    keys = {"up": "throttleUp" if airplane else "up", "down": "throttleDown" if airplane else "down", "fire": "use", "boost": "boost"}
    visible = set(name for name, key in keys.items() if InputLogic.GuideVisible(key, *context))
    if SeatLogic.PassengerSpace(vehicleId) > 1:
        visible.add("seat")
    if pilot and vehicleId not in CameraConfig.NO_ADAPT_ROTATION:
        visible.add("mouse")
    return visible


class TouchScreen(ScreenNodeWrapper):
    def Create(self):
        ScreenNodeWrapper.Create(self)
        self.root = self.GetBaseUIControl(_ROOT)
        self.controls = {}
        self.usable = set()
        # 上次套用布局时的 (屏幕尺寸, 控制模式, 自定义布局)
        self.applied = None
        # 鼠标转向按钮现在画的开关状态
        self.mouseOn = None
        self.nextRefresh = 0.0
        for name in Config.BUTTONS:
            control = self.GetBaseUIControl(_ROOT + "/" + name)
            control.SetVisible(False)
            control.SetTouchEnable(True)
            self.controls[name] = control
            button = control.asButton()
            button.AddTouchEventParams({"isSwallow": True})
            if name in _HOLD:
                button.SetButtonTouchDownCallback(lambda args, name=name: _Hold(name, 1.0))
                button.SetButtonTouchUpCallback(lambda args, name=name: _Hold(name, 0.0))
                button.SetButtonTouchCancelCallback(lambda args, name=name: _Hold(name, 0.0))
            else:
                button.SetButtonTouchUpCallback(lambda args, key=_CLICK[name]: self.OnClick(key))

    def OnClick(self, key):
        InputClient.Click(key)
        self.RefreshMouse()

    def RefreshMouse(self):
        # 点过但 MouseFlightClient 还没处理的也算上, 免得松手后闪一下旧样式
        on = SettingsClient.Get("mouseControl") != bool(InputClient.PendingClicks("mouseControl") % 2)
        if on != self.mouseOn:
            self.mouseOn = on
            SetMouseLook(self, _ROOT + "/mouse", on)

    def Update(self):
        """按当前载具与座位刷新显隐, 布局变了重新套用; 下车后移除界面."""
        now = time.time()
        if now < self.nextRefresh:
            return
        self.nextRefresh = now + _REFRESH
        entityId = InputClient.Vehicle()
        if entityId is None:
            self.SetRemove()
            return
        screenSize = tuple(self.root.GetSize())
        applied = screenSize, ControlScheme(), CustomControlClient.ActiveLayout()
        if applied != self.applied and min(screenSize) > 0:
            self.ApplyLayout(*applied)
        self.RefreshMouse()
        visible = ()
        if IsTouch() and not CustomControlClient.IsEditing():
            visible = _VisibleButtons(entityId, clientUtil.VehicleId(entityId)) & self.usable
        for name, control in self.controls.items():
            show = name in visible
            if control.GetVisible() != show:
                control.SetVisible(show)
                if not show:
                    _Hold(name, 0.0)

    def ApplyLayout(self, screenSize, scheme, layout):
        self.applied = (screenSize, scheme, layout)
        self.usable = set()
        for name, control in self.controls.items():
            button = CustomControlLogic.Entry(layout, name)
            position, size = CustomControlLogic.Rect(button, TouchLogic.DefaultRect(name, screenSize, scheme), screenSize)
            control.SetSize(size, False)
            control.SetPosition(position)
            # 子图片不随按钮 SetSize 缩放, 逐个设
            for image in Config.BUTTON_IMAGES:
                imageControl = self.GetBaseUIControl(_ROOT + "/" + name + "/" + image)
                imageControl.SetSize(size, False)
                imageControl.SetAlpha(button["opacity"])
            # 不透明度为 0 的也不显示, 免得看不见的按钮吞掉点击
            if not button["hidden"] and button["opacity"] > 0.0:
                self.usable.add(name)

    def Destroy(self):
        for name in _HOLD:
            _Hold(name, 0.0)
        ScreenNodeWrapper.Destroy(self)


def _Show():
    if _uiReady and not TouchScreen.getUiNode():
        TouchScreen.createUI()


@Listen(Events.UiInitFinished)
def UiInitFinished(args):
    global _uiReady
    TouchScreen.registerUI(uiScreenDef="immersive_aircraft_touch.main")
    _uiReady = True
    # 进存档时骑乘事件早于 UiInitFinished
    if InputClient.Vehicle():
        _Show()


@Listen(Events.StartRidingClientEvent)
def StartRidingClientEvent(args):
    if args["actorId"] == playerId and clientUtil.VehicleId(args["victimId"]):
        _Show()
