# -*- coding: utf-8 -*-
"""鼠标转向的纯逻辑 (原作 C/client/MouseFlight.java, 不依赖引擎): 转向输出 (服务端物理用), 自由视角, 相机下压角, 机头指示的屏幕投影.

角度都是角度制, 俯仰正值低头, 偏航同原版 (0 朝南, 增大向右转).
"""
import math

from ..Script_Common import MathLogic
from ..Script_Vehicle import VehicleLogic
from ..Script_Weapon import WeaponLogic

# 准星所在高度 (屏幕高的比例, 从上往下)
CROSSHAIR_HEIGHT = 0.33
STEERING_ANGLE = 20.0
LOOK_AHEAD_TICKS = 8.0
# 机头指示离屏幕边不到这么多 GUI 像素时不画
NOSE_MARGIN = 8.0


def SteeringInput(error, speed, pressing):
    """原作 steeringInput: (角度误差 - 输入平滑值 * 每 tick 转速 * 8) / 20, 夹到 [-1, 1] (按 8 tick 后的误差转向).

    :param error: 还要转的角度
    :param speed: 该轴的转速属性 (yawSpeed / pitchSpeed, 含升级)
    :param pressing: 该轴输入插值的平滑值 (pressingInterpolatedX / Z)
    """
    return MathLogic.Clamp((error - pressing * speed * LOOK_AHEAD_TICKS) / STEERING_ANGLE, -1.0, 1.0)


def YawInput(targetYaw, vehicleYaw, speed, pressingX):
    """原作 yawInput 的转向分支: 左右输入 x (正为向左, 物理里偏航减 yawSpeed * x)."""
    return SteeringInput(-MathLogic.WrapDegrees(targetYaw - vehicleYaw), speed, pressingX)


def PitchInput(targetPitch, vehiclePitch, speed, pressingZ):
    """原作 pitchInput 的转向分支: 推拉输入 z (正为推杆低头, 物理里俯仰加 pitchSpeed * z)."""
    return SteeringInput(targetPitch - vehiclePitch, speed, pressingZ)


def Steer(body):
    """原作 tickPilot 里的 yawInput / pitchInput, 挪到服务端用载具自己的姿态算 (驾驶员客户端只上报视线目标):
    上报的手动输入非 0 的轴不改; 俯仰只对飞机且不着地.

    :param body: PhysicsLogic.Body; 读状态的 manualInput, steerTarget (见 VehicleServer.NewState)
    :return: 驾驶输入 (x, y, z)
    """
    s = body.state
    x, y, z = s["manualInput"]
    targetYaw, targetPitch = s["steerTarget"]
    if x == 0 and targetYaw is not None:
        x = YawInput(targetYaw, s["yRot"], body.Stat("yawSpeed"), s["pressingInterpolatedX"].GetSmooth())
    if z == 0 and targetPitch is not None and VehicleLogic.IsAirplane(body.vehicleId) and not s["onGround"]:
        z = PitchInput(targetPitch, s["xRot"], body.Stat("pitchSpeed"), s["pressingInterpolatedZ"].GetSmooth())
    return x, y, z


def TickTarget(target, freeLooking, looking, own):
    """原作 MouseFlight.tick 的自由视角部分 (开着鼠标转向且没打开界面时每 tick 一次): 没按自由视角键时目标跟着玩家朝向,
    按着时冻结, 松开的那一 tick 把视角设回目标.

    :param target: 目标方向 (偏航, 俯仰); 刚开启时为 None, 这时按着自由视角键也取玩家朝向
    :param freeLooking: 上一 tick 是否按着自由视角键
    :param looking: 这一 tick 是否按着
    :param own: 玩家自己的朝向 (偏航, 俯仰)
    :return: (新目标, 要把视角设回的方向或 None)
    """
    if freeLooking and not looking:
        # 原作 setView 后再取玩家朝向, 即目标本身; 不重读朝向, 免得 SetRot 还没生效
        return target, target
    if target is None or not looking:
        return own, None
    return target, None


def CameraPitchOffset(fov):
    """原作 getCameraPitchOffset: 相机比玩家视线多低的头, 使视线方向落在屏高 CROSSHAIR_HEIGHT 处.

    :param fov: 渲染实际用的竖直视野 (度)
    """
    return math.degrees(math.atan((1.0 - 2.0 * CROSSHAIR_HEIGHT) * math.tan(math.radians(fov) * 0.5)))


def NoseScreenPos(camera, nose, width, height, fov):
    """原作 drawDirection: 方向 nose 在屏幕上的位置 (GUI 像素, 左上为原点); 在相机背后或离屏幕边不到 NOSE_MARGIN 时为 None.

    :param camera: 相机朝向 (俯仰, 偏航), 不带翻滚
    :param nose: 机头方向 (俯仰, 偏航)
    :param fov: 竖直视野 (度)
    """
    pitch, yaw = camera
    vector = WeaponLogic.ScreenToGlobal(*nose)
    depth = MathLogic.Dot(vector, WeaponLogic.ScreenToGlobal(pitch, yaw))
    if depth <= 0:
        return None
    focal = height / (2.0 * math.tan(math.radians(fov) * 0.5))
    x = width * 0.5 - MathLogic.Dot(vector, WeaponLogic.ScreenToGlobal(0.0, yaw - 90.0)) * focal / depth
    y = height * 0.5 - MathLogic.Dot(vector, WeaponLogic.ScreenToGlobal(pitch - 90.0, yaw)) * focal / depth
    if x < NOSE_MARGIN or y < NOSE_MARGIN or x >= width - NOSE_MARGIN or y >= height - NOSE_MARGIN:
        return None
    return x, y
