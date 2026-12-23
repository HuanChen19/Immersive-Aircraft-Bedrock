# -*- coding: utf-8 -*-
"""玩家统计 (原作 C/AircraftStats.java): 飞行距离, 飞行时间, 加的燃料, 载具受到的伤害, 坠毁次数.

只在驾驶员是玩家时由 PhysicsServer / EngineServer / DamageServer 在原作 awardStat 的位置调 Add.
存在玩家存档 (CreateExtraData(玩家) 的 immersive_aircraft_stats). 距离与时间每 tick 都加, 不每 tick 落盘:
有累加后 _SAVE_DELAY 秒统一落盘一次, 玩家退出与打开统计页时补存; 最坏 (崩溃) 丢最近不到 _SAVE_DELAY 秒的累加.
没有玩家驾驶载具时不跑任何逻辑 (计时器只在有未落盘的累加时存在).
"""
from ..QuModLibs.Server import *
from ..Config import Settings as Config

_DATA_KEY = "immersive_aircraft_stats"
_CLIENT_STATS = "Script_Settings.SettingsScreenClient.OnStats"
# 约 100 tick, 同燃料箱消耗中的落盘间隔 (EngineServer._SAVE_INTERVAL)
_SAVE_DELAY = 5.0
_KEYS = tuple(key for key, _ in Config.PLAYER_STATS)

_stats = {}  # 玩家 id -> {统计键: 值}, 第一次用到时读档
_dirty = set()  # 有未落盘累加的玩家
_timer = None


def _Stats(playerId):
    stats = _stats.get(playerId)
    if stats is None:
        saved = compFactory.CreateExtraData(playerId).GetExtraData(_DATA_KEY)
        saved = saved if isinstance(saved, dict) else {}
        stats = dict((key, saved.get(key) if _IsCount(saved.get(key)) else 0) for key in _KEYS)
        _stats[playerId] = stats
    return stats


def _IsCount(value):
    return isinstance(value, (int, long)) and not isinstance(value, bool) and value >= 0


def Add(playerId, key, n):
    """累加一项统计 (原作 player.awardStat).

    :param str key: Config.PLAYER_STATS 里的统计键
    :param int n: 增量
    """
    global _timer
    stats = _Stats(playerId)
    # 封顶在 32 位整数上限, 同原版 StatsCounter.increment
    stats[key] = min(stats[key] + n, 2147483647)
    _dirty.add(playerId)
    if _timer is None:
        _timer = GameComp.AddTimer(_SAVE_DELAY, _SaveAll)


def _Save(playerId):
    if playerId in _dirty:
        _dirty.discard(playerId)
        compFactory.CreateExtraData(playerId).SetExtraData(_DATA_KEY, dict(_stats[playerId]))


def _SaveAll():
    global _timer
    _timer = None
    for playerId in list(_dirty):
        _Save(playerId)


@Listen("PlayerIntendLeaveServerEvent")
def PlayerIntendLeaveServerEvent(args):
    playerId = args["playerId"]
    _Save(playerId)
    _stats.pop(playerId, None)


@AllowCall
@InjectRPCPlayerId
def StatsRequest(playerId):
    """统计页打开: 先补存, 再把该玩家的 5 项统计回给他."""
    _Save(playerId)
    Call(playerId, _CLIENT_STATS, dict(_Stats(playerId)))
