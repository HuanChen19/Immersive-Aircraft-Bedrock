# -*- coding: utf-8 -*-
"""引擎与燃料服务端 (原作 EngineVehicle 的服务端部分): 引擎目标, 功率, 燃料箱消耗与加油, 燃料提示, 同步给客户端.

引擎目标由 P12~P16 的 updateController 钩子经 SetEngineTarget 设置 (原作由驾驶员客户端设置并上报 EnginePowerMessage,
这里物理在服务端, 不上报). 原作 EngineVehicle.tick 在 super.tick() (整套物理) 之后更新引擎, 所以 modMain 把本模块注册在
PhysicsServer 之后, 物理钩子经 EnginePower 读到的是上一 tick 的功率.
功率, 引擎声, 螺旋桨与警告的表现由各客户端按同步字段自己模拟 (EngineClient), 服务端的功率只给物理用.
"""
import random

from ..QuModLibs.Server import *
from .. import serverUtil
from ..Script_Common import FxServer
from ..Script_Inventory import InventoryServer
from ..Script_Settings import SettingsServer, StatsServer
from . import EngineLogic, VehicleLogic, VehicleServer

# 燃料箱消耗中每这么多 tick 落盘一次, 见 _SaveFuel
_SAVE_INTERVAL = 100


def TickEngine(vehicleId, state):
    """载具这一 tick 的燃料上下文: 驾驶员是玩家时记下他, 以及他是否创造模式与饱食度. 只在载具 tick 里用 (读 SeatServer 写的 pilot)."""
    player = state["pilot"] if state["pilotIsPlayer"] else None
    if player is None:
        return EngineLogic.Engine(vehicleId, state, None, False, SettingsServer.Get)
    creative = GameComp.GetPlayerGameType(player) == enum.GameType.Creative
    return EngineLogic.Engine(vehicleId, state, player, creative, SettingsServer.Get,
                              compFactory.CreatePlayer(player).GetPlayerHunger())


def EnginePower(engine):
    """原作 getEnginePower, 给 P12~P16 的物理钩子用; 物理在引擎更新之前, 读到的是上一 tick 的功率."""
    return EngineLogic.EnginePower(engine.state["enginePower"].GetSmooth(), engine.Hook("fuelUtilization")(engine))


def SetEngineTarget(engine, target):
    """原作 setEngineTarget (C/entity/EngineVehicle.java:308-320) 的服务端部分: 燃料利用率 > 0 或目标为 0 时才设.

    由 P12~P16 的 updateController 钩子调用, 当前目标读状态的 engineTarget. 驾驶员客户端看到同步来的目标从 0 变为正值时
    播启动音 (EngineClient).
    """
    if target == 0 or engine.Hook("fuelUtilization")(engine) > 0:
        engine.state["engineTarget"] = target


@Listen(Events.EntityTickServerEvent)
def EntityTickServerEvent(args):
    """原作 EngineVehicle.tick 在 super.tick() 之后的服务端部分 (C/entity/EngineVehicle.java:125-198):
    功率插值 -> 没有乘客时熄火 -> 消耗燃料 -> 有乘客时加油, 驾驶员是玩家时燃料提示 -> 同步给客户端;
    最后是子类 tick 在 super.tick() 之后的服务端部分: 固定旋翼机让驾驶员玩家消耗饱食度 (foodExhaustion 钩子)."""
    entityId = args["entityId"]
    state = VehicleServer.GetState(entityId)
    if state is None or state["dormant"]:
        return
    vehicleId = VehicleLogic.VehicleIdOf(args["identifier"])
    riders = state["riders"]
    engine = TickEngine(vehicleId, state)
    steps = EngineLogic.PowerSteps(engine)
    EngineLogic.TickPower(state["enginePower"], steps, state["engineTarget"], state["wasTouchingWater"],
                          engine.Hook("worksUnderWater"))
    if not riders:
        state["engineTarget"] = 0.0
    keys = EngineLogic.FuelKeys(vehicleId)
    consumed = False
    if keys:
        fuels = engine.Fuels()
        newFuels = EngineLogic.ConsumeFuel(fuels, EngineLogic.FuelConsumption(engine), random.random)
        consumed = newFuels != fuels
        state.update(zip(keys, newFuels))
    refueled = bool(riders) and _Refuel(entityId, vehicleId, state, engine.player)
    utilization, low = engine.Hook("fuelUtilization")(engine), engine.Hook("fuelLow")(engine)
    if not riders:
        state["lastFuelState"] = EngineLogic.NEVER
    elif engine.player is not None:
        state["lastFuelState"], message = EngineLogic.FuelMessage(state["lastFuelState"], utilization, low)
        if message:
            FxServer.ActionBar(engine.player, "immersive_aircraft.%s.%s" % (engine.Hook("fuelType"), message))
    _SaveFuel(entityId, state, keys, consumed, refueled)
    VehicleServer.Sync(entityId, {"engineTarget": state["engineTarget"], "engineSteps": steps, "fuelUtilization": utilization,
                                  "fuelLow": low, "wasTouchingWater": state["wasTouchingWater"]})
    exhaustion = EngineLogic.FuelConsumption(engine) * engine.Hook("foodExhaustion")
    if engine.player is not None and exhaustion > 0:
        serverUtil.CauseFoodExhaustion(engine.player, exhaustion)


def _Refuel(entityId, vehicleId, state, player):
    """原作 refuel() (C/entity/EngineVehicle.java:294-298): 每个燃料箱从对应的锅炉槽加油, 锅炉槽经 InventoryServer.SetSlot 改写
    (落盘并同步). 驾驶员是玩家 (player) 时把加的燃烧 tick 记进统计 fuel_burned (原作 :288-290).

    :return: 是否加了油
    """
    refueled = False
    for key, slot in zip(EngineLogic.FuelKeys(vehicleId), EngineLogic.BoilerSlots(vehicleId)):
        fuel, item = EngineLogic.Refuel(state[key], state["Inventory"].get(slot), SettingsServer.Get)
        if fuel == state[key]:
            continue
        if player is not None:
            StatsServer.Add(player, "fuel_burned", fuel - state[key])
        state[key] = fuel
        InventoryServer.SetSlot(entityId, slot, item)
        refueled = True
    return refueled


def _SaveFuel(entityId, state, keys, consumed, refueled):
    """燃料箱落盘. 加油时立即存 (同一 tick 里 SetSlot 已存了扣过燃料的库存, 免得物品扣了而油量没存); 消耗每 tick 都有,
    不每 tick 存: 消耗中每 _SAVE_INTERVAL tick 存一次, 停止消耗后补存一次. 最坏 (崩溃, 消耗中退出或区块卸载) 丢最近不到
    _SAVE_INTERVAL tick 的消耗, 油量停在较多的值."""
    dirty = state["fuelDirty"] or consumed
    if refueled:
        VehicleServer.Save(entityId, *keys)
    elif dirty and (not consumed or state["tickCount"] % _SAVE_INTERVAL == 0):
        VehicleServer.Save(entityId, *keys)
    else:
        state["fuelDirty"] = dirty
        return
    state["fuelDirty"] = False
