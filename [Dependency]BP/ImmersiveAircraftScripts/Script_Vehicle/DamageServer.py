# -*- coding: utf-8 -*-
"""载具伤害服务端 (原作 VehicleEntity 的伤害部分): 受击管线, 坠毁与爆炸, 岩浆, 碰撞伤害, 修理, 自动回血, 附加碰撞盒, 同步.

载具的 damage_sensor 让引擎不扣血, 引擎的 DamageEvent 照常触发, 这里按原作 hurt 改写脚本生命值 (VehicleHealth, 0..1).
伤害数值直接用引擎给的 damage; 只收原作里非生物实体也会受到的伤害来源 (_CAUSES), 岩浆由 tick 里的 lavaHurt 自己算.
本模块没有 tick 监听: PhysicsServer 在 tick 开头 (上一 tick 位移的碰撞结果出来后) 调用 CollisionDamage, 在末尾调用 TickEnd.
潜行交互 (修理) 的入口在 SeatServer. 摇晃状态 (damage, hurtTime, hurtDir) 只在受击与摇晃结束时同步, 衰减由客户端自己算.
"""
import json
import math
import random

from ..QuModLibs.Server import *
from .. import serverUtil
from ..Config import Aircraft as Config
from ..Script_Common import FxServer
from ..Script_Settings import SettingsServer, StatsServer
from . import DamageLogic, SeatLogic, VehicleLogic, VehicleServer

_PLAYER = "minecraft:player"
_CLIENT_REPAIR = "Script_Vehicle.DamageClient.OnRepair"
# 原作 Java 里非生物实体也会受到的伤害 -> 是否近战 (source.isDirect: 直接来源即攻击者);
# 生物专属的窒息, 溺水, 摔落, 岩浆块, 营火, 冰冻, 药水等不收, 岩浆由 lavaHurt 自己算
_CAUSES = {"entity_attack": True, "mace_smash": True, "projectile": False, "block_explosion": False,
           "entity_explosion": False, "fire": False, "contact": False, "lightning": False}
# 原版 Entity.onBelowWorld 与 /kill: 直接移除, 不掉落不爆炸
_DISCARD_CAUSES = frozenset(["void", "self_destruct"])
# 原版 DamageTypeTags.IS_FIRE 里带实体的伤害 (烈焰人与恶魂火球)
_FIREBALLS = frozenset(["minecraft:small_fireball", "minecraft:fireball"])
# 附加碰撞盒重写的节流距离 (格)
_HITBOX_THRESHOLD = 0.25
# 实体 JSON 里切换交互组件组的事件 (见 _UpdateInteractText)
_OPEN_EVENT = "immersive_aircraft:show_open"
_REPAIR_EVENT = "immersive_aircraft:show_repair"


def _Riders(entityId):
    return [rider["entityId"] for rider in compFactory.CreateRide(entityId).GetRiders()]


def _IsPlayer(entityId):
    return compFactory.CreateEngineType(entityId).GetEngineTypeStr() == _PLAYER


def _Upgrades(vehicleId, state):
    return VehicleLogic.UpgradeItems(vehicleId, state["Inventory"])


@Listen(Events.DamageEvent)
def DamageEvent(args):
    """引擎伤害 -> 原作 hurt. 原作 skipAttackInteraction: 乘客近战打不到自己坐的载具."""
    entityId, cause = args["entityId"], args["cause"]
    state = VehicleServer.GetState(entityId)
    if state is None:
        return
    # 引擎把岩浆接触也报成 fire (每 tick 每格一次, 实测); 岩浆伤害由 TickEnd 的 lavaHurt 算, 这里不重复扣
    if cause == "fire" and state["isInLava"]:
        return
    if cause in _DISCARD_CAUSES:
        VehicleServer.Destroy(entityId, drop=False)
        return
    if cause not in _CAUSES:
        return
    srcId, projectileId = args["srcId"], args["projectileId"]
    player = srcId if srcId and _IsPlayer(srcId) else None
    direct = _CAUSES[cause] and not projectileId
    if player and direct and player in _Riders(entityId):
        return
    fire = cause == "fire" or bool(projectileId) and \
        compFactory.CreateEngineType(projectileId).GetEngineTypeStr() in _FIREBALLS
    Hurt(entityId, args["damage"], fire, cause == "fire", player, direct)


@Listen(Events.OnFireHurtEvent)
def OnFireHurtEvent(args):
    """原作 setRemainingFireTicks 恒为 0: 载具不会着火."""
    if VehicleServer.GetState(args["victim"]) is not None:
        args["cancelIgnite"] = True


def Hurt(entityId, amount, fire=False, inFire=False, player=None, direct=False):
    """原作 hurt (C/entity/VehicleEntity.java:372-421). 调用后载具可能已移除 (VehicleServer.GetState 为 None).

    :param bool fire: 火焰类伤害 (DamageTypeTags.IS_FIRE), 按防火属性减免
    :param bool inFire: 站在火里 (DamageTypes.IN_FIRE), 有 10 tick 冷却
    :param player: 伤害的归属 (source.getEntity) 是玩家时为其 id
    :param bool direct: 直接来源就是归属本身 (近战, source.isDirect)
    """
    state = VehicleServer.GetState(entityId)
    # 生命为 0 即正在移除 (原作 isRemoved): 坠毁爆炸会炸到载具自己
    if state is None or state["VehicleHealth"] <= 0 or not amount >= 0:
        return
    vehicleId = VehicleServer.GetVehicleId(entityId)
    upgrades = _Upgrades(vehicleId, state)
    if fire:
        amount *= DamageLogic.FireMultiplier(VehicleLogic.GetAdditive(vehicleId, "fireResistance", upgrades))
        if amount <= 0:
            return
    if inFire:
        if state["inFireDamageCooldown"] > 0:
            return
        state["inFireDamageCooldown"] = 10
    if player and GameComp.GetPlayerGameType(player) == enum.GameType.Creative:
        VehicleServer.Destroy(entityId, creative=True)
        return
    if player and direct and not _Riders(entityId):
        amount = DamageLogic.PlayerMinimum(amount)
    DamageLogic.Wobble(state, amount)
    VehicleServer.Sync(entityId, {"hurtTime": 10, "hurtDir": state["hurtDir"], "damage": state["damage"]})
    loss = DamageLogic.HealthLoss(amount, VehicleLogic.GetStat(vehicleId, "durability", upgrades),
                                  SettingsServer.Get("damagePerHealthPoint"))
    _ApplyDamage(entityId, vehicleId, state, loss, not (player and direct))


def _ApplyDamage(entityId, vehicleId, state, amount, force):
    """原作 applyDamage (:434-474): 生命归零时移除; 被外力 (直接来源不是玩家) 打毁且该载具可坠毁爆炸时在原位爆炸,
    再按配置掉落 (VehicleServer.Destroy). 驾驶员是玩家时记统计: 归零时 crashes + 1, 否则 damage_received + round(amount * 20)."""
    health = state["VehicleHealth"] - amount
    pilot = SeatLogic.PassengerInSeat(vehicleId, state["SeatAssignments"], _Riders(entityId), 0)
    player = pilot if pilot is not None and _IsPlayer(pilot) else None
    if health > 0:
        _SetHealth(entityId, state, health)
        if player:
            StatsServer.Add(player, "damage_received", int(math.floor(amount * 20.0 + 0.5)))
        return
    if player:
        StatsServer.Add(player, "crashes", 1)
    state["VehicleHealth"] = 0.0
    if force and DamageLogic.CanExplodeOnCrash(vehicleId) and SettingsServer.Get("enableCrashExplosion"):
        _Explode(entityId)
    VehicleServer.Destroy(entityId)


def _Explode(entityId):
    """原作 level().explode(this, ..., crashExplosionRadius, enableCrashFire, 破坏方块 ? MOB : NONE); MOB 还要 mobGriefing 开.
    在移除载具之前调用, 掉落物才不会被炸掉 (原作先移除, 爆炸再掉落)."""
    breaks = SettingsServer.Get("enableCrashBlockDestruction") \
        and GameComp.GetGameRulesInfoServer()["cheat_info"]["mob_griefing"]
    serverUtil.Explode(entityId, compFactory.CreatePos(entityId).GetFootPos(), float(SettingsServer.Get("crashExplosionRadius")),
                       SettingsServer.Get("enableCrashFire"), breaks)


def _SetHealth(entityId, state, health):
    """改生命值并存档, 停放休眠的载具随之唤醒 (客户端在 TickEnd 同步)."""
    if health != state["VehicleHealth"]:
        state["VehicleHealth"] = health
        state["idleTicks"] = 0
        VehicleServer.Save(entityId, "VehicleHealth")


def CollisionDamage(entityId, vehicleId, state, pos):
    """原作碰撞伤害: 驾驶员客户端在 move 之后按位移误差算碰撞量上报 (CollisionMessage), 服务端以摔落伤害走 hurt,
    载具因此损毁时驾驶员受坠毁伤害. 这里在 PhysicsLogic.Collide 之后用服务端的预测与实际位置算, 不经客户端 (见移植偏差).

    :param pos: 上一次位移之后的实际位置
    """
    if not (state["horizontalCollision"] or state["verticalCollision"]) or not SettingsServer.Get("collisionDamage"):
        return
    pilot = state["pilot"]
    if not state["pilotIsPlayer"]:
        return
    collision = DamageLogic.Collision(state["movement"], state["prediction"], pos, state["verticalCollision"],
                                      state["gravity"], state["hurtTime"])
    if collision <= 0:
        return
    applied = collision * SettingsServer.Get("collisionDamageMultiplier")
    Hurt(entityId, applied)
    if VehicleServer.GetState(entityId) is None:
        damage = DamageLogic.CrashDamage(applied, SettingsServer.Get("crashDamage"), SettingsServer.Get("preventKillThroughCrash"),
                                         compFactory.CreateAttr(pilot).GetAttrValue(enum.AttrType.HEALTH))
        # 原作照样调 hurt (生命不足 1 时为负数, 原版会回血); 这里只在大于 0 时扣
        if damage > 0:
            compFactory.CreateHurt(pilot).Hurt(damage, "fall", None, None, False)


def Repair(playerId, entityId):
    """原作 interact 的修理分支 (:911-943): 生命 < 1 且玩家不是该载具乘客时修理 repairSpeed, 消耗饱食度,
    动作栏提示百分比 (按生命值着色), 播 repair 音; 修理粒子只在修理的玩家客户端生成 (同原作在交互的客户端生成).

    :return: 是否修理了 (修理时不再上车或做别的潜行交互)
    """
    state = VehicleServer.GetState(entityId)
    if state is None or state["VehicleHealth"] >= 1.0 or playerId in _Riders(entityId):
        return False
    serverUtil.CauseFoodExhaustion(playerId, SettingsServer.Get("repairExhaustion"))
    _SetHealth(entityId, state, min(1.0, state["VehicleHealth"] + SettingsServer.Get("repairSpeed")))
    health = state["VehicleHealth"]
    FxServer.ActionBar(playerId, "immersive_aircraft.repair", [int(health * 100.0)], DamageLogic.RepairColor(health))
    dim = compFactory.CreateDimension(entityId).GetEntityDimensionId()
    FxServer.Sound(dim, "immersive_aircraft.repair", compFactory.CreatePos(entityId).GetFootPos(), 1.0, 0.7 + random.random() * 0.2)
    Call(playerId, _CLIENT_REPAIR, entityId)
    return True


def TickEnd(entityId, vehicleId, state):
    """原作 tick 里伤害相关的其余部分, 由 PhysicsServer 在 tick 末尾调用:
    摇晃与火焰冷却衰减 -> 岩浆 (lavaHurt) -> 自动回血 -> 交互提示文字 -> 同步 -> 附加碰撞盒.
    原作的衰减与岩浆在位移之前; 它们只影响受击时的摇晃与下一 tick 开头的碰撞量, 引擎伤害都在两 tick 之间到达,
    所以挪到末尾 (按同样的先后) 结果相同, 且岩浆用的是本 tick 的 isInLava.
    """
    DamageLogic.TickWobble(state)
    if state["inFireDamageCooldown"] > 0:
        state["inFireDamageCooldown"] -= 1
    if state["isInLava"] and state["tickCount"] % 10 == 0:
        Hurt(entityId, 4.0, True)
        if VehicleServer.GetState(entityId) is None:
            return
    Regenerate(entityId, vehicleId, state)
    _UpdateInteractText(entityId, state)
    underWater = state["wasTouchingWater"] and serverUtil.EyeInWater(entityId, Config.SIZES[vehicleId][1])
    fields = {"VehicleHealth": state["VehicleHealth"], "underWater": underWater}
    if state["hurtTime"] == 0:
        fields["hurtTime"] = 0
    VehicleServer.Sync(entityId, fields, True)
    _UpdateHitboxes(entityId, vehicleId, state)


def Regenerate(entityId, vehicleId, state):
    """自动回血, 按载具的 tickCount 计时; 停放休眠时由 SeatServer 逐 tick 调用."""
    interval = SettingsServer.Get("regenerateHealthEveryNTicks")
    if interval > 0 and state["tickCount"] % interval == 0:
        durability = VehicleLogic.GetStat(vehicleId, "durability", _Upgrades(vehicleId, state))
        _SetHealth(entityId, state, min(1.0, state["VehicleHealth"] + 0.05 / durability))


def _UpdateInteractText(entityId, state):
    """潜行交互的提示文字 (触屏交互按钮): 受损 "修理", 满血 "打开" (原作满血潜行交互请驾驶员下车或打开库存, 见 SeatServer).
    文字在实体 JSON 的两个 minecraft:interact 组件组里; 生命只在脚本状态里, 跨过 1 时 (含加载后第一个 tick) 触发实体事件切换."""
    full = state["VehicleHealth"] >= 1.0
    if state["interactFull"] != full and compFactory.CreateEntityEvent(entityId).TriggerCustomEvent(
            entityId, _OPEN_EVENT if full else _REPAIR_EVENT):
        state["interactFull"] = full


def _UpdateHitboxes(entityId, vehicleId, state):
    """附加碰撞盒随姿态变换 (原作 getAdditionalShapes 每 tick 按量化后的偏航, 俯仰, 翻滚变换盒中心). 引擎的盒不随偏航旋转,
    用 AddActorComponent 重写整个 custom_hit_test (约 260 µs/次): 量化角度没变时不算, 任一盒中心偏移超过 0.25 格才写."""
    if not Config.AIRCRAFT[vehicleId]["boundingBoxes"]:
        return
    angles = tuple(VehicleLogic.Quantize(state[key]) for key in ("yRot", "xRot", "roll"))
    if angles == state["hitboxAngles"]:
        return
    state["hitboxAngles"] = angles
    centers = DamageLogic.BoxCenters(vehicleId, *angles)
    if DamageLogic.HitboxesMoved(state["hitboxCenters"], centers, _HITBOX_THRESHOLD):
        compFactory.CreateEntityEvent(entityId).AddActorComponent(
            "minecraft:custom_hit_test", json.dumps(DamageLogic.HitTest(vehicleId, centers)))
        state["hitboxCenters"] = centers
