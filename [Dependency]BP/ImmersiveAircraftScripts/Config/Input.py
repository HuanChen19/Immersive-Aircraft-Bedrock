# -*- coding: utf-8 -*-
"""操控键位 (原作 C/client/KeyBindings.java).

左右前后与推拉跟随原版移动输入, 上 / 油门加跟随原版跳跃键, 使用 (开火) 跟随原版使用键 (同原作 FallbackKeyMapping 的默认行为);
其余键注册进原版 "控制" 设置页 (RegisterCustomKeyMapping / RegisterCustomGamepadMapping), 玩家在那里改键.
"""

# 设置页分类名 (原作按键分类)
CATEGORY = "itemGroup.immersive_aircraft.immersive_aircraft_tab"

# 逻辑键 -> (设置页名字, 即 zh_CN.lang 的键; 默认键盘键码 KeyBoardType; 默认手柄键码 GamepadKeyType), 键码 0 为不绑定 (键盘键码 0 不注册, 不出现在键盘设置页).
# 与原作不同: 下 / 油门减 左 Shift -> 左 Ctrl (Shift 留给原版下车), 助推 B -> V (B 是原版表情), 自由视角 左 Alt -> C (网易 PC 左 Alt 切换模拟触屏);
# 手柄 R3 下 / 油门减, L3 助推 (原作 Controllable 默认), 十字键左 轮换座位 (键盘换座用 Ctrl + 数字)
CUSTOM_KEYS = {
    "down": ("key.immersive_aircraft.fallback_control_down", 17, 10),
    "throttleDown": ("key.immersive_aircraft.fallback_control_throttle_down", 17, 10),
    "boost": ("key.immersive_aircraft.boost", 86, 9),
    "mouseControl": ("key.immersive_aircraft.mouse_control", 192, 0),
    "freeLook": ("key.immersive_aircraft.free_look", 67, 0),
    "nextSeat": ("key.immersive_aircraft.next_seat", 0, 7),
}

# 按一下生效 (计点击次数) 的键; 其余键按住生效 (取强度)
CLICK_KEYS = ("boost", "mouseControl", "nextSeat")
