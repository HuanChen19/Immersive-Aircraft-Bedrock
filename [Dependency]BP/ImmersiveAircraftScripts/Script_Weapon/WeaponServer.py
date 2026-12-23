# -*- coding: utf-8 -*-
"""武器服务端 (原作 InventoryVehicleEntity 的武器部分, BulletWeapon 与各武器的服务端部分, WarshipEntity 的炮塔): 开火请求
(原作 FireMessage) 的校验, 射速额度, 弹药结算, 开火 (子弹 / 箭 / 炸弹, 开火粒子, 声音).

武器实例的状态 (原作 Weapon 对象, 不存档) 在 VehicleServer 状态的 weapons: 槽位号 -> (槽内物品字典, [每个挂点的状态]);
战斗飞艇的内置炮塔在槽位号 -1 (物品为 None, 一个挂点). 原作每 tick 按槽内物品的对象身份核对并重建; 服务端武器没有逐 tick 逻辑,
这里开火时才核对, 结果相同 (换下武器弹药即丢, 原作缺陷). 挂点状态: ammo 弹药, ammoStack 最后一次换弹的弹药物品 (单件副本),
credit / creditTick 射速额度 (WeaponLogic.FireCredit). 望远镜只有客户端效果, 服务端没有它的武器实例.
"""
import random

from ..QuModLibs.Server import *
from ..Config import Weapon as Config
from ..Script_Common import FxServer, MathLogic
from ..Script_Inventory import InventoryServer
from ..Script_Settings import SettingsServer
from ..Script_Vehicle import PhysicsLogic, SeatLogic, VehicleLogic, VehicleServer
from . import ArrowServer, BulletServer, TinyTntServer, WeaponLogic

_CLIENT_FIRE = "Script_Weapon.WeaponClient.OnFireResponse"
# BombBay: 没有 ammoStack 时原作取空物品的 id 查 bombBayEntity
_EMPTY_ITEM = "minecraft:air"


def _Value(value):
    """武器数据里的数值; 字符串为配置键."""
    return SettingsServer.Get(value) if isinstance(value, basestring) else value


def _SpawnBullet(playerId, dim, muzzle, direction, speed, data, weapon):
    """RotaryCannon.getBullet: 子弹, shoot(方向, 4.0, 1.0) 再加载具速度向量."""
    velocity = MathLogic.Add(WeaponLogic.ShootVelocity(direction, data["velocity"], data["inaccuracy"], random.random), speed)
    BulletServer.Spawn(playerId, dim, muzzle, velocity, SettingsServer.Get(data["damage"]))


def _SpawnArrow(playerId, dim, muzzle, direction, speed, data, weapon):
    """HeavyCrossbow.getBullet: 由 ammoStack 生成原版箭 (药箭是 minecraft:arrow 的附加值, 别的弹药或没有时为普通箭),
    shoot(dx, dy + 0.1, dz, 速度, 0) 再加载具速度向量."""
    stack = weapon["ammoStack"]
    aim = MathLogic.Add(direction, (0.0, data["lift"], 0.0))
    velocity = MathLogic.Add(WeaponLogic.ShootVelocity(aim, _Value(data["velocity"]), data["inaccuracy"], random.random), speed)
    ArrowServer.Spawn(playerId, muzzle, velocity, stack["newAuxValue"] if stack and stack["newItemName"] == Config.ARROW else 0)


def _SpawnBomb(playerId, dim, muzzle, direction, speed, data, weapon):
    """BombBay.getBullet: 实体 = bombBayEntity[ammoStack 的物品 id], 查不到时小型 TNT (引信 80); 速度 = 方向 * 0 + 载具速度向量."""
    stack = weapon["ammoStack"]
    name = SettingsServer.Get("bombBayEntity").get(stack["newItemName"] if stack else _EMPTY_ITEM, Config.TINY_TNT)
    velocity = MathLogic.Add(MathLogic.Scale(direction, data["velocity"]), speed)
    if name == Config.TINY_TNT:
        TinyTntServer.Spawn(dim, muzzle, velocity)
        return
    entityId = System.CreateEngineEntityByTypeStr(name, tuple(muzzle), (0.0, 0.0), dim)
    if entityId:
        compFactory.CreateActorMotion(entityId).SetMotion(velocity)


# 武器数据的 projectile -> getBullet(操作者, 维度, 炮口, 方向, 载具速度向量, 武器数据, 挂点状态)
_SPAWN = {"bullet": _SpawnBullet, "arrow": _SpawnArrow, "bomb": _SpawnBomb}


def _SpentAmmo(entityId, state, playerId, data, weapon):
    """BulletWeapon.spentAmmo: 换弹扣的物品经 InventoryServer.SetSlot 写回; 弹药耗尽时提示操作者. 返回是否开火."""
    creative = GameComp.GetPlayerGameType(playerId) == enum.GameType.Creative
    inventory = state["Inventory"]
    fired, weapon["ammo"], slot, ammoStack = WeaponLogic.SpentAmmo(weapon["ammo"], data["ammoPerShot"], inventory,
                                                                   SettingsServer.Get(data["ammunition"]), creative)
    if ammoStack is not None:
        weapon["ammoStack"] = ammoStack
    if slot is not None:
        InventoryServer.SetSlot(entityId, slot, dict(inventory[slot], count=inventory[slot]["count"] - 1))
    if not fired:
        FxServer.ActionBar(playerId, "immersive_aircraft.out_of_ammo")
    return fired


def _Fire(entityId, state, playerId, data, weapon, mount, direction):
    """各武器的 fire = spentAmmo(弹药表, 每发用量) 成功才 BulletWeapon.fire: 炮口 (WeaponLogic.Muzzle) 生成发射物;
    开火粒子 (方向 * 0.25 + 载具速度向量) 发给同维度 32 格内的玩家 (原作发给全部玩家, 客户端只在 32 格内生成);
    声音在载具位置, 音量 1, 音高 0.9 ~ 1.1."""
    if not _SpentAmmo(entityId, state, playerId, data, weapon):
        return
    pos = compFactory.CreatePos(entityId).GetFootPos()
    dim = compFactory.CreateDimension(entityId).GetEntityDimensionId()
    transform = VehicleLogic.VehicleTransform(pos, state["yRot"], state["xRot"], state["roll"])
    muzzle = WeaponLogic.Muzzle(transform, mount, data["barrelOffset"], direction, data["barrelLength"])
    speed = PhysicsLogic.SpeedVector(state)
    _SPAWN[data["projectile"]](playerId, dim, muzzle, direction, speed, data, weapon)
    players = FxServer.PlayersNear(dim, muzzle, FxServer.PARTICLE_RANGE, True)
    if players:
        MultiClientsCall(players, _CLIENT_FIRE, muzzle, MathLogic.Add(MathLogic.Scale(direction, 0.25), speed))
    FxServer.Sound(dim, data["sound"], pos, 1.0, random.random() * 0.2 + 0.9)


def _IsIndex(value):
    return isinstance(value, (int, long)) and not isinstance(value, bool)


def _NewMountState(state):
    return {"ammo": 0, "ammoStack": None, "credit": Config.MAX_FIRE_CREDIT, "creditTick": state["tickCount"]}


def _Weapon(vehicleId, state, slot):
    """原作 getWeapons().get(slot): 武器槽里会开火的武器 -> (物品字典, [每个挂点的状态]), 否则为 None.
    槽内物品字典换了 (对象身份不同) 就重建, 弹药清零 (原作按 ItemStack 身份重建)."""
    item = state["Inventory"].get(slot)
    if slot not in WeaponLogic.WeaponSlots(vehicleId) or item is None or "projectile" not in Config.WEAPONS.get(item["newItemName"], {}):
        state["weapons"].pop(slot, None)
        return None
    weapon = state["weapons"].get(slot)
    if weapon is None or weapon[0] is not item:
        weapon = (item, [_NewMountState(state) for _ in WeaponLogic.Mounts(vehicleId, slot, item["newItemName"])])
        state["weapons"][slot] = weapon
    return weapon


def _Turret(state):
    """战斗飞艇内置炮塔的武器实例 (随载具建立, 不存档)."""
    if Config.TURRET_SLOT not in state["weapons"]:
        state["weapons"][Config.TURRET_SLOT] = (None, [_NewMountState(state)])
    return state["weapons"][Config.TURRET_SLOT]


def Operator(entityId, slot):
    """原作 Weapon.getOperator: 该武器槽的操作者 (乘客实体 id), 没有为 None. 调用方保证是已加载载具的武器槽."""
    state = VehicleServer.GetState(entityId)
    vehicleId = VehicleServer.GetVehicleId(entityId)
    riders = [rider["entityId"] for rider in compFactory.CreateRide(entityId).GetRiders()]
    seats = state["SeatAssignments"]
    seat = WeaponLogic.OperatorSeat(vehicleId, WeaponLogic.WeaponSlots(vehicleId).index(slot),
                                    SeatLogic.OccupiedSeats(vehicleId, seats, riders))
    return SeatLogic.PassengerInSeat(vehicleId, seats, riders, seat)


def _IsTurretGunner(entityId, vehicleId, state, playerId):
    """WarshipEntity.isTurretGunner: 战斗飞艇 1 号座的乘客."""
    if not SeatLogic.HasTurret(vehicleId):
        return False
    riders = [rider["entityId"] for rider in compFactory.CreateRide(entityId).GetRiders()]
    return SeatLogic.PassengerInSeat(vehicleId, state["SeatAssignments"], riders, SeatLogic.GUNNER_SEAT) == playerId


@AllowCall
@InjectRPCPlayerId
def OnFire(playerId, slot, index, direction):
    """原作 FireMessage.receiveServer: 发送者所骑载具 canFireWeapon 时 fireWeapon.
    canFireWeapon: 是乘客, 该槽该挂点有武器实例, 发送者是它的操作者; 战斗飞艇炮手只能开炮塔 (-1, -1), 其他人只能开武器槽的.
    方向: 有 fireDirection 的武器 (重弩, 炸弹舱, 炮塔) 由服务端按挂点与载具姿态算, 客户端传的方向不用 (传零向量);
    旋转炮跟视线, 用客户端按视线算的方向 (WeaponLogic.ScreenToGlobal), 这里只校验是有限的非零向量并归一化.
    另加射速校验 (0.5 例外第 4 条, WeaponLogic.FireCredit, 按载具的 tickCount 计时)."""
    if not _IsIndex(slot) or not _IsIndex(index) or not MathLogic.IsVec3(direction):
        return
    entityId = compFactory.CreateRide(playerId).GetEntityRider()
    state = VehicleServer.GetState(entityId)
    if state is None:
        return
    vehicleId = VehicleServer.GetVehicleId(entityId)
    gunner = _IsTurretGunner(entityId, vehicleId, state, playerId)
    if not WeaponLogic.CanFireSlot(gunner, slot, index):
        return
    if gunner:
        data, mountState = Config.TURRET, _Turret(state)[1][0]
        mount = WeaponLogic.TurretMount(state["turretYaw"].GetSmooth(), state["turretPitch"].GetSmooth(),
                                        state["turretYaw"].Get(1.0), state["turretPitch"].Get(1.0))
    else:
        weapon = _Weapon(vehicleId, state, slot)
        if weapon is None or not 0 <= index < len(weapon[1]) or Operator(entityId, slot) != playerId:
            return
        name = weapon[0]["newItemName"]
        data, mountState = Config.WEAPONS[name], weapon[1][index]
        mount = WeaponLogic.Mounts(vehicleId, slot, name)[index]
    if "fireDirection" in data:
        direction = WeaponLogic.FireDirection(VehicleLogic.NormalTransform(state["yRot"], state["xRot"], state["roll"]),
                                              mount, data["fireDirection"])
    else:
        direction = MathLogic.Normalize(direction)
        if direction == (0.0, 0.0, 0.0):
            return
    allowed, mountState["credit"] = WeaponLogic.FireCredit(mountState["credit"], mountState["creditTick"], state["tickCount"],
                                                           data["fireInterval"])
    mountState["creditTick"] = state["tickCount"]
    if allowed:
        _Fire(entityId, state, playerId, data, mountState, mount, direction)
