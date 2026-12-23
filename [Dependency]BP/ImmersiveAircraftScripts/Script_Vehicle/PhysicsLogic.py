# -*- coding: utf-8 -*-
"""载具通用物理 (双端共用, 不依赖引擎): 原作 AircraftEntity / Rotorcraft 的物理, InventoryVehicleEntity.applyFriction,
VehicleEntity.tick 与原版 Entity.move 的相关部分. 调用顺序见 PhysicsServer.

函数就地修改 Body.state (VehicleServer 的状态). 子类差异走 HOOKS (载具 id -> 钩子表, 对应原作子类重写的方法):
AircraftEntity, Rotorcraft, AirplaneEntity 是各类的默认实现, P12~P16 往各自载具的表里填, 要调父类实现时直接调本模块的同名函数.
原作 useAirplaneControls 即 VehicleLogic.IsAirplane.
"""
import math

from ..Config import Aircraft
from ..Script_Common import MathLogic
from . import VehicleLogic


class Body(object):
    """一个载具在一个 tick 里的物理上下文, 相当于原作物理方法里的 this."""

    def __init__(self, vehicleId, state, upgrades, y, hasPassengers, weather, setting,
                 enginePower=0.0, setEngineTarget=None, fluidHeight=0.0, pilotIsPlayer=False, pilotHeadYaw=None):
        """
        :param state: VehicleServer 的状态 dict, 就地修改; 当前引擎目标读 state["engineTarget"]
        :param upgrades: 升级槽物品 id 列表 (VehicleLogic.UpgradeItems)
        :param float y: 脚底 y (原作 getY, 即上一次位移之后的位置)
        :param bool hasPassengers: 原作 isVehicle
        :param weather: (下雨强度, 打雷强度), 原作 level.getRainLevel(0) / getThunderLevel(0)
        :param setting: 读世界级配置的函数 (服务端传 SettingsServer.Get)
        :param float enginePower: 原作 getEnginePower; 物理在引擎更新之前, 是上一 tick 的功率 (服务端传 EngineServer.EnginePower)
        :param setEngineTarget: 原作 setEngineTarget, fn(目标), 由它判断燃料并写 state["engineTarget"] (服务端传 EngineServer.SetEngineTarget)
        :param float fluidHeight: 本 tick 的流体高度 (FluidHeight), 原作 BambooHopperEntity 按 tickCount 缓存的 getFluidHeight
        :param bool pilotIsPlayer: 驾驶员是玩家, 即原作 canTurnOnEngine(getControllingPassenger()) (C/entity/VehicleEntity.java:1080-1082)
        :param pilotHeadYaw: 驾驶员的头部偏航 (原作 pilot.getYHeadRot), 没有驾驶员为 None
        """
        self.vehicleId = vehicleId
        self.state = state
        self.upgrades = upgrades
        self.y = y
        self.hasPassengers = hasPassengers
        self.weather = weather
        self.setting = setting
        self.enginePower = enginePower
        self.setEngineTarget = setEngineTarget
        self.fluidHeight = fluidHeight
        self.pilotIsPlayer = pilotIsPlayer
        self.pilotHeadYaw = pilotHeadYaw

    def Stat(self, name):
        """原作 getProperties().get."""
        return VehicleLogic.GetStat(self.vehicleId, name, self.upgrades)

    def Additive(self, name):
        """原作 getProperties().getAdditive."""
        return VehicleLogic.GetAdditive(self.vehicleId, name, self.upgrades)

    def Hook(self, name):
        return HOOKS[self.vehicleId][name]


# ---------- 角度 ----------


def SetXRot(state, pitch):
    """原作 VehicleEntity.setXRot: 规范到 [-180, 180); 非有限值同原版 Entity.setXRot 丢弃."""
    if MathLogic.IsFinite(pitch):
        state["xRot"] = pitch - math.floor((pitch + 180.0) / 360.0) * 360.0


def SetYRot(state, yaw):
    """原版 Entity.setYRot: 不规范范围, 非有限值丢弃."""
    if MathLogic.IsFinite(yaw):
        state["yRot"] = yaw


# ---------- tick 各段 (顺序见 PhysicsServer) ----------


def Collide(state, pos):
    """原版 Entity.move 位移之后的碰撞部分 (原版知识), 在下一 tick 开头补做: 实际位置与预测位置 (上次位移起点 + 写入的速度)
    逐轴比较, 差超过容差的轴算被挡; 被挡的轴速度清零 (水平同 move, 竖直同 Block.updateEntityAfterFallOn 的默认实现),
    竖直被挡且向下移动即着地.

    :param pos: 引擎移动后的脚底位置
    """
    movement, prediction = state["movement"], state["prediction"]
    if movement is None:
        return
    # 引擎坐标是单精度: 容差 = 1e-4 + 约 4 个单精度最小间隔
    hit = [abs(pos[i] - prediction[i]) > 1e-4 + abs(pos[i]) * 4.8e-7 for i in range(3)]
    # 有玩家骑乘时引擎偶尔把载具沿侧向挪 0.05~0.1 格 (P12 实测, 与写入的速度反向): 水平轴只有实际位移没走完
    # (与写入的位移同向且更短) 才算被方块挡住; 其余偏差认引擎的位置, 不计入碰撞量
    for i in (0, 2):
        actual = movement[i] + pos[i] - prediction[i]
        if hit[i] and not (movement[i] * actual >= 0 and abs(actual) < abs(movement[i])):
            hit[i] = False
    # 竖直轴: 玩家驾驶的载具离地上升时, 引擎偶尔沿上升方向多挪 0.1~0.3 格 (P14 实测), 走过头不是被挡;
    # 向下写入却上移是上台阶, 同原版仍算竖直碰撞
    actual = movement[1] + pos[1] - prediction[1]
    if hit[1] and movement[1] * actual > 0 and abs(actual) > abs(movement[1]):
        hit[1] = False
    state["prediction"] = tuple(prediction[i] if hit[i] else pos[i] for i in range(3))
    state["horizontalCollision"] = hit[0] or hit[2]
    state["verticalCollision"] = hit[1]
    state["onGround"] = hit[1] and movement[1] < 0
    v = state["deltaMovement"]
    state["deltaMovement"] = tuple(0.0 if hit[i] else v[i] for i in range(3))


def BlockEffects(state, bubbleColumns, speedFactor):
    """move 末尾与 tick 里的方块效果 (原版知识): 两次 checkInsideBlocks (move 内一次, 原作 tick 里又调一次) 各让每个气泡柱方块
    推一次竖直速度 (原版 Entity.onInsideBubbleColumn: 向下的柱 max(-0.3, vy - 0.03), 向上的 min(0.7, vy + 0.06));
    中间水平速度乘方块速度系数 (原作 getBlockSpeedFactor 已取 min(1, 原版值)).

    :param bubbleColumns: 箱内上方不是空气的气泡柱方块的 drag_down 列表 (上方是空气的走原作 onAboveBubbleCol, 只播水花)
    """
    vx, vy, vz = state["deltaMovement"]
    for _ in range(2):
        for down in bubbleColumns:
            vy = max(-0.3, vy - 0.03) if down else min(0.7, vy + 0.06)
    state["deltaMovement"] = (vx * speedFactor, vy, vz * speedFactor)


def TouchingFluids(surfaces, minY):
    """原版 updateFluidHeightAndDoFluidPushing 的判定部分 (原版知识, 水流推力不移植).

    :param surfaces: 碰撞箱 (缩 0.001) 覆盖的各格流体 [(种类 water / lava, 水面 y)]
    :param minY: 缩过的箱底
    :return: (wasTouchingWater 水面不低于箱底, isInLava 岩浆高出箱底的高度 > 0)
    """
    water, lava = False, 0.0
    for fluid, surface in surfaces:
        if surface >= minY:
            if fluid == "water":
                water = True
            else:
                lava = max(lava, surface - minY)
    return water, lava > 0.0


def FluidHeight(surfaces, minY):
    """原作 BambooHopperEntity.calculateFluidHeight (C/entity/BambooHopperEntity.java:55-90): 水与岩浆都算,
    水面不低于箱底的格里取 水面 - 箱底 的最大值, 没有为 0.

    :param surfaces: 同 TouchingFluids
    :param minY: 缩过的箱底
    """
    height = 0.0
    for _, surface in surfaces:
        if surface >= minY:
            height = max(height, surface - minY)
    return height


def TickStart(body):
    """原作 AircraftEntity.tick 在 super.tick() 之前的部分 (C/entity/AircraftEntity.java:71-104, 尾迹见 P24):
    翻滚 (着地衰减, 空中按左右输入), 速度有 NaN 时清零, inWaterLevel 按上一 tick 是否接触水 +-0.05."""
    s = body.state
    if s["onGround"]:
        s["roll"] *= 0.9
    else:
        s["roll"] = -s["pressingInterpolatedX"].GetSmooth() * body.Stat("rollFactor") * (1.0 - s["inWaterLevel"])
    if any(math.isnan(c) for c in s["deltaMovement"]):
        s["deltaMovement"] = (0.0, 0.0, 0.0)
    if s["wasTouchingWater"]:
        s["inWaterLevel"] = min(1.0, s["inWaterLevel"] + 0.05)
    else:
        s["inWaterLevel"] = max(0.0, s["inWaterLevel"] - 0.05)


# 停放休眠: 连续这么多 tick 稳定后开始, 之后每 IDLE_INTERVAL tick 跑一次 (20 TPS 下 5 Hz, 用户选定)
IDLE_TICKS = 20
IDLE_INTERVAL = 4
# 角度 (度) 与输入, 炮塔平滑值的残余小于它时算稳定, 即同步量化档 (1/16) 的一半
_IDLE_RESIDUAL = 1.0 / 32.0


def IsIdle(body, pos):
    """稳定停放: 没有乘客, 着地, 不在流体里, 引擎停了且功率降到 0, 没有助推, 摇晃, 火焰冷却与没落盘的油耗, 位置在最近两次采样
    (10 ~ 20 tick) 里没变, 水平速度, 姿态与各平滑值都已收敛. 继续逐 tick 算也不会再有看得见的变化.

    :param pos: 本 tick 开头的脚底位置
    """
    s = body.state
    if body.hasPassengers or not s["onGround"] or s["wasTouchingWater"] or s["isInLava"] or s["inWaterLevel"] > 0.0 \
            or s["engineTarget"] != 0.0 or s["boost"] > 0 or s["hurtTime"] > 0 or s["inFireDamageCooldown"] > 0 or s["fuelDirty"] \
            or not tuple(pos) == s["lastPos"] == s["secondLastPos"]:
        return False
    residuals = [s["roll"], s["xRot"] + body.Stat("groundPitch")]
    residuals += [s[key].GetSmooth() for key in ("pressingInterpolatedX", "pressingInterpolatedY", "pressingInterpolatedZ",
                                                 "turretYaw", "turretPitch") if key in s]
    vx, _, vz = s["deltaMovement"]
    return max(abs(vx), abs(vz), s["enginePower"].GetSmooth()) < 1.0e-3 and max(map(abs, residuals)) < _IDLE_RESIDUAL


def ResetInputs(state):
    """原作 tick 里驾驶员变化时三个输入插值器归零 (C/entity/VehicleEntity.java:558-568; 驾驶输入本身由 InputServer 清零)."""
    for axis in "XYZ":
        state["pressingInterpolated" + axis].Reset(0.0)


def SampleSpeed(state, pos):
    """原作每 10 tick 记一次位置 (C/entity/VehicleEntity.java:570-584), 供 SpeedVector."""
    if state["tickCount"] % 10 == 0:
        state["secondLastPos"] = state["lastPos"]
        state["lastPos"] = tuple(pos)
        if state["secondLastPos"] == (0.0, 0.0, 0.0):
            state["secondLastPos"] = state["lastPos"]


def SpeedVector(state):
    """原作 getSpeedVector (C/entity/VehicleEntity.java:1195-1197): 最近两次采样的位置差 / 10 (格 / tick), 每 10 tick 才变一次."""
    return tuple((a - b) / 10.0 for a, b in zip(state["lastPos"], state["secondLastPos"]))


def TickBoost(state):
    """原作 tick 的助推计数 (C/entity/VehicleEntity.java:605-608): 剩余助推 > 0 时减 1.

    :return: 减之前是否 > 0, 即本 tick 在 updateVelocity 之后要不要 ApplyBoost
    """
    boost = state["boost"]
    if boost > 0:
        state["boost"] = boost - 1
    return boost > 0


def ApplyBoost(body):
    """原作 InventoryVehicleEntity.applyBoost (:219-234): 沿前向 (getForwardDirection, 旋翼类只看偏航) 加速
    0.05 * 剩余助推 / 100 (剩余已在 TickBoost 减过 1, 推力随剩余时间线性减小).

    :return: 火箭粒子的速度. 原作 direction.mul(thrust) 就地改了 direction, 粒子速度 = 加速后的速度 - 前向 * 推力, 即加速前的速度
    """
    s = body.state
    before = s["deltaMovement"]
    s["deltaMovement"] = MathLogic.Add(before, MathLogic.Scale(body.Hook("forwardDirection")(body), 0.05 * s["boost"] / 100.0))
    return before


def UpdateInputs(state):
    """原作 tick 末尾 (本端是控制方时) 输入插值器跟随驾驶输入 (服务端的驾驶输入见 InputServer)."""
    for axis, value in zip("XYZ", state["pilotInput"]):
        state["pressingInterpolated" + axis].Update(value)


def Chill(state):
    """原作 AircraftEntity.chill: 清掉滑翔用的上一 tick 高度, 下一 tick 不滑翔."""
    state["lastY"] = 0.0


# ---------- AircraftEntity / Rotorcraft (钩子的默认实现) ----------


def DefaultGravity(body):
    """原作 VehicleEntity.getDefaultGravity (C/entity/VehicleEntity.java:767-769): 0.04, Ad Astra 联动不移植.
    原版 getGravity 只在实体有 NoGravity 标记时为 0, 载具没有该标记, 所以 getGravity 即本钩子."""
    return 0.04


def ForwardDirection(body):
    """原作 getForwardDirection: 载具变换下的 +Z."""
    s = body.state
    return VehicleLogic.ForwardDirection(s["yRot"], s["xRot"], s["roll"])


def RotorcraftForwardDirection(body):
    return VehicleLogic.RotorcraftForwardDirection(body.state["yRot"])


def LiftFactor(body, direction):
    """原作 AircraftEntity.getLiftFactor: lift 属性."""
    return body.Stat("lift")


def GlideAcceleration(body, direction, heightDifference):
    """原作 AircraftEntity.getGlideAcceleration: 高度差 * glideFactor * (1 - |dir.y|)."""
    return heightDifference * body.Stat("glideFactor") * (1.0 - abs(direction[1]))


def ConvertPower(body, direction):
    """原作 AircraftEntity.convertPower (C/entity/AircraftEntity.java:106-112): 速度方向按升力系数转向机头,
    大小乘 (|机头 . 速度方向| * friction + 1 - friction)."""
    v = body.state["deltaMovement"]
    unit = MathLogic.Normalize(v)
    drag = abs(MathLogic.Dot(direction, unit))
    friction = body.Stat("friction")
    turned = MathLogic.Lerp3(unit, direction, body.Hook("liftFactor")(body, direction))
    body.state["deltaMovement"] = MathLogic.Scale(turned, MathLogic.Length(v) * (drag * friction + (1.0 - friction)))


def RotorcraftConvertPower(body, direction):
    """原作 Rotorcraft.convertPower (C/entity/Rotorcraft.java:33-45): 只转水平分量, 升力直接取 lift 属性 (不走 getLiftFactor)."""
    v = body.state["deltaMovement"]
    horizontal = (v[0], 0.0, v[2])
    unit = MathLogic.Normalize(horizontal)
    drag = abs(MathLogic.Dot(direction, unit))
    friction = body.Stat("friction")
    turned = MathLogic.Lerp3(unit, direction, body.Stat("lift"))
    turned = MathLogic.Scale(turned, MathLogic.Length(horizontal) * (drag * friction + (1.0 - friction)))
    body.state["deltaMovement"] = (turned[0], v[1], turned[2])


def GroundDecay(body):
    """原作 AircraftEntity.getGroundDecay (C/entity/AircraftEntity.java:122-127): groundFriction 按重力占比 (重力 / 0.04, 夹 0..1)
    与 1 混合, 再按 min(1, acceleration * 0.5) 向 1 混合."""
    gravity = MathLogic.Clamp(body.Hook("defaultGravity")(body) / 0.04, 0.0, 1.0)
    upgrade = min(1.0, body.Stat("acceleration") * 0.5)
    return (body.Stat("groundFriction") * gravity + (1.0 - gravity)) * (1.0 - upgrade) + upgrade


def ApplyFriction(body):
    """原作 InventoryVehicleEntity.applyFriction (C/entity/InventoryVehicleEntity.java:297-325): 按介质取衰减 (空中 1 - friction;
    岩浆 lavaFriction, 重力 x0.125; 接触水 waterFriction, 重力 x0.25; 着地有乘客 getGroundDecay, 无乘客 0.75),
    水平速度乘 衰减 * horizontalDecay, 竖直乘 衰减 * verticalDecay 再减重力; 左右与前后输入插值器按 衰减 * rotationDecay 向 0 衰减."""
    s = body.state
    decay = 1.0 - body.Stat("friction")
    gravity = body.Hook("defaultGravity")(body)
    if s["isInLava"]:
        gravity *= 0.125
        decay = body.Stat("lavaFriction")
    elif s["wasTouchingWater"]:
        gravity *= 0.25
        decay = body.Stat("waterFriction")
    elif s["onGround"]:
        decay = GroundDecay(body) if body.hasPassengers else 0.75
    vx, vy, vz = s["deltaMovement"]
    horizontal = decay * body.Stat("horizontalDecay")
    s["deltaMovement"] = (vx * horizontal, vy * decay * body.Stat("verticalDecay") - gravity, vz * horizontal)
    rf = decay * body.Stat("rotationDecay")
    s["pressingInterpolatedX"].Decay(0.0, 1.0 - rf)
    s["pressingInterpolatedZ"].Decay(0.0, 1.0 - rf)


def WindEffect(body):
    """原作 getWindStrength / getWindEffect (C/entity/AircraftEntity.java:177-190): 强度 = (晴天系数 + |v|
    + 下雨强度 * windThunderWeather + 打雷强度 * windRainWeather) * wind 属性 (原作把两个系数配反了, 缺陷照搬);
    返回 (nx, nz) = cosNoise(tick / 20 / mass), cosNoise(tick / 21 / mass) 乘强度."""
    rain, thunder = body.weather
    weather = (body.setting("windClearWeather") + MathLogic.Length(body.state["deltaMovement"])) \
        + rain * body.setting("windThunderWeather") + thunder * body.setting("windRainWeather")
    wind = weather * body.Stat("wind")
    tick, mass = body.state["tickCount"], body.Stat("mass")
    return MathLogic.CosNoise(tick / 20.0 / mass) * wind, MathLogic.CosNoise(tick / 21.0 / mass) * wind


def UpdateVelocity(body):
    """原作 AircraftEntity.updateVelocity (C/entity/AircraftEntity.java:141-171): 滑翔 (高度比上一 tick 低时沿机头加速),
    convertPower, applyFriction; 着地时俯仰回到 -groundPitch, 否则不接触水时受风 (俯仰, 偏航, 速度 x0.005)."""
    s = body.state
    direction = body.Hook("forwardDirection")(body)
    diff = s["lastY"] - body.y
    if s["lastY"] != 0.0 and body.Stat("glideFactor") > 0 and diff != 0.0:
        acceleration = body.Hook("glideAcceleration")(body, direction, diff)
        s["deltaMovement"] = MathLogic.Add(s["deltaMovement"], MathLogic.Scale(direction, acceleration))
    s["lastY"] = body.y
    body.Hook("convertPower")(body, direction)
    ApplyFriction(body)
    if s["onGround"]:
        groundPitch = body.Stat("groundPitch")
        SetXRot(s, (s["xRot"] + groundPitch) * 0.9 - groundPitch)
    elif not s["wasTouchingWater"]:
        nx, nz = WindEffect(body)
        SetXRot(s, s["xRot"] + nx)
        SetYRot(s, s["yRot"] + nz)
        s["deltaMovement"] = MathLogic.Add(s["deltaMovement"], (nx * 0.005, 0.0, nz * 0.005))


def UpdateController(body):
    """原作 AircraftEntity.updateController (C/entity/AircraftEntity.java:129-139): 按左右输入偏航, 空中按前后输入俯仰, 再乘 (1 - 稳定器)."""
    s = body.state
    SetYRot(s, s["yRot"] - body.Stat("yawSpeed") * s["pressingInterpolatedX"].GetSmooth())
    if not s["onGround"]:
        SetXRot(s, s["xRot"] + body.Stat("pitchSpeed") * s["pressingInterpolatedZ"].GetSmooth())
    SetXRot(s, s["xRot"] * (1.0 - body.Additive("stabilizer")))


# ---------- AirplaneEntity (双翼机, 竹制浮筒飞机) ----------

# 原作 ENGINE_THRUST_SCALE, ENGINE_SPEED_TO_MAX_SPEED (C/entity/AirplaneEntity.java:16-17)
_ENGINE_THRUST_SCALE = 1.25
_ENGINE_SPEED_TO_MAX_SPEED = 500.0


def LiftEfficiency(body, direction, speedFactor):
    """原作 AirplaneEntity.getLiftEfficiency (C/entity/AirplaneEntity.java:49-54):
    min(1, 前向速度 * lift * 10 * speedFactor) * 对齐度 (机头与速度方向夹角的余弦, 夹 0..1)."""
    v = body.state["deltaMovement"]
    forwardSpeed = max(0.0, MathLogic.Dot(direction, v))
    alignment = MathLogic.Clamp(MathLogic.Dot(direction, MathLogic.Normalize(v)), 0.0, 1.0)
    return min(1.0, forwardSpeed * body.Stat("lift") * 10.0 * speedFactor) * alignment


def AirplaneDefaultGravity(body):
    """原作 AirplaneEntity.getDefaultGravity (:37-42): (1 - 升力效率) * 0.04, 升力效率的 speedFactor = 1 - |机头.y|."""
    direction = body.Hook("forwardDirection")(body)
    return (1.0 - LiftEfficiency(body, direction, 1.0 - abs(direction[1]))) * DefaultGravity(body)


def AirplaneLiftFactor(body, direction):
    """原作 AirplaneEntity.getLiftFactor (:44-47): lift 属性 * 升力效率 (speedFactor 1)."""
    return LiftFactor(body, direction) * LiftEfficiency(body, direction, 1.0)


def AirplaneGlideAcceleration(body, direction, heightDifference):
    """原作 AirplaneEntity.getGlideAcceleration (:30-35): 滑翔加速度夹在 +-max(0, 重力) * |机头.y| 内,
    重力是本载具的 getGravity (已被升力削减, 竹制浮筒飞机在流体里为负即不滑翔)."""
    limit = max(0.0, body.Hook("defaultGravity")(body)) * abs(direction[1])
    return MathLogic.Clamp(GlideAcceleration(body, direction, heightDifference), -limit, limit)


def AirplaneUpdateController(body):
    """原作 AirplaneEntity.updateController (:60-106), 没有乘客时直接返回 (连偏航 / 俯仰 / 稳定器也不做).

    原作在驾驶员客户端跑, 这里在服务端: throttle 为驾驶员上报的手柄模拟油门 (原作 AircraftInput.throttle, 没有手柄或按着
    键盘油门键时为 -1), 手柄分支的刹车为上报的油门减键强度 (AircraftInput.strength(throttleDown)), movementY 为驾驶输入的 y.
    油门: 手柄油门 > 0 (或刚松开到 0) 时引擎目标 = max(0, 油门 - 刹车), 否则键盘每 tick 加减 0.1 * movementY (夹 0..1);
    刹车 > 0 时速度乘 lerp(刹车, 1, brakeFactor). 推力 = 功率^2 * engineSpeed * 1.25, 前向速度在最大速度
    (engineSpeed * 500 格 / 秒) 的 75%~100% 间线性减到 0, 着地 x0.75; 着地且引擎目标 < 1 时改为地面推行
    pushSpeed / (1 + |v| * 5) * 前后输入 * (1 - 功率). 推力沿机头加到速度上.
    """
    s = body.state
    if not body.hasPassengers:
        return
    UpdateController(body)

    throttle = s["throttle"]
    movementY = s["pilotInput"][1]
    brake = max(0.0, -movementY)
    # 空闲的手柄 (油门 0) 不清掉键盘设的油门.
    # 引擎目标照原作按 float 算: 双精度从 0 连加 10 次 0.1 只到 0.9999999999999999, 着地时会卡在 "目标 < 1" 的推行分支
    if throttle > 0 or throttle == 0 and s["previousThrottle"] > 0:
        brake = s["brake"]
        body.setEngineTarget(MathLogic.Float32(max(0.0, throttle - brake)))
    elif movementY != 0:
        s["previousThrottle"] = 0.0
        step = MathLogic.Float32(MathLogic.Float32(0.1) * movementY)
        body.setEngineTarget(MathLogic.Clamp(MathLogic.Float32(s["engineTarget"] + step), 0.0, 1.0))
    if throttle >= 0:
        s["previousThrottle"] = throttle
    if brake > 0:
        s["deltaMovement"] = MathLogic.Scale(s["deltaMovement"], MathLogic.Lerp(brake, 1.0, body.Stat("brakeFactor")))

    direction = body.Hook("forwardDirection")(body)
    engineSpeed = body.Stat("engineSpeed")
    thrust = body.enginePower ** 2 * engineSpeed * _ENGINE_THRUST_SCALE
    maxSpeed = engineSpeed * _ENGINE_SPEED_TO_MAX_SPEED
    if maxSpeed > 0.0:
        forwardSpeed = max(0.0, MathLogic.Dot(s["deltaMovement"], direction)) * 20.0
        thrust *= MathLogic.Clamp((1.0 - forwardSpeed / maxSpeed) / 0.25, 0.0, 1.0)
    if s["onGround"]:
        thrust *= 0.75
    if s["onGround"] and s["engineTarget"] < 1.0:
        thrust = body.Stat("pushSpeed") / (1.0 + MathLogic.Length(s["deltaMovement"]) * 5.0) \
            * s["pressingInterpolatedZ"].GetSmooth() * (1.0 - body.enginePower)
    s["deltaMovement"] = MathLogic.Add(s["deltaMovement"], MathLogic.Scale(direction, thrust))


# ---------- BambooHopperEntity ----------


def BambooHopperDefaultGravity(body):
    """原作 BambooHopperEntity.getDefaultGravity (C/entity/BambooHopperEntity.java:110-113):
    流体高度 > 0 时为 -0.04 * 流体高度 (向上的浮力), 否则同飞机."""
    if body.fluidHeight > 0.0:
        return -0.04 * body.fluidHeight
    return AirplaneDefaultGravity(body)


def BambooHopperUpdateVelocity(body):
    """原作 BambooHopperEntity.updateVelocity (:121-128): 父类之后, 接触水时俯仰再向 -groundPitch 回正一次 (着地又接触水时共两次)."""
    UpdateVelocity(body)
    s = body.state
    if s["wasTouchingWater"]:
        groundPitch = body.Stat("groundPitch")
        SetXRot(s, (s["xRot"] + groundPitch) * 0.9 - groundPitch)


# ---------- Rotorcraft 子类 (飞艇, 货运飞船, 战斗飞艇, 固定旋翼机, 四轴飞行器) ----------


def _AddVertical(body):
    """竖直速度 += 功率 * verticalSpeed * 上下输入 (飞艇与四轴沿世界 Y)."""
    vx, vy, vz = body.state["deltaMovement"]
    vy += body.enginePower * body.Stat("verticalSpeed") * body.state["pressingInterpolatedY"].GetSmooth()
    body.state["deltaMovement"] = (vx, vy, vz)


def AirshipDefaultGravity(body):
    """原作 AirshipEntity.getDefaultGravity (C/entity/AirshipEntity.java:36-39), QuadrocopterEntity 同 (:35-38):
    接触水时 -0.04 (浮起), 否则 (1 - 功率) * 0.04."""
    if body.state["wasTouchingWater"]:
        return -0.04
    return (1.0 - body.enginePower) * DefaultGravity(body)


def AirshipUpdateController(body):
    """原作 AirshipEntity.updateController (C/entity/AirshipEntity.java:41-59): 父类 (偏航, 俯仰, 稳定器);
    驾驶员是玩家时引擎目标设 1; 竖直速度 += 功率 * verticalSpeed * 上下输入; 沿旋翼前向 (只看偏航) 加 功率^5 * engineSpeed * 前后输入."""
    UpdateController(body)
    s = body.state
    if body.pilotIsPlayer:
        body.setEngineTarget(1.0)
    _AddVertical(body)
    thrust = body.enginePower ** 5 * body.Stat("engineSpeed") * s["pressingInterpolatedZ"].GetSmooth()
    s["deltaMovement"] = MathLogic.Add(s["deltaMovement"], MathLogic.Scale(body.Hook("forwardDirection")(body), thrust))


def GyrodyneDefaultGravity(body):
    """原作 GyrodyneEntity.getDefaultGravity (C/entity/GyrodyneEntity.java:39-42): (1 - 功率) * 0.04, 没有水中浮力."""
    return (1.0 - body.enginePower) * DefaultGravity(body)


def GyrodyneUpdateController(body):
    """原作 GyrodyneEntity.updateController (C/entity/GyrodyneEntity.java:60-97): 父类; 引擎目标 < 1 时每 tick
    目标 += 前后输入的原始值 * 0.05 - 0.035 (夹 0..1, 靠一直按前进蹬起来), 到 1 的那一 tick 着地则竖直速度 +0.25 起跳;
    竖直力 功率 * verticalSpeed * 上下输入 沿载具上向 (含俯仰与翻滚); 推力 功率^2 * engineSpeed * sin(俯仰) 沿旋翼前向,
    着地且目标 < 1 时改为地面推行 pushSpeed / (1 + |v| * 5) * 前后输入 * (前后输入 > 0 ? 1 : 0.5) * 功率.
    原作在这里给驾驶员显示的动作栏提示由驾驶员客户端按同步来的引擎目标显示 (EngineClient)."""
    UpdateController(body)
    s = body.state
    if s["engineTarget"] < 1.0:
        body.setEngineTarget(MathLogic.Clamp(s["engineTarget"] + s["pressingInterpolatedZ"].value * 0.05 - 0.035, 0.0, 1.0))
        if s["engineTarget"] == 1.0 and s["onGround"]:
            s["deltaMovement"] = MathLogic.Add(s["deltaMovement"], (0.0, 0.25, 0.0))
    power = body.enginePower * body.Stat("verticalSpeed") * s["pressingInterpolatedY"].GetSmooth()
    top = VehicleLogic.TopDirection(s["yRot"], s["xRot"], s["roll"])
    s["deltaMovement"] = MathLogic.Add(s["deltaMovement"], MathLogic.Scale(top, power))
    direction = body.Hook("forwardDirection")(body)
    thrust = body.enginePower ** 2 * body.Stat("engineSpeed") * math.sin(math.radians(s["xRot"]))
    if s["onGround"] and s["engineTarget"] < 1.0:
        pz = s["pressingInterpolatedZ"].GetSmooth()
        thrust = body.Stat("pushSpeed") / (1.0 + MathLogic.Length(s["deltaMovement"]) * 5.0) * pz \
            * (1.0 if pz > 0.0 else 0.5) * body.enginePower
    s["deltaMovement"] = MathLogic.Add(s["deltaMovement"], MathLogic.Scale(direction, thrust))


def QuadrocopterUpdateController(body):
    """原作 QuadrocopterEntity.updateController (C/entity/QuadrocopterEntity.java:40-79), 不调父类: 驾驶员是玩家时引擎目标设 1;
    空中按前后输入俯仰, 再乘 (1 - 稳定器); 竖直速度 += 功率 * verticalSpeed * 上下输入; 有驾驶员时偏航转向其头部偏航
    (差值只回绕一次到 +-180 内, 乘 yawSpeed 后 |差| < 60 才转); 推力 功率^5 * engineSpeed, 左右输入沿旋翼右向平移, 前后沿前向."""
    s = body.state
    if body.pilotIsPlayer:
        body.setEngineTarget(1.0)
    if not s["onGround"]:
        SetXRot(s, s["xRot"] + body.Stat("pitchSpeed") * s["pressingInterpolatedZ"].GetSmooth())
    SetXRot(s, s["xRot"] * (1.0 - body.Additive("stabilizer")))
    _AddVertical(body)
    if body.pilotHeadYaw is not None:
        diff = body.pilotHeadYaw - s["yRot"]
        if diff > 180.0:
            diff -= 360.0
        elif diff < -180.0:
            diff += 360.0
        diff *= body.Stat("yawSpeed")
        if abs(diff) < 60.0:
            SetYRot(s, s["yRot"] + diff)
    thrust = body.enginePower ** 5 * body.Stat("engineSpeed")
    right = VehicleLogic.RotorcraftRightDirection(s["yRot"])
    s["deltaMovement"] = MathLogic.Add(s["deltaMovement"], MathLogic.Scale(right, thrust * s["pressingInterpolatedX"].GetSmooth()))
    forward = body.Hook("forwardDirection")(body)
    s["deltaMovement"] = MathLogic.Add(s["deltaMovement"], MathLogic.Scale(forward, thrust * s["pressingInterpolatedZ"].GetSmooth()))


def QuadrocopterConvertPower(body, direction):
    """原作 QuadrocopterEntity.convertPower (:81-84): 空实现, 四轴不转换动力."""


# 钩子名 -> 原作方法: defaultGravity getDefaultGravity, forwardDirection getForwardDirection, liftFactor getLiftFactor,
# glideAcceleration getGlideAcceleration, convertPower, updateVelocity, updateController, inputSteps getInputInterpolationSteps
_AIRCRAFT = {
    "defaultGravity": DefaultGravity,
    "forwardDirection": ForwardDirection,
    "liftFactor": LiftFactor,
    "glideAcceleration": GlideAcceleration,
    "convertPower": ConvertPower,
    "updateVelocity": UpdateVelocity,
    "updateController": UpdateController,
    "inputSteps": 10.0,
}
_ROTORCRAFT = dict(_AIRCRAFT, forwardDirection=RotorcraftForwardDirection, convertPower=RotorcraftConvertPower)
_AIRPLANE = dict(_AIRCRAFT, defaultGravity=AirplaneDefaultGravity, liftFactor=AirplaneLiftFactor,
                 glideAcceleration=AirplaneGlideAcceleration, updateController=AirplaneUpdateController)

# 载具 id -> 钩子表; 双翼机没有物理差异, 只用飞机类的
HOOKS = dict((vehicleId, dict(_AIRPLANE if VehicleLogic.IsAirplane(vehicleId) else _ROTORCRAFT))
             for vehicleId in Aircraft.AIRCRAFT)
HOOKS["bamboo_hopper"].update(defaultGravity=BambooHopperDefaultGravity, updateVelocity=BambooHopperUpdateVelocity)
# 货运飞船与战斗飞艇继承 AirshipEntity (战斗飞艇自己的差异见 P16)
for _vehicleId in ("airship", "cargo_airship", "warship"):
    HOOKS[_vehicleId].update(defaultGravity=AirshipDefaultGravity, updateController=AirshipUpdateController)
HOOKS["gyrodyne"].update(defaultGravity=GyrodyneDefaultGravity, updateController=GyrodyneUpdateController)
HOOKS["quadrocopter"].update(defaultGravity=AirshipDefaultGravity, updateController=QuadrocopterUpdateController,
                             convertPower=QuadrocopterConvertPower, inputSteps=5.0)
