"""Rain section: a drop-down (closed until needed) holding one drop-down per kind of rain, each with an on/off switch,
plus one switch for all. FluidFlux rain (splashes.py) is built in; an add-on plugin can add more kinds through
extensions.add_rain().

Off = the rain actor is hidden in the editor and in Play, and tagged FFP_RainOff ('=<value>' appended when the kind of rain
keeps a value to give back on). The editor's own hiding isn't saved with a level, so a tagged actor is hidden again when
the panel loads.
"""
import traceback

import unreal

from . import checks, extensions, flux, splashes

T_RAIN = ('Rain you can see. Click to open or close. Rain here does not add water to the simulation; '
          'rain that fills the channel is a SOURCE, in the sources table.')
T_BOTH = 'Switch every rain below on or off together. A dash means some are on and some off.'
T_ON = ('Switch this rain on or off, in the editor and in Play. Your settings are kept. Save the level to keep it on or off.')
CS = unreal.CheckBoxState
OFF_TAG = 'FFP_RainOff'   # on an actor the panel switched off; '=<value>' appended: what its kind gives back


def off_tag(a):
    return next((t for t in flux.tags(a) if t == OFF_TAG or t.startswith(OFF_TAG + '=')), None)


def stored_value(a):
    """The value a switched-off actor gets back, or None."""
    t = off_tag(a)
    try:
        return float(t.split('=', 1)[1]) if t and '=' in t else None
    except ValueError:
        return None


def set_off_tag(a, value=None):
    t = OFF_TAG + ('=%g' % value if value is not None else '')
    a.tags = [x for x in a.tags if not str(x).startswith(OFF_TAG)] + [unreal.Name(t)]


def clear_off_tag(a):
    a.tags = [x for x in a.tags if not str(x).startswith(OFF_TAG)]


def kinds():
    """FluidFlux rain first, then any an add-on registered."""
    return [extensions.RainKind('flux', splashes.Section)] + [k for k in extensions.RAIN if k.key != 'flux']


def kind_of(a):
    return next((k for k in extensions.RAIN if k.owns(a)), None)


def is_on(a):
    return not (off_tag(a) or a.is_hidden_ed() or a.get_editor_property('hidden'))


def switch(a, on):
    """Show or hide one rain actor, in the editor and in Play."""
    k = kind_of(a)
    a.modify()
    if on:
        back = stored_value(a)
        clear_off_tag(a)
        if k:
            k.switch_on(a, back)
    elif not off_tag(a):
        set_off_tag(a, k.switch_off(a) if k else None)
    a.set_actor_hidden_in_game(not on)
    a.set_is_temporarily_hidden_in_editor(not on)


class Section:
    def __init__(self, ctx):
        self.ctx = ctx
        self.subs = []   # {'sec', 'cb', 'state'}
        self.both, self.both_state = None, None
        self.t_sync = 0.0

    # -- layout
    def build(self, parent):
        head, body = self.ctx.section(parent, 'rain', 'Rain', T_RAIN)
        self.both = self.ctx.check(head, 'On (all)', T_BOTH)
        for k in kinds():
            cls = k.section
            try:
                h, b = self.ctx.drop(body, k.key, cls.title, cls.tip)
                cb = self.ctx.check(h, 'On', k.switch_tip or T_ON)
                s = cls(self.ctx)
                s.build(b)
                self.subs.append({'sec': s, 'cb': cb, 'state': None})
            except Exception as e:
                self.ctx.say('%s failed: %s' % (cls.title, e))
                unreal.log_error('[FluidFluxPanel] ' + traceback.format_exc())
        for d in self.subs:   # the editor forgets its own hiding when a level is closed
            for a in d['sec'].actors:
                if off_tag(a) and not a.is_temporarily_hidden_in_editor():
                    a.set_is_temporarily_hidden_in_editor(True)
        self.sync()
        return body

    # -- switches
    def _now(self, d):
        return bool(d['sec'].actors) and all(flux.valid(a) and is_on(a) for a in d['sec'].actors)

    def sync(self):
        """Switches -> what the level shows (also when an actor was hidden with the outliner's eye)."""
        for d in self.subs:
            d['state'] = self._now(d)
            d['cb'].set_is_checked(d['state']); d['cb'].set_is_enabled(bool(d['sec'].actors))
        st = [d['state'] for d in self.subs if d['sec'].actors]
        self.both_state = CS.CHECKED if st and all(st) else CS.UNDETERMINED if any(st) else CS.UNCHECKED
        self.both.set_checked_state(self.both_state); self.both.set_is_enabled(bool(st))

    def set_on(self, subs, on):
        checks.not_playing('switching the rain')
        acts = [a for d in subs for a in d['sec'].actors if flux.valid(a)]
        with unreal.ScopedEditorTransaction('Rain on' if on else 'Rain off'):
            for a in acts:
                switch(a, on)
        names = ', '.join(a.get_actor_label() for a in acts)
        stuck = [a.get_actor_label() for a in acts if on and a.is_hidden_ed()]
        if stuck:
            self.ctx.warn('%s is on, but still hidden in the editor by its layer or level.' % ', '.join(stuck))
        else:
            self.ctx.say('Rain %s: %s. Save the level to keep it.' % ('on' if on else 'off', names))

    def tick(self, now):
        todo = None
        if self.both.get_checked_state() != self.both_state:
            todo = ([d for d in self.subs if d['sec'].actors], self.both.get_checked_state() == CS.CHECKED)
        else:
            for d in self.subs:
                if d['cb'].is_checked() != d['state']:
                    todo = ([d], d['cb'].is_checked()); break
        if todo:
            try:
                self.set_on(*todo)
            except checks.Problem as e:
                self.ctx.warn(str(e))
            self.sync()
        for d in self.subs:
            d['sec'].tick(now)
        if now - self.t_sync >= 1.0:
            self.t_sync = now
            self.sync()
