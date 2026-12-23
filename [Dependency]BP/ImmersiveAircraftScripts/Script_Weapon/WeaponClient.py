# -*- coding: utf-8 -*-
"""武器客户端 (原作 clientFireWeapons, 各武器的 clientFire 与客户端 tick, ClientMessageHandler.handleFire, 发射物的客户端 tick):
本地玩家操作的武器的开火节奏与开火请求, 望远镜瞄准, 开火粒子, 子弹与小型 TNT 的冒烟.

操作者判断与服务端共用 WeaponLogic.OperatorSeat: 哪些座有人用服务端同步的 occupiedSeats, 自己的座位用 SeatClient.LocalSeat,
武器槽用 InventoryClient 同步来的功能槽; 战斗飞艇炮手只操作内置炮塔 (槽位号 -1). 客户端武器实例按 (载具, 槽位号) 存
(物品字典, [每个挂点的状态]), 槽内物品字典换了 (服务端同步来新的物品) 就重建, 同原作按 ItemStack 身份重建.
挂点状态: roll 旋转炮转角, cooldown 重弩 / 炸弹舱冷却, lastFireTick 望远镜.
"""
import random

from ..QuModLibs.Client import *
from .. import clientUtil
from ..Config import Weapon as Config
from ..Script_Common import FxClient, MathLogic
from ..Script_Input import InputClient
from ..Script_Inventory import InventoryClient
from ..Script_Render import CameraClient
from ..Script_Vehicle import SeatClient, SeatLogic, VehicleClient
from . import ScopeClient, WeaponLogic

_TELESCOPE = "immersive_aircraft:telescope"
# 客户端每 tick 冒烟的发射物 (原版 AbstractHurtingProjectile 的尾烟, TinyTNT 引信中的烟, 都在 位置 + (0, 0.5, 0))
_SMOKING = (Config.BULLET, Config.TINY_TNT)

_posComp = compFactory.CreatePos(playerId)
_weapons = {}  # (载具实体 id, 槽位号) -> (物品字典, [每个挂点的状态]); 炮塔的物品为 None
_smoking = set()  # 本端显示着的子弹与小型 TNT
_timer = None


def _NewState():
    return {"roll": 0.0, "cooldown": 0.0, "lastFireTick": 0}


def _RotaryCannonClientFire(slot, index, state):
    """RotaryCannon.clientFire: 每 4 次发一次开火请求, 方向为本地玩家的视线 (WeaponLogic.ScreenToGlobal; 开着鼠标转向时不含相机下压角)."""
    state["roll"], fire = WeaponLogic.RotaryCannonClientFire(state["roll"])
    if fire:
        Call("OnFire", slot, index, WeaponLogic.ScreenToGlobal(*CameraClient.AimRotation()))


def _CooldownClientFire(slot, index, state):
    """HeavyCrossbow / BombBay.clientFire: 冷却到了就发开火请求; 方向由服务端按挂点与载具姿态算, 这里传零向量."""
    state["cooldown"], fire = WeaponLogic.CooldownClientFire(state["cooldown"])
    if fire:
        Call("OnFire", slot, index, (0.0, 0.0, 0.0))


def _TelescopeClientFire(slot, index, state):
    """Telescope.clientFire: 没在瞄准时本机播开始瞄准音 (原作 LocalPlayer.playSound 只在本机播), 保持瞄准 2 tick; 不发开火请求."""
    state["lastFireTick"], play = WeaponLogic.TelescopeClientFire(state["lastFireTick"])
    if play:
        FxClient.PlaySound(Config.SPYGLASS_USE, _posComp.GetPos())


def _CooldownTick(state, operated):
    state["cooldown"] = WeaponLogic.CooldownTick(state["cooldown"])


def _TelescopeTick(state, operated):
    """Telescope.tick: lastFireTick 减到 0 时操作者本机播停止音 (操作者已不是本地玩家时原作不播)."""
    state["lastFireTick"], stop = WeaponLogic.TelescopeTick(state["lastFireTick"])
    if stop and operated:
        FxClient.PlaySound(Config.SPYGLASS_STOP, _posComp.GetPos())


# 武器物品 id -> clientFire(槽位号, 挂点号, 挂点状态) (原作 WeaponRegistry 与各武器的 clientFire)
_CLIENT_FIRE = {"immersive_aircraft:rotary_cannon": _RotaryCannonClientFire, "immersive_aircraft:heavy_crossbow": _CooldownClientFire,
                "immersive_aircraft:bomb_bay": _CooldownClientFire, _TELESCOPE: _TelescopeClientFire}
# 武器物品 id -> tick(挂点状态, 本地玩家是否仍操作着它) (各武器的 tick 里与本地玩家有关的部分; 转角在 P22)
_WEAPON_TICK = {"immersive_aircraft:heavy_crossbow": _CooldownTick, "immersive_aircraft:bomb_bay": _CooldownTick,
                _TELESCOPE: _TelescopeTick}


def _OperatedWeapons(entityId):
    """本地玩家在该载具上操作的武器 {槽位号: (武器物品 id, 物品字典, 挂点数)} (原作 getWeapons() 中 getOperator() 为本地玩家的).
    战斗飞艇炮手只操作内置炮塔 (WarshipEntity.clientFireWeapons), 槽位号 -1, 物品为 None."""
    vehicleId = clientUtil.VehicleId(entityId)
    if not vehicleId:
        return {}
    seat = SeatClient.LocalSeat(entityId)
    if SeatLogic.HasTurret(vehicleId) and seat == SeatLogic.GUNNER_SEAT:
        return {Config.TURRET_SLOT: (Config.TURRET_WEAPON, None, 1)}
    inventory = InventoryClient.Inventory(entityId)
    occupied = int(VehicleClient.Get(entityId, "occupiedSeats", 0))
    result = {}
    for weaponIndex, slot in enumerate(WeaponLogic.WeaponSlots(vehicleId)):
        item = inventory.get(slot)
        if item is None or item["newItemName"] not in _CLIENT_FIRE or WeaponLogic.OperatorSeat(vehicleId, weaponIndex, occupied) != seat:
            continue
        count = len(WeaponLogic.Mounts(vehicleId, slot, item["newItemName"]))
        if count:
            result[slot] = (item["newItemName"], item, count)
    return result


def _OperatesWeapon(entityId):
    return bool(_OperatedWeapons(entityId))


def _FireWeapons(entityId):
    """原作 clientFireWeapons: 本地玩家操作的每个武器实例各 clientFire 一次 (InputClient 在按住使用键时每 tick 调用).
    炮塔的挂点号是 -1 (原作 turret.clientFire(-1))."""
    for slot, (name, item, count) in sorted(_OperatedWeapons(entityId).items()):
        weapon = _weapons.get((entityId, slot))
        if weapon is None or weapon[0] is not item:
            weapon = _weapons[(entityId, slot)] = (item, [_NewState() for _ in range(count)])
        for index in range(count):
            _CLIENT_FIRE[name](slot, Config.TURRET_SLOT if slot == Config.TURRET_SLOT else index, weapon[1][index])


def _TickWeapons(entityId):
    """各武器 tick 的客户端部分 (InputClient 在 clientFireWeapons 之后每 tick 调用, 同原作先开火后载具 tick), 再按
    isScoping (本地玩家操作着正在瞄准的望远镜) 进入或退出瞄准. entityId 为 None 表示本地玩家已不在载具上:
    原作的武器实例此后照常 tick (冷却与瞄准很快归零, 操作者已不是本地玩家, 不播停止音), 这里直接归零并退出瞄准."""
    if entityId is None:
        for _, states in _weapons.values():
            for state in states:
                state["cooldown"], state["lastFireTick"] = 0.0, 0
        ScopeClient.SetScoping(False)
        return
    if not _weapons:  # 还没开过火: 没有要 tick 的武器实例, 省掉每 tick 的操作者计算
        return
    operated = _OperatedWeapons(entityId)
    scoping = False
    for (vehicle, slot), (item, states) in _weapons.items():
        if vehicle != entityId:
            continue
        name = item["newItemName"] if item else Config.TURRET_WEAPON
        current = slot in operated and operated[slot][1] is item
        tick = _WEAPON_TICK.get(name)
        for state in states:
            if tick:
                tick(state, current)
            scoping = scoping or name == _TELESCOPE and current and state["lastFireTick"] > 0
    ScopeClient.SetScoping(scoping)


def Cooldown(entityId, slot, index):
    """HeavyCrossbow.getCooldown (0..1): 本端该武器实例的冷却进度, 给 P22 的战斗飞艇 turret_cooldown 动画 (炮塔 slot = index = -1).
    原作只有操作者本机的冷却会变, 别的客户端恒为 0."""
    weapon = _weapons.get((entityId, slot))
    index = 0 if slot == Config.TURRET_SLOT else index
    return WeaponLogic.CooldownProgress(weapon[1][index]["cooldown"]) if weapon and index < len(weapon[1]) else 0.0


def Roll(entityId, slot, index, item):
    """RotationalManager.roll (弧度): 本端该挂点的旋转炮转了多少 (只有本地玩家开火时转, 别的客户端恒为 0, 同原作); 给 P22 的炮管自转.
    槽里的物品换了 (item 不是同一个字典) 时原作的武器实例已重建, 为 0."""
    weapon = _weapons.get((entityId, slot))
    return weapon[1][index]["roll"] if weapon and weapon[0] is item and index < len(weapon[1]) else 0.0


InputClient.OPERATES_WEAPON.append(_OperatesWeapon)
InputClient.FIRE_WEAPONS.append(_FireWeapons)
InputClient.WEAPON_TICKS.append(_TickWeapons)


@AllowCall
def OnFireResponse(pos, velocity):
    """原作 FireResponse / handleFire: 在炮口生成 5 个小火焰与 5 个烟, 速度每轴再加 (rand - 0.5) * 0.1."""
    if not MathLogic.IsVec3(pos) or not MathLogic.IsVec3(velocity):
        return
    for name in ("small_flame", "smoke"):
        for _ in range(5):
            FxClient.PlayParticle(name, pos, tuple(v + (random.random() - 0.5) * 0.1 for v in velocity))


@Listen(Events.AddEntityClientEvent)
def AddEntityClientEvent(args):
    global _timer
    if args["engineTypeStr"] in _SMOKING:
        _smoking.add(args["id"])
        if _timer is None:
            _timer = GameComp.AddRepeatedTimer(0.05, _TickSmoke)


@Listen(Events.RemoveEntityClientEvent)
def RemoveEntityClientEvent(args):
    global _timer
    entityId = args["id"]
    for key in [key for key in _weapons if key[0] == entityId]:
        del _weapons[key]
    if entityId in _smoking:
        _smoking.discard(entityId)
        if not _smoking:
            GameComp.CancelTimer(_timer)
            _timer = None


def _TickSmoke():
    """子弹与小型 TNT 的客户端 tick: 每 tick 在 位置 + (0, 0.5, 0) 处冒一个烟 (速度 0). 子弹的水中气泡由服务端发 (BulletServer)."""
    for entityId in list(_smoking):
        pos = compFactory.CreatePos(entityId).GetFootPos()
        if pos is None:  # 已不在本端却没收到移除事件
            RemoveEntityClientEvent({"id": entityId})
            continue
        FxClient.PlayParticle("smoke", (pos[0], pos[1] + 0.5, pos[2]))
