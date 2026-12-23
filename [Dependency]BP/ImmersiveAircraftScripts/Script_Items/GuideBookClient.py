# -*- coding: utf-8 -*-
"""说明书补建: 引擎在加载脚本时就建书并检查书本物品是否存在, 原版格式的物品那时还没注册到客户端, 建书会失败, 所以进入游戏后再建一次."""
from ..QuModLibs.Client import *

# BP/customBooks 下的文件夹名
_GUIDE = "immersive_aircraft_guide"


@Listen(Events.UiInitFinished)
def UiInitFinished(args):
    bookManager = clientApi.GetBookManager()
    if not bookManager.GetBookInstance(_GUIDE):
        # 文档没列的方法, 引擎更新后要复测; 会扫描全部行为包, 别的模组已建好的书保持不变
        bookManager.CreateBooks({})
