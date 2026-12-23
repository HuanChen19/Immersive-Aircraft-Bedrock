# -*- coding: utf-8 -*-
"""输入客户端: 逻辑按键层 (原作 AircraftInput / KeyBindings), 驾驶员 tickPilot 的本地部分, 开火 (原作 ClientMain), Ctrl + 数字换座.

逻辑键用原作 KeyBindings 的字段名: left right forward backward up down throttleUp throttleDown pull push use boost mouseControl freeLook
(不做下车键, 下车用原版潜行), 另加 nextSeat (手柄 / 触屏轮换座位). 键鼠在本模块读, 手柄与触屏经 SetHeld / Click 写进同一层.
"""
from ..QuModLibs.Client import *
from .. import clientUtil
from ..Config import Input as Config
from ..Script_Common import FxClient, MathLogic
from ..Script_Inventory import InventoryClient
from ..Script_Vehicle import SeatClient, SeatLogic, VehicleLogic
from . import InputLogic

_HUD = "hud_screen"
_CTRL = 17
_DIGIT_1 = 49
# 原作 PILOT_INPUT_SEND_INTERVAL: 输入没变时每这么多 tick 重发一次
_SEND_INTERVAL = 10
# 原版移动输入 GetInputVector() = (向左, 向前): 逻辑键 -> (分量下标, 符号)
_MOVE = {"left": (0, 1.0), "right": (0, -1.0), "forward": (1, 1.0), "backward": (1, -1.0), "push": (1, 1.0), "pull": (1, -1.0)}

# 后续块挂的钩子 (原作其他系统的方法), 参数都是载具实体 id:
# P20: 本地玩家是否在操作该载具的武器 (原作 getWeapons() 中有 operator 为本地玩家的; 战斗飞艇炮手见 P16)
OPERATES_WEAPON = []
# P20: 原作 clientFireWeapons
FIRE_WEAPONS = []
# P21: 各武器 tick 的客户端部分 (冷却, 望远镜), 每 tick 在开火之后调用 (原作开火在客户端 tick 开头, 武器 tick 在载具 tick 里);
# 本地玩家离开载具 (骑乘计时器停止) 时再以 None 调用一次
WEAPON_TICKS = []
# P26: 鼠标转向 (原作 MouseFlight.tick), 每 tick 在上报驾驶输入之前调用 fn(载具实体 id, 本地玩家是驾驶员),
# 返回随驾驶输入上报的视线目标 (目标偏航, 目标俯仰), 不控制的为 None; 转向输出由服务端物理算 (MouseFlightLogic.Steer)
STEERING = []

_viewComp = compFactory.CreatePlayerView(levelId)
_motionComp = compFactory.CreateActorMotion(playerId)
_rideComp = compFactory.CreateRide(playerId)
_itemComp = compFactory.CreateItem(playerId)

_keysDown = set()  # 按着的键盘键码
_binds = {}  # 逻辑键 -> 键盘键码 (0 为未绑定)
_sources = {"gamepad": {}, "touch": {}}  # 来源 -> {逻辑键: 强度}
_clicks = {}  # 逻辑键 -> 未消费的点击次数
_useHeld = False  # 原版使用键 (鼠标右键, 手柄左扳机) 按着
_rightTrigger = -1.0  # 手柄右扳机 0..1; 没用过手柄为 -1 (原作没有手柄时 controller.strength 返回 -1)
_ctrlSlot = -1  # 按下 Ctrl 时选中的快捷栏槽位
_ctrlSeat = False  # 这次按住 Ctrl 时按过数字换座 (期间不提示怎么下车, 免得盖掉 "座位 N")

_vehicle = None  # 正在驾驶 / 乘坐的载具 (20 Hz 计时器运行中)
_timer = None
_activeTicks = 0
_lastSent = None
_sendAge = 0
_lastPos = None

for _label, _key, _pad in Config.CUSTOM_KEYS.values():
    if _key:  # KeyBoardType 没有 "不绑定" 的值, 传 0 会报错且注册失败 (P29 实测)
        _viewComp.RegisterCustomKeyMapping(_label, _key, Config.CATEGORY)
    _viewComp.RegisterCustomGamepadMapping(_label, _pad, Config.CATEGORY)


@Listen("OnKeyboardControllerLayoutChangeClientEvent")
def RefreshBinds(args=None):
    """原版移动 / 跳跃键与自定义键的当前键码; 玩家在设置页改键后刷新."""
    layout = _viewComp.GetControllerLayout(0)
    _binds.clear()
    _binds.update(up=layout.get("jump", 0), throttleUp=layout.get("jump", 0), left=layout.get("left", 0), right=layout.get("right", 0),
                  forward=layout.get("forward", 0), push=layout.get("forward", 0), backward=layout.get("back", 0), pull=layout.get("back", 0))
    for name, (label, _, _) in Config.CUSTOM_KEYS.items():
        _binds[name] = _viewComp.GetKeyMappings(label)


RefreshBinds()


def InGame():
    """原作 strength 在打开界面时为 0: 只有 HUD 在最上层时才算输入."""
    return clientApi.GetTopUI() == _HUD


def Strength(key):
    """原作 AircraftInput.strength: 逻辑键强度 0..1, 各来源取最大; 打开界面时为 0."""
    if not InGame():
        return 0.0
    value = 1.0 if (_useHeld if key == "use" else _binds.get(key) in _keysDown) else 0.0
    if key in _MOVE:
        # 原版移动输入是单位向量 (斜向各约 0.71), 键盘按键另按整键算 (原作键位是 0 / 1); 摇杆与触屏轮盘是模拟量
        index, sign = _MOVE[key]
        value = max(value, sign * _motionComp.GetInputVector()[index])
    for source in _sources.values():
        value = max(value, source.get(key, 0.0))
    return value


def SetHeld(source, key, value):
    """手柄 / 触屏写入按住强度.

    :param source: "gamepad" 或 "touch"
    :param value: 0..1, 0 为松开
    """
    _sources[source][key] = MathLogic.Clamp(float(value), 0.0, 1.0)


def Click(key):
    """记一次点击 (原作 KeyMapping.consumeClick 的计数); 打开界面时不算."""
    if InGame():
        _clicks[key] = _clicks.get(key, 0) + 1


def ConsumeClick(key):
    """原作 consumeClick: 有未消费的点击时消费一次并返回 True."""
    if _clicks.get(key, 0) <= 0:
        return False
    _clicks[key] -= 1
    return True


def PendingClicks(key):
    """还没消费的点击次数."""
    return _clicks.get(key, 0)


def SetRightTrigger(value):
    """手柄右扳机 (原版攻击键) 力度 0..1, GamepadClient 写入; 飞机驾驶员把它当模拟油门 (原作 AircraftInput.throttleKey)."""
    global _rightTrigger
    _rightTrigger = MathLogic.Clamp(float(value), 0.0, 1.0)


def Throttle():
    """原作 AircraftInput.throttle: 手柄模拟油门 0..1; 没用手柄, 打开界面或按着键盘的油门键时为 -1 (改用键盘增量油门)."""
    if not InGame() or _rightTrigger < 0 or _binds.get("throttleUp") in _keysDown or _binds.get("throttleDown") in _keysDown:
        return -1.0
    return _rightTrigger


def _MainHandEmpty():
    return not _itemComp.GetCarriedItem()


def _OperatesWeapon(entityId):
    return any(check(entityId) for check in OPERATES_WEAPON)


def Vehicle():
    """本地玩家所骑的载具实体 id, 不在载具上为 None."""
    entityId = _rideComp.GetEntityRider()
    return entityId if clientUtil.VehicleId(entityId) else None


def IsPilot(entityId):
    """本地玩家是该载具的驾驶员 (0 号座)."""
    return SeatClient.LocalSeat(entityId) == 0


def GuideContext(entityId):
    """InputLogic.GuideVisible 除键名外的参数: (驾驶员, 飞机, canBoost, 主手空且操作着武器)."""
    return (IsPilot(entityId), VehicleLogic.IsAirplane(clientUtil.VehicleId(entityId)), InventoryClient.CanBoost(entityId),
            _MainHandEmpty() and _OperatesWeapon(entityId))


def RequestSeat(entityId, seat, slot=-1):
    """换到 seat 号座 (原作 changeSeat, 与座位上的乘客交换); 座位号越界时只切回快捷栏槽位 slot."""
    Call("OnChangeSeat", seat if 0 <= seat < SeatLogic.PassengerSpace(clientUtil.VehicleId(entityId)) else -1, slot)


@Listen(Events.OnKeyPressInGame)
def OnKeyPressInGame(args):
    global _ctrlSlot, _ctrlSeat
    key = int(args["key"])
    if args["isDown"] != "1":
        _keysDown.discard(key)
        if key == _CTRL:
            _ctrlSeat = False
        return
    if key in _keysDown:
        # 按住时的重复事件
        return
    _keysDown.add(key)
    if key == _CTRL:
        _ctrlSlot = _itemComp.GetSlotId()
    if args["screenName"] != _HUD:
        return
    # 原作 KeyboardHandlerMixin: 骑乘时 Ctrl + 1..9 换到 数字 - 1 号座, 小于座位数才发送, 且不切换快捷栏
    entityId = Vehicle()
    if entityId and _CTRL in _keysDown and _DIGIT_1 <= key < _DIGIT_1 + 9:
        RequestSeat(entityId, key - _DIGIT_1, _ctrlSlot)
        _ctrlSeat = True
    for name in Config.CLICK_KEYS:
        if _binds.get(name) == key:
            Click(name)


@Listen(Events.RightClickBeforeClientEvent)
def RightClickBeforeClientEvent(args):
    """原版使用键按下. 骑乘时主手为空且本地玩家操作着武器: 右键只开火, 拦截原版交互."""
    global _useHeld
    _useHeld = True
    entityId = Vehicle()
    if entityId and _MainHandEmpty() and _OperatesWeapon(entityId):
        args["cancel"] = True


@Listen(Events.RightClickReleaseClientEvent)
def RightClickReleaseClientEvent(args):
    global _useHeld
    _useHeld = False


@Listen(Events.LeftClickBeforeClientEvent)
def LeftClickBeforeClientEvent(args):
    """原作 consumesAttack: 飞机驾驶员扣着手柄右扳机 (油门) 时不触发原版攻击 / 挖掘."""
    entityId = Vehicle()
    if _rightTrigger > 0 and entityId and IsPilot(entityId) and VehicleLogic.IsAirplane(clientUtil.VehicleId(entityId)):
        args["cancel"] = True


@Listen(Events.StartRidingClientEvent)
def StartRidingClientEvent(args):
    """本地玩家上载具: 开始 20 Hz 计时器 (原作这些逻辑在载具 tick 与客户端 tick 里)."""
    global _vehicle, _timer, _activeTicks, _lastSent
    if args["actorId"] != playerId or not clientUtil.VehicleId(args["victimId"]):
        return
    _vehicle = args["victimId"]
    _activeTicks = 0
    _lastSent = None
    _ClearHeld()
    if _timer is None:
        _timer = GameComp.AddRepeatedTimer(0.05, _Tick)


def _Stop():
    global _vehicle, _timer
    GameComp.CancelTimer(_timer)
    _vehicle = _timer = None
    _clicks.clear()
    for tick in WEAPON_TICKS:
        tick(None)


def _ClearHeld():
    """清掉按住与点击状态. 界面打开或窗口失焦时按键弹起收不到 (原作此时 strength 为 0), 所以上车时和界面打开时清.

    shortcut: 没有窗口失焦接口, 骑乘中切出窗口而没弹出界面时按键会卡到再按一次; 网易 PC 失焦会弹暂停界面, 一般遇不到.
    """
    global _useHeld, _ctrlSeat
    _useHeld = _ctrlSeat = False
    _keysDown.clear()
    _clicks.clear()
    for source in _sources.values():
        source.clear()


def _Tick():
    """每 tick: 原作 tickPilot (本地乘客提示, 助推, 驾驶输入上报) 与 ClientMain 开火."""
    global _activeTicks, _lastSent, _sendAge, _lastPos
    entityId = _vehicle
    if Vehicle() != entityId:
        _Stop()
        return
    if not InGame():
        _ClearHeld()
    vehicleId = clientUtil.VehicleId(entityId)
    airplane = VehicleLogic.IsAirplane(vehicleId)
    pilot = IsPilot(entityId)
    pos = compFactory.CreatePos(entityId).GetFootPos()
    speed = MathLogic.Length(MathLogic.Sub(pos, _lastPos)) if _lastPos else 0.0
    _lastPos = pos
    # 着地静止时按 "下" 提示怎么下车 (原作提示下车键, 基岩版下车用原版潜行)
    if Strength("throttleDown" if airplane else "down") > 0 and not _ctrlSeat \
            and compFactory.CreateAttr(entityId).isEntityOnGround() and speed < 0.01:
        FxClient.ShowActionBar("immersive_aircraft.mount_onboard")
    # 原作驾驶员客户端判断 canBoost 后上报 (服务端 InventoryServer.OnBoost 再校验), 本机播发射音
    if ConsumeClick("boost") and pilot and InventoryClient.CanBoost(entityId):
        Call("OnBoost")
        FxClient.PlaySound("firework.launch", pos)
    seat = SeatClient.LocalSeat(entityId)
    if ConsumeClick("nextSeat") and seat >= 0:
        RequestSeat(entityId, (seat + 1) % SeatLogic.PassengerSpace(vehicleId))
    target = (None, None)
    for steer in STEERING:
        target = steer(entityId, pilot)
    if pilot:
        sent = InputLogic.PilotInput(Strength, airplane) + (Throttle(), Strength("throttleDown")) + target
        _sendAge += 1
        if sent != _lastSent or _sendAge >= _SEND_INTERVAL:
            Call("OnPilotInput", *sent)
            _lastSent, _sendAge = sent, 0
    else:
        _lastSent = None
    # 原作 ClientMain: 上车满 20 tick 后, 使用键强度 > 0.5 且主手空时每 tick 开火
    _activeTicks += 1
    if _activeTicks > 20 and Strength("use") > 0.5 and _MainHandEmpty():
        for fire in FIRE_WEAPONS:
            fire(entityId)
    for tick in WEAPON_TICKS:
        tick(entityId)
