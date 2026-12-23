# -*- coding: utf-8 -*-
"""输入服务端: 收驾驶员上报的驾驶输入并校验 (原作 receivePilotInput / validatePilotInput), 换座请求.

驾驶输入写进载具状态 (VehicleServer 的 pilotInput, throttle, brake; 鼠标转向另有 manualInput, steerTarget), 由服务端物理读取.
"""
from ..QuModLibs.Server import *
from ..Script_Vehicle import SeatServer, VehicleServer
from . import InputLogic

# 原作 PILOT_INPUT_TIMEOUT: 这么多 tick 收不到输入就清零
_TIMEOUT = 30


@AllowCall
@InjectRPCPlayerId
def OnPilotInput(playerId, x, y, z, throttle, brake, targetYaw, targetPitch):
    """原作 receivePilotInput: 只收所骑载具的驾驶员 (0 号座), 活着, 值都有限; 夹到 [-1, 1].
    目标偏航 / 俯仰是开着鼠标转向时的视线 (P26), 物理按它改写左右与推拉输入 (MouseFlightLogic.Steer)."""
    entityId = compFactory.CreateRide(playerId).GetEntityRider()
    state = VehicleServer.GetState(entityId)
    cleaned = InputLogic.CleanInput((x, y, z, throttle, brake, targetYaw, targetPitch))
    if state is None or cleaned is None or SeatServer.Pilot(entityId) != playerId or not GameComp.IsEntityAlive(playerId):
        return
    state["pilotInput"], state["throttle"], state["brake"], state["steerTarget"] = cleaned
    state["manualInput"] = state["pilotInput"]
    state["inputPilot"] = playerId
    state["pilotInputAge"] = 0


@Listen(Events.EntityTickServerEvent)
def EntityTickServerEvent(args):
    """原作 validatePilotInput (tick 开头, 座位校正之后): 上报者不再是骑在车上的活着的驾驶员, 或超时, 输入清零."""
    entityId = args["entityId"]
    state = VehicleServer.GetState(entityId)
    if state is None or state["inputPilot"] is None or state["dormant"]:
        return
    pilot = state["inputPilot"]
    # 先比较再计数: 收到输入的那个 tick 算第 0 tick, 同原作 gameTime - lastReceive >= 30
    if state["pilotInputAge"] >= _TIMEOUT or state["pilot"] != pilot or not GameComp.IsEntityAlive(pilot):
        state["pilotInput"], state["throttle"], state["brake"] = (0.0, 0.0, 0.0), -1.0, 0.0
        state["manualInput"], state["steerTarget"] = (0.0, 0.0, 0.0), (None, None)
        state["inputPilot"] = None
    else:
        state["pilotInputAge"] += 1


@AllowCall
@InjectRPCPlayerId
def OnChangeSeat(playerId, seat, slot):
    """换座 (Ctrl + 数字 / 轮换座位键), 座位号由 SeatServer 校验.

    slot 为按 Ctrl 时选中的快捷栏槽位: 原作拦截了 Ctrl + 数字, 基岩版拦不住数字键切换快捷栏, 所以切回去; -1 为不切.
    """
    SeatServer.RequestChangeSeat(playerId, seat)
    if isinstance(slot, int) and 0 <= slot <= 8:
        compFactory.CreatePlayer(playerId).ChangeSelectSlot(slot)
