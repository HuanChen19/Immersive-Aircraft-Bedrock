# -*- coding: utf-8 -*-
"""自定义控件布局的纯计算 (实际 HUD 与编辑界面共用, 不依赖引擎): 存档校验, 旧布局迁移, 归一化坐标与像素互换, 安全区约束, 滑条换算.

布局为 {UI 档案: {控件: 条目}}, 只存与默认不同的条目; 条目为 {placed, x, y, opacity, scale}, 触屏按钮另有 hidden.
坐标契约: 原点为屏幕左上角, 单位 UI 像素; 已放置的控件左上角 = max(0, 屏幕 - 尺寸) * 归一化坐标 (0~1), 所以改大小后仍在屏内.
没放置的控件在各自的默认位置 (TouchLogic.DefaultRect, HudLogic.DefaultRect).
"""
from ..Config import CustomControl as Config
from ..Config import Touch
from ..Script_Common import MathLogic

_NO_LAYOUT = {}


def IsTouchButton(target):
    """触屏按钮: 可以调大小与隐藏, 其余控件只有位置与透明度."""
    return target in Touch.BUTTONS


def DefaultEntry(target):
    entry = {"placed": False, "x": 0.0, "y": 0.0, "opacity": Config.HUD_OPACITY, "scale": 1.0}
    if IsTouchButton(target):
        entry.update(opacity=Config.TOUCH_OPACITY, hidden=False)
    return entry


def ActiveLayout(enabled, layouts, profile):
    """实际 HUD 用的布局 {控件: 条目}: 开关关着, 这个档案没存过或认不出档案时为空, 即全部默认."""
    return layouts.get(profile, _NO_LAYOUT) if enabled else _NO_LAYOUT


def Entry(layout, target):
    """某个档案的布局里一个控件的条目, 没存的为默认. 返回的可能是布局里的对象, 不要改."""
    return layout.get(target) or DefaultEntry(target)


def _Number(value, low, high):
    """[low, high] 内的有限数转成 float, 其余 (含 bool, NaN, 越界) 返回 None."""
    if isinstance(value, bool) or not isinstance(value, (int, long, float)):
        return None
    value = float(value)
    return value if low <= value <= high else None


def NormalizeEntry(target, raw):
    """逐字段校验, 非法字段回默认; placed 为真但坐标非法时按没放置处理."""
    entry = DefaultEntry(target)
    if not isinstance(raw, dict):
        return entry
    opacity = _Number(raw.get("opacity"), *Config.SLIDERS["opacity"][:2])
    if opacity is not None:
        entry["opacity"] = opacity
    if IsTouchButton(target):
        scale = _Number(raw.get("scale"), *Config.SLIDERS["scale"][:2])
        if scale is not None:
            entry["scale"] = scale
        entry["hidden"] = raw.get("hidden") is True
    x, y = _Number(raw.get("x"), 0.0, 1.0), _Number(raw.get("y"), 0.0, 1.0)
    if raw.get("placed") is True and x is not None and y is not None:
        entry.update(placed=True, x=x, y=y)
    return entry


def NormalizeLayouts(raw):
    """校验整份布局, 去掉认不出的键与等于默认的条目; 不是 dict 时为 None."""
    if not isinstance(raw, dict):
        return None
    layouts = {}
    for profile in Config.PROFILES.values():
        layout = raw.get(profile)
        if isinstance(layout, dict):
            entries = dict((target, NormalizeEntry(target, layout.get(target))) for target in Config.TARGETS)
            layout = dict((target, entry) for target, entry in entries.items() if entry != DefaultEntry(target))
            if layout:
                layouts[profile] = layout
    return layouts


def MigrateTouch(raw):
    """旧版触屏按钮编辑器的存档转成布局, 没有调过的为空. 调过的大小按 LEGACY_SCALE 换算 (不小于下限), 没调过的跟新的默认大小."""
    layouts = NormalizeLayouts(raw) or {}
    for layout in layouts.values():
        for entry in layout.values():
            if entry["scale"] != 1.0:
                entry["scale"] = max(Config.SLIDERS["scale"][0], round(entry["scale"] * Touch.LEGACY_SCALE, 4))
    return NormalizeLayouts(layouts)


def Rect(entry, default, screenSize):
    """控件的 (左上角, 尺寸).

    :param default: 没自定义时的 (左上角, 尺寸); 没放置的控件绕它的中心缩放再夹到屏内
    """
    corner, base = default
    size = tuple(length * entry["scale"] for length in base)
    travel = tuple(max(0.0, screenSize[i] - size[i]) for i in (0, 1))
    if entry["placed"]:
        return (travel[0] * entry["x"], travel[1] * entry["y"]), size
    return tuple(MathLogic.Clamp(corner[i] + (base[i] - size[i]) * 0.5, 0.0, travel[i]) for i in (0, 1)), size


def ToNormalized(position, size, screenSize):
    """左上角像素 -> 归一化坐标; 没有活动余地的轴为 0."""
    travel = (screenSize[0] - size[0], screenSize[1] - size[1])
    return tuple(MathLogic.Clamp(position[i] / float(travel[i]), 0.0, 1.0) if travel[i] > 0 else 0.0 for i in (0, 1))


def Constrain(position, size, safeRect, offset=None):
    """拖动限制在安全区内. 单步移动 (offset) 时没动的轴保持原位, 已在安全区外的只能往里走, 不会一下子跳进去.

    :param position: 全屏坐标的左上角 (单步移动时为移动前的)
    :param safeRect: 安全区的 (左, 上, 宽, 高), 全屏坐标
    :return: (约束后的左上角, 碰到的边 ((轴, 0 小 / 1 大端), ...))
    """
    result, edges = [], []
    for axis in (0, 1):
        value = position[axis]
        low = safeRect[axis]
        high = max(low, low + safeRect[axis + 2] - size[axis])
        if offset is not None:
            low, high = min(low, value), max(high, value)
            value += offset[axis]
        if offset is None or offset[axis]:
            if value <= low:
                edges.append((axis, 0))
            elif value >= high:
                edges.append((axis, 1))
        result.append(MathLogic.Clamp(value, low, high))
    return tuple(result), tuple(edges)


def SliderIndex(key, value):
    """字段值 -> 滑条格 (0..格数)."""
    low, high, steps = Config.SLIDERS[key]
    return int(round((value - low) / (high - low) * steps))


def SliderValue(key, index):
    """滑条格 -> 字段值 (夹到范围内, 去掉浮点尾数)."""
    low, high, steps = Config.SLIDERS[key]
    return round(low + (high - low) * MathLogic.Clamp(int(round(index)), 0, steps) / float(steps), 4)


def SliderRatio(key, value):
    """字段值在滑条上的视觉位置 (0..1)."""
    low, high, steps = Config.SLIDERS[key]
    return MathLogic.Clamp((value - low) / (high - low), 0.0, 1.0)
