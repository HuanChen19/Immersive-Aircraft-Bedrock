# -*- coding: utf-8 -*-
"""模型动画变量客户端 (原作各载具与武器的 setAnimationVariables, 以及渲染器里的姿态, 摇晃, 风扰, 损伤染色, 武器显隐):
给每个本端显示着的载具写 Molang 变量 (query.mod.immersive_aircraft_<名>, 名字见 Config/Render.py).

EngineClient 的 20 Hz 载具计时器每 tick 跑完调用 _Tick: 插值类变量写上一 tick 与这一 tick 两个值 (<名>_prev, <名>),
其余写当前值, 只写变了的. 每帧 (GameRenderTickEvent) 给前后两个值还不同的载具写 alpha = EngineClient.TickAlpha() (原作 tickDelta);
实体 pre_animation 按它插值, 再算时间噪声等 (RP/entity/immersive_aircraft/*.entity.json, 由 .AGENT/tools/gen_anim_render.py 生成).
"""
import math

from ..QuModLibs.Client import *
from ..Config import Dye as DyeConfig, Render as Config, Weapon as WeaponConfig
from ..Script_Common import MathLogic
from ..Script_Inventory import InventoryClient
from ..Script_Vehicle import EngineClient, PhysicsLogic, SeatClient, SeatLogic, VehicleClient, VehicleLogic
from ..Script_Weapon import WeaponClient, WeaponLogic
from . import CameraClient

_PREFIX = DyeConfig.QUERY_PREFIX
_QUADROCOPTER = "quadrocopter"
# 武器物品 id -> weapon_<k> 的值; 旋转挂点的武器 (旋转炮, 望远镜) 才有转角
_WEAPON_INDEX = dict((Config.WEAPON_NAMESPACE + name, i + 1) for i, name in enumerate(Config.WEAPON_MODELS))
_ROTATING = frozenset(name for name in _WEAPON_INDEX if WeaponConfig.WEAPONS[name]["mount"] == "ROTATING")
# RotationalManager.screenToGlobal 没有操作者时的方向
_NO_OPERATOR = (0.0, 0.0, -1.0)

_viewComp = compFactory.CreatePlayerView(levelId)
_entities = {}  # 实体 id -> (QueryVariable 组件, {变量名: 已写的值}, {插值变量名: 这一 tick 的值})
_moving = {}  # _entities 里要逐帧写 alpha 的: 有插值变量前后值不同, 或正在受击摇晃 (动画直接用 alpha)
# 前后值相差不到它时插不插值看不出来 (平滑值收敛到相等要很久)
_LERP_EPSILON = 1.0e-5


def _Register():
    query = compFactory.CreateQueryVariable(levelId)
    names = [Config.FRAME_VARIABLE] + list(Config.TICK_VARIABLES)
    lerped = list(Config.LERPED_VARIABLES) + ["w%d_%d_%s" % (k, i, axis) for k in range(Config.MAX_WEAPON_SLOTS)
                                              for i in range(Config.MAX_ROTATING_MOUNTS) for axis in Config.ROTATION_AXES]
    names += lerped + [name + "_prev" for name in lerped] + ["weapon_%d" % k for k in range(Config.MAX_WEAPON_SLOTS)]
    for name in names:
        query.Register(_PREFIX + name, 1.0 if name in ("health", "on_ground", "hurt_dir") else 0.0)


def _Tick(entityId, engine):
    """EngineClient.TICK_LISTENERS: 载具的这一 tick 跑完 (engine 为 None 时载具已不在本端)."""
    if engine is None:
        _moving.pop(entityId, None)
        # 只在真的摘掉最后一架时取消逐帧监听
        if _entities.pop(entityId, None) is not None and not _entities:
            UnListenForEvent(Events.GameRenderTickEvent, None, _OnAnimFrame)
        return
    entry = _entities.get(entityId)
    if entry is None:
        if not _entities:
            ListenForEvent(Events.GameRenderTickEvent, None, _OnAnimFrame)
        entry = _entities[entityId] = (compFactory.CreateQueryVariable(entityId), {}, {})
    comp, written, current = entry
    lerped, values = _Values(entityId, engine)
    # 上一 tick 没算的插值变量 (武器刚放进槽) 不从很久以前的值转过来
    for name in [name for name in current if name not in lerped]:
        del current[name]
    for name, value in lerped.items():
        values[name + "_prev"] = current.get(name, value)
        values[name] = current[name] = value
    if values["hurt_time"] > 0 or any(abs(values[name] - values[name + "_prev"]) > _LERP_EPSILON for name in lerped):
        _moving[entityId] = entry
        # 新的一对值从这一 tick 开始插; 这一帧的 alpha 若已在本 tick 之前写过, 不归零会先跳到新值再退回
        values[Config.FRAME_VARIABLE] = 0.0
    else:
        _moving.pop(entityId, None)
    for name, value in values.items():
        if written.get(name) != value:
            written[name] = value
            comp.Set(_PREFIX + name, value)


def _OnAnimFrame(*_):
    """每帧 (GameRenderTickEvent): _moving 里的载具写插值比例. 函数名要在所有逐帧监听里唯一 (QuModLibs 按函数名去重)."""
    alpha = EngineClient.TickAlpha()
    for comp, written, _ in _moving.values():
        if written.get(Config.FRAME_VARIABLE) != alpha:
            written[Config.FRAME_VARIABLE] = alpha
            comp.Set(_PREFIX + Config.FRAME_VARIABLE, alpha)


def _Number(entityId, key, default):
    """同步来的数字字段; 客户端可经服务端转发伪造同步 (VehicleClient 只校验大类), 不是数字时用默认值."""
    value = VehicleClient.Get(entityId, key, default)
    return value if isinstance(value, (int, long, float)) else default


def _Values(entityId, engine):
    """(插值变量, 当前值变量); 同步来的字段见 VehicleServer.Sync 的调用处, 引擎与受击摇晃见 EngineClient / DamageClient."""
    vehicleId = engine["vehicleId"]
    lerped = {"pitch": _Number(entityId, "xRot", 0.0), "roll": _Number(entityId, "roll", 0.0),
              "engine_rotation": engine["engineRotation"].valueSmooth,
              "pressing_x": _Number(entityId, "pressingInterpolatedX", 0.0),
              "pressing_y": _Number(entityId, "pressingInterpolatedY", 0.0),
              "pressing_z": _Number(entityId, "pressingInterpolatedZ", 0.0)}
    values = {"health": _Number(entityId, "VehicleHealth", 1.0), "hurt_time": engine["hurtTime"], "hurt_damage": engine["damage"],
              "hurt_dir": _Number(entityId, "hurtDir", 1), "wind_x": _Number(entityId, "windX", 0.0),
              "wind_z": _Number(entityId, "windZ", 0.0), "on_ground": 1.0 if VehicleClient.Get(entityId, "onGround", True) else 0.0}
    if vehicleId == _QUADROCOPTER:
        # QuadrocopterEntityRenderer: 抖动幅度与 engine_0 / engine_1 交替都看 enginePower.getSmooth()
        power = engine["enginePower"].valueSmooth
        values["engine_power"] = power
        values["engine_frame"] = engine["tickCount"] % 2 if power > 0.01 else 0
    hasWeapons = _Weapons(entityId, vehicleId, lerped, values)
    if SeatLogic.HasTurret(vehicleId):
        # WarshipEntity.setAnimationVariables; 炮塔的槽号与挂点号都是 -1, Cooldown 里挂点号按 0
        speed = PhysicsLogic.SpeedVector(engine)
        lerped["turret_yaw"] = _Number(entityId, "turretYaw", 0.0)
        lerped["turret_pitch"] = _Number(entityId, "turretPitch", 0.0)
        values["turret_cooldown"] = WeaponClient.Cooldown(entityId, WeaponConfig.TURRET_SLOT, 0)
        values["chest"] = max(0.0, speed[1])
        values["net_scale"] = 0.005 + MathLogic.Length(speed) * 0.05
        values["has_weapons"] = 1.0 if hasWeapons else 0.0
    return lerped, values


def _Weapons(entityId, vehicleId, lerped, values):
    """各武器槽画哪种武器 (weapon_<k>, 0 为不画) 与旋转挂点的转角 (RotaryCannon / Telescope 的 tick 里 pointTo, 各客户端按操作者朝向算;
    原作不论画不画都算, 所以第一人称隐藏时照算).

    :return: 是否有武器实例 (原作 weapons 非空, 战斗飞艇气囊据此不摆动)
    """
    # InventoryVehicleRenderer: blocking 挂点在本地玩家坐在这架载具上且第一人称时不画
    firstPersonPassenger = SeatClient.LocalSeat(entityId) >= 0 and _viewComp.GetPerspective() == 0
    hasWeapons = False
    rotation = None
    for k, slot in enumerate(WeaponLogic.WeaponSlots(vehicleId)):
        item = InventoryClient.Item(entityId, slot)
        name = item["newItemName"] if item else None
        index = _WEAPON_INDEX.get(name, 0)
        mounts = WeaponLogic.Mounts(vehicleId, slot, name) if index else []
        hasWeapons = hasWeapons or bool(mounts)
        hidden = firstPersonPassenger and bool(mounts) and WeaponLogic.MountBlocking(vehicleId, k, name)
        values["weapon_%d" % k] = index if mounts and not hidden else 0
        if name not in _ROTATING or not mounts:
            continue
        if rotation is None:
            rotation = VehicleLogic.NormalTransform(compFactory.CreateRot(entityId).GetRot()[1], lerped["pitch"], lerped["roll"])
        direction = _OperatorDirection(entityId, vehicleId, k)
        for i, mount in enumerate(mounts):
            yaw, pitch = WeaponLogic.PointTo(direction, rotation, mount)
            lerped["w%d_%d_yaw" % (k, i)] = math.degrees(yaw)
            lerped["w%d_%d_pitch" % (k, i)] = math.degrees(pitch)
            lerped["w%d_%d_roll" % (k, i)] = math.degrees(WeaponClient.Roll(entityId, slot, i, item))
    return hasWeapons


def _OperatorDirection(entityId, vehicleId, weaponIndex):
    """RotationalManager.screenToGlobal: 操作者 (getGunner) 视线的世界方向; 没有操作者时为 (0, 0, -1).
    本地玩家用自己的瞄准朝向 (CameraClient.AimRotation, 同开火方向), 别人用服务端同步的 seatRiders 找到实体再读朝向."""
    occupied = int(_Number(entityId, "occupiedSeats", 0))
    seat = WeaponLogic.OperatorSeat(vehicleId, weaponIndex, occupied)
    if not occupied >> seat & 1:
        return _NO_OPERATOR
    if SeatClient.LocalSeat(entityId) == seat:
        return WeaponLogic.ScreenToGlobal(*CameraClient.AimRotation())
    riders = VehicleClient.Get(entityId, "seatRiders", None)
    operator = riders.get(str(seat)) if isinstance(riders, dict) else None
    rot = compFactory.CreateRot(operator).GetRot() if isinstance(operator, basestring) else None
    return WeaponLogic.ScreenToGlobal(rot[0], rot[1]) if rot else _NO_OPERATOR


_Register()
EngineClient.TICK_LISTENERS.append(_Tick)
