# -*- coding: utf-8 -*-
"""武器判定 (双端共用, 不依赖引擎): 武器槽与挂点, 操作者, 炮口, 弹药结算, 瞄准换算, 旋转炮的开火节奏, 服务端射速额度,
子弹运动 (原作 C/entity/weapon/*, C/entity/InventoryVehicleEntity.java 的武器部分, 原版 AbstractHurtingProjectile).

武器实例 = (槽位号, 挂点号): 原作每个挂点各一个 Weapon 对象, 槽号与挂点号即 FireMessage 的 slot / index.
挂点变换与载具变换都是 MathLogic 的 (矩阵, 平移) 二元组.
"""
import math

from ..Config import Aircraft, Weapon as Config
from ..Script_Common import MathLogic
from ..Script_Vehicle import SeatLogic, VehicleLogic

# 原作 WeaponMount.EMPTY
_IDENTITY = (((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), (0.0, 0.0, 0.0))
_MOUNT_TYPES = ("ROTATING", "FRONT", "DROP")
# Java 的 1.0f / 20.0f
_COOLDOWN_STEP = MathLogic.Float32(Config.COOLDOWN_STEP)


def MountTransform(desc):
    """PositionDescriptor.matrix(): translate(x, y, z) 再 rotate(fromXYZ(pitch, yaw, roll)); 数据是角度制, 缺省为 0."""
    rotation = MathLogic.QuatToMatrix(MathLogic.FromXYZ(math.radians(desc.get("pitch", 0.0)), math.radians(desc.get("yaw", 0.0)),
                                                        math.radians(desc.get("roll", 0.0))))
    return rotation, (desc.get("x", 0.0), desc.get("y", 0.0), desc.get("z", 0.0))


def _LoadMounts(vehicleId):
    """VehicleData: 每个武器槽先给三种挂点类型各一个空表 (populateWeaponMounts), 再按武器槽顺序填 weaponMounts 的各项."""
    slots = [slot for slot, kind in enumerate(VehicleLogic.SlotTypes(vehicleId)) if kind == "weapon"]
    mounts = dict((slot, dict((kind, []) for kind in _MOUNT_TYPES)) for slot in slots)
    for slot, data in zip(slots, Aircraft.AIRCRAFT[vehicleId]["weaponMounts"]):
        for kind, descs in data.items():
            mounts[slot][kind] = [MountTransform(desc) for desc in descs]
    return slots, mounts


_SLOTS, _MOUNTS = {}, {}
for _vehicleId in Aircraft.AIRCRAFT:
    _SLOTS[_vehicleId], _MOUNTS[_vehicleId] = _LoadMounts(_vehicleId)
# (载具 id, 武器槽序号, 挂点类型) -> 挂点是否 blocking (本地乘客第一人称时不画); 原作数据里同一组挂点要么都是要么都不是
_BLOCKING = dict(((_vehicleId, k, kind), any(desc.get("blocking") for desc in descs))
                 for _vehicleId, data in Aircraft.AIRCRAFT.items()
                 for k, mounts in enumerate(data["weaponMounts"]) for kind, descs in mounts.items())


def WeaponSlots(vehicleId):
    """武器槽的槽位号 (按槽位顺序); 下标 k 即原作的 gunnerOffset."""
    return _SLOTS[vehicleId]


def Mounts(vehicleId, slot, name):
    """getWeaponMounts: 槽里放着武器 name 时的挂点变换列表. 武器槽三种类型都有表, 没有数据的是空表 (没有武器实例);
    只有不是武器槽时才是单个单位变换 (WeaponMount.EMPTY)."""
    return _MOUNTS[vehicleId].get(slot, {}).get(Config.WEAPONS[name]["mount"], [_IDENTITY])


def MountBlocking(vehicleId, weaponIndex, name):
    """WeaponMount.blocking: 第 weaponIndex 个武器槽里的武器 name 的挂点在本地乘客第一人称时不画 (InventoryVehicleRenderer)."""
    return _BLOCKING.get((vehicleId, weaponIndex, Config.WEAPONS[name]["mount"]), False)


def OperatorSeat(vehicleId, weaponIndex, occupied):
    """getGunner(gunnerOffset): 第 weaponIndex 个武器槽由 max(0, 座位数 - 1 - weaponIndex) 号座操作, 该座没人时由驾驶员 (0 号座) 操作.

    :param occupied: SeatLogic.OccupiedSeats 的结果 (客户端为同步来的 occupiedSeats)
    """
    seat = max(0, SeatLogic.PassengerSpace(vehicleId) - 1 - weaponIndex)
    return seat if occupied >> seat & 1 else 0


def Muzzle(vehicleTransform, mount, offset, direction, barrelLength):
    """BulletWeapon.fire 的炮口: 偏移经挂点变换, 再经载具变换 (VehicleLogic.VehicleTransform), 再沿方向前移炮管长."""
    position = MathLogic.AffineTransform(vehicleTransform, MathLogic.AffineTransform(mount, offset))
    return MathLogic.Add(position, MathLogic.Scale(direction, barrelLength))


def SpentAmmo(ammo, amount, inventory, ammunition, creative):
    """BulletWeapon.spentAmmo (C/entity/weapon/BulletWeapon.java:84-118), 含原作缺陷: 弹药少于用量时按槽位号扫描全部库存槽,
    第一个在弹药表里的物品记为 ammoStack, 非创造时扣 1 个并加弹药; 创造模式直接开火; 弹药 <= 0 时不开火 (调用方提示弹药耗尽);
    否则弹药减用量 (不足但 > 0 时照样开火, 弹药变负).

    :param inventory: 槽位号 -> 物品信息字典 (只含非空槽)
    :param ammunition: 弹药表 {物品 id: 一个提供的弹药}
    :return: (是否开火, 新弹药, 要扣 1 个的槽位号 (没有为 None), 新 ammoStack (单件副本, 没换时为 None))
    """
    slot = ammoStack = None
    if ammo < amount:
        for index in sorted(inventory):
            item = inventory[index]
            if item["newItemName"] in ammunition:
                ammoStack = dict(item, count=1)
                if not creative:
                    ammo += ammunition[item["newItemName"]]
                    slot = index
                break
    if creative:
        return True, ammo, slot, ammoStack
    if ammo <= 0:
        return False, ammo, slot, ammoStack
    return True, ammo - amount, slot, ammoStack


def ScreenToGlobal(pitch, yaw):
    """RotationalManager.screenToGlobal: camera = rotX(操作者俯仰) * rotY(操作者偏航 + 180), 方向 = camera 的逆 * (0, 0, -1),
    即该朝向的视线向量 (角度制).

    原作第一人称且载具带着视角转 (adaptPlayerRotation) 时, camera 前面还乘 rotZ(载具翻滚) * rotX(载具俯仰) (getCamera);
    这依赖 P23 的相机, 本块不做 (P23 补).
    """
    camera = MathLogic.MatMul(MathLogic.RotX(pitch), MathLogic.RotY(yaw + 180.0))
    return MathLogic.MatTransform(MathLogic.Transpose(camera), (0.0, 0.0, -1.0))


def PointTo(direction, vehicleRotation, mount):
    """RotationalManager.pointTo: 世界方向换到载具空间 (载具旋转的逆), 再换到挂点空间 (挂点旋转的逆);
    yaw = -atan2(x, z), pitch = -atan2(y, 水平长度), 弧度. 给 P22 的武器动画用.

    :param vehicleRotation: VehicleLogic.NormalTransform(...) (原作 getVehicleNormalTransform, 不量化)
    :return: (yaw, pitch)
    """
    local = MathLogic.MatTransform(MathLogic.Transpose(mount[0]),
                                   MathLogic.MatTransform(MathLogic.Transpose(vehicleRotation), direction))
    return -math.atan2(local[0], local[2]), -math.atan2(local[1], math.sqrt(local[0] * local[0] + local[2] * local[2]))


def FireDirection(vehicleRotation, mount, local):
    """重弩 / 炸弹舱的 getDirection: 挂点空间的方向 (重弩 (0, 0, 1), 炸弹舱 (0, 1, 0)) 经挂点旋转, 再经载具旋转.

    :param vehicleRotation: VehicleLogic.NormalTransform(...) (原作 getVehicleNormalTransform, 不量化)
    """
    return MathLogic.MatTransform(vehicleRotation, MathLogic.MatTransform(mount[0], local))


def TurretMount(yawSmooth, pitchSmooth, yaw, pitch):
    """WarshipEntity.tick 的炮塔挂点: translate(炮手座位置) * rotate(fromXYZ(炮塔俯仰, -炮塔偏航, 0)).
    炮手座位置用平滑值 (getGunnerPosition 的 getSmooth(1.0)), 旋转用插值器的原值 (get(1.0)), 都是角度.
    """
    rotation = MathLogic.QuatToMatrix(MathLogic.FromXYZ(math.radians(pitch), math.radians(-yaw), 0.0))
    return rotation, SeatLogic.GunnerPosition(yawSmooth, pitchSmooth)


def CanFireSlot(gunner, slot, index):
    """WarshipEntity.canFireWeapon: 战斗飞艇炮手只能开炮塔 (槽号与挂点号都是 -1), 其他人只能开武器槽里的武器."""
    if gunner:
        return slot == Config.TURRET_SLOT and index == Config.TURRET_SLOT
    return slot != Config.TURRET_SLOT


def CooldownClientFire(cooldown):
    """HeavyCrossbow / BombBay.clientFire: 冷却 <= 0 时发开火请求并把冷却设为 1.0.

    :return: (新冷却, 是否开火)
    """
    if cooldown <= 0.0:
        return Config.COOLDOWN, True
    return cooldown, False


def CooldownTick(cooldown):
    """HeavyCrossbow / BombBay.tick: 冷却减 1 / 20, 按 Java float 逐步舍入 (从 1.0 减 20 次得 -1.6e-7, 正好隔 20 tick 再开火)."""
    return MathLogic.Float32(cooldown - _COOLDOWN_STEP)


def CooldownProgress(cooldown):
    """getCooldown: max(0, 冷却 / 1.0), 给 P22 的战斗飞艇 turret_cooldown 动画."""
    return max(0.0, cooldown / Config.COOLDOWN)


def TelescopeClientFire(lastFireTick):
    """Telescope.clientFire: lastFireTick <= 0 时播开始瞄准音; 设为 2.

    :return: (新 lastFireTick, 是否播开始音)
    """
    return Config.TELESCOPE_HOLD, lastFireTick <= 0


def TelescopeTick(lastFireTick):
    """Telescope.tick: lastFireTick 减 1, 正好减到 0 时播停止音. 瞄准中即 lastFireTick > 0 (isScoping).

    :return: (新 lastFireTick, 是否播停止音)
    """
    lastFireTick -= 1
    return lastFireTick, lastFireTick == 0


def TinyTntBeforeMove(state):
    """TinyTNT.tick 位移之前: 竖直速度减重力 0.04. state 的键同载具物理 (deltaMovement 等, 见 PhysicsLogic.Collide)."""
    vx, vy, vz = state["deltaMovement"]
    state["deltaMovement"] = (vx, vy - Config.TNT_GRAVITY, vz)


def TinyTntAfterMove(state):
    """TinyTNT.tick 位移之后 (state 已经过 PhysicsLogic.Collide): 速度乘 0.98, 着地再乘 (0.7, -0.5, 0.7); 引信减 5 (着地) 或 1.

    :return: 引信是否 <= 0 (爆炸)
    """
    v = MathLogic.Scale(state["deltaMovement"], Config.TNT_DRAG)
    if state["onGround"]:
        v = MathLogic.Mul(v, Config.TNT_GROUND)
    state["deltaMovement"] = v
    state["fuse"] -= Config.TNT_FUSE_GROUND if state["onGround"] else 1
    return state["fuse"] <= 0


def RotaryCannonClientFire(roll):
    """RotaryCannon.clientFire: roll += 0.25, 整数位变化时发开火请求 (每 4 次一发; roll 松开不重置).

    :return: (新 roll, 是否开火)
    """
    new = roll + 0.25
    return new, math.floor(roll) != math.floor(new)


def FireCredit(credit, lastTick, tick, interval):
    """服务端射速校验 (原作没有, 0.5 例外第 4 条): 开火额度每 interval tick 攒 1 发, 最多 MAX_FIRE_CREDIT 发, 有 1 发才放行.
    容许请求间隔抖动, 平均射速不超过原作.

    :param lastTick: 上次调用时的 tick (新武器传当前 tick, credit 传 MAX_FIRE_CREDIT)
    :return: (是否放行, 新额度); 调用方把 lastTick 记为 tick
    """
    credit = min(Config.MAX_FIRE_CREDIT, credit + (tick - lastTick) / float(interval))
    if credit < 1.0:
        return False, credit
    return True, credit - 1.0


def ShootVelocity(direction, velocity, inaccuracy, rand):
    """原版 Projectile.shoot (原版知识): (归一化方向 + 每轴 triangle(0, 0.0172275 * 散布)) * 速度, triangle(0, d) = d * (rand - rand).

    :param rand: 返回 [0, 1) 随机数的函数
    """
    spread = Config.SHOOT_SPREAD * inaccuracy
    return tuple((x + spread * (rand() - rand())) * velocity for x in MathLogic.Normalize(direction))


def BulletVelocity(velocity, inWater):
    """AbstractHurtingProjectile.tick 位移之后的新速度: (v + 0.1 * v / |v|) * 惯性 (这一 tick 开始时在水里 0.8, 否则 0.95)."""
    inertia = Config.BULLET_LIQUID_INERTIA if inWater else Config.BULLET_INERTIA
    return MathLogic.Scale(MathLogic.Add(velocity, MathLogic.Scale(MathLogic.Normalize(velocity), Config.BULLET_ACCELERATION)), inertia)


def BulletExpired(velocity):
    """BulletEntity.tick: 速度平方 < 0.1 时消失."""
    return MathLogic.LengthSqr(velocity) < Config.BULLET_MIN_SPEED_SQR
