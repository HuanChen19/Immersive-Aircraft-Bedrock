# -*- coding: utf-8 -*-
"""染色与旗帜 (双端共用, 不依赖引擎): 机身色 (原作 DyeableVehicleEntity.getBodyColor), 帆布色与旗帜图案层
(原作 InventoryVehicleRenderer.renderSails / renderBanners), 载具物品的 customColor 换算.

颜色都是 0xRRGGBB 的 int; 载具未染色为 -1 (原作 DYE_COLOR 默认值).
"""
import math

from ..Config import Dye as Config
from ..Script_Common.MathLogic import Float32
from ..Script_Vehicle import VehicleLogic

_DYE_ITEMS = dict(("minecraft:%s_dye" % name, color) for name, color in Config.DYE_COLORS)
_PATTERNS = dict((code, index) for index, (code, _) in enumerate(Config.BANNER_PATTERNS))
_WHITE = Config.DYE_COLORS[0][1]
_LOW, _HIGH = Float32(Config.BODY_BRIGHTNESS[0]), Float32(Config.BODY_BRIGHTNESS[1])


def _RGBtoHSB(r, g, b):
    """java.awt.Color.RGBtoHSB, 照 Java float 逐步舍入."""
    cmax, cmin = max(r, g, b), min(r, g, b)
    brightness = Float32(cmax / 255.0)
    saturation = Float32(float(cmax - cmin) / cmax) if cmax else 0.0
    if saturation == 0.0:
        return 0.0, saturation, brightness
    span = float(cmax - cmin)
    redc, greenc, bluec = [Float32((cmax - c) / span) for c in (r, g, b)]
    if r == cmax:
        hue = Float32(bluec - greenc)
    elif g == cmax:
        hue = Float32(Float32(2.0 + redc) - bluec)
    else:
        hue = Float32(Float32(4.0 + greenc) - redc)
    hue = Float32(hue / 6.0)
    if hue < 0.0:
        hue = Float32(hue + 1.0)
    return hue, saturation, brightness


def _Channel(value):
    # Java (int) (x * 255.0f + 0.5f)
    return int(Float32(Float32(value * 255.0) + 0.5))


def _HSBtoRGB(hue, saturation, brightness):
    """java.awt.Color.HSBtoRGB (不含 alpha), 照 Java float 逐步舍入."""
    if saturation == 0.0:
        v = _Channel(brightness)
        return v << 16 | v << 8 | v
    h = Float32(Float32(hue - math.floor(hue)) * 6.0)
    f = Float32(h - math.floor(h))
    p = Float32(brightness * Float32(1.0 - saturation))
    q = Float32(brightness * Float32(1.0 - Float32(saturation * f)))
    t = Float32(brightness * Float32(1.0 - Float32(saturation * Float32(1.0 - f))))
    r, g, b = ((brightness, t, p), (q, brightness, p), (p, brightness, t),
               (p, q, brightness), (t, p, brightness), (brightness, p, q))[int(h)]
    return _Channel(r) << 16 | _Channel(g) << 8 | _Channel(b)


def BodyColor(dyeColor):
    """原作 getBodyColor: 染色转 HSB, 亮度夹到 [0.18, 0.95] 再转回 (原作未染色时按默认白 0xFFFFFF, 但未染色只画 uncolored 网格)."""
    color = dyeColor if dyeColor >= 0 else 0xFFFFFF
    hue, saturation, brightness = _RGBtoHSB(color >> 16 & 0xFF, color >> 8 & 0xFF, color & 0xFF)
    return _HSBtoRGB(hue, saturation, max(_LOW, min(_HIGH, brightness)))


def ItemColor(userData):
    """载具物品的染色: 引擎 minecraft:dyeable 写在 userData 的 customColor (ARGB, 有符号 int); 没有为 -1."""
    value = _Value((userData or {}).get("customColor"))
    return value & 0xFFFFFF if isinstance(value, (int, long)) else -1


def ColorTag(color):
    """染色 -> userData 的 customColor (Int 标签, 引擎按 ARGB 读, alpha 取 0xFF)."""
    argb = color | 0xFF000000
    return {"__type__": 3, "__value__": int(argb - (1 << 32) if argb >= 1 << 31 else argb)}


def _Value(tag):
    # 物品 userData 的值都包成 {"__type__", "__value__"}
    return tag.get("__value__") if isinstance(tag, dict) else tag


def _BannerColor(index):
    """基岩旗帜颜色下标 (与 Java DyeColor id 相反) -> 原作 getTextureDiffuseColor; 下标非法为 None."""
    return Config.DYE_COLORS[15 - index][1] if isinstance(index, int) and 0 <= index <= 15 else None


def SailColor(item):
    """原作 renderSails: 第一个染料槽是染料时取其颜色, 否则白色."""
    return _DYE_ITEMS.get((item or {}).get("newItemName"), _WHITE)


def BannerLayers(item):
    """原作 renderBanners 的一面旗帜: (底布贴图下标, 底色, [(图案贴图下标, 颜色), ...]); 不是旗帜为 None.

    基岩旗帜: 附加值为底色, userData 的 Patterns 为 [{Color, Pattern}, ...] (先画的在前), Type 为 1 是灾厄旗帜 (底布换成
    自带图案的整张贴图, 不着色). 图案超过 MAX_BANNER_PATTERNS 层的部分与认不出的图案代码不画.
    """
    if not item or item.get("newItemName") != "minecraft:banner":
        return None
    # 客户端用的是服务端转发的同步数据, 类型不对的当作没有
    userData = item.get("userData")
    userData = userData if isinstance(userData, dict) else {}
    patterns = _Value(userData.get("Patterns"))
    if _Value(userData.get("Type")) == 1:
        base, baseColor = Config.BANNER_BASES.index("illager"), 0xFFFFFF
    else:
        base, baseColor = Config.BANNER_BASES.index("base"), _BannerColor(item.get("newAuxValue"))
        if baseColor is None:
            return None
    layers = []
    for pattern in patterns if isinstance(patterns, list) else []:
        if len(layers) == Config.MAX_BANNER_PATTERNS:
            break
        if not isinstance(pattern, dict):
            continue
        code = _Value(pattern.get("Pattern"))
        index = _PATTERNS.get(code) if isinstance(code, basestring) else None
        color = _BannerColor(_Value(pattern.get("Color")))
        if index is not None and color is not None:
            layers.append((index, color))
    return base, baseColor, layers


def RenderValues(vehicleId, dyeColor, inventory):
    """载具的 Molang 变量 (名字不含 Config.QUERY_PREFIX) -> 值, 见 .AGENT/tools/gen_dye_render.py 生成的渲染控制器:
    body_color 机身色 (未染色 -1); sail_color 帆布色; banner_base 底布贴图下标 (没有旗帜 -1), banner_color_0 底色;
    banner_pattern_i / banner_color_i (i = 1..6) 第 i 层图案的贴图下标 (没有为 -1) 与颜色.

    :param inventory: 功能槽 {槽位号: 物品信息字典} (InventoryClient.Inventory)
    """
    kinds = VehicleLogic.SlotTypes(vehicleId)
    dyeSlots = [slot for slot, kind in enumerate(kinds) if kind == "dye"]
    # 原作只有 banner_0 网格, 画第一面旗帜
    banners = [layers for layers in (BannerLayers(inventory.get(slot)) for slot, kind in enumerate(kinds) if kind == "banner")
               if layers]
    base, baseColor, patterns = banners[0] if banners else (-1, 0, [])
    values = {"body_color": BodyColor(dyeColor) if dyeColor >= 0 else -1,
              "sail_color": SailColor(inventory.get(dyeSlots[0])) if dyeSlots else _WHITE,
              "banner_base": base, "banner_color_0": baseColor}
    for i in range(1, Config.MAX_BANNER_PATTERNS + 1):
        index, color = patterns[i - 1] if i <= len(patterns) else (-1, 0)
        values["banner_pattern_%d" % i], values["banner_color_%d" % i] = index, color
    return values
