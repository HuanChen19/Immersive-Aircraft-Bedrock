# -*- coding: utf-8 -*-
"""载具物品服务端: 右键放置载具 (原作 C/item/VehicleItem.java)."""
import math

from ..QuModLibs.Server import *
from ..Config import Aircraft as Config
from ..Script_Common import FxServer, MathLogic
from ..Script_Inventory import InventoryServer
from ..Script_Vehicle import VehicleLogic, VehicleServer

# 原作 1.21.1 的 block_interaction_range: 生存 4.5, 创造再加 0.5
_REACH = 4.5
_CREATIVE_REACH = 5.0
# 落点旁边的地形高出时最多把载具抬高几格 (原作不抬)
_MAX_LIFT = 1.0
_RED = "§c"
# 原作 VoxelShape 的容差, 也吸收射线命中点的浮点误差
_EPSILON = 1e-7
# 射线命中点是单精度, 与方块面比较时的容差
_HIT_EPSILON = 1e-4
_BOATS = (enum.EntityType.BoatRideable, enum.EntityType.ChestBoatRideable)


@Listen(Events.ServerItemTryUseEvent)
def ServerItemTryUseEvent(args):
    _Use(args["playerId"], args["itemDict"])


@Listen(Events.ServerItemUseOnEvent)
def ServerItemUseOnEvent(args):
    # 对方块使用时引擎不触发 ServerItemTryUseEvent; 原作只有 use, 对着方块右键同样走 use
    _Use(args["entityId"], args["itemDict"])


def _Use(playerId, item):
    """VehicleItem.use: 视线射线 (可命中液体) 命中方块, 且命中点放得下时, 在那里生成载具, 朝向同玩家; 非创造消耗物品."""
    vehicleId = VehicleLogic.VehicleIdOf(item["newItemName"]) if item else None
    if not vehicleId:
        return
    # 物品事件的字典默认不带 userData (没调 GetUserDataInEvent), 染色, 库存, 名字都在 userData 里, 改读手持物品
    item = compFactory.CreateItem(playerId).GetPlayerItem(enum.ItemPosType.CARRIED, 0, True) or item
    creative = GameComp.GetPlayerGameType(playerId) == enum.GameType.Creative
    reach = _CREATIVE_REACH if creative else _REACH
    eye = compFactory.CreatePos(playerId).GetPos()
    pitch, yaw = compFactory.CreateRot(playerId).GetRot()
    dim = compFactory.CreateDimension(playerId).GetEntityDimensionId()
    target = _Target(dim, eye, serverApi.GetDirFromRot((pitch, yaw)), reach)
    if target is None:
        FxServer.ActionBar(playerId, "immersive_aircraft.tooltip.no_target", color=_RED)
        return
    pos = _FindSpace(dim, vehicleId, target[0], target[1], playerId)
    if pos is None:
        FxServer.ActionBar(playerId, "immersive_aircraft.tooltip.no_space", color=_RED)
        return
    entityId = System.CreateEngineEntityByTypeStr(item["newItemName"], pos, (0.0, yaw), dim)
    VehicleServer.ReadItemTag(entityId, item)
    InventoryServer.SyncSlots(entityId)
    if not creative:
        itemComp = compFactory.CreateItem(playerId)
        itemComp.SetInvItemNum(itemComp.GetSelectSlotId(), item["count"] - 1)


def _Target(dim, eye, direction, reach):
    """视线在 reach 格内的 (落点, 最多可抬高几格): 穿过草, 花等没有碰撞的方块, 取第一个有碰撞的方块或液体; 后面没有时取第一个命中的方块, 什么都没命中返回 None."""
    blockInfo = compFactory.CreateBlockInfo(levelId)
    first = None
    # 射线长度只收整数, 取整后再按原作距离筛; 命中结果由近到远
    for hit in serverApi.getEntitiesOrBlockFromRay(dim, eye, direction, int(math.ceil(reach)), True,
                                                   enum.RayFilterType.OnlyBlocks) or []:
        pos = hit["hitPos"]
        if MathLogic.Length(MathLogic.Sub(pos, eye)) > reach:
            break
        box = _BlockBox(blockInfo, hit["pos"], dim)
        if box or blockInfo.GetLiquidBlock(hit["pos"], dim):
            # 抬头打到方块底面时不抬, 否则会穿过薄天花板放到楼上
            underside = box and direction[1] > 0 and pos[1] - box["min"][1] < _HIT_EPSILON
            return pos, 0.0 if underside else _MAX_LIFT
        first = first or (pos, _MAX_LIFT)
    return first


def _FindSpace(dim, vehicleId, pos, maxLift, playerId):
    """载具放得下的位置: 碰撞箱 (脚底居中) 被方块挡住时抬到方块顶上, 最多 maxLift 格; 抬不过去或被实体挡住返回 None. 放置者自己不算阻挡."""
    width, height = Config.SIZES[vehicleId]
    x, y, z = pos
    while y - pos[1] <= maxLift + _HIT_EPSILON:
        low = (x - width / 2, y, z - width / 2)
        high = (x + width / 2, y + height, z + width / 2)
        top = _BlockTop(dim, low, high)
        if top is None:
            others = GameComp.GetEntitiesInSquareArea(None, low, high, dim) or []
            return None if any(entityId != playerId and _CanCollide(entityId) for entityId in others) else (x, y, z)
        y = top
    return None


def _BlockTop(dim, low, high):
    """与箱子重叠的方块碰撞盒的最高顶面, 没有重叠返回 None."""
    blockInfo = compFactory.CreateBlockInfo(levelId)
    tops = []
    # 往下多查一格: 栅栏, 墙的碰撞箱高 1.5 格
    for x in range(int(math.floor(low[0])), int(math.floor(high[0])) + 1):
        for y in range(int(math.floor(low[1])) - 1, int(math.floor(high[1])) + 1):
            for z in range(int(math.floor(low[2])), int(math.floor(high[2])) + 1):
                box = _BlockBox(blockInfo, (x, y, z), dim)
                if box and _Overlaps(low, high, box["min"], box["max"]):
                    tops.append(box["max"][1])
    return max(tops) if tops else None


def _BlockBox(blockInfo, pos, dim):
    """方块的碰撞盒 (世界坐标), 没有碰撞返回 None."""
    box = blockInfo.GetBlockCollision(pos, dim)
    # 没有碰撞的方块返回全 0 的盒
    return box if box["min"] != box["max"] else None


def _Overlaps(lowA, highA, lowB, highB):
    return all(lowA[i] < highB[i] - _EPSILON and lowB[i] < highA[i] - _EPSILON for i in range(3))


def _CanCollide(entityId):
    """原作 VehicleEntity.canCollide: canBeCollidedWith (船, 矿车, 载具) 或 isPushable (活着且不是旁观者的生物)."""
    entityType = compFactory.CreateEngineType(entityId).GetEngineType()
    if entityType in _BOATS or entityType & enum.EntityType.Minecart:
        return True
    if not entityType & enum.EntityType.Mob or not GameComp.IsEntityAlive(entityId):
        return False
    return entityType != enum.EntityType.Player or GameComp.GetPlayerGameType(entityId) != enum.GameType.Spectator
