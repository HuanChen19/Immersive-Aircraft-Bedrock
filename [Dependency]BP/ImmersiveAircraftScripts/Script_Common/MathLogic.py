# -*- coding: utf-8 -*-
"""双端共用的数学工具 (不依赖引擎).

向量统一用 (x, y, z) 元组, 3x3 矩阵用三行元组, 刚体变换用 (矩阵, 平移) 二元组 (等价原作 Matrix4f 的平移 + 旋转),
四元数用 (x, y, z, w). 角度参数除 FromXYZ 外都是角度制, 与原作调用处一致.
QuModLibs 的 Vec3 是原地修改的链式设计, 照搬原作不可变 Vec3 语义容易出错, 所以不复用.
"""
import math

# ---------- 标量 (原版 Mth) ----------


def Clamp(value, low, high):
    """Mth.clamp: 先比下限再比上限."""
    return low if value < low else min(value, high)


def Lerp(delta, start, end):
    """Mth.lerp."""
    return start + delta * (end - start)


def WrapDegrees(degrees):
    """Mth.wrapDegrees: 规范到 [-180, 180). Java 的 % 保留被除数符号, 所以用 fmod; 无穷大同 Java 得 NaN."""
    if math.isinf(degrees):
        return float("nan")
    value = math.fmod(degrees, 360.0)
    if value >= 180.0:
        value -= 360.0
    if value < -180.0:
        value += 360.0
    return value


def Float32(x):
    """Java (float) 转换: 舍入到单精度 (就近, 恰好一半取偶). 只用于结果落在比较边界上的地方; 不处理溢出与非正规数."""
    if x == 0.0 or x - x != 0.0:  # 无穷大与 NaN 减自己得 NaN
        return x
    mantissa, exponent = math.frexp(x)
    scaled = mantissa * 16777216.0
    rounded = math.floor(scaled + 0.5)
    if rounded - scaled == 0.5 and rounded % 2:
        rounded -= 1.0
    return math.ldexp(rounded, exponent - 24)


def CosNoise(time, layers=5):
    """Utils.cosNoise: sum(cos(time * 1.3^k)), k = 0..layers-1."""
    value = 0.0
    for _ in range(layers):
        value += math.cos(time)
        time *= 1.3
    return value


# ---------- 向量 ----------


def Add(a, b):
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def Sub(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def Scale(v, s):
    return v[0] * s, v[1] * s, v[2] * s


def Mul(a, b):
    """逐分量相乘 (Vec3.multiply)."""
    return a[0] * b[0], a[1] * b[1], a[2] * b[2]


def Dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def Cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def LengthSqr(v):
    return v[0] * v[0] + v[1] * v[1] + v[2] * v[2]


def Length(v):
    return math.sqrt(LengthSqr(v))


def IsFinite(x):
    """是否为有限实数 (不含 bool), 校验网络传来的数值用."""
    return isinstance(x, (int, long, float)) and not isinstance(x, bool) and not math.isinf(x) and not math.isnan(x)


def IsVec3(v):
    """是否为 3 个有限实数."""
    return isinstance(v, (tuple, list)) and len(v) == 3 and all(IsFinite(x) for x in v)


def Normalize(v):
    """Vec3.normalize: 长度过小时返回零向量 (JOML 的 normalize 会得 NaN, 原作调用处都不会传零向量)."""
    # shortcut: 1.21.1 原版阈值未对照反编译源码 (1e-4 或 1e-5), 只影响长度小于 1e-4 的向量, 物理移植 (P09) 时核实
    length = Length(v)
    return (0.0, 0.0, 0.0) if length < 1.0E-5 else (v[0] / length, v[1] / length, v[2] / length)


def Lerp3(a, b, delta):
    """Vec3.lerp."""
    return Lerp(delta, a[0], b[0]), Lerp(delta, a[1], b[1]), Lerp(delta, a[2], b[2])


# ---------- 3x3 矩阵与刚体变换 ----------


def RotX(degrees):
    """Axis.XP.rotationDegrees: 绕 +X 右手旋转."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return (1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c)


def RotY(degrees):
    """Axis.YP.rotationDegrees: 绕 +Y 右手旋转."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return (c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c)


def RotZ(degrees):
    """Axis.ZP.rotationDegrees: 绕 +Z 右手旋转."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return (c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)


def MatMul(a, b):
    """矩阵乘 a * b (JOML 的 m.rotate(r) 即 m * r)."""
    cols = list(zip(*b))
    return tuple(tuple(Dot(row, col) for col in cols) for row in a)


def MatTransform(m, v):
    """m * v."""
    return Dot(m[0], v), Dot(m[1], v), Dot(m[2], v)


def Transpose(m):
    """转置; 旋转矩阵的逆 (原作 Matrix3f.invert 只用于旋转矩阵)."""
    return tuple(zip(*m))


def AffineMul(a, b):
    """刚体变换复合 a * b (先 b 后 a)."""
    return MatMul(a[0], b[0]), Add(MatTransform(a[0], b[1]), a[1])


def AffineTransform(t, p):
    """变换一个点 (Matrix4f.transform(x, y, z, 1))."""
    return Add(MatTransform(t[0], p), t[1])


# ---------- 四元数 ----------


def FromXYZ(pitch, yaw, roll):
    """Utils.fromXYZ: JOML Quaternionf.rotationZYX(roll, yaw, pitch), 即 Rz * Ry * Rx. 参数为弧度.

    :return: (x, y, z, w)
    """
    sx, cx = math.sin(pitch * 0.5), math.cos(pitch * 0.5)
    sy, cy = math.sin(yaw * 0.5), math.cos(yaw * 0.5)
    sz, cz = math.sin(roll * 0.5), math.cos(roll * 0.5)
    cycz, sysz, sycz, cysz = cy * cz, sy * sz, sy * cz, cy * sz
    return sx * cycz - cx * sysz, cx * sycz + sx * cysz, cx * cysz - sx * sycz, cx * cycz + sx * sysz


def QuatToMatrix(q):
    """四元数转 3x3 旋转矩阵 (同 JOML Quaternionf.transform 的系数, 含归一化)."""
    x, y, z, w = q
    xx, yy, zz, ww = x * x, y * y, z * z, w * w
    xy, xz, yz, xw, yw, zw = x * y, x * z, y * z, x * w, y * w, z * w
    k = 1.0 / (xx + yy + zz + ww)
    return (((xx - yy - zz + ww) * k, 2 * (xy - zw) * k, 2 * (xz + yw) * k),
            (2 * (xy + zw) * k, (yy - xx - zz + ww) * k, 2 * (yz - xw) * k),
            (2 * (xz - yw) * k, 2 * (yz + xw) * k, (zz - xx - yy + ww) * k))


def QuatTransform(q, v):
    """Quaternionf.transform(v)."""
    return MatTransform(QuatToMatrix(q), v)


# ---------- 插值 ----------


class InterpolatedFloat(object):
    """原作 C/util/InterpolatedFloat.java: 原值插值 get 与指数平滑 getSmooth."""

    def __init__(self, steps=5.0):
        self.steps = 1.0 / steps
        self.value = 0.0
        self.last = 0.0
        self.valueSmooth = 0.0
        self.lastSmooth = 0.0

    def Update(self, n):
        self.last = self.value
        self.value = n
        self.lastSmooth = self.valueSmooth
        self.Decay(n, self.steps)

    def Decay(self, towards, decay):
        self.valueSmooth = self.valueSmooth * (1.0 - decay) + towards * decay

    def SetSteps(self, steps):
        self.steps = 1.0 / steps

    def Reset(self, value):
        self.value = self.last = self.valueSmooth = self.lastSmooth = value

    def Get(self, tickDelta):
        return self.last + tickDelta * (self.value - self.last)

    def GetSmooth(self, tickDelta=None):
        """不传 tickDelta 时返回当前平滑值 (原作无参 getSmooth)."""
        if tickDelta is None:
            return self.valueSmooth
        return self.lastSmooth + tickDelta * (self.valueSmooth - self.lastSmooth)

    def GetDiff(self):
        return self.value - self.last
