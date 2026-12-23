# -*- coding: utf-8 -*-
"""尾迹客户端 (原作 AircraftEntity 记录尾迹 + TrailRenderer 绘制), 只在客户端跑.

没有自己的计时器: EngineClient 的 20 Hz 载具计时器对有尾迹的载具每 tick 调 Tick (原作在 AircraftEntity.tick 的 super.tick()
之前记录, 这里同样在螺旋桨转角更新之前). 每条尾迹只留上一 tick 的端点, 两条记录之间发 1 个粒子面片 (TrailLogic.Record):
粒子寿命 = 尾迹 length tick, 出生时透明度 = 强度, 随年龄线性降到 0, 即原作沿带从最新到最旧的透明度渐变 (Prompt.md 0.5 例外第 1 条,
每段取较新端点的值). enableTrails 关闭或载具距相机不小于 renderDistance 时不记录并清空记录, 恢复后第一 tick 只记录.
"""
from ..QuModLibs.Client import *
from ..Config import Aircraft as Config
from ..Script_Common import FxClient, MathLogic
from ..Script_Settings import SettingsClient
from ..Script_Vehicle import PhysicsLogic, VehicleClient
from . import TrailLogic

_cameraComp = compFactory.CreateCamera(levelId)


def NewState():
    """每载具的客户端状态字段: trailRecords 每条尾迹上一 tick 的 (p0, p1), None 表示记录中断 (刚出现, 关闭, 出范围);
    trailPose 上一次记录时的 (位置, 偏航, 俯仰, 翻滚)."""
    return {"trailRecords": None, "trailPose": None}


def NeedsTick(entityId, engine, pos):
    """这一 tick 要不要调 Tick; 载具变换与速度不便宜, 调用方先问再算. 关着 enableTrails 或载具距相机不小于 renderDistance 时
    不记录并清空记录. 位置与姿态都没变时也不用: 两条记录的中点重合不发面片 (螺旋桨只让端点绕中点转), 上一条记录照样能接着用."""
    camera = _cameraComp.GetPosition()
    distance = SettingsClient.Get("renderDistance")
    pose = None
    if SettingsClient.Get("enableTrails") and \
            not (camera and MathLogic.LengthSqr(MathLogic.Sub(pos, camera)) >= distance * distance):
        pose = (pos, compFactory.CreateRot(entityId).GetRot()[1], VehicleClient.Get(entityId, "xRot", 0.0),
                VehicleClient.Get(entityId, "roll", 0.0))
    else:
        engine["trailRecords"] = None
    changed = pose != engine["trailPose"]
    engine["trailPose"] = pose
    return changed and pose is not None


def Tick(entityId, engine, transform, velocity):
    """原作 AircraftEntity.tick 的尾迹记录 (C/entity/AircraftEntity.java:86-94) 与 TrailRenderer 的绘制; NeedsTick 为真时才调.

    :param engine: EngineClient 的每载具状态 (含 NewState 的字段与 engineRotation)
    :param transform: 载具变换 (EngineClient._Transform)
    :param velocity: 载具速度 (EngineClient._Velocity, 格 / tick)
    """
    vehicleId = engine["vehicleId"]
    if engine["trailRecords"] is None:
        engine["trailRecords"] = [None] * len(Config.AIRCRAFT[vehicleId]["trails"])
    segments = TrailLogic.Record(engine["trailRecords"], vehicleId, transform, engine["engineRotation"].GetSmooth(), velocity,
                                 VehicleClient.Get(entityId, "pressingInterpolatedX", 0.0), engine["enginePower"].GetSmooth(),
                                 PhysicsLogic.SpeedVector(engine), _cameraComp.GetForward())
    for (center, axis, halfLength, halfWidth), strength, trail in segments:
        FxClient.EmitParticle("trail", center, (
            ("variable.dx", axis[0]), ("variable.dy", axis[1]), ("variable.dz", axis[2]),
            ("variable.half_length", halfLength), ("variable.half_width", halfWidth),
            ("variable.gray", trail["gray"]), ("variable.alpha", strength), ("variable.life", trail["length"] / 20.0)))
