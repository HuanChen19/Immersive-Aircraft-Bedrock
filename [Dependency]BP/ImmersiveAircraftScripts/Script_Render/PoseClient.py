# -*- coding: utf-8 -*-
"""乘员姿态客户端 (原作 LivingEntityRendererMixin): 坐在本模组载具上的玩家 (本端看得到的, 含本地玩家) 随载具俯仰翻滚倾斜.

基岩骑乘本来就是坐姿, 原作 7 种载具都是坐姿且座位没有朝向, 所以只做倾斜; 非玩家乘客不倾斜.
玩家动画 (Config.PLAYER_ANIMATION, 第三人称且坐在本模组载具上时) 按玩家的 Molang 变量算骨骼角: EngineClient 的载具计时器每 tick 写所乘载具
上一 tick 与这一 tick 的姿态, 每帧写插值比例 (同 AnimVarClient). 载具上有哪些乘客看服务端同步的 seatRiders.

原作 copyEntityData 把乘客身体锁成载具朝向, 头夹在 +-85 度内 (乘客与四轴驾驶员为 +-105, 这里一律 85). 引擎画骑着生物的人时
(不看乘客自己的身体朝向), 视线偏离载具朝向的角度 h 超过 50 度就把身体扭过去, 只留 query.target_y_rotation 给头 (|h| <= 50 时为 h, 之后每度只加 0.25, 到 85 为止, 实测).
动画里 (rel = h - target, 即身体被扭过去的角度):
- root 骨骼 = rotY(rel) * rotX(俯仰) * rotZ(翻滚), 抵消扭身后按载具的轴倾斜. 基岩骨骼按 Rz * Ry * Rx 复合, 这三个角 (a, b, c)
  对应骨骼 (a, -b, -c) (同载具模型的换算).
- head 骨骼的偏航改成 h 夹在 +-85 度内, 直接加在原版头部动画 (已转到视线方向) 上.
"""
import time

from ..QuModLibs.Client import *
from ..Config import Camera as Config
from ..Script_Vehicle import EngineClient, VehicleClient
from . import CameraLogic

_PLAYER = "minecraft:player"

_poses = {}  # 玩家实体 id -> {"vehicle", "comp" (QueryVariable 组件), "prev", "tilt" (已写的两组姿态), "alpha" (已写的插值比例)}
_riders = {}  # 载具实体 id -> 上一 tick 坐在上面的玩家 (集合, 没有时不留)
_animated = {}  # 加过骑乘动画的玩家 -> 渲染器重建成功 (引擎在玩家重新进入视野时自动重加)
_tickTime = 0.0


def _Register():
    query = compFactory.CreateQueryVariable(levelId)
    for name in Config.TILT_VARIABLES:
        query.Register(Config.QUERY_PREFIX + name, 0.0)
        query.Register(Config.QUERY_PREFIX + name + "_prev", 0.0)
    query.Register(Config.QUERY_PREFIX + Config.TILT_ALPHA, -1.0)


def _Players(entityId):
    riders = VehicleClient.Get(entityId, "seatRiders", None)
    # 转发来的同步值只校验过是 dict
    if not isinstance(riders, dict):
        return set()
    return set(rider for rider in riders.values() if isinstance(rider, basestring)
               and compFactory.CreateEngineType(rider).GetEngineTypeStr() == _PLAYER)


def _Tick(entityId, engine):
    """EngineClient.TICK_LISTENERS: 给这架载具上的玩家写载具姿态; 下了车的 (或载具已不在本端) 停掉动画, 免得骑别的坐骑时还按这架载具算."""
    global _tickTime
    players = _Players(entityId) if engine is not None else set()
    # 换到别的载具上且那架先跑到的, 姿态已归那架管
    left = [player for player in _riders.pop(entityId, ()) if player not in players and _poses.get(player, {}).get("vehicle") == entityId]
    for player in left:
        _poses.pop(player)["comp"].Set(Config.QUERY_PREFIX + Config.TILT_ALPHA, -1.0)
    if left and not _poses:
        UnListenForEvent(Events.GameRenderTickEvent, None, _OnPoseFrame)
    if not players:
        return
    _riders[entityId] = players
    _tickTime = time.time()
    tilt = (VehicleClient.Get(entityId, "xRot", 0.0), VehicleClient.Get(entityId, "roll", 0.0),
            compFactory.CreateRot(entityId).GetRot()[1])
    for player in players:
        if not _animated.get(player):
            _Animate(player)
        pose = _poses.get(player)
        if pose is None or pose["vehicle"] != entityId:
            if not _poses:
                ListenForEvent(Events.GameRenderTickEvent, None, _OnPoseFrame)
            pose = _poses[player] = _Start(player, entityId, tilt)
        _Write(pose, pose["tilt"], tilt)


def _Animate(player):
    """给玩家加骑乘姿态动画. 读档时玩家的渲染器可能还没建好, 接口返回 False (实测), 留到下一 tick 再试;
    已加上只差重建时只重试重建, 免得同一动画加两遍."""
    render = compFactory.CreateActorRender(player)
    if player not in _animated:
        key, name = Config.PLAYER_ANIMATION
        condition = "query.is_riding && %s%s >= 0" % (Config.QUERY_PREFIX, Config.TILT_ALPHA)
        if not (render.AddPlayerAnimation(key, name)
                and render.AddPlayerAnimationIntoState("root", "third_person", key, condition)):
            return
    _animated[player] = render.RebuildPlayerRender()


def _Start(player, entityId, tilt):
    return {"vehicle": entityId, "comp": compFactory.CreateQueryVariable(player), "prev": None, "tilt": tilt,
            "alpha": None}


def _Write(pose, prev, tilt):
    """写上一 tick 与这一 tick 的姿态; 两组都没变时不写."""
    if (prev, tilt) != (pose["prev"], pose["tilt"]):
        for name, last, value in zip(Config.TILT_VARIABLES, prev, tilt):
            pose["comp"].Set(Config.QUERY_PREFIX + name + "_prev", last)
            pose["comp"].Set(Config.QUERY_PREFIX + name, value)
        pose["prev"], pose["tilt"] = prev, tilt


def _OnPoseFrame(*_):
    alpha = min(1.0, (time.time() - _tickTime) / CameraLogic.TICK)
    for pose in _poses.values():
        if pose["alpha"] != alpha:
            pose["alpha"] = alpha
            pose["comp"].Set(Config.QUERY_PREFIX + Config.TILT_ALPHA, alpha)


_Register()
EngineClient.TICK_LISTENERS.append(_Tick)
