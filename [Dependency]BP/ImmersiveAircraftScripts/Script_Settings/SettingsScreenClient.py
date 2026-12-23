# -*- coding: utf-8 -*-
"""游戏内设置页与统计 (替代原作 ModMenu / Cloth Config 配置界面), 冷汗同款 Ore UI.

- 入口: 网易原生模组设置里注册一页, 页内按钮打开本界面;
- 界面 ([Dependency]RP/ui/immersive_aircraft/settings/) 与字图由 .AGENT/tools/gen_settings_ui.py 按 Config.ITEMS 生成, 每项的控件绑定由
  _ItemBindings 按同一份数据生成, 控件名就是配置键; 只有数据表展开后的条目行由脚本 CreateChildControl 生成;
- 所有项共用一份草稿 (SettingsLogic.SettingsDraft). 自动保存开着时改完即存 (滑条松手, 输入框编辑完成), 关着时按底栏 "保存";
  返回 / Esc / "退出" 丢弃没保存的修改, 不确认;
- 世界级项打开时向服务端要全量与本人能否修改, 不能改时置灰只读; 保存先记为已保存再发给服务端, 服务端逐项经
  SettingsServer.Set 提交并回全量, 被拒的项随之恢复并在底栏提示; 客户端项直接写本地偏好;
- 通用页末尾的统计每次切到该页时向服务端要一次 (StatsServer.StatsRequest);
- 视频页的 "自定义控件" 留下当前页与草稿 (_suspended), 关掉设置页去编辑界面 (CustomControlEditorClient), 编辑完把布局并回草稿再打开.
"""
from ..QuModLibs.Client import *
from ..QuModLibs.UI import ScreenNodeWrapper
from ..Config import CustomControl as CustomControlConfig
from ..Config import Settings as Config
from ..Script_Common import TextLogic
from . import CustomControlEditorClient, SettingsClient, SettingsLogic
from .ExpansionClient import OreExpansionController
from .OreCustomUI.ControlAnimations import OreControlAnimations

ViewBinder = clientApi.GetViewBinderCls()

_SERVER_OPEN = "SettingsOpen"
_SERVER_SAVE = "SettingsSave"
_SERVER_STATS = "StatsRequest"
_SETTING_NAMESPACE = "immersive_aircraft"
_SETTING_ICON = "textures/items/immersive_aircraft/biplane"
_SETTING_BUTTON = "open_settings"
_BINDING = "#immersive_aircraft_settings."
_BODY_PATH = "/root/ore_panel/body"
# 主体高度 = 屏高 + 偏移; 键为底栏是否显示
_BODY_OFFSETS = {True: -70.0, False: -36.0}
_SAVED_DURATION = 2.0
_MESSAGE_DURATION = 5.0
_ITEMS = dict((item["key"], item) for item in Config.ITEMS)
_TABLES = tuple(item["key"] for item in Config.ITEMS if item["type"] == "map")
_RESET_FORMAT = "\xc2\xa7r"  # §r
# 数据表展开后的行 (settings/pages.json): 按值类型的条目行, 行高, 分组底边线 (顶边与第一行的分隔线重合), 条目行里放值控件的横向栈
_ENTRY_ROWS = {"bool": "entry_toggle_row", "int": "entry_input_row", "str": "entry_text_row"}
_ENTRY_HEIGHT = 32.0
_ADD_HEIGHT = 36.0
_GROUP_BORDER = 1.0
_ENTRY_CONTROL = "/right"
# 去自定义控件编辑界面时留下的 {page, draft}, 下次打开设置页接着用
_suspended = {}


def _Text(key, *args):
    """lang 译文 (UTF-8 str), 按原版规则填参数."""
    return TextLogic.FormatTranslation(GameComp.GetChinese(key), args)


def _ItemName(key):
    """项名, 去掉原作文案句末的句号."""
    prefix = "immersive_aircraft.settings.table." if key in _TABLES else "option.immersive_aircraft."
    name = _Text(prefix + key)
    return name[:-3] if name.endswith("\xe3\x80\x82") else name


@ScreenNodeWrapper.autoRegister("immersive_aircraft_settings.main")
class SettingsScreen(ScreenNodeWrapper):

    def __init__(self, namespace, name, param):
        ScreenNodeWrapper.__init__(self, namespace, name, param)
        self.draft = _suspended.pop("draft", None) or SettingsLogic.SettingsDraft(dict((key, SettingsClient.Get(key)) for key in _ITEMS))
        self.page = _suspended.pop("page", Config.PAGES[0])
        self.canEdit = False
        self.stats = None
        self.closing = False
        # 底栏状态: 本地保存失败, 刚保存成功, 提示文字; 后两者到时清掉
        self.saveError = False
        self.saveConfirmed = False
        self.message = ""
        self.statusTimer = None
        self.pendingSaves = 0
        self.animations = None
        self.expansions = None
        # 配置键 -> 控件路径 (开关与滑条为控件本身, 输入框为所在行, 表为展开容器)
        self.toggles = {}
        self.sliders = {}
        self.inputs = {}
        self.tables = {}
        self.sliding = None
        self.openTables = set()
        # 表 -> 已生成的行: [(行模板, 条目键 或 None, 路径), ...]; 行控件名 -> (表, 条目键 或 None, 路径)
        self.entryRows = {}
        self.rowNames = {}
        self.rowCount = 0
        # SetToggleState 会同步触发 BF_ToggleChanged, 写入控件期间忽略控件回调
        self.applying = False

    def Create(self):
        ScreenNodeWrapper.Create(self)
        self.animations = OreControlAnimations(self)
        self.expansions = OreExpansionController(self)
        self.Refresh(rebuild=True)
        # 从自定义控件编辑界面回来时草稿可能有没保存的改动
        if self.draft.ShouldAutoSave() and self.draft.IsDirty():
            self.Save()
            self.RefreshFooter()
        Call(_SERVER_OPEN)
        Call(_SERVER_STATS)

    def Destroy(self):
        self.closing = True
        if self.statusTimer is not None:
            GameComp.CancelTimer(self.statusTimer)
        self.expansions.Destroy()
        self.animations.Destroy()
        ScreenNodeWrapper.Destroy(self)

    # ---------- 改值与保存 ----------

    def Editable(self, key):
        return self.canEdit or not SettingsLogic.IsWorld(key)

    def Edit(self, change, dragging=False):
        """改草稿并刷新界面; 该自动保存时立即保存 (拖着滑条时等松手).

        :param change: 改草稿的函数, 返回是否修改成功
        """
        previous = dict(self.draft.values)
        changed = change()
        if changed and self.draft.values != previous:
            self.saveError = self.saveConfirmed = False
            self.message = ""
        if changed and not dragging and self.draft.ShouldAutoSave() and self.draft.IsDirty():
            self.Save()
        self.Refresh(previous)

    def ChangeValue(self, key, value):
        if not self.closing and self.Editable(key):
            self.Edit(lambda: self.draft.Set(key, value))

    def ChangeSlider(self, key, index, isFinish):
        if self.closing or not self.Editable(key):
            return
        self.sliding = key
        self.Edit(lambda: self.draft.Set(key, SettingsLogic.SliderValue(key, index)), not isFinish)
        self.sliding = None
        if key in self.sliders:
            self.animations.SetSlider(self.sliders[key], SettingsLogic.SliderRatio(key, self.draft.values[key]), True, not isFinish)

    def Save(self):
        """客户端项写本地 (失败时草稿原样留着, 可重试), 世界级项发给服务端, 结果见 OnServerSaved."""
        world, local = {}, {}
        for key, value in self.draft.Changes().items():
            (world if SettingsLogic.IsWorld(key) else local)[key] = value
        self.saveError = bool(local) and not SettingsClient.SetLocal(local)
        if self.saveError:
            return
        self.draft.MarkSaved()
        if world:
            self.pendingSaves += 1
            Call(_SERVER_SAVE, world)
        else:
            self.ShowStatus("")

    def Reset(self, pages):
        keys = [key for page in pages for key in SettingsLogic.PageKeys(page) if self.Editable(key)]
        if "video" in pages:
            keys.append("customLayouts")

        def Change():
            self.draft.Reset(keys)
            return True
        self.Edit(Change)

    # ---------- 底栏状态 ----------

    def ShowStatus(self, message):
        """底栏显示提示文字, 空的时显示 "已保存"; 到时清掉."""
        self.message = message
        self.saveConfirmed = not message
        if self.statusTimer is not None:
            GameComp.CancelTimer(self.statusTimer)
        self.statusTimer = GameComp.AddTimer(_MESSAGE_DURATION if message else _SAVED_DURATION, self.OnStatusExpired)
        self.RefreshFooter()

    def OnStatusExpired(self):
        self.statusTimer = None
        self.message = ""
        self.saveConfirmed = False
        self.RefreshFooter()

    def FooterVisible(self):
        """隐藏底栏时, 有提示也临时显示."""
        return not self.draft.values["hideFooter"] or bool(self.message)

    def RefreshFooter(self, rebuild=False):
        self.GetBaseUIControl(_BODY_PATH).SetFullSize("y", {
            "followType": "parent", "relativeValue": 1.0, "absoluteValue": _BODY_OFFSETS[self.FooterVisible()]})
        self.UpdateScreen(rebuild)

    # ---------- 界面刷新 ----------

    def Refresh(self, previous=None, rebuild=False):
        """把草稿写进控件.

        :param dict previous: 改动前的值, 只刷新变了的项并播动画; None 时全部直接落位
        :param bool rebuild: 打开与切页时: 页面内容第一次显示才生成, 先整屏刷新再收集控件路径
        """
        self.RefreshFooter(rebuild)
        if rebuild:
            self.ScanControls()
        values = self.draft.values
        changed = [key for key in _ITEMS if previous is None or previous[key] != values[key]]
        animate = previous is not None
        for key in changed:
            if key in self.toggles:
                self.animations.SetToggle(self.toggles[key], values[key], animate)
            elif key in self.sliders and key != self.sliding:
                self.animations.SetSlider(self.sliders[key], SettingsLogic.SliderRatio(key, values[key]), animate)
            elif key in self.inputs:
                self.EditBox(self.inputs[key]).SetEditText(SettingsLogic.FormatValue(key, values[key]))
            elif key in self.tables:
                self.RefreshTable(key, previous and previous[key], animate)

    def ScanControls(self):
        self.toggles, self.sliders, self.inputs, self.tables = {}, {}, {}, {}
        for path in self.GetAllChildrenPath("/root"):
            path = path if path.startswith("/root/") else "/root" + path
            for tail, depth, found in (("/toggle/animated_thumb", 1, self.toggles),
                                       ("/slider/slider_bar_default/animated_knob", 2, self.sliders),
                                       ("/field/edit_box", 2, self.inputs), ("/options/items", 1, self.tables)):
                if path.endswith(tail):
                    key = path[:-len(tail)].rsplit("/", 1)[-1]
                    if key in _ITEMS:
                        found[key] = path.rsplit("/", depth)[0]
        for path in self.tables.values():
            if path not in self.expansions.paths:
                self.expansions.Register(path, "dropdown")

    def EditBox(self, rowPath):
        return self.GetBaseUIControl(rowPath + "/field/edit_box").asTextEditBox()

    # ---------- 数据表 ----------

    def RefreshTable(self, table, previous, animate):
        """展开的表: 条目行与草稿对不上时重新生成, 写入变了的条目的值, 再调到展开高度; 收起的表只归零.

        :param previous: 改动前的条目, None 时全部写入
        :param bool animate: 高度变化是否播动画
        """
        height = 0.0
        if table in self.openTables:
            entries = self.draft.values[table]
            rowType = _ENTRY_ROWS[_ITEMS[table]["valueType"]]
            specs = [(rowType, name) for name in sorted(entries)] + ([("add_row", None)] if self.canEdit else [])
            if table not in self.entryRows or specs != [row[:2] for row in self.entryRows[table]]:
                self.BuildEntries(table, specs)
                previous = None
            self.applying = True
            for template, name, path in self.entryRows[table]:
                if name is None or previous is not None and previous.get(name) == entries[name]:
                    continue
                path += _ENTRY_CONTROL
                if template == "entry_toggle_row":
                    self.GetBaseUIControl(path + "/field/toggle").asSwitchToggle().SetToggleState(entries[name])
                    self.animations.SetToggle(path + "/field/toggle", entries[name], previous is not None)
                else:
                    self.EditBox(path).SetEditText(SettingsLogic.FormatValue(table, entries[name]))
            self.applying = False
            height = _ENTRY_HEIGHT * len(entries) + (_ADD_HEIGHT if self.canEdit else 0.0) + _GROUP_BORDER
        self.expansions.PlaySize(self.tables[table], height, animate)

    def BuildEntries(self, table, specs):
        content = self.GetBaseUIControl(self.tables[table] + "/items")
        for template, name, path in self.entryRows.get(table, ()):
            self.RemoveChildControl(self.GetBaseUIControl(path))
            del self.rowNames[path.rsplit("/", 1)[-1]]
        rows = self.entryRows[table] = []
        for template, name in specs:
            self.rowCount += 1
            rowName = "row%d" % self.rowCount
            self.CreateChildControl("immersive_aircraft_settings_pages." + template, rowName, content, False)
            path = self.tables[table] + "/items/" + rowName
            rows.append((template, name, path))
            self.rowNames[rowName] = (table, name, path)
        self.UpdateScreen(True)
        for template, name, path in rows:
            if name is not None:
                # 以 # 开头的文字会被当成绑定名而显示为空 (实测), 前面垫一个不显示的格式码
                self.GetBaseUIControl(path + "/name").asLabel().SetText(_RESET_FORMAT + name if name.startswith("#") else name)

    def AddEntry(self, table, path):
        key = SettingsLogic.NormalizeEntryKey(table, self.EditBox(path).GetEditText())
        if key is None:
            self.ShowStatus(_Text("immersive_aircraft.settings.status.entryEmpty"))
        elif key in self.draft.values[table]:
            self.ShowStatus(_Text("immersive_aircraft.settings.status.entryExists", key))
        else:
            self.Edit(lambda: self.draft.AddEntry(table, key))

    # ---------- 输入框: 静态行与表条目共用一个回调, 逐个与草稿比对 ----------

    def CommitInputs(self):
        """把输入框里的文字收进草稿 (点按钮前也调: 此时输入框可能还没触发编辑完成), 不合法的恢复原值并提示.

        :return: 是否全部合法
        """
        valid = True
        rows = [(key, None, path) for key, path in self.inputs.items()]
        for table in self.openTables:
            rows += [(table, name, path + _ENTRY_CONTROL) for template, name, path in self.entryRows.get(table, ())
                     if template in ("entry_input_row", "entry_text_row")]
        for key, name, path in rows:
            value = self.draft.values[key] if name is None else self.draft.values[key][name]
            text = self.EditBox(path).GetEditText()
            if text == SettingsLogic.FormatValue(key, value) or not self.Editable(key):
                continue
            value = SettingsLogic.ParseInput(key, text)
            if value is not None:
                self.Edit(lambda: self.draft.Set(key, value) if name is None else self.draft.SetEntry(key, name, value))
            else:
                valid = False
                self.ShowStatus(
                    _Text("immersive_aircraft.settings.status.outOfRange", name or _ItemName(key), *SettingsLogic.RangeHint(key))
                    if "min" in _ITEMS[key] else _Text("immersive_aircraft.settings.status.invalid", name))
            # 数值没变 (如 5 写成 5.0) 或被拒时也写回规范的文字
            value = self.draft.values[key] if name is None else self.draft.values[key][name]
            self.EditBox(path).SetEditText(SettingsLogic.FormatValue(key, value))
        return valid

    @ViewBinder.binding(ViewBinder.BF_EditFinished, _BINDING + "input")
    def OnInputFinished(self, args):
        if not self.applying and not self.closing:
            self.CommitInputs()

    @ViewBinder.binding(ViewBinder.BF_ToggleChanged, _BINDING + "entry_toggle")
    def OnEntryToggle(self, args):
        if self.applying or self.closing or not self.canEdit:
            return
        for table in self.openTables:
            for template, name, path in self.entryRows.get(table, ()):
                if template == "entry_toggle_row":
                    state = self.GetBaseUIControl(path + _ENTRY_CONTROL + "/field/toggle").asSwitchToggle().GetToggleState()
                    if state != self.draft.values[table][name]:
                        self.Edit(lambda: self.draft.SetEntry(table, name, state))

    # ---------- 按钮 ----------

    @ViewBinder.binding(ViewBinder.BF_ButtonClickUp, _BINDING + "action")
    def OnActionClick(self, args):
        parts = args["ButtonPath"].split("/")
        name = parts[-1]
        if self.closing:
            return
        valid = self.CommitInputs()
        if name.startswith("nav_"):
            self.SwitchPage(name[4:])
        elif name == "save":
            # 有不合法的输入时先不保存, 留着提示
            if valid:
                self.Save()
                self.RefreshFooter()
        elif name == "reset":
            self.Reset(Config.PAGES)
        elif name == "reset_page":
            self.Reset([self.page])
        elif name == "custom_controls":
            self.OpenCustomControls()
        elif name == "header":
            table = next(part for part in parts if part in _TABLES)
            self.openTables ^= set([table])
            self.UpdateScreen(False)
            self.RefreshTable(table, None, True)
        elif name in ("add", "delete") and self.canEdit:
            table, entry, path = next(self.rowNames[part] for part in parts if part in self.rowNames)
            if name == "add":
                self.AddEntry(table, path)
            else:
                self.Edit(lambda: self.draft.RemoveEntry(table, entry))

    @ViewBinder.binding(ViewBinder.BF_ButtonClickUp, _BINDING + "close")
    def OnCloseClick(self, args):
        if not self.closing:
            # 自动保存开着时, 还没触发编辑完成的输入框也算改完
            if self.draft.values["autoSave"]:
                self.CommitInputs()
            self.closing = True
            self.popScreen()

    def SwitchPage(self, page):
        self.page = page
        if page == "general":
            Call(_SERVER_STATS)
        self.Refresh(rebuild=True)

    def OpenCustomControls(self):
        """视频页的 "自定义控件": 留下草稿, 关掉设置页, 回到游戏后打开编辑界面."""
        if CustomControlEditorClient.Open(self.draft.values, _OnEditorClosed):
            _suspended.update(page=self.page, draft=self.draft)
            self.closing = True
            self.popScreen()
        else:
            self.ShowStatus(_Text("immersive_aircraft.settings.status.customUnavailable"))

    # ---------- 服务端回复 ----------

    def OnServerState(self, values, canEdit):
        previous = dict(self.draft.values)
        permissionChanged = canEdit != self.canEdit
        self.canEdit = canEdit
        self.draft.Rebase(values)
        self.Refresh(previous)
        if permissionChanged:
            for table in self.openTables:
                self.RefreshTable(table, None, False)

    def OnServerSaved(self, values, failed, canEdit):
        # 后面还有没回复的保存时, 这份全量里没有它们的改动, 等最后一份再对齐; 收到的可能是上次打开时发的保存的回复, 所以不减到负数
        self.pendingSaves = max(0, self.pendingSaves - 1)
        if self.pendingSaves == 0:
            self.OnServerState(values, canEdit)
        if failed:
            self.ShowStatus(_Text("immersive_aircraft.settings.status.failed", ", ".join(_ItemName(key) for key in failed)) if canEdit
                            else _Text("immersive_aircraft.settings.status.denied"))
        else:
            self.ShowStatus("")

    def OnStats(self, stats):
        self.stats = stats
        self.UpdateScreen(False)

    # ---------- 与配置项无关的绑定 ----------

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "editable")
    def IsWorldEditable(self):
        return self.canEdit

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "footer_visible")
    def IsFooterVisible(self):
        return self.FooterVisible()

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "hidden_footer_actions")
    def HasHiddenFooterActions(self):
        return self.draft.values["hideFooter"] and (not self.draft.values["autoSave"] or self.saveError)

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "save_enabled")
    def IsSaveEnabled(self):
        return self.draft.IsDirty()

    @ViewBinder.binding(ViewBinder.BF_BindBool, _BINDING + "reset_page_enabled")
    def IsPageResetEnabled(self):
        return all(self.Editable(key) for key in SettingsLogic.PageKeys(self.page))

    @ViewBinder.binding(ViewBinder.BF_BindString, _BINDING + "status_key")
    def GetStatusKey(self):
        """底栏状态 (settings/pages.json 与 ore_ui/common.json 按它选图), 没有状态时为空."""
        if self.message:
            return "message"
        if self.saveError:
            return "failed"
        if self.draft.IsDirty():
            return "dirty"
        return "saved" if self.saveConfirmed else ""

    @ViewBinder.binding(ViewBinder.BF_BindString, _BINDING + "status_text")
    def GetStatusText(self):
        return self.message

    def StatText(self, key, kind):
        if self.stats is None:
            return ""
        number, unit = SettingsLogic.FormatStat(kind, self.stats.get(key, 0))
        return _Text("immersive_aircraft.settings.unit." + unit, number) if unit else number


def _ItemBindings(item):
    """一个配置项的绑定: [(绑定名, 类型, 函数), ...], 与 gen_settings_ui.py 写进界面的名字对应 (数值输入框共用 OnInputFinished)."""
    key = item["key"]
    if item["type"] == "bool":
        return [(key, ViewBinder.BF_BindBool, lambda self: self.draft.values[key]),
                (key + "_changed", ViewBinder.BF_ToggleChanged, lambda self, args: self.ChangeValue(key, args["state"]))]
    if key in Config.SLIDER_KEYS:
        return [(key, ViewBinder.BF_BindFloat, lambda self: float(SettingsLogic.SliderIndex(key, self.draft.values[key]))),
                (key + "_steps", ViewBinder.BF_BindInt, lambda self: SettingsLogic.SliderSteps(key) + 1),
                (key + "_text", ViewBinder.BF_BindString, lambda self: SettingsLogic.SliderText(key, self.draft.values[key])),
                (key + "_changed", ViewBinder.BF_SliderChanged | ViewBinder.BF_SliderFinished,
                 lambda self, index, isFinish, unused: self.ChangeSlider(key, index, isFinish))]
    if item["type"] == "map":
        return [("open_" + key, ViewBinder.BF_BindBool, lambda self: key in self.openTables)]
    return []


def _PageBinding(page):
    return "page_" + page, ViewBinder.BF_BindBool, lambda self: self.page == page


def _StatBinding(key, kind):
    return "stat_" + key, ViewBinder.BF_BindString, lambda self: self.StatText(key, kind)


def _InstallBindings():
    bindings = [binding for item in Config.ITEMS if item["page"] for binding in _ItemBindings(item)]
    bindings += [_PageBinding(page) for page in Config.PAGES]
    bindings += [_StatBinding(key, kind) for key, kind in Config.PLAYER_STATS]
    for name, flag, function in bindings:
        # 属性名与函数名一致且各不相同, 免得引擎按函数名找回调时撞名
        function.__name__ = "Bind_" + name
        setattr(SettingsScreen, function.__name__, ViewBinder.binding(flag, _BINDING + name)(function))


_InstallBindings()


def OpenSettingsScreen(*_):
    """原生模组设置页的按钮回调: 关掉原生设置页再打开本界面 (已打开时不叠加).

    :return: 界面实例; 没能打开时为 None
    """
    screen = SettingsScreen.getUiNode()
    if screen is None:
        compFactory.CreateNeteaseWindow(levelId).CloseSettingUI()
        screen = SettingsScreen.pushScreen()
    return screen


def _OnEditorClosed(layouts):
    """编辑界面关闭后: 完成时把布局并回草稿 (取消或没能打开时为 None), 再打开设置页."""
    if layouts is not None:
        _suspended["draft"].Set("customLayouts", layouts)
    _Reopen(CustomControlConfig.REOPEN_MAX_TRIES)


def _Reopen(tries):
    """设置页没能打开就隔一会儿重试; 一直不行时草稿留到玩家自己再打开."""
    if OpenSettingsScreen() is None and tries > 0:
        GameComp.AddTimer(CustomControlConfig.STEP, _Reopen, tries - 1)


def _OpenScreen():
    """打开着且没在关闭的设置页, 没有时为 None."""
    screen = SettingsScreen.getUiNode()
    return screen if screen is not None and not screen.closing else None


@AllowCall
def OnSettingsState(values, canEdit):
    """服务端回复: 全量世界级配置与本人能否修改."""
    screen = _OpenScreen()
    if screen is not None:
        screen.OnServerState(values, canEdit)


@AllowCall
def OnSettingsSaved(values, failed, canEdit):
    """服务端回复保存结果: 全量配置, 未保存成功的键, 本人能否修改."""
    screen = _OpenScreen()
    if screen is not None:
        screen.OnServerSaved(values, failed, canEdit)


@AllowCall
def OnStats(stats):
    """服务端回复: 本人的统计."""
    screen = _OpenScreen()
    if screen is not None and isinstance(stats, dict):
        screen.OnStats(stats)


@Listen(Events.UiInitFinished)
def UiInitFinished(args):
    settingInst = compFactory.CreateNeteaseWindow(levelId).RegisterSettingInst(
        _SETTING_NAMESPACE, _Text("immersive_aircraft.settings.title"), _SETTING_ICON)
    if settingInst is not None:
        settingInst.AddButton(_SETTING_BUTTON, _Text("immersive_aircraft.settings.entry"),
                              _Text("immersive_aircraft.settings.open"), OpenSettingsScreen)
