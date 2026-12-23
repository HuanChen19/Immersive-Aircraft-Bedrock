# -*- coding: utf-8 -*-
"""HUD 客户端 (原作 OverlayRenderer.renderVehicleHealth / renderEngineGauge): 本地玩家骑乘载具时显示载具血量心形条与快捷栏上方的引擎表,
隐藏原版坐骑心形血条; 下车后移除.

界面 [Dependency]RP/ui/immersive_aircraft/vehicle_hud.json (随 F1 隐藏, 跟随原版 HUD 不透明度), 由 SeatClient 的逐帧回调 (FRAME_LISTENERS) 驱动:
引擎帧同原作逐帧推进 (Prompt.md 0.3), 各图只在帧号 / 心形变化时才改. 飞行 HUD 与仪表 (P26) 画在同一界面的画布上 (FlightHudClient).
血量条, 引擎表, 仪表盘, 迷你 HUD 可以自定义位置与透明度 (CustomControlClient), 没自定义的按原版 HUD 自动对齐, 并让开冷汗的体温组与饮水的口渴条
(NeighborClient); 编辑期间整个界面移除.
"""
import time

from ..QuModLibs.Client import *
from ..QuModLibs.UI import ScreenNodeWrapper
from .. import clientUtil
from ..Config import Hud as Config
from ..Script_Input import InputClient
from ..Script_Settings import CustomControlClient, CustomControlLogic, SettingsClient
from ..Script_Vehicle import EngineClient, SeatClient, VehicleClient
from . import FlightHudClient, HudLogic, NeighborClient

_uiReady = False
_screen = None  # 当前的 HudScreen 实例
# 引擎表的启动进度与上一帧时间 (tick), 同原作单例跨骑乘保留; 不显示引擎表时不更新
_bootUp = 0.0
_lastTime = 0.0


class HudScreen(ScreenNodeWrapper):
    def Create(self):
        global _screen
        ScreenNodeWrapper.Create(self)
        self.root = self.GetBaseUIControl("/root")
        self.fills = [[self.GetBaseUIControl(layout[0] + Config.HEART_PATH % i).asImage() for layout in Config.HEALTH_LAYOUTS.values()]
                      for i in range(Config.HEARTS)]
        self.gauge = self.GetBaseUIControl(Config.GAUGE_PATH)
        self.layers = [self.GetBaseUIControl(Config.GAUGE_PATH + "/" + name).asImage() for name in Config.GAUGE_LAYERS]
        # 上次摆放时的 (屏幕尺寸, 血量行, 没有经验条, UI 档案, 自定义布局, 引擎表显示着, 别的模组的控件范围)
        self.placed = None
        self.dashY = 0
        self.gaugeVisible = False
        self.hearts = (None,) * Config.HEARTS
        self.frames = [None] * len(Config.GAUGE_LAYERS)
        self.flight = FlightHudClient.FlightHud(self)
        _screen = self

    def Destroy(self):
        global _screen
        if _screen is self:
            _screen = None
        ScreenNodeWrapper.Destroy(self)

    def Frame(self, entityId):
        self._Health(VehicleClient.Get(entityId, "VehicleHealth", 1.0))
        show = SettingsClient.Get("showHotbarEngineGauge") and clientUtil.VehicleId(entityId) not in Config.NO_ENGINE_GAUGE
        if show != self.gaugeVisible:
            self.gaugeVisible = show
            self.gauge.SetVisible(show)
        self._Layout()
        if show:
            self._Gauge(entityId)
        self.flight.Frame(entityId, self.dashY)

    def _Layout(self):
        row = SettingsClient.Get("healthBarRow")
        # 隐藏坐骑血条后原版气泡条就画在第 0 行 (P25 实测), 气泡显示 (氧气不满) 时让开一行
        if row == 0 and GameComp.GetCurrentAirSupply(playerId) < GameComp.GetMaxAirSupply(playerId):
            row = 1
        placed = (tuple(self.root.GetSize()), row, not clientUtil.HasXpBar(), CustomControlClient.Profile(), CustomControlClient.ActiveLayout(),
                  self.gaugeVisible, NeighborClient.Measure())
        if placed != self.placed and min(placed[0]) > 0:
            self.placed = placed
            self._Place(*placed)

    def _Place(self, screenSize, row, noXp, profile, custom, gaugeVisible, neighbors):
        """摆放各控件: 只在 _Layout 的 placed 变化时调用."""
        def Move(target, layout):
            """(没自定义时的左上角, 现在的左上角, 透明度)."""
            entry = CustomControlLogic.Entry(custom, target)
            default = HudLogic.DefaultRect(target, screenSize, layout, row, noXp, neighbors, gaugeVisible)
            return default[0], CustomControlLogic.Rect(entry, default, screenSize)[0], entry["opacity"]

        def PlaceAnchored(path, anchor, target, layout):
            _, position, opacity = Move(target, layout)
            origin = HudLogic.AnchorPoint(anchor, screenSize)
            control = self.GetBaseUIControl(path)
            control.SetPosition((position[0] - origin[0], position[1] - origin[1]))
            control.SetAlpha(opacity)

        # 显示哪一排心形由原版绑定决定, 三排都摆好
        for layout, (path, anchor, _, _) in Config.HEALTH_LAYOUTS.items():
            PlaceAnchored(path + "/hearts", anchor, "health", layout)
        layout = profile or "classic"
        PlaceAnchored(Config.GAUGE_PATH, Config.GAUGE_ANCHOR, "gauge", layout)
        for target in Config.CANVAS_TARGETS:
            default, position, opacity = Move(target, layout)
            self.flight.canvas.Place(target, (position[0] - default[0], position[1] - default[1]), opacity)
        self.dashY = HudLogic.DashY(screenSize, layout, row, noXp, neighbors, gaugeVisible)

    def _Health(self, health):
        hearts = HudLogic.Hearts(health)
        if hearts == self.hearts:
            return
        for i, (old, new) in enumerate(zip(self.hearts, hearts)):
            if old == new:
                continue
            for image in self.fills[i]:
                if new is not None:
                    image.SetSpriteUV(Config.HEART_UV[new])
                if (old is None) != (new is None):
                    image.SetVisible(new is not None)
        self.hearts = hearts

    def _Gauge(self, entityId):
        """原作 renderAircraftGui (C/client/OverlayRenderer.java:101-149)."""
        global _bootUp, _lastTime
        now = time.time() * 20.0  # 原作用游戏时间 + tickDelta
        delta, _lastTime = now - _lastTime, now
        power = EngineClient.EnginePower(entityId)
        target = VehicleClient.Get(entityId, "engineTarget", 0.0)
        engine = EngineClient.GetEngine(entityId)
        rotation = engine["engineRotation"].GetSmooth(EngineClient.TickAlpha()) if engine else 0.0
        _bootUp, frame = HudLogic.EngineFrame(_bootUp, delta, target > 0 and power > 0.001, rotation)
        for i, f in enumerate((frame, HudLogic.PowerFrame(power), HudLogic.PowerFrame(target))):
            if f != self.frames[i]:
                self.frames[i] = f
                self.layers[i].SetSpriteUV(HudLogic.FrameUV(f))


def _OnHudFrame(entityId, dt, rot):
    """SeatClient.FRAME_LISTENERS: 骑乘中每帧刷新 (界面没建好时先建, 含骑乘中读档); 下车后的那一帧移除并恢复原版坐骑血条.
    自定义控件的编辑界面开着时移除, 关掉后重新建."""
    global _screen
    if entityId is None:
        if _screen:
            _screen.SetRemove()
        clientApi.HideHorseHealthGui(False)
        FlightHudClient.Stop()
        return
    if CustomControlClient.IsEditing():
        if _screen:
            _screen.SetRemove()
            _screen = None
        return
    if _screen is None:
        if not _uiReady or HudScreen.getUiNode():
            return
        HudScreen.createUI()
        clientApi.HideHorseHealthGui(True)
        if _screen is None:
            return
    _screen.Frame(entityId)


@Listen(Events.UiInitFinished)
def UiInitFinished(args):
    global _uiReady
    HudScreen.registerUI(uiScreenDef="immersive_aircraft_vehicle_hud.main")
    _uiReady = True
    # 兜底: 骑乘中重载脚本时走不到下车那一帧, 原版坐骑血条可能还隐藏着
    if not InputClient.Vehicle():
        clientApi.HideHorseHealthGui(False)


SeatClient.FRAME_LISTENERS.append(_OnHudFrame)
