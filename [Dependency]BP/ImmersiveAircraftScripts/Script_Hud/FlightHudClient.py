# -*- coding: utf-8 -*-
"""飞行 HUD 与仪表客户端 (原作 OverlayRenderer.renderOverlay 的升级 HUD 部分, C/client/OverlayRenderer.java:38-61).

所乘载具装电子陀螺仪 (hud 属性合计为 0) 时画飞行 HUD: 第一人称玻璃 HUD, 否则血量条上方的迷你 HUD; 装高级陀螺仪 (dials 为 0) 时画右下角
6 个仪表. 绘制照搬原作 (IndicatorLogic), 画在 HudClient 界面的画布上 (CanvasClient), 由 HudScreen.Frame 逐帧调用;
随 F1 隐藏时同原作整段不跑 (不推进帧计数, 不播提示音).

原作读的是 tick 级的值: 载具这一 tick 与上一 tick 的姿态 (getYRot / yRotO 等), 玩家这一 tick 开始时的朝向 (xRotO / yRotO);
所乘载具的计时器每 tick 记一次 (_Tick), 每帧之间不插值.
"""
from ..QuModLibs.Client import *
from ..Config import Aircraft as AircraftConfig
from ..Script_Common import FxClient
from ..Script_Inventory import InventoryClient
from ..Script_Render import CameraClient
from ..Script_Vehicle import EngineClient, PhysicsLogic, VehicleClient, VehicleLogic
from . import CanvasClient, IndicatorLogic

_rotComp = compFactory.CreateRot(playerId)
_viewComp = compFactory.CreatePlayerView(playerId)

_vehicle = None  # 正在画 HUD 的载具
_samples = {}  # {"last": 上一 tick 的 _Sample, "current": 这一 tick 的}
_aircraft = IndicatorLogic.Aircraft()


def _Sample(entityId, vehicleId):
    rot = _rotComp.GetRot()
    upgrades = VehicleLogic.UpgradeItems(vehicleId, InventoryClient.Inventory(entityId))
    return {"yaw": compFactory.CreateRot(entityId).GetRot()[1], "pitch": VehicleClient.Get(entityId, "xRot", 0.0),
            "roll": VehicleClient.Get(entityId, "roll", 0.0),
            # 骑乘第一人称时玩家俯仰读数含相机叠加的载具俯仰 (P23), 原作读的是玩家自己的
            "player": (rot[0] - CameraClient.AppliedPitch(), rot[1]),
            "hud": VehicleLogic.GetStat(vehicleId, "hud", upgrades) == 0,
            "dials": VehicleLogic.GetStat(vehicleId, "dials", upgrades) == 0}


def _Tick(entityId, engine):
    """EngineClient.TICK_LISTENERS: 所乘载具每 tick 记下姿态, 玩家朝向与开关 (升级槽由服务端同步)."""
    if entityId == _vehicle and engine is not None:
        current = _Sample(entityId, engine["vehicleId"])
        _samples.update(last=_samples.get("current", current), current=current)


def Stop():
    """下车: 不再采样."""
    global _vehicle
    _vehicle = None
    _samples.clear()


class FlightHud(object):
    """HudScreen 上的飞行 HUD 与仪表."""

    def __init__(self, screen):
        self.root = screen.GetBaseUIControl("/root")
        self.canvas = CanvasClient.CanvasPanel(screen)

    def Frame(self, entityId, dashY):
        """原作 renderOverlay: 隐藏 HUD 时直接返回; 帧计数 +1; 装了任一陀螺仪时更新 6 个指示器, 再按开关画 HUD 与仪表.

        :param dashY: 迷你 HUD 没自定义时的基线 (HudLogic.DashY)
        """
        global _vehicle
        if entityId != _vehicle:
            _vehicle = entityId
            _samples.clear()
        if not self.root.GetVisible():
            return
        IndicatorLogic.NextFrame()
        self.canvas.Clear()
        engine = EngineClient.GetEngine(entityId)
        pos = compFactory.CreatePos(entityId).GetFootPos()
        if engine is None or pos is None:
            return self.canvas.Apply()
        if not _samples:
            current = _Sample(entityId, engine["vehicleId"])
            _samples.update(last=current, current=current)
        last, current = _samples["last"], _samples["current"]
        if not (current["hud"] or current["dials"]):
            return self.canvas.Apply()
        aircraft = _aircraft
        aircraft.speedVector = PhysicsLogic.SpeedVector(engine)
        aircraft.xRot, aircraft.xRotO = current["pitch"], last["pitch"]
        aircraft.yRot, aircraft.yRotO = current["yaw"], last["yaw"]
        aircraft.roll, aircraft.prevRoll = current["roll"], last["roll"]
        aircraft.y = pos[1]
        aircraft.enginePower = EngineClient.EnginePower(entityId)
        aircraft.mainWarning, aircraft.mslWarning = engine["mainWarning"], engine["mslWarning"]
        aircraft.cautions = engine["cautions"]
        sounds = IndicatorLogic.Update(aircraft)
        if sounds:
            center = (pos[0], pos[1] + AircraftConfig.SIZES[engine["vehicleId"]][1] * 0.5, pos[2])
            for name, pitch in sounds:
                FxClient.PlaySound(name, center, 1.0, pitch)
        width, height = (int(v) for v in self.root.GetSize())
        if current["hud"]:
            # 玩家的 xRotO / yRotO 是这一 tick 开始时的朝向, 载具的 yRotO 是上一 tick 的姿态 (同为这一 tick 开始时)
            IndicatorLogic.RenderAircraftHUD(self.canvas.groups, width, height, current["player"], aircraft,
                                             _viewComp.GetPerspective() == 0, dashY)
        if current["dials"]:
            IndicatorLogic.RenderAircraftDials(self.canvas.groups, width, height)
        self.canvas.Apply()


EngineClient.TICK_LISTENERS.append(_Tick)
