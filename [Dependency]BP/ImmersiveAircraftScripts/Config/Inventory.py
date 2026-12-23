# -*- coding: utf-8 -*-
"""载具库存槽位的物品规则 (原作 C/entity/inventory/VehicleInventoryDescription.java 与 C/screen/slot/*).

原作按物品类判断 (WeaponItem, FireworkRocketItem, BannerItem, DyeItem), 这里换成基岩物品 id.
升级槽接受 Upgrades.UPGRADES 的键, 锅炉槽按燃烧时间, 货舱 (inventory) 任何物品, 不在这里列.
"""
from .Dye import DYE_COLORS
from .Weapon import WEAPONS as _WEAPON_DATA

# 原作 WeaponItem (C/Items.java:34-37)
WEAPONS = frozenset(_WEAPON_DATA)

# 槽位类型 -> 接受的物品 id. 基岩旗帜只有一个 id (颜色在附加值); 染料只收 16 种 <颜色>_dye, 同 Java DyeItem
# (墨囊, 可可豆, 青金石, 骨粉在 Java 不是 DyeItem)
SLOT_ITEMS = {
    "weapon": WEAPONS,
    "booster": frozenset(["minecraft:firework_rocket"]),
    "banner": frozenset(["minecraft:banner"]),
    "dye": frozenset(["minecraft:%s_dye" % color for color, _ in DYE_COLORS]),
}

# 槽位类型 -> 槽位自己的堆叠上限 (原作 TypedSlot / UpgradeSlot 的 stackSize); 未列出的 (inventory, boiler) 只受物品自身上限
SLOT_LIMITS = {"weapon": 1, "upgrade": 1, "booster": 64, "banner": 1, "dye": 1}

# 载具界面 (P18): 原生拖放容器 (OpenNeteaseContainer). 打开期间载具槽位 n 镜像在 netease_ui_container 的
# SCREEN_SLOT_OFFSET + n 号槽. 这 108 个槽所有 netease_ui_container 界面共享, 存在玩家身上; 货运飞船 87 槽,
# 占用 21..107, 避开别的模组常用的低位槽
UI_COLLECTION = "netease_ui_container"
SCREEN_SLOT_OFFSET = 21
SCREEN_SLOTS = tuple(range(SCREEN_SLOT_OFFSET, 108))
# 界面名 ([Dependency]RP/ui/immersive_aircraft/vehicle_screen.json, 由 .AGENT/tools/gen_vehicle_screen.py 生成), %s 为载具 id
SCREEN = "immersive_aircraft_vehicle.%s"
# 原作 VehicleScreenHandler.stillValid: 载具与玩家距离 < 8 时界面才保持打开
SCREEN_RANGE = 8.0
