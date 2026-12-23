# -*- coding: utf-8 -*-
"""载具伤害的纯公式 (双端共用, 不依赖引擎): 原作 VehicleEntity 的 hurt, applyDamage, repair, move 里的碰撞伤害,
CollisionMessage 的坠毁伤害, tickDamageParticles 与附加碰撞盒 (getShapes). 调用方见 DamageServer / DamageClient."""
import math

from ..Config import Aircraft
from ..Script_Common import MathLogic
from . import VehicleLogic


def CanExplodeOnCrash(vehicleId):
    """原作构造参数 canExplodeOnCrash: 固定旋翼机为 false, 其余载具为 true."""
    return vehicleId != "gyrodyne"


def FireMultiplier(fireResistance):
    """hurt 里火焰类伤害的乘数 1 - clamp(fireResistance, 0, 1)."""
    return 1.0 - MathLogic.Clamp(fireResistance, 0.0, 1.0)


def PlayerMinimum(amount):
    """无乘客的载具被玩家直接攻击时伤害至少 5 (原作只在 amount > 0 时生效)."""
    return max(5.0, amount) if amount > 0 else amount


def Wobble(state, amount):
    """hurt 的受击摇晃: 方向取反, hurtTime = 10, damage += sqrt(amount) * 5 / (1 + damage * 0.05) (amount 不小于 0)."""
    state["hurtDir"] = -state["hurtDir"]
    state["hurtTime"] = 10
    state["damage"] += math.sqrt(amount) * 5.0 / (1.0 + state["damage"] * 0.05)


def TickWobble(state):
    """tick 里的摇晃衰减: hurtTime 与 damage 大于 0 时各减 1 (damage 可减到负数, 同原作)."""
    if state["hurtTime"] > 0:
        state["hurtTime"] -= 1
    if state["damage"] > 0:
        state["damage"] -= 1.0


def HealthLoss(amount, durability, damagePerHealthPoint):
    """hurt 传给 applyDamage 的生命扣减; damagePerHealthPoint 可配成 0, 这时同 Java 浮点除法为无穷大 (一击即毁)."""
    if durability == 0 or damagePerHealthPoint == 0:
        return float("inf")
    return amount / float(durability) / damagePerHealthPoint


def Collision(movement, prediction, pos, verticalCollision, gravity, hurtTime):
    """move 里驾驶员客户端上报的碰撞量 (C/entity/VehicleEntity.java:961-980), 调用方先判断有水平或竖直碰撞.

    :param movement: 写给引擎的位移
    :param prediction: 位移的预测终点
    :param pos: 引擎移动后的实际位置
    :param gravity: 位移时的重力 (原作 getGravity)
    :return: 碰撞量 (乘过 (1 - (hurtTime + 1) / 10)^2); 原作不上报的情况为 0
    """
    error = MathLogic.Length(MathLogic.Sub(prediction, pos))
    if error > MathLogic.Length(movement):
        return 0.0
    collision = error - (abs(gravity) if verticalCollision else 0.0) - 0.05
    repeat = 1.0 - (hurtTime + 1) / 10.0
    if collision <= 0 or repeat <= 0.0001:
        return 0.0
    return collision * repeat * repeat


def CrashDamage(applied, crashDamage, preventKill, playerHealth):
    """CollisionMessage: 载具因碰撞损毁时驾驶员受 applied * crashDamage, preventKillThroughCrash 时最多扣到剩 1 血."""
    damage = applied * crashDamage
    return min(damage, playerHealth - 1.0) if preventKill else damage


def RepairColor(health):
    """修理提示的颜色格式码 (原作 ChatFormatting): < 0.33 红, < 0.66 金, 否则绿."""
    return "§c" if health < 0.33 else "§6" if health < 0.66 else "§a"


def BoxCenters(vehicleId, yaw, pitch, roll):
    """附加碰撞盒的中心相对实体位置的偏移 (原作 getOffsetBoundingBox: transformVectorQuantized(盒的 x, y, z))."""
    transform = VehicleLogic.NormalTransform(yaw, pitch, roll, True)
    return [MathLogic.MatTransform(transform, (box["x"], box["y"], box["z"]))
            for box in Aircraft.AIRCRAFT[vehicleId]["boundingBoxes"]]


def Shapes(vehicleId, pos, yaw, pitch, roll, main=True):
    """原作 getShapes (附加碰撞盒, 再加主碰撞箱) 或 main 为假时的 getAdditionalShapes.

    :return: [(中心, 尺寸 (x, y, z))], 世界坐标; 主碰撞箱不随姿态旋转
    """
    boxes = Aircraft.AIRCRAFT[vehicleId]["boundingBoxes"]
    shapes = [(MathLogic.Add(pos, center), (box["width"], box["height"], box["width"]))
              for box, center in zip(boxes, BoxCenters(vehicleId, yaw, pitch, roll))]
    if main:
        width, height = Aircraft.SIZES[vehicleId]
        shapes.append(((pos[0], pos[1] + height / 2.0, pos[2]), (width, height, width)))
    return shapes


def ShapePoint(shape, rand):
    """粒子取点: 中心 + 尺寸 * (随机 - 0.5) * 1.5, 依次抽 x, y, z 的随机数."""
    center, size = shape
    return tuple(c + s * (rand() - 0.5) * 1.5 for c, s in zip(center, size))


def HitTest(vehicleId, centers):
    """minecraft:custom_hit_test 组件: 主碰撞箱 + 各附加碰撞盒 (pivot 为盒中心相对实体位置的世界轴向偏移)."""
    width, height = Aircraft.SIZES[vehicleId]
    hitboxes = [{"width": width, "height": height, "pivot": [0.0, height / 2.0, 0.0]}]
    for box, center in zip(Aircraft.AIRCRAFT[vehicleId]["boundingBoxes"], centers):
        hitboxes.append({"width": box["width"], "height": box["height"], "pivot": list(center)})
    return {"hitboxes": hitboxes}


def HitboxesMoved(old, new, threshold):
    """附加碰撞盒重写节流: 还没写过, 或任一盒中心相对上次写入的偏移超过 threshold."""
    return old is None or any(MathLogic.LengthSqr(MathLogic.Sub(a, b)) > threshold * threshold for a, b in zip(old, new))
