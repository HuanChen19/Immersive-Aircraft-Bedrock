# -*- coding: utf-8 -*-
"""触屏按钮: 默认外观与布局 (纯数据). 自定义的位置, 大小, 透明度与隐藏见 Config/CustomControl.py."""

# 按钮名, 也是界面控件名与贴图名 (textures/ui/immersive_aircraft/touch/<名>_default / _pressed)
BUTTONS = ("up", "down", "fire", "boost", "seat", "mouse")
# 按钮的三态图片控件名 ([Dependency]RP/ui/immersive_aircraft/touch_controls.json 的 touch_button)
BUTTON_IMAGES = ("default", "hover", "pressed")
# 鼠标转向按钮没按住时的贴图: (关, 开)
MOUSE_TEXTURES = ("textures/ui/immersive_aircraft/touch/mouse_default", "textures/ui/immersive_aircraft/touch/mouse_pressed")

# 原版触屏按钮 (跳跃, 潜行等) 由引擎绘制, 没有界面节点可读. 实测 (2026-12-22, 1.21.130, PC 模拟触屏, 9 种窗口尺寸, GUI 缩放 2~4, 经典与口袋
# UI): 大小 100% 时边长 = 屏高 * 5 / 36, 只随屏高变; 默认大小按控制模式不同, 方向键移动是 120% (边长 = 屏高 / 6), 摇杆移动是 100%.
# 玩家在原版 "自定义控件" 里改过的大小读不到. 22x22 的贴图与原版按钮一样没有留白
NATIVE_SIZE = 5.0 / 36.0
# 控制模式 -> 原版默认大小. 本模组按钮的默认边长跟着它, 自定义控件的大小 100% 即这个边长
NATIVE_SCALES = {"dpad": 1.2, "joystick": 1.0}
BUTTON_GAP = 4.0
# 控制模式 -> 整组右下角的 (x, y), 各为 (屏幕比例, 边长倍数, 间距倍数), 避开骑乘时原版在右侧的按钮:
# 方向键模式排在跳跃 (中心 0.9, 0.75) 正上方; 摇杆模式排在跳跃与下坐骑 (0.925, 0.4 / 0.6) 左边, 攻击 (0.825, 0.7) 上边
DEFAULT_CORNERS = {
    "dpad": ((0.9, 0.5, 0.0), (0.75, -0.5, -1.0)),
    "joystick": ((0.925, -0.5, -1.0), (0.7, -0.5, -1.0)),
}
# 按钮名 -> (列, 行), 左上角为 (0, 0)
DEFAULT_CELLS = {"mouse": (0, 0), "boost": (0, 1), "fire": (0, 2), "seat": (1, 0), "up": (1, 1), "down": (1, 2)}

# 旧版触屏按钮编辑器的存档 (ConfigClient, 跨存档), 只用来迁移. 它的 100% 按原版的 100% 定, 现在的 100% 是原版默认的 120%
LEGACY_STORAGE_KEY = "immersive_aircraft_touch_layout"
LEGACY_SCALE = 1.0 / 1.2
