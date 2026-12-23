# -*- coding: utf-8 -*-
"""载具界面服务端 (原作 VehicleScreenHandler 与 InventoryVehicleEntity.openInventory): 打开, 拿放同步, 关闭.

界面是原生拖放容器 (OpenNeteaseContainer), 拿放, 分堆, 触屏, 手柄都由引擎做. 载具状态的 Inventory 始终是唯一数据源,
打开期间载具槽位 n 镜像在打开者的 netease_ui_container 槽位 Config.SCREEN_SLOT_OFFSET + n (存在玩家身上):
- 打开: 载具已加载且距离 < 8, 没有别人开着 (一架载具只许一人打开); 结束这个玩家旧的会话, 清掉本范围的残留,
  把载具每个槽写进界面槽位, 告诉客户端是哪架载具, 再打开界面. 玩家存档里记一个标记, 会话结束时清掉;
- 界面 -> 载具: 放入 / 取出的事后事件按事件给的改后内容 (事件里读界面槽位还是改之前的) 校验 (原作 mayPlace) 并按槽位上限裁剪,
  经 InventoryServer.SetSlot 写回载具 (落盘, 功能槽同步, 升级与燃料即时生效); 下一帧再读界面槽位补上 userData (事件的内容不带),
  放不进或超出的部分这时从界面拿掉, 退回背包 (背包满则掉在脚下). 放入前的 TryPut 事件按 CanPlace 拒绝;
- 载具 -> 界面: 别处 SetSlot (加油扣锅炉, 助推扣火箭) 时 Mirror 写进打开者的界面槽位;
- 结束会话 (客户端界面弹出, 玩家死亡 / 即将退出, 载具移除 / 卸载, 走出 8 格): 载具还在时先把界面与载具不一致的槽按界面写回
  (兜底漏掉的事件), 再清空本范围的界面槽位 (不退回, 物品在载具里), 并让客户端关掉界面;
- 残留: 玩家进入游戏和每次打开前, 有标记 (上次没正常结束, 如崩溃) 时本范围直接清空; 没有标记时范围内的东西
  (别的模组或没有会话时放进来的) 退回背包.
客户端不可信: 打开请求由服务端自己认骑乘的载具, 关闭请求只结束发送者自己的会话.
"""
from ..QuModLibs.Server import *
from .. import serverUtil
from ..Config import Inventory as Config
from ..Script_Common import FxServer, MathLogic
from ..Script_Settings import SettingsServer
from ..Script_Vehicle import VehicleLogic, VehicleServer
from . import InventoryLogic, InventoryServer

_CLIENT_VEHICLE = "Script_Inventory.VehicleScreenClient.OnScreenVehicle"
_CLIENT_CLOSE = "Script_Inventory.VehicleScreenClient.OnScreenClose"
# 玩家存档里的会话标记 (CreateExtraData(玩家))
_MARKER = "immersive_aircraft_screen"
# 原版玩家位置在眼睛, 脚底低 1.62 (骑乘中 GetFootPos 会被地面抬高, 见 AGENTS.md P06)
_EYE_HEIGHT = 1.62

_itemComp = compFactory.CreateItem(levelId)
_sessions = {}  # 玩家 -> 打开着的载具实体 id
_viewers = {}  # 载具实体 id -> 打开它的玩家
_writing = False  # 正在把界面的改动写回载具: 不再镜像回界面
_timer = None  # 有会话时每 tick 检查距离


def _Write(playerId, uiSlot, item):
    """写一个界面槽位 (None 为清空), 不把原有物品放回背包, 不触发容器事件 (实测); 返回是否成功."""
    return _itemComp.SetPlayerUIItem(playerId, uiSlot, item, False, True)


def _Clear(playerId, giveBack):
    """清空本范围的界面槽位, giveBack 为真时清出来的物品退回背包. 返回是否全部清空 (清空失败的格留着)."""
    taken, clean = [], True
    for uiSlot in Config.SCREEN_SLOTS:
        item = _itemComp.GetPlayerUIItem(playerId, uiSlot, True, True)
        if InventoryLogic.SlotItem(item) is None:
            continue
        if _Write(playerId, uiSlot, None):
            taken.append(item)
        else:
            clean = False
    if giveBack:
        serverUtil.GiveItems(playerId, taken)
    return clean


def _SetMarker(playerId, value):
    compFactory.CreateExtraData(playerId).SetExtraData(_MARKER, value)


def _Recover(playerId):
    """没有会话时清掉本范围的残留: 有标记的直接清空 (物品在载具里, 退回就复制了), 否则退回背包. 返回是否全部清空."""
    marked = bool(compFactory.CreateExtraData(playerId).GetExtraData(_MARKER))
    clean = _Clear(playerId, not marked)
    if marked and clean:
        _SetMarker(playerId, False)
    return clean


def _InRange(playerId, entityId):
    """原作 stillValid: 载具活着, 与玩家同维度且距离 < 8 (按两者脚底)."""
    dimComp = compFactory.CreateDimension
    if VehicleServer.GetState(entityId) is None or not GameComp.IsEntityAlive(entityId) \
            or dimComp(entityId).GetEntityDimensionId() != dimComp(playerId).GetEntityDimensionId():
        return False
    pos, eye = compFactory.CreatePos(entityId).GetFootPos(), compFactory.CreatePos(playerId).GetPos()
    if not pos or not eye:
        return False
    feet = (eye[0], eye[1] - _EYE_HEIGHT, eye[2])
    return MathLogic.LengthSqr(MathLogic.Sub(pos, feet)) < Config.SCREEN_RANGE * Config.SCREEN_RANGE


def Open(playerId, entityId):
    """原作 openInventory: 给玩家打开载具界面 (调用方保证是已加载的载具). 返回是否打开."""
    global _timer
    if not _InRange(playerId, entityId):
        return False
    viewer = _viewers.get(entityId)
    if viewer is not None and viewer != playerId:
        FxServer.ActionBar(playerId, "immersive_aircraft.inventory_occupied")
        return False
    _End(playerId)
    if not _Recover(playerId):
        return False
    vehicleId = VehicleServer.GetVehicleId(entityId)
    state = VehicleServer.GetState(entityId)
    _SetMarker(playerId, True)
    _sessions[playerId], _viewers[entityId] = entityId, playerId
    written = all([_Write(playerId, Config.SCREEN_SLOT_OFFSET + slot, state["Inventory"].get(slot))
                   for slot in range(len(VehicleLogic.SlotTypes(vehicleId)))])
    # 标题 (原作 getDisplayName: 自定义名或实体名) 由客户端写进界面; OpenNeteaseContainer 的标题不进 $container_title (实测)
    Call(playerId, _CLIENT_VEHICLE, entityId, vehicleId, state["CustomName"])
    title = state["CustomName"] or "entity.immersive_aircraft:%s.name" % vehicleId
    if not written or not compFactory.CreatePlayer(playerId).OpenNeteaseContainer(Config.SCREEN % vehicleId, title, False):
        # 有槽没写进界面时不能按界面核对, 否则载具里的那件被当成拿走了
        _End(playerId, written)
        return False
    if _timer is None:
        _timer = GameComp.AddRepeatedTimer(0.05, _CheckSessions)
    return True


def _End(playerId, reconcile=True):
    """结束会话: 载具还在时按界面核对一遍 (兜底漏掉的事件), 再清空本范围的界面槽位 (不退回), 清掉标记.
    没有会话时什么都不做. 不能在容器事件里调用 (见 _Pull)."""
    entityId = _sessions.get(playerId)
    if entityId is None:
        return
    if reconcile and VehicleServer.GetState(entityId) is not None:
        for slot in range(len(VehicleLogic.SlotTypes(VehicleServer.GetVehicleId(entityId)))):
            _Pull(playerId, entityId, slot)
    del _sessions[playerId]
    _viewers.pop(entityId, None)
    if _Clear(playerId, False):
        _SetMarker(playerId, False)


def _Close(playerId):
    """服务端结束会话并让客户端关掉界面."""
    if playerId in _sessions:
        _End(playerId)
        Call(playerId, _CLIENT_CLOSE)


def _CheckSessions():
    global _timer
    if not _sessions:
        GameComp.CancelTimer(_timer)
        _timer = None
        return
    for playerId, entityId in list(_sessions.items()):
        if not _InRange(playerId, entityId):
            _Close(playerId)


def _Apply(entityId, slot, item):
    """界面槽位的新内容 (库存格式, 空为 None) 写回载具: 放不进的 (原作 mayPlace) 整组不写, 超过槽位上限 (原作 getMaxStackSize)
    的部分不写. 返回没写进载具的部分, 没有为 None."""
    global _writing
    inventory = VehicleServer.GetState(entityId)["Inventory"]
    if item == inventory.get(slot):
        return None
    extra = None
    if item is not None:
        # 原作 mayPlace 不含目标槽原来的物品 (交换时它已被拿走; 同种合堆时由上限裁剪)
        others = dict((other, value) for other, value in inventory.items() if other != slot)
        if InventoryLogic.CanPlace(VehicleServer.GetVehicleId(entityId), others, slot, item["newItemName"], SettingsServer.Get):
            item, extra = InventoryLogic.SplitStack(item, InventoryServer.MaxStackSize(entityId, slot, item))
        else:
            item, extra = None, item
    if item != inventory.get(slot):
        _writing = True
        try:
            InventoryServer.SetSlot(entityId, slot, item)
        finally:
            _writing = False
    return extra


def _Pull(playerId, entityId, slot):
    """界面 -> 载具: 读界面槽位写回载具, 没写进载具的部分从界面槽位拿掉, 退回背包 (背包满则掉在脚下).
    不能在容器事件里调用: 事件里读到的界面槽位还是改之前的内容 (实测)."""
    if _sessions.get(playerId) != entityId or VehicleServer.GetState(entityId) is None:
        return
    uiSlot = Config.SCREEN_SLOT_OFFSET + slot
    extra = _Apply(entityId, slot, InventoryLogic.SlotItem(_itemComp.GetPlayerUIItem(playerId, uiSlot, True, True)))
    if extra is not None:
        _Write(playerId, uiSlot, VehicleServer.GetState(entityId)["Inventory"].get(slot))
        serverUtil.GiveItems(playerId, [extra])


def Mirror(entityId, slot, item):
    """载具 -> 界面: InventoryServer.SetSlot 改写槽位后调用, 有人开着这架载具的界面时写进他的界面槽位."""
    playerId = _viewers.get(entityId)
    if playerId is not None and not _writing:
        _Write(playerId, Config.SCREEN_SLOT_OFFSET + slot, item)


def _OnContainerChanged(args):
    """放入 / 取出 (含交换, 合堆, 分堆, 拖出丢弃) 的事后事件: 先按事件给的改后内容写回载具, 下一帧 (引擎已改完界面槽位)
    再读一次界面槽位: 事件的改后内容不带 userData (实测), 由这次补上; 没写进载具的部分也在这次从界面拿掉并退回."""
    if args["collectionType"] != Config.UI_COLLECTION:
        return
    playerId = args["playerId"]
    entityId = _sessions.get(playerId)
    if entityId is None:
        return
    if VehicleServer.GetState(entityId) is None:
        _Close(playerId)
        return
    slot = InventoryLogic.VehicleSlot(VehicleServer.GetVehicleId(entityId), args["collectionIndex"])
    if slot is not None:
        _Apply(entityId, slot, InventoryLogic.SlotItem(args["afterItemDict"]))
        GameComp.AddTimer(0.0, _Pull, playerId, entityId, slot)


@Listen("PlayerAddCustomContainerItemServerEvent")
def PlayerAddCustomContainerItemServerEvent(args):
    _OnContainerChanged(args)


@Listen("PlayerRemoveCustomContainerItemServerEvent")
def PlayerRemoveCustomContainerItemServerEvent(args):
    _OnContainerChanged(args)


@Listen("PlayerTryPutCustomContainerItemServerEvent")
def PlayerTryPutCustomContainerItemServerEvent(args):
    """原作 Slot.mayPlace: 放进空槽或交换前按 CanPlace 拒绝 (服务端只有这个事件能取消; 往同种物品上合堆只触发 TryAdd,
    由事后的裁剪处理). 没有会话时不管: 那是别的模组的 netease_ui_container 界面 (槽位共享)."""
    entityId = _sessions.get(args["playerId"])
    if args["collectionType"] != Config.UI_COLLECTION or entityId is None:
        return
    slot = None
    if VehicleServer.GetState(entityId) is not None:
        slot = InventoryLogic.VehicleSlot(VehicleServer.GetVehicleId(entityId), args["collectionIndex"])
    if slot is None or not InventoryServer.CanPlace(entityId, slot, args["itemDict"]):
        args["cancel"] = True


@AllowCall
@InjectRPCPlayerId
def OpenVehicleScreen(playerId):
    """VehicleScreenClient: 骑乘时按了物品栏键 (原作 openCustomInventoryScreen), 打开所骑载具的界面 (任何座位)."""
    entityId = compFactory.CreateRide(playerId).GetEntityRider()
    if VehicleServer.GetState(entityId) is not None:
        Open(playerId, entityId)


@AllowCall
@InjectRPCPlayerId
def CloseVehicleScreen(playerId):
    """VehicleScreenClient: 载具界面弹出了, 结束发送者自己的会话."""
    _End(playerId)


@Listen("PlayerDieEvent")
def PlayerDieEvent(args):
    _Close(args["id"])


@Listen("PlayerIntendLeaveServerEvent")
def PlayerIntendLeaveServerEvent(args):
    _End(args["playerId"])


@Listen("DelServerPlayerEvent")
def DelServerPlayerEvent(args):
    # 没走 PlayerIntendLeave 就离开时界面槽位清不了, 标记留着, 下次进入游戏时清
    entityId = _sessions.pop(args["id"], None)
    _viewers.pop(entityId, None)


@Listen("ClientLoadAddonsFinishServerEvent")
def ClientLoadAddonsFinishServerEvent(args):
    if args["playerId"] not in _sessions:
        _Recover(args["playerId"])


@Listen(Events.EntityRemoveEvent)
def EntityRemoveEvent(args):
    if args["id"] in _viewers:
        _Close(_viewers[args["id"]])


@Listen(Events.ChunkAcquireDiscardedServerEvent)
def ChunkAcquireDiscardedServerEvent(args):
    for entityId in args["entities"]:
        if entityId in _viewers:
            _Close(_viewers[entityId])
