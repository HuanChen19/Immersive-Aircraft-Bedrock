# -*- coding: utf-8 -*-
"""配置访问层客户端: 世界级配置的只读副本 (服务端下发) 与本机的客户端偏好 (本地存储, 跨存档)."""
from ..QuModLibs.Client import *
from ..Config import Touch as TouchConfig
from . import SettingsLogic

_PREFS_KEY = "immersive_aircraft_prefs"

_configComp = compFactory.CreateConfigClient(levelId)


# 世界级配置未收到下发前为默认值
_values = SettingsLogic.MergeSaved(None, "world")
_prefs = SettingsLogic.MergePrefs(_configComp.GetConfigData(_PREFS_KEY, True), _configComp.GetConfigData(TouchConfig.LEGACY_STORAGE_KEY, True))


@AllowCall
def OnSettingsSync(values):
    """服务端下发全量世界级配置."""
    if isinstance(values, dict):
        for key, value in values.items():
            OnSettingChanged(key, value)


@AllowCall
def OnSettingChanged(key, value):
    """服务端广播单项变更. QuMod 允许客户端经服务端转发调用别的客户端, 所以只收合法的世界级值."""
    value = SettingsLogic.Normalize(key, value) if key in _values else None
    if value is not None:
        _values[key] = value


def Get(key):
    """读取配置值 (世界级或客户端偏好), map 与 layout 项返回副本 (layout 里的条目不要改).

    :param str key: 配置键 (见 Config/Settings.py)
    """
    value = _prefs[key] if key in _prefs else _values[key]
    return dict(value) if isinstance(value, dict) else value


def SetLocal(changes):
    """修改本机的客户端偏好并存到本地.

    :param dict changes: 配置键 -> 新值 (只接受 scope = client 的键)
    :return: 是否修改成功; 有一项不合法或存不进去时不改任何东西
    """
    changes = dict((key, SettingsLogic.Normalize(key, value) if key in _prefs else None) for key, value in changes.items())
    if None in changes.values() or not _configComp.SetConfigData(_PREFS_KEY, dict(_prefs, **changes), True):
        return False
    _prefs.update(changes)
    return True
