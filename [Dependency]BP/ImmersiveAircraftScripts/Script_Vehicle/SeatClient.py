# -*- coding: utf-8 -*-
"""座位客户端: 回报骑乘关系已建立, 上车时朝向对齐载具 (原作 ClientPlayNetworkHandlerMixin),
载具偏航变化时带着视角转 (原作 positionRider 的 adaptPlayerRotation, 按 getViewYRot 的帧插值逐帧摊开), 战斗飞艇炮手的朝向限位;
本地玩家骑乘期间逐帧 (GameRenderTickEvent) 运行, 跟转之后调用 FRAME_LISTENERS (相机)."""
import time

from ..QuModLibs.Client import *
from .. import clientUtil
from ..Config import Camera as CameraConfig
from ..Script_Common import MathLogic
from ..Script_Render import CameraLogic
from . import SeatLogic, VehicleClient

# P26: 本地玩家对该载具开着鼠标转向时返回 True 的函数 fn(载具实体 id) (原作 MouseFlight.isEnabled): 不跟转, 相机另走鼠标转向分支
MOUSE_FLIGHT = []
# 本地玩家骑乘时每帧在跟转之后调用 fn(载具实体 id, 距上一帧的秒数, 这一帧跟转 / 限位之前的玩家朝向 (俯仰, 偏航));
# 下车后的那一帧以 fn(None, 秒数, 朝向) 再调用一次 (CameraClient)
FRAME_LISTENERS = []

_rotComp = compFactory.CreateRot(playerId)
_rideComp = compFactory.CreateRide(playerId)
# 引擎按原版跳跃响应让本模组载具的乘客下车 (同船与矿车, P25 真实按键实测), 骑乘期间关掉;
# 上 / 油门加由 InputClient 自己读按键, 潜行下车不受影响
_operationComp = compFactory.CreateOperation(levelId)
_vehicle = None  # 本地玩家正在乘坐的载具 (逐帧监听运行中)
_lastYaw = 0.0
_pendingYaw = 0.0  # 还没摊到帧上的载具偏航增量
_yawRate = 0.0
_frameTime = 0.0
_seat = (None, -1)  # (载具实体 id, 本地玩家的座位号), 服务端 SeatServer 下发


@AllowCall
def OnSeatAssigned(entityId, seat):
    global _seat
    if isinstance(entityId, basestring) and isinstance(seat, int):
        _seat = (str(entityId), seat)


def LocalSeat(entityId):
    """本地玩家在该载具上的座位号 (0 为驾驶员); 不在该载具上或还没收到时为 -1."""
    return _seat[1] if _seat[0] == entityId and _rideComp.GetEntityRider() == entityId else -1


@Listen(Events.UiInitFinished)
def UiInitFinished(args):
    # 服务端等所有客户端进入游戏后才换引擎座位 (SeatServer._readyClients)
    Call("OnClientReady")
    # 兜底: 骑乘中重载且重载后不在车上时, 走不到下车那一帧
    if _vehicle is None:
        _operationComp.SetCanJump(True)


def MouseFlight(entityId):
    """本地玩家对该载具开着鼠标转向 (P26 挂到 MOUSE_FLIGHT, 之前恒为 False)."""
    return any(check(entityId) for check in MOUSE_FLIGHT)


@Listen(Events.StartRidingClientEvent)
def StartRidingClientEvent(args):
    """本地玩家成为载具乘客时 (换座不触发): 回报服务端, 朝向设为载具朝向, 开始逐帧跟转."""
    global _vehicle, _lastYaw, _pendingYaw, _frameTime
    if args["actorId"] != playerId:
        return
    entityId = args["victimId"]
    if not clientUtil.VehicleId(entityId):
        return
    # 服务端等客户端建立骑乘关系后才换引擎座位 (SeatServer._ridingClients)
    Call("OnClientRiding")
    yaw = compFactory.CreateRot(entityId).GetRot()[1]
    _rotComp.SetRot((_rotComp.GetRot()[0], yaw))
    if _vehicle is None:
        ListenForEvent(Events.GameRenderTickEvent, None, _OnRiderFrame)
        _frameTime = time.time()
        _operationComp.SetCanJump(False)
    _vehicle = entityId
    _lastYaw = yaw
    _pendingYaw = 0.0


def _OnRiderFrame(*_):
    """每帧: 载具偏航的增量按 CameraLogic.SpreadYaw 摊到各帧, 叠加到本地玩家偏航上 (只加增量, 不吃掉玩家自己转的视角);
    四轴 (adaptPlayerRotation = false) 与开着鼠标转向时不跟转. 下车后停止.
    乘客与四轴的驾驶员视角限在载具朝向 +-105 度内 (SeatLogic.ClampPassengerYaw).

    战斗飞艇炮手不跟转 (原作 WarshipEntity.positionRider 的炮手分支不调父类), 每帧按 copyEntityData 限位朝向
    (原作在每次转动视角时也限位, 这里在转动后的下一帧).
    """
    global _vehicle, _lastYaw, _pendingYaw, _yawRate, _frameTime
    now = time.time()
    dt, _frameTime = now - _frameTime, now
    rot = tuple(_rotComp.GetRot())
    if _rideComp.GetEntityRider() != _vehicle:
        _vehicle = None
        UnListenForEvent(Events.GameRenderTickEvent, None, _OnRiderFrame)
        _operationComp.SetCanJump(True)
        for listener in FRAME_LISTENERS:
            listener(None, dt, rot)
        return
    vehicleId = clientUtil.VehicleId(_vehicle)
    yaw = compFactory.CreateRot(_vehicle).GetRot()[1]
    delta = MathLogic.WrapDegrees(yaw - _lastYaw)
    _lastYaw = yaw
    if LocalSeat(_vehicle) == SeatLogic.GUNNER_SEAT and SeatLogic.HasTurret(vehicleId):
        _pendingYaw = 0.0
        clamped = SeatLogic.ClampGunnerRotation(rot, VehicleClient.Get(_vehicle, "xRot", 0.0), yaw)
        if clamped != rot:
            _rotComp.SetRot(clamped)
    else:
        adapt = vehicleId not in CameraConfig.NO_ADAPT_ROTATION
        view = rot[1]
        if not adapt or MouseFlight(_vehicle):
            _pendingYaw = 0.0
        else:
            step, _pendingYaw, _yawRate = CameraLogic.SpreadYaw(_pendingYaw, _yawRate, delta, dt)
            view += step
        if not adapt or LocalSeat(_vehicle) != 0:
            # 载具偏航减去还没摊完的增量, 即画面上这一帧的载具朝向
            view = SeatLogic.ClampPassengerYaw(view, yaw - _pendingYaw)
        if view != rot[1]:
            _rotComp.SetRot((rot[0], view))
    for listener in FRAME_LISTENERS:
        listener(_vehicle, dt, rot)
