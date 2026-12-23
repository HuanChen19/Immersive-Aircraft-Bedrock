# -*- coding: utf-8 -*-
"""子弹服务端 (原作 C/entity/bullet/BulletEntity.java, 原版 AbstractHurtingProjectile): 生成, 每 tick 改写速度, 命中, 清理.

子弹是引擎投射物 (BP/entities/immersive_aircraft/bullet.json: runtime minecraft:snowball, 重力 0, 惯性 1), 引擎负责方块与实体碰撞;
速度由这里每 tick 按原作公式改写 (WeaponLogic.BulletVelocity). 实测引擎每 tick 先按速度移动, 再触发 EntityTickServerEvent,
事件里 SetMotion 的速度就是下一 tick 的位移.
"""
import time

from ..QuModLibs.Server import *
from .. import serverUtil
from ..Config import Weapon as Config
from ..Script_Common import FxServer, MathLogic
from ..Script_Vehicle import PhysicsLogic
from . import WeaponLogic

_PLAYER = "minecraft:player"
_ENTITY_HIT = "ENTITY"
# 原作 damageSources().thrown(子弹, 主人)
_CAUSE = "projectile"
# 子弹飞出模拟距离后引擎不再 tick 它 (停在原地), 这么久 (秒) 没收到它的 tick 就移除 (原作出了已加载区块即 discard)
_STALE = 1.0

_projectileComp = compFactory.CreateProjectile(levelId)
# 子弹实体 id -> {"owner": 主人, "damage", "dim", "velocity": 写给引擎的速度, "pos": 上一 tick 的位置, "seen": 上次 tick 的时刻,
# "started": 收到过 tick, "age": 飞了多少 tick}
_bullets = {}
_timer = None

serverApi.AddEntityTickEventWhiteList(Config.BULLET)


def Spawn(ownerId, dim, pos, velocity, damage):
    """生成一颗子弹 (BulletWeapon.fire 的 getBullet 与 addFreshEntity).

    :param velocity: 初速度 (格 / tick, 已含散布与载具速度)
    """
    global _timer
    bulletId = _projectileComp.CreateProjectileEntity(ownerId, Config.BULLET, {
        "position": tuple(pos), "direction": tuple(velocity), "power": MathLogic.Length(velocity)})
    if bulletId == "-1":
        return
    _bullets[bulletId] = {"owner": ownerId, "damage": damage, "dim": dim, "velocity": tuple(velocity), "pos": tuple(pos),
                          "seen": time.time(), "started": False, "age": 0}
    if _timer is None:
        _timer = GameComp.AddRepeatedTimer(_STALE, _Sweep)


def _Discard(bulletId):
    _bullets.pop(bulletId, None)
    DestroyEntity(bulletId)


def _Sweep():
    """移除停在模拟距离外的子弹; 没有子弹时停掉计时器.

    shortcut: 按墙钟判断, 服务端卡顿超过 1 s 时飞行中的子弹也会被移除; 有全局 tick 计数时改成按 tick
    """
    global _timer
    now = time.time()
    for bulletId in [bulletId for bulletId, bullet in _bullets.items() if now - bullet["seen"] > _STALE]:
        _Discard(bulletId)
    if not _bullets:
        GameComp.CancelTimer(_timer)
        _timer = None


@Listen(Events.EntityTickServerEvent)
def EntityTickServerEvent(args):
    """AbstractHurtingProjectile.tick 位移之后的部分 (引擎已按速度移动): 主人没了就移除; 这一 tick 开始时 (上次的位置) 在水里
    就在 新位置 - 速度 * 0.25 处冒 4 个气泡 (原作在客户端, 这里由服务端按自己的水判定发), 按是否在水里更新速度,
    BulletEntity.tick 再判速度过小移除. 尾烟在客户端 (WeaponClient)."""
    bulletId = args["entityId"]
    bullet = _bullets.get(bulletId)
    if bullet is None:
        return
    # shortcut: 原作主人移除才 discard, 这里按主人不在线判断 (武器的操作者只会是玩家)
    if bullet["owner"] not in FxServer.Players():
        _Discard(bulletId)
        return
    pos = compFactory.CreatePos(bulletId).GetFootPos()
    bullet["seen"] = time.time()
    # 从开火请求里生成的子弹, 第一次 tick 时引擎还没移动它 (实测); 这一 tick 不算, 速度不变 (比原作晚 1 tick 起飞)
    if not bullet["started"]:
        bullet["started"] = True
        if MathLogic.LengthSqr(MathLogic.Sub(pos, bullet["pos"])) < 1e-6:
            return
    velocity = bullet["velocity"]
    inWater = _InWater(bullet["pos"], bullet["dim"])
    if inWater:
        FxServer.Particle(bullet["dim"], "bubble", MathLogic.Sub(pos, MathLogic.Scale(velocity, 0.25)), velocity, 4)
    bullet["velocity"] = WeaponLogic.BulletVelocity(velocity, inWater)
    bullet["pos"] = pos
    bullet["age"] += 1
    if WeaponLogic.BulletExpired(bullet["velocity"]) or bullet["age"] >= Config.BULLET_MAX_AGE:
        _Discard(bulletId)
        return
    compFactory.CreateActorMotion(bulletId).SetMotion(bullet["velocity"])


def _InWater(pos, dim):
    """原版 isInWater (wasTouchingWater): 碰撞箱缩 0.001 覆盖的格里有不低于箱底的水面."""
    surfaces = [fluid[1:] for fluid in serverUtil.FluidSurfaces(pos, Config.BULLET_SIZE, Config.BULLET_SIZE, dim)]
    return PhysicsLogic.TouchingFluids(surfaces, pos[1] + 0.001)[0]


@Listen(Events.ProjectileDoHitEffectEvent)
def ProjectileDoHitEffectEvent(args):
    """BulletEntity.onHit: 打中方块或实体后由引擎移除 (remove_on_hit); 打中实体时造成伤害 (原作 thrown, 主人为攻击者).
    canHitEntity 不命中的实体取消这次碰撞, 子弹照常飞."""
    bulletId = args["id"]
    bullet = _bullets.get(bulletId)
    if bullet is None:
        return
    if args["hitTargetType"] == _ENTITY_HIT:
        target = args["targetId"]
        if not _CanHit(bullet["owner"], target):
            args["cancel"] = True
            return
        compFactory.CreateHurt(target).Hurt(bullet["damage"], _CAUSE, bullet["owner"], bulletId, True)
    del _bullets[bulletId]


def _CanHit(owner, target):
    """BulletEntity.canHitEntity: 旁观者与死亡实体不命中; 与主人 isPassengerOfSameVehicle (根载具相同) 的不命中:
    主人所骑载具本身 (含它的附加碰撞盒, 事件里是载具) 与它的全部乘客. isPickable 交给引擎 (子弹之间本来就不碰撞)."""
    if not GameComp.IsEntityAlive(target) or compFactory.CreateEngineType(target).GetEngineTypeStr() == _PLAYER \
            and GameComp.GetPlayerGameType(target) == enum.GameType.Spectator:
        return False
    return _RootVehicle(owner) != _RootVehicle(target)


def _RootVehicle(entityId):
    """原版 getRootVehicle: 沿骑乘关系一直往上找."""
    for _ in range(8):
        vehicle = compFactory.CreateRide(entityId).GetEntityRider()
        if not vehicle or vehicle == "-1":
            break
        entityId = vehicle
    return entityId


@Listen(Events.AddEntityServerEvent)
def AddEntityServerEvent(args):
    # 不归这里管的子弹 (随区块从存档加载的, 命令生成的) 下一帧移除: 原作子弹出了已加载区块即 discard, 速度也不存档
    if args["engineTypeStr"] == Config.BULLET:
        GameComp.AddTimer(0.0, _RemoveUnknown, args["id"])


def _RemoveUnknown(bulletId):
    if bulletId not in _bullets:
        DestroyEntity(bulletId)


@Listen(Events.EntityRemoveEvent)
def EntityRemoveEvent(args):
    _bullets.pop(args["id"], None)


@Listen(Events.ChunkAcquireDiscardedServerEvent)
def ChunkAcquireDiscardedServerEvent(args):
    # 随区块卸载的实体不触发 EntityRemoveEvent; 存档里的子弹下次加载时由 AddEntityServerEvent 移除
    for entityId in args["entities"]:
        _bullets.pop(entityId, None)
