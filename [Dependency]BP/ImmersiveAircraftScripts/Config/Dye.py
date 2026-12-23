# -*- coding: utf-8 -*-
"""染色与旗帜的数据 (原作 C/entity/DyeableVehicleEntity.java, C/client/render/entity/renderer/InventoryVehicleRenderer.java).

渲染控制器与载具客户端实体里的旗帜贴图数组由 .AGENT/tools/gen_dye_render.py 按这里的顺序生成, 改顺序后要重跑.
"""

# Java DyeColor 按 id 顺序 (白 0 .. 黑 15): (颜色名, getTextureDiffuseColor) (原版知识, 1.21.1). 染料物品 id 为 minecraft:<颜色名>_dye;
# 基岩旗帜的颜色下标 (物品附加值与图案 Color) 与 Java id 相反, 为 15 - id (P19 实测)
DYE_COLORS = (
    ("white", 0xF9FFFE), ("orange", 0xF9801D), ("magenta", 0xC74EBD), ("light_blue", 0x3AB3DA),
    ("yellow", 0xFED83D), ("lime", 0x80C71F), ("pink", 0xF38BAA), ("gray", 0x474F52),
    ("light_gray", 0x9D9D97), ("cyan", 0x169C9C), ("purple", 0x8932B8), ("blue", 0x3C44AA),
    ("brown", 0x835432), ("green", 0x5E7C16), ("red", 0xB02E26), ("black", 0x1D1D21),
)

# 机身亮度夹取范围 (原作 getBodyColor 的 Mth.clamp(hsb[2], 0.18f, 0.95f))
BODY_BRIGHTNESS = (0.18, 0.95)

# 旗帜底布贴图 (原版 textures/entity/banner/banner_<名>): 0 普通底布 (按底色着色), 1 灾厄旗帜 (物品 Type 为 1, 基岩自带的整张彩色贴图, 不着色)
BANNER_BASES = ("base", "illager")
# 旗帜图案: (基岩图案代码, 原版贴图 banner_<名>), 顺序即贴图数组下标
BANNER_PATTERNS = (
    ("bs", "stripe_bottom"), ("ts", "stripe_top"), ("ls", "stripe_left"), ("rs", "stripe_right"),
    ("cs", "stripe_center"), ("ms", "stripe_middle"), ("drs", "stripe_downright"), ("dls", "stripe_downleft"),
    ("ss", "small_stripes"), ("cr", "cross"), ("sc", "straight_cross"), ("ld", "diagonal_left"),
    ("rud", "diagonal_up_right"), ("lud", "diagonal_up_left"), ("rd", "diagonal_right"), ("vh", "half_vertical"),
    ("vhr", "half_vertical_right"), ("hh", "half_horizontal"), ("hhb", "half_horizontal_bottom"),
    ("bl", "square_bottom_left"), ("br", "square_bottom_right"), ("tl", "square_top_left"), ("tr", "square_top_right"),
    ("bt", "triangle_bottom"), ("tt", "triangle_top"), ("bts", "triangles_bottom"), ("tts", "triangles_top"),
    ("mc", "circle"), ("mr", "rhombus"), ("bo", "border"), ("cbo", "curly_border"), ("bri", "bricks"),
    ("gra", "gradient"), ("gru", "gradient_up"), ("cre", "creeper"), ("sku", "skull"), ("flo", "flower"),
    ("moj", "mojang"), ("glb", "globe"), ("pig", "piglin"), ("flw", "flow"), ("gus", "guster"),
)
# 渲染的图案层数上限 (原作不限; 基岩原版旗帜最多画 6 层, 织布机也只能织 6 层)
MAX_BANNER_PATTERNS = 6

# 载具 Molang 变量名前缀 (DyeClient 写, 渲染控制器读)
QUERY_PREFIX = "query.mod.immersive_aircraft_"
# 乘法着色那一遍 (.AGENT/tools/gen_dye_render.py, gen_anim_render.py 生成) 的颜色要先除以它: 材质用 RNGL_UNLIT 去掉了朝向明暗,
# 但 overlay_color 的 a 为 1 时引擎着色器还会把亮度加 0.35 (entityVertexUtil.h 的 getLightColor)
TINT_LIGHT = 1.35
