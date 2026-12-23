# -*- coding: utf-8 -*-
"""座位服务端 (原作 VehicleEntity 的座位部分): 座位分配与校正, 换座, 上车规则 (原作 interact 的入口: 不潜行上车,
潜行交互修理, 满血时请驾驶员下车或打开载具界面), 自动上座, 每 tick 摆放乘客, 战斗飞艇的炮塔角度与炮手座.

引擎座位: 实体 JSON 的 rideable 只有 0 号占位座, 原作座位 s 对应 AddEntitySeat 加的 s + 1 号引擎座位.
座位分配存在 VehicleServer 状态的 SeatAssignments (乘客实体 id -> 座位号, 实体 id 存档重进不变).
下车用原版 Shift (按用户要求, 不同于原作的下车键), 下车位置由引擎决定; 上车提示用引擎原版的骑乘提示
(zh_CN.lang 的 action.hint.exit.<实体 id>), 上车朝向与视角跟转在 SeatClient.
"""
import time

from ..QuModLibs.Server import *
from .. import serverUtil
from ..Config import Aircraft as Config, Settings as SettingsConfig
from ..Script_Common import FxServer
from ..Script_Settings import SettingsServer
from . import DamageServer, PhysicsLogic, SeatLogic, VehicleLogic, VehicleServer

_PLAYER = "minecraft:player"
_CLIENT_SEAT = "Script_Vehicle.SeatClient.OnSeatAssigned"


def _WarshipSeat(entityId, seat):
    """原作 WarshipEntity.positionRider: 炮手座的位置随炮塔转动 (getGunnerPosition), 其余座位照常."""
    if seat != SeatLogic.GUNNER_SEAT:
        return None
    state = VehicleServer.GetState(entityId)
    return SeatLogic.GunnerPosition(state["turretYaw"].GetSmooth(), state["turretPitch"].GetSmooth())


# 载具 id -> fn(实体 id, 座位号): 返回该座位的局部坐标以替代座位表, 返回 None 时照常用座位表.
# 对应原作子类重写 positionRider
POSITION_OVERRIDES = {"warship": _WarshipSeat}

# 客户端还在加载存档, 或还没建立自己的骑乘关系时收到 ChangeRiderSeat 会让游戏崩溃 (实测), 所以:
# 有玩家的客户端没进入游戏 (UiInitFinished 回报) 时不换任何引擎座位; 玩家乘客等客户端回报在骑乘 (StartRidingClientEvent) 后才换.
# 模组载入时 (进存档) 玩家列表为空, 热重载时已在游戏里的玩家都已就绪
_readyClients = set(serverApi.GetPlayerList())
_ridingClients = set(serverApi.GetPlayerList())
_pendingRides = []  # 自动上座 (乘客, 载具)
_pendingSeats = set()  # 要把乘客换到对应引擎座位的载具
_flushScheduled = False
# 原版 removePassenger 给下车的实体 60 tick 上车冷却 (原版知识). 实体 id -> 冷却结束的时刻 (time.time()).
# shortcut: 按墙钟 3 s 计, 服务端卡顿时比 60 tick 短; 只记被请下车的, 需要逐 tick 精确时改成按服务端 tick 计数
_BOARDING_COOLDOWN = 3.0
_boardingCooldowns = {}
# 非玩家乘客上车后下一帧就 ChangeRiderSeat, 客户端还没处理完骑乘时游戏崩溃 (P17 实测, 隔 0.1 s 再换不崩), 等这么久再换座.
# 实体 id -> 上车的时刻 (time.time()), 到时间后删除.
# shortcut: 固定等 0.5 s, 客户端帧率极低时可能仍不够; 找到客户端的骑乘回报事件后改成等回报 (同玩家)
_SEAT_CHANGE_DELAY = 0.5
_boardTimes = {}

for _vehicleId in Config.AIRCRAFT:
    serverApi.AddEntityTickEventWhiteList("immersive_aircraft:" + _vehicleId)


def _IsPlayer(entityId):
    return compFactory.CreateEngineType(entityId).GetEngineTypeStr() == _PLAYER


def _Defer(entityId=None, ride=None):
    """在骑乘事件里 ChangeRiderSeat 后游戏崩溃过 (实测), 改骑乘关系 (换座, 自动上座) 一律推迟到下一帧的计时器里做,
    不在实体 tick 与骑乘事件里做."""
    global _flushScheduled
    if entityId:
        _pendingSeats.add(entityId)
    if ride:
        _pendingRides.append(ride)
    if not _flushScheduled:
        _flushScheduled = True
        GameComp.AddTimer(0.0, _Flush)


def _Flush():
    global _flushScheduled
    _flushScheduled = False
    rides = list(_pendingRides)
    entityIds = list(_pendingSeats)
    del _pendingRides[:]
    _pendingSeats.clear()
    for riderId, entityId in rides:
        rideComp = compFactory.CreateRide(riderId)
        if VehicleServer.GetState(entityId) is not None and rideComp.GetEntityRider() == "-1":
            rideComp.SetRiderRideEntity(riderId, entityId)
    for entityId in entityIds:
        state = VehicleServer.GetState(entityId)
        if state is not None:
            vehicleId = VehicleServer.GetVehicleId(entityId)
            for riderId, seat in _SeatChanges(vehicleId, state, compFactory.CreateRide(entityId).GetRiders()):
                # 与目标引擎座位上的乘客交换
                compFactory.CreateRide(riderId).ChangeRiderSeat(seat + 1)
            PositionRiders(entityId, vehicleId, state, _Riders(entityId))


def _SeatChanges(vehicleId, state, riders):
    """不在自己引擎座位 (座位号 + 1) 上的乘客 [(乘客 id, 座位号)]; 有新乘客时引擎按原版规则把所有乘客重排到 0 号起的座位.

    有客户端没进入游戏时都不换, 客户端还没回报在骑乘的玩家也先不换.
    """
    result = []
    if not _readyClients.issuperset(serverApi.GetPlayerList()):
        return result
    now = time.time()
    for rider in riders:
        riderId = rider["entityId"]
        seat = SeatLogic.SeatIndex(vehicleId, state["SeatAssignments"], riderId)
        if seat < 0 or rider["seatIndex"] == seat + 1:
            continue
        if riderId in _ridingClients if _IsPlayer(riderId) else _boardTimes.get(riderId, 0.0) + _SEAT_CHANGE_DELAY <= now:
            result.append((riderId, seat))
    return result


@Listen(Events.AddEntityServerEvent)
def AddEntityServerEvent(args):
    """新载具加引擎座位; 加的座位随实体存档, 已有时 (最后一个座位能设置) 不再加."""
    vehicleId = VehicleLogic.VehicleIdOf(args["engineTypeStr"])
    if vehicleId:
        rideComp = compFactory.CreateRide(args["id"])
        space = SeatLogic.PassengerSpace(vehicleId)
        if not rideComp.SetEntitySeat(space, (0.0, 0.0, 0.0)):
            for _ in range(space):
                rideComp.AddEntitySeat((0.0, 0.0, 0.0))


@Listen(Events.EntityTickServerEvent)
def EntityTickServerEvent(args):
    """原作 tick 的座位部分: 开头校正座位, 中段自动上座; 乘客 tick 时的 positionRider 由 PhysicsServer 在物理之后调用."""
    entityId = args["entityId"]
    state = VehicleServer.GetState(entityId)
    if state is None:
        return
    vehicleId = VehicleLogic.VehicleIdOf(args["identifier"])
    if _Dormant(entityId, vehicleId, state):
        return
    riders = state["riders"] = _UpdateSeats(entityId, vehicleId, state)
    pilot = state["pilot"] = SeatLogic.PassengerInSeat(vehicleId, state["SeatAssignments"], riders, 0)
    state["pilotIsPlayer"] = pilot is not None and _IsPlayer(pilot)
    if not state["pilotIsPlayer"]:
        _AutoEnter(entityId, vehicleId)


def _Dormant(entityId, vehicleId, state):
    """稳定停放的载具 (PhysicsLogic.IsIdle) 每 IDLE_INTERVAL tick 才跑一次完整的 tick, 其余只计时与自动回血 (见移植偏差).
    上车 (EntityStartRidingEvent) 与生命变化 (受击, 修理) 会清零 idleTicks; 被挪动时位置与停放时不同, 这一 tick 就照常跑."""
    state["dormant"] = state["idleTicks"] >= PhysicsLogic.IDLE_TICKS \
        and (state["tickCount"] + hash(entityId)) % PhysicsLogic.IDLE_INTERVAL != 0 \
        and compFactory.CreatePos(entityId).GetFootPos() == state["lastPos"]
    if state["dormant"]:
        state["tickCount"] += 1
        DamageServer.Regenerate(entityId, vehicleId, state)
    return state["dormant"]


def _Riders(entityId):
    return [rider["entityId"] for rider in compFactory.CreateRide(entityId).GetRiders()]


def _UpdateSeats(entityId, vehicleId, state):
    """座位分配跟上实际乘客 (原作 reconcilePassengerSeats / addPassenger / removePassenger), 乘客不在对应引擎座位时安排换座.

    乘客死亡等下车不一定触发事件, 所以按实际乘客增删, 不靠上下车事件.

    :return: 乘客 id 列表
    """
    riders = compFactory.CreateRide(entityId).GetRiders()
    riderIds = [rider["entityId"] for rider in riders]
    seats = state["SeatAssignments"]
    if state["seatsNeedReconciliation"]:
        newSeats = SeatLogic.Reconcile(vehicleId, seats, riderIds, _IsPlayer)
        state["seatsNeedReconciliation"] = False
    else:
        newSeats = dict((rider, seat) for rider, seat in seats.items() if rider in riderIds)
        for rider in riderIds:
            if SeatLogic.SeatIndex(vehicleId, newSeats, rider) < 0:
                now = time.time()
                for entity in [entity for entity, start in _boardTimes.items() if start + _SEAT_CHANGE_DELAY <= now]:
                    del _boardTimes[entity]
                _boardTimes[rider] = now
                newSeats, reconcile = SeatLogic.AddPassenger(vehicleId, newSeats, rider, _IsPlayer(rider))
                state["seatsNeedReconciliation"] = state["seatsNeedReconciliation"] or reconcile
    if newSeats != seats:
        state["SeatAssignments"] = newSeats
        VehicleServer.Save(entityId, "SeatAssignments")
        _NotifySeats(entityId, seats, newSeats)
    # 客户端判断自己是不是武器操作者 (WeaponClient) 要知道哪些座有人, 画别人操作的旋转武器 (AnimVarClient) 要知道是谁;
    # Sync 只在变化时发包, 加载后的第一个 tick 也会发
    VehicleServer.Sync(entityId, {"occupiedSeats": SeatLogic.OccupiedSeats(vehicleId, state["SeatAssignments"], riderIds),
                                  "seatRiders": SeatLogic.SeatRiders(vehicleId, state["SeatAssignments"], riderIds)}, True)
    if _SeatChanges(vehicleId, state, riders):
        _Defer(entityId)
    return riderIds


@AllowCall
@InjectRPCPlayerId
def OnClientReady(playerId):
    """SeatClient: 客户端已进入游戏 (UiInitFinished)."""
    _readyClients.add(playerId)


@AllowCall
@InjectRPCPlayerId
def OnClientRiding(playerId):
    """SeatClient: 本地玩家的客户端已建立与载具的骑乘关系, 可以换引擎座位了."""
    _ridingClients.add(playerId)
    entityId = compFactory.CreateRide(playerId).GetEntityRider()
    state = VehicleServer.GetState(entityId)
    if state is not None:
        _Defer(entityId)
        # 重进存档时座位没变, 不会经 _NotifySeats 下发
        if playerId in state["SeatAssignments"]:
            Call(playerId, _CLIENT_SEAT, entityId, state["SeatAssignments"][playerId])


def _NotifySeats(entityId, old, new):
    """座位号有变的玩家乘客: 告诉其客户端 (客户端拿不到 GetRiders, 靠这个判断自己是不是驾驶员)."""
    for riderId, seat in new.items():
        if old.get(riderId) != seat and _IsPlayer(riderId):
            Call(riderId, _CLIENT_SEAT, entityId, seat)


def Pilot(entityId):
    """原作 getControllingPassenger: 0 号座的乘客, 没有为 None (调用方保证是已加载的载具)."""
    state = VehicleServer.GetState(entityId)
    return SeatLogic.PassengerInSeat(VehicleServer.GetVehicleId(entityId), state["SeatAssignments"], _Riders(entityId), 0)


@Listen(Events.DelServerPlayerEvent)
def DelServerPlayerEvent(args):
    _readyClients.discard(args["id"])
    _ridingClients.discard(args["id"])


def PositionRiders(entityId, vehicleId, state, riders):
    """positionRider: 按座位表 (或 POSITION_OVERRIDES) 与载具俯仰翻滚写引擎座位; 位置没变的座位不重写.
    原作乘客在载具 tick 之后摆放, 所以每 tick 由 PhysicsServer 在物理之后调用.

    :param riders: 乘客实体 id 列表
    """
    seats = state["SeatAssignments"]
    override = POSITION_OVERRIDES.get(vehicleId)
    rideComp = compFactory.CreateRide(entityId)
    for rider in riders:
        seat = SeatLogic.SeatIndex(vehicleId, seats, rider)
        if seat < 0:
            continue
        local = override(entityId, seat) if override else None
        if local is None:
            position = SeatLogic.PassengerPosition(vehicleId, seats, riders, rider)
            if position is None:
                continue
            local = (position["x"], position["y"], position["z"])
        pos = SeatLogic.EngineSeatPosition(local, _IsPlayer(rider), state["xRot"], state["roll"])
        if state["seatPositions"].get(seat + 1) != pos:
            rideComp.SetEntitySeat(seat + 1, pos)
            state["seatPositions"][seat + 1] = pos


def TickTurret(vehicleId, state, riders):
    """原作 WarshipEntity.tick 在 super.tick() 之后的炮塔部分 (C/entity/WarshipEntity.java:156-163), 再是 positionRider 里
    炮手的 copyEntityData (:131-148). 由 PhysicsServer 在物理之后, 摆放乘客之前调用 (炮塔只看物理之后的偏航).

    炮手朝向服务端直接读 (同四轴读驾驶员朝向). 炮手不是玩家时在这里限位; 玩家炮手由自己的客户端限位 (SeatClient),
    服务端对骑乘中的玩家 SetRot 不同步到客户端 (P06 实测).

    :param riders: 乘客实体 id 列表
    """
    gunner = SeatLogic.PassengerInSeat(vehicleId, state["SeatAssignments"], riders, SeatLogic.GUNNER_SEAT)
    rot = None if gunner is None else tuple(compFactory.CreateRot(gunner).GetRot())
    SeatLogic.TickTurret(state, rot)
    if gunner is not None and not _IsPlayer(gunner):
        clamped = SeatLogic.ClampGunnerRotation(rot, state["xRot"], state["yRot"])
        if clamped != rot:
            compFactory.CreateRot(gunner).SetRot(clamped)


def _AutoEnter(entityId, vehicleId):
    """原作 tick 的自动上座: 碰撞箱外扩 (0.2, -0.01, 0.2) 内可被推动, 未骑乘, 宽度严格小于载具的生物按 AutoEnterRules 上车.
    被请下车 (_KickPilot) 的生物上车冷却中 (原版 canRide 的 boardingCooldown) 时跳过.

    上车仍经 StartRidingServerEvent 的 canAddPassenger 判断 (原作 startRiding), 推迟到下一帧.
    """
    width, height = Config.SIZES[vehicleId]
    x, y, z = compFactory.CreatePos(entityId).GetFootPos()
    dim = compFactory.CreateDimension(entityId).GetEntityDimensionId()
    low = (x - width / 2 - 0.2, y + 0.01, z - width / 2 - 0.2)
    high = (x + width / 2 + 0.2, y + height - 0.01, z + width / 2 + 0.2)
    now = time.time()
    for other in GameComp.GetEntitiesInSquareArea(None, low, high, dim) or []:
        entityType = compFactory.CreateEngineType(other).GetEngineTypeStr()
        if other == entityId or _boardingCooldowns.get(other, 0.0) > now or not _IsPushableLiving(other, entityType):
            continue
        if compFactory.CreateRide(other).GetEntityRider() == "-1" and compFactory.CreateCollisionBox(other).GetSize()[0] < width \
                and SeatLogic.CanAutoEnter(entityType, SettingsServer.Get("canEnter"), SettingsServer.Get("defaultCanEnter")):
            _Defer(ride=(other, entityId))


def _IsPushableLiving(entityId, entityType):
    """LivingEntity 且 isPushable: 活着, 不是旁观者 (原作 EntitySelector.pushableBy, 不计队伍规则).

    载具实体在基岩也是 Mob 类型, 原作载具不是 LivingEntity, 要排除.
    """
    if VehicleLogic.VehicleIdOf(entityType) or not compFactory.CreateEngineType(entityId).GetEngineType() & enum.EntityType.Mob \
            or not GameComp.IsEntityAlive(entityId):
        return False
    return entityType != _PLAYER or GameComp.GetPlayerGameType(entityId) != enum.GameType.Spectator


@Listen(Events.StartRidingServerEvent)
def StartRidingServerEvent(args):
    """玩家右键上车即原作 interact 的不潜行分支 (潜行交互走 PlayerDoInteractServerEvent, 不上车);
    所有上车 (含自动上座) 都按 canAddPassenger 拦截."""
    entityId, riderId = args["victimId"], args["actorId"]
    state = VehicleServer.GetState(entityId)
    if state is None:
        return
    isPlayer = _IsPlayer(riderId)
    if isPlayer and (compFactory.CreatePlayer(riderId).isSneaking() or not _Interact(riderId, entityId)) \
            or not _CanAddPassenger(entityId, state, isPlayer):
        args["cancel"] = True


@Listen("PlayerDoInteractServerEvent")
def PlayerDoInteractServerEvent(args):
    """原作 interact 的潜行分支: 实体 JSON 的 minecraft:interact 只在玩家按住潜行时生效 (修理固定为潜行 + 交互, 见移植偏差).
    满血 (_KickPilot) 与受损 (修理) 互斥; 两者都不是 (玩家坐在这架载具上) 时才做维度判断, 同原作."""
    playerId, entityId = args["playerId"], args["interactEntityId"]
    if VehicleServer.GetState(entityId) is None or not compFactory.CreatePlayer(playerId).isSneaking():
        return
    if DamageServer.Repair(playerId, entityId) or _KickPilot(playerId, entityId):
        return
    _Interact(playerId, entityId)


def _KickPilot(playerId, entityId):
    """原作 InventoryVehicleEntity.interact (:154-173) 的潜行分支: 生命 >= 1 且玩家不在这架载具上时, 0 号座有人就请他下车,
    他 60 tick 内不自动上座 (原版 boardingCooldown); 没人时打开载具界面.

    :return: 是否走了这个分支 (原作返回 CONSUME, 不再修理或判断维度)
    """
    # 函数内导入: VehicleScreenServer 经 InventoryServer 导入本模块
    from ..Script_Inventory import VehicleScreenServer
    state = VehicleServer.GetState(entityId)
    riders = _Riders(entityId)
    if state["VehicleHealth"] < 1.0 or playerId in riders:
        return False
    pilot = SeatLogic.PassengerInSeat(VehicleServer.GetVehicleId(entityId), state["SeatAssignments"], riders, 0)
    if pilot is not None:
        compFactory.CreateRide(pilot).StopEntityRiding()
        now = time.time()
        for entity in [entity for entity, end in _boardingCooldowns.items() if end <= now]:
            del _boardingCooldowns[entity]
        _boardingCooldowns[pilot] = now + _BOARDING_COOLDOWN
    else:
        VehicleScreenServer.Open(playerId, entityId)
    return True


def _Interact(playerId, entityId):
    """原作 interact 的维度判断: 不可用的维度提示并拒绝, 返回是否继续."""
    dim = compFactory.CreateDimension(entityId).GetEntityDimensionId()
    if not SettingsServer.Get("validDimensions").get(SettingsConfig.DIMENSIONS.get(dim, str(dim)), True):
        FxServer.ActionBar(playerId, "immersive_aircraft.invalid_dimension")
        return False
    return True


def _CanAddPassenger(entityId, state, isPlayer):
    """canAddPassenger: 未满员, 载具眼睛不在水里, 且从该类乘客的起始座位起有空座."""
    vehicleId = VehicleServer.GetVehicleId(entityId)
    return SeatLogic.CanAddPassenger(vehicleId, state["SeatAssignments"], _Riders(entityId), isPlayer) \
        and not serverUtil.EyeInWater(entityId, Config.SIZES[vehicleId][1])


@Listen(Events.EntityStartRidingEvent)
def EntityStartRidingEvent(args):
    """上车后立刻分配座位, 下一帧换到引擎座位并摆放 (玩家要等客户端回报骑乘关系)."""
    entityId, riderId = args["rideId"], args["id"]
    state = VehicleServer.GetState(entityId)
    if state is None:
        return
    state["idleTicks"] = 0
    if _IsPlayer(riderId):
        _ridingClients.discard(riderId)
    _UpdateSeats(entityId, VehicleServer.GetVehicleId(entityId), state)
    _Defer(entityId)


def RequestChangeSeat(playerId, seat):
    """原作 changeSeat (Ctrl + 数字, 客户端输入见 P07): 换到目标座位, 与座位上的乘客交换, 双方提示新座位.

    :return: 是否换座成功
    """
    entityId = compFactory.CreateRide(playerId).GetEntityRider()
    state = VehicleServer.GetState(entityId)
    if state is None:
        return False
    vehicleId = VehicleServer.GetVehicleId(entityId)
    riders = _Riders(entityId)
    seats = state["SeatAssignments"]
    currentSeat = SeatLogic.SeatIndex(vehicleId, seats, playerId)
    if not isinstance(seat, int) or not 0 <= seat < SeatLogic.PassengerSpace(vehicleId) or currentSeat < 0 or currentSeat == seat:
        return False
    occupant = SeatLogic.PassengerInSeat(vehicleId, seats, riders, seat)
    oldSeats, seats = seats, dict(seats)
    seats[playerId] = seat
    if occupant is not None:
        seats[occupant] = currentSeat
    state["SeatAssignments"] = seats
    VehicleServer.Save(entityId, "SeatAssignments")
    _NotifySeats(entityId, oldSeats, seats)
    _Defer(entityId)
    FxServer.ActionBar(playerId, "immersive_aircraft.seat_selected", [seat + 1])
    if occupant is not None and _IsPlayer(occupant):
        FxServer.ActionBar(occupant, "immersive_aircraft.seat_selected", [currentSeat + 1])
    return True
