# -*- coding: utf-8 -*-
"""武器与子弹的常量 (原作 C/Items.java:34-37, C/entity/weapon/*, C/entity/bullet/*, C/entity/WarshipEntity.java).

WEAPONS: 武器物品 id -> 数据. mount 为挂点类型 (原作 WeaponMount.Type: ROTATING / FRONT / DROP), 其余键只有会开火的武器才有:
projectile 发射物 (bullet 子弹 / arrow 原版箭 / bomb 炸弹舱投下的实体), fireDirection 开火方向在挂点空间的向量 (由服务端按挂点与载具
姿态算; 没有这个键的武器跟随操作者视线), barrelOffset 炮口在挂点空间的偏移 (getBarrelOffset), barrelLength 炮管长 (getBarrelLength),
ammunition 弹药表的配置键, ammoPerShot 每发消耗的弹药 (spentAmmo 的 amount), fireInterval 服务端射速校验的每发间隔 tick
(原作没有, 见 0.5 例外), velocity 发射速度 (格 / tick; 字符串为配置键), inaccuracy 散布 (shoot), lift 发射方向的竖直增量
(重弩 shoot(dx, dy + 0.1, dz)), damage 子弹伤害的配置键, sound 开火声音 (原作默认 CROSSBOW_SHOOT).
"""

WEAPONS = {
    "immersive_aircraft:rotary_cannon": {
        "mount": "ROTATING",
        "projectile": "bullet",
        "barrelOffset": (0.0, 0.825, -0.375),
        "barrelLength": 1.0,
        "ammunition": "gunpowderAmmunition",
        "ammoPerShot": 10,
        "fireInterval": 4,
        "velocity": 4.0,
        "inaccuracy": 1.0,
        "damage": "rotaryCannonDamage",
        "sound": "immersive_aircraft.cannon",
    },
    "immersive_aircraft:heavy_crossbow": {
        "mount": "FRONT",
        "projectile": "arrow",
        "fireDirection": (0.0, 0.0, 1.0),
        "barrelOffset": (0.0, 0.3, 0.0),
        "barrelLength": 1.25,
        "ammunition": "arrowAmmunition",
        "ammoPerShot": 50,
        "fireInterval": 20,
        "velocity": "heavyCrossBowVelocity",
        "inaccuracy": 0.0,
        "lift": 0.1,
        "sound": "crossbow.shoot",
    },
    "immersive_aircraft:telescope": {"mount": "ROTATING"},
    "immersive_aircraft:bomb_bay": {
        "mount": "DROP",
        "projectile": "bomb",
        "fireDirection": (0.0, 1.0, 0.0),
        "barrelOffset": (0.0, -0.8, 0.0),
        "barrelLength": 0.25,
        "ammunition": "bombBayAmmunition",
        "ammoPerShot": 20,
        "fireInterval": 20,
        "velocity": 0.0,
        "sound": "crossbow.shoot",
    },
}

# 战斗飞艇的内置炮塔 (WarshipEntity.turret): 一把速度 5.0, 散布 0 的重弩, 槽号与挂点号都是 -1
TURRET_SLOT = -1
TURRET_WEAPON = "immersive_aircraft:heavy_crossbow"
TURRET = dict(WEAPONS[TURRET_WEAPON], velocity=5.0)

# 服务端射速校验: 每个挂点最多攒这么多发的开火额度 (容许网络抖动, 只锁平均射速)
MAX_FIRE_CREDIT = 2.0

# 重弩 / 炸弹舱的客户端冷却 (MAX_COOLDOWN, 每 tick 减 1 / 20, 单精度)
COOLDOWN = 1.0
COOLDOWN_STEP = 1.0 / 20.0
# 望远镜: 开火键按住时每 tick 把 lastFireTick 设为这个值, 每 tick 减 1
TELESCOPE_HOLD = 2
SPYGLASS_USE = "item.spyglass.use"
SPYGLASS_STOP = "item.spyglass.stop_using"
# 瞄准时的视野倍率: 原作 mixin 返回 0.05, 原版 GameRenderer.tickFov 把倍率夹到 >= 0.1 (原版知识), 实际效果是 0.1
SCOPE_FOV = 0.1

# 子弹 (原版 AbstractHurtingProjectile, 原版知识): 每 tick v = (v + accelerationPower * v / |v|) * 惯性
BULLET = "immersive_aircraft:bullet"
BULLET_ACCELERATION = 0.1
BULLET_INERTIA = 0.95
BULLET_LIQUID_INERTIA = 0.8
# BulletEntity.tick: 速度平方小于这个值时消失
BULLET_MIN_SPEED_SQR = 0.1
# 原作没有寿命上限 (区块加载着就一直飞); 这里飞满这么多 tick 即移除, 免得朝天连射的子弹越积越多.
# 200 tick 约飞 390 格, 水平方向早已出了模拟距离
BULLET_MAX_AGE = 200
# 原版 Projectile.shoot 的散布系数: 每轴加 triangle(0, 0.0172275 * inaccuracy)
SHOOT_SPREAD = 0.0172275
# 碰撞箱 (原作 Entities.BULLET 的 sized(0.25, 0.25)), 判断是否在水里用
BULLET_SIZE = 0.25

# 原版箭 (重弩): 原版 AbstractArrow 的伤害 = ceil(命中时速度 * baseDamage)
ARROW = "minecraft:arrow"
ARROW_BASE_DAMAGE = 2.0
# PlayerPickupArrowServerEvent 的 pickupDelay 不小于这个值即无法拾取
ARROW_NO_PICKUP = 97813

# 小型 TNT (TinyTNT, 继承原版 PrimedTnt): 引信, 重力, 移动后的阻力, 着地时的速度系数, 着地时引信每 tick 减的量, 爆炸威力
TINY_TNT = "immersive_aircraft:tiny_tnt"
TNT_FUSE = 80
TNT_GRAVITY = 0.04
TNT_DRAG = 0.98
TNT_GROUND = (0.7, -0.5, 0.7)
TNT_FUSE_GROUND = 5
TNT_POWER = 4.0
# 碰撞箱高度 (Entities.TINY_TNT sized(0.375, 0.375)); 爆炸在 getY(0.0625) = 脚底 + 高度 * 0.0625
TNT_HEIGHT = 0.375
TNT_EXPLOSION_Y = 0.0625
