# -*- coding: utf-8 -*-
"""触屏按钮默认布局的纯计算 (HUD 与自定义控件编辑界面共用, 不依赖引擎)."""
from ..Config import Touch as Config


def DefaultRect(name, screenSize, scheme):
    """没自定义的按钮的 (左上角, 尺寸), 全屏坐标: 与原版触屏按钮等大, 整组排在原版右侧按钮旁边.

    :param str scheme: 原版触控的控制模式 (Config.NATIVE_SCALES 的键)
    """
    size = screenSize[1] * Config.NATIVE_SIZE * Config.NATIVE_SCALES[scheme]
    position = []
    for axis, (ratio, sizes, gaps) in enumerate(Config.DEFAULT_CORNERS[scheme]):
        behind = max(cell[axis] for cell in Config.DEFAULT_CELLS.values()) - Config.DEFAULT_CELLS[name][axis]
        position.append(screenSize[axis] * ratio + size * (sizes - 1 - behind) + Config.BUTTON_GAP * (gaps - behind))
    return tuple(position), (size, size)
