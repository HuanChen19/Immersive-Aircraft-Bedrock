# -*- coding: utf-8 -*-
"""特效通道客户端: 播放粒子, 音效, 动作栏提示. 服务端经 FxServer 通知, 客户端本地逻辑直接调用同名函数."""
from ..QuModLibs.Client import *
from ..Script_Settings import SettingsClient, SettingsLogic
from . import MathLogic, TextLogic

# 原版 LevelRenderer.addParticle: 距相机超过 32 格的粒子不生成
_PARTICLE_RANGE_SQR = 1024.0
# RP/particles/immersive_aircraft/<名>.json
PARTICLES = frozenset(["smoke", "small_flame", "bubble", "splash", "composter", "firework"])
# 服务端一次最多要求生成几个 (防伪造)
_MAX_COUNT = 16

_particleComp = compFactory.CreateParticleSystem(None)
_cameraComp = compFactory.CreateCamera(levelId)
_audioComp = compFactory.CreateCustomAudio(levelId)


def InParticleRange(pos):
    """距相机 32 格内 (原作 isWithinParticleRange); 相机取眼睛位置, 见移植偏差."""
    camera = _cameraComp.GetPosition()
    return not camera or MathLogic.LengthSqr(MathLogic.Sub(pos, camera)) <= _PARTICLE_RANGE_SQR


def PlayParticle(name, pos, velocity=(0.0, 0.0, 0.0)):
    """生成一个原作粒子.

    :param str name: PARTICLES 之一
    :param pos: 世界坐标
    :param velocity: 原作 addParticle 的速度参数 (格 / tick), 各粒子的用法同原作粒子类
    :return: 是否生成
    """
    if not InParticleRange(pos):
        return False
    return EmitParticle(name, pos, (("variable.vx", velocity[0]), ("variable.vy", velocity[1]), ("variable.vz", velocity[2])))


def EmitParticle(name, pos, variables):
    """不判 32 格范围, 写入发射器变量后手动发射一个粒子 (粒子 JSON 用 emitter_rate_manual).

    :param str name: RP/particles/immersive_aircraft/<名>.json
    :param pos: 世界坐标
    :param variables: ((变量名, 数值), ...), 变量要在粒子 JSON 的 creation_expression 里先赋初值
    :return: 是否生成
    """
    parId = _particleComp.Create("immersive_aircraft:" + name, tuple(pos), (0, 0, 0))
    if not parId:
        return False
    # 手动发射: 先写变量再发射, 不依赖引擎何时结算发射
    for key, value in variables:
        _particleComp.SetVariable(parId, key, float(value))
    return _particleComp.EmitManually(parId)


def PlaySound(name, pos, volume=1.0, pitch=1.0):
    """在世界坐标播放一次声音事件, 响度再乘设置页里它所属的音量项 (0 时不播).

    网易接口距本地玩家超过 16 格不播, 所以音量大于 1 扩大的范围无效 (见 AGENTS.md 移植偏差); 响度不超过 1.

    :param str name: 声音事件名 (如 immersive_aircraft.repair)
    :param float pitch: 原作音调, 原版声音引擎把它限制在 [0.5, 2]
    :return: 播放 id; 失败时为负数错误码字符串; 静音时为 None
    """
    volume = SettingsLogic.SoundVolume(name, MathLogic.Clamp(volume, 0.0, 1.0), SettingsClient.Get)
    if volume <= 0.0:
        return None
    return _audioComp.PlayCustomMusic(name, tuple(pos), volume, MathLogic.Clamp(pitch, 0.5, 2.0), False, None)


def ShowActionBar(key, args=(), color=""):
    """在物品栏上方显示提示 (原作 displayClientMessage(..., true)).

    :param str key: zh_CN.lang 的键
    :param args: 填进 %s 的参数
    :param str color: 颜色格式码前缀 (如 "§c"), 默认不着色
    """
    # SetTipMessage 把单个 % 吞掉, 要写成 %% 才显示 (实测)
    text = TextLogic.FormatTranslation(GameComp.GetChinese(key), args).replace("%", "%%")
    return GameComp.SetTipMessage(TextLogic.ToUtf8(color) + text)


# 以下由服务端调用. QuMod 允许客户端经服务端转发调用别的客户端, 所以参数先校验再用.


@AllowCall
def OnParticle(name, pos, velocity, count=1):
    if name in PARTICLES and MathLogic.IsVec3(pos) and MathLogic.IsVec3(velocity) and isinstance(count, int):
        for _ in range(min(count, _MAX_COUNT)):
            PlayParticle(name, pos, velocity)


@AllowCall
def OnSound(name, pos, volume, pitch):
    if isinstance(name, basestring) and MathLogic.IsVec3(pos) and MathLogic.IsFinite(volume) and MathLogic.IsFinite(pitch):
        PlaySound(name, pos, volume, pitch)


@AllowCall
def OnActionBar(key, args, color):
    if isinstance(key, basestring) and isinstance(args, (list, tuple)) and isinstance(color, basestring):
        ShowActionBar(key, args, color)
