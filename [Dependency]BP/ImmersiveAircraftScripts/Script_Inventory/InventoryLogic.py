# -*- coding: utf-8 -*-
"""载具库存 (双端共用, 不依赖引擎): 槽位放入规则与堆叠上限 (原作 C/entity/inventory/VehicleInventoryDescription.java,
C/screen/slot/*), 助推 (原作 C/entity/InventoryVehicleEntity.java 的 boost, canBoost).

inventory 参数都是 VehicleServer 状态里的 Inventory 结构: 槽位号 -> 物品信息字典, 只含非空槽. 槽位类型见 VehicleLogic.SlotTypes.
"""
from ..Config import Aircraft, Inventory as Config, Upgrades
from ..Script_Vehicle import EngineLogic, VehicleLogic

# 载具 id -> 功能槽 (货舱 inventory 以外) 的槽位号, 这些槽同步给附近客户端
_FUNCTION_SLOTS = dict((vehicleId, [slot for slot, kind in enumerate(VehicleLogic.SlotTypes(vehicleId)) if kind != "inventory"])
                       for vehicleId in Aircraft.AIRCRAFT)
# 载具 id -> 助推槽的槽位号 (原作 getSlots(BOOSTER))
_BOOSTER_SLOTS = dict((vehicleId, [slot for slot, kind in enumerate(VehicleLogic.SlotTypes(vehicleId)) if kind == "booster"])
                      for vehicleId in Aircraft.AIRCRAFT)


def SlotKey(slot):
    """功能槽在 VehicleServer.Sync 里的字段名."""
    return "slot%d" % slot


def FunctionSlots(vehicleId):
    return _FUNCTION_SLOTS[vehicleId]


def BoosterSlots(vehicleId):
    return _BOOSTER_SLOTS[vehicleId]


def CanPlace(vehicleId, inventory, slot, name, setting):
    """原作 canPlaceItem (各槽位 Slot.mayPlace), 只看物品 id: inventory 任何物品; boiler 燃烧时间 > 0 (含液体桶);
    upgrade 是升级物品且所有升级槽里没有同种 (含目标槽自己); weapon / booster / banner / dye 见 Config.SLOT_ITEMS.

    :param str name: 物品 id (newItemName)
    :param setting: 读世界级配置的函数 (服务端传 SettingsServer.Get)
    """
    kind = VehicleLogic.SlotTypes(vehicleId)[slot]
    if kind == "inventory":
        return True
    if kind == "boiler":
        return EngineLogic.FuelTime(name, setting) > 0
    if kind == "upgrade":
        return name in Upgrades.UPGRADES and name not in VehicleLogic.UpgradeItems(vehicleId, inventory)
    return name in Config.SLOT_ITEMS[kind]


def SlotLimit(vehicleId, slot):
    """槽位自己的堆叠上限, 没有 (inventory, boiler: 只受物品自身上限) 为 None."""
    return Config.SLOT_LIMITS.get(VehicleLogic.SlotTypes(vehicleId)[slot])


def SlotItem(item):
    """引擎物品信息字典 -> 库存存的格式 {newItemName, newAuxValue, count[, userData]} (附魔, 耐久, 名字, extraId 都在 userData);
    空 (None, {}, 空气, 数量 <= 0) 为 None."""
    if not item or item.get("count", 0) <= 0 or item.get("newItemName") in (None, "minecraft:air"):
        return None
    result = {"newItemName": item["newItemName"], "newAuxValue": item["newAuxValue"], "count": item["count"]}
    if item.get("userData"):
        result["userData"] = item["userData"]
    return result


def SplitStack(item, limit):
    """超过上限的部分分出来: (留在槽里的, 多出的); limit 为 None 或没超时多出的为 None."""
    if limit is None or item["count"] <= limit:
        return item, None
    return dict(item, count=limit), dict(item, count=item["count"] - limit)


def VehicleSlot(vehicleId, uiSlot):
    """载具界面的 netease_ui_container 槽位号 -> 载具槽位号, 不在这种载具的范围内为 None."""
    slot = uiSlot - Config.SCREEN_SLOT_OFFSET
    return slot if 0 <= slot < len(VehicleLogic.SlotTypes(vehicleId)) else None


def FlightDuration(item):
    """原作 boost 里火箭的 Fireworks.flightDuration, 没有烟花数据 (含空槽) 按 1.
    基岩火箭的飞行时长在物品 userData 的 Fireworks.Flight (NBT byte, 读回时包成 {"__type__", "__value__"})."""
    fireworks = (item.get("userData") or {}).get("Fireworks") if item else None
    if not isinstance(fireworks, dict) or "Flight" not in fireworks:
        return 1
    return fireworks["Flight"]["__value__"]


def CanBoost(vehicleId, inventory, boosting):
    """原作 canBoost: 任一助推槽非空, 且剩余助推 <= 0.

    :param bool boosting: 剩余助推 > 0
    """
    return not boosting and any(inventory.get(slot) for slot in _BOOSTER_SLOTS[vehicleId])


def Boost(vehicleId, inventory):
    """原作 boost (C/entity/InventoryVehicleEntity.java:207-217): 每个助推槽 (含空槽) 取火箭的飞行时长, 非空的扣 1 个.

    :return: (剩余助推 tick = 飞行时长之和 * 50, {槽位号: 扣过之后的物品, 扣完为 None})
    """
    length, changed = 0, {}
    for slot in _BOOSTER_SLOTS[vehicleId]:
        item = inventory.get(slot)
        length += FlightDuration(item)
        if item:
            changed[slot] = dict(item, count=item["count"] - 1) if item["count"] > 1 else None
    return length * 50, changed
