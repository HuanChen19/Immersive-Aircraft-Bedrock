# -*- coding: utf-8 -*-

from .QuModLibs.QuMod import *

MOD = EasyMod()

""" 服务端工作作用域 """
MOD.Server("Script_Settings.SettingsServer")  # 配置访问层: 世界级配置的存档, 读取, 房主 / OP 修改, 同步, 设置页的读取与保存请求
MOD.Server("Script_Settings.StatsServer")  # 玩家统计: 驾驶距离 / 时间, 加油, 载具受损, 坠毁的累加与节流落盘, 统计页请求
MOD.Server("Script_Common.FxServer")  # 特效通道: 把粒子, 音效, 动作栏提示发给附近客户端
MOD.Server("Script_Vehicle.VehicleServer")  # 载具实体: 状态容器, 存读档, 物品数据往返, 销毁与掉落
MOD.Server("Script_Weapon.ArrowServer")  # 重弩的原版箭: 生成, 伤害改成原作公式, 禁止拾取 (在 DamageServer 之前, 载具按改后的伤害扣血)
MOD.Server("Script_Vehicle.DamageServer")  # 伤害: 受击, 坠毁爆炸, 岩浆, 碰撞伤害, 修理, 自动回血, 附加碰撞盒 (没有 tick 监听, 由 PhysicsServer 按原作顺序调用)
MOD.Server("Script_Vehicle.SeatServer")  # 座位: 分配与校正, 换座, 上车规则 (潜行交互修理, 满血时请驾驶员下车或打开载具界面), 自动上座, 每 tick 摆放乘客
MOD.Server("Script_Input.InputServer")  # 输入: 驾驶输入校验与超时清零, 换座请求 (在 SeatServer 之后, tick 里先校正座位)
MOD.Server("Script_Vehicle.PhysicsServer")  # 物理: 每 tick 跑通用飞行物理与助推并交给引擎移动, 同步俯仰翻滚 (在 InputServer 之后, 用校验过的输入)
MOD.Server("Script_Vehicle.EngineServer")  # 引擎与燃料: 功率, 燃料消耗与加油, 燃料提示, 同步引擎字段 (在 PhysicsServer 之后, 同原作先物理后引擎)
MOD.Server("Script_Inventory.InventoryServer")  # 载具库存: 放入规则与堆叠上限, 写槽位 (落盘, 功能槽同步), 助推请求
MOD.Server("Script_Inventory.VehicleScreenServer")  # 载具界面: 打开 (单人独占), 界面槽位与载具库存双向同步, 超量退回, 关闭与残留清理
MOD.Server("Script_Weapon.WeaponServer")  # 武器: 开火请求校验 (操作者, 炮塔权限, 射速), 弹药结算, 方向, 开火粒子与声音
MOD.Server("Script_Weapon.BulletServer")  # 子弹: 生成, 每 tick 按原作公式改写速度, 命中伤害, 清理
MOD.Server("Script_Weapon.TinyTntServer")  # 小型 TNT: 逐 tick 物理与引信, 爆炸, 引信同步给渲染
MOD.Server("Script_Items.VehicleItemServer")  # 载具物品: 右键放置载具
MOD.Server("Script_Items.GuideBookServer")  # 说明书: 每个玩家第一次进入存档时赠送一本

""" 客户端工作作用域 """
MOD.Client("Script_Settings.SettingsClient")  # 配置访问层: 世界级配置缓存与本地客户端偏好
MOD.Client("Script_Settings.ExpansionClient")  # 设置页的展开收起动画: 数据表分组的高度与透明度
MOD.Client("Script_Settings.CustomControlEditorClient")  # 自定义控件的编辑界面: 在游戏画面上拖动触屏按钮与 HUD, 调透明度, 大小, 隐藏, 从设置页视频分类打开
MOD.Client("Script_Settings.SettingsScreenClient")  # 设置页: 原生模组设置入口, 按分类浏览与修改配置 (世界级项房主 / OP 可改), 自动或手动保存, 统计
MOD.Client("Script_Common.FxClient")  # 特效通道: 播放原作粒子, 音效, 动作栏提示
MOD.Client("Script_Vehicle.VehicleClient")  # 载具: 服务端同步来的载具字段 (俯仰, 翻滚等), 载具出现时关掉阴影
MOD.Client("Script_Vehicle.SeatClient")  # 座位: 上车朝向对齐载具, 载具转向时视角跟转, 本地玩家座位号
MOD.Client("Script_Vehicle.DamageClient")  # 损坏表现: 损坏与水下粒子, 修理粒子, 受击摇晃衰减 (由 EngineClient 的载具计时器驱动)
MOD.Client("Script_Vehicle.EngineClient")  # 引擎表现: 本端载具的功率模拟, 引擎声与启动音, 螺旋桨转角, 警告计数, 烟雾
MOD.Client("Script_Input.InputClient")  # 输入: 键鼠逻辑按键层, 驾驶输入上报, Ctrl + 数字换座, 开火入口
MOD.Client("Script_Input.GamepadClient")  # 输入: 手柄按键与右扳机模拟油门
MOD.Client("Script_Input.TouchClient")  # 输入: 骑乘时的触屏按钮组, 按自定义控件的布局摆放
MOD.Client("Script_Inventory.VehicleScreenClient")  # 载具界面: 骑乘时物品栏键打开, 关闭通知, 槽框 / 空槽图标 / 锅炉火焰的显隐
MOD.Client("Script_Items.GuideBookClient")  # 说明书: 进入游戏后补建书本 (原版格式的书本物品赶不上引擎建书的时机)
MOD.Client("Script_Render.DyeClient")  # 染色与旗帜: 机身色, 帆布色, 旗帜图案层写进载具的 Molang 变量
MOD.Client("Script_Render.TrailClient")  # 尾迹: 每 tick 记录端点并在相邻记录之间发半透明粒子面片 (由 EngineClient 的载具计时器驱动)
MOD.Client("Script_Weapon.WeaponClient")  # 武器: 本地玩家操作的武器的开火节奏与请求, 冷却, 望远镜, 开火粒子, 子弹与小型 TNT 冒烟
MOD.Client("Script_Weapon.ScopeClient")  # 望远镜瞄准: 锁第一人称, 视野倍率, 原版望远镜遮罩
MOD.Client("Script_Render.CameraClient")  # 相机: 视角记忆, 第三人称后移, 第一人称随载具俯仰翻滚 (由 SeatClient 的逐帧回调驱动)
MOD.Client("Script_Render.PoseClient")  # 乘员姿态: 骑乘的玩家随载具俯仰翻滚倾斜 (由 EngineClient 的载具计时器驱动, 每帧写插值比例)
MOD.Client("Script_Render.AnimVarClient")  # 模型动画变量: 姿态, 螺旋桨, 舵面, 受击摇晃, 损伤染色, 武器显隐与转角 (每 tick 写值, 每帧写插值比例)
MOD.Client("Script_Hud.HudClient")  # HUD: 骑乘时的载具血量心形条与引擎表, 隐藏原版坐骑血条, 按自定义控件的布局摆放 (由 SeatClient 的逐帧回调驱动)
MOD.Client("Script_Hud.FlightHudClient")  # 飞行 HUD 与仪表: 陀螺仪的玻璃 HUD / 迷你 HUD, 6 个机械仪表, 警告提示音 (由 HudClient 的界面逐帧调用)
MOD.Client("Script_Input.MouseFlightClient")  # 鼠标转向与自由视角: 视线引导转向, 准星上移与机头指示, 开关记在客户端偏好 (由 InputClient 的 tick 与 SeatClient 的逐帧回调驱动)
