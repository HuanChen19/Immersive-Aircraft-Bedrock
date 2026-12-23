# -*- coding: utf-8 -*-
"""载具库存服务端 (原作 InventoryVehicleEntity 的库存部分): 放入规则与每槽堆叠上限, 写槽位的统一入口 (落盘, 功能槽同步),
助推请求 (原作 CommandMessage BOOST).

库存在 VehicleServer 状态的 Inventory (槽位号 -> 物品信息字典, 只存非空槽), 存档, 物品往返与掉落见 VehicleServer.
功能槽 (货舱以外) 经 VehicleServer.Sync 同步给附近客户端 (字段名 InventoryLogic.SlotKey, 客户端读法见 InventoryClient);
货舱只在打开界面时镜像给打开者 (VehicleScreenServer). 助推的计数, 推力与火箭粒子在 PhysicsServer.
"""
from ..QuModLibs.Server import *
from ..Script_Settings import SettingsServer
from ..Script_Vehicle import SeatServer, VehicleLogic, VehicleServer
from . import InventoryLogic

_itemComp = compFactory.CreateItem(levelId)


@Listen(Events.AddEntityServerEvent)
def AddEntityServerEvent(args):
    """载具生成或随区块加载 (VehicleServer 已读回库存) 后同步功能槽."""
    if VehicleServer.GetState(args["id"]) is not None:
        SyncSlots(args["id"])


def SyncSlots(entityId):
    """把全部功能槽交给 VehicleServer.Sync (之后才看到载具的客户端在全量里拿到). 整个库存被替换后调用 (加载, 物品恢复库存)."""
    inventory = VehicleServer.GetState(entityId)["Inventory"]
    VehicleServer.Sync(entityId, dict((InventoryLogic.SlotKey(slot), dict(inventory[slot]) if slot in inventory else None)
                                      for slot in InventoryLogic.FunctionSlots(VehicleServer.GetVehicleId(entityId))))


def CanPlace(entityId, slot, item):
    """原作 canPlaceItem: 该槽能否放入这个物品 (界面放入与快速移动共用, 不看数量). 调用方保证是已加载的载具."""
    return InventoryLogic.CanPlace(VehicleServer.GetVehicleId(entityId), VehicleServer.GetState(entityId)["Inventory"], slot,
                                   item["newItemName"], SettingsServer.Get)


def MaxStackSize(entityId, slot, item):
    """原作 Slot.getMaxStackSize(stack): 该槽最多放几个这种物品, 槽位上限与物品自身上限取小."""
    limit = InventoryLogic.SlotLimit(VehicleServer.GetVehicleId(entityId), slot)
    info = _itemComp.GetItemBasicInfo(item["newItemName"], item["newAuxValue"])
    if info is None:  # 升级物品 P27 才注册, 只有槽位上限
        return limit
    return info["maxStackSize"] if limit is None else min(limit, info["maxStackSize"])


def SetSlot(entityId, slot, item):
    """写槽位的统一入口 (P18 界面, 加油, 助推共用): 写进状态 (None 或数量 <= 0 为清空) 并落盘, 功能槽同步给附近客户端,
    有人开着这架载具的界面时镜像进他的界面槽位. 不校验放入规则 (见 CanPlace). 调用方保证是已加载的载具."""
    # 函数内导入: VehicleScreenServer 导入本模块
    from . import VehicleScreenServer
    state = VehicleServer.GetState(entityId)
    if item and item["count"] > 0:
        state["Inventory"][slot] = item
    else:
        item = None
        state["Inventory"].pop(slot, None)
    VehicleServer.Save(entityId, "Inventory")
    if not VehicleLogic.IsCargoSlot(VehicleServer.GetVehicleId(entityId), slot):
        # 存副本: Sync 按值比较, 调用方之后就地改这个字典也不会被当成已同步
        VehicleServer.Sync(entityId, {InventoryLogic.SlotKey(slot): dict(item) if item else None})
    VehicleScreenServer.Mirror(entityId, slot, item)


@AllowCall
@InjectRPCPlayerId
def OnBoost(playerId):
    """原作 CommandMessage BOOST (C/network/c2s/CommandMessage.java:57-60): 发送者是所骑载具的驾驶员且 canBoost 时助推
    (InventoryLogic.Boost: 每个助推槽扣 1 个火箭, 剩余助推 = 飞行时长之和 * 50). 剩余助推不存档 (原作 BOOST 不在 NBT 里)."""
    entityId = compFactory.CreateRide(playerId).GetEntityRider()
    state = VehicleServer.GetState(entityId)
    if state is None or SeatServer.Pilot(entityId) != playerId:
        return
    vehicleId = VehicleServer.GetVehicleId(entityId)
    if not InventoryLogic.CanBoost(vehicleId, state["Inventory"], state["boost"] > 0):
        return
    state["boost"], changed = InventoryLogic.Boost(vehicleId, state["Inventory"])
    for slot, item in changed.items():
        SetSlot(entityId, slot, item)
