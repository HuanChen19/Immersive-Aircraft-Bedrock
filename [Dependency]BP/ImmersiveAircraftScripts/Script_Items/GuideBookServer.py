# -*- coding: utf-8 -*-
"""说明书赠送: 每个玩家第一次进入存档时得到一本 (原作没有). 书本内容在 BP/customBooks, 由引擎按物品 id 打开."""
from ..QuModLibs.Server import *
from .. import serverUtil

_BOOK = "immersive_aircraft:instruction_book"
# 玩家存档里的标记: 已经赠送过
_DATA_KEY = "immersive_aircraft_guide_given"


@Listen("ClientLoadAddonsFinishServerEvent")
def ClientLoadAddonsFinishServerEvent(args):
    playerId = args["playerId"]
    extraData = compFactory.CreateExtraData(playerId)
    if extraData.GetExtraData(_DATA_KEY):
        return
    serverUtil.GiveItems(playerId, [{"newItemName": _BOOK, "newAuxValue": 0, "count": 1}])
    extraData.SetExtraData(_DATA_KEY, True)
