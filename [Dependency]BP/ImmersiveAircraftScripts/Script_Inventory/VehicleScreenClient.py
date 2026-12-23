# -*- coding: utf-8 -*-
"""载具界面客户端: 骑乘时物品栏键打开载具界面 (原作 openCustomInventoryScreen), 界面弹出时通知服务端,
界面的动态部分 (原作 VehicleScreen 的标题与 SlotRenderer): 标题为载具显示名; 功能槽有物品时画通用槽框, 空时画类型图标与悬停提示;
锅炉在燃料利用率 > 0 时画点燃图.

拿放都在服务端 (VehicleScreenServer), 这里只做表现. 功能槽与燃料利用率用服务端同步来的值 (InventoryClient, VehicleClient),
界面对应哪架载具由服务端打开前告知. 控件名见 .AGENT/tools/gen_vehicle_screen.py.
"""
import re
import time

from ..QuModLibs.Client import *
from .. import clientUtil
from ..Config import Aircraft, Inventory as Config
from ..Script_Common import TextLogic
from ..Script_Vehicle import VehicleClient
from . import InventoryClient

_SCREENS = frozenset(Config.SCREEN % vehicleId for vehicleId in Aircraft.AIRCRAFT)
# inventory_screen_common 的根控件; GetAllChildrenPath("") 返回空, 传它才列出全部子控件 (路径相对于它, 实测)
_ROOT = "/variables_button_mappings_and_controls"
# 控件路径 -> (种类, 槽位号): 标题 / 槽框 / 空槽图标 / 锅炉点燃图, 或某个载具格子里的悬停提示
_PART = re.compile(r"/root_panel/(title)$|/(slot_frame|slot_icon|boiler_lit)_(\d+)$|/vehicle_slot_(\d+)/.*/(slot_tip)$")
# 显隐每 tick 刷新一次, 不逐帧
_REFRESH = 0.05

_rideComp = compFactory.CreateRide(playerId)
_vehicle = None  # 服务端告知的界面所对应的载具
_title = ""
_screen = None  # 打开着的载具界面的 screenName


class VehicleScreenProxy(clientApi.GetUIScreenProxyCls()):
    def OnCreate(self):
        self.parts = []  # [控件, 种类, 槽位号, 当前状态 (显隐或标题文字)]
        self.nextRefresh = 0.0
        node = self.GetScreenNode()
        for path in node.GetAllChildrenPath(_ROOT):
            match = _PART.search(path)
            if match:
                groups = match.groups()
                kind = groups[0] or groups[1] or groups[4]
                slot = int(groups[2] or groups[3] or 0)
                control = node.GetBaseUIControl(_ROOT + path)
                self.parts.append([control.asLabel() if kind == "title" else control, kind, slot, None])

    def OnTick(self):
        now = time.time()
        if now < self.nextRefresh:
            return
        self.nextRefresh = now + _REFRESH
        items = InventoryClient.Inventory(_vehicle) if _vehicle else {}
        lit = bool(_vehicle) and VehicleClient.Get(_vehicle, "fuelUtilization", 0.0) > 0
        for part in self.parts:
            control, kind, slot, current = part
            if kind == "title":
                if _title != current:
                    control.SetText(_title)
                    part[3] = _title
                continue
            show = lit if kind == "boiler_lit" else (slot in items) == (kind == "slot_frame")
            if show != current:
                control.SetVisible(show)
                part[3] = show


for _screenName in _SCREENS:
    clientApi.GetNativeScreenManagerCls().instance().RegisterScreenProxy(_screenName, __name__ + ".VehicleScreenProxy")


@Listen("ClientPlayerInventoryOpenEvent")
def ClientPlayerInventoryOpenEvent(args):
    """骑乘本模组载具时 (任何座位, 含创造模式) 物品栏键改开载具界面; 服务端自己认所骑的载具."""
    if clientUtil.VehicleId(_rideComp.GetEntityRider()):
        args["cancel"] = True
        # 在按键的这一帧里请求, 服务端打开的界面不弹出 (实测), 推到下一帧
        GameComp.AddTimer(0.0, Call, "OpenVehicleScreen")


@Listen("PushScreenEvent")
def PushScreenEvent(args):
    global _screen
    if args["screenDef"] in _SCREENS:
        _screen = args["screenName"]


@Listen("PopScreenEvent")
def PopScreenEvent(args):
    global _vehicle, _screen
    if args["screenDef"] in _SCREENS:
        _vehicle, _screen = None, None
        Call("CloseVehicleScreen")


# 以下由服务端调用. QuMod 允许客户端经服务端转发调用别的客户端, 所以参数先校验再用.


@AllowCall
def OnScreenVehicle(entityId, vehicleId, customName):
    """服务端打开界面前告知载具, 载具 id (实体可能还没同步到本端) 与自定义名; 标题同原作 getDisplayName: 自定义名, 没有时为实体名."""
    global _vehicle, _title
    if isinstance(entityId, basestring) and isinstance(vehicleId, basestring) and vehicleId in Aircraft.AIRCRAFT \
            and (customName is None or isinstance(customName, basestring)):
        _vehicle = entityId
        _title = TextLogic.ToUtf8(customName or GameComp.GetChinese("entity.immersive_aircraft:%s.name" % vehicleId))


@AllowCall
def OnScreenClose():
    """服务端结束了会话 (走远, 载具没了, 死亡): 载具界面在最上层时关掉."""
    if _screen is not None and clientApi.GetTopUI() == _screen:
        clientApi.PopTopUI()
