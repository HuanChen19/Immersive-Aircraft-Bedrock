# -*- coding: utf-8 -*-
"""载具库存客户端: 查询服务端同步来的功能槽 (武器, 升级, 染料, 旗帜, 助推, 锅炉; 货舱不同步) 与助推状态.

字段由 InventoryServer (功能槽) 与 PhysicsServer (boosting: 剩余助推 > 0) 经 VehicleServer.Sync 下发, 存在 VehicleClient.
"""
from .. import clientUtil
from ..Script_Vehicle import VehicleClient
from . import InventoryLogic


def Item(entityId, slot):
    """本端载具一个功能槽的物品信息字典, 空槽或载具不在本端时为 None."""
    item = VehicleClient.Get(entityId, InventoryLogic.SlotKey(slot))
    # QuMod 允许客户端经服务端转发调用别的客户端, 同步来的值用之前先校验
    return item if isinstance(item, dict) and isinstance(item.get("newItemName"), basestring) else None


def Inventory(entityId):
    """本端载具的功能槽 {槽位号: 物品信息字典} (只含非空槽), 载具不在本端时为空."""
    vehicleId = clientUtil.VehicleId(entityId)
    if not vehicleId:
        return {}
    items = ((slot, Item(entityId, slot)) for slot in InventoryLogic.FunctionSlots(vehicleId))
    return dict((slot, item) for slot, item in items if item)


def CanBoost(entityId):
    """原作 canBoost (客户端): 同步来的助推槽有物品, 且服务端不在助推中."""
    vehicleId = clientUtil.VehicleId(entityId)
    return bool(vehicleId) and InventoryLogic.CanBoost(vehicleId, Inventory(entityId),
                                                       VehicleClient.Get(entityId, "boosting", False))
