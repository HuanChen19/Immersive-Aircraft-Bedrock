# -*- coding: utf-8 -*-
"""11 个升级的属性加成, 照抄原作 D/aircraft_upgrades/<item>.json (键: 物品 id).

由 .AGENT/tools/gen_config.py 生成, 不要手改."""

UPGRADES = {
    "immersive_aircraft:eco_engine": {"engineSpeed": -0.2, "fuel": -0.75},
    "immersive_aircraft:enhanced_propeller": {"engineSpeed": 0.05, "friction": -0.75},
    "immersive_aircraft:gyroscope": {"wind": -1.0, "stabilizer": 0.03},
    "immersive_aircraft:gyroscope_dials": {"wind": -1.0, "stabilizer": 0.03, "dials": -1.0},
    "immersive_aircraft:gyroscope_hud": {"wind": -1.0, "stabilizer": 0.03, "hud": -1.0},
    "immersive_aircraft:hull_reinforcement": {"durability": 1.0},
    "immersive_aircraft:improved_landing_gear": {"acceleration": 0.75},
    "immersive_aircraft:industrial_gears": {"fuel": -0.2},
    "immersive_aircraft:nether_engine": {"engineSpeed": 0.3, "fuel": 0.3},
    "immersive_aircraft:steel_boiler": {"engineSpeed": 0.2, "fuel": 0.5},
    "immersive_aircraft:sturdy_pipes": {"engineSpeed": 0.08},
}
