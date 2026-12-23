# -*- coding: utf-8 -*-
"""自定义控件 (HUD 编辑器): 可编辑的控件, 布局字段的默认值与范围, 编辑界面的尺寸与打开节奏 (纯数据)."""
from . import Touch

# 可编辑的控件, 也是编辑界面里 target_<名> 的控件名; 大小与隐藏只对触屏按钮开放
TARGETS = Touch.BUTTONS + ("health", "gauge", "dials", "mini")
TOUCH_OPACITY = 0.5
HUD_OPACITY = 1.0
# 滑条: 字段 -> (最小值, 最大值, 格数), 都是 1% 一格, 也是存档校验的范围
SLIDERS = {"opacity": (0.0, 1.0, 100), "scale": (0.5, 2.0, 150)}
# GetUIProfile() -> 布局的档案键 (经典 / 口袋各存一套)
PROFILES = {0: "classic", 1: "pocket"}

# 编辑界面 ([Dependency]RP/ui/immersive_aircraft/custom_control.json)
SAFE_PATH = "/safezone/inner_matrix/safezone_screen_panel/root_screen_panel"
CANVAS_PATH = "/canvas"
# 工具栏: 固定在安全区顶部居中; 选中后往下加方向行, 展开属性时中间再插一行滑条; 提示在工具栏下面
TOOLBAR_SIZE = (252.0, 34.0)
OPTIONS_HEIGHT = 36.0
MOVEMENT_HEIGHT = 34.0
HINT_GAP = 4.0
HINT_HEIGHT = 12.0
# 命中区最小边长, 比它小的控件 (引擎表, 血量条) 向四周扩大
MIN_HIT_SIZE = 24.0
# 按下后移动超过这个距离 (UI 像素) 才算拖动, 免得点选时手抖挪了位置
DRAG_THRESHOLD = 2.0
# 隐藏的按钮在编辑界面里最多画到这个不透明度, 并标 "已隐藏"
HIDDEN_ALPHA = 0.25
HIDDEN_MARK_SIZE = (30.0, 13.0)
MOVE_OFFSETS = {"up": (0.0, -1.0), "down": (0.0, 1.0), "left": (-1.0, 0.0), "right": (1.0, 0.0)}
# 方向按钮共用原版的下箭头, 逆时针转的度数
MOVE_ROTATIONS = {"up": 180.0, "down": 0.0, "left": 270.0, "right": 90.0}
EDGE_SOUND = ("random.click", 0.5)

# 设置页 -> 编辑界面: 每隔 STEP 秒 (实际更慢, 60 次约 4 秒) 检查一次栈顶, 逐层关闭下面的原生菜单直到回到 HUD
STEP = 1.0 / 30.0
OPEN_MAX_CHECKS = 60
OPEN_MAX_POPS = 4
HUD_SCREEN = "hud_screen"
# 能直接关掉的原生菜单; 别的模组的界面不关
MENU_SCREENS = ("pause_screen", "settings_screen", "start_screen", "game_settings_screen", "setting_screen",
                "netease_setting_screen", "chat_screen")
# 编辑界面 -> 设置页: 没打开时每隔 STEP 秒重试
REOPEN_MAX_TRIES = 60
