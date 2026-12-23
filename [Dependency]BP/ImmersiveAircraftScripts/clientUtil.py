# -*- coding: utf-8 -*-
"""客户端通用工具."""
from .QuModLibs.Client import *
from .Script_Vehicle import VehicleLogic

_NO_XP_MODES = (enum.GameType.Creative, enum.GameType.Spectator)


def VehicleId(entityId):
    """实体的载具 id (如 biplane), 不是载具时为 None."""
    return VehicleLogic.VehicleIdOf(compFactory.CreateEngineType(entityId).GetEngineTypeStr())


def HasXpBar():
    """本地玩家的游戏模式有没有经验条."""
    return GameComp.GetPlayerGameType(playerId) not in _NO_XP_MODES
