# -*- coding: utf-8 -*-
"""载具属性与变换 (双端共用, 不依赖引擎)."""
import math

from ..Config import Aircraft, Stats, Upgrades
from ..Script_Common import MathLogic

# 载具 id -> {属性名: 基础值}: 只读已注册属性, 未写的取属性默认值 (原作 C/entity/misc/VehicleData.java:30)
_BASE = dict((vehicleId, dict((name, data["properties"].get(name, default)) for name, _, default in Stats.STATS))
             for vehicleId, data in Aircraft.AIRCRAFT.items())

# 载具 id -> 各槽位类型, 下标即槽位号 (原作 VehicleInventoryDescription: 按 inventorySlots 顺序, 每项 cols * rows 个槽依次编号)
_SLOT_TYPES = dict((vehicleId, [slot["type"] for slot in data["inventorySlots"]
                                for _ in range(slot.get("cols", 1) * slot.get("rows", 1))])
                   for vehicleId, data in Aircraft.AIRCRAFT.items())


def IsAirplane(vehicleId):
    """原作类链含 AirplaneEntity (双翼机, 竹制浮筒飞机), 其余是 Rotorcraft; 飞机用油门与推拉杆操控 (useAirplaneControls)."""
    return vehicleId in ("biplane", "bamboo_hopper")


def VehicleIdOf(identifier):
    """实体或物品 identifier (immersive_aircraft:<载具 id>) 对应的载具 id, 不是载具时返回 None."""
    namespace, _, vehicleId = (identifier or "").partition(":")
    return vehicleId if namespace == "immersive_aircraft" and vehicleId in Aircraft.AIRCRAFT else None


def SlotTypes(vehicleId):
    """各槽位的类型 (inventory / boiler / weapon / upgrade / booster / banner / dye), 下标即槽位号."""
    return _SLOT_TYPES[vehicleId]


def IsCargoSlot(vehicleId, slot):
    """货舱槽 (类型 inventory) 返回 True, 功能槽 (武器, 升级, 染料, 旗帜, 助推, 锅炉) 返回 False."""
    return _SLOT_TYPES[vehicleId][slot] == "inventory"


def TotalUpgrade(stat, upgradeItems):
    """升级合计 (原作 C/entity/InventoryVehicleEntity.java:86-104): 从 1 起, 先乘所有负值的 (1 + u), 再加所有正值的 u, 不小于 0.

    :param str stat: 属性名
    :param upgradeItems: 升级槽里的物品 id 列表 (空槽或非升级物品照样可传, 会被跳过)
    """
    values = [Upgrades.UPGRADES[item].get(stat, 0.0) for item in upgradeItems if item in Upgrades.UPGRADES]
    total = 1.0
    for u in values:
        if u < 0:
            total *= u + 1
    for u in values:
        if u > 0:
            total += u
    return max(0.0, total)


def BaseStat(vehicleId, stat):
    """载具数据里的基础值."""
    return _BASE[vehicleId][stat]


def GetStat(vehicleId, stat, upgradeItems):
    """VehicleProperties.get: 基础值 * 升级合计 (基础值为 0 时升级无效)."""
    return _BASE[vehicleId][stat] * TotalUpgrade(stat, upgradeItems)


def GetAdditive(vehicleId, stat, upgradeItems):
    """VehicleProperties.getAdditive: 基础值 + 升级合计 - 1 (稳定器, 防火等用)."""
    return _BASE[vehicleId][stat] + TotalUpgrade(stat, upgradeItems) - 1.0


def UpgradeItems(vehicleId, inventory):
    """升级槽里的物品 id 列表 (原作 getSlots(UPGRADE)), 传给 GetStat / GetAdditive.

    :param inventory: 状态里的 Inventory (槽位号 -> 物品信息字典)
    """
    types = _SLOT_TYPES[vehicleId]
    return [item["newItemName"] for slot, item in inventory.items() if types[slot] == "upgrade"]


def Quantize(degrees):
    """原作 VehicleEntity.quantize, 也是原版追踪器同步角度的精度 (Mth.packDegrees 再解包): 按 360/256 度向下取整."""
    return math.floor(degrees * 256.0 / 360.0) * 360 / 256.0


def NormalTransform(yaw, pitch, roll, quantized=False):
    """载具旋转矩阵 (原作 getVehicleNormalTransform / ...Quantized): rotY(-yaw) * rotX(pitch) * rotZ(roll), 角度制."""
    if quantized:
        yaw, pitch, roll = Quantize(yaw), Quantize(pitch), Quantize(roll)
    return MathLogic.MatMul(MathLogic.MatMul(MathLogic.RotY(-yaw), MathLogic.RotX(pitch)), MathLogic.RotZ(roll))


def VehicleTransform(pos, yaw, pitch, roll):
    """载具变换 (原作 getVehicleTransform): 先旋转再平移到实体位置; 配合 MathLogic.AffineTransform 变换载具局部坐标."""
    return NormalTransform(yaw, pitch, roll), tuple(pos)


def ForwardDirection(yaw, pitch, roll):
    return MathLogic.MatTransform(NormalTransform(yaw, pitch, roll), (0.0, 0.0, 1.0))


def RightDirection(yaw, pitch, roll):
    return MathLogic.MatTransform(NormalTransform(yaw, pitch, roll), (1.0, 0.0, 0.0))


def TopDirection(yaw, pitch, roll):
    return MathLogic.MatTransform(NormalTransform(yaw, pitch, roll), (0.0, 1.0, 0.0))


def RotorcraftForwardDirection(yaw):
    """旋翼类前向只看偏航 (原作 C/entity/Rotorcraft.java:14-21)."""
    rad = math.radians(yaw)
    return MathLogic.Normalize((math.sin(-rad), 0.0, math.cos(rad)))


def RotorcraftRightDirection(yaw):
    """旋翼类右向只看偏航 (原作 C/entity/Rotorcraft.java:23-30)."""
    rad = math.radians(yaw)
    return MathLogic.Normalize((math.cos(-rad), 0.0, math.sin(rad)))
