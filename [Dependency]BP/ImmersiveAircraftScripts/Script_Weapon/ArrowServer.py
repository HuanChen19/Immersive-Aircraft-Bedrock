# -*- coding: utf-8 -*-
"""重弩射出的原版箭 (原作 HeavyCrossbow.getBullet: new Arrow(..., ammoStack), pickup = DISALLOWED): 生成, 伤害, 打中载具, 禁止拾取.

箭本身的飞行, 碰撞与药箭效果都交给引擎. 引擎的箭有几处与原作不同, 这里改掉:
初速度自带随机偏差 (原版 arrow.json 的 uncertainty), 生成后立即写回精确初速度; 伤害是基岩的公式, 在 DamageEvent 里改成
原版 AbstractArrow 的 ceil(命中时速度 * 2.0), 必须在 DamageServer 之前注册 (modMain), DamageServer 才按改后的伤害扣载具生命;
打中载具时引擎不移除箭 (载具不受引擎伤害), 箭会停在载具里每 tick 再打一次 (实测), 这里改成原作的打中即 discard.
本模组的箭在实体存档里记一个标记 (随箭存档, 重进世界后仍认得出).
"""
import math

from ..QuModLibs.Server import *
from ..Config import Weapon as Config
from ..Script_Common import MathLogic
from ..Script_Vehicle import VehicleServer

_MARK = "immersive_aircraft_arrow"
_ENTITY_HIT = "ENTITY"
_CAUSE = "projectile"
_projectileComp = compFactory.CreateProjectile(levelId)
_spent = set()  # 打中过载具, 等下一帧移除的箭


def Spawn(ownerId, pos, velocity, auxValue):
    """在 pos 生成一支原版箭, 主人为 ownerId (攻击者), 初速度 velocity (格 / tick).

    :param int auxValue: 药箭的附加值 (基岩药箭是 minecraft:arrow 的附加值), 普通箭为 0
    """
    arrowId = _projectileComp.CreateProjectileEntity(ownerId, Config.ARROW, {
        "position": tuple(pos), "direction": tuple(velocity), "power": MathLogic.Length(velocity), "auxValue": auxValue})
    if arrowId != "-1":
        compFactory.CreateActorMotion(arrowId).SetMotion(tuple(velocity))
        compFactory.CreateExtraData(arrowId).SetExtraData(_MARK, True)


def _IsOurs(arrowId):
    return bool(arrowId) and bool(compFactory.CreateExtraData(arrowId).GetExtraData(_MARK))


def _Damage(arrowId):
    """原版 AbstractArrow.onHitEntity: ceil(速度 * 2.0); 命中事件与伤害事件里箭的速度还是命中前的 (实测)."""
    speed = MathLogic.Length(compFactory.CreateActorMotion(arrowId).GetMotion() or (0.0, 0.0, 0.0))
    return float(math.ceil(speed * Config.ARROW_BASE_DAMAGE))


@Listen(Events.DamageEvent)
def DamageEvent(args):
    if _IsOurs(args["projectileId"]):
        args["damage"] = _Damage(args["projectileId"])


@Listen(Events.ProjectileDoHitEffectEvent)
def ProjectileDoHitEffectEvent(args):
    """打中载具: 取消引擎的碰撞, 按原作结算一次伤害 (VehicleEntity.hurt), 下一帧移除箭 (原作打中后 discard);
    移除前又碰到载具的碰撞也取消."""
    arrowId, target = args["id"], args["targetId"]
    if args["hitTargetType"] != _ENTITY_HIT or VehicleServer.GetState(target) is None or not _IsOurs(arrowId):
        return
    args["cancel"] = True
    if arrowId not in _spent:
        _spent.add(arrowId)
        compFactory.CreateHurt(target).Hurt(_Damage(arrowId), _CAUSE, args["srcId"], arrowId, True)
        GameComp.AddTimer(0.0, _Remove, arrowId)


def _Remove(arrowId):
    _spent.discard(arrowId)
    DestroyEntity(arrowId)


@Listen("PlayerPickupArrowServerEvent")
def PlayerPickupArrowServerEvent(args):
    """原作 pickup = DISALLOWED: 本模组射出的箭不能拾取 (没找到能把箭本身设成不可拾取的接口)."""
    if _IsOurs(args["arrowId"]):
        args["cancel"] = True
        args["pickupDelay"] = Config.ARROW_NO_PICKUP
