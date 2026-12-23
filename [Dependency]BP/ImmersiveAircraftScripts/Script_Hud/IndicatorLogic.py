# -*- coding: utf-8 -*-
"""飞行 HUD 与 6 个机械仪表的绘制 (原作 C/client/hud/*Indicator.java, OverlayRenderer.renderOverlay / renderAircraftHUD /
renderAircraftDials, C/client/OverlayRenderer.java:38-61, 151-242), 逐行照搬, 不依赖引擎, 可离线自检 (.AGENT/tests/test_p26.py).

绘制目标是 CanvasLogic.Canvas (按组: groups[组名]); 读到的载具字段由 Aircraft 传入 (FlightHudClient 每帧填).
同原作单例: 6 个指示器与帧计数 tick 都是模块级的, 跨载具保留; tick 与各 update 每帧推进 (原作逐帧, 0.5 第 6 条).

仪表里不随读数变的几何 (底色, 刻度线, 外框, 螺丝, 边框, scale = 1 的像素字母) 拆成盘面函数 (FACES), 由 .AGENT/tools/gen_hud_faces.py
按原作逐像素的画线算法预渲染成贴图, 运行时每个盘面只画一张贴图 (控件数决定引擎每帧开销); 文字与指针照原作逐个画.
拆出去的几何与留下的图元互不重叠, 遮挡关系同原作. 没有预渲染的缩放 (FACE_SCALES 之外) 照原作逐个画.
"""
import math

from ..Config import Hud as Config
from ..Script_Common import MathLogic
from ..Script_Vehicle import EngineLogic
from .CanvasLogic import JInt, JDiv, Rad, ZRot, DirectionFromRotation, FormatFixed, RenderLine, DrawScrew, \
    DrawDialOutline, DrawString1, DrawString2, DrawString3, DrawString4, DrawString5, DrawString6, DrawString8, DrawString9, \
    ToSuperScript, ToSubScript, Width

_F = MathLogic.Float32
_ZERO = (0.0, 0.0, 0.0)
_RT = _F(-1 / 30.0)  # 原作 -1 / 30.0f
_LINE = Config.LINE_HEIGHT
_HALF_LINE = Config.LINE_HEIGHT // 2
BG, FG, FG2, SD, G = Config.COLOR_BG, Config.COLOR_FG, Config.COLOR_FG2, Config.COLOR_SD, Config.COLOR_G
LT0, LT1, LT2, LT3 = Config.COLOR_LT0, Config.COLOR_LT1, Config.COLOR_LT2, Config.COLOR_LT3
HD1, HD2, L1, L2, L3 = Config.COLOR_HD1, Config.COLOR_HD2, Config.COLOR_L1, Config.COLOR_L2, Config.COLOR_L3


class Aircraft(object):
    """原作 HUD 读到的 EngineVehicle 字段. 角度是度; speedVector 为 getSpeedVector (格 / tick); *O 与 prevRoll 是上一 tick 的值."""
    __slots__ = ("speedVector", "xRot", "xRotO", "yRot", "yRotO", "roll", "prevRoll", "y", "enginePower", "mainWarning",
                 "mslWarning", "cautions")

    def __init__(self, **fields):
        for name in self.__slots__:
            setattr(self, name, fields.get(name))


def _Add(a, b):
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def _Sub(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _Scale(v, s):
    return v[0] * s, v[1] * s, v[2] * s


def _Dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _Asin(x):
    """Java Math.asin: 超出 [-1, 1] 为 NaN."""
    return math.asin(x) if -1.0 <= x <= 1.0 else float("nan")


def EdgeCheck(edge, rx, ry, x, y):
    """原作 Indicator.edgeCheck: edge 为 (上, 下, 左, 右) 或 None (不裁剪)."""
    return edge is None or (y - ry > edge[0] and y + ry < edge[1] and x - rx > edge[2] and x + rx < edge[3])


def _Color(alpha, rgb):
    """ARGB32.color(a, r, g, b): 不截断 alpha (原作 alpha 可能大于 255, 只在不会触发的 MISSILE 分支)."""
    return (alpha << 24 | rgb[0] << 16 | rgb[1] << 8 | rgb[2]) & 0xFFFFFFFF


def _Memo(key):
    """绘制结果的缓存 (只为性能, 画出的内容不变): 参数与 key(self, *参数) 都和上一次相同时直接复用上次记录的图元.
    key 要包含方法读到的全部指示器状态; 原作逐帧重画, 结果相同."""
    def decorate(draw):
        name = draw.__name__

        def cached(self, ctx, *args):
            k = (args, key(self, *args))
            memo = self.memo.get(name)
            if memo is not None and memo[0] == k:
                ctx.prims.extend(memo[1])
                return
            start = len(ctx.prims)
            draw(self, ctx, *args)
            self.memo[name] = (k, ctx.prims[start:])
        return cached
    return decorate


def _Face(ctx, name, baseX, baseY, scale):
    """盘面: 有预渲染贴图的缩放画一张贴图, 否则照原作逐个画 (见 FACES)."""
    draw, box, scales = FACES[name]
    if scale in scales:
        left, top, width, height = box(scale)
        ctx.face(Config.FACE_TEXTURE % (name, scale), baseX + left, baseY + top, width, height)
    else:
        draw(ctx, baseX, baseY, scale)


def _LetterA(ctx, x, y):
    """仪表右下角 scale = 1 时用像素画的字母 A (原作各仪表重复的同一段 fill)."""
    ctx.fill(x, y - 4, x + 1, y, FG)
    ctx.fill(x + 1, y - 5, x + 2, y - 4, FG)
    ctx.fill(x + 2, y - 4, x + 3, y, FG)
    ctx.fill(x + 1, y - 3, x + 2, y - 2, FG)


def _LetterI(ctx, x, y):
    ctx.fill(x + 1, y - 5, x + 2, y, FG)


def _LetterT(ctx, x, y):
    ctx.fill(x, y - 5, x + 3, y - 4, FG)
    ctx.fill(x + 1, y - 4, x + 2, y, FG)


class SpeedIndicator(object):
    widthHalf = 100
    bHeightHalf = 35

    def __init__(self):
        self.memo = {}
        self.lastSpeed = self.iSpeed = self.iSpeedRt = self.mSpeed = self.dir = _ZERO

    def update(self, aircraft):
        speed = _Scale(aircraft.speedVector, 20.0)
        self.dir = DirectionFromRotation(aircraft.xRot, aircraft.yRot)
        if speed != self.lastSpeed:
            self.iSpeed = _Sub(speed, self.lastSpeed)
            self.iSpeedRt = _Scale(self.iSpeed, _RT)
            self.lastSpeed = speed
        nextSpeed = _Add(self.iSpeed, self.iSpeedRt)
        if _Dot(nextSpeed, self.iSpeed) > 0:
            self.iSpeed = nextSpeed
        else:
            self.iSpeed = self.iSpeedRt = _ZERO
        self.mSpeed = _Sub(self.lastSpeed, self.iSpeed)

    def drawDashboard(self, ctx, baseX, baseY, color):
        DrawString1(ctx, "AS " + FormatFixed(_Dot(self.lastSpeed, self.dir), 2, 1), baseX - self.widthHalf, baseY, color, True)

    @_Memo(lambda self, *_: (FormatFixed(_Dot(self.lastSpeed, self.dir), 2, 1), JInt(_Dot(self.mSpeed, self.dir) * 10)))
    def drawHUD(self, ctx, baseX, baseY, width, color, edge):
        for i in range(-self.bHeightHalf, self.bHeightHalf, 5):
            if EdgeCheck(edge, 2, 2, baseX - 3, baseY + JDiv(i * width, 100)):
                RenderLine(ctx, baseX - 3, baseY + JDiv(i * width, 100) - 1, baseX - 3, baseY + JDiv((i + 5) * width, 100) + 1, color)
        if EdgeCheck(edge, 5, 5, baseX, baseY):
            DrawString6(ctx, u"AS", baseX - 10, baseY - _LINE, color, False)
            DrawString6(ctx, u"[" + FormatFixed(_Dot(self.lastSpeed, self.dir), 2, 1) + u"}-", baseX, baseY, color, False)
        iz = JInt(_Dot(self.mSpeed, self.dir) * 10)
        nearest = iz // 10
        for v in range(nearest - 5, nearest + 6):
            if v % 10 == 0:
                vp = u"\u2500" if v == nearest else u"\u00b7" + u"%d" % JDiv(v, 10) + u"\u00b7"
            else:
                vp = u"\u2500" if v % 5 == 0 else u"-"
            yy = baseY + JDiv((iz - v * 10) * width, 100)
            if EdgeCheck(edge, 5, 5, baseX, yy):
                DrawString6(ctx, vp, baseX, yy, color, False)

    @_Memo(lambda self, *_: JInt(_Dot(self.mSpeed, self.dir) * 10))
    def drawDials(self, ctx, baseX, baseY, scale):
        # 底色, 刻度, 外框, 像素字母在盘面上; 刻度数字原作在刻度循环里画, 与刻度不重叠
        _Face(ctx, "speed", baseX, baseY, scale)
        scale1, scale3 = (0, 22 * scale, 0), (0, 16 * scale, 0)
        for i in range(0, 60, 10):
            sc = ZRot(scale3, -Rad(6.0 * i))
            DrawString5(ctx, u"%d" % (i // 10), baseX + JInt(sc[0]) + 2, baseY + JInt(sc[1]) - 1, FG, False)
        iz = JInt(_Dot(self.mSpeed, self.dir) * 10)

        # hands
        h1 = ZRot(scale1, -Rad(_F(iz * _F(0.6))))
        RenderLine(ctx, baseX, baseY, baseX + JInt(h1[0]), baseY + JInt(h1[1]), HD1, False, True)

        if scale > 1:
            DrawString9(ctx, u"AS", baseX + 20 * scale + 1, baseY + 25 * scale + 1, FG, False)

        # out of range lamp
        ctx.fill(baseX - 3 * scale, baseY - 3 * scale, baseX + 3 * scale + 1, baseY + 3 * scale + 1, FG)
        ctx.fill(baseX - 2 * scale, baseY - 2 * scale, baseX + 2 * scale + 1, baseY + 2 * scale + 1, LT0 if 0 <= iz < 600 else LT1)


def _SpeedFace(ctx, baseX, baseY, scale):
    """速度表盘面 (SpeedIndicator.java:71-116 的几何部分)."""
    ctx.fill(baseX - 27 * scale, baseY - 27 * scale, baseX + 27 * scale + 1, baseY + 27 * scale + 1, BG)
    scale0, scale1, scale2 = (0, 25 * scale, 0), (0, 22 * scale, 0), (0, 20 * scale, 0)
    for i in range(60):
        angle = -Rad(6.0 * i)
        sa = ZRot(scale0, angle)
        sb = ZRot(scale2 if i % 10 == 0 else scale1, angle)
        RenderLine(ctx, baseX + JInt(sa[0]), baseY + JInt(sa[1]), baseX + JInt(sb[0]), baseY + JInt(sb[1]), FG)
    DrawDialOutline(ctx, baseX, baseY, scale)
    if scale <= 1:
        _LetterA(ctx, baseX + 13, baseY + 26)
        x, y = baseX + 16, baseY + 26  # S
        ctx.fill(x + 1, y - 5, x + 3, y - 4, FG)
        ctx.fill(x, y - 4, x + 1, y - 3, FG)
        ctx.fill(x + 1, y - 3, x + 2, y - 2, FG)
        ctx.fill(x + 2, y - 3, x + 3, y - 1, FG)
        ctx.fill(x, y - 1, x + 2, y, FG)


class AltIndicator(object):
    widthHalf = 100
    bHeightHalf = 35

    def __init__(self):
        self.memo = {}
        self.lastAlt = 0.0
        self.vSpeed = self.iSpeed = self.iSpeedRt = 0.0

    def update(self, aircraft):
        # altitude is relative to sea level (y=63 in OverWorld)
        self.lastAlt = aircraft.y - EngineLogic.SEA_LEVEL
        speed = aircraft.speedVector[1] * 10.0
        if speed != self.vSpeed:
            self.iSpeed = speed - self.vSpeed
            self.iSpeedRt = -self.iSpeed / 30
            self.vSpeed = speed
        if (self.iSpeed + self.iSpeedRt) * self.iSpeed > 0:
            self.iSpeed += self.iSpeedRt
        else:
            self.iSpeed = self.iSpeedRt = 0.0

    def drawDashboard(self, ctx, baseX, baseY, color):
        rt = u"-"
        if self.vSpeed < -10:
            rt = u"\u25bc"
        elif self.vSpeed < -1:
            rt = u"\u23f7"
        elif self.vSpeed > 10:
            rt = u"\u25b2"
        elif self.vSpeed > 1:
            rt = u"\u23f6"
        DrawString3(ctx, u"ALT " + FormatFixed(self.lastAlt, 3, 1) + rt, baseX + self.widthHalf + 5, baseY, color, True)

    @_Memo(lambda self, baseX, baseY, width, *_: (FormatFixed(self.lastAlt, 3, 1), JInt(self.lastAlt),
                                                  JInt((self.vSpeed - self.iSpeed) * width / 40)))
    def drawHUD(self, ctx, baseX, baseY, width, color, edge):
        for i in range(-self.bHeightHalf, self.bHeightHalf, 5):
            if EdgeCheck(edge, 2, 2, baseX, baseY + JDiv(i * width, 100)):
                RenderLine(ctx, baseX, baseY + JDiv(i * width, 100) - 1, baseX, baseY + JDiv((i + 5) * width, 100) + 1, color)

        for value in range(-14, 16):
            x, y = baseX + 4 - (1 if abs(value) >= 10 else 0), baseY + JDiv(value * width, 40)
            if EdgeCheck(edge, 2, 2, x, y):
                DrawString6(ctx, u"\u2011", x, y, color, False)

        if EdgeCheck(edge, 5, 5, baseX, baseY):
            DrawString4(ctx, u"  ALT", baseX + 10, baseY - _LINE, color, False)
            DrawString4(ctx, u"-{" + FormatFixed(self.lastAlt, 3, 1) + u"]", baseX, baseY, color, False)

        iz = JInt(self.lastAlt)
        nearest = iz // 10
        for v in range(nearest - 5, nearest + 6):
            if v % 10 == 0:
                vp = u"\u2500" if v == nearest else u"\u00b7" + u"%d" % JDiv(v, 10) + u"\u00b7"
            else:
                vp = u"\u2500" if v % 5 == 0 else u"-"
            yy = baseY + JDiv((iz - v * 10) * width, 100)
            if EdgeCheck(edge, 5, 5, baseX, yy):
                DrawString4(ctx, vp, baseX, yy, color, False)

        yr = baseY - JInt((self.vSpeed - self.iSpeed) * width / 40)
        if EdgeCheck(edge, 3, 3, baseX + 1, yr):
            DrawString6(ctx, u"\u25b7", baseX + 1, yr, color, False)

    def _Hands(self, scale):
        """两根指针的末端相对表心的坐标."""
        h1 = ZRot((0, 22 * scale, 0), -_F(math.radians(self.lastAlt * _F(3.6))))
        h2 = ZRot((0, 16 * scale, 0), -_F(math.radians(max(0.0, min(2000.0, self.lastAlt)) * _F(0.18))))
        return JInt(h1[0]), JInt(h1[1]), JInt(h2[0]), JInt(h2[1])

    @_Memo(lambda self, baseX, baseY, scale, pullUp: (self._Hands(scale), 0 <= self.lastAlt < 2000,
                                                      JInt(max(min(self.vSpeed - self.iSpeed, 20), -20) * scale)))
    def drawDials(self, ctx, baseX, baseY, scale, pullUp):
        """pullUp: WarningIndicator.cMap 的 PULL_UP (原作直接读警告单例)."""
        # 底色, 刻度, 外框, 像素字母, 左侧刻度条在盘面上; 刻度数字原作在刻度循环里画, 指针不碰外框与左侧刻度条
        _Face(ctx, "alt", baseX, baseY, scale)
        scale3, scale4 = (0, 16 * scale, 0), (0, 10 * scale, 0)
        for i in range(0, 100, 10):
            angle = -Rad(_F(_F(3.6) * i))
            sc, sd = ZRot(scale3, angle), ZRot(scale4, angle)
            DrawString5(ctx, u"%d" % (i // 10), baseX + JInt(sc[0]) + 2, baseY + JInt(sc[1]) - 1, FG, False)
            sub = u"%d" % (i // 5 if i % 50 == 0 else (i // 5) % 10)
            DrawString5(ctx, ToSubScript(sub), baseX + JInt(sd[0]) + 2, baseY + JInt(sd[1]) - 1, FG, False)

        # hands
        x1, y1, x2, y2 = self._Hands(scale)
        RenderLine(ctx, baseX, baseY, baseX + x1, baseY + y1, HD1, False, True)
        RenderLine(ctx, baseX, baseY, baseX + x2, baseY + y2, HD2, False, True)

        if scale > 1:
            DrawString9(ctx, u"ALT", baseX + 20 * scale + 1, baseY + 25 * scale + 1, FG, False)

        # hands
        DrawString6(ctx, u"\u23f4", baseX - 25 * scale + 4, baseY - JInt(max(min(self.vSpeed - self.iSpeed, 20), -20) * scale), HD1, True)

        # caution lamp
        ctx.fill(baseX - 3 * scale, baseY - 3 * scale, baseX + 3 * scale + 1, baseY + 3 * scale + 1, FG)
        ctx.fill(baseX - 2 * scale, baseY - 2 * scale, baseX + 2 * scale + 1, baseY + 2 * scale + 1,
                 LT1 if self.lastAlt < 0 or self.lastAlt >= 2000 or pullUp else LT0)


def _AltFace(ctx, baseX, baseY, scale):
    """高度表盘面 (AltIndicator.java:96-157 的几何部分)."""
    ctx.fill(baseX - 27 * scale, baseY - 27 * scale, baseX + 27 * scale + 1, baseY + 27 * scale + 1, BG)
    scale0, scale1, scale2 = (0, 25 * scale, 0), (0, 22 * scale, 0), (0, 20 * scale, 0)
    for i in range(0, 100, 2):
        angle = -Rad(_F(_F(3.6) * i))
        sa = ZRot(scale0, angle)
        sb = ZRot(scale2 if i % 10 == 0 else scale1, angle)
        RenderLine(ctx, baseX + JInt(sa[0]), baseY + JInt(sa[1]), baseX + JInt(sb[0]), baseY + JInt(sb[1]), FG)
    DrawDialOutline(ctx, baseX, baseY, scale)
    if scale <= 1:
        _LetterA(ctx, baseX + 11, baseY + 26)
        x, y = baseX + 14, baseY + 26  # L
        ctx.fill(x + 1, y - 5, x + 2, y - 1, FG)
        ctx.fill(x + 1, y - 1, x + 3, y, FG)
        _LetterT(ctx, baseX + 17, baseY + 26)
    for i in range(-20, 21, 2):
        ctx.fill(baseX - 26 * scale, baseY + i * scale, baseX - 25 * scale, baseY + i * scale + 1, FG2 if abs(i) > 10 else BG)


_COMPASS = {0: u"S", 72: u"S", 9: u"SW", 18: u"W", 27: u"NW", 36: u"N", 45: u"NE", 54: u"E", 63: u"SE"}


def _CompassLabel(vl):
    return _COMPASS.get(vl, u"|" if vl & 1 == 0 else u"\u16e7")


def _HideNear(vl, vp, nearest, ranges):
    """原作按当前方位把靠近大字的刻度置空: ranges 为 ((vl 集合, 条件), ...)."""
    for values, condition in ranges:
        if vl in values:
            return u"" if condition(nearest) else vp
    return vp


_NARROW = (((8, 10), lambda n: 0 < n <= 18), ((26, 28), lambda n: 18 < n <= 36),
           ((44, 46), lambda n: 36 < n <= 54), ((62, 64), lambda n: 54 < n <= 72))
_NARROWER = (((17, 19), lambda n: 9 < n <= 27), ((35, 37), lambda n: 27 < n <= 45),
             ((53, 55), lambda n: 45 < n <= 63), ((1, 71), lambda n: n > 63 or n <= 9))


class AzimuthIndicator(object):
    def __init__(self):
        self.memo = {}
        self.lastAz = 0.0
        self.miniHUD = False

    def update(self, aircraft):
        self.lastAz = aircraft.yRot

    def _Az(self):
        az = self.lastAz
        while az < 0:
            az += 360
        while az >= 360:
            az -= 360
        return az

    def drawDashboard(self, ctx, baseX, baseY, color):
        self.miniHUD = True
        self.drawHUD(ctx, baseX, baseY + 9, 100, color, None)
        self.miniHUD = False

    @_Memo(lambda self, *_: (JInt(self._Az()), self.miniHUD))
    def drawHUD(self, ctx, baseX, baseY, width, color, edge):
        az = self._Az()
        if self.miniHUD:
            DrawString8(ctx, u"\u25bd", baseX + 1, baseY - 6, color, self.miniHUD)
        elif EdgeCheck(edge, 5, 5, baseX, baseY + 2):
            DrawString2(ctx, u"\u25b3", baseX + 1, baseY - 1, color, self.miniHUD)
        iz = JInt(az)
        nearest = iz // 5
        for v in range(nearest - 9, nearest + 10):
            vl = v + 72 if v < 0 else v
            vp = _CompassLabel(vl)
            if width < 200:
                vp = _HideNear(vl, vp, nearest, _NARROW)
            if width < 100:
                vp = _HideNear(vl, vp, nearest, _NARROWER)
            xx = baseX - JDiv((iz - v * 5) * width, 100)
            if EdgeCheck(edge, 5, 5, xx, baseY):
                DrawString8(ctx, vp, xx, baseY, color, self.miniHUD)

    @_Memo(lambda self, *_: JInt(self._Az()))
    def drawDials(self, ctx, baseX, baseY, scale):
        az = self._Az()
        # dial 109x19, scale max to 2
        scale = min(scale, 2)
        _Face(ctx, "azimuth_back", baseX, baseY, scale)

        # compass
        iz = JInt(az)
        edge = (baseY - 7, baseY + 7, baseX - 52 * scale, baseX + 52 * scale)
        nearest = iz // 5
        for v in range(nearest - 9, nearest + 10):
            vl = v + 72 if v < 0 else v
            vp = _CompassLabel(vl)
            if scale < 2:
                vp = _HideNear(vl, vp, nearest, _NARROW)
            xx = baseX - (iz - v * 5) * scale
            if EdgeCheck(edge, 5, 5, xx, baseY):
                DrawString5(ctx, vp, xx, baseY, FG, self.miniHUD)

        # border (盖住伸出窗口的刻度) 与指针线在前景盘面上
        _Face(ctx, "azimuth_front", baseX, baseY, scale)
        DrawString8(ctx, u"\u23f7", baseX + 2, baseY - 6 * scale + 7, HD1, False)
        DrawString2(ctx, u"\u23f6", baseX + 2, baseY + 6 * scale - 6, HD1, False)
        if scale > 1:
            DrawString9(ctx, u"AI", baseX + 50 * scale + 1, baseY + 7 * scale + 1, FG, False)


def _AzimuthBack(ctx, baseX, baseY, scale):
    """方位仪底色 (AzimuthIndicator.java:96): 底边 baseY + 9 + 1 没乘缩放 (0.5 第 7 条)."""
    ctx.fill(baseX - 54 * scale, baseY - 9 * scale, baseX + 54 * scale + 1, baseY + 9 + 1, BG)


def _AzimuthFront(ctx, baseX, baseY, scale):
    """方位仪边框到指针线 (AzimuthIndicator.java:132-149) 与 scale = 1 的像素标签."""
    ctx.fill(baseX - 54 * scale, baseY - 9 * scale, baseX + 54 * scale + 1, baseY - 5 * scale + 1, BG)
    ctx.fill(baseX - 54 * scale, baseY - 9 * scale, baseX - 42 * scale + 1, baseY + 9 * scale + 1, BG)
    ctx.fill(baseX + 42 * scale, baseY - 9 * scale, baseX + 54 * scale + 1, baseY + 9 * scale + 1, BG)
    ctx.fill(baseX - 54 * scale, baseY + 5 * scale, baseX + 54 * scale + 1, baseY + 9 * scale + 1, BG)
    ctx.fill(baseX - 54 * scale, baseY - 9 * scale, baseX + 54 * scale + 1, baseY - 7 * scale, FG)
    ctx.fill(baseX - 54 * scale, baseY - 9 * scale, baseX - 52 * scale, baseY + 9 * scale + 1, FG)
    ctx.fill(baseX - 54 * scale, baseY + 7 * scale + 1, baseX + 54 * scale + 1, baseY + 9 * scale + 1, FG)
    ctx.fill(baseX + 52 * scale + 1, baseY - 9 * scale, baseX + 54 * scale + 1, baseY + 9 * scale + 1, FG)
    DrawScrew(ctx, baseX - 49 * scale, baseY, scale, True, FG)
    DrawScrew(ctx, baseX + 49 * scale, baseY, scale, False, FG)
    ctx.fill(baseX - 41 * scale, baseY - 4 * scale, baseX + 41 * scale + 1, baseY - 3 * scale, SD)
    ctx.fill(baseX - 41 * scale, baseY - 4 * scale, baseX - 40 * scale, baseY + 4 * scale + 1, SD)
    ctx.fill(baseX - 42 * scale, baseY - 5 * scale, baseX + 42 * scale + 1, baseY - 4 * scale, FG)
    ctx.fill(baseX - 42 * scale, baseY - 5 * scale, baseX - 41 * scale, baseY + 5 * scale + 1, FG)
    ctx.fill(baseX - 42 * scale, baseY + 4 * scale + 1, baseX + 42 * scale + 1, baseY + 5 * scale + 1, FG)
    ctx.fill(baseX + 41 * scale + 1, baseY - 5 * scale, baseX + 42 * scale + 1, baseY + 5 * scale + 1, FG)
    RenderLine(ctx, baseX, baseY - 5 * scale, baseX, baseY + 5 * scale, HD1, False, True)
    if scale <= 1:
        # 原作 scale = 1 时画成 "HI" (0.5 第 7 条)
        x, y = baseX + 43, baseY + 8  # H
        ctx.fill(x, y - 5, x + 1, y, FG)
        ctx.fill(x + 2, y - 5, x + 3, y, FG)
        ctx.fill(x + 1, y - 3, x + 2, y - 2, FG)
        _LetterI(ctx, baseX + 46, baseY + 8)


_LADDER = (-90, -75, -60, -45, -30, -15, 0, 15, 30, 45, 60, 75, 90)


class AttitudeIndicator(object):
    def __init__(self):
        self.memo = {}
        self.yawRate = self.pitch = self.roll = 0.0

    def update(self, aircraft):
        self.pitch = aircraft.xRot
        self.yawRate = _YawDelta(aircraft) * 20
        self.roll = aircraft.roll

    def _Offset(self, size):
        """刻度线的平移 (像素): 横向按偏航角速度, 竖向按俯仰."""
        return JInt(self.yawRate / 20), JInt(math.sin(math.radians(self.pitch)) * size)

    @_Memo(lambda self, *_: (self.roll, self._Offset(100)))
    def drawHUD(self, ctx, baseX, baseY, width, color, edge):
        # Pitch ladder
        vecBase = (baseX - 1, baseY, 0)
        roll2 = Rad(self.roll)
        scale = _F(width / 100.0)
        xn, yn = self._Offset(100)
        for value in _LADDER:
            y = -JInt(math.sin(math.radians(value)) * 100) - yn
            if abs(y) > 55:
                continue
            x1 = -40 if value == 0 else -32
            x2 = -23 if value in (-75, -45, -15, 15, 45, 75) else -12
            x3, x4 = -x2, -x1
            v1, v2, v3, v4, v5, v6 = [_Add(_Scale(ZRot((x - xn, yy, 0), roll2), scale), vecBase)
                                      for x, yy in ((x1, y), (x2, y), (x3, y), (x4, y), (x1, y + 3), (x4, y + 3))]
            lgroup = ((JInt(v1[0]), JInt(v1[1]), JInt(v2[0]), JInt(v2[1])), (JInt(v3[0]), JInt(v3[1]), JInt(v4[0]), JInt(v4[1])))
            lgroup2 = ((JInt(v1[0]), JInt(v1[1]), JInt(v5[0]), JInt(v5[1])), (JInt(v4[0]), JInt(v4[1]), JInt(v6[0]), JInt(v6[1])))
            for l in lgroup:
                if EdgeCheck(edge, JDiv(abs(l[2] - l[0]), 2), 2, JDiv(l[0] + l[2], 2), JDiv(l[1] + l[3], 2)):
                    RenderLine(ctx, l[0], l[1], l[2], l[3], color, value < 0)
            if value != 0:
                for l in lgroup2:
                    if EdgeCheck(edge, 2, 2, l[0], l[1]):
                        RenderLine(ctx, l[0], l[1], l[2], l[3], color)
                if abs(value) in (15, 45, 75):
                    text = ToSuperScript(u"%d" % abs(value))
                    if EdgeCheck(edge, 2, 2, JInt(v2[0]), JInt(v2[1])):
                        DrawString1(ctx, text, JInt(v2[0]), JInt(v2[1]), color, False)
                    if EdgeCheck(edge, 2, 2, JInt(v3[0]), JInt(v3[1])):
                        DrawString3(ctx, text, JInt(v3[0]), JInt(v3[1]), color, False)

    @_Memo(lambda self, *_: (self.roll, self._Offset(40)))
    def drawDials(self, ctx, baseX, baseY, scale):
        _Face(ctx, "dial_lt0", baseX, baseY, scale)

        # Pitch ladder
        vecBase = (baseX, baseY, 0)
        roll2 = Rad(self.roll)
        v0 = (0, 4 * scale, 0)
        xn, yn = self._Offset(40)
        vd = (xn * scale, -yn * scale, 0)
        edge0 = (baseY - 27 * scale, baseY + 27 * scale, baseX - 27 * scale, baseX + 27 * scale)

        def At(v):
            return _Add(ZRot(_Add(v, vd), roll2), vecBase)

        for i in range(10):
            v01 = _Scale(v0, i)
            v02 = _Add(_Scale(v0, i + 1), (0, scale, 0))
            v1, v2 = At(v01), At(v02)
            if EdgeCheck(edge0, 2 * scale, 2 * scale, JDiv(JInt(v1[0] + v2[0]), 2), JDiv(JInt(v1[1] + v2[1]), 2)):
                RenderLine(ctx, JInt(v2[0]), JInt(v2[1]), JInt(v1[0]), JInt(v1[1]), L2)
            v1, v2 = At(_Scale(v01, -1)), At(_Scale(v02, -1))
            if EdgeCheck(edge0, 2 * scale, 2 * scale, JDiv(JInt(v1[0] + v2[0]), 2), JDiv(JInt(v1[1] + v2[1]), 2)):
                RenderLine(ctx, JInt(v2[0]), JInt(v2[1]), JInt(v1[0]), JInt(v1[1]), L1)
        for value in _LADDER:
            y = -JInt(math.sin(math.radians(value)) * 40)
            v1, v2, v3, v4, v5 = [At(_Scale((x, y, 0), scale)) for x in (20, 10, -10, -20, 0)]
            if value != 0:
                c = L1 if value > 0 else L2
                for a, b in ((v2, v5), (v3, v5)) + (((v2, v1), (v3, v4)) if value % 30 == 0 else ()):
                    if EdgeCheck(edge0, 2 * scale, 2 * scale, JDiv(JInt(b[0] + a[0]), 2), JDiv(JInt(b[1] + a[1]), 2)):
                        RenderLine(ctx, JInt(a[0]), JInt(a[1]), JInt(b[0]), JInt(b[1]), c)
            else:
                v00 = (4 * scale, 0, 0)
                for step, r in ((1, 2 * scale), (-1, 3 * scale)):
                    i = 0
                    while abs(i) <= 200:  # 原作 while (true), 出框即停; 加上限防缩放为 0 时死循环
                        v01 = At(_Scale(v00, i))
                        v02 = At(_Add(_Scale(v00, i + step), (step * scale, 0, 0)))
                        if not EdgeCheck(edge0, r, r, JDiv(JInt(v01[0] + v02[0]), 2), JDiv(JInt(v01[1] + v02[1]), 2)):
                            break
                        RenderLine(ctx, JInt(v02[0]), JInt(v02[1]), JInt(v01[0]), JInt(v01[1]), L3)
                        i += step

        # border (盖住伸出窗口的刻度线) 在前景盘面上
        _Face(ctx, "attitude_front", baseX, baseY, scale)
        if scale > 1:
            DrawString9(ctx, u"AI", baseX + 20 * scale + 1, baseY + 25 * scale + 1, FG, False)


def _DialLt0(ctx, baseX, baseY, scale):
    """姿态仪与矢量仪的灰色底 (AttitudeIndicator.java:84, VectorIndicator.java:112, 两处相同)."""
    ctx.fill(baseX - 27 * scale, baseY - 27 * scale, baseX + 27 * scale + 1, baseY + 27 * scale + 1, LT0)


def _DialBorder(ctx, baseX, baseY, scale):
    """姿态仪与矢量仪共同的边框到 0 刻度 (原作两处逐行相同, AttitudeIndicator.java:160-176, VectorIndicator.java:126-144)."""
    ctx.fill(baseX - 27 * scale, baseY - 27 * scale, baseX + 27 * scale + 1, baseY - 19 * scale + 1, BG)
    ctx.fill(baseX - 27 * scale, baseY - 27 * scale, baseX - 19 * scale + 1, baseY + 27 * scale + 1, BG)
    ctx.fill(baseX + 19 * scale, baseY - 27 * scale, baseX + 27 * scale + 1, baseY + 27 * scale + 1, BG)
    ctx.fill(baseX - 27 * scale, baseY + 19 * scale, baseX + 27 * scale + 1, baseY + 27 * scale + 1, BG)

    DrawDialOutline(ctx, baseX, baseY, scale)

    ctx.fill(baseX - 18 * scale, baseY - 18 * scale, baseX + 18 * scale + 1, baseY - 17 * scale, SD)
    ctx.fill(baseX - 18 * scale, baseY - 18 * scale, baseX - 17 * scale, baseY + 18 * scale + 1, SD)
    ctx.fill(baseX - 19 * scale, baseY - 19 * scale, baseX + 19 * scale + 1, baseY - 18 * scale, FG)
    ctx.fill(baseX - 19 * scale, baseY - 19 * scale, baseX - 18 * scale, baseY + 19 * scale + 1, FG)
    ctx.fill(baseX - 19 * scale, baseY + 18 * scale + 1, baseX + 19 * scale + 1, baseY + 19 * scale + 1, FG)
    ctx.fill(baseX + 18 * scale + 1, baseY - 19 * scale, baseX + 19 * scale + 1, baseY + 19 * scale + 1, FG)
    ctx.fill(baseX - 25 * scale, baseY, baseX - 19 * scale + 1, baseY + 1, HD1)
    ctx.fill(baseX + 19 * scale, baseY, baseX + 25 * scale + 1, baseY + 1, HD1)
    ctx.fill(baseX, baseY - 25 * scale, baseX + 1, baseY - 19 * scale + 1, HD1)


def _AttitudeFront(ctx, baseX, baseY, scale):
    """姿态仪边框, 0 刻度与 scale = 1 的像素字母 (AttitudeIndicator.java:159-193)."""
    _DialBorder(ctx, baseX, baseY, scale)
    ctx.fill(baseX, baseY + 19 * scale, baseX + 1, baseY + 25 * scale + 1, HD1)
    if scale <= 1:
        _LetterA(ctx, baseX + 13, baseY + 26)
        _LetterI(ctx, baseX + 16, baseY + 26)


def _YawDelta(aircraft):
    """getYRot - yRotO. 基岩偏航在 [-180, 180) 回绕 (原作不回绕), 差值按最短方向取, 免得跨过 ±180 时跳 360 度."""
    return MathLogic.WrapDegrees(aircraft.yRot - aircraft.yRotO)


class VectorIndicator(object):
    def __init__(self):
        self.memo = {}
        self.pitchRate = self.yawRate = self.rollRate = 0.0
        self.lastSpeed = self.iSpeed = self.iSpeedRt = _ZERO
        self.hAngle = 0.0

    def _HudMarks(self, baseX, baseY, width):
        """玻璃 HUD 上四个游标的位置: 翻滚率与侧滑的 x, 角速度框的 x, y."""
        return baseX + 1 + JInt(self.rollRate * width / 4), baseX - JInt(self.hAngle * width / 900) + 1, \
            JInt(baseX - _F(self.yawRate * width / 200)), JInt(baseY - _F(self.pitchRate * width / 200))

    def _DialMarks(self, scale):
        """仪表上四个游标相对表心的偏移: 角速度框的 x, y, 侧滑球与翻滚率的 x."""
        return JInt(self.yawRate * 0.15 * scale), JInt(self.pitchRate * 0.15 * scale), JInt(self.hAngle * scale / 6), \
            JInt(self.rollRate * scale * 10)

    def update(self, aircraft):
        self.pitchRate = (aircraft.xRot - aircraft.xRotO) * 20
        yaw = aircraft.yRot
        self.yawRate = _YawDelta(aircraft) * 20
        self.rollRate = math.radians((aircraft.roll - aircraft.prevRoll) * 20)
        speed = _Scale(aircraft.speedVector, 20.0)
        if speed != self.lastSpeed:
            self.iSpeed = _Sub(speed, self.lastSpeed)
            self.iSpeedRt = _Scale(self.iSpeed, _RT)
            self.lastSpeed = speed
        nextSpeed = _Add(self.iSpeed, self.iSpeedRt)
        if _Dot(nextSpeed, self.iSpeed) > 0:
            self.iSpeed = nextSpeed
        else:
            self.iSpeed = self.iSpeedRt = _ZERO
        mSpeed = _Sub(self.lastSpeed, self.iSpeed)
        vNormal = DirectionFromRotation(0.0, yaw + 90)
        self.hAngle = math.degrees(_Asin(_Dot(MathLogic.Normalize(mSpeed), vNormal)))

    @_Memo(lambda self, baseX, baseY, width, *_: self._HudMarks(baseX, baseY, width))
    def drawHUD(self, ctx, baseX, baseY, width, color, edge):
        rx, hsx, x0, y0 = self._HudMarks(baseX, baseY, width)
        if EdgeCheck(edge, 5, 5, baseX, baseY - JDiv(width, 10)):
            DrawString5(ctx, u"\u00afW\u00af", baseX + 1, baseY - JDiv(width * 30, 100) + 3, color, False)
        if EdgeCheck(edge, 5, 5, baseX - JDiv(width * 10, 100), baseY):
            RenderLine(ctx, baseX - JDiv(width * 15, 100) - 4, baseY, baseX - JDiv(width * 5, 100) - 4, baseY, color)
        if EdgeCheck(edge, 8, 8, baseX - JDiv(width * 37, 100), baseY):
            RenderLine(ctx, baseX - JDiv(width * 45, 100) - 2, baseY, baseX - JDiv(width * 30, 100) - 2, baseY, color)
        if EdgeCheck(edge, 5, 5, baseX + JDiv(width * 10, 100), baseY):
            RenderLine(ctx, baseX + JDiv(width * 5, 100) + 2, baseY, baseX + JDiv(width * 15, 100) + 2, baseY, color)
        if EdgeCheck(edge, 8, 8, baseX + JDiv(width * 37, 100), baseY):
            RenderLine(ctx, baseX + JDiv(width * 30, 100), baseY, baseX + JDiv(width * 45, 100), baseY, color)
        if EdgeCheck(edge, 5, 5, baseX - JDiv(width * 6, 100), baseY):
            DrawString6(ctx, u"\u25b7", baseX - JDiv(width * 5, 100), baseY, color, False)
        if EdgeCheck(edge, 5, 5, baseX + JDiv(width * 6, 100), baseY):
            DrawString4(ctx, u"\u25c1", baseX + JDiv(width * 5, 100) + 1, baseY, color, False)

        # bank angle scale
        if EdgeCheck(edge, 2, 2, baseX + 1, baseY + JDiv(width * 45, 100) - 1):
            DrawString2(ctx, u"'", baseX + 1, baseY + JDiv(width * 45, 100) - 1, color, False)
        for i in range(1, 13):
            y = baseY + JDiv(width * 45, 100) - (1 if i >= 10 else 0)
            if EdgeCheck(edge, 2, 2, baseX + 1 + JDiv(i * width, 40), y):
                DrawString2(ctx, u"'", baseX + 1 + JDiv(i * width, 40), y, color, False)
            if EdgeCheck(edge, 2, 2, baseX + 1 - JDiv(i * width, 40), y):
                DrawString2(ctx, u"'", baseX + 1 - JDiv(i * width, 40), y, color, False)

        if EdgeCheck(edge, 5, 5, rx, baseY + JDiv(width * 45, 100) - 4):
            DrawString8(ctx, u"\u25bd", rx, baseY + JDiv(width * 45, 100), color, False)

        if EdgeCheck(edge, 5, 5, hsx, baseY + JDiv(width * 45, 100) - 1):
            DrawString8(ctx, u"\u2b58", hsx, baseY + JDiv(width * 45, 100) + 7, color, False)

        if EdgeCheck(edge, 5, 5, x0, y0):
            ctx.renderOutline(x0 - 3, y0 - 2, 5, 5, color)
            RenderLine(ctx, x0 - 1, y0 - 5, x0 - 1, y0 - 2, color)
            RenderLine(ctx, x0 - 6, y0, x0 - 3, y0, color)
            RenderLine(ctx, x0 + 1, y0, x0 + 4, y0, color)

    @_Memo(lambda self, baseX, baseY, scale: self._DialMarks(scale))
    def drawDials(self, ctx, baseX, baseY, scale):
        dx, dy, ball, roll = self._DialMarks(scale)
        _Face(ctx, "dial_lt0", baseX, baseY, scale)
        # cursor
        xr, yr = baseX - dx, baseY - dy
        edge0 = (baseY - 27 * scale, baseY + 27 * scale, baseX - 27 * scale, baseX + 27 * scale)
        if EdgeCheck(edge0, 5, 5, xr, yr):
            ctx.renderOutline(xr - 2, yr - 2, 5, 5, BG)
            RenderLine(ctx, xr, yr - 5, xr, yr - 2, BG)
            RenderLine(ctx, xr - 5, yr, xr - 2, yr, BG)
            RenderLine(ctx, xr + 2, yr, xr + 5, yr, BG)
        DrawString5(ctx, u"\u23fa", baseX - ball + 2, baseY + 15 * scale + 1, HD1, True)

        # border, glass tube, W 线, 像素字母, 底部刻度在前景盘面上 (底部刻度原作在 ¯W¯ 与字母之后画, 互不重叠)
        _Face(ctx, "vector_front", baseX, baseY, scale)
        DrawString2(ctx, u"\u00afW\u00af", baseX + 2, baseY - 18 * scale - 1, HD2, True)
        if scale > 1:
            DrawString9(ctx, u"TC", baseX + 20 * scale + 1, baseY + 25 * scale + 1, FG, False)

        # hands
        DrawString2(ctx, u"\u23f7", baseX + roll + 2, baseY + 25 * scale - 4, HD1, True)


def _VectorFront(ctx, baseX, baseY, scale):
    """矢量仪边框到底部刻度的几何部分 (VectorIndicator.java:125-177)."""
    # border
    _DialBorder(ctx, baseX, baseY, scale)

    # glass tube
    RenderLine(ctx, baseX - 20 * scale, baseY + 14 * scale, baseX + 20 * scale, baseY + 14 * scale, G)
    RenderLine(ctx, baseX - 20 * scale, baseY + 18 * scale, baseX + 20 * scale, baseY + 18 * scale, G)
    RenderLine(ctx, baseX - 2 * scale, baseY + 14 * scale, baseX - 2 * scale, baseY + 18 * scale, HD1)
    RenderLine(ctx, baseX + 2 * scale, baseY + 14 * scale, baseX + 2 * scale, baseY + 18 * scale, HD1)
    RenderLine(ctx, baseX - 20 * scale, baseY + 14 * scale, baseX - 20 * scale, baseY + 18 * scale, FG)
    RenderLine(ctx, baseX + 20 * scale, baseY + 14 * scale, baseX + 20 * scale, baseY + 18 * scale, FG)

    # W
    RenderLine(ctx, baseX - 26 * scale, baseY - 18 * scale, baseX - 2 * scale, baseY - 18 * scale, HD2, False, True)
    RenderLine(ctx, baseX + 2 * scale, baseY - 18 * scale, baseX + 26 * scale, baseY - 18 * scale, HD2, False, True)
    if scale <= 1:
        _LetterT(ctx, baseX + 13, baseY + 26)
        x, y = baseX + 16, baseY + 26  # C
        ctx.fill(x + 1, y - 5, x + 3, y - 4, FG)
        ctx.fill(x, y - 4, x + 1, y - 1, FG)
        ctx.fill(x + 1, y - 1, x + 3, y, FG)
    for i in range(-16, 17, 2):
        ctx.fill(baseX + i * scale, baseY + 25 * scale + 1, baseX + i * scale + 1, baseY + 26 * scale + 1, FG2 if abs(i) >= 10 else BG)


def NotePitch(note):
    """原版 NoteBlock.getPitchFromNote: 2 ^ ((note - 12) / 12)."""
    return 2.0 ** ((note - 12) / 12.0)


class WarningIndicator(object):
    def __init__(self):
        self.memo = {}
        self.miniHUD = self.cWarning = self.cMsl = False
        self.cMap = dict((caution, False) for caution in EngineLogic.CAUTIONS)

    def _Key(self, *_):
        return self.miniHUD, self.cWarning, self.cMsl, tuple(self.cMap[caution] for caution in EngineLogic.CAUTIONS)

    def update(self, aircraft, tick):
        """返回这一帧要播的提示音 [(声音事件, 音高), ...] (原作 playLocalSound, 音量 1, 在载具中心)."""
        sounds = []
        if aircraft.mslWarning > 0:
            if tick % 10 == 0:
                self.cMsl = not self.cMsl
            if tick % 5 == 0:
                sounds.append((Config.SOUND_PLING, NotePitch(24)))
                sounds.append((Config.SOUND_PLING, NotePitch(22)))
        else:
            self.cMsl = False

        if aircraft.mainWarning > 0:
            if tick % 10 == 0:
                self.cWarning = not self.cWarning
                if not self.cMsl:
                    sounds.append((Config.SOUND_BIT, NotePitch(16 if self.cWarning else 24)))
        else:
            self.cWarning = False

        for caution in EngineLogic.CAUTIONS:
            if aircraft.cautions[caution] > 0:
                if tick % 15 == 0:
                    self.cMap[caution] = not self.cMap[caution]
                if aircraft.mainWarning == 0 and aircraft.mslWarning == 0 and tick % 60 == 0:
                    sounds.append((Config.SOUND_BIT, NotePitch(5)))
            else:
                self.cMap[caution] = False
        return sounds

    def drawDashboard(self, ctx, baseX, baseY, color):
        self.miniHUD = True
        self.drawHUD(ctx, baseX, baseY - 18, 100, color, None)
        self.miniHUD = False

    @_Memo(_Key)
    def drawHUD(self, ctx, baseX, baseY, width, color, edge):
        for flag, text in ((self.cMsl, u"[MISSILE]"), (self.cWarning, u"[WARNING]")):
            if flag:
                if EdgeCheck(edge, JDiv(Width(text), 4), _HALF_LINE, baseX + 1, baseY):
                    DrawString8(ctx, text, baseX + 1, baseY, color, self.miniHUD)
                break
        if not any(self.cMap.values()):
            return
        s = u"".join(u"[" + caution.replace("_", " ") + u"]" for caution in EngineLogic.CAUTIONS if self.cMap[caution])
        if EdgeCheck(edge, JDiv(Width(s), 4), _HALF_LINE, baseX + 1, baseY):
            DrawString2(ctx, s, baseX + 1, baseY, color, self.miniHUD)

    @_Memo(_Key)
    def drawDials(self, ctx, baseX, baseY, scale):
        # 底色, 边框, 螺丝, 灯框在盘面上 (原作灯框与各灯交替画, 互不重叠)
        _Face(ctx, "warning", baseX, baseY, 1)
        # caution lamp
        ctx.fill(baseX - 10, baseY - 25, baseX + 10 + 1, baseY - 7 + 1, LT1 if self.cWarning else LT0)
        DrawString5(ctx, u"MAIN", baseX + 2, baseY - 16, LT3, False)
        ctx.fill(baseX - 10, baseY - 1, baseX + 10 + 1, baseY + 9 + 1, LT2 if self.cMap["VOID"] else LT0)
        DrawString5(ctx, u"VOID", baseX + 2, baseY + 4, LT3, False)
        ctx.fill(baseX - 10, baseY + 15, baseX + 10 + 1, baseY + 25 + 1, LT2 if self.cMap["DAMAGED"] else LT0)
        DrawString5(ctx, u"DMG", baseX + 2, baseY + 20, LT3, False)


def _WarningFace(ctx, baseX, baseY, scale):
    """警告灯盘面 (WarningIndicator.java:114-132 的几何部分; 不缩放)."""
    # dial 29x75
    ctx.fill(baseX - 14, baseY - 37, baseX + 14 + 1, baseY + 37 + 1, BG)

    # border
    ctx.fill(baseX - 14, baseY - 37, baseX + 14 + 1, baseY - 35, FG)
    ctx.fill(baseX - 14, baseY - 37, baseX - 12, baseY + 37 + 1, FG)
    ctx.fill(baseX - 14, baseY + 35 + 1, baseX + 14 + 1, baseY + 37 + 1, FG)
    ctx.fill(baseX + 12 + 1, baseY - 37, baseX + 14 + 1, baseY + 37 + 1, FG)
    DrawScrew(ctx, baseX, baseY - 32, 1, True, FG)
    DrawScrew(ctx, baseX, baseY + 32, 1, False, FG)
    ctx.fill(baseX - 11, baseY - 26, baseX + 11 + 1, baseY - 6 + 1, FG)
    ctx.fill(baseX - 11, baseY - 2, baseX + 11 + 1, baseY + 10 + 1, FG)
    ctx.fill(baseX - 11, baseY + 14, baseX + 11 + 1, baseY + 26 + 1, FG)


def _Box55(scale):
    """55x55 仪表盘面相对 (baseX, baseY) 的 (左, 上, 宽, 高)."""
    return -27 * scale, -27 * scale, 54 * scale + 1, 54 * scale + 1


# 盘面名 -> (绘制函数 fn(ctx, baseX, baseY, scale), 盘面框 fn(scale), 预渲染的缩放); 贴图由 .AGENT/tools/gen_hud_faces.py 生成
FACES = {
    "speed": (_SpeedFace, _Box55, Config.FACE_SCALES),
    "alt": (_AltFace, _Box55, Config.FACE_SCALES),
    "azimuth_back": (_AzimuthBack, lambda s: (-54 * s, -9 * s, 108 * s + 1, 18 * s + 1), (1, 2)),
    "azimuth_front": (_AzimuthFront, lambda s: (-54 * s, -9 * s, 108 * s + 1, 18 * s + 1), (1, 2)),
    "dial_lt0": (_DialLt0, _Box55, Config.FACE_SCALES),
    "attitude_front": (_AttitudeFront, _Box55, Config.FACE_SCALES),
    "vector_front": (_VectorFront, _Box55, Config.FACE_SCALES),
    "warning": (_WarningFace, lambda s: (-14, -37, 29, 75), (1,)),
}

SPEED = SpeedIndicator()
ALT = AltIndicator()
AZIMUTH = AzimuthIndicator()
ATTITUDE = AttitudeIndicator()
VECTOR = VectorIndicator()
WARNING = WarningIndicator()
# 原作 OverlayRenderer.INSTANCE.tick
_frame = {"tick": 0}


def NextFrame():
    """原作 renderOverlay 每帧 tick = (tick + 1) % 60 (不显示 HUD 时也走)."""
    _frame["tick"] = (_frame["tick"] + 1) % 60
    return _frame["tick"]


def Update(aircraft):
    """原作 renderOverlay 里 for (Indicator i : INDICATORS) i.update(...) (C/client/OverlayRenderer.java:50); 返回要播的提示音."""
    SPEED.update(aircraft)
    ALT.update(aircraft)
    AZIMUTH.update(aircraft)
    ATTITUDE.update(aircraft)
    VECTOR.update(aircraft)
    return WARNING.update(aircraft, _frame["tick"])


# 玻璃 HUD 的各组在这个固定原点处画, 再整组平移: 视线相对机身转动时只挪面板, 不用逐个改控件.
# 比 HUD 的半宽大, 坐标都是正数, 向零截断的方向同原作
_ORIGIN = 1024


def _DrawMoved(draw, canvas, x, y, width, color, edge):
    """draw(canvas, x, y, width, color, edge), 但图元记成相对 canvas.origin 的. 水平 / 竖直虚线的点因此跟着 HUD 走
    (原作只画屏幕坐标为奇数的像素, 见移植偏差)."""
    dx, dy = canvas.origin = (x - _ORIGIN, y - _ORIGIN)
    draw(canvas, _ORIGIN, _ORIGIN, width, color, (edge[0] - dy, edge[1] - dy, edge[2] - dx, edge[3] - dx))


def RenderAircraftHUD(groups, screenWidth, screenHeight, playerRot, aircraft, firstPerson, dashY):
    """原作 renderAircraftHUD (C/client/OverlayRenderer.java:151-230).

    :param groups: 组名 -> Canvas, 用 hud_* 组 (第一人称) 或 mini 组
    :param playerRot: 玩家这一 tick 开始时的 (俯仰, 偏航) (原作 xRotO / yRotO, 俯仰不含相机叠加的载具俯仰)
    :param dashY: 迷你 HUD 的基线 (原作 屏高 - barHeightOffset - healthBarRow * 10 - 10, 布局由调用方算)
    """
    xC, yC = screenWidth // 2, screenHeight // 2
    sqD = min(screenWidth * 4 // 10, screenHeight * 4 // 10)
    rcX, rcY, rc2X, rc2Y = xC, yC, xC, yC
    alpha = 255
    acYR = aircraft.yRotO
    acZR = aircraft.roll
    playerXR, playerYR = playerRot
    relXR = playerXR - 10
    # 原作 relYR 的写法只在差值不越过 ±180 时成立 (Java 偏航不回绕), 基岩偏航回绕, 先把差值规范到 [-180, 180)
    diff = MathLogic.WrapDegrees(playerYR - acYR)
    relYR = diff if abs(diff) < abs(360 - diff) else 360 - diff
    xDt = min(max(0.0, abs(relXR) - 5.0) / 25.0, 1.0)
    yDt = min(max(0.0, abs(relYR) - 5.0) / 25.0, 1.0)
    alpha = JInt(_F(alpha * min(1.0 - xDt, 1.0 - yDt)))  # XY: +-30deg=fade, +-5deg=solid
    rcY = JInt(_F(rcY - (relXR / 30.0) * sqD * 0.8))  # HUD Y pos
    rcY -= sqD * 3 // 16  # HUD Y correction
    rcY = JInt(_F(rcY + (abs(relYR) / 30.0) * sqD * 0.1))  # YRot correction
    rcY = JInt(_F(rcY + acZR * relYR * sqD * 0.0005))  # roll-YRot correction
    rcX = JInt(_F(rcX - (relYR / 30.0) * sqD * 0.9))  # HUD X pos
    rcX = JInt(_F(rcX - acZR * sqD * 0.01))  # HUD X correction

    rc2Y = JInt(_F(rc2Y - (relXR / 30.0) * sqD * 0.4))
    rc2Y -= sqD * 4 // 16
    rc2Y = JInt(_F(rc2Y + (abs(relYR) / 30.0) * sqD * 0.1))
    rc2Y = JInt(_F(rc2Y + acZR * relYR * sqD * 0.0005))
    rc2X = JInt(_F(rc2X - (relYR / 30.0) * sqD * 0.5))
    rc2X = JInt(_F(rc2X - acZR * sqD * 0.01))

    if firstPerson:
        # Draw glasspane
        pane = groups["hud_pane"]
        color = _Color(JInt(math.floor(alpha * 0.8 + 0.5)), (255, 255, 255))
        p = _Vp(rcX, rcY, sqD // 2, Rad(_F(relXR + 15)), Rad(relYR))
        RenderLine(pane, p[0], p[1], p[2], p[3], color)  # H1
        RenderLine(pane, p[0], p[1], p[4], p[5], color)  # V1
        RenderLine(pane, p[4], p[5], p[6], p[7], color)  # H2
        RenderLine(pane, p[2], p[3], p[6], p[7], color)  # V2
        edge = (JDiv(p[1] + p[3], 2), JDiv(p[5] + p[7], 2), JDiv(p[0] + p[4], 2), JDiv(p[2] + p[6], 2))
        alpha = JInt(max(min(alpha, _F(255 * 0.8)), _F(255 * 0.4)))
        if aircraft.mslWarning > 0 and (_frame["tick"] // 6) & 1:
            alpha = JDiv(alpha * 6, 5)
        if aircraft.enginePower <= _F(0.05):
            alpha = JInt(alpha * 0.5)  # the hud is powered by engine
        color = _Color(alpha, Config.HUD_RGB)
        width = sqD * 5 // 6
        for indicator, name, x, y in ((SPEED, "hud_speed", rc2X - sqD * 6 // 16 + 2, rc2Y),
                                      (ALT, "hud_alt", rc2X + sqD * 6 // 16 + 2, rc2Y),
                                      (AZIMUTH, "hud_azimuth", rc2X, rc2Y - sqD * 6 // 16),
                                      (ATTITUDE, "hud_attitude", rc2X, rc2Y),
                                      (VECTOR, "hud_vector", rc2X, rc2Y),
                                      (WARNING, "hud_warning", rc2X, rc2Y + sqD * 3 // 16)):
            _DrawMoved(indicator.drawHUD, groups[name], x, y, width, color, edge)
    else:
        # MiniHUD
        color = _Color(255, Config.HUD_RGB)
        mini = groups["mini"]
        for indicator in (SPEED, ALT, AZIMUTH, WARNING):
            indicator.drawDashboard(mini, xC, dashY, color)


def _Vp(ix, iy, r, rx, ry):
    """原作 vp (:294-319): 玻璃框四角随视线偏角透视变形. int 乘 / 减 float 的复合赋值逐步截断."""
    cy, cx = math.cos(ry), math.cos(rx)
    x1, x2, x3, x4 = JInt(-r * cy), JInt(r * cy), JInt(-r * cy), JInt(r * cy)
    y1, y2, y3, y4 = JInt(-r * cx), JInt(-r * cx), JInt(r * cx), JInt(r * cx)
    x11 = _F(_F(_F(abs(rx) * _F(math.sin(rx))) * r) / _F(1.8))
    x1, x2, x3, x4 = JInt(_F(x1 - x11)), JInt(_F(x2 + x11)), JInt(_F(x3 + x11)), JInt(_F(x4 - x11))
    y11 = _F(_F(_F(abs(ry) * _F(math.sin(ry))) * r) / _F(1.8))
    y1, y2, y3, y4 = JInt(_F(y1 - y11)), JInt(_F(y2 + y11)), JInt(_F(y3 + y11)), JInt(_F(y4 - y11))
    return ix + x1, iy + y1, ix + x2, iy + y2, ix + x3, iy + y3, ix + x4, iy + y4


def MiniBox(screenWidth, dashY):
    """迷你 HUD (含上方两行警告) 的外接框: (左上角, 尺寸)."""
    return (screenWidth // 2 - 100, dashY - 26), (204, 37)


def _DialScale(screenWidth, screenHeight):
    return max(1, min(screenWidth // 240, screenHeight // 240))


def DialsBox(screenWidth, screenHeight):
    """6 个仪表的外接框: (左上角, 尺寸). 左缘是警告灯, 上缘是方位仪 (缩放最大到 2)."""
    scale = _DialScale(screenWidth, screenHeight)
    left, top = screenWidth - 112 * scale - 28, screenHeight - 120 * scale - 9 * min(scale, 2)
    return (left, top), (screenWidth - scale + 1 - left, screenHeight - scale + 1 - top)


def RenderAircraftDials(groups, screenWidth, screenHeight):
    """原作 renderAircraftDials (C/client/OverlayRenderer.java:232-242): 6 个仪表在屏幕右下."""
    scale = _DialScale(screenWidth, screenHeight)
    w, h = screenWidth, screenHeight
    SPEED.drawDials(groups["dial_speed"], w - 84 * scale, h - 28 * scale, scale)
    ALT.drawDials(groups["dial_alt"], w - 28 * scale, h - 28 * scale, scale, WARNING.cMap["PULL_UP"])
    AZIMUTH.drawDials(groups["dial_azimuth"], w - 56 * scale, h - 120 * scale, scale)
    ATTITUDE.drawDials(groups["dial_attitude"], w - 84 * scale, h - 84 * scale, scale)
    VECTOR.drawDials(groups["dial_vector"], w - 28 * scale, h - (56 * scale + 28 * min(2, scale)), scale)
    WARNING.drawDials(groups["dial_warning"], w - (112 * scale + 14), h - 88 * scale, scale)
