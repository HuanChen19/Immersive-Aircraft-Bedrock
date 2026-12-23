# -*- coding: utf-8 -*-
ORE_PREFERENCE_TOGGLE_NAMESPACE = 'immersive_aircraft_ore_toggle_dynamic'
ORE_PREFERENCE_TOGGLE_ON_OFFSET = 15.0
ORE_PREFERENCE_TOGGLE_PHASES = (
    ('slide', 0.08, 'out_cubic', 1.125),
    ('rebound', 0.07, 'in_out_sine', -1.0),
    ('micro', 0.05, 'in_out_sine', 0.5),
    ('settle', 0.06, 'in_out_sine', 0.0)
)
ORE_PREFERENCE_SLIDER_ANIM_NAMESPACE = 'immersive_aircraft_ore_slider_dynamic'
ORE_PREFERENCE_SLIDER_OVERSHOOT_RATIO = 0.075
ORE_PREFERENCE_SLIDER_ANIMATION_NAMES = ('knob_slide', 'knob_settle', 'fill_slide', 'fill_settle')
ORE_PREFERENCE_SLIDER_SLIDE_ANIMATION = {'duration': 0.24, 'easing': 'out_cubic'}
ORE_PREFERENCE_SLIDER_SETTLE_ANIMATION = {'duration': 0.09, 'easing': 'in_out_cubic'}
ORE_PREFERENCE_SLIDER_KNOB_TEXTURES = {
    'slider_bar_default': 'textures/ui/immersive_aircraft/ore_ui/settings/controls/thumb',
    'slider_bar_hover': 'textures/ui/immersive_aircraft/ore_ui/settings/controls/thumb_hover',
    'pressed': 'textures/ui/immersive_aircraft/ore_ui/settings/controls/thumb_pressed'
}
