# -*- coding: utf-8 -*-
"""输入判定 (双端共用, 不依赖引擎): 驾驶输入, 输入校验, 按键提示显隐."""
from ..Script_Common import MathLogic


def PilotInput(strength, airplane):
    """原作 tickPilot 的驾驶输入 (C/entity/VehicleEntity.java:719-726, 鼠标转向见 P26).

    :param strength: 函数, 逻辑键 -> 强度 0..1
    :param airplane: 是否飞机 (useAirplaneControls: 油门与推拉杆, 否则上下与前后)
    :return: (x, y, z) = (左 - 右, 上 - 下, 前 - 后)
    """
    up, down, forward, backward = ("throttleUp", "throttleDown", "push", "pull") if airplane \
        else ("up", "down", "forward", "backward")
    return (strength("left") - strength("right"), strength(up) - strength(down), strength(forward) - strength(backward))


def CleanInput(values):
    """原作 receivePilotInput 的数值校验: 前 5 个都是有限实数才收, x / y / z 夹到 [-1, 1].

    :param values: (x, y, z, 油门, 刹车, 目标偏航, 目标俯仰); 油门为手柄模拟油门 0..1, 负数表示键盘增量油门 (原作 AircraftInput.throttle
        返回 -1); 目标为鼠标转向的视线方向 (P26, MouseFlightLogic.Steer), 不控制该轴时为 None
    :return: ((x, y, z), 油门, 刹车, (目标偏航, 目标俯仰)) 或 None; 目标不是有限实数的按 None, 偏航规范到 [-180, 180), 俯仰夹到 [-90, 90]
    """
    if len(values) != 7 or not all(MathLogic.IsFinite(v) for v in values[:5]):
        return None
    x, y, z, throttle, brake = [MathLogic.Clamp(float(v), -1.0, 1.0) for v in values[:5]]
    yaw, pitch = values[5:]
    target = (MathLogic.WrapDegrees(float(yaw)) if MathLogic.IsFinite(yaw) else None,
              MathLogic.Clamp(float(pitch), -90.0, 90.0) if MathLogic.IsFinite(pitch) else None)
    return (x, y, z), (throttle if throttle >= 0 else -1.0), max(0.0, brake), target


def GuideVisible(key, pilot, airplane, canBoost, operatesWeapon):
    """原作 AircraftGuide.label 是否显示该键的提示 (触屏按钮显隐同此规则).

    :param key: 逻辑键 (原作 KeyBindings 的字段名)
    :param operatesWeapon: 主手为空且本地玩家操作着该载具的武器
    """
    if key == "use":
        return operatesWeapon
    if key != "dismount" and not pilot:
        return False
    if key in ("push", "pull", "throttleUp", "throttleDown"):
        return airplane
    if key in ("forward", "backward", "up", "down"):
        return not airplane
    return key != "boost" or canBoost
