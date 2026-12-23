# -*- coding: utf-8 -*-
"""HUD 的常量 (P25, 原作 C/client/OverlayRenderer.java 的血量与引擎表).

界面 [Dependency]RP/ui/immersive_aircraft/vehicle_hud.json 按这里的控件路径读; 三种布局各一排心形 (heart0 在最右), 哪一排显示只由原版 HUD 的
全局绑定决定 (#hud_visible_centered / #hud_visible_centered_touch / #hud_visible_not_centered, 写在该文件的 root 里), 脚本不判断.
位置都是 GUI 像素, 相对布局的锚点 (JSON 里 0x0 的锚点面板), 由 HudClient 用 SetPosition 写给锚点下的子控件 (左上角).
这里是没自定义时的位置, 换算见 HudLogic.DefaultRect.
"""

# 心形贴图 icons.png (64x64) 的 UV, 每颗 9x9: 空心 (底图, 写在 JSON 里), 满心, 半心
HEART_UV = {"full": (0, 0), "half": (10, 0)}
HEARTS = 10
# 心形排的尺寸: 10 颗心, 间隔 8, 每颗 9
HEALTH_SIZE = (81.0, 9.0)
# 每增加 1 行 healthBarRow 心形排移动的像素 (经典往上, 口袋往下)
ROW_STEP = 10

# 基岩原版底部 HUD (饥饿条, 坐骑血条, 经验条) 比 Java 高 2 像素 (P25 实测), 血量与引擎表跟着上移, 与原版条的相对位置同原作
BEDROCK_HUD_LIFT = 2

# 布局名 -> (锚点面板路径, 锚点在屏幕上的比例, 心形排左上角相对锚点的位置, healthBarRow 每行的方向)
# 原作最右一颗右缘在 屏宽/2 + 91, 上缘在 屏高 - 49 (Fabric 版 barHeightOffset, F/ClientFabric.java:56) - healthBarRow * 10
HEALTH_LAYOUTS = {
    # 经典 UI 键鼠: 锚点屏幕底部正中
    "classic": ("/root/classic", (0.5, 1.0), (91 - 81, -49 - BEDROCK_HUD_LIFT), -1),
    # 经典 UI 触屏: 原版快捷栏面板宽 200 (键鼠 180), 饥饿条右移 10
    "touch": ("/root/touch", (0.5, 1.0), (101 - 81, -49 - BEDROCK_HUD_LIFT), -1),
    # 口袋 UI: 锚点屏幕右上角, 原版饥饿条的下一行 (原版坐骑血条的位置, 上缘实测在 11)
    "pocket": ("/root/pocket", (1.0, 0.0), (-2 - 81, 11), 1),
}
HEART_PATH = "/hearts/heart%d/fill"

# 引擎表: 左上角相对屏幕底部正中 (原作 (屏宽/2 - 9, 屏高 - 37 - 9)); 没有经验条的模式 (创造, 旁观) 再下移
GAUGE_PATH = "/root/gauge_anchor/gauge"
GAUGE_ANCHOR = (0.5, 1.0)
GAUGE_POS = (-9, -46 - BEDROCK_HUD_LIFT)
GAUGE_NO_XP_OFFSET = 7
# 引擎表的三层图 (engine.png 的引擎帧, power.png 的功率帧与目标帧)
GAUGE_LAYERS = ("engine", "power", "target")
GAUGE_FRAME_SIZE = 18
GAUGE_COLUMNS = 5

# 冷汗与饮水注入原版 HUD 的控件 (没装时不存在): 显示着时没自定义位置的血量条, 引擎表, 迷你 HUD 让开它们 (NeighborClient 实测, HudLogic 避让)
NATIVE_VIEWPORT = "/variables_button_mappings_and_controls"
NATIVE_HUD = NATIVE_VIEWPORT + "/safezone_screen_matrix/inner_matrix/safezone_screen_panel/root_screen_panel"
# 名字 -> (所在面板, 相对 NATIVE_HUD, 只取显示着的; 面板里的控件, 合成一个范围)
NEIGHBORS = {
    "thirst": (("hc_thirst_hud",), ("bar",)),
    # 原版三种布局各注入一份
    "body": (tuple("root_panel/%s/cs_temp_gauges/cs_survival_gauges" % panel for panel in (
        "centered_gui_elements_at_bottom_middle", "centered_gui_elements_at_bottom_middle_touch", "not_centered_gui_elements")),
             ("cs_body_icon", "cs_vague_gauge", "cs_body_readout")),
}
NEIGHBOR_INTERVAL = 10  # 每隔几帧量一次
NEIGHBOR_DEADBAND = 2.0  # 体温图标会逐 tick 抖 1 像素 (在冷汗里放到最大时 1.67), 变化不超过它时沿用上次的范围

# 引擎表样式为 NONE 的载具 (原作 GyrodyneEntity.getGuiStyle), 其余都是 ENGINE
NO_ENGINE_GAUGE = ("gyrodyne",)

# ---------- P26 飞行 HUD 与仪表 (原作 C/client/hud/, OverlayRenderer.java:151-345) ----------

# 画布: vehicle_hud.json 的 /root/canvas (模板 flight_hud.json). 每组一个面板, JSON 里层级 = (序号 + 1) * GROUP_LAYER_STEP, 后面的组压在上面;
# 组内第 i 个图元用第 i 个槽位, 槽位控件按需从原型克隆. 同层级的兄弟控件多了以后先后不定 (实测), 所以要分先后的组 (ORDERED_GROUPS)
# 克隆时设层级 i, 遮挡即原作绘制顺序; 玻璃 HUD 各组内颜色与透明度都相同, 先后不影响结果, 不设层级.
# 每帧新建控件最多用 CREATE_SECONDS 秒, 其余下一帧再建 (首次显示时逐步出齐)
CANVAS_PATH = "/root/canvas"
CANVAS_GROUPS = ("hud_pane", "hud_speed", "hud_alt", "hud_azimuth", "hud_attitude", "hud_vector", "hud_warning", "mini",
                 "dial_speed", "dial_alt", "dial_azimuth", "dial_attitude", "dial_vector", "dial_warning")
ORDERED_GROUPS = ("mini", "dial_speed", "dial_alt", "dial_azimuth", "dial_attitude", "dial_vector", "dial_warning")
GROUP_LAYER_STEP = 1000  # 触屏按钮 (touch_controls.json) 与编辑界面的预览在 15000 层, 压在画布上面
# 自定义控件里的迷你 HUD 与仪表盘 -> 整体平移与设透明度的组
CANVAS_TARGETS = {"mini": ("mini",),
                  "dials": ("dial_speed", "dial_alt", "dial_azimuth", "dial_attitude", "dial_vector", "dial_warning")}
CREATE_SECONDS = 0.003
# 仪表盘面的预渲染贴图 (IndicatorLogic.FACES, .AGENT/tools/gen_hud_faces.py 生成), 1 个贴图像素 = 1 个 GUI 像素
FACE_SCALES = (1, 2, 3, 4)
FACE_TEXTURE = "textures/ui/immersive_aircraft/hud/faces/%s_%d"
IMAGE_PROTO = "img"
TEXT_PROTO = "text"
# 原型在屏幕外且可见, 克隆出来就是可见的; 不用的控件移回屏幕外, 不切显隐 (对新克隆的控件 SetVisible 每次约 3 ms, 实测)
PARK_POS = (-1000.0, -1000.0)
# 图集 hud/atlas.png 的区域 (UV 像素, 由 .AGENT/tools/gen_hud_glyphs.py 生成): 白块中间 2x2, 虚线条 (偶数列不透明), 符号格
ATLAS_WHITE = ((1, 1), (2, 2))
ATLAS_DOTS_ROW = 9
ATLAS_DOTS_LENGTH = 512
ATLAS_GLYPH_ROW = 16

# 原作 Colors.java, ARGB
COLOR_BG = 0xFFD7D7D7
COLOR_FG = 0xFF1F1F1F
COLOR_FG2 = 0xFFBF1F1F
COLOR_SD = 0x7F000000
COLOR_G = 0xBFFFFFFF
COLOR_LT0 = 0xFF7F7F7F
COLOR_LT1 = 0xFFFF0000
COLOR_LT2 = 0xFFFFBF00
COLOR_LT3 = 0xFFBFBFBF
COLOR_HD1 = 0xFFBF0000
COLOR_HD2 = 0xFFBF7F00
COLOR_L1 = 0xFFBCD4F5
COLOR_L2 = 0xFFC99064
COLOR_L3 = 0xFFACE682
# 飞行 HUD 的颜色 (OverlayRenderer.java:211, 220), 透明度另算
HUD_RGB = (239, 195, 134)

# 原作 font.lineHeight
LINE_HEIGHT = 9
# 基岩 "default" 字体 (同 Java ascii.png) 的字符步进 (字形宽 + 1), 实测; '#' 与 '%' 是基岩标签的控制符, HUD 不用
FONT_WIDTHS = dict([(u" ", 4), (u"!", 2), (u'"', 5), (u"$", 6), (u"&", 6), (u"'", 3), (u"(", 5), (u")", 5), (u"*", 5),
                    (u",", 2), (u".", 2), (u":", 2), (u";", 2), (u"<", 5), (u">", 5), (u"@", 7), (u"I", 4), (u"[", 4),
                    (u"]", 4), (u"`", 3), (u"f", 5), (u"i", 2), (u"k", 5), (u"l", 3), (u"t", 4), (u"{", 5), (u"|", 2),
                    (u"}", 5), (u"~", 7)])
FONT_DEFAULT_WIDTH = 6
# 基岩字体里有的 unicode 符号: 每个单独用一个标签画 (标签对混排 unicode 的排版不可靠), 步进按实测字形右缘 + 1
SYMBOL_WIDTHS = {u"\u25bc": 4, u"\u25b2": 4, u"\u25b7": 4, u"\u25c1": 4, u"\u25b3": 4, u"\u25bd": 4, u"\u16e7": 2, u"\u2500": 9,
                 u"\u2011": 3, u"\u00af": 4, u"\u00b9": 3, u"\u2074": 4, u"\u2075": 4, u"\u2077": 4, u"\u2081": 3}
SYMBOL_DEFAULT_WIDTH = 4  # 其余上下标数字
# 基岩字体缺的符号 (与中点 '·': 基岩画在 8 宽的格子正中) 用图集里的小贴图: 字符 -> (图集下标, 步进)
GLYPHS = {u"\u23f7": (0, 4), u"\u23f6": (1, 4), u"\u23f4": (2, 3), u"\u2b58": (3, 8), u"\u23fa": (4, 6), u"\u00b7": (5, 3)}
# 符号格的 UV 尺寸 (像素) 与画出的尺寸 (GUI 像素)
GLYPH_UV = 16
GLYPH_SIZE = 8

# 警告提示音 (原作 SoundEvents.NOTE_BLOCK_BIT / PLING, WarningIndicator.java:41-73)
SOUND_BIT = "note.bit"
SOUND_PLING = "note.pling"
