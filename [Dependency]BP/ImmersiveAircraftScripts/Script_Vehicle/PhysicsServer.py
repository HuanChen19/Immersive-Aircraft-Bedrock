# -*- coding: utf-8 -*-
"""载具物理服务端: 每个载具 tick 按原作 VehicleEntity.tick 的顺序跑物理 (公式在 PhysicsLogic), 用 SetMotion 交给引擎移动.

运动权威在服务端 (P01): 有没有驾驶员都由服务端计算, 引擎负责方块碰撞与 0.55 台阶; 碰撞结果在下一 tick 开头由位移得出.
座位校正 (SeatServer) 与驾驶输入校验 (InputServer) 在各自的 tick 监听里先跑, 所以 modMain 把本模块注册在它们之后.
EntityTickServerEvent 的载具白名单在 SeatServer 里加.
"""
import math
import random

from ..QuModLibs.Server import *
from .. import serverUtil
from ..Config import Aircraft as Config
from ..Script_Common import FxServer, MathLogic
from ..Script_Input import MouseFlightLogic
from ..Script_Settings import SettingsServer, StatsServer
from . import DamageServer, PhysicsLogic, SeatLogic, SeatServer, VehicleLogic, VehicleServer

_PLAYER = "minecraft:player"
_AIR = "minecraft:air"
_BUBBLE_COLUMN = "minecraft:bubble_column"
# 原版方块速度系数 (Block.getSpeedFactor), 未列出的为 1
_SPEED_FACTORS = {"minecraft:soul_sand": 0.4, "minecraft:honey_block": 0.4}
# 原版 getBlockSpeedFactor: 所在格是这些方块时只用它自己的系数, 不再看脚下
_OWN_SPEED_FACTOR = ("minecraft:water", "minecraft:flowing_water", _BUBBLE_COLUMN)
# 原版 Entity.getSwimSplashSound 的基岩对应声音
_SPLASH_SOUND = "random.splash"

_blockInfo = compFactory.CreateBlockInfo(levelId)
_blockState = compFactory.CreateBlockState(levelId)
_weatherComp = compFactory.CreateWeather(levelId)
_weather = []  # [下雨强度, 打雷强度], 第一次用时初始化


@Listen(Events.EntityTickServerEvent)
def EntityTickServerEvent(args):
    """原作 tick 顺序 (C/entity/VehicleEntity.java:546-661 及 AircraftEntity / EngineVehicle 在 super.tick() 前后的部分):
    上一 tick move 的后半段 (含碰撞伤害) -> AircraftEntity 前段 -> 驾驶员变化 -> 速度采样 -> baseTick 流体状态
    -> 助推计数 -> updateVelocity -> applyBoost -> updateController -> move -> 输入插值 -> 战斗飞艇炮塔 -> 乘客摆放
    -> 伤害的其余部分 (DamageServer.TickEnd: 受击摇晃衰减, 岩浆, 自动回血); EngineVehicle 的引擎部分在这些之后 (EngineServer).
    updateController 钩子经 Body 读上一 tick 的引擎功率, 设引擎目标."""
    # 函数内导入: 模块顶部导入会让 EngineServer 的 tick 监听先于本模块注册, 同一载具就变成先引擎后物理
    from . import EngineServer
    entityId = args["entityId"]
    state = VehicleServer.GetState(entityId)
    if state is None or state["dormant"]:
        return
    vehicleId = VehicleLogic.VehicleIdOf(args["identifier"])
    pos = compFactory.CreatePos(entityId).GetFootPos()
    dim = compFactory.CreateDimension(entityId).GetEntityDimensionId()
    rotComp = compFactory.CreateRot(entityId)
    yaw = rotComp.GetRot()[1]

    # 上一 tick move 的后半段 (原作在位移后立即做): 碰撞, 碰撞伤害 (撞毁则本 tick 结束), 方块效果, 气泡柱水花
    PhysicsLogic.Collide(state, pos)
    DamageServer.CollisionDamage(entityId, vehicleId, state, pos)
    if VehicleServer.GetState(entityId) is None:
        return
    surfaces, bubbleColumns, splashes = _ScanBlocks(vehicleId, pos, dim)
    PhysicsLogic.BlockEffects(state, bubbleColumns, _BlockSpeedFactor(pos, dim))
    for _ in range(splashes):
        _AboveBubbleColumn(dim, pos)

    state["tickCount"] += 1
    PhysicsLogic.SetYRot(state, yaw)
    riders, pilot, pilotIsPlayer = state["riders"], state["pilot"], state["pilotIsPlayer"]
    engine = EngineServer.TickEngine(vehicleId, state)
    minY = pos[1] + 0.001
    # 驾驶员头部偏航给四轴转向 (原作 getYHeadRot); 服务端 GetRot 即头部朝向
    body = PhysicsLogic.Body(vehicleId, state, VehicleLogic.UpgradeItems(vehicleId, state["Inventory"]), pos[1],
                             bool(riders), _Weather(dim), SettingsServer.Get, EngineServer.EnginePower(engine),
                             lambda target: EngineServer.SetEngineTarget(engine, target),
                             PhysicsLogic.FluidHeight(surfaces, minY), pilotIsPlayer,
                             None if pilot is None else compFactory.CreateRot(pilot).GetRot()[1])
    # AircraftEntity.tick 在 super.tick() 之前的部分
    PhysicsLogic.TickStart(body)
    # VehicleEntity.tick: 座位校正与驾驶输入校验已在 SeatServer / InputServer 里做过
    if pilot != state["previousPilot"]:
        PhysicsLogic.ResetInputs(state)
        state["previousPilot"] = pilot
    # tickPilot 的鼠标转向 (P26): 驾驶员上报了视线目标时, 按本 tick 的姿态与输入插值改写左右与推拉输入
    if state["steerTarget"] != (None, None):
        state["pilotInput"] = MouseFlightLogic.Steer(body)
    PhysicsLogic.SampleSpeed(state, pos)
    state["wasTouchingWater"], state["isInLava"] = PhysicsLogic.TouchingFluids(surfaces, minY)
    boosting = PhysicsLogic.TickBoost(state)
    body.Hook("updateVelocity")(body)
    if boosting:
        velocity = PhysicsLogic.ApplyBoost(body)
        # 原作火箭粒子只在运动权威方 (驾驶员本机) 生成; 驾驶员不是玩家时原作在服务端 addParticle, 没有效果
        if state["tickCount"] % 2 == 0 and pilotIsPlayer:
            FxServer.PlayerParticle(pilot, "firework", pos, velocity)
    body.Hook("updateController")(body)
    _Move(entityId, state, pos, body.Hook("defaultGravity")(body))
    # 引擎不保留载具的俯仰 (写入后下一 tick 读回 0, 实测), 俯仰只在状态里, 经 Sync 给客户端
    if state["yRot"] != yaw:
        rotComp.SetRot((0.0, state["yRot"]))
    PhysicsLogic.UpdateInputs(state)
    # 俯仰与翻滚量化到 1/16 度 (原作追踪器按 360/256 度同步俯仰, 但驾驶员本机是精确值; 那一档 1.4 度会让 P26 飞行 HUD 的
    # 俯仰变化率来回跳, 用户选定改细). 翻滚原作不同步, 这里一并同步给模型动画 (P22).
    # 流体高度给竹制浮筒飞机的水花 (原作客户端自己算), 量化到 1/32 格免得每 tick 发; 向上取整, 保留 > 0 的判断.
    # pressingInterpolatedX / Y / Z: 三个输入插值的平滑值, 给模型动画 (P22) 与飞艇螺旋桨转速 (EngineLogic.AirshipPropellerSpeed);
    # 原作只有驾驶员本机有值, 这里发给附近所有客户端, 量化到 1/16.
    # boosting: 客户端的 canBoost 只看剩余助推是否 > 0, 只发这个布尔值, 包只在助推开始与结束时发
    # onGround, windX / windZ: 模型的风扰与固定旋翼机机翼摆动 (P22, 原作各客户端渲染时自己算 getWindEffect, 着地时为 0), 量化到 1/16 度
    wind = PhysicsLogic.WindEffect(body) if not state["onGround"] else (0.0, 0.0)
    fields = {"xRot": round(state["xRot"] * 16.0) / 16.0, "roll": round(state["roll"] * 16.0) / 16.0,
              "fluidHeight": math.ceil(body.fluidHeight * 32.0) / 32.0, "boosting": state["boost"] > 0,
              "onGround": state["onGround"], "windX": round(wind[0] * 16.0) / 16.0, "windZ": round(wind[1] * 16.0) / 16.0}
    for axis in "XYZ":
        key = "pressingInterpolated" + axis
        fields[key] = round(state[key].GetSmooth() * 16.0) / 16.0
    # 战斗飞艇炮塔: 原作在整个 tick 之后更新, 只依赖物理之后的偏航, 提前到这里好让同一 tick 的乘客摆放用上;
    # 两个平滑值 (角度) 给模型动画 (P22), 量化到 1/16 度; 原作各客户端按炮手朝向自己算, 不同步
    if SeatLogic.HasTurret(vehicleId):
        SeatServer.TickTurret(vehicleId, state, riders)
        for key in ("turretYaw", "turretPitch"):
            fields[key] = round(state[key].GetSmooth() * 16.0) / 16.0
    VehicleServer.Sync(entityId, fields, True)
    SeatServer.PositionRiders(entityId, vehicleId, state, riders)
    state["idleTicks"] = state["idleTicks"] + 1 if PhysicsLogic.IsIdle(body, pos) else 0
    DamageServer.TickEnd(entityId, vehicleId, state)
    # 统计 (原作 tick 末尾, C/entity/VehicleEntity.java:655-660): 驾驶员是玩家时记距离 (厘米) 与时间
    if pilotIsPlayer:
        speed = MathLogic.Length(PhysicsLogic.SpeedVector(state))
        StatsServer.Add(pilot, "distance_total", int(math.floor(speed * 100.0 + 0.5)))
        StatsServer.Add(pilot, "time_in_aircraft", 1)


def _Move(entityId, state, pos, gravity):
    """原作 move(SELF, deltaMovement) 的前半段: 速度交给引擎 (引擎做方块碰撞与台阶), 记下位移, 预测终点与重力 (碰撞伤害用)."""
    velocity = state["deltaMovement"]
    compFactory.CreateActorMotion(entityId).SetMotion(velocity)
    state["movement"] = velocity
    state["prediction"] = MathLogic.Add(pos, velocity)
    state["gravity"] = gravity


def _ScanBlocks(vehicleId, pos, dim):
    """碰撞箱 (缩 0.001, 同原版 updateFluidHeightAndDoFluidPushing) 覆盖的方块.

    原版 checkInsideBlocks 的范围只缩 1e-7, 差别只在边界 0.001 内, 两者合用这一次扫描 (同一位置: 上次位移之后).

    :return: (各格流体 [(种类, 水面 y)], 上方不是空气的气泡柱的 drag_down 列表, 上方是空气的气泡柱个数)
    """
    width, height = Config.SIZES[vehicleId]
    surfaces, bubbleColumns, splashes = [], [], 0
    for block, fluid, surface in serverUtil.FluidSurfaces(pos, width, height, dim):
        surfaces.append((fluid, surface))
        if fluid == "water" and _BlockName(block, dim) == _BUBBLE_COLUMN:
            if _BlockName((block[0], block[1] + 1, block[2]), dim) == _AIR:
                splashes += 1
            else:
                bubbleColumns.append(bool(_blockState.GetBlockStates(block, dim).get("drag_down")))
    return surfaces, bubbleColumns, splashes


def _BlockName(pos, dim):
    # 载具能飞出建筑高度, 世界高度以外查不到方块
    block = _blockInfo.GetBlockNew(pos, dim)
    return block["name"] if block else _AIR


def _BlockSpeedFactor(pos, dim):
    """原作 getBlockSpeedFactor (C/entity/VehicleEntity.java:981-984) = min(1, 原版值): 所在格的系数; 所在格不是水或气泡柱
    且系数为 1 时取脚下 0.5 格处方块的系数 (原版按主支撑方块的 x z, 这里按载具中心)."""
    x, z = int(math.floor(pos[0])), int(math.floor(pos[2]))
    name = _BlockName((x, int(math.floor(pos[1])), z), dim)
    factor = _SPEED_FACTORS.get(name, 1.0)
    if factor == 1.0 and name not in _OWN_SPEED_FACTOR:
        factor = _SPEED_FACTORS.get(_BlockName((x, int(math.floor(pos[1] - 0.500001)), z), dim), 1.0)
    return min(1.0, factor)


def _AboveBubbleColumn(dim, pos):
    """原作 onAboveBubbleCol (C/entity/VehicleEntity.java:501-508): 不改速度, 只在载具位置附近冒水花, 1/20 概率播溅水声."""
    x, y, z = pos
    FxServer.Particle(dim, "splash", (x + random.random(), y + 0.7, z + random.random()))
    if random.randrange(20) == 0:
        FxServer.Sound(dim, _SPLASH_SOUND, pos, 1.0, 0.8 + 0.4 * random.random())


def _Weather(dim):
    """原作 level.getRainLevel(0) / getThunderLevel(0) (打雷强度再乘下雨强度); 下界与末地没有天气.

    基岩的强度只在变化事件里给出, 第一次用时先按是否下雨 / 打雷取 1 或 0.
    """
    if not _weather:
        _weather.extend((1.0 if _weatherComp.IsRaining() else 0.0, 1.0 if _weatherComp.IsThunder() else 0.0))
    if dim in (1, 2):
        return 0.0, 0.0
    return _weather[0], _weather[1] * _weather[0]


@Listen("OnRainLevelChangeServerEvent")
def OnRainLevelChangeServerEvent(args):
    _Weather(0)
    _weather[0] = args["newLevel"]


@Listen("OnLightningLevelChangeServerEvent")
def OnLightningLevelChangeServerEvent(args):
    _Weather(0)
    _weather[1] = args["newLevel"]


@Listen(Events.EntityStopRidingEvent)
def EntityStopRidingEvent(args):
    """原作下车命令 (C/network/c2s/CommandMessage.java:49-56): 玩家驾驶员下车时 chill. 原作还把速度设为驾驶员客户端的速度,
    这里速度本来就在服务端, 不需要."""
    state = VehicleServer.GetState(args["rideId"])
    if state is not None and state["SeatAssignments"].get(args["id"]) == 0 \
            and compFactory.CreateEngineType(args["id"]).GetEngineTypeStr() == _PLAYER:
        PhysicsLogic.Chill(state)
