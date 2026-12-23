# -*- coding: utf-8 -*-
"""模型动画与武器挂载渲染的常量 (P22, 变量名前缀用 Dye.QUERY_PREFIX; 原作 C/client/render/entity/renderer/*, C/resources/bbmodel/BBAnimationVariables.java).

动画, 实体 pre_animation 与渲染控制器由 .AGENT/tools/gen_anim_render.py 按这里的名字生成, 改名后要重跑.
"""

# 每 tick 写前后两个值 (<名>_prev 与 <名>), 实体 pre_animation 按每帧写的 alpha (原作 tickDelta) 插值:
# 俯仰, 翻滚, 螺旋桨转角, 三个输入插值, 战斗飞艇炮塔偏航与俯仰
LERPED_VARIABLES = ("pitch", "roll", "engine_rotation", "pressing_x", "pressing_y", "pressing_z", "turret_yaw", "turret_pitch")
# 每 tick 写一个值: 生命 (损伤染色), 受击摇晃三项, 风扰两项与着地, 四轴引擎功率与 engine_0/1 帧, 战斗飞艇箱盖, 网的波幅,
# 有无武器 (气囊摆动), 炮塔冷却
TICK_VARIABLES = ("health", "hurt_time", "hurt_damage", "hurt_dir", "wind_x", "wind_z", "on_ground", "engine_power", "engine_frame",
                  "chest", "net_scale", "has_weapons", "turret_cooldown")
# 每帧写: 距上次 tick 的比例 (0..1)
FRAME_VARIABLE = "alpha"

# 挂在武器槽里会渲染的武器 (原作 WeaponRendererRegistry), 下标 + 1 即变量 weapon_<k> 的值 (0 为不画)
WEAPON_MODELS = ("rotary_cannon", "heavy_crossbow", "telescope", "bomb_bay")
WEAPON_NAMESPACE = "immersive_aircraft:"
# 武器变量的个数: 武器槽 (战斗飞艇, 竹制浮筒飞机 2 个) 与每槽的旋转挂点 (战斗飞艇 4 个); 转角变量 w<k>_<i>_<yaw|pitch|roll> 按 LERPED 插值
MAX_WEAPON_SLOTS = 2
MAX_ROTATING_MOUNTS = 4
ROTATION_AXES = ("yaw", "pitch", "roll")
