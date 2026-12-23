# -*- coding: utf-8 -*-
"""望远镜瞄准的本地效果 (原作 ClientMain 的 isZooming, AbstractClientPlayerMixin 的视野倍率, 原版 Gui.renderSpyglassOverlay):
进入时记下视角, 锁定第一人称, 视野乘 Config.SCOPE_FOV, 显示原版望远镜遮罩; 退出时解锁并还原视角与视野, 移除遮罩.

是否在瞄准由 WeaponClient 每 tick 判断后调用 SetScoping. 遮罩 [Dependency]RP/ui/immersive_aircraft/scope.json: 居中的正方形, 边长 =
屏幕高 * scopeScale, 四周涂黑; scopeScale 从 0.5 增长到 1.125 由 JSON UI 的 size 动画逐帧完成 (见该文件).
"""
from ..QuModLibs.Client import *
from ..QuModLibs.UI import ScreenNodeWrapper
from ..Config import Weapon as Config

_FIRST_PERSON = 0
_UNLOCK = -1

_viewComp = compFactory.CreatePlayerView(playerId)
_uiReady = False
_perspective = None  # 瞄准中为进入瞄准前的视角, 否则为 None


class ScopeScreen(ScreenNodeWrapper):
    pass


@Listen(Events.UiInitFinished)
def UiInitFinished(args):
    """注册遮罩界面; 视野倍率复位, 解除视角锁定 (兜底: 瞄准中重载脚本时视角锁定会留在引擎里 (实测), 瞄准前的视角已丢失)."""
    global _uiReady
    ScopeScreen.registerUI(uiScreenDef="immersive_aircraft_scope.main")
    _uiReady = True
    _viewComp.SetPlayerFovScale(1.0)
    _viewComp.LockPerspective(_UNLOCK)


def Scoping():
    """正在望远镜瞄准 (视野乘着 Config.SCOPE_FOV)."""
    return _perspective is not None


def Perspective():
    """不算瞄准锁定的视角: 瞄准中为退出瞄准时要还原的视角 (CameraClient 的视角记忆用)."""
    return _viewComp.GetPerspective() if _perspective is None else _perspective


def SetPerspective(perspective):
    """切换视角; 瞄准中第一人称被锁, 改为退出瞄准时还原到它."""
    global _perspective
    if _perspective is None:
        _viewComp.SetPerspective(perspective)
    else:
        _perspective = perspective


def SetScoping(scoping):
    """进入 / 退出瞄准; 状态没变时什么都不做."""
    global _perspective
    if scoping == (_perspective is not None):
        return
    if scoping:
        _perspective = _viewComp.GetPerspective()
        _viewComp.LockPerspective(_FIRST_PERSON)
        _viewComp.SetPlayerFovScale(Config.SCOPE_FOV)
        if _uiReady and not ScopeScreen.getUiNode():
            ScopeScreen.createUI()
    else:
        _viewComp.LockPerspective(_UNLOCK)
        _viewComp.SetPerspective(_perspective)
        _viewComp.SetPlayerFovScale(1.0)
        ScopeScreen.removeClsUI()
        _perspective = None
