# -*- coding: utf-8 -*-
"""鼠标转向与自由视角 (原作 C/client/MouseFlight.java): 驾驶飞行器时载具朝玩家视线方向转, 按住自由视角键可以四处看, 松开回到原方向.

- 只对本地玩家驾驶的、带着视角转 (adaptPlayerRotation, 四轴除外) 的载具生效. 开关存在客户端偏好 mouseControl (默认开, 跨存档),
  鼠标转向键 / 触屏按钮切换 (原作默认关, 每次换载具重置为关).
- 每 tick (InputClient.STEERING) 记目标方向 = 玩家自己的朝向 (CameraClient.AimRotation, 不含相机的下压角), 随驾驶输入上报;
  服务端物理用它改写左右 x 与推拉 z (MouseFlightLogic.Steer, 手动输入非 0 的轴不改). 原作在驾驶员客户端算, 这里挪到服务端,
  免得客户端看到的载具姿态晚约 4 tick, 转向超调.
- 开着时 SeatClient 不再带着视角转 (MOUSE_FLIGHT), CameraClient 给相机加下压角; 本模块每帧 (SeatClient.FRAME_LISTENERS)
  隐藏原版准星, 在屏高 33% 处画准星, 把机头方向投影到屏幕画 flight_nose ([Dependency]RP/ui/immersive_aircraft/mouse_flight.json, 随 F1 隐藏).
"""
from ..QuModLibs.Client import *
from ..QuModLibs.UI import ScreenNodeWrapper
from .. import clientUtil
from ..Config import Camera as CameraConfig, Input as InputConfig
from ..Script_Common import FxClient, MathLogic
from ..Script_Render import CameraClient, CameraLogic
from ..Script_Settings import SettingsClient
from ..Script_Vehicle import EngineClient, SeatClient, VehicleClient, VehicleLogic
from . import InputClient, MouseFlightLogic

_PREF = "mouseControl"
_NOSE_HALF = 4  # flight_nose 9x9, 原作画在 (x - 4, y - 4)
_KEY_NAMES = dict((getattr(enum.KeyBoardType, name), name[4:]) for name in dir(enum.KeyBoardType) if name.startswith("KEY_"))

_rotComp = compFactory.CreateRot(playerId)
_viewComp = compFactory.CreatePlayerView(playerId)
_keyComp = compFactory.CreatePlayerView(levelId)

_aircraft = None  # 原作 aircraft: 本地玩家驾驶着且能用鼠标转向的载具
_active = False  # 上一 tick 鼠标转向在生效
_freeLooking = False
_target = None  # 目标方向 (偏航, 俯仰); 刚开启的那一 tick 为 None
_nose = ((0.0, 0.0), (0.0, 0.0))  # 所驾载具上一 tick 与这一 tick 的机头方向 (俯仰, 偏航)
_uiReady = False
_screen = None


def IsEnabled(entityId):
    """原作 isEnabled(vehicle): 本地玩家驾驶着该载具且开着鼠标转向."""
    return entityId is not None and entityId == _aircraft and SettingsClient.Get(_PREF)


def _OwnRotation():
    """玩家自己的朝向 (偏航, 俯仰), 不含相机的下压角."""
    pitch, yaw = CameraClient.AimRotation()
    return yaw, pitch


def _SetView(yaw, pitch):
    """原作 setView: 把玩家自己的朝向设为 (yaw, pitch)."""
    _rotComp.SetRot((MathLogic.Clamp(pitch, -90.0, 90.0) + CameraClient.AppliedPitch(), yaw))


def _FreeLookKeyName():
    """原作 freeLook.getTranslatedKeyMessage(): 自由视角键的键名 (KeyBoardType 去掉 KEY_ 前缀)."""
    code = _keyComp.GetKeyMappings(InputConfig.CUSTOM_KEYS["freeLook"][0])
    return _KEY_NAMES.get(code, str(code))


def _Steer(entityId, pilot):
    """InputClient.STEERING: 原作 MouseFlight.tick; 返回随驾驶输入上报的视线目标 (偏航, 俯仰), 俯仰只给飞机.
    转向输出 (原作 yawInput / pitchInput) 由服务端物理按它自己的载具姿态算 (MouseFlightLogic.Steer)."""
    global _aircraft, _active, _freeLooking, _target
    vehicleId = clientUtil.VehicleId(entityId)
    _aircraft = entityId if pilot and vehicleId not in CameraConfig.NO_ADAPT_ROTATION else None
    while InputClient.ConsumeClick("mouseControl"):
        # 点击只在没打开界面时记 (InputClient.Click)
        enabled = not SettingsClient.Get(_PREF)
        if _aircraft is not None and SettingsClient.SetLocal({_PREF: enabled}):
            FxClient.ShowActionBar("immersive_aircraft.mouse_control_enabled" if enabled
                                   else "immersive_aircraft.mouse_control_disabled", (_FreeLookKeyName(),))
    active = IsEnabled(entityId)
    if active != _active:
        # 开启 / 关闭 (含换载具, 换座): 相机在这之后的帧里才按开关重新拆分俯仰 (CameraClient), 这一 tick 读到的玩家俯仰还不对,
        # 所以这一 tick 不转向, 下一 tick 再取目标
        _active, _freeLooking, _target = active, False, None
        return None, None
    if not active or not InputClient.InGame():
        return None, None
    looking = InputClient.Strength("freeLook") > 0
    _target, restore = MouseFlightLogic.TickTarget(_target, _freeLooking, looking, _OwnRotation())
    _freeLooking = looking
    if restore:
        _SetView(*restore)
    return _target[0], (_target[1] if VehicleLogic.IsAirplane(vehicleId) else None)


def _NoseDirection(entityId):
    """原作 render 的机头方向: 飞机含俯仰, 其余俯仰取 0."""
    pitch = VehicleClient.Get(entityId, "xRot", 0.0) if VehicleLogic.IsAirplane(clientUtil.VehicleId(entityId)) else 0.0
    return pitch, compFactory.CreateRot(entityId).GetRot()[1]


def _OnVehicleTick(entityId, engine):
    """EngineClient.TICK_LISTENERS: 记下所驾载具这一 tick 的机头方向 (客户端每 tick 才变一次, 每帧插值)."""
    global _nose
    if entityId == _aircraft and engine is not None:
        _nose = (_nose[1], _NoseDirection(entityId))


class MouseFlightScreen(ScreenNodeWrapper):
    def Create(self):
        global _screen
        ScreenNodeWrapper.Create(self)
        self.root = self.GetBaseUIControl("/root")
        self.crosshair = self.GetBaseUIControl("/root/crosshair")
        self.nose = self.GetBaseUIControl("/root/nose")
        self.inGame = True
        self.nosePos = None
        _screen = self

    def Destroy(self):
        global _screen
        if _screen is self:
            _screen = None
        ScreenNodeWrapper.Destroy(self)

    def Frame(self, rot):
        """rot 为相机朝向 (俯仰, 偏航) 的读数. 打开界面时都不画 (原作不画机头指示, 准星照画在界面底下)."""
        inGame = InputClient.InGame()
        if inGame != self.inGame:
            self.inGame = inGame
            self.crosshair.SetVisible(inGame)
        pos = self._NosePos(rot) if inGame else None
        if pos != self.nosePos:
            if (pos is None) != (self.nosePos is None):
                self.nose.SetVisible(pos is not None)
            if pos is not None:
                self.nose.SetPosition(pos)
            self.nosePos = pos

    def _NosePos(self, rot):
        (lastPitch, lastYaw), (pitch, yaw) = _nose
        alpha = EngineClient.TickAlpha()
        nose = (MathLogic.Lerp(alpha, lastPitch, pitch), lastYaw + MathLogic.WrapDegrees(yaw - lastYaw) * alpha)
        camera = (rot[0], rot[1])
        if _viewComp.GetPerspective() not in (CameraLogic.FIRST_PERSON, CameraLogic.THIRD_PERSON):
            # 正面视角的相机朝着玩家
            camera = (-rot[0], rot[1] + 180.0)
        width, height = self.root.GetSize()
        pos = MouseFlightLogic.NoseScreenPos(camera, nose, width, height, CameraClient.RenderFov())
        return None if pos is None else (int(round(pos[0])) - _NOSE_HALF, int(round(pos[1])) - _NOSE_HALF)


def _OnMouseFlightFrame(entityId, dt, rot):
    """SeatClient.FRAME_LISTENERS: 开着鼠标转向时显示准星与机头指示并隐藏原版准星; 关掉或下车时移除并恢复.
    rot 为这一帧的玩家朝向读数, 开着鼠标转向时不跟转, 即相机朝向."""
    global _aircraft, _active, _nose
    if entityId is None:
        # 骑乘计时器已停, _Steer 不再调用: 在这里清掉, 下次上车按刚开启处理
        _aircraft, _active = None, False
    if not IsEnabled(entityId):
        if _screen:
            _screen.SetRemove()
            clientApi.HideCrossHairGUI(False)
        return
    if _screen is None:
        if not _uiReady or MouseFlightScreen.getUiNode():
            return
        MouseFlightScreen.createUI()
        if _screen is None:
            return
        clientApi.HideCrossHairGUI(True)
        current = _NoseDirection(entityId)
        _nose = (current, current)
    _screen.Frame(rot)


@Listen(Events.UiInitFinished)
def UiInitFinished(args):
    global _uiReady
    MouseFlightScreen.registerUI(uiScreenDef="immersive_aircraft_mouse_flight.main")
    _uiReady = True
    # 兜底: 开着鼠标转向时重载脚本走不到移除那一帧, 原版准星可能还隐藏着
    clientApi.HideCrossHairGUI(False)


SeatClient.MOUSE_FLIGHT.append(IsEnabled)
SeatClient.FRAME_LISTENERS.append(_OnMouseFlightFrame)
EngineClient.TICK_LISTENERS.append(_OnVehicleTick)
InputClient.STEERING.append(_Steer)
