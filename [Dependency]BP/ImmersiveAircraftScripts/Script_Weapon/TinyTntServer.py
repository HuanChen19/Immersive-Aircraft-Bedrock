# -*- coding: utf-8 -*-
"""小型 TNT 服务端 (原作 C/entity/bullet/TinyTNT.java, 继承原版 PrimedTnt): 生成, 逐 tick 物理与引信, 爆炸.

物理同载具 (PhysicsServer): 每 tick 把速度 SetMotion 给引擎, 引擎做方块碰撞; 碰撞结果在下一 tick 开头由位移得出
(PhysicsLogic.Collide), 公式在 WeaponLogic.TinyTnt*. 引信经实体的 mark_variant 同步给客户端 (渲染控制器的闪白与动画的放大读
query.mark_variant), 冒烟在客户端 (WeaponClient). 水流推力 (updateInWaterStateAndDoFluidPushing) 不复刻, 同载具.
"""
from ..QuModLibs.Server import *
from .. import serverUtil
from ..Config import Weapon as Config
from ..Script_Common import MathLogic
from ..Script_Settings import SettingsServer
from ..Script_Vehicle import PhysicsLogic
from . import WeaponLogic

# 实体 id -> 物理状态 (键同载具物理: deltaMovement, movement, prediction, onGround, horizontalCollision, verticalCollision)
# 加 fuse 引信, started 收到过 tick
_tnts = {}

serverApi.AddEntityTickEventWhiteList(Config.TINY_TNT)


def Spawn(dim, pos, velocity, fuse=Config.TNT_FUSE):
    """BombBay.getBullet 的小型 TNT: 在 pos 生成, 初速度 velocity, 引信 fuse (原作 80)."""
    tntId = System.CreateEngineEntityByTypeStr(Config.TINY_TNT, tuple(pos), (0.0, 0.0), dim)
    if tntId:
        _Track(tntId, tuple(pos), tuple(velocity), fuse)


def _Track(tntId, pos, velocity, fuse):
    state = {"fuse": fuse, "deltaMovement": velocity, "movement": None, "prediction": None, "onGround": False,
             "horizontalCollision": False, "verticalCollision": False, "started": False}
    _tnts[tntId] = state
    compFactory.CreateEntityDefinitions(tntId).SetMarkVariant(fuse)
    _Move(tntId, state, pos)


def _Move(tntId, state, pos):
    """TinyTNT.tick 位移之前的部分, 再交给引擎移动 (同 PhysicsServer._Move)."""
    WeaponLogic.TinyTntBeforeMove(state)
    velocity = state["deltaMovement"]
    compFactory.CreateActorMotion(tntId).SetMotion(velocity)
    state["movement"] = velocity
    state["prediction"] = MathLogic.Add(pos, velocity)


@Listen(Events.EntityTickServerEvent)
def EntityTickServerEvent(args):
    """引擎已按上次写的速度移动: 补做 move 之后的碰撞, TinyTNT.tick 的其余部分, 再开始下一 tick 的位移."""
    tntId = args["entityId"]
    state = _tnts.get(tntId)
    if state is None:
        return
    pos = compFactory.CreatePos(tntId).GetFootPos()
    # 生成后第一次 tick 时引擎可能还没移动它 (投射物实测如此): 这一 tick 不算, 照原样再写一次速度
    if not state["started"]:
        state["started"] = True
        if MathLogic.LengthSqr(MathLogic.Sub(pos, MathLogic.Sub(state["prediction"], state["movement"]))) < 1e-10:
            compFactory.CreateActorMotion(tntId).SetMotion(state["movement"])
            return
    PhysicsLogic.Collide(state, pos)
    if WeaponLogic.TinyTntAfterMove(state):
        _Explode(tntId, pos)
        return
    compFactory.CreateEntityDefinitions(tntId).SetMarkVariant(state["fuse"])
    _Move(tntId, state, pos)


def _Explode(tntId, pos):
    """PrimedTnt.explode: 在 getY(0.0625) 处爆炸, 威力 4; 只有 weaponsAreDestructive 开时破坏方块 (原作 TNT 交互, 不看 mobGriefing).
    原作先移除再爆炸; 这里先爆炸再移除, 网易爆炸接口要来源实体还在."""
    del _tnts[tntId]
    serverUtil.Explode(tntId, (pos[0], pos[1] + Config.TNT_HEIGHT * Config.TNT_EXPLOSION_Y, pos[2]), Config.TNT_POWER, False,
                       SettingsServer.Get("weaponsAreDestructive"))
    DestroyEntity(tntId)


@Listen(Events.AddEntityServerEvent)
def AddEntityServerEvent(args):
    # 随区块从存档加载的 (或命令生成的) 小型 TNT: 下一帧按存在 mark_variant 里的引信接着烧, 速度从 0 起 (原作速度也存档)
    if args["engineTypeStr"] == Config.TINY_TNT:
        GameComp.AddTimer(0.0, _Adopt, args["id"])


def _Adopt(tntId):
    if tntId not in _tnts:
        pos = compFactory.CreatePos(tntId).GetFootPos()
        if pos is not None:
            _Track(tntId, tuple(pos), (0.0, 0.0, 0.0), compFactory.CreateEntityDefinitions(tntId).GetMarkVariant())


@Listen(Events.EntityRemoveEvent)
def EntityRemoveEvent(args):
    _tnts.pop(args["id"], None)


@Listen(Events.ChunkAcquireDiscardedServerEvent)
def ChunkAcquireDiscardedServerEvent(args):
    for entityId in args["entities"]:
        _tnts.pop(entityId, None)
