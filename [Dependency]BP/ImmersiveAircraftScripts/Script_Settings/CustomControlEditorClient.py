# -*- coding: utf-8 -*-
"""自定义控件的编辑界面 ([Dependency]RP/ui/immersive_aircraft/custom_control.json): 在真实游戏画面上拖动触屏按钮, 血量条, 引擎表, 仪表盘与
迷你 HUD 的预览, 调透明度; 触屏按钮还能调大小与隐藏.

- Open(): 由设置页调用; 设置页出栈后, 这里分帧逐层关掉下面的原生菜单, 回到 HUD 再打开界面;
- 只编辑打开时 UI 档案 (经典 / 口袋) 的布局, 改的是副本; "完成" 交回全部布局, 返回交回 None, 存不存由设置页决定;
- 不论骑不骑载具, 自定义控件的开关开不开, 都画全部控件的预览; 与实际 HUD 共用位置计算, 界面模板与画布, 实际 HUD 在编辑期间隐藏;
- 点控件选中, 按住拖动改位置 (限制在安全区内), 方向按钮每次移 1 像素; 点空白或返回取消选中, 没选中时返回退出.
  拖动: 触屏用按钮的触摸移动回调; PC 上按钮不发移动回调, 按住期间每帧读鼠标位置, 按按下时的 UI 坐标换算位移.
"""
from ..QuModLibs.Client import *
from ..QuModLibs.UI import ScreenNodeWrapper
from .. import clientUtil
from ..Config import CustomControl as Config
from ..Config import Hud as HudConfig
from ..Config import Touch as TouchConfig
from ..Script_Common import FxClient, TextLogic
from ..Script_Hud import CanvasClient, HudLogic, IndicatorLogic, NeighborClient
from ..Script_Input import TouchClient, TouchLogic
from ..Script_Vehicle import EngineLogic
from . import CustomControlClient, CustomControlLogic
from .OreCustomUI.ControlAnimations import OreControlAnimations

ViewBinder = clientApi.GetViewBinderCls()

_BINDING = "#immersive_aircraft_custom_control."
_TOOLBAR = Config.SAFE_PATH + "/toolbar"
_SLIDER = _TOOLBAR + "/options/slider"
# 仪表盘与迷你 HUD 预览画的读数: 停在海平面, 朝南
_SAMPLE = IndicatorLogic.Aircraft(
    speedVector=(0.0, 0.0, 0.0), xRot=0.0, xRotO=0.0, yRot=0.0, yRotO=0.0, roll=0.0, prevRoll=0.0, y=float(EngineLogic.SEA_LEVEL),
    enginePower=1.0, mainWarning=0, mslWarning=0, cautions=dict((caution, 0) for caution in EngineLogic.CAUTIONS))
# 打开流程的状态 {param, checks (检查次数), pops (关掉的菜单数), popped (刚关掉, 可能还在播关闭动画的菜单名)}, 空的时没在打开
_opening = {}


def _Text(key, *args):
    return TextLogic.FormatTranslation(GameComp.GetChinese("immersive_aircraft.custom." + key), args)


def _Target(name):
    return "/targets/target_" + name


@ScreenNodeWrapper.autoRegister("immersive_aircraft_custom_control.main")
class CustomControlEditor(ScreenNodeWrapper):

    def __init__(self, namespace, name, param):
        """:param dict param: values (设置页草稿的全部值), profile (UI 档案键), onClose (关闭后调用一次, 参数为全部布局或 None)"""
        ScreenNodeWrapper.__init__(self, namespace, name, param)
        self.values = param["values"]
        self.profile = param["profile"]
        self.onClose = param["onClose"]
        layout = self.values["customLayouts"].get(self.profile, {})
        self.entries = dict((name, dict(CustomControlLogic.Entry(layout, name))) for name in Config.TARGETS)
        self.result = None
        self.selected = None
        # 展开的滑条: opacity / scale
        self.option = None
        # (屏幕尺寸, 安全区的 (左, 上, 宽, 高)), 全屏坐标
        self.geometry = None
        self.waits = 0
        # 控件 -> 没自定义时的 (左上角, 尺寸)
        self.defaults = {}
        # 按住控件时: {start (按下时的左上角), touch (按下的 UI 坐标), mouse (按下时的鼠标坐标, 非 PC 为 None),
        # scale (UI 坐标 / 鼠标坐标), touchMoved (收到过触摸移动回调), moved (已超过拖动阈值)}
        self.drag = None
        self.edges = ()
        self.animations = OreControlAnimations(self)
        self.motionComp = compFactory.CreateActorMotion(playerId)
        self.viewport = self.area = self.canvas = None
        self.closing = False

    def Create(self):
        ScreenNodeWrapper.Create(self)
        CustomControlClient.SetEditing(True)
        self.viewport = self.GetBaseUIControl("/outside")
        self.area = self.GetBaseUIControl(Config.SAFE_PATH)
        self.canvas = CanvasClient.CanvasPanel(self, Config.CANVAS_PATH)
        for direction, angle in Config.MOVE_ROTATIONS.items():
            for state in ("default", "hover", "pressed"):
                self.GetBaseUIControl("%s/movement/%s/%s/caption_image" % (_TOOLBAR, direction, state)).asImage().Rotate(angle)
        self.GetBaseUIControl(_Target("mouse") + "/content").asImage().SetSprite(TouchConfig.MOUSE_TEXTURES[self.values["mouseControl"]])
        for name in Config.TARGETS:
            control = self.GetBaseUIControl(_Target(name) + "/drag")
            control.SetTouchEnable(True)
            button = control.asButton()
            button.AddTouchEventParams({"isSwallow": True})
            button.SetButtonTouchDownCallback(lambda args, name=name: self.OnDown(name, args))
            button.SetButtonTouchMoveCallback(self.OnTouchMove)
            button.SetButtonTouchUpCallback(self.OnRelease)
            button.SetButtonTouchCancelCallback(self.OnRelease)
            button.SetButtonScreenExitCallback(self.OnRelease)

    def Destroy(self):
        CustomControlClient.SetEditing(False)
        self.animations.Destroy()
        ScreenNodeWrapper.Destroy(self)
        # 不是自己关的 (死亡, 退出世界等) 不打开设置页
        if self.closing:
            GameComp.AddTimer(Config.STEP, self.onClose, self.result)

    def Update(self):
        # 打开时 Update 会先于 Create 跑几帧 (实测)
        if self.closing or self.canvas is None:
            return
        geometry = self.Measure()
        if geometry is None:
            self.waits += 1
            if self.waits >= Config.OPEN_MAX_CHECKS:
                FxClient.ShowActionBar("immersive_aircraft.custom.openFailed")
                self.Close()
            return
        self.waits = 0
        if geometry != self.geometry and self.drag is None:
            self.geometry = geometry
            self.Refresh()
        self.canvas.Apply()
        drag = self.drag
        if drag is not None and drag["mouse"] is not None and not drag["touchMoved"]:
            mouse = self.motionComp.GetMousePosition()
            if mouse is not None:
                self.DragBy(tuple((mouse[i] - drag["mouse"][i]) * drag["scale"][i] for i in (0, 1)))

    def Measure(self):
        screenSize, areaSize = tuple(self.viewport.GetSize()), tuple(self.area.GetSize())
        if min(screenSize + areaSize) <= 0:
            return None
        origin, areaOrigin = self.viewport.GetGlobalPosition(), self.area.GetGlobalPosition()
        return screenSize, tuple(areaOrigin[i] - origin[i] for i in (0, 1)) + areaSize

    # ---------- 预览 ----------

    def Rect(self, name):
        return CustomControlLogic.Rect(self.entries[name], self.defaults[name], self.geometry[0])

    def Refresh(self):
        screenSize = self.geometry[0]
        layout = "touch" if self.profile == "classic" and TouchClient.IsTouch() else self.profile
        row, noXp = self.values["healthBarRow"], not clientUtil.HasXpBar()
        scheme = TouchClient.ControlScheme()
        neighbors = NeighborClient.Rects()
        for name in Config.TARGETS:
            self.defaults[name] = TouchLogic.DefaultRect(name, screenSize, scheme) if CustomControlLogic.IsTouchButton(name) else \
                HudLogic.DefaultRect(name, screenSize, layout, row, noXp, neighbors)
        self.DrawInstruments(HudLogic.DashY(screenSize, layout, row, noXp, neighbors))
        for name in Config.TARGETS:
            self.RefreshTarget(name)
        self.RefreshToolbar()

    def DrawInstruments(self, dashY):
        width, height = (int(length) for length in self.geometry[0])
        self.canvas.Clear()
        IndicatorLogic.Update(_SAMPLE)
        IndicatorLogic.RenderAircraftDials(self.canvas.groups, width, height)
        # 迷你 HUD 的外接框含上方两行警告, 预览也画出来; 实际 HUD 的下一次 Update 会清掉
        IndicatorLogic.WARNING.cWarning = IndicatorLogic.WARNING.cMap["DAMAGED"] = True
        IndicatorLogic.RenderAircraftHUD(self.canvas.groups, width, height, (0.0, 0.0), _SAMPLE, False, dashY)

    def RefreshTarget(self, name):
        """按草稿画一个预览; 子控件不随父控件 SetSize 缩放, 逐个设."""
        entry = self.entries[name]
        path = _Target(name)
        size = self.Rect(name)[1]
        self.GetBaseUIControl(path).SetSize(size, False)
        self.GetBaseUIControl(path + "/selection").SetSize((size[0] + 2.0, size[1] + 2.0), False)
        hitSize = tuple(max(length, Config.MIN_HIT_SIZE) for length in size)
        hit = self.GetBaseUIControl(path + "/drag")
        hit.SetSize(hitSize, False)
        hit.SetPosition(tuple((size[i] - hitSize[i]) * 0.5 for i in (0, 1)))
        content = self.GetBaseUIControl(path + "/content")
        hidden = entry.get("hidden", False)
        content.SetAlpha(min(entry["opacity"], Config.HIDDEN_ALPHA) if hidden else entry["opacity"])
        if CustomControlLogic.IsTouchButton(name):
            content.SetSize(size, False)
            mark = self.GetBaseUIControl(path + "/content/hidden_mark")
            mark.SetPosition(tuple((size[i] - Config.HIDDEN_MARK_SIZE[i]) * 0.5 for i in (0, 1)))
            mark.SetVisible(hidden)
        self.PlaceTarget(name)

    def PlaceTarget(self, name):
        position = self.Rect(name)[0]
        self.GetBaseUIControl(_Target(name)).SetPosition(position)
        if name in HudConfig.CANVAS_TARGETS:
            default = self.defaults[name][0]
            self.canvas.Place(name, (position[0] - default[0], position[1] - default[1]), self.entries[name]["opacity"])

    def RefreshToolbar(self, animate=False):
        """选中框, 工具栏的高度与各行的位置, 滑条 (animate: 滑块是否播动画)."""
        for name in Config.TARGETS:
            self.GetBaseUIControl(_Target(name) + "/selection").SetVisible(name == self.selected)
        areaWidth = self.geometry[1][2]
        width = min(Config.TOOLBAR_SIZE[0], areaWidth)
        movementY = Config.TOOLBAR_SIZE[1] + (Config.OPTIONS_HEIGHT if self.option else 0.0)
        height = movementY + (Config.MOVEMENT_HEIGHT if self.selected else 0.0)
        toolbar = self.GetBaseUIControl(_TOOLBAR)
        toolbar.SetSize((width, height), False)
        # SetPosition 按父控件左上角定位, 居中要自己算
        toolbar.SetPosition(((areaWidth - width) * 0.5, 0.0))
        self.GetBaseUIControl(_TOOLBAR + "/outline").SetSize((width, height), False)
        self.GetBaseUIControl(_TOOLBAR + "/movement").SetPosition((0.0, movementY))
        hint = self.GetBaseUIControl(Config.SAFE_PATH + "/hint")
        hint.SetSize((areaWidth, Config.HINT_HEIGHT), False)
        hint.SetPosition((0.0, height + Config.HINT_GAP))
        self.UpdateScreen(False)
        if self.option:
            self.animations.SetSlider(_SLIDER, CustomControlLogic.SliderRatio(self.option, self.entries[self.selected][self.option]), animate)

    # ---------- 选中与移动 ----------

    def OnDown(self, name, args):
        if self.closing or self.geometry is None:
            return
        touch = (args["TouchPosX"], args["TouchPosY"])
        mouse = self.motionComp.GetMousePosition()
        scale = None
        if mouse is not None:
            # 鼠标坐标按本次按下的 UI 坐标逐轴校准 (同 Kang's Weapons); 贴着边按下读不准的轴按 UI 尺寸 / 游戏分辨率
            pixels = GameComp.GetScreenSize()
            scale = tuple(touch[i] / float(mouse[i]) if mouse[i] >= 1.0 else
                          self.geometry[0][i] / float(pixels[i]) if pixels[i] > 0 else 1.0 for i in (0, 1))
        self.drag = {"start": self.Rect(name)[0], "touch": touch, "mouse": mouse, "scale": scale, "touchMoved": False, "moved": False}
        self.edges = ()
        if name != self.selected:
            self.selected, self.option = name, None
            self.RefreshToolbar()

    def OnTouchMove(self, args):
        drag = self.drag
        if drag is not None:
            drag["touchMoved"] = True
            self.DragBy((args["TouchPosX"] - drag["touch"][0], args["TouchPosY"] - drag["touch"][1]))

    def DragBy(self, delta):
        """按下以来的位移; 超过阈值后才开始挪."""
        drag = self.drag
        if drag["moved"] or max(abs(delta[0]), abs(delta[1])) >= Config.DRAG_THRESHOLD:
            drag["moved"] = True
            self.Move((drag["start"][0] + delta[0], drag["start"][1] + delta[1]))

    def OnRelease(self, args):
        self.drag = None

    def Move(self, position, offset=None):
        """拖动与方向按钮共用: 限制在安全区内, 记下归一化坐标, 新碰到一条边时响一声."""
        entry = self.entries[self.selected]
        size = self.Rect(self.selected)[1]
        position, edges = CustomControlLogic.Constrain(position, size, self.geometry[1], offset)
        entry["x"], entry["y"] = CustomControlLogic.ToNormalized(position, size, self.geometry[0])
        entry["placed"] = True
        self.PlaceTarget(self.selected)
        if set(edges) - set(self.edges):
            name, volume = Config.EDGE_SOUND
            FxClient.PlaySound(name, compFactory.CreatePos(playerId).GetPos(), volume)
        self.edges = edges

    def Deselect(self):
        self.drag = self.selected = self.option = None
        self.RefreshToolbar()

    # ---------- 工具栏 ----------

    @ViewBinder.binding(ViewBinder.BF_ButtonClickUp, _BINDING + "action")
    def OnAction(self, args):
        name = args["ButtonPath"].rsplit("/", 1)[-1]
        if self.closing or self.geometry is None:
            return
        if name == "done":
            self.result = dict(self.values["customLayouts"], **{self.profile: self.entries})
            self.Close()
        elif name == "reset":
            self.entries = dict((name, CustomControlLogic.DefaultEntry(name)) for name in Config.TARGETS)
            self.Refresh()
        elif self.selected is None:
            return
        elif name == "outside":
            self.Deselect()
        elif name in Config.SLIDERS:
            self.option = None if self.option == name else name
            self.RefreshToolbar()
        elif name in ("hide", "show"):
            self.entries[self.selected]["hidden"] = name == "hide"
            self.RefreshTarget(self.selected)
            self.RefreshToolbar()
        elif name == "reset_option":
            self.entries[self.selected][self.option] = CustomControlLogic.DefaultEntry(self.selected)[self.option]
            self.RefreshTarget(self.selected)
            self.RefreshToolbar(True)

    @ViewBinder.binding(ViewBinder.BF_ButtonClickUp, _BINDING + "move")
    def OnMoveClick(self, args):
        if self.selected is not None and not self.closing:
            self.edges = ()
            self.Move(self.Rect(self.selected)[0], Config.MOVE_OFFSETS[args["ButtonPath"].rsplit("/", 1)[-1]])

    @ViewBinder.binding(ViewBinder.BF_ButtonClickUp, _BINDING + "back")
    def OnBack(self, args):
        if self.selected is not None:
            self.Deselect()
        else:
            self.Close()

    def Close(self):
        if not self.closing:
            self.closing = True
            self.drag = None
            if not self.popScreen():
                self.closing = False
                self.result = None

    @ViewBinder.binding(ViewBinder.BF_SliderChanged | ViewBinder.BF_SliderFinished, _BINDING + "slider_changed")
    def OnSlider(self, index, isFinish, unused):
        if self.option is None or self.closing:
            return
        entry = self.entries[self.selected]
        value = CustomControlLogic.SliderValue(self.option, index)
        if value != entry[self.option]:
            entry[self.option] = value
            self.RefreshTarget(self.selected)
        self.animations.SetSlider(_SLIDER, CustomControlLogic.SliderRatio(self.option, value), True, not isFinish)

    # ---------- 绑定 ----------

    def OptionValue(self):
        """滑条现在的 (字段, 值); 没展开时随便给一个, 只供绑定读数."""
        return (self.option, self.entries[self.selected][self.option]) if self.option else ("opacity", 1.0)

    @ViewBinder.binding(ViewBinder.BF_BindFloat, _BINDING + "slider_value")
    def GetSliderValue(self):
        return float(CustomControlLogic.SliderIndex(*self.OptionValue()))

    @ViewBinder.binding(ViewBinder.BF_BindInt, _BINDING + "slider_steps")
    def GetSliderSteps(self):
        return Config.SLIDERS[self.OptionValue()[0]][2] + 1

    @ViewBinder.binding(ViewBinder.BF_BindString, _BINDING + "slider_text")
    def GetSliderText(self):
        key, value = self.OptionValue()
        return _Text(key, "%d%%" % round(value * 100))

    @ViewBinder.binding(ViewBinder.BF_BindString, _BINDING + "hint")
    def GetHint(self):
        profile = _Text("profile." + self.profile)
        return _Text("hint", profile) if self.selected is None else _Text("hint.selected", profile, _Text("target." + self.selected))

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "selected")
    def IsSelected(self):
        return self.selected is not None

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "unselected")
    def IsUnselected(self):
        return self.selected is None

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "options")
    def HasOption(self):
        return self.option is not None

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "touch_selected")
    def IsTouchSelected(self):
        return self.selected is not None and CustomControlLogic.IsTouchButton(self.selected)

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "hidden")
    def IsHidden(self):
        return self.selected is not None and self.entries[self.selected].get("hidden", False)

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "shown")
    def IsShown(self):
        return not self.IsHidden()


def Open(values, onClose):
    """打开编辑界面; 返回 True 后调用方要让自己的界面出栈.

    :param dict values: 设置页草稿的全部值, 不会改
    :param onClose: 编辑界面关闭或没能打开后调用一次: 完成时参数为全部布局, 取消或失败时为 None; 编辑界面被别的界面顶掉时不调用
    :return: 是否开始打开; 已经在打开, 已经开着或认不出 UI 档案时为 False
    """
    profile = CustomControlClient.Profile()
    if _opening or profile is None or CustomControlEditor.getUiNode() is not None:
        return False
    _opening.update(param={"values": dict(values), "profile": profile, "onClose": onClose}, checks=0, pops=0, popped=None)
    GameComp.AddTimer(Config.STEP, _AdvanceOpen)
    return True


def _TopScreenName():
    """栈顶界面名; GetTopUI 可能返回 main 或 HBUI 地址, 以界面节点的定义名为准."""
    node = clientApi.GetTopUINode()
    name = (node.GetScreenName() if node is not None else None) or clientApi.GetTopUI() or ""
    return name.rsplit(".", 1)[-1]


def _AdvanceOpen():
    """回到 HUD 就打开; 设置页还在出栈, 菜单还在关或别的模组的界面开着时等待; 已知的原生菜单逐层关掉; 等太久就放弃."""
    name = _TopScreenName()
    native = clientApi.GetTopScreen() is None
    param = _opening["param"]
    opened = native and name == Config.HUD_SCREEN and CustomControlEditor.pushScreen(createParams=param) is not None
    _opening["checks"] += 1
    if opened or _opening["checks"] >= Config.OPEN_MAX_CHECKS:
        _opening.clear()
        if not opened:
            FxClient.ShowActionBar("immersive_aircraft.custom.openFailed")
            param["onClose"](None)
        return
    if (native and name in Config.MENU_SCREENS and name != _opening["popped"] and _opening["pops"] < Config.OPEN_MAX_POPS
            and clientApi.PopTopUI()):
        _opening["pops"] += 1
        _opening["popped"] = name
    GameComp.AddTimer(Config.STEP, _AdvanceOpen)


@Listen("PopScreenAfterClientEvent")
def PopScreenAfterClientEvent(args):
    if _opening:
        _opening["popped"] = None
