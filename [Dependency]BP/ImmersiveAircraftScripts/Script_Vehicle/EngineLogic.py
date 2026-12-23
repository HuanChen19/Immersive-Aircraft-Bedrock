# -*- coding: utf-8 -*-
"""引擎与燃料 (双端共用, 不依赖引擎): 原作 C/entity/EngineVehicle.java 的功率, 燃料箱, 加油, 燃料提示, 警告与引擎声节奏.
服务端调用见 EngineServer, 客户端表现见 EngineClient.

子类差异走 HOOKS (载具 id -> 表, 对应原作子类重写的方法与常量): 本块只填 EngineVehicle 的默认值,
P12~P16 往各自载具的表里填, 要调父类实现时直接调本模块的同名函数.
"""
import math

from ..Config import Aircraft, Fuel
from . import VehicleLogic

# 原作 TARGET_FUEL: 油箱不超过这么多 (熔炉 tick) 时加油; LOW_FUEL: 全部油箱不超过这么多时算低油
TARGET_FUEL = 1000
LOW_FUEL = 900
# 原版 1.21.1 客户端 ClientLevel.getSeaLevel 固定为 63 (原版知识), 原作的警告在客户端算出给 HUD 用
SEA_LEVEL = 63
# 原作 FuelState
NEVER, EMPTY, FUELED, LOW = "never", "empty", "fueled", "low"
# 原作 Cautions
CAUTIONS = ("PULL_UP", "VOID", "DAMAGED")

# 载具 id -> 锅炉槽的槽位号 (原作 getSlots(BOILER), 第 i 个对应燃料箱 Fuel<i>)
_BOILER_SLOTS = dict((vehicleId, [slot for slot, kind in enumerate(VehicleLogic.SlotTypes(vehicleId)) if kind == "boiler"])
                     for vehicleId in Aircraft.AIRCRAFT)
_FUEL_KEYS = dict((vehicleId, ["Fuel%d" % i for i in range(len(slots))]) for vehicleId, slots in _BOILER_SLOTS.items())


class Engine(object):
    """服务端一个载具在一次调用里的燃料上下文, 相当于原作燃料方法里的 this (同 PhysicsLogic.Body)."""

    def __init__(self, vehicleId, state, player, creative, setting, foodLevel=None):
        """
        :param state: VehicleServer 的状态 dict
        :param player: 驾驶员 (原作 getControllingPassenger) 是玩家时为其实体 id, 否则为 None
        :param bool creative: 原作 isPilotCreative
        :param setting: 读世界级配置的函数 (服务端传 SettingsServer.Get)
        :param foodLevel: 驾驶员玩家的饱食度 (原作 getFoodData().getFoodLevel()), 驾驶员不是玩家时为 None
        """
        self.vehicleId = vehicleId
        self.state = state
        self.player = player
        self.creative = creative
        self.setting = setting
        self.foodLevel = foodLevel

    def Stat(self, name):
        """原作 getProperties().get."""
        return VehicleLogic.GetStat(self.vehicleId, name, VehicleLogic.UpgradeItems(self.vehicleId, self.state["Inventory"]))

    def Fuels(self):
        """各燃料箱的油量."""
        return [self.state[key] for key in FuelKeys(self.vehicleId)]

    def Hook(self, name):
        return HOOKS[self.vehicleId][name]


def BoilerSlots(vehicleId):
    return _BOILER_SLOTS[vehicleId]


def FuelKeys(vehicleId):
    """燃料箱在状态与存档里的键名 (原作 NBT Fuel<i>), 每个锅炉槽一个."""
    return _FUEL_KEYS[vehicleId]


# ---------- 功率 ----------


def PowerSteps(engine):
    """原作 tick 里功率插值的步数 (C/entity/EngineVehicle.java:129): 反应速度 / acceleration 属性."""
    return engine.Hook("engineReactionSpeed") / engine.Stat("acceleration")


def TickPower(power, steps, target, inWater, worksUnderWater):
    """原作 tick 的功率插值一步 (C/entity/EngineVehicle.java:128-132): 输入为引擎目标, 在水中且不能水下工作时 x0.1.

    :param power: 功率的 MathLogic.InterpolatedFloat (原作 enginePower), 就地更新
    """
    power.SetSteps(steps)
    power.Update(target * (0.1 if inWater and not worksUnderWater else 1.0))


def SpinUp(strength, power):
    """原作 engineSpinUpStrength (C/entity/EngineVehicle.java:135): 每 tick 加功率插值器的原始输入差, 再减 0.01, 不小于 0."""
    return max(0.0, strength + power.GetDiff() - 0.01)


def EnginePower(smooth, utilization):
    """原作 getEnginePower (C/entity/EngineVehicle.java:300-302): 功率平滑值 * sqrt(燃料利用率)."""
    return smooth * math.sqrt(utilization)


def PropellerSpeed(power, pressingZ):
    """原作 getPropellerSpeed (C/entity/EngineVehicle.java:236-238), 客户端用: 即引擎功率.

    :param pressingZ: 前后输入插值 (服务端同步的平滑值)
    """
    return power


def AirshipPropellerSpeed(power, pressingZ):
    """原作 AirshipEntity.getPropellerSpeed (C/entity/AirshipEntity.java:89-92): 功率 * (0.25 + |前后输入|).
    原作取驾驶员本机输入插值的上一 tick 原始值 (get(0)), 这里用服务端同步的平滑值."""
    return power * (0.25 + abs(pressingZ))


# ---------- 燃料 ----------


def FuelConsumption(engine):
    """原作 getFuelConsumption (C/entity/EngineVehicle.java:264-266): 引擎目标 * fuel 属性 * fuelConsumption."""
    return engine.state["engineTarget"] * engine.Stat("fuel") * engine.setting("fuelConsumption")


def ConsumeFuel(fuels, consumption, rand):
    """原作 consumeFuel (C/entity/EngineVehicle.java:224-234): 每 1 单位让每个非空油箱各减 1, 不足 1 的部分按概率再减一次.
    不判断创造模式 (创造模式只让利用率为 1, 油箱照扣).

    :param rand: 返回 [0, 1) 随机数的函数 (原作 random.nextFloat)
    :return: 新的油量列表
    """
    fuels = list(fuels)
    while consumption > 0 and (consumption >= 1 or rand() < consumption):
        fuels = [fuel - 1 if fuel > 0 else fuel for fuel in fuels]
        consumption -= 1
    return fuels


def ItemFuelTime(name, setting):
    """原作 Utils.getItemFuelTime (C/util/Utils.java:41-62): 先查 fuelList (列出即用它的值, 含 0), 再在 acceptVanillaFuel 开时查原版表."""
    fuelList = setting("fuelList")
    if name in fuelList:
        return fuelList[name]
    return Fuel.VANILLA_FUEL.get(name, 0) if setting("acceptVanillaFuel") else 0


def FluidFuelTime(name, setting):
    """原作 CobaltFuelRegistry.getFluidFuelTime / Utils.getFluidFuelTime: 液体容器所装液体每桶的燃烧时间, 不是液体容器为 0.
    只认原版水桶 / 岩浆桶 (Fuel.BUCKET_FLUIDS), 按 fluidFuelList 查液体 id ("#" 开头的标签键不支持),
    查不到时回落到该液体的桶的物品燃烧时间."""
    fluid = Fuel.BUCKET_FLUIDS.get(name)
    if fluid is None:
        return 0
    fluidFuelList = setting("fluidFuelList")
    return fluidFuelList[fluid] if fluid in fluidFuelList else ItemFuelTime(name, setting)


def FuelTime(name, setting):
    """原作 Utils.getFuelTime (锅炉槽的放入规则): 物品燃烧时间, 不大于 0 时取液体燃烧时间."""
    time = ItemFuelTime(name, setting)
    return time if time > 0 else FluidFuelTime(name, setting)


def _Container(name):
    """燃料用完后放回槽里的容器 (原作 getCraftingRemainingItem), 没有为 None."""
    remainder = Fuel.REMAINDERS.get(name)
    return {"newItemName": remainder, "newAuxValue": 0, "count": 1} if remainder else None


def Refuel(fuel, item, setting):
    """原作 refuel(int) (C/entity/EngineVehicle.java:268-292): 油箱 <= TARGET_FUEL 时从锅炉槽取一份燃料加燃烧时间,
    直到超过 TARGET_FUEL (可以超过很多) 或取不到.

    物品燃料: 数量减 1, 用完时换成容器 (岩浆桶 -> 桶). 不是物品燃料时按液体抽一桶 (原作 CobaltFuelRegistry.refuelFluid,
    每桶燃烧时间见 FluidFuelTime); 抽走后留空桶.

    :param item: 锅炉槽的物品信息字典 (None 为空槽), 不修改
    :return: (新油量, 槽里剩下的物品, None 为空)
    """
    while fuel <= TARGET_FUEL and item:
        name = item["newItemName"]
        time = ItemFuelTime(name, setting)
        if time > 0:
            item = dict(item, count=item["count"] - 1) if item["count"] > 1 else _Container(name)
        else:
            time = FluidFuelTime(name, setting)
            if time > 0:
                item = _Container(name)
        if time <= 0:
            break
        fuel += time
    return fuel, item


def FuelLow(engine):
    """原作 isFuelLow (C/entity/EngineVehicle.java:240-258) 的服务端分支: 创造模式驾驶员 (burnFuelInCreative 关) 为 False;
    否则全部油箱 <= LOW_FUEL (没有锅炉时也为 True, 同原作)."""
    if engine.creative and not engine.setting("burnFuelInCreative"):
        return False
    return all(fuel <= LOW_FUEL for fuel in engine.Fuels())


def FuelUtilization(engine):
    """原作 getFuelUtilization (C/entity/EngineVehicle.java:322-345) 的服务端分支: fuelConsumption 为 0, 创造模式驾驶员
    (burnFuelInCreative 关) 或没有锅炉时为 1; 否则 有油的油箱数 / 油箱数, 低油时再 x0.75."""
    if engine.setting("fuelConsumption") == 0 or engine.creative and not engine.setting("burnFuelInCreative"):
        return 1.0
    fuels = engine.Fuels()
    if not fuels:
        return 1.0
    running = len([fuel for fuel in fuels if fuel > 0])
    return float(running) / len(fuels) * (0.75 if engine.Hook("fuelLow")(engine) else 1.0)


def GyrodyneFuelUtilization(engine):
    """原作 GyrodyneEntity.getFuelUtilization (C/entity/GyrodyneEntity.java:109-119): 人力驱动, 驾驶员是玩家时
    饱食度 > 5 为 1, 否则 0; 驾驶员不是玩家 (或没有) 为 1. 不看创造模式与 fuelConsumption."""
    if engine.player is None:
        return 1.0
    return 1.0 if engine.foodLevel > 5 else 0.0


def GyrodyneFuelLow(engine):
    """原作 GyrodyneEntity.isFuelLow (:55-58): 恒 False."""
    return False


def FuelMessage(lastState, utilization, low):
    """原作 tick 的燃料提示 (C/entity/EngineVehicle.java:169-185), 驾驶员是玩家时每 tick 一次; 没有乘客时调用方把状态重置为 NEVER.

    有油且低油: 第一次提示 low; 有油: 不提示; 没油: 第一次提示, 上一状态是有油 (不含低油) 时为 out, 否则为 none.

    :return: (新状态, 提示键的后缀 low / out / none, 不提示为 None)
    """
    if utilization > 0 and low:
        return LOW, None if lastState == LOW else "low"
    if utilization > 0:
        return FUELED, None
    if lastState == EMPTY:
        return EMPTY, None
    return EMPTY, "out" if lastState == FUELED else "none"


# ---------- 客户端表现 ----------


def EngineSound(sound, power, low, randInt):
    """原作 tick 的引擎声节奏 (C/entity/EngineVehicle.java:147-157): 每 tick 累加 功率 * 0.25, 超过 1 时减 1
    (低油时再随机减 0 或 1) 并播一次引擎声.

    :param randInt: randInt(2) 返回 0 或 1 (原作 random.nextInt)
    :return: (新的累加值, 本 tick 是否播放)
    """
    sound += power * 0.25
    if sound <= 1.0:
        return sound, False
    sound -= 1.0
    if low:
        sound -= randInt(2)
    return sound, True


def NewWarnings():
    """原作 mainWarning, mslWarning, cautions 的初值."""
    return {"mainWarning": 0, "mslWarning": 0, "cautions": dict((caution, 0) for caution in CAUTIONS)}


def HandleWarnings(warnings, power, speedY, y, minY, health):
    """原作 tick 末尾的警告 (C/entity/EngineVehicle.java:191-222): 各计数减 1 (不小于 0), 再按本 tick 状态重设:
    PULL_UP 功率 >= 0.5, 下降率 altRate = 速度向量.y * 10 < -2, 且按它外推 3 倍后低于海平面, 设 40;
    VOID 低于维度最低高度, 设 10 且 mainWarning 设 6; DAMAGED 生命 < 0.2, 同上. mslWarning 原作没有地方设置, 只递减.

    :param warnings: NewWarnings 的 dict, 就地修改
    :param speedY: 原作 getSpeedVector().y (格 / tick)
    """
    warnings["mainWarning"] = max(0, warnings["mainWarning"] - 1)
    warnings["mslWarning"] = max(0, warnings["mslWarning"] - 1)
    cautions = warnings["cautions"]
    for caution in CAUTIONS:
        cautions[caution] = max(0, cautions[caution] - 1)
    altRate = speedY * 10.0
    if power >= 0.5 and altRate < -2 and y + altRate * 3 < SEA_LEVEL:
        cautions["PULL_UP"] = 40
    if y < minY:
        cautions["VOID"] = 10
        warnings["mainWarning"] = 6
    if health * 100 < 20:
        cautions["DAMAGED"] = 10
        warnings["mainWarning"] = 6


# 钩子名 -> 原作方法 (EngineVehicle 的默认值):
# 服务端: engineReactionSpeed getEngineReactionSpeed, worksUnderWater, fuelType getFuelType,
#   fuelUtilization getFuelUtilization (fn(Engine)), fuelLow isFuelLow (fn(Engine), 客户端读同步来的最终值),
#   foodExhaustion 子类 tick 末尾让驾驶员玩家消耗的饱食度 = 燃料消耗 * 本值 (原作 GyrodyneEntity.tick, 其余为 0);
# 客户端: engineSound getEngineSound, engineStartSound getEngineStartSound, engineVolume getEngineVolume, enginePitch getEnginePitch,
#   propellerSpeed getPropellerSpeed (fn(引擎功率, 前后输入插值)), worksUnderWater
_ENGINE_VEHICLE = {
    "engineReactionSpeed": 20.0,
    "worksUnderWater": False,
    "fuelType": "fuel",
    "fuelUtilization": FuelUtilization,
    "fuelLow": FuelLow,
    "foodExhaustion": 0.0,
    "engineSound": "immersive_aircraft.propeller",
    "engineStartSound": "immersive_aircraft.engine_start",
    "engineVolume": 0.25,
    "enginePitch": 1.0,
    "propellerSpeed": PropellerSpeed,
}

HOOKS = dict((vehicleId, dict(_ENGINE_VEHICLE)) for vehicleId in Aircraft.AIRCRAFT)
# 原作 BambooHopperEntity (C/entity/BambooHopperEntity.java:130-153): 水中功率不打折, 自己的启动音与引擎声
HOOKS["bamboo_hopper"].update(worksUnderWater=True, engineStartSound="immersive_aircraft.engine_start_bamboo_hopper",
                              engineSound="immersive_aircraft.propeller_bamboo_hopper")
# 原作 AirshipEntity (C/entity/AirshipEntity.java:22-29, 89-92), 货运飞船与战斗飞艇继承
for _vehicleId in ("airship", "cargo_airship", "warship"):
    HOOKS[_vehicleId].update(engineReactionSpeed=50.0, engineSound="immersive_aircraft.propeller_small",
                             propellerSpeed=AirshipPropellerSpeed)
# 原作 WarshipEntity (C/entity/WarshipEntity.java:65-78)
HOOKS["warship"].update(engineReactionSpeed=100.0, engineSound="immersive_aircraft.warship",
                        engineStartSound="immersive_aircraft.engine_start_warship")
# 原作 GyrodyneEntity (C/entity/GyrodyneEntity.java:26-32, 50-58, 99-119): 人力驱动, 燃料类型 fat (提示 immersive_aircraft.fat.*)
HOOKS["gyrodyne"].update(engineStartSound="immersive_aircraft.woosh", engineSound="immersive_aircraft.woosh", fuelType="fat",
                         fuelUtilization=GyrodyneFuelUtilization, fuelLow=GyrodyneFuelLow, foodExhaustion=0.025)
# 原作 QuadrocopterEntity (C/entity/QuadrocopterEntity.java:26-28)
HOOKS["quadrocopter"].update(engineSound="immersive_aircraft.propeller_tiny")
