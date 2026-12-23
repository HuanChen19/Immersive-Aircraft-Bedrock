# -*- coding: utf-8 -*-
"""全部配置项 (原作 C/config/Config.java:25-166), 按设置页的分类与显示顺序排列.

每项字段:
- key: 原作字段名; 设置页项名取 option.immersive_aircraft.<key>.
- type: bool / int / float / map / layout. map 是原作的表类配置, 键为字符串, 值类型见 valueType (bool / int / str);
  layout 是自定义控件的布局 (见 Script_Settings/CustomControlLogic.py).
- default: 原作默认值. 原作 Java id 在基岩不存在或改名的已换成基岩 id (见 AGENTS.md 移植偏差).
- scope: world = 世界级, 存在世界数据里, 房主 / OP 可改; client = 客户端偏好, 每个玩家存在本地 (跨存档).
- page: 在设置页的哪个分类显示 (PAGES), None 不显示.
- min / max: 数值项的范围 (含两端); map 项写的是每个值的范围. 原作没有范围 (注解取 Cloth Config 的默认极值), 这里按语义自拟.
- step: 滑条项 (SLIDER_KEYS) 的步长.
- unit: 滑条读数后面的单位.

改了项, 范围或分类后要重新生成设置页: 见 .AGENT/tools/gen_settings_ui.py.
"""

ITEMS = [
    # 通用页: 本地操控项
    # 鼠标转向开关 (P26): 原作没有这个配置, 每次换载具重置为关; 这里默认开并记住, 鼠标转向键 / 触屏按钮切换时写入
    {"key": "mouseControl", "type": "bool", "default": True, "scope": "client", "page": "general"},
    {"key": "separateCamera", "type": "bool", "default": True, "scope": "client", "page": "general"},
    {"key": "useThirdPersonByDefault", "type": "bool", "default": True, "scope": "client", "page": "general"},
    # 通用页: 世界级项, 顺序同原作字段声明顺序 (原作配置界面按此列出)
    {"key": "enableDropsForNonPlayer", "type": "bool", "default": True, "scope": "world", "page": "general"},
    {"key": "enableCrashExplosion", "type": "bool", "default": True, "scope": "world", "page": "general"},
    {"key": "enableCrashBlockDestruction", "type": "bool", "default": False, "scope": "world", "page": "general"},
    {"key": "enableCrashFire", "type": "bool", "default": False, "scope": "world", "page": "general"},
    {"key": "crashExplosionRadius", "type": "float", "default": 2.0, "scope": "world", "page": "general",
     "min": 0.0, "max": 16.0, "step": 0.5},
    {"key": "crashDamage", "type": "float", "default": 2.0, "scope": "world", "page": "general", "min": 0.0, "max": 100.0},
    {"key": "preventKillThroughCrash", "type": "bool", "default": True, "scope": "world", "page": "general"},
    {"key": "damagePerHealthPoint", "type": "int", "default": 30, "scope": "world", "page": "general", "min": 1, "max": 10000},
    {"key": "fuelConsumption", "type": "float", "default": 1.0, "scope": "world", "page": "general", "min": 0.0, "max": 100.0},
    {"key": "windClearWeather", "type": "float", "default": 1.0, "scope": "world", "page": "general",
     "min": 0.0, "max": 10.0, "step": 0.5},
    {"key": "windRainWeather", "type": "float", "default": 3.0, "scope": "world", "page": "general",
     "min": 0.0, "max": 10.0, "step": 0.5},
    {"key": "windThunderWeather", "type": "float", "default": 3.0, "scope": "world", "page": "general",
     "min": 0.0, "max": 10.0, "step": 0.5},
    {"key": "repairSpeed", "type": "float", "default": 0.025, "scope": "world", "page": "general", "min": 0.0, "max": 1.0},
    {"key": "repairExhaustion", "type": "float", "default": 0.5, "scope": "world", "page": "general", "min": 0.0, "max": 40.0},
    {"key": "collisionDamage", "type": "bool", "default": True, "scope": "world", "page": "general"},
    {"key": "collisionDamageMultiplier", "type": "float", "default": 40.0, "scope": "world", "page": "general",
     "min": 0.0, "max": 1000.0},
    {"key": "burnFuelInCreative", "type": "bool", "default": False, "scope": "world", "page": "general"},
    {"key": "acceptVanillaFuel", "type": "bool", "default": True, "scope": "world", "page": "general"},
    {"key": "weaponsAreDestructive", "type": "bool", "default": False, "scope": "world", "page": "general"},
    {"key": "dropAircraft", "type": "bool", "default": True, "scope": "world", "page": "general"},
    {"key": "dropInventory", "type": "bool", "default": True, "scope": "world", "page": "general"},
    {"key": "dropUpgrades", "type": "bool", "default": False, "scope": "world", "page": "general"},
    {"key": "regenerateHealthEveryNTicks", "type": "int", "default": 0, "scope": "world", "page": "general", "min": 0, "max": 72000},
    # 原作 requireShiftForRepair 不移植: 修理固定为潜行 + 交互 (见 AGENTS.md 移植偏差)
    {"key": "defaultCanEnter", "type": "bool", "default": True, "scope": "world", "page": "general"},
    {"key": "rotaryCannonDamage", "type": "float", "default": 5.0, "scope": "world", "page": "general", "min": 0.0, "max": 1000.0},
    {"key": "heavyCrossBowVelocity", "type": "float", "default": 3.0, "scope": "world", "page": "general",
     "min": 0.1, "max": 10.0},
    # 视频页
    {"key": "enableTrails", "type": "bool", "default": True, "scope": "client", "page": "video"},
    {"key": "renderDistance", "type": "float", "default": 192.0, "scope": "client", "page": "video", "min": 0.0, "max": 1024.0},
    {"key": "showHotbarEngineGauge", "type": "bool", "default": True, "scope": "client", "page": "video"},
    {"key": "healthBarRow", "type": "int", "default": 0, "scope": "client", "page": "video", "min": 0, "max": 10, "step": 1},
    # 自定义控件的总开关: 关着时各控件用默认布局, 存着的布局 (customLayouts) 保留
    {"key": "customControlsEnabled", "type": "bool", "default": False, "scope": "client", "page": "video"},
    # 音频页: 各类声音的音量百分比 (哪些声音归哪一项见 SOUND_VOLUMES)
    {"key": "engineVolume", "type": "int", "default": 100, "scope": "client", "page": "audio",
     "min": 0, "max": 100, "step": 5, "unit": "%"},
    {"key": "weaponVolume", "type": "int", "default": 100, "scope": "client", "page": "audio",
     "min": 0, "max": 100, "step": 5, "unit": "%"},
    {"key": "warningVolume", "type": "int", "default": 100, "scope": "client", "page": "audio",
     "min": 0, "max": 100, "step": 5, "unit": "%"},
    # 实验性玩法页: 表类配置
    # 自动上座: 实体 id 或 "#标签" -> 能否被载具自动装上 (标签成员见 ENTITY_TAGS)
    {"key": "canEnter", "type": "map", "valueType": "bool", "scope": "world", "page": "experimental",
     "default": {"minecraft:player": False, "#immersive_aircraft:water_animals": False}},
    # 炸弹舱: 弹药物品 -> 投下的实体 (未列出的弹药投 immersive_aircraft:tiny_tnt)
    {"key": "bombBayEntity", "type": "map", "valueType": "str", "scope": "world", "page": "experimental",
     "default": {"minecraft:egg": "minecraft:chicken"}},
    # 自定义燃料: 物品 -> 燃烧 tick, 优先于原版燃料表
    {"key": "fuelList", "type": "map", "valueType": "int", "scope": "world", "page": "experimental",
     "default": {"minecraft:blaze_powder": 1200}, "min": 0, "max": 1000000},
    # 液体燃料: 液体 id 或 "#标签" -> 每桶燃烧 tick
    {"key": "fluidFuelList", "type": "map", "valueType": "int", "scope": "world", "page": "experimental",
     "default": {}, "min": 0, "max": 1000000},
    # 可用维度: 维度名 (见 DIMENSIONS) -> 能否使用载具, 未列出的维度可用
    {"key": "validDimensions", "type": "map", "valueType": "bool", "scope": "world", "page": "experimental",
     "default": {"minecraft:overworld": True, "minecraft:the_nether": True, "minecraft:the_end": True}},
    # 弹药: 物品 -> 一个该物品提供的弹药量
    {"key": "gunpowderAmmunition", "type": "map", "valueType": "int", "scope": "world", "page": "experimental",
     "default": {"minecraft:gunpowder": 100}, "min": 0, "max": 1000000},
    # 原作另有 tipped_arrow / spectral_arrow: 基岩药箭是 arrow 的附加值 (已含在 arrow 里), 没有光灵箭
    {"key": "arrowAmmunition", "type": "map", "valueType": "int", "scope": "world", "page": "experimental",
     "default": {"minecraft:arrow": 100}, "min": 0, "max": 1000000},
    {"key": "bombBayAmmunition", "type": "map", "valueType": "int", "scope": "world", "page": "experimental",
     "default": {"minecraft:tnt": 100}, "min": 0, "max": 1000000},
    # 全局页: 设置页自身的行为
    {"key": "autoSave", "type": "bool", "default": True, "scope": "client", "page": "global"},
    {"key": "hideFooter", "type": "bool", "default": False, "scope": "client", "page": "global"},
    # 不在设置页显示: 自定义控件的布局, 在编辑界面里改, 随视频页一起恢复默认
    {"key": "customLayouts", "type": "layout", "default": {}, "scope": "client", "page": None},
    # 不在设置页显示: 改键走原版 "控制" 设置页, 这个开关保留但不起作用
    {"key": "useCustomKeybindSystem", "type": "bool", "default": True, "scope": "client", "page": None},
]

# 设置页左栏的分类, 顺序即导航顺序; credits (制作组) 没有配置项
PAGES = ("general", "video", "audio", "experimental", "global", "credits")
# 用滑条的数值项 (其余数值项用输入框)
SLIDER_KEYS = ("crashExplosionRadius", "windClearWeather", "windRainWeather", "windThunderWeather", "healthBarRow",
               "engineVolume", "weaponVolume", "warningVolume")
# 表里新加条目的初始值 (按 valueType); str 只有 bombBayEntity
NEW_ENTRY_VALUES = {"bool": True, "int": 100, "str": "immersive_aircraft:tiny_tnt"}

# 音量项 -> 归它管的声音事件; 没列出的声音 (修理, 水花, 助推火箭) 不受音量项影响
SOUND_VOLUMES = {
    "engineVolume": (
        "immersive_aircraft.engine_start", "immersive_aircraft.engine_start_bamboo_hopper", "immersive_aircraft.engine_start_warship",
        "immersive_aircraft.propeller", "immersive_aircraft.propeller_bamboo_hopper", "immersive_aircraft.propeller_small",
        "immersive_aircraft.propeller_tiny", "immersive_aircraft.warship", "immersive_aircraft.woosh"),
    "weaponVolume": ("immersive_aircraft.cannon", "crossbow.shoot", "item.spyglass.use", "item.spyglass.stop_using"),
    "warningVolume": ("note.bit", "note.pling"),
}

# 玩家统计 (原作 C/AircraftStats.java): 键 -> 显示格式 (原版 StatFormatter: distance 厘米, time tick, default 整数)
PLAYER_STATS = (("distance_total", "distance"), ("time_in_aircraft", "time"), ("fuel_burned", "default"),
                ("damage_received", "default"), ("crashes", "default"))

# 实体标签 (原作 D/tags/entity_types/water_animals.json, 基岩 id; tropical_fish 在基岩叫 tropicalfish)
ENTITY_TAGS = {
    "immersive_aircraft:water_animals": [
        "minecraft:cod", "minecraft:dolphin", "minecraft:glow_squid", "minecraft:pufferfish",
        "minecraft:salmon", "minecraft:squid", "minecraft:tadpole", "minecraft:tropicalfish",
    ],
}

# 基岩维度 id -> validDimensions 用的维度名 (其他自定义维度用 str(维度 id))
DIMENSIONS = {0: "minecraft:overworld", 1: "minecraft:the_nether", 2: "minecraft:the_end"}
