# -*- coding: utf-8 -*-
"""特效通道服务端: 把粒子, 音效, 动作栏提示发给需要的客户端 (客户端播放见 FxClient). 后续块的服务端特效都经此通道."""
import time

from ..QuModLibs.Server import *
from . import MathLogic

# 原作 isWithinParticleRange / 原版粒子生成距离: 32 格
PARTICLE_RANGE = 32.0

_CLIENT_PARTICLE = "Script_Common.FxClient.OnParticle"
_CLIENT_SOUND = "Script_Common.FxClient.OnSound"
_CLIENT_ACTION_BAR = "Script_Common.FxClient.OnActionBar"

# 在线玩家的维度与位置每个 tick (50 ms) 只查一次.
# shortcut: 没有全局的服务端 tick 计数, 按墙钟 40 ms 判断, 卡顿后补跑的几个 tick 可能共用一份; 要精确到 tick 时改成按 tick 计数
_SNAPSHOT_SECONDS = 0.04
_players = {}
_snapshotTime = 0.0


def Players():
    """在线玩家 {id: (维度, 脚底位置, 眼睛位置)}, 同一 tick 内共用一份 (调用方不要改)."""
    global _players, _snapshotTime
    now = time.time()
    if not 0.0 <= now - _snapshotTime < _SNAPSHOT_SECONDS:
        _snapshotTime = now
        _players = {}
        for playerId in serverApi.GetPlayerList():
            posComp = compFactory.CreatePos(playerId)
            _players[playerId] = (compFactory.CreateDimension(playerId).GetEntityDimensionId(), posComp.GetFootPos(), posComp.GetPos())
    return _players


def ForgetPlayers():
    """玩家刚离开, 或刚看到一架载具 (VehicleServer.OnVehicleSeen): 下次重新查, 免得漏掉或多算他."""
    global _snapshotTime
    _snapshotTime = 0.0


@Listen(Events.DelServerPlayerEvent)
def DelServerPlayerEvent(args):
    ForgetPlayers()


def PlayersNear(dimId, pos, radius, eye):
    """同维度且距 pos 小于 radius 的玩家; eye 为真时按眼睛位置 (近似相机) 算, 否则按脚底."""
    result = []
    radiusSqr = radius * radius
    for playerId, (playerDim, footPos, eyePos) in Players().items():
        playerPos = eyePos if eye else footPos
        if playerDim == dimId and playerPos and MathLogic.LengthSqr(MathLogic.Sub(pos, playerPos)) < radiusSqr:
            result.append(playerId)
    return result


def Particle(dimId, name, pos, velocity=(0.0, 0.0, 0.0), count=1):
    """让 32 格内的玩家在同一处生成 count 个原作粒子 (其余参数见 FxClient.PlayParticle)."""
    players = PlayersNear(dimId, pos, PARTICLE_RANGE, True)
    if players:
        MultiClientsCall(players, _CLIENT_PARTICLE, name, tuple(pos), tuple(velocity), count)


def PlayerParticle(playerId, name, pos, velocity=(0.0, 0.0, 0.0)):
    """只让一个玩家生成原作粒子 (原作只在该玩家本机生成的, 如驾驶员的助推火箭); 32 格由客户端判断."""
    Call(playerId, _CLIENT_PARTICLE, name, tuple(pos), tuple(velocity))


def Sound(dimId, name, pos, volume=1.0, pitch=1.0):
    """在世界坐标播放声音: 同原版 level.playSound, 只发给 16 * max(1, 音量) 格内的玩家."""
    players = PlayersNear(dimId, pos, 16.0 * max(1.0, volume), False)
    if players:
        MultiClientsCall(players, _CLIENT_SOUND, name, tuple(pos), volume, pitch)


def ActionBar(playerId, key, args=(), color=""):
    """给一个玩家显示动作栏提示 (参数含义见 FxClient.ShowActionBar)."""
    Call(playerId, _CLIENT_ACTION_BAR, key, list(args), color)
