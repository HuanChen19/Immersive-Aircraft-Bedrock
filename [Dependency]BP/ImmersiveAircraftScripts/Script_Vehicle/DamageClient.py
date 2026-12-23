# -*- coding: utf-8 -*-
"""载具损坏表现客户端 (原作 VehicleEntity 的客户端伤害部分): 损坏与水下粒子 (tickDamageParticles), 修理粒子, 受击摇晃的衰减.

没有自己的计时器: EngineClient 的 20 Hz 载具计时器在速度采样之后调用 Tick, 状态字段放在它的每载具状态里 (NewState).
生命值 VehicleHealth, 水下 underWater 与摇晃起点 (hurtTime 10 / 0, hurtDir, damage) 由 DamageServer 经 VehicleServer.Sync 同步.
"""
import random

from ..QuModLibs.Client import *
from .. import clientUtil
from ..Script_Common import FxClient
from . import DamageLogic, PhysicsLogic, VehicleClient


def NewState():
    """每载具的客户端状态字段: drowning 水下冒泡计数 (只增不减, 到 200 停); hurtTime / damage 本端衰减中的受击摇晃
    (供 P22 渲染); lastHit 上次看到的 (hurtDir, damage), 变了即新的一次受击."""
    return {"drowning": 0, "hurtTime": 0, "damage": 0.0, "lastHit": None}


def Tick(entityId, engine, pos):
    """原作 tick 的受击摇晃衰减与 tickDamageParticles (C/entity/VehicleEntity.java:663-692) 的客户端部分:
    random > 生命值时在随机一个碰撞盒内冒烟 (生命 < 0.5 再加小火焰), 速度为速度向量; 水下时每个碰撞盒冒一个气泡,
    整个载具生命周期累计 200 tick 后不再冒. 只在 32 格内生成.

    :param engine: EngineClient 的每载具状态 (含 NewState 的字段与速度采样)
    :param pos: 载具脚底位置
    """
    _TickWobble(entityId, engine)
    health = VehicleClient.Get(entityId, "VehicleHealth", 1.0)
    damaged = random.random() > health
    drowning = VehicleClient.Get(entityId, "underWater", False) and engine["drowning"] < 200
    if drowning:
        engine["drowning"] += 1
    if not (damaged or drowning) or not FxClient.InParticleRange(pos):
        return
    shapes = DamageLogic.Shapes(engine["vehicleId"], pos, compFactory.CreateRot(entityId).GetRot()[1],
                                VehicleClient.Get(entityId, "xRot", 0.0), VehicleClient.Get(entityId, "roll", 0.0))
    if damaged:
        point = DamageLogic.ShapePoint(random.choice(shapes), random.random)
        speed = PhysicsLogic.SpeedVector(engine)
        FxClient.PlayParticle("smoke", point, speed)
        if health < 0.5:
            FxClient.PlayParticle("small_flame", point, speed)
    if drowning:
        for shape in shapes:
            FxClient.PlayParticle("bubble", DamageLogic.ShapePoint(shape, random.random))


def _TickWobble(entityId, engine):
    """受击时服务端只发摇晃起点, 这里按原作 tick 自己衰减 (DamageLogic.TickWobble)."""
    hit = (VehicleClient.Get(entityId, "hurtDir", 1), VehicleClient.Get(entityId, "damage", 0.0))
    if VehicleClient.Get(entityId, "hurtTime", 0) > 0 and hit != engine["lastHit"]:
        engine["hurtTime"], engine["damage"] = 10, hit[1]
    engine["lastHit"] = hit
    DamageLogic.TickWobble(engine)


@AllowCall
def OnRepair(entityId):
    """DamageServer.Repair: 修理成功后只通知修理的玩家 (原作修理粒子在交互的客户端生成): 每个附加碰撞盒 (不含主碰撞箱)
    5 个堆肥粒子, 速度 (0, 随机, 0)."""
    vehicleId = clientUtil.VehicleId(entityId) if isinstance(entityId, basestring) else None
    if vehicleId is None:
        return
    pos = compFactory.CreatePos(entityId).GetFootPos()
    shapes = DamageLogic.Shapes(vehicleId, pos, compFactory.CreateRot(entityId).GetRot()[1],
                                VehicleClient.Get(entityId, "xRot", 0.0), VehicleClient.Get(entityId, "roll", 0.0), False)
    for shape in shapes:
        for _ in range(5):
            FxClient.PlayParticle("composter", DamageLogic.ShapePoint(shape, random.random), (0.0, random.random(), 0.0))
