# -*- coding: utf-8 -*-
"""载具实体服务端: 状态容器 (按实体 id, 后续块都往这里加字段), 同步字段, 实体存档, 物品数据往返, 销毁与掉落."""
from ..QuModLibs.Server import *
from ..Config import Items as ItemsConfig
from ..Script_Common import FxServer, MathLogic
from ..Script_Render import DyeLogic
from ..Script_Settings import SettingsServer
from . import EngineLogic, PhysicsLogic, SeatLogic, VehicleLogic

_ITEM_KEYS = ("newItemName", "newAuxValue", "count")
_CLIENT_SYNC = "Script_Vehicle.VehicleClient.OnVehicleSync"
# 原作追踪距离最大的载具 (战斗飞艇 clientTrackingRange 16 区块)
_SYNC_RANGE = 256.0

# 实体 id -> 状态; 持久字段的键名同原作存档 NBT, 在实体 ExtraData 里各存一个同名键
_states = {}


def _Default(vehicleId):
    """新载具的状态; Fuel<i> 每个锅炉槽一个. Inventory: 槽位号 -> 物品信息字典, 只存非空槽. SeatAssignments: 乘客实体 id -> 座位号.

    小写开头的是不存档字段, 键名同原作字段:
    seatsNeedReconciliation 为真时下个 tick 校正座位 (原作首 tick 必校正一次); seatPositions: 引擎座位号 -> 已写入的座位坐标.
    驾驶输入 (InputServer 写入, 物理读取): pilotInput (x, y, z); throttle 手柄模拟油门 0..1, -1 为键盘增量油门; brake 油门减键强度;
    inputPilot 上报输入的驾驶员 (没有为 None); pilotInputAge 距上次收到输入的 tick 数;
    鼠标转向 (P26): manualInput 上报的 (x, y, z), steerTarget (目标偏航, 目标俯仰), 不控制的为 None; 有目标时物理每 tick 按
    MouseFlightLogic.Steer 由 manualInput 算出 pilotInput.
    物理 (PhysicsServer / PhysicsLogic): yRot / xRot / roll 偏航, 俯仰 (规范到 [-180, 180)), 翻滚; deltaMovement 速度 (格 / tick);
    tickCount 加载后的 tick 数; onGround, horizontalCollision, verticalCollision 上一次位移的碰撞结果;
    movement 上一次写给引擎的位移, prediction 该位移的预测终点, gravity 该位移时的重力 (原作 move 里的 getGravity),
    这三项给碰撞伤害用; wasTouchingWater, isInLava 本 tick 的流体状态;
    inWaterLevel 入水程度 0..1; lastY 滑翔用的上一 tick 高度 (原作 AircraftEntity.lastY, 0 表示不滑翔);
    lastPos / secondLastPos 每 10 tick 的位置采样 (原作 VehicleEntity.lastX.. / secondLastX.., 见 PhysicsLogic.SpeedVector);
    previousPilot 上一 tick 的驾驶员; pressingInterpolatedX / Y / Z 驾驶输入的插值器;
    previousThrottle 飞机上一 tick 的手柄油门 (原作 AirplaneEntity.previousThrottle, 原作在驾驶员客户端上).
    引擎 (EngineServer / EngineLogic): engineTarget 引擎目标 0..1; enginePower 功率的插值器; lastFuelState 燃料提示状态;
    fuelDirty 燃料箱有还没落盘的消耗.
    伤害 (DamageServer / DamageLogic): hurtTime, hurtDir, damage 受击摇晃; inFireDamageCooldown 站在火里的伤害冷却;
    hitboxAngles 上次检查附加碰撞盒时的量化角度, hitboxCenters 上次写进 custom_hit_test 的各盒中心;
    interactFull 实体当前的交互组件组是满血的 "打开" (True) 还是 "修理" (False), None 为加载后还没设.
    库存 (InventoryServer / PhysicsServer): boost 剩余助推 tick (原作 BOOST, 原作也不存档).
    炮塔 (SeatServer.TickTurret, 只有战斗飞艇): turretYaw / turretPitch 炮塔偏航与俯仰的插值器 (原作 WarshipEntity).
    武器 (WeaponServer): weapons 武器槽号 -> (槽内物品字典, [每个挂点的状态]), 原作 Weapon 实例, 也不存档;
    战斗飞艇的内置炮塔在 -1 号 (物品为 None).
    synced: 已同步给客户端的字段, pending: 记下了还没发的字段 (见 Sync).
    本 tick 的公共查询结果 (SeatServer 在每个 tick 开头写, 同一 tick 里 InputServer, PhysicsServer, DamageServer, EngineServer 共用;
    tick 之外 (事件, 客户端请求) 不要读, 可能已过期): riders 乘客 id 列表, pilot 0 号座的乘客, pilotIsPlayer 他是不是玩家.
    停放休眠 (PhysicsLogic.IsIdle): idleTicks 连续稳定停放的 tick 数, 清零即唤醒; dormant 这一 tick 跳过, 各 tick 监听直接返回.
    """
    steps = PhysicsLogic.HOOKS[vehicleId]["inputSteps"]
    state = {"VehicleHealth": 1.0, "SeatAssignments": {}, "Inventory": {}, "Color": -1, "CustomName": None,
             "seatsNeedReconciliation": True, "seatPositions": {},
             "pilotInput": (0.0, 0.0, 0.0), "throttle": -1.0, "brake": 0.0, "inputPilot": None, "pilotInputAge": 0,
             "manualInput": (0.0, 0.0, 0.0), "steerTarget": (None, None),
             "yRot": 0.0, "xRot": 0.0, "roll": 0.0, "deltaMovement": (0.0, 0.0, 0.0), "tickCount": 0,
             "onGround": False, "horizontalCollision": False, "verticalCollision": False, "movement": None, "prediction": None,
             "gravity": 0.0, "wasTouchingWater": False, "isInLava": False, "inWaterLevel": 0.0, "lastY": 0.0,
             "lastPos": (0.0, 0.0, 0.0), "secondLastPos": (0.0, 0.0, 0.0), "previousPilot": None,
             "pressingInterpolatedX": MathLogic.InterpolatedFloat(steps),
             "pressingInterpolatedY": MathLogic.InterpolatedFloat(steps),
             "pressingInterpolatedZ": MathLogic.InterpolatedFloat(steps), "previousThrottle": 0.0,
             "engineTarget": 0.0, "enginePower": MathLogic.InterpolatedFloat(20.0), "lastFuelState": EngineLogic.NEVER,
             "fuelDirty": False,
             "hurtTime": 0, "hurtDir": 1, "damage": 0.0, "inFireDamageCooldown": 0, "hitboxAngles": None, "hitboxCenters": None,
             "interactFull": None, "boost": 0, "weapons": {}, "synced": {}, "pending": {},
             "riders": [], "pilot": None, "pilotIsPlayer": False, "idleTicks": 0, "dormant": False}
    for key in EngineLogic.FuelKeys(vehicleId):
        state[key] = 0
    if SeatLogic.HasTurret(vehicleId):
        state["turretYaw"], state["turretPitch"] = MathLogic.InterpolatedFloat(5.0), MathLogic.InterpolatedFloat(5.0)
    return state


@Listen(Events.AddEntityServerEvent)
def AddEntityServerEvent(args):
    """载具生成或随区块从存档加载时读回存档字段."""
    vehicleId = VehicleLogic.VehicleIdOf(args["engineTypeStr"])
    if vehicleId:
        state = _Default(vehicleId)
        saved = compFactory.CreateExtraData(args["id"]).GetWholeExtraData() or {}
        state.update((key, value) for key, value in saved.items() if key in state)
        _states[args["id"]] = state
        # 原作 DYE_COLOR 同步数据, 客户端按它算机身色 (DyeClient)
        Sync(args["id"], {"color": state["Color"]})


@Listen(Events.EntityRemoveEvent)
def EntityRemoveEvent(args):
    _states.pop(args["id"], None)


@Listen(Events.ChunkAcquireDiscardedServerEvent)
def ChunkAcquireDiscardedServerEvent(args):
    # 随区块卸载的实体不触发 EntityRemoveEvent
    for entityId in args["entities"]:
        _states.pop(entityId, None)


def GetState(entityId):
    """已加载载具的状态 dict (改了持久字段后调用 Save); 不是载具时返回 None."""
    return _states.get(entityId)


def GetVehicleId(entityId):
    """实体的载具 id (如 biplane), 不是载具时返回 None."""
    return VehicleLogic.VehicleIdOf(compFactory.CreateEngineType(entityId).GetEngineTypeStr())


def Save(entityId, *keys):
    """把状态里的这些字段写进实体存档. 字段变化时调用, 不要每 tick 调."""
    comp = compFactory.CreateExtraData(entityId)
    for key in keys:
        comp.SetExtraData(key, _states[entityId][key], False)
    comp.SaveExtraData()


def Sync(entityId, fields, later=False):
    """同步给客户端的字段 (原作 SynchedEntityData, 客户端用 VehicleClient.Get 读): 只发值变了的字段, 只发给附近玩家;
    之后才看到这架载具的客户端会来要全量 (OnVehicleSeen). 调用方自己按需要的精度量化, 免得每 tick 都发.

    :param fields: {字段名: 数字或 bool; 功能槽为物品信息字典或 None (InventoryServer)}
    :param bool later: 只记下, 与这架载具下一次 Sync 合成一个包. 给载具 tick 里的常规字段用, 每个 tick 末尾 EngineServer 会发出
    """
    state = _states[entityId]
    synced, pending = state["synced"], state["pending"]
    changed = dict((key, value) for key, value in fields.items() if synced.get(key) != value)
    synced.update(changed)
    pending.update(changed)
    if later or not pending:
        return
    state["pending"] = {}
    dim = compFactory.CreateDimension(entityId).GetEntityDimensionId()
    pos = compFactory.CreatePos(entityId).GetFootPos()
    # InventoryServer 在 AddEntityServerEvent 里就调用, 那时还没有客户端看得到载具; 取不到位置时只记下, 等客户端要全量
    players = FxServer.PlayersNear(dim, pos, _SYNC_RANGE, False) if pos else []
    if players:
        MultiClientsCall(players, _CLIENT_SYNC, entityId, pending)


@AllowCall
@InjectRPCPlayerId
def OnVehicleSeen(playerId, entityId):
    """VehicleClient: 客户端刚开始显示这架载具, 补发全部同步字段."""
    state = _states.get(entityId) if isinstance(entityId, basestring) else None
    if state is not None and state["synced"]:
        FxServer.ForgetPlayers()
        Call(playerId, _CLIENT_SYNC, entityId, state["synced"])


def ReadItemTag(entityId, item):
    """原作 readItemTag: 从载具物品的 userData 恢复自定义名 (display.Name), 染色 (customColor, 引擎 minecraft:dyeable 的字段),
    库存 (Inventory), 并存档."""
    userData = item.get("userData") or {}
    state = _states[entityId]
    if "Name" in userData.get("display", {}):
        state["CustomName"] = userData["display"]["Name"]["__value__"]
    color = DyeLogic.ItemColor(userData)
    if color >= 0:
        state["Color"] = color
        Sync(entityId, {"color": color})
    if "Inventory" in userData:
        state["Inventory"] = dict((tag["Slot"]["__value__"], _ItemFromTag(tag)) for tag in userData["Inventory"])
    Save(entityId, "CustomName", "Color", "Inventory")


def _ItemFromTag(tag):
    # userData 读回的值都包成 {"__type__", "__value__"}; 物品自己的 userData 保持原样, 生成物品时引擎照收
    item = dict((key, tag[key]["__value__"]) for key in _ITEM_KEYS)
    if "userData" in tag:
        item["userData"] = tag["userData"]
    return item


def _ItemTag(vehicleId, state):
    """原作 addItemTag: 载具物品; userData 存库存 (每个非空槽一项, 带槽位号 Slot), 染色 (>= 0 才存, customColor), 自定义名.
    customTips 的 %name% 是显示名 (已含描述, 见 gen_recipes.py; 有自定义名时只剩名字), 在后面追加 "包含 N 件物品" (原作 VehicleItem.appendHoverText, 有 CONTAINER 就显示)."""
    inventory = []
    for slot, item in sorted(state["Inventory"].items()):
        tag = dict((key, item[key]) for key in _ITEM_KEYS)
        tag["Slot"] = slot
        if item.get("userData"):
            tag["userData"] = item["userData"]
        inventory.append(tag)
    userData = {"Inventory": inventory}
    if state["Color"] >= 0:
        userData["customColor"] = DyeLogic.ColorTag(state["Color"])
    if state["CustomName"]:
        userData["display"] = {"Name": state["CustomName"]}
    return {"newItemName": "immersive_aircraft:" + vehicleId, "newAuxValue": 0, "count": 1, "userData": userData,
            "customTips": "%name%" + ItemsConfig.INVENTORY_TIP % len(inventory)}


def Destroy(entityId, creative=False, drop=True):
    """移除载具并按配置掉落; 状态随即丢弃 (相当于原作 isRemoved, 之后 GetState 为 None).

    creative 为真 (创造模式玩家攻击, 原作 hurt): 散落库存, 不掉载具物品.
    否则 (血量归零, 原作 applyDamage): 实体掉落规则与 enableDropsForNonPlayer 都开时散落库存, 再按 dropAircraft 掉载具物品
    (带剩余库存, 颜色, 自定义名). 原作在移除与掉落之间爆炸, 调用方要在调用前爆炸, 掉落物才不被炸掉.
    散落 (原作 dropInventory): 货舱槽按 dropInventory, 功能槽按 dropUpgrades, 掉出的槽位清空.
    drop 为假 (原作 discard: 掉出世界, /kill) 时什么都不掉.
    """
    vehicleId = GetVehicleId(entityId)
    state = _states.pop(entityId)
    dim = compFactory.CreateDimension(entityId).GetEntityDimensionId()
    pos = compFactory.CreatePos(entityId).GetFootPos()
    DestroyEntity(entityId)
    if not drop or not creative and not (GameComp.GetGameRulesInfoServer()["cheat_info"]["entities_drop_loot"]
                                         and SettingsServer.Get("enableDropsForNonPlayer")):
        return
    inventory = state["Inventory"]
    for slot in sorted(inventory):
        if SettingsServer.Get("dropInventory" if VehicleLogic.IsCargoSlot(vehicleId, slot) else "dropUpgrades"):
            System.CreateEngineItemEntity(inventory.pop(slot), dim, pos)
    if not creative and SettingsServer.Get("dropAircraft"):
        System.CreateEngineItemEntity(_ItemTag(vehicleId, state), dim, pos)
