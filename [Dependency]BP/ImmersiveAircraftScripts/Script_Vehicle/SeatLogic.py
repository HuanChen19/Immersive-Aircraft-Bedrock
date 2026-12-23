# -*- coding: utf-8 -*-
"""座位判定 (双端共用, 不依赖引擎): 座位分配与校正, 乘客位置, 自动上座规则, 战斗飞艇的炮塔与炮手座.

seats 为座位分配 {乘客实体 id: 座位号} (原作 SEAT_ASSIGNMENTS), riders 为当前乘客 id 列表 (按骑乘顺序).
"""
import math

from ..Config import Aircraft, Settings
from ..Script_Common import MathLogic
from . import VehicleLogic

# 原版 Player.DEFAULT_VEHICLE_ATTACHMENT (原版知识); 其他实体取默认值 0
_PLAYER_ATTACHMENT = (0.0, 0.6, 0.0)
# 基岩玩家骑乘时脚底比引擎座位低 0.4, 非玩家脚底等于座位 (P01 实测)
_PLAYER_SEAT_OFFSET = (0.0, 0.4, 0.0)


def PassengerSpace(vehicleId):
    """getPassengerSpace: 座位数 = passengerPositions 的分组数."""
    return len(Aircraft.AIRCRAFT[vehicleId]["passengerPositions"])


def SeatIndex(vehicleId, seats, riderId):
    """getSeatIndex: 乘客的座位号, 未分配或越界为 -1 (调用方保证 riderId 是乘客)."""
    seat = seats.get(riderId, -1)
    return seat if 0 <= seat < PassengerSpace(vehicleId) else -1


def PassengerInSeat(vehicleId, seats, riders, seat):
    """getPassengerInSeat: 坐在该座位的乘客, 没有为 None."""
    for rider in riders:
        if SeatIndex(vehicleId, seats, rider) == seat:
            return rider
    return None


def OccupiedSeats(vehicleId, seats, riders):
    """有乘客的座位按位压成整数 (第 s 位为 s 号座); 同步给客户端判断武器操作者 (客户端拿不到别人的座位)."""
    mask = 0
    for rider in riders:
        seat = SeatIndex(vehicleId, seats, rider)
        if seat >= 0:
            mask |= 1 << seat
    return mask


def SeatRiders(vehicleId, seats, riders):
    """{座位号字符串: 乘客 id}; 同步给客户端找武器操作者, 各客户端按操作者朝向算旋转炮 / 望远镜的转角 (P22)."""
    indexed = [(SeatIndex(vehicleId, seats, rider), rider) for rider in riders]
    return dict((str(seat), rider) for seat, rider in indexed if seat >= 0)


def FindFreeSeat(vehicleId, isPlayer, occupied):
    """findFreeSeat: 玩家从 0 号座起找空座, 非玩家从 1 号座起; 找不到且 0 号座空时回落到 0 号座, 否则 -1."""
    space = PassengerSpace(vehicleId)
    for seat in range(0 if isPlayer else 1, space):
        if seat not in occupied:
            return seat
    return 0 if space > 0 and 0 not in occupied else -1


def AddPassenger(vehicleId, seats, riderId, isPlayer):
    """addPassenger 的分配部分: 已有有效座位不变, 否则在全部已分配座位之外找空座.

    :return: (新 seats, 是否需要校正); 找不到空座时 seats 不变并要求校正
    """
    if SeatIndex(vehicleId, seats, riderId) >= 0:
        return seats, False
    seat = FindFreeSeat(vehicleId, isPlayer, set(seats.values()))
    if seat < 0:
        return seats, True
    seats = dict(seats)
    seats[riderId] = seat
    return seats, False


def Reconcile(vehicleId, seats, riders, isPlayer):
    """reconcilePassengerSeats: 按乘客顺序保留有效且不重复的座位, 其余乘客再找空座; 不在车上的分配丢弃.

    :param isPlayer: 函数, 乘客 id -> 是否玩家
    """
    result = {}
    occupied = set()
    for rider in riders:
        seat = SeatIndex(vehicleId, seats, rider)
        if seat >= 0 and seat not in occupied:
            occupied.add(seat)
            result[rider] = seat
    for rider in riders:
        if rider not in result:
            seat = FindFreeSeat(vehicleId, isPlayer(rider), occupied)
            if seat >= 0:
                occupied.add(seat)
                result[rider] = seat
    return result


def CanAddPassenger(vehicleId, seats, riders, isPlayer):
    """canAddPassenger 的座位部分 (眼睛在水里由调用方判断): 未满员, 且从该类乘客的起始座位 (玩家 0, 非玩家 1) 起有空座."""
    space = PassengerSpace(vehicleId)
    if len(riders) >= space:
        return False
    return any(PassengerInSeat(vehicleId, seats, riders, seat) is None for seat in range(0 if isPlayer else 1, space))


def PassengerPosition(vehicleId, seats, riders, riderId):
    """getPassengerPosition: 取第 (最高占用座位号 + 1) 组的第 座位号 项 (不是按乘客人数); 越界为 None.

    :return: 座位表的一项 {"x", "y", "z", ...} 或 None
    """
    layoutSize = max([SeatIndex(vehicleId, seats, rider) + 1 for rider in riders] + [0])
    seat = SeatIndex(vehicleId, seats, riderId)
    layouts = Aircraft.AIRCRAFT[vehicleId]["passengerPositions"]
    if not 0 < layoutSize <= len(layouts) or not 0 <= seat < len(layouts[layoutSize - 1]):
        return None
    return layouts[layoutSize - 1][seat]


def EngineSeatPosition(local, isPlayer, pitch, roll):
    """positionRider: 座位表局部坐标 -> 引擎座位坐标.

    原作先减去乘客的 getVehicleAttachmentPoint 再做载具变换; 引擎会按载具偏航旋转座位, 所以这里只补俯仰与翻滚.
    """
    if isPlayer:
        local = MathLogic.Sub(local, _PLAYER_ATTACHMENT)
    pos = MathLogic.MatTransform(VehicleLogic.NormalTransform(0.0, pitch, roll), local)
    return MathLogic.Add(pos, _PLAYER_SEAT_OFFSET) if isPlayer else pos


def CanAutoEnter(entityType, canEnter, defaultCanEnter):
    """AutoEnterRules.canAutoEnter: 精确 id 规则优先; 否则任一匹配的 "#标签" 规则禁止即禁止, 有允许即允许; 都不匹配取默认值."""
    if entityType in canEnter:
        return canEnter[entityType]
    matchedAllow = False
    for key, allowed in canEnter.items():
        if key.startswith("#") and entityType in Settings.ENTITY_TAGS.get(key[1:], ()):
            if not allowed:
                return False
            matchedAllow = True
    return matchedAllow or defaultCanEnter


# ---------- 战斗飞艇的内置炮塔 (原作 C/entity/WarshipEntity.java) ----------

# getTurretGunner: 1 号座的乘客是炮手
GUNNER_SEAT = 1


def HasTurret(vehicleId):
    """只有战斗飞艇有内置炮塔与炮手座."""
    return vehicleId == "warship"


def TickTurret(state, gunnerRot):
    """tick 在 super.tick() 之后的炮塔部分 (:156-163): 炮塔偏航目标 clamp(wrap(炮手头部偏航 - 载具偏航), -75, 75),
    俯仰目标 clamp(炮手俯仰, -30, 30), 没有炮手时都为 0; state 的 turretYaw / turretPitch (InterpolatedFloat(5)) 各更新一步.

    :param gunnerRot: 炮手的 (俯仰, 头部偏航), 没有炮手为 None
    """
    yaw = pitch = 0.0
    if gunnerRot is not None:
        yaw = MathLogic.Clamp(MathLogic.WrapDegrees(gunnerRot[1] - state["yRot"]), -75.0, 75.0)
        pitch = MathLogic.Clamp(gunnerRot[0], -30.0, 30.0)
    state["turretYaw"].Update(yaw)
    state["turretPitch"].Update(pitch)


def GunnerPosition(turretYaw, turretPitch):
    """getGunnerPosition (:120-129): 炮手座的局部坐标. (0, 0.5, 2.5) 先绕 (0, 0.5, 2) 按 fromXYZ(0, -炮塔偏航, 0) 转,
    再绕 (0, 0.5, 0.9) 按 fromXYZ(炮塔俯仰, 0, 0) 转. 原作 boneOffset 的返回值被丢弃, 但 JOML 的 sub / transform / add
    都就地修改传入的向量, 两次旋转都生效.

    :param turretYaw: 炮塔偏航的平滑值 (原作 getSmooth(1.0)), 角度
    :param turretPitch: 炮塔俯仰的平滑值, 角度
    """
    position = (0.0, 0.5, 2.5)
    for rotation, origin in (((0.0, -math.radians(turretYaw), 0.0), (0.0, 0.5, 2.0)),
                             ((math.radians(turretPitch), 0.0, 0.0), (0.0, 0.5, 0.9))):
        rotated = MathLogic.QuatTransform(MathLogic.FromXYZ(*rotation), MathLogic.Sub(position, origin))
        position = MathLogic.Add(rotated, origin)
    return position


def ClampPassengerYaw(yaw, vehicleYaw):
    """VehicleEntity.copyEntityData (C/entity/VehicleEntity.java:867-873): 乘客视角偏航与载具偏航之差 (回绕后) 夹到 +-105,
    按夹前后之差修正原值 (原值不回绕). 原作驾驶能用鼠标转向的载具的本地玩家 (不论开没开) 不限位, 只限画出来的头 (骑乘动画)."""
    diff = MathLogic.WrapDegrees(yaw - vehicleYaw)
    return yaw + (MathLogic.Clamp(diff, -105.0, 105.0) - diff)


def ClampGunnerRotation(rot, vehiclePitch, vehicleYaw):
    """copyEntityData 的炮手分支 (:131-148): 炮手偏航与载具偏航之差 (回绕后) 夹到 +-45, 俯仰与载具俯仰之差夹到 +-30,
    按夹前后之差修正原值 (原值不回绕); 没超限时原样返回. 身体朝向随炮塔 (setYBodyRot) 留 P23.

    :param rot: 炮手的 (俯仰, 偏航)
    :return: 限位后的 (俯仰, 偏航)
    """
    pitch, yaw = rot
    pp = MathLogic.WrapDegrees(pitch - vehiclePitch)
    py = MathLogic.WrapDegrees(yaw - vehicleYaw)
    return pitch + (MathLogic.Clamp(pp, -30.0, 30.0) - pp), yaw + (MathLogic.Clamp(py, -45.0, 45.0) - py)
