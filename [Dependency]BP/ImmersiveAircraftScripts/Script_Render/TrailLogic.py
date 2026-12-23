# -*- coding: utf-8 -*-
"""尾迹纯逻辑 (双端共用, 不依赖引擎): 原作 AircraftEntity.recordTrail / getBaseTrailWidth 与 TrailRenderer 的几何.

原作每 tick 把每条尾迹的两个端点存进环形缓冲, 每帧把相邻两条记录连成四边形带. 基岩版没有条带接口, 改成每 tick 在上一条与
这一条记录之间发 1 个绕长轴转向相机的粒子面片 (RP/particles/immersive_aircraft/trail.json, 由 TrailClient 发射).
"""
import math

from ..Config import Aircraft
from ..Script_Common import MathLogic

_AIRSHIPS = ("airship", "cargo_airship", "warship")
# 两条记录的中点距离小于它时不发面片 (载具不动)
_MIN_LENGTH = 1.0E-3


def Endpoints(transform, trail, engineRotation):
    """原作 recordTrail 的两个端点 (C/entity/AircraftEntity.java:48-60): 载具变换 -> 平移 (x, y, z) -> rotate != 0 时
    绕 Z 转 engineRotation * rotate 度 -> 局部 X = -size / +size.

    :param transform: 载具变换 (VehicleLogic.VehicleTransform)
    :param trail: Config/Aircraft.py 的 trails 项
    :param float engineRotation: 螺旋桨转角的平滑值 (原作 engineRotation.getSmooth())
    :return: (p0, p1) 世界坐标
    """
    offset = (trail["size"], 0.0, 0.0)
    if trail["rotate"] != 0.0:
        offset = MathLogic.MatTransform(MathLogic.RotZ(engineRotation * trail["rotate"]), offset)
    center = (trail["x"], trail["y"], trail["z"])
    return (MathLogic.AffineTransform(transform, MathLogic.Sub(center, offset)),
            MathLogic.AffineTransform(transform, MathLogic.Add(center, offset)))


def Strength(vehicleId, trail, velocity, pressingX, power, speedVector):
    """原作 clamp(getBaseTrailWidth, 0, 1): 双翼机 sqrt(|v|) * (0.5 - pressingInterpolatedX * x * 0.025) - 0.25
    (C/entity/BiplaneEntity.java:16-18); 飞艇, 货运飞船, 战斗飞艇 |v| - 0.05 (C/entity/AirshipEntity.java:62-64);
    竹制浮筒飞机 功率平滑值 x |速度向量| (C/entity/BambooHopperEntity.java:116-118); 其余 1 (基类, 固定旋翼机与四轴没有尾迹).

    :param velocity: 载具速度 (原作 getDeltaMovement, 格 / tick)
    :param float pressingX: 左右输入的平滑值 (原作 pressingInterpolatedX.getSmooth())
    :param float power: 功率平滑值 (原作 enginePower.getSmooth(), 不乘燃料利用率)
    :param speedVector: 速度向量 (原作 getSpeedVector, PhysicsLogic.SpeedVector)
    """
    if vehicleId == "biplane":
        width = math.sqrt(MathLogic.Length(velocity)) * (0.5 - pressingX * trail["x"] * 0.025) - 0.25
    elif vehicleId in _AIRSHIPS:
        width = MathLogic.Length(velocity) - 0.05
    elif vehicleId == "bamboo_hopper":
        width = power * MathLogic.Length(speedVector)
    else:
        width = 1.0
    return MathLogic.Clamp(width, 0.0, 1.0)


def Segment(last, record, forward):
    """上一条与这一条记录之间的面片. 中心 = 两条记录中点的中点, 长轴沿 上一中点 -> 这一中点, 长度 = 两中点距离.

    粒子面片 (lookat_direction) 含长轴并转向相机, 原作扭转的带 (端点随螺旋桨转) 在屏幕上的宽度 = 端点连线在
    "长轴 x 视线" 方向上的投影, 所以半宽 = |(p1 - p0) . 该方向| / 2 (按发射时的视线, 正交投影近似); 视线与长轴平行时取满宽.

    :param last: 上一 tick 的 (p0, p1)
    :param record: 这一 tick 的 (p0, p1)
    :param forward: 相机前向 (单位向量), 没有时为 None (取满宽)
    :return: (中心, 长轴单位向量, 半长, 半宽); 两中点几乎重合时为 None
    """
    lastMid = MathLogic.Scale(MathLogic.Add(last[0], last[1]), 0.5)
    mid = MathLogic.Scale(MathLogic.Add(record[0], record[1]), 0.5)
    axis = MathLogic.Sub(mid, lastMid)
    length = MathLogic.Length(axis)
    if length < _MIN_LENGTH:
        return None
    axis = MathLogic.Scale(axis, 1.0 / length)
    span = MathLogic.Sub(record[1], record[0])
    side = MathLogic.Cross(axis, forward) if forward else (0.0, 0.0, 0.0)
    sideLength = MathLogic.Length(side)
    if sideLength > 1.0E-3:
        halfWidth = abs(MathLogic.Dot(span, side)) / sideLength * 0.5
    else:
        halfWidth = MathLogic.Length(span) * 0.5
    return MathLogic.Scale(MathLogic.Add(lastMid, mid), 0.5), axis, length * 0.5, halfWidth


def Record(records, vehicleId, transform, engineRotation, velocity, pressingX, power, speedVector, forward):
    """一 tick 的尾迹记录 (原作 AircraftEntity.tick 的 Trails 段): 对每条尾迹算端点与强度, 原地写进 records (下标同 trails).

    上一条记录存在且强度 > 0 时产出一个面片; records 里为 None (载具刚出现, 记录中断后) 的这一 tick 只记录, 免得拉出横跨的长面片.
    强度 <= 0 时不发 (原作这一段全透明; 连续 length 个 <= 0 时整条不画也随之成立). 参数含义见 Endpoints, Strength, Segment.

    :param list records: 每条尾迹上一 tick 的 (p0, p1) 或 None
    :return: [(Segment 的结果, 强度, trails 项)]
    """
    segments = []
    for i, trail in enumerate(Aircraft.AIRCRAFT[vehicleId]["trails"]):
        record = Endpoints(transform, trail, engineRotation)
        strength = Strength(vehicleId, trail, velocity, pressingX, power, speedVector)
        if records[i] is not None and strength > 0.0:
            segment = Segment(records[i], record, forward)
            if segment:
                segments.append((segment, strength, trail))
        records[i] = record
    return segments
