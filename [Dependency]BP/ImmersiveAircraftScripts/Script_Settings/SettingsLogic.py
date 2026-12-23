# -*- coding: utf-8 -*-
"""配置项校验, 读档合并, 设置页草稿, 声音按音量项换算, 统计的显示格式 (双端共用, 不依赖引擎)."""
from ..Config import Settings as Config
from . import CustomControlLogic

_ITEMS = dict((item["key"], item) for item in Config.ITEMS)
_NAMESPACE = "minecraft:"
_SOUND_KEYS = dict((name, key) for key, names in Config.SOUND_VOLUMES.items() for name in names)


def Normalize(key, value):
    """校验并规范化一个配置值.

    :param str key: 配置键 (见 Config/Settings.py)
    :param value: 待校验的值
    :return: 规范化后的值 (float 项统一为 float, map 与 layout 项为新 dict); 未知键或不合法 (类型错, 越界, NaN) 时为 None
    """
    item = _ITEMS.get(key)
    if item is None:
        return None
    if item["type"] == "map":
        return _NormalizeMap(item, value)
    if item["type"] == "layout":
        return CustomControlLogic.NormalizeLayouts(value)
    return _NormalizeScalar(item["type"], item, value)


def _NormalizeScalar(valueType, item, value):
    """数值按 item 的 min / max 校验 (map 项的值同样用该项的 min / max)."""
    if isinstance(value, bool):
        return value if valueType == "bool" else None
    if valueType == "str":
        return value if isinstance(value, basestring) and value else None
    if valueType == "int":
        value = value if isinstance(value, (int, long)) else None
    elif valueType == "float" and isinstance(value, (int, long, float)):
        value = float(value)
    else:
        value = None
    # NaN 比较恒为假, 与越界一起被拒
    return value if value is not None and item["min"] <= value <= item["max"] else None


def _NormalizeMap(item, value):
    if not isinstance(value, dict):
        return None
    result = {}
    for key, element in value.items():
        element = _NormalizeScalar(item["valueType"], item, element)
        if not isinstance(key, basestring) or not key or element is None:
            return None
        result[key] = element
    return result


def MergeSaved(saved, scope):
    """存档与默认值合并: 缺的键补默认, 多余的键丢掉, 校验不过的值回退默认; map 项是新 dict, 不与 Config 共享.

    :param saved: 读到的存档, 不是 dict 时按空的算
    :param str scope: world 或 client
    """
    saved = saved if isinstance(saved, dict) else {}
    values = {}
    for item in Config.ITEMS:
        if item["scope"] == scope:
            value = Normalize(item["key"], saved.get(item["key"]))
            values[item["key"]] = value if value is not None else Normalize(item["key"], item["default"])
    return values


def MergePrefs(saved, legacyTouch):
    """本地偏好的存档与默认值合并. 还没存过布局时搬来旧版触屏按钮编辑器的布局并打开自定义控件, 否则调过的布局会失效.

    :param saved: 读到的本地偏好
    :param legacyTouch: 旧版触屏按钮编辑器的存档
    """
    prefs = MergeSaved(saved, "client")
    if not isinstance(saved, dict) or "customLayouts" not in saved:
        layouts = CustomControlLogic.MigrateTouch(legacyTouch)
        if layouts:
            prefs.update(customLayouts=layouts, customControlsEnabled=True)
    return prefs


def _ValueType(key):
    """配置项 (map 项取每个值) 的类型."""
    item = _ITEMS[key]
    return item["valueType"] if item["type"] == "map" else item["type"]


def PageKeys(page):
    """设置页某个分类显示的配置键, 顺序同 Config.ITEMS."""
    return [item["key"] for item in Config.ITEMS if item["page"] == page]


def IsWorld(key):
    """世界级项 (房主 / OP 才能改)."""
    return _ITEMS[key]["scope"] == "world"


def ParseInput(key, text):
    """输入框的文字转为值: 数值项 (或 map 项的一个值) 的 int 只收整数, float 收整数或小数, str 去掉首尾空白, 再按范围校验.

    :return: 规范化后的值; 不合法时为 None
    """
    valueType = _ValueType(key)
    text = text.strip()
    if valueType == "str":
        value = text
    else:
        try:
            value = int(text) if valueType == "int" else float(text)
        except ValueError:
            return None
    return _NormalizeScalar(valueType, _ITEMS[key], value)


def FormatValue(key, value):
    """值在输入框或滑条读数里的文字 (float 去掉末尾的 .0, 可由 ParseInput 原样读回)."""
    valueType = _ValueType(key)
    if valueType == "float":
        text = repr(float(value))
        return text[:-2] if text.endswith(".0") else text
    return str(value) if valueType == "int" else value


def RangeHint(key):
    """数值项 (或 map 项的值) 的范围文字: (下限, 上限)."""
    item = _ITEMS[key]
    return FormatValue(key, item["min"]), FormatValue(key, item["max"])


def SliderText(key, value):
    """滑条读数: 值加单位."""
    return FormatValue(key, value) + _ITEMS[key].get("unit", "")


def SliderSteps(key):
    """滑条项的间隔数."""
    item = _ITEMS[key]
    return int(round((item["max"] - item["min"]) / float(item["step"])))


def SliderValue(key, index):
    """滑条格索引转为配置值."""
    item = _ITEMS[key]
    value = max(item["min"], min(item["max"], item["min"] + int(round(index)) * item["step"]))
    return value if item["type"] == "int" else float(value)


def SliderIndex(key, value):
    """配置值在滑条上的格索引 (不在步长上的值给小数)."""
    item = _ITEMS[key]
    return (value - item["min"]) / float(item["step"])


def SliderRatio(key, value):
    """配置值在滑条上的视觉位置 (0..1)."""
    item = _ITEMS[key]
    return max(0.0, min(1.0, (value - item["min"]) / float(item["max"] - item["min"])))


def NormalizeEntryKey(table, text):
    """表里新加条目的键: 去掉首尾空白, 没有命名空间 (不含 ":" 也不以 "#" 开头) 的补 minecraft:;
    validDimensions 的纯数字键是自定义维度 id (见 Config.DIMENSIONS), 不补. 不查 id 是否存在.

    :return: 键; 空的时为 None
    """
    key = text.strip()
    if not key:
        return None
    if ":" not in key and not key.startswith("#") and not (table == "validDimensions" and key.isdigit()):
        key = _NAMESPACE + key
    return key


def _Copy(value):
    return dict(value) if isinstance(value, dict) else value


class SettingsDraft(object):
    """设置页草稿 (世界级配置与客户端偏好): 已保存的值, 编辑中的值, 脏检查, 表的增删改, 恢复默认."""

    def __init__(self, saved):
        self.saved = {}
        self.values = {}
        self.Rebase(saved)

    def Rebase(self, saved):
        """换成新的已保存值: 没改过的项跟随新值, 改过的项保留编辑.

        :param dict saved: 配置键 -> 已保存的值; 未知键忽略, 缺的键保持原状
        """
        for key, value in saved.items():
            if key in _ITEMS:
                if key not in self.values or self.values[key] == self.saved[key]:
                    self.values[key] = _Copy(value)
                self.saved[key] = _Copy(value)

    def Set(self, key, value):
        """改一个值, 先经 Normalize 校验.

        :return: 是否修改成功 (不合法时不改)
        """
        value = Normalize(key, value)
        if value is None:
            return False
        self.values[key] = value
        return True

    def Changes(self):
        """与已保存值不同的项: 配置键 -> 编辑中的值."""
        return dict((key, _Copy(value)) for key, value in self.values.items() if value != self.saved[key])

    def IsDirty(self):
        return bool(self.Changes())

    def ShouldAutoSave(self):
        """改完是否立即保存; 关掉自动保存这一次修改本身也立即保存."""
        return self.values["autoSave"] or self.saved["autoSave"]

    def MarkSaved(self):
        self.saved = dict((key, _Copy(value)) for key, value in self.values.items())

    def Reset(self, keys):
        """把这些项置回默认值 (仍要保存才生效)."""
        for key in keys:
            self.Set(key, _ITEMS[key]["default"])

    def SetEntry(self, table, key, value):
        """改表里一个条目的值 (没有就新增).

        :return: 是否修改成功
        """
        entries = dict(self.values[table])
        entries[key] = value
        return self.Set(table, entries)

    def RemoveEntry(self, table, key):
        entries = dict(self.values[table])
        entries.pop(key, None)
        return self.Set(table, entries)

    def AddEntry(self, table, key):
        """表里新加一个条目, 只给键 (经 NormalizeEntryKey), 值取 Config.NEW_ENTRY_VALUES.

        :return: 是否加上了; 键已存在时不改
        """
        return key not in self.values[table] and self.SetEntry(table, key, Config.NEW_ENTRY_VALUES[_ValueType(table)])


def SoundVolume(name, volume, setting):
    """声音事件按设置页的音量项换算后的音量; 不归任何音量项管的声音原样返回.

    :param setting: 读客户端偏好的函数 (SettingsClient.Get)
    """
    key = _SOUND_KEYS.get(name)
    return volume if key is None else volume * setting(key) / 100.0


def FormatStat(kind, value):
    """统计值的显示 (原版 StatFormatter, 原版知识; 两位小数同 DecimalFormat("########0.00") 的 HALF_EVEN).

    - distance (厘米): 千米数 > 0.5 时 x.xx 千格, 否则 x.xx 格 (原版不足 0.5 米显示厘米, 这里一律换算成格);
    - time (tick): 依次按年, 天, 小时, 分钟取第一个 > 0.5 的, x.xx; 都不到时为秒, 同原版直接拼 double (Double.toString);
    - default: 整数带千分位逗号 (NumberFormat.getIntegerInstance(Locale.US)).

    :return: (数字文字, 单位名 或 None); 单位名对应 lang 键 immersive_aircraft.settings.unit.<单位名>
    """
    if kind == "distance":
        meters = value / 100.0
        kilometers = meters / 1000.0
        return ("%.2f" % kilometers, "kilometer") if kilometers > 0.5 else ("%.2f" % meters, "meter")
    if kind == "time":
        seconds = value / 20.0
        minutes = seconds / 60.0
        hours = minutes / 60.0
        days = hours / 24.0
        years = days / 365.0
        for amount, unit in ((years, "year"), (days, "day"), (hours, "hour"), (minutes, "minute")):
            if amount > 0.5:
                return "%.2f" % amount, unit
        return repr(seconds), "second"
    return "{:,}".format(value), None
