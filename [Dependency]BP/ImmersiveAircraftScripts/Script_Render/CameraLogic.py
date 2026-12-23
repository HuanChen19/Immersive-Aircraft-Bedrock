# -*- coding: utf-8 -*-
"""相机的纯逻辑 (不依赖引擎): 第三人称距离, 第一人称视点, 视角记忆, 偏航跟转的逐帧摊分.

视角编号同网易 GetPerspective: 0 第一人称, 1 第三人称背面, 2 第三人称正面.
"""
from ..Config import Camera as Config
from ..Script_Common import MathLogic
from ..Script_Vehicle import VehicleLogic

FIRST_PERSON = 0
THIRD_PERSON = 1
# 载具的俯仰翻滚与偏航每 tick 变一次
TICK = 0.05


def Zoom(vehicleId, power):
    """getZoom: 第三人称额外后移的格数; power 为功率平滑值 (只有战斗飞艇用)."""
    return Config.ZOOM.get(vehicleId, 0.0) + Config.ZOOM_POWER.get(vehicleId, 0.0) * power


def EyeOffset(yaw, pitch, roll):
    """CameraMixin.setup 的第一人称位置偏移: 眼高向量随载具的偏航俯仰翻滚转, 视点跟着座舱走 (左倾时移向左侧); 世界坐标.
    7 种载具都没有座位相机偏移 (cameraOffsetX/Y/Z), 不处理."""
    eye = (0.0, Config.EYE_HEIGHT, 0.0)
    return MathLogic.Sub(MathLogic.MatTransform(VehicleLogic.NormalTransform(yaw, pitch, roll), eye), eye)


def SwapPerspective(lastPerspective, current, thirdPersonByDefault):
    """ClientMain 的 separateCamera 分支, 在步行与乘坐之间切换的那一 tick: 切到另一种状态记下的视角 (第一次上车时还没有,
    按 useThirdPersonByDefault 取第三人称或第一人称), 并记下切换前的视角, 留给下次切回.

    :return: (要切换到的视角, 新的记录)
    """
    if lastPerspective is None:
        lastPerspective = THIRD_PERSON if thirdPersonByDefault else FIRST_PERSON
    return lastPerspective, current


def SpreadYaw(pending, rate, delta, dt):
    """把每 tick 一次的载具偏航增量摊到之后 TICK 秒内的各帧 (近似原作 getViewYRot 的帧插值).

    :param pending: 还没摊完的增量 (度)
    :param rate: 当前摊分速度 (度 / 秒)
    :param delta: 这一帧新看到的载具偏航增量 (已回绕到 [-180, 180))
    :param dt: 距上一帧的秒数
    :return: (这一帧要加给玩家的偏航, 剩余增量, 摊分速度); 各帧之和正好等于全部增量
    """
    if delta:
        pending += delta
        rate = pending / TICK
    step = rate * dt
    if abs(step) >= abs(pending):
        step = pending
    return step, pending - step, rate
