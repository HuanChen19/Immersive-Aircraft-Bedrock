# -*- coding: utf-8 -*-
"""相机客户端 (原作 CameraMixin 与 ClientMain 的视角记忆): 本地玩家骑乘期间由 SeatClient 逐帧调用 (FRAME_LISTENERS).

- 视角记忆 (separateCamera): 上车后与下车后的第一帧各切换一次 (CameraLogic.SwapPerspective). 视角经 ScopeClient 读写,
  望远镜瞄准锁着第一人称时记的是瞄准前的视角, 要切的视角留到退出瞄准时还原.
- 第三人称: 相机偏移设为后移 getZoom 格 (SetCameraOffset 只作用于第三人称, 所以骑乘期间一直设着), 下车设回 0.
  设绝对值而不是叠在上车前的偏移上: 偏移不随脚本重载清掉, 叠加的话重载后会越叠越远.
- 第一人称: 载具 adaptPlayerRotation 且没开鼠标转向时, 每帧 SetCameraRotation((玩家俯仰 + 载具俯仰, 玩家偏航 + 180, -翻滚));
  离开第一人称或下车时把翻滚设回 0 (不再调用时翻滚会留着, P01 实测).
- 第一人称视点位置: 每帧 SetCameraAnchor(CameraLogic.EyeOffset), 含鼠标转向与四轴; 它也作用于第三人称, 离开第一人称或下车时设回 0.
- 鼠标转向 (P26, 原作 CameraMixin 的 MouseFlight 分支): 第一人称与第三人称背面都只加下压角 (不加载具俯仰翻滚), 让玩家视线落在
  屏高 33% 的准星处; 正面视角不加. 开关鼠标转向的那一帧按原作 setEnabled 补偿, 画面不跳.
载具俯仰翻滚与偏航是 tick 值: EngineClient 的载具计时器每 tick 记下, 每帧按距上次 tick 的时间插值 (同 AnimVarClient).
"""
import time

from ..QuModLibs.Client import *
from .. import clientUtil
from ..Config import Camera as Config, Weapon as WeaponConfig
from ..Script_Common import MathLogic
from ..Script_Input import MouseFlightLogic
from ..Script_Settings import SettingsClient
from ..Script_Vehicle import EngineClient, SeatClient, VehicleClient
from ..Script_Weapon import ScopeClient
from . import CameraLogic

_cameraComp = compFactory.CreateCamera(levelId)
_viewComp = compFactory.CreatePlayerView(playerId)
_rotComp = compFactory.CreateRot(playerId)

_inVehicle = False  # 原作 ClientMain.isInVehicle
_lastPerspective = None  # 原作 ClientMain.lastPerspective: 切到另一种状态 (步行 / 乘坐) 时要恢复的视角
_vehicle = None  # 相机正跟着的载具
_vehicleId = None
_zoom = None  # 当前设置的后移格数
_appliedPitch = 0.0  # 上一帧加给相机的俯仰 (载具俯仰或鼠标转向的下压)
_rolled = False  # 相机正带着叠加的俯仰翻滚
_mouseFlight = False  # 上一帧本地玩家开着鼠标转向
_anchor = None  # 当前设置的第一人称视点偏移
_tilt = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))  # 所乘载具上一 tick 与这一 tick 的 (俯仰, 翻滚, 偏航)
_tickTime = 0.0


def _ReadTilt(entityId):
    return (VehicleClient.Get(entityId, "xRot", 0.0), VehicleClient.Get(entityId, "roll", 0.0),
            compFactory.CreateRot(entityId).GetRot()[1])


def _Tick(entityId, engine):
    """EngineClient.TICK_LISTENERS: 记下所乘载具这一 tick 的俯仰翻滚与偏航."""
    global _tilt, _tickTime
    if entityId == _vehicle and engine is not None:
        _tilt = (_tilt[1], _ReadTilt(entityId))
        _tickTime = time.time()


def _OnFrame(entityId, dt, rot):
    """SeatClient.FRAME_LISTENERS: entityId 为所乘载具, 下车后的那一帧为 None; rot 为这一帧跟转之前的玩家朝向.

    相机朝向以 rot 为基准而不是再读一次: 同一帧里 SetRot 之后 SetCameraRotation 传含增量的偏航, 引擎会把增量算两遍 (P23 实测).
    """
    global _inVehicle, _lastPerspective, _vehicle, _vehicleId, _zoom, _tilt, _mouseFlight, _appliedPitch
    riding = entityId is not None
    if riding != _inVehicle and SettingsClient.Get("separateCamera"):
        _inVehicle = riding
        target, _lastPerspective = CameraLogic.SwapPerspective(_lastPerspective, ScopeClient.Perspective(),
                                                               SettingsClient.Get("useThirdPersonByDefault"))
        ScopeClient.SetPerspective(target)
    if not riding:
        # 原作下车时不补偿 (玩家已不在载具上), 相机回到玩家自己的俯仰
        _ResetRotation(rot)
        _SetAnchor((0.0, 0.0, 0.0))
        if _zoom:
            _cameraComp.SetCameraOffset((0.0, 0.0, 0.0))
        _vehicle = _vehicleId = _zoom = None
        _mouseFlight = False
        return
    if entityId != _vehicle:
        _vehicle, _vehicleId = entityId, clientUtil.VehicleId(entityId)
        current = _ReadTilt(entityId)
        _tilt = (current, current)
    _UpdateZoom(dt)
    perspective = _viewComp.GetPerspective()
    mouseFlight = SeatClient.MouseFlight(entityId)
    alpha = min(1.0, (time.time() - _tickTime) / CameraLogic.TICK)
    (lastPitch, lastRoll, lastYaw), (pitch, roll, yaw) = _tilt
    vehiclePitch, vehicleRoll = MathLogic.Lerp(alpha, lastPitch, pitch), MathLogic.Lerp(alpha, lastRoll, roll)
    _SetAnchor(CameraLogic.EyeOffset(lastYaw + MathLogic.WrapDegrees(yaw - lastYaw) * alpha, vehiclePitch, vehicleRoll)
               if perspective == CameraLogic.FIRST_PERSON else (0.0, 0.0, 0.0))
    pitchOffset, roll = None, 0.0
    if mouseFlight:
        if perspective in (CameraLogic.FIRST_PERSON, CameraLogic.THIRD_PERSON):
            pitchOffset = MouseFlightLogic.CameraPitchOffset(RenderFov())
    elif _vehicleId not in Config.NO_ADAPT_ROTATION and perspective == CameraLogic.FIRST_PERSON:
        pitchOffset, roll = vehiclePitch, -vehicleRoll
    if mouseFlight != _mouseFlight:
        # 原作 MouseFlight.setEnabled 的视角补偿: 开关鼠标转向的这一帧画面不动, 只把读数重新拆成 玩家自己的俯仰 + 新的叠加量
        _mouseFlight = mouseFlight
        _appliedPitch = pitchOffset or 0.0
    if pitchOffset is None:
        _ResetRotation(rot)
    else:
        _SetRotation(rot, pitchOffset, roll)


def _SetAnchor(offset):
    global _anchor
    if offset != _anchor:
        _cameraComp.SetCameraAnchor(offset)
        _anchor = offset


def RenderFov():
    """渲染实际用的竖直视野 (度): 设置里的视野 x Config.FOV_SCALE, 望远镜瞄准时再乘它的倍率 (原作 getFov(..., true) 含视野修正)."""
    return _cameraComp.GetFov() * Config.FOV_SCALE * (WeaponConfig.SCOPE_FOV if ScopeClient.Scoping() else 1.0)


def AimRotation():
    """本地玩家的瞄准朝向 (俯仰, 偏航), 开火与武器转角用. 开着鼠标转向时去掉相机的下压角: 原作只下压相机, 玩家朝向不变,
    开火沿玩家视线, 即打向屏高 33% 处的准星. 其余情况同读数 (第一人称时含载具俯仰, 见 P23)."""
    pitch, yaw = _rotComp.GetRot()
    return (pitch - _appliedPitch if _mouseFlight else pitch), yaw


def _UpdateZoom(dt):
    """第三人称后移 getZoom 格; 战斗飞艇的功率平滑值按原作 getSmooth(frameTime) 取 (frameTime = 这一帧的 tick 数, 夹到 1)."""
    global _zoom
    power = 0.0
    if _vehicleId in Config.ZOOM_POWER:
        engine = EngineClient.GetEngine(_vehicle)
        power = engine["enginePower"].GetSmooth(min(dt / CameraLogic.TICK, 1.0)) if engine else 0.0
    zoom = CameraLogic.Zoom(_vehicleId, power)
    if zoom != _zoom:
        _cameraComp.SetCameraOffset((0.0, 0.0, zoom))
        _zoom = zoom


def _SetRotation(rot, pitchOffset, roll):
    """SetCameraRotation 连玩家朝向一起改 (玩家俯仰 = 相机俯仰, 玩家偏航 = 相机偏航 - 180, P23 实测), 所以读到的玩家俯仰
    含上一帧加的载具俯仰, 先减掉再加这一帧的, 免得逐帧累加."""
    global _appliedPitch, _rolled
    _cameraComp.SetCameraRotation((rot[0] - _appliedPitch + pitchOffset, rot[1] + 180.0, roll))
    _appliedPitch, _rolled = pitchOffset, True


def AppliedPitch():
    """相机上一帧叠加到玩家俯仰读数里的角度 (载具俯仰, P26 鼠标转向的下压也算在内); 玩家自己的俯仰 = 读数 - 它."""
    return _appliedPitch


def _ResetRotation(rot):
    global _rolled
    if _rolled:
        _SetRotation(rot, 0.0, 0.0)
        _rolled = False


@Listen(Events.UiInitFinished)
def UiInitFinished(args):
    # 兜底: 骑乘中重载且重载后不在车上时, 走不到下车那一帧
    if _vehicle is None:
        _SetAnchor((0.0, 0.0, 0.0))


SeatClient.FRAME_LISTENERS.append(_OnFrame)
EngineClient.TICK_LISTENERS.append(_Tick)
