# -*- coding: utf-8 -*-
"""服务端通用工具."""
import math

from .QuModLibs.Server import *

_FLUIDS = {"minecraft:water": "water", "minecraft:flowing_water": "water",
           "minecraft:lava": "lava", "minecraft:flowing_lava": "lava"}
# 方块调色板里表示有流体的名字; GetLiquidBlock 把气泡柱报成水, 调色板里是它自己的名字
_WET = frozenset(_FLUIDS) | frozenset(["minecraft:bubble_column"])
# 格数超过它时先用一次调色板查询排除没有流体的情况: 一次约 40 us, 与大小几乎无关, 逐格查询每格约 1 us (实测)
_PALETTE_CELLS = 48
_blockInfo = compFactory.CreateBlockInfo(levelId)
_blockComp = compFactory.CreateBlock(levelId)


def FluidSurfaces(pos, width, height, dim):
    """碰撞箱 (脚底 pos, 缩 0.001, 同原版 updateFluidHeightAndDoFluidPushing) 覆盖的每格流体, 按 x, y, z 的顺序.

    :return: [(方块坐标, "water" 或 "lava", 水面 y)], 水面同 FluidSurface
    """
    x, y, z = pos
    half = width / 2.0 - 0.001
    low = int(math.floor(x - half)), int(math.floor(y + 0.001)), int(math.floor(z - half))
    high = int(math.ceil(x + half)) - 1, int(math.ceil(y + height - 0.001)) - 1, int(math.ceil(z + half)) - 1
    return _Fluids(low, high, dim)


def FluidSurface(pos, dim):
    """该格流体 (含含水方块, 气泡柱算水) 的种类与水面 y (原版 y + FluidState.getHeight); 没有流体时为 None.

    getHeight: 上方是同种流体时满格, 否则流体量 / 9 (源与下落的流体 8, 流动的 8 - 深度).

    :return: ("water" 或 "lava", 水面 y) 或 None
    """
    fluids = _Fluids(pos, pos, dim)
    return fluids[0][1:] if fluids else None


def _Fluids(low, high, dim):
    """方块 low ~ high (含两端) 的流体, 见 FluidSurfaces; 箱内的上方格不重复查询."""
    xs, ys, zs = [range(a, b + 1) for a, b in zip(low, high)]
    if len(xs) * len(ys) * len(zs) > _PALETTE_CELLS and not _HasFluid(low, high, dim):
        return []
    get = _blockInfo.GetLiquidBlock
    found = {}
    order = []
    for x in xs:
        for y in ys:
            for z in zs:
                liquid = get((x, y, z), dim)
                if liquid and liquid["name"] in _FLUIDS:
                    found[(x, y, z)] = _FLUIDS[liquid["name"]]
                    order.append((x, y, z, liquid["aux"]))
    result = []
    for x, y, z, aux in order:
        fluid = found[(x, y, z)]
        above = (x, y + 1, z)
        if y < high[1]:
            full = found.get(above) == fluid
        else:
            liquid = get(above, dim)
            full = bool(liquid) and _FLUIDS.get(liquid["name"]) == fluid
        result.append(((x, y, z), fluid, y + 1.0 if full else y + (8 - (aux if aux < 8 else 0)) / 9.0))
    return result


def _HasFluid(low, high, dim):
    """这些方块里有没有流体 (含含水层); 全是空气时调色板为 None (实测)."""
    palette = _blockComp.GetBlockPaletteBetweenPos(dim, low, high, True)
    if palette is None:
        return False
    data = palette.SerializeBlockPalette()
    return any(name in _WET for layer in ("common", "extra") for name, _ in data[layer])


def CauseFoodExhaustion(playerId, exhaustion):
    """原版 Player.causeFoodExhaustion (原版知识): 创造模式 (abilities.invulnerable) 不生效; 消耗度上限 40 (FoodData.addExhaustion)."""
    if GameComp.GetPlayerGameType(playerId) != enum.GameType.Creative:
        comp = compFactory.CreatePlayer(playerId)
        comp.SetPlayerCurrentExhaustionValue(min(40.0, comp.GetPlayerCurrentExhaustionValue() + exhaustion))


def GiveItems(playerId, items):
    """物品退回玩家背包: 每件放进一个空格, 没有空格 (或放不进) 就在脚下生成掉落物.
    不并进已有的堆: SpawnItemToPlayerInv 并堆溢出时只放进一部分却返回失败, 再整堆掉落就多出来了."""
    itemComp = compFactory.CreateItem(playerId)
    free = [slot for slot, item in enumerate(itemComp.GetPlayerAllItems(enum.ItemPosType.INVENTORY) or ())
            if not item or item.get("count", 0) <= 0]
    for item in items:
        if free and itemComp.SpawnItemToPlayerInv(item, playerId, free.pop(0)):
            continue
        System.CreateEngineItemEntity(item, compFactory.CreateDimension(playerId).GetEntityDimensionId(),
                                      compFactory.CreatePos(playerId).GetFootPos())


def Explode(sourceId, pos, radius, fire, breaks):
    """原版 level.explode(sourceId, ...): 网易爆炸接口没有维度参数, 按 playerId 所在维度爆炸 (BoMD 实测),
    所以传一个与 sourceId 同维度的玩家; 那个维度没有玩家且不是主世界时不爆.

    :param bool breaks: 是否破坏方块
    """
    dim = compFactory.CreateDimension(sourceId).GetEntityDimensionId()
    players = [player for player in serverApi.GetPlayerList()
               if compFactory.CreateDimension(player).GetEntityDimensionId() == dim]
    if players or dim == 0:
        compFactory.CreateExplosion(levelId).CreateExplosion(tuple(pos), radius, fire, breaks, sourceId,
                                                             players[0] if players else None)


def EyeInWater(entityId, height):
    """原版 isEyeInFluid(WATER): 眼睛 (默认高 0.85 倍) 下移 1/9 格处所在格的水面高于该点.

    :param float height: 实体碰撞箱高度
    """
    x, y, z = compFactory.CreatePos(entityId).GetFootPos()
    dim = compFactory.CreateDimension(entityId).GetEntityDimensionId()
    eyeY = y + height * 0.85 - 0.1111111119389534
    surface = FluidSurface((int(math.floor(x)), int(math.floor(eyeY)), int(math.floor(z))), dim)
    return surface is not None and surface[0] == "water" and surface[1] > eyeY
