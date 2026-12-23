# -*- coding: utf-8 -*-
"""飞行 HUD 的画布 (原作 GuiGraphics 立即绘制, OverlayRenderer.renderLine / drawScrew / drawDialOutline, StringDrawer), 不依赖引擎.

Canvas 只按绘制顺序记录图元, 由 CanvasClient 映射到 JSON UI 控件 (每个图元一个控件); 离线自检与盘面预渲染 (.AGENT/tools/gen_hud_faces.py) 用同一套绘制代码.
图元 (坐标都是 GUI 像素, 颜色 ARGB):
- ("rect", x, y, 宽, 高, 颜色): GuiGraphics.fill
- ("line", 中心 x, 中心 y, 长, 角度, 颜色): 1 像素宽的斜线, 角度为屏幕上逆时针的度数 (ImageUIControl.Rotate 的方向, 实测)
- ("dots", 中心 x, 中心 y, 长, 角度, 颜色): 同上, 隔一个像素画一个 (图集里的虚线条)
- ("text", x, y, 文字, 颜色): 基岩 "default" 字体的标签, (x, y) 即 Java drawString 的 (x, y) (字形左上角, 实测一致)
- ("glyph", x, y, 图集下标, 颜色): 基岩字体缺的符号 (hud/atlas.png)
- ("face", x, y, 宽, 高, 贴图): 预渲染的仪表盘面 (IndicatorLogic.FACES)

Java 数值语义: (int) 向零截断 (JInt), int / int 向零截断 (JDiv), Math.floorDiv 即 Python 的 //, String.format("%.1f") 用 HALF_UP (FormatFixed),
Mth.sin / Mth.cos 用 65536 项查表 (JSin / JCos).
"""
import math

from ..Config import Hud as Config
from ..Script_Common import MathLogic

_F = MathLogic.Float32
_DEG_TO_RAD = 0.017453292519943295  # Java Math.toRadians 的系数


# ---------- Java 数值 ----------


def JInt(x):
    """Java (int) 强转: 向零截断, NaN 为 0, 超出 int 范围取边界."""
    if x != x:
        return 0
    if x >= 2147483647:
        return 2147483647
    if x <= -2147483648:
        return -2147483648
    return int(x)


def JDiv(a, b):
    """Java int 除法: 向零截断 (Python 的 // 向下取整, 负数差 1)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


_radCache = {}


def Rad(degrees):
    """(float) Math.toRadians(degrees)."""
    value = _radCache.get(degrees)
    if value is None:
        if len(_radCache) > 4096:
            _radCache.clear()
        value = _radCache[degrees] = _F(degrees * _DEG_TO_RAD)
    return value


_sinCache = {}


def _SinIndex(index):
    value = _sinCache.get(index)
    if value is None:
        value = _sinCache[index] = _F(math.sin(index * math.pi * 2.0 / 65536.0))
    return value


_SIN_SCALE = _F(10430.378)


def JSin(f):
    """原版 Mth.sin: SIN[(int)(f * 10430.378F) & 65535] (float 运算)."""
    return _SinIndex(JInt(_F(f * _SIN_SCALE)) & 65535)


def JCos(f):
    """原版 Mth.cos: SIN[(int)(f * 10430.378F + 16384.0F) & 65535]."""
    return _SinIndex(JInt(_F(_F(f * _SIN_SCALE) + 16384.0)) & 65535)


_rotCache = {}


def ZRot(v, f):
    """原版 Vec3.zRot(float): (x cos + y sin, y cos - x sin, z). 仪表刻度每帧角度相同, 按角度缓存查表结果."""
    gh = _rotCache.get(f)
    if gh is None:
        if len(_rotCache) > 4096:  # 指针与翻滚角连续变化, 防止无限增长
            _rotCache.clear()
        gh = _rotCache[f] = (JCos(f), JSin(f))
    g, h = gh
    return v[0] * g + v[1] * h, v[1] * g - v[0] * h, v[2]


_PI = _F(math.pi)
_DEG = _F(math.pi / 180.0)
_dirCache = {}


def DirectionFromRotation(pitch, yaw):
    """原版 Vec3.directionFromRotation(xRot, yRot) (float 运算, 查表三角函数); 姿态每 tick 才变, 缓存."""
    direction = _dirCache.get((pitch, yaw))
    if direction is None:
        if len(_dirCache) > 64:
            _dirCache.clear()
        f = JCos(_F(_F(-yaw * _DEG) - _PI))
        f1 = JSin(_F(_F(-yaw * _DEG) - _PI))
        f2 = -JCos(_F(-pitch * _DEG))
        f3 = JSin(_F(-pitch * _DEG))
        direction = _dirCache[(pitch, yaw)] = (_F(f1 * f2), f3, _F(f * f2))
    return direction


def FormatFixed(value, width, precision):
    """Java String.format("%<width>.<precision>f"): 对最短十进制表示按 HALF_UP 舍入 (Java Formatter 的行为), 负数保留负号 ("-0.0")."""
    if value != value:
        text = "NaN"
    elif math.isinf(value):
        text = "Infinity" if value > 0 else "-Infinity"
    else:
        r = repr(float(value))
        negative = r.startswith("-")
        r = r.lstrip("-")
        mantissa, _, exponent = r.partition("e")
        intPart, _, fracPart = mantissa.partition(".")
        # 数值 = digits * 10 ^ shift / 10 ^ precision
        digits = int(intPart + fracPart)
        shift = int(exponent or 0) - len(fracPart) + precision
        if shift >= 0:
            rounded = digits * 10 ** shift
        else:
            unit = 10 ** -shift
            rounded, rest = divmod(digits, unit)
            if rest * 2 >= unit:
                rounded += 1
        text = str(rounded).rjust(precision + 1, "0")
        text = text[:len(text) - precision] + ("." + text[len(text) - precision:] if precision else "")
        if negative:
            text = "-" + text
    return text.rjust(width)


# ---------- 文字 ----------

_layoutCache = {}


def _Layout(text):
    """文字的步进总宽与分段 ((种类, 相对 x, 内容), ...): 连续 ASCII 一个标签, 每个 unicode 符号单独一个标签或贴图."""
    layout = _layoutCache.get(text)
    if layout is not None:
        return layout
    runs = []
    x = 0
    start, buf = 0, []
    for ch in text:
        glyph = Config.GLYPHS.get(ch)
        if glyph is None and ord(ch) < 128:
            if not buf:
                start = x
            buf.append(ch)
            x += Config.FONT_WIDTHS.get(ch, Config.FONT_DEFAULT_WIDTH)
            continue
        if buf:
            runs.append(("text", start, u"".join(buf)))
            buf = []
        if glyph is not None:
            runs.append(("glyph", x, glyph[0]))
            x += glyph[1]
        else:
            runs.append(("text", x, ch))
            x += Config.SYMBOL_WIDTHS.get(ch, Config.SYMBOL_DEFAULT_WIDTH)
    if buf:
        runs.append(("text", start, u"".join(buf)))
    if len(_layoutCache) > 4096:  # 读数文字随数值变化, 防止无限增长
        _layoutCache.clear()
    layout = _layoutCache[text] = (x, tuple(runs))
    return layout


def Width(text):
    """原作 font.width."""
    return _Layout(text)[0]


def _ShadowColor(color):
    """Java 文字投影: RGB 乘 0.25, 透明度不变."""
    return (color & 0xFF000000) | (int(((color >> 16) & 0xFF) * 0.25) << 16) | (int(((color >> 8) & 0xFF) * 0.25) << 8) \
        | int((color & 0xFF) * 0.25)


class Canvas(object):
    """一组图元的记录器, 方法同原作 GuiGraphics. origin 是整组的平移 (GUI 像素), 图元坐标不含它."""

    def __init__(self):
        self.prims = []
        self.origin = (0, 0)

    def fill(self, x1, y1, x2, y2, color):
        """GuiGraphics.fill: 两角坐标反了自动交换, 覆盖 [min, max); 面积为 0 或全透明不画."""
        if not color >> 24:
            return
        x, w = (x1, x2 - x1) if x1 < x2 else (x2, x1 - x2)
        y, h = (y1, y2 - y1) if y1 < y2 else (y2, y1 - y2)
        if w and h:
            self.prims.append(("rect", x, y, w, h, color))

    def face(self, texture, x, y, width, height):
        """预渲染的仪表盘面贴图 (IndicatorLogic.FACES), 左上角 (x, y), 1 个贴图像素 = 1 个 GUI 像素."""
        self.prims.append(("face", x, y, width, height, texture))

    def renderOutline(self, x, y, width, height, color):
        """GuiGraphics.renderOutline."""
        self.fill(x, y, x + width, y + 1, color)
        self.fill(x, y + height - 1, x + width, y + height, color)
        self.fill(x, y + 1, x + 1, y + height - 1, color)
        self.fill(x + width - 1, y + 1, x + width, y + height - 1, color)

    def segment(self, kind, x1, y1, x2, y2, color):
        """像素 (x1, y1) 到 (x2, y2) 的直线, 两端各含半个像素 (与原作逐像素画的端点一致)."""
        if not color >> 24:
            return
        dx, dy = x2 - x1, y2 - y1
        self.prims.append((kind, (x1 + x2) * 0.5 + 0.5, (y1 + y2) * 0.5 + 0.5, math.hypot(dx, dy) + 1.0,
                           math.degrees(math.atan2(-dy, dx)), color))

    def drawString(self, text, x, y, color, dropShadow):
        """GuiGraphics.drawString: 透明度 < 4 的颜色按不透明画 (原版 Font.adjustColor); 投影先画, 偏移 (1, 1)."""
        if not color & 0xFC000000:
            color |= 0xFF000000
        runs = _Layout(text)[1]
        if dropShadow:
            self._Runs(runs, x + 1, y + 1, _ShadowColor(color))
        self._Runs(runs, x, y, color)

    def _Runs(self, runs, x, y, color):
        for kind, dx, content in runs:
            self.prims.append((kind, x + dx, y, content, color))


# ---------- OverlayRenderer 的静态绘制工具 ----------


def RenderLine(ctx, x01, y01, x02, y02, color, dotLine=False, dropShadow=False):
    """原作 renderLine (C/client/OverlayRenderer.java:252-292). 水平 / 竖直实线按原作的 fill 画 (含未排序端点的写法);
    斜线原作逐像素画成阶梯, 这里画成一条旋转的 1 像素细线 (见移植偏差); 虚线只画奇数坐标的像素."""
    if abs(y02 - y01) > abs(x02 - x01):
        y1, y2 = min(y01, y02), max(y01, y02)
        x1, x2 = (x01, x02) if y02 > y01 else (x02, x01)
        if x1 == x2 and not dotLine:
            if dropShadow:
                ctx.fill(x01 + 1, y01 + 1, x01 + 2, y02 + 1, Config.COLOR_SD)
            ctx.fill(x01, y01, x01 + 1, y02 + 1, color)
            return
        if x1 == x2:
            _AxisDots(ctx, x1, y1, y2, True, color, dropShadow)
            return
    else:
        x1, x2 = min(x01, x02), max(x01, x02)
        y1, y2 = (y01, y02) if x02 > x01 else (y02, y01)
        if y1 == y2 and not dotLine:
            if dropShadow:
                ctx.fill(x01 + 1, y01 + 1, x02 + 1, y01 + 2, Config.COLOR_SD)
            ctx.fill(x01, y01, x02 + 1, y01 + 1, color)
            return
        if y1 == y2:
            _AxisDots(ctx, y1, x1, x2, False, color, dropShadow)
            return
    kind = "dots" if dotLine else "line"
    if dropShadow:
        ctx.segment(kind, x1 + 1, y1 + 1, x2 + 1, y2 + 1, Config.COLOR_SD)
    ctx.segment(kind, x1, y1, x2, y2, color)


def _AxisDots(ctx, fixed, start, end, vertical, color, dropShadow):
    """水平 / 竖直虚线: 原作只画 (坐标 & 1) != 0 的像素; 首尾都是奇数时虚线贴图的首尾都是实点, 方向无关."""
    first = start if start & 1 else start + 1
    last = end if end & 1 else end - 1
    if first > last:
        return
    for offset, c in ((1, Config.COLOR_SD), (0, color)) if dropShadow else ((0, color),):
        if vertical:
            ctx.segment("dots", fixed + offset, first + offset, fixed + offset, last + offset, c)
        else:
            ctx.segment("dots", first + offset, fixed + offset, last + offset, fixed + offset, c)


def DrawScrew(ctx, x, y, scale, r, color):
    """原作 drawScrew (:321-331)."""
    RenderLine(ctx, x - scale, y - scale * 2, x + scale, y - scale * 2, color)
    RenderLine(ctx, x - scale * 2, y - scale, x - scale * 2, y + scale, color)
    RenderLine(ctx, x - scale, y + scale * 2, x + scale, y + scale * 2, color)
    RenderLine(ctx, x + scale * 2, y - scale, x + scale * 2, y + scale, color)
    if r:
        RenderLine(ctx, x - scale, y - scale, x + scale, y + scale, color)
    else:
        RenderLine(ctx, x + scale, y - scale, x - scale, y + scale, color)


def DrawDialOutline(ctx, baseX, baseY, scale):
    """原作 drawDialOutline (:333-345)."""
    fg = Config.COLOR_FG
    ctx.fill(baseX - 27 * scale, baseY - 27 * scale, baseX + 27 * scale + 1, baseY - 25 * scale, fg)
    ctx.fill(baseX - 27 * scale, baseY - 27 * scale, baseX - 25 * scale, baseY + 27 * scale + 1, fg)
    ctx.fill(baseX - 27 * scale, baseY + 25 * scale + 1, baseX + 27 * scale + 1, baseY + 27 * scale + 1, fg)
    ctx.fill(baseX + 25 * scale + 1, baseY - 27 * scale, baseX + 27 * scale + 1, baseY + 27 * scale + 1, fg)
    DrawScrew(ctx, baseX - 22 * scale, baseY - 22 * scale, scale, True, fg)
    DrawScrew(ctx, baseX + 22 * scale, baseY - 22 * scale, scale, False, fg)
    DrawScrew(ctx, baseX - 22 * scale, baseY + 22 * scale, scale, False, fg)
    DrawScrew(ctx, baseX + 22 * scale, baseY + 22 * scale, scale, True, fg)


# ---------- StringDrawer (C/client/hud/StringDrawer.java): 9 种对齐 ----------

_HALF_LINE = Config.LINE_HEIGHT // 2


def DrawString1(ctx, text, x, y, color, dropShadow):
    ctx.drawString(text, x + 1, y + 1, color, dropShadow)


def DrawString2(ctx, text, x, y, color, dropShadow):
    ctx.drawString(text, x - Width(text) // 2 - 1, y + 1, color, dropShadow)


def DrawString3(ctx, text, x, y, color, dropShadow):
    ctx.drawString(text, x - Width(text) - 2, y + 1, color, dropShadow)


def DrawString4(ctx, text, x, y, color, dropShadow):
    ctx.drawString(text, x + 1, y - _HALF_LINE + 1, color, dropShadow)


def DrawString5(ctx, text, x, y, color, dropShadow):
    ctx.drawString(text, x - Width(text) // 2 - 1, y - _HALF_LINE + 1, color, dropShadow)


def DrawString6(ctx, text, x, y, color, dropShadow):
    ctx.drawString(text, x - Width(text) - 2, y - _HALF_LINE + 1, color, dropShadow)


def DrawString7(ctx, text, x, y, color, dropShadow):
    ctx.drawString(text, x + 1, y - Config.LINE_HEIGHT + 1, color, dropShadow)


def DrawString8(ctx, text, x, y, color, dropShadow):
    ctx.drawString(text, x - Width(text) // 2 - 1, y - Config.LINE_HEIGHT + 1, color, dropShadow)


def DrawString9(ctx, text, x, y, color, dropShadow):
    ctx.drawString(text, x - Width(text) - 2, y - Config.LINE_HEIGHT + 1, color, dropShadow)


_SUPER = dict(zip(u"0123456789+-=()", u"\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207a\u207b\u207c\u207d\u207e"))
_SUB = dict(zip(u"0123456789+-=()", u"\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089\u208a\u208b\u208c\u208d\u208e"))


def ToSuperScript(text):
    return u"".join(_SUPER.get(ch, ch) for ch in text)


def ToSubScript(text):
    return u"".join(_SUB.get(ch, ch) for ch in text)
