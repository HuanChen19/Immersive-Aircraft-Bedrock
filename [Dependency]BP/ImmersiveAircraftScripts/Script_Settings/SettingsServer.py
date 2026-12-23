# -*- coding: utf-8 -*-
"""配置访问层服务端: 世界级配置的存储, 读取, 带权限的修改, 同步给客户端, 设置页 (P28) 的读取与保存请求.

客户端偏好 (scope = client) 不在这里, 见 SettingsClient.
"""
from ..QuModLibs.Server import *
from . import SettingsLogic

_DATA_KEY = "immersive_aircraft_settings"
_CLIENT_SYNC = "Script_Settings.SettingsClient.OnSettingsSync"
_CLIENT_CHANGED = "Script_Settings.SettingsClient.OnSettingChanged"
_CLIENT_STATE = "Script_Settings.SettingsScreenClient.OnSettingsState"
_CLIENT_SAVED = "Script_Settings.SettingsScreenClient.OnSettingsSaved"

_extraDataComp = compFactory.CreateExtraData(levelId)


def _Load():
    saved = _extraDataComp.GetExtraData(_DATA_KEY)
    values = SettingsLogic.MergeSaved(saved, "world")
    if values != saved:
        _extraDataComp.SetExtraData(_DATA_KEY, values)
    return values


_values = _Load()


def _CanEdit(playerId):
    """房主或拥有操作员权限的玩家可改."""
    if playerId and playerId == serverApi.GetHostPlayerId():
        return True
    abilities = compFactory.CreatePlayer(playerId).GetPlayerAbilities() if playerId else None
    return isinstance(abilities, dict) and bool(abilities.get("op", False))


def Get(key):
    """读取世界级配置值 (立即反映最新修改), map 项返回副本.

    :param str key: 配置键 (见 Config/Settings.py, scope = world)
    """
    value = _values[key]
    return dict(value) if isinstance(value, dict) else value


def Set(key, value, playerId):
    """修改世界级配置值: 先判权限, 再校验; 成功则落盘并广播给所有客户端.

    :param str key: 配置键 (scope = client 的键一律拒绝)
    :param value: 新值
    :param str playerId: 发起修改的玩家
    :return: 是否修改成功; 失败时不改任何东西
    """
    if key not in _values or not _CanEdit(playerId):
        return False
    value = SettingsLogic.Normalize(key, value)
    if value is None:
        return False
    newValues = dict(_values)
    newValues[key] = value
    if not _extraDataComp.SetExtraData(_DATA_KEY, newValues):
        return False
    _values[key] = value
    Call("*", _CLIENT_CHANGED, key, value)
    return True


@Listen(Events.ClientLoadAddonsFinishServerEvent)
def ClientLoadAddonsFinishServerEvent(args):
    """玩家客户端加载完成时下发全量世界级配置."""
    Call(args["playerId"], _CLIENT_SYNC, _values)


@AllowCall
@InjectRPCPlayerId
def SettingsOpen(playerId):
    """设置页打开: 回复全量世界级配置与该玩家能否修改 (playerId 由引擎注入, 不信任客户端参数)."""
    Call(playerId, _CLIENT_STATE, _values, _CanEdit(playerId))


@AllowCall
@InjectRPCPlayerId
def SettingsSave(playerId, changes):
    """设置页保存: 逐项经 Set 提交 (权限与校验都在 Set 里), 回复全量配置, 失败的键与该玩家能否修改.

    :param dict changes: 配置键 -> 新值
    """
    changes = changes if isinstance(changes, dict) else {}
    failed = [key for key in sorted(changes) if not Set(key, changes[key], playerId)]
    Call(playerId, _CLIENT_SAVED, _values, failed, _CanEdit(playerId))
