# -*- coding: utf-8 -*-
"""共生原展开动画参数, 内容高度由目标实际布局提供."""
ANIM_NAMESPACE = "immersive_aircraft_settings_expand_dynamic"
ANIMATION_NAMES = ('expand', 'settle', 'collapse', 'fade')
EXPAND_ANIMATION = {'duration': 0.18, 'easing': 'out_cubic'}
SETTLE_ANIMATION = {'duration': 0.08, 'easing': 'in_out_cubic'}
COLLAPSE_ANIMATION = {'duration': 0.18, 'easing': 'in_cubic'}
OVERSHOOT = 4.0
DROPDOWN_ANIMATION = {'duration': 0.32, 'easing': 'in_out_cubic'}
SIZE_ANIMATIONS = {"dropdown": DROPDOWN_ANIMATION, "expand": EXPAND_ANIMATION, "collapse": COLLAPSE_ANIMATION}
