# -*- coding: utf-8 -*-
"""Approved Ore toggle and slider animations, independent of setting values."""
from functools import partial
from ...QuModLibs.Client import *
from . import SettingsAnimationConfig as modConfig


class OreControlAnimations(object):
    def __init__(self, screen):
        self.screen = screen
        self.is_destroying = False
        self.control_animations = set()
        self.toggle_animation_versions = {}
        self.toggle_animation_namespaces = {}
        self.slider_animation_versions = {}
        self.slider_animation_namespaces = {}
        self.slider_targets = {}

    def GetBaseUIControl(self, path):
        return self.screen.GetBaseUIControl(path)

    def SetToggle(self, toggle_path, enabled, animate=False):
        self.PlayToggle(toggle_path + '/animated_thumb',
                        modConfig.ORE_PREFERENCE_TOGGLE_ON_OFFSET if enabled else 0.0, animate)

    def SetSlider(self, slider_path, value, animate=False, pressed=False):
        value = float(value)
        if not 0.0 <= value <= 1.0:
            raise ValueError('Slider position must be between zero and one')
        paths = tuple(slider_path + '/' + name for name in ('slider_bar_default', 'slider_bar_hover'))
        if not animate:
            version = self.slider_animation_versions.get(paths[0], 0) + 1
            self.slider_animation_versions[paths[0]] = version
            self.OnSliderAnimationEnd(paths, value, version)
        elif value != self.slider_targets.get(paths[0]):
            # Only the layer of the current state is laid out (hovering or dragging hides slider_bar_default), read the start from it.
            start = self.slider_targets.get(paths[0], value)
            for path in paths:
                track = self.GetBaseUIControl(path)
                knob = self.GetBaseUIControl(path + '/animated_knob')
                if track is not None and knob is not None:
                    width, position = track.GetSize()[0], knob.GetFullPosition('x')
                    if position is not None and width > 0.0:
                        start = position['relativeValue'] + position['absoluteValue'] / width
            self.PlaySlider(max(0.0, min(1.0, start)), value, paths)
        self.slider_targets[paths[0]] = value
        for path in paths:
            knob = self.GetBaseUIControl(path + '/animated_knob')
            if knob is not None:
                state = 'pressed' if pressed else path.rsplit('/', 1)[-1]
                knob.asImage().SetSprite(modConfig.ORE_PREFERENCE_SLIDER_KNOB_TEXTURES[state])

    def Destroy(self):
        self.is_destroying = True
        for path, property_name in list(self.control_animations):
            control = self.GetBaseUIControl(path)
            if control is not None:
                self.RemoveControlAnimation(path, control, property_name)
        for namespace in self.toggle_animation_namespaces.values():
            for name, duration, easing, overshoot in modConfig.ORE_PREFERENCE_TOGGLE_PHASES:
                clientApi.UnregisterUIAnimation(namespace, name)
        for namespace in self.slider_animation_namespaces.values():
            for name in modConfig.ORE_PREFERENCE_SLIDER_ANIMATION_NAMES:
                clientApi.UnregisterUIAnimation(namespace, name)
        self.control_animations.clear()
        self.toggle_animation_versions.clear()
        self.slider_animation_versions.clear()
        self.toggle_animation_namespaces.clear()
        self.slider_animation_namespaces.clear()
        self.screen = None

    def RemoveControlAnimation(self, controlPath, control, propertyName):
        animKey = (controlPath, propertyName)
        if animKey in self.control_animations:
            control.RemoveAnimation(propertyName)
            self.control_animations.discard(animKey)

    def PlayToggle(self, path, target, animate):
        control = self.GetBaseUIControl(path)
        if control is None:
            return
        position = control.GetFullPosition('x')
        current = position['absoluteValue'] if position is not None else control.GetPosition()[0]
        version = self.toggle_animation_versions.get(path, 0) + 1
        self.toggle_animation_versions[path] = version
        self.RemoveControlAnimation(path, control, 'offset')
        if not animate or abs(current - target) <= 0.1:
            self.OnToggleAnimationEnd(path, target, version)
        else:
            namespace = self.toggle_animation_namespaces.get(path)
            if namespace is None:
                namespace = '%s_%x_%d' % (modConfig.ORE_PREFERENCE_TOGGLE_NAMESPACE,
                                          id(self), len(self.toggle_animation_namespaces))
                self.toggle_animation_namespaces[path] = namespace
            direction = 1.0 if target > current else -1.0
            animations = {'namespace': namespace}
            phases = modConfig.ORE_PREFERENCE_TOGGLE_PHASES
            for index, (animName, duration, easing, overshoot) in enumerate(phases):
                end = target + direction * overshoot
                settings = {'anim_type': 'offset', 'duration': duration, 'easing': easing,
                            'from': [current, 0.0], 'to': [end, 0.0]}
                if index + 1 < len(phases):
                    settings['next'] = '@%s.%s' % (namespace, phases[index + 1][0])
                animations[animName] = settings
                current = end
            registered = clientApi.RegisterUIAnimations(animations, True)
            added = registered and control.SetAnimation('offset', namespace, phases[0][0], False)
            if added:
                self.control_animations.add((path, 'offset'))
            callback = partial(self.OnToggleAnimationEnd, path, target, version)
            callbackSet = added and control.SetAnimEndCallback(phases[-1][0], callback)
            started = callbackSet and control.PlayAnimation('offset')
            if not started:
                self.OnToggleAnimationEnd(path, target, version)

    def OnToggleAnimationEnd(self, path, target, version):
        if not self.is_destroying and self.toggle_animation_versions.get(path) == version:
            control = self.GetBaseUIControl(path)
            if control is not None:
                self.RemoveControlAnimation(path, control, 'offset')
                control.SetFullPosition('x', {
                    'followType': 'none', 'relativeValue': 0.0, 'absoluteValue': target
                })

    def PlaySlider(self, startValue, targetValue, paths):
        """Animate both visual states with the original overshoot and rebound."""
        startValue, targetValue = float(startValue), float(targetValue)
        if not (0.0 <= startValue <= 1.0 and 0.0 <= targetValue <= 1.0):
            raise ValueError('slider values must be between 0.0 and 1.0')
        controls = []
        for path in paths:
            knob = self.GetBaseUIControl(path + '/animated_knob')
            fill = self.GetBaseUIControl(path + '/animated_fill')
            if knob is not None and fill is not None:
                controls.extend(((path + '/animated_knob', knob, 'offset', 'knob_slide'),
                                 (path + '/animated_fill', fill, 'clip', 'fill_slide')))
        if not paths or len(controls) != len(paths) * 2:
            return False
        version = self.slider_animation_versions.get(paths[0], 0) + 1
        self.slider_animation_versions[paths[0]] = version
        for controlPath, control, propertyName, animName in controls:
            self.RemoveControlAnimation(controlPath, control, propertyName)
        overshoot = targetValue + (targetValue - startValue) * modConfig.ORE_PREFERENCE_SLIDER_OVERSHOOT_RATIO
        overshoot = max(0.0, min(1.0, overshoot))
        namespace = self.slider_animation_namespaces.get(paths[0])
        if namespace is None:
            namespace = '%s_%x_%d' % (modConfig.ORE_PREFERENCE_SLIDER_ANIM_NAMESPACE,
                                      id(self), len(self.slider_animation_namespaces))
            self.slider_animation_namespaces[paths[0]] = namespace
        animations = {'namespace': namespace}
        stages = (
            ('slide', startValue, overshoot, modConfig.ORE_PREFERENCE_SLIDER_SLIDE_ANIMATION),
            ('settle', overshoot, targetValue, modConfig.ORE_PREFERENCE_SLIDER_SETTLE_ANIMATION),
        )
        for stage, begin, end, settings in stages:
            knobAnimation, fillAnimation = dict(settings), dict(settings)
            knobAnimation.update({'anim_type': 'offset',
                                  'from': [repr(begin * 100.0) + '%', 0],
                                  'to': [repr(end * 100.0) + '%', 0]})
            fillAnimation.update({'anim_type': 'clip', 'from': 1.0 - begin, 'to': 1.0 - end})
            if stage == 'slide':
                knobAnimation['next'] = '@%s.knob_settle' % namespace
                fillAnimation['next'] = '@%s.fill_settle' % namespace
            animations.update({'knob_' + stage: knobAnimation, 'fill_' + stage: fillAnimation})
        started = False
        if clientApi.RegisterUIAnimations(animations, True):
            added = [(controlPath, propertyName)
                     for controlPath, control, propertyName, animName in controls
                     if control.SetAnimation(propertyName, namespace, animName, False)]
            self.control_animations.update(added)
            callback = partial(self.OnSliderAnimationEnd, tuple(paths), targetValue, version)
            callbacks = [control.SetAnimEndCallback(animName.replace('slide', 'settle'), callback)
                         for controlPath, control, propertyName, animName in controls]
            if len(added) == len(controls) and all(callbacks):
                started = all([control.PlayAnimation(propertyName)
                               for controlPath, control, propertyName, animName in controls])
        if not started:
            self.OnSliderAnimationEnd(paths, targetValue, version)
        return bool(started)

    def OnSliderAnimationEnd(self, paths, target, version):
        # Old drag callbacks cannot overwrite a newer value or rebuilt controls.
        if not self.is_destroying and self.slider_animation_versions.get(paths[0]) == version:
            for path in paths:
                knob = self.GetBaseUIControl(path + '/animated_knob')
                fill = self.GetBaseUIControl(path + '/animated_fill')
                if knob is not None:
                    self.RemoveControlAnimation(path + '/animated_knob', knob, 'offset')
                    knob.SetFullPosition('x', {
                        'followType': 'parent', 'relativeValue': target, 'absoluteValue': 0.0
                    })
                if fill is not None:
                    self.RemoveControlAnimation(path + '/animated_fill', fill, 'clip')
                    fill.asImage().SetSpriteClipRatio(1.0 - target)
