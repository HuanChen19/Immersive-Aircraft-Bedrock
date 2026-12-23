# -*- coding: utf-8 -*-
"""26 个载具属性 (原作 C/item/upgrade/VehicleStat.java:9-40).

每项: (属性名, 是否越大越好, 载具数据未写时的默认值), 顺序同原作注册顺序.
"""

STATS = [
    ("engineSpeed", True, 0.0),
    ("verticalSpeed", True, 0.0),
    ("yawSpeed", True, 0.0),
    ("pitchSpeed", True, 0.0),
    ("pushSpeed", True, 0.0),
    ("brakeFactor", True, 0.95),
    ("acceleration", True, 1.0),
    ("durability", True, 1.0),
    ("fireResistance", True, 0.0),
    ("fuel", False, 1.0),
    ("friction", False, 0.015),
    ("glideFactor", True, 0.0),
    ("lift", True, 0.0),
    ("rollFactor", True, 0.0),
    ("groundPitch", True, 0.0),
    ("stabilizer", True, 0.0),
    ("wind", False, 0.0),
    ("mass", False, 1.0),
    ("hud", False, -1.0),
    ("dials", False, -1.0),
    ("groundFriction", False, 0.95),
    ("waterFriction", False, 0.9),
    ("lavaFriction", False, 0.7),
    ("rotationDecay", False, 0.97),
    ("horizontalDecay", False, 0.97),
    ("verticalDecay", False, 0.97),
]
