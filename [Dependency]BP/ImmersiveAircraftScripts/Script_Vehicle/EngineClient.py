# -*- coding: utf-8 -*-
"""引擎客户端 (原作 EngineVehicle 的客户端部分): 每个客户端给本端显示着的载具模拟引擎表现: 功率, engineSpinUpStrength,
引擎声与启动音, 螺旋桨转角 engineRotation, 警告计数; 另提供烟雾 EmitSmokeParticle (由 P12~P16 调用).

同原作客户端按同步数据自己算, 输入是服务端经 VehicleServer.Sync 同步的字段 (VehicleClient.Get): engineTarget,
fuelUtilization 与 fuelLow (服务端算好的最终值, 已含创造模式与 fuelConsumption = 0 的规则), wasTouchingWater,
engineSteps (功率插值步数 = 反应速度 / acceleration 属性). 原作在载具 tick 里做, 这里用 20 Hz 计时器 (与服务端 tick 不对齐),
本端没有载具时不跑. 这个计时器也是载具的客户端 tick: 速度采样之后先跑 DamageClient.Tick (原作 VehicleEntity.tick 的末尾部分) 与 TrailClient.Tick (尾迹),
最后跑各载具子类 tick 的客户端部分 (_VEHICLE_TICKS: 烟雾, 水花, 固定旋翼机的动作栏).
"""
import math
import random
import time

from ..QuModLibs.Client import *
from ..Config import Aircraft as Config
from ..Script_Common import FxClient, MathLogic
from ..Script_Render import TrailClient
from . import DamageClient, EngineLogic, PhysicsLogic, SeatClient, VehicleClient, VehicleLogic

# 原版维度类型的最低高度 (原版知识): 主世界 -64, 下界与末地 0; 网易自定义维度没有查询接口, 按 0
_MIN_Y = {0: -64}

_engines = {}  # 实体 id -> 引擎表现状态 (见 _NewEngine)
_timer = None
# 每个载具每 tick 跑完之后调用 fn(实体 id, 表现状态) (P22 的动画变量); 载具不在本端了调用 fn(实体 id, None)
TICK_LISTENERS = []
_TICK = 0.05
_tickTime = 0.0  # 上次计时器 tick 的墙钟时间 (TickAlpha)


def _NewEngine(vehicleId):
    """键名同原作字段, 另有: engineTarget 上一 tick 看到的引擎目标 (判断启动, 固定旋翼机判断到 1); tickCount / lastPos / secondLastPos 供
    PhysicsLogic.SpeedVector (原作 getSpeedVector, 客户端按自己的 tick 采样); 警告的键见 EngineLogic.NewWarnings;
    损坏表现的键见 DamageClient.NewState."""
    engine = {"vehicleId": vehicleId, "enginePower": MathLogic.InterpolatedFloat(20.0), "engineSpinUpStrength": 0.0,
              "engineSound": 0.0, "engineRotation": MathLogic.InterpolatedFloat(), "engineTarget": 0.0,
              "tickCount": 0, "lastPos": (0.0, 0.0, 0.0), "secondLastPos": (0.0, 0.0, 0.0)}
    engine.update(EngineLogic.NewWarnings())
    engine.update(DamageClient.NewState())
    engine.update(TrailClient.NewState())
    return engine


@Listen(Events.AddEntityClientEvent)
def AddEntityClientEvent(args):
    global _timer
    vehicleId = VehicleLogic.VehicleIdOf(args["engineTypeStr"])
    if vehicleId:
        _engines[args["id"]] = _NewEngine(vehicleId)
        if _timer is None:
            _timer = GameComp.AddRepeatedTimer(_TICK, _Tick)


@Listen(Events.RemoveEntityClientEvent)
def RemoveEntityClientEvent(args):
    global _timer
    if _engines.pop(args["id"], None) is None:
        return
    for listener in TICK_LISTENERS:
        listener(args["id"], None)
    if not _engines:
        GameComp.CancelTimer(_timer)
        _timer = None


def GetEngine(entityId):
    """本端显示着的载具的表现状态 (引擎, 警告, 损坏与受击摇晃; 供 P22 / P25 / P26 读, 键见 _NewEngine), 没有为 None."""
    return _engines.get(entityId)


def EnginePower(entityId):
    """原作 getEnginePower (客户端): 本端模拟的功率平滑值 * sqrt(同步来的燃料利用率); 载具不在本端时为 0."""
    engine = _engines.get(entityId)
    if engine is None:
        return 0.0
    return EngineLogic.EnginePower(engine["enginePower"].GetSmooth(), VehicleClient.Get(entityId, "fuelUtilization", 0.0))


def TickAlpha():
    """距上次载具计时器 tick 的比例 (0..1), 即原作渲染时的 tickDelta; 给逐帧插值用 (P22 动画变量, P23 乘员倾斜)."""
    return min(1.0, (time.time() - _tickTime) / _TICK)


def _Tick():
    global _tickTime
    _tickTime = time.time()
    minY = _MIN_Y.get(GameComp.GetCurrentDimension(), 0)
    for entityId, engine in _engines.items():
        _TickEngine(entityId, engine, minY)


def _TickEngine(entityId, engine, minY):
    """原作 VehicleEntity.tick 的速度采样与损坏表现, 再是 EngineVehicle.tick 的客户端部分 (C/entity/EngineVehicle.java:125-198)."""
    vehicleId = engine["vehicleId"]
    hooks = EngineLogic.HOOKS[vehicleId]
    pos = compFactory.CreatePos(entityId).GetFootPos()
    if pos is None:  # 实体已不在本端却没收到 RemoveEntityClientEvent (重载世界后见过), 按移除处理
        RemoveEntityClientEvent({"id": entityId})
        return
    engine["tickCount"] += 1
    PhysicsLogic.SampleSpeed(engine, pos)
    DamageClient.Tick(entityId, engine, pos)
    if Config.AIRCRAFT[vehicleId].get("trails") and TrailClient.NeedsTick(entityId, engine, pos):  # 原作在 super.tick() 之前记录, 用的是上一 tick 的螺旋桨转角
        TrailClient.Tick(entityId, engine, _Transform(entityId, pos), _Velocity(entityId))
    center = (pos[0], pos[1] + Config.SIZES[vehicleId][1] * 0.5, pos[2])
    target = VehicleClient.Get(entityId, "engineTarget", 0.0)
    # 原作 setEngineTarget 在驾驶员客户端设目标时: 目标从 0 变为正值且有燃料就播启动音
    if engine["engineTarget"] == 0 and target > 0 and VehicleClient.Get(entityId, "fuelUtilization", 0.0) > 0 \
            and SeatClient.LocalSeat(entityId) == 0:
        FxClient.PlaySound(hooks["engineStartSound"], center, 1.5, hooks["enginePitch"])
    EngineLogic.TickPower(engine["enginePower"], VehicleClient.Get(entityId, "engineSteps", 20.0), target,
                          VehicleClient.Get(entityId, "wasTouchingWater", False), hooks["worksUnderWater"])
    engine["engineSpinUpStrength"] = EngineLogic.SpinUp(engine["engineSpinUpStrength"], engine["enginePower"])
    power = EnginePower(entityId)
    rotation = engine["engineRotation"]
    rotation.Update(math.fmod(rotation.value + hooks["propellerSpeed"](
        power, VehicleClient.Get(entityId, "pressingInterpolatedZ", 0.0)), 1000.0))
    engine["engineSound"], play = EngineLogic.EngineSound(engine["engineSound"], power,
                                                          VehicleClient.Get(entityId, "fuelLow", False), random.randrange)
    if play:
        FxClient.PlaySound(hooks["engineSound"], center, min(1.0, hooks["engineVolume"] + engine["engineSpinUpStrength"]),
                           (random.random() * 0.1 + 0.95) * hooks["enginePitch"])
    EngineLogic.HandleWarnings(engine, power, PhysicsLogic.SpeedVector(engine)[1], pos[1], minY,
                               VehicleClient.Get(entityId, "VehicleHealth", 1.0))
    # 各载具 tick 在 super.tick() 之后的部分 (engineTarget 此时仍是上一 tick 看到的)
    vehicleTick = _VEHICLE_TICKS.get(vehicleId)
    if vehicleTick:
        vehicleTick(entityId, engine)
    engine["engineTarget"] = target
    for listener in TICK_LISTENERS:
        listener(entityId, engine)


def _Transform(entityId, pos):
    """原作 getVehicleTransform: 偏航取引擎的, 俯仰与翻滚取服务端同步来的."""
    return VehicleLogic.VehicleTransform(pos, compFactory.CreateRot(entityId).GetRot()[1],
                                         VehicleClient.Get(entityId, "xRot", 0.0), VehicleClient.Get(entityId, "roll", 0.0))


def _Velocity(entityId):
    """原作 getDeltaMovement; 客户端 GetMotion 是引擎插值后每 tick 的显示位移 (格 / tick, 实测)."""
    return compFactory.CreateActorMotion(entityId).GetMotion() or (0.0, 0.0, 0.0)


def EmitSmokeParticle(entityId, x, y, z, nx, ny, nz):
    """原作 emitSmokeParticle (C/entity/EngineVehicle.java:347-370), 发射点与频率由 P12~P16 的客户端 tick 决定:
    载具在 32 格内且功率 > 0.05 时, 在载具局部坐标 (x, y, z) 处沿局部方向 (nx, ny, nz) 冒 1 + engineSpinUpStrength * 4
    (向上取整) 个烟, 每个以 engineSpinUpStrength * 0.1 的概率改为速度减半的小火焰; 粒子速度都再加上载具速度."""
    if EnginePower(entityId) <= 0.05:  # 载具不在本端时为 0
        return
    engine = _engines[entityId]
    pos = compFactory.CreatePos(entityId).GetFootPos()
    if not FxClient.InParticleRange(pos):
        return
    transform = _Transform(entityId, pos)
    origin = MathLogic.AffineTransform(transform, (x, y, z))
    direction = MathLogic.MatTransform(transform[0], (nx, ny, nz))
    velocity = _Velocity(entityId)
    strength = engine["engineSpinUpStrength"]
    for _ in range(int(math.ceil(1 + strength * 4))):
        if random.random() < strength * 0.1:
            FxClient.PlayParticle("small_flame", origin, MathLogic.Add(MathLogic.Scale(direction, 0.5), velocity))
        else:
            FxClient.PlayParticle("smoke", origin, MathLogic.Add(direction, velocity))


def _EmitSplashParticle(entityId, engine, x, y, z):
    """原作 BambooHopperEntity.emitSplashParticle (C/entity/BambooHopperEntity.java:92-107): 载具在 32 格内时,
    按 min(100, |速度向量| * 20) 递减计数, 每次以 计数 > 随机数 的条件在局部 (x +- 0.5, y, z - 0..1) 处各冒一个气泡和水花.
    原作的速度参数 nx, ny, nz 在唯一的调用处都是 0, 这里省掉."""
    pos = compFactory.CreatePos(entityId).GetFootPos()
    if not FxClient.InParticleRange(pos):
        return
    transform = _Transform(entityId, pos)
    length = min(100.0, MathLogic.Length(PhysicsLogic.SpeedVector(engine)) * 20.0)
    while length > 1.0:
        length -= 1.0
        if length > random.random():
            p = MathLogic.AffineTransform(transform, (x + (random.random() - 0.5), y, z - random.random()))
            FxClient.PlayParticle("bubble", p)
            FxClient.PlayParticle("splash", p)


def _BiplaneTick(entityId, engine):
    """原作 BiplaneEntity.tick (C/entity/BiplaneEntity.java:26-34): 两侧排气口按 tickCount 奇偶交替冒烟."""
    side = -1.0 if engine["tickCount"] % 2 == 0 else 1.0
    EmitSmokeParticle(entityId, 0.325 * side, 0.5, 0.8, 0.2 * side, 0.0, 0.0)


def _BambooHopperTick(entityId, engine):
    """原作 BambooHopperEntity.tick (C/entity/BambooHopperEntity.java:33-43): 两侧冒烟; 流体高度 > 0 时两侧冒水花与气泡.
    流体高度原作客户端自己算, 这里用服务端同步的 (量化到 1/32 格, 见 PhysicsServer)."""
    EmitSmokeParticle(entityId, 3.4375, 1.125, -0.25, 0.0, 0.0, -0.2)
    EmitSmokeParticle(entityId, -3.4375, 1.125, -0.25, 0.0, 0.0, -0.2)
    fluid = VehicleClient.Get(entityId, "fluidHeight", 0.0)
    if fluid > 0.0:
        _EmitSplashParticle(entityId, engine, 3.4375, fluid, -0.5)
        _EmitSplashParticle(entityId, engine, -3.4375, fluid, -0.5)


def _AirshipTick(entityId, engine):
    """原作 AirshipEntity.tick (C/entity/AirshipEntity.java:66-82): 功率 > 0.01 且载具在 32 格内时, 每 2 tick 在局部
    ((rand - 0.5) * 0.4, 0.8, -0.8) 处冒 1 个烟, 速度即载具速度 (直接 addParticle, 不走 emitSmokeParticle, 没有小火焰)."""
    if engine["tickCount"] % 2 or EnginePower(entityId) <= 0.01:
        return
    pos = compFactory.CreatePos(entityId).GetFootPos()
    if FxClient.InParticleRange(pos):
        origin = MathLogic.AffineTransform(_Transform(entityId, pos), ((random.random() - 0.5) * 0.4, 0.8, -0.8))
        FxClient.PlayParticle("smoke", origin, _Velocity(entityId))


def _GyrodyneTick(entityId, engine):
    """原作 GyrodyneEntity.updateEnginePowerTooltip 与引擎目标到 1 时的提示 (C/entity/GyrodyneEntity.java:44-48, 65-72).
    原作在驾驶员客户端的 updateController 里显示; 这里由本地玩家是驾驶员的客户端按同步来的引擎目标显示: 目标 < 1 且
    燃料利用率 (饱食度 > 5) > 0 时每 tick 显示百分比 (四舍五入), 目标从 < 1 变成 1 时提示一次."""
    if SeatClient.LocalSeat(entityId) != 0:
        return
    target = VehicleClient.Get(entityId, "engineTarget", 0.0)
    if target < 1.0:
        if VehicleClient.Get(entityId, "fuelUtilization", 0.0) > 0:
            FxClient.ShowActionBar("immersive_aircraft.gyrodyne_target", (int(target * 100.0 + 0.5),))
    elif engine["engineTarget"] < 1.0:
        FxClient.ShowActionBar("immersive_aircraft.gyrodyne_target_reached")


# 载具 id -> 原作子类 tick 在 super.tick() 之后的客户端部分, fn(实体 id, 表现状态)
_VEHICLE_TICKS = {"biplane": _BiplaneTick, "bamboo_hopper": _BambooHopperTick, "airship": _AirshipTick,
                  "cargo_airship": _AirshipTick, "warship": _AirshipTick, "gyrodyne": _GyrodyneTick}
