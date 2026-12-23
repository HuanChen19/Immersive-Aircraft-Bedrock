# -*- coding: utf-8 -*-
"""HUD 的纯公式 (原作 C/client/OverlayRenderer.java:80-149) 与各控件没自定义时的位置, 不依赖引擎接口, 可离线自检 (.AGENT/tests/test_p25.py)."""
import math

from ..Config import Hud as Config
from ..Script_Common import MathLogic
from . import IndicatorLogic

_NO_NEIGHBORS = {}


def AnchorPoint(anchor, screenSize):
    """vehicle_hud.json 里 0x0 锚点面板的全屏坐标."""
    return anchor[0] * screenSize[0], anchor[1] * screenSize[1]


def _Overlaps(a, b):
    """两个 (左, 上, 宽, 高) 有没有重叠, 只碰边不算."""
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _Lift(rect, obstacles):
    """(左, 上, 宽, 高) 往上让开所有障碍后的上缘."""
    left, top, width, height = rect
    for obstacle in sorted(obstacles, key=lambda other: other[1], reverse=True):
        if _Overlaps((left, top, width, height), obstacle):
            top = obstacle[1] - height
    return top


def _HealthPos(screenSize, layout, row, neighbors):
    """心形排的左上角; 与饮水的口渴条重叠时挪到它外侧, 行距同原版."""
    _, anchor, (x, y), step = Config.HEALTH_LAYOUTS[layout]
    left, top = AnchorPoint(anchor, screenSize)
    left, top = left + x, top + y + step * row * Config.ROW_STEP
    thirst = neighbors.get("thirst")
    if thirst and _Overlaps((left, top) + Config.HEALTH_SIZE, thirst):
        gap = Config.ROW_STEP - Config.HEALTH_SIZE[1]
        top = thirst[1] - gap - Config.HEALTH_SIZE[1] if step < 0 else thirst[1] + thirst[3] + gap
    return left, top


def DashY(screenSize, layout, row, noXp=False, neighbors=_NO_NEIGHBORS, gauge=True):
    """迷你 HUD 的基线: 经典 UI 在血量条上方 10 (原作); 口袋 UI 的血量在右上角, 按原作相对快捷栏的位置, 不随血量行.
    被别的模组的控件或让位后的引擎表挡住时再往上. 参数同 DefaultRect."""
    health = _HealthPos(screenSize, "classic", 0, _NO_NEIGHBORS) if layout == "pocket" else _HealthPos(screenSize, layout, row, neighbors)
    dashY = int(health[1]) - 10
    corner, size = IndicatorLogic.MiniBox(int(screenSize[0]), dashY)
    obstacles = neighbors.values()
    if gauge:
        obstacles.append(sum(DefaultRect("gauge", screenSize, layout, row, noXp, neighbors), ()))
    return dashY - int(math.ceil(corner[1] - _Lift(corner + size, obstacles)))


def DefaultRect(target, screenSize, layout, row, noXp, neighbors=_NO_NEIGHBORS, gauge=True):
    """HUD 控件没自定义时的 (左上角, 尺寸), 全屏坐标 (原点屏幕左上角).

    :param target: health / gauge / dials / mini
    :param layout: 原版 HUD 布局, Config.HEALTH_LAYOUTS 的键
    :param row: 血量行 (healthBarRow, 含气泡让行)
    :param noXp: 没有经验条的模式
    :param neighbors: 别的模组的控件显示着的范围 {Config.NEIGHBORS 的键: (左, 上, 宽, 高)}, 血量条, 引擎表, 迷你 HUD 让开它们
    :param gauge: 引擎表显示着, 迷你 HUD 也要让开它的默认位置 (玩家把它拖走了也照样留着, 编辑界面的预览同此)
    """
    if target == "health":
        return _HealthPos(screenSize, layout, row, neighbors), Config.HEALTH_SIZE
    if target == "gauge":
        left, top = AnchorPoint(Config.GAUGE_ANCHOR, screenSize)
        x, y = Config.GAUGE_POS
        size = (Config.GAUGE_FRAME_SIZE,) * 2
        corner = (left + x, top + y + (Config.GAUGE_NO_XP_OFFSET if noXp else 0))
        return (corner[0], _Lift(corner + size, neighbors.values())), size
    width, height = (int(length) for length in screenSize)
    return IndicatorLogic.MiniBox(width, DashY(screenSize, layout, row, noXp, neighbors, gauge)) if target == "mini" else \
        IndicatorLogic.DialsBox(width, height)


def Hearts(health):
    """原作 renderAircraftHealth: 10 个心位 (下标 0 为最右一颗) 各自的前景: "full", "half" 或 None (只有空心底图).

    :param float health: 载具生命 0..1
    """
    # 原作 float 运算: getHealth() * 10 * 2, 双精度会把 0.9000000000000001 之类算成多出半颗
    points = int(math.ceil(MathLogic.Float32(MathLogic.Float32(health) * Config.HEARTS) * 2))
    return tuple("full" if i * 2 + 1 < points else "half" if i * 2 + 1 == points else None for i in range(Config.HEARTS))


def FrameUV(frame):
    """引擎表 5x5 帧图集里第 frame 帧的左上角 UV (像素)."""
    return ((frame % Config.GAUGE_COLUMNS) * Config.GAUGE_FRAME_SIZE, (frame // Config.GAUGE_COLUMNS) * Config.GAUGE_FRAME_SIZE)


def PowerFrame(value):
    """功率帧 / 目标帧: (int)((1 - 值) * 10 + 10.5), 值 1 为帧 10, 0 为帧 20."""
    return int((1.0 - value) * 10 + 10.5)


def EngineFrame(bootUp, delta, running, rotation):
    """原作引擎帧 (逐帧调用): 运行中先放启动动画 (帧 0..5), 之后按螺旋桨转角循环帧 5..10; 停止后放熄火动画 (帧 10..20), 最后停在 20.

    :param float bootUp: 启动进度 0..1 (跨帧保留)
    :param float delta: 距上次调用的 tick 数
    :param bool running: 引擎目标 > 0 且功率 > 0.001
    :param float rotation: engineRotation 的帧插值
    :return: (新的 bootUp, 帧号)
    """
    # bootUp 在原作是 float: 双精度下 1 - 0.1 后 (1 - bootUp) * 10 落在 0.99999 而少一帧
    if running:
        if bootUp < 1.0:
            bootUp = MathLogic.Float32(min(1.0, bootUp + delta * 0.2))
            return bootUp, int(bootUp * 5)
        # Java 的 % 对负数取负余数 (转角可能为负)
        return bootUp, 5 + int(math.fmod(int(rotation / 20.0 * 30), 6))
    if bootUp > 0.0:
        bootUp = MathLogic.Float32(max(0.0, bootUp - delta * 0.1))
        return bootUp, 10 + int((1.0 - bootUp) * 10)
    return bootUp, 20
