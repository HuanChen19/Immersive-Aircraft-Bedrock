# -*- coding: utf-8 -*-
"""载具客户端: 服务端同步来的载具字段 (VehicleServer.Sync, 如俯仰 xRot 与翻滚 roll), 按实体 id 存放.

只存本客户端已显示的载具: 载具出现时向服务端要一次全量, 之后只收变化的字段, 载具移除时丢弃.
"""
from ..QuModLibs.Client import *
from ..Script_Common import MathLogic
from . import VehicleLogic

_states = {}  # 实体 id -> {字段名: 值}
_syncListeners = []


@Listen(Events.AddEntityClientEvent)
def AddEntityClientEvent(args):
    if VehicleLogic.VehicleIdOf(args["engineTypeStr"]):
        _states[args["id"]] = {}
        compFactory.CreateModel(args["id"]).SetEntityShadowShow(False)
        Call("OnVehicleSeen", args["id"])


@Listen(Events.RemoveEntityClientEvent)
def RemoveEntityClientEvent(args):
    _states.pop(args["id"], None)


@AllowCall
def OnVehicleSync(entityId, fields):
    # QuMod 允许客户端经服务端转发调用别的客户端, 所以先校验; 字典与 None 是功能槽的物品, 由 InventoryClient 再校验
    state = _states.get(entityId) if isinstance(entityId, basestring) else None
    if state is not None and isinstance(fields, dict):
        valid = dict((key, value) for key, value in fields.items() if isinstance(key, basestring)
                     and (value is None or isinstance(value, (bool, dict)) or MathLogic.IsFinite(value)))
        state.update(valid)
        for callback in _syncListeners:
            callback(entityId, valid)


def AddSyncListener(callback):
    """字段写入后调用 callback(entityId, fields), fields 为这次收到的字段 (载具出现时的全量也算); 给只在变化时更新的表现用."""
    _syncListeners.append(callback)


def Get(entityId, key, default=None):
    """服务端同步来的载具字段 (字段见 VehicleServer.Sync 的调用处); 还没收到或载具不在本客户端时返回 default."""
    return _states.get(entityId, {}).get(key, default)
