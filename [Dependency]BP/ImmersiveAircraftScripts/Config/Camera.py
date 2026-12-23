# -*- coding: utf-8 -*-
"""相机与乘员姿态的常量 (P23, 原作 C/mixin/client/CameraMixin.java, LivingEntityRendererMixin.java, 各载具的 getZoom).

乘员倾斜的动画 RP/animations/immersive_aircraft/passenger_tilt.animation.json 按这里的变量名读, 改名要一起改.
"""

# getZoom: 骑乘时第三人称在原版距离之外再后移的格数 (VehicleEntity 默认 0, 四轴没有覆写)
ZOOM = {"biplane": 3.0, "bamboo_hopper": 6.0, "airship": 5.0, "cargo_airship": 5.0, "warship": 5.0, "gyrodyne": 2.0,
        "quadrocopter": 0.0}
# WarshipEntity.getZoom: 再加 功率平滑值 x 这个数
ZOOM_POWER = {"warship": 5.0}

# adaptPlayerRotation = false 的载具 (QuadrocopterEntity): 视角不跟转偏航, 第一人称相机不随载具俯仰翻滚
NO_ADAPT_ROTATION = ("quadrocopter",)

# 骑乘玩家的眼高 (原作 getEyeHeight); 第一人称视点绕玩家脚底随载具转时的臂长
EYE_HEIGHT = 1.62

# 实际渲染的竖直视野 = 设置里的视野 (GetFov) x 这个数 (P26 实测: 设置 30 / 60 / 90 / 110 时为 33.1 / 66.2 / 99.4 / 约 122 度,
# 行走与骑乘, 生存与创造相同); 鼠标转向的相机下压角与机头指示的投影要用实际视野
FOV_SCALE = 1.1

# 骑乘姿态的玩家动画 (AddPlayerAnimation 的键, 动画名) 与 Molang 变量: 所乘载具的俯仰, 翻滚与偏航, 动画按
# lerprotate(<名>_prev, <名>, tilt_alpha) 取值, 再算 root 骨骼的欧拉角
PLAYER_ANIMATION = ("immersive_aircraft_passenger_tilt", "animation.immersive_aircraft.passenger_tilt")
QUERY_PREFIX = "query.mod.immersive_aircraft_"
TILT_VARIABLES = ("tilt_pitch", "tilt_roll", "tilt_yaw")
TILT_ALPHA = "tilt_alpha"  # 没坐在本模组载具上时为 -1, 动画不生效
