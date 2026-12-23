# -*- coding: utf-8 -*-
"""染色与旗帜客户端: 把服务端同步来的机身染色 (color) 与功能槽 (染料槽, 旗帜槽) 换成载具的 Molang 变量
(DyeLogic.RenderValues), 渲染控制器 (由 .AGENT/tools/gen_dye_render.py 生成) 按它们着色与叠旗帜图案.

原作渲染时逐帧读同步数据; 这里只在相关字段同步到达时写一次变量 (载具重新出现在本端时会收到全量, 随之重写).
"""
from ..QuModLibs.Client import *
from ..Config import Aircraft, Dye as Config
from .. import clientUtil
from ..Script_Inventory import InventoryClient, InventoryLogic
from ..Script_Vehicle import VehicleClient
from . import DyeLogic

# 所有载具功能槽的同步字段名 (染料槽, 旗帜槽在其中)
_SLOT_KEYS = frozenset(InventoryLogic.SlotKey(slot) for vehicleId in Aircraft.AIRCRAFT for slot in InventoryLogic.FunctionSlots(vehicleId))


def _Register():
    # 变量要在渲染控制器求值前注册 (任取一种载具拿到全部变量名); 默认值为没有染色, 白帆布, 没有旗帜
    query = compFactory.CreateQueryVariable(levelId)
    for name, value in DyeLogic.RenderValues("airship", -1, {}).items():
        query.Register(Config.QUERY_PREFIX + name, float(value))


def _OnSync(entityId, fields):
    # 同步每 tick 都有 (俯仰等), 先只按字段名筛
    if "color" not in fields and _SLOT_KEYS.isdisjoint(fields):
        return
    vehicleId = clientUtil.VehicleId(entityId)
    if not vehicleId:
        return
    # 转发来的同步值只校验过类型大类 (数字, bool, dict, None), 机身色只认数字
    color = VehicleClient.Get(entityId, "color", -1)
    color = int(color) if isinstance(color, (int, long, float)) else -1
    query = compFactory.CreateQueryVariable(entityId)
    for name, value in DyeLogic.RenderValues(vehicleId, color, InventoryClient.Inventory(entityId)).items():
        query.Set(Config.QUERY_PREFIX + name, float(value))


_Register()
VehicleClient.AddSyncListener(_OnSync)
