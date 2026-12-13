"""Hooks for add-on plugins that extend the panel without changing it.

An add-on is a separate plugin with its own Content/Python/init_unreal.py. It imports this module and registers what it
adds; the panel picks it up the next time it builds (the add-on can call fluidfluxpanel.refresh()).

    from fluidfluxpanel import extensions
    extensions.add_rain(extensions.RainKind('myrain', MySection, owns=..., switch_off=..., switch_on=...))
    extensions.add_reloader('myaddon', my_reload)   # run by fluidfluxpanel.reload() after the panel's own modules

This module is never reloaded by fluidfluxpanel.reload(), so registrations survive a reload.
"""

RAIN = []        # RainKind, in the order they show in the Rain section (FluidFlux rain is always first)
RELOADERS = {}   # name -> callable()


class RainKind:
    """One kind of rain in the Rain section: a drop-down with an On switch.

    section: class with .title, .tip, __init__(ctx), build(parent), tick(now), and .actors (the rain actors it shows).
    owns(actor) -> bool: the actor is this kind's (used when switching).
    switch_off(actor) -> value or None: extra work when the switch turns the actor off; the value is kept in the actor's
        off tag and handed back to switch_on.
    switch_on(actor, value): extra work when it comes back on.
    switch_tip: tooltip of the On switch (default: the panel's).
    """

    def __init__(self, key, section, owns=None, switch_off=None, switch_on=None, switch_tip=None):
        self.key, self.section = key, section
        self.owns = owns or (lambda a: False)
        self.switch_off = switch_off or (lambda a: None)
        self.switch_on = switch_on or (lambda a, v: None)
        self.switch_tip = switch_tip


def add_rain(kind):
    """Add or replace (same key) a kind of rain."""
    RAIN[:] = [k for k in RAIN if k.key != kind.key] + [kind]


def add_reloader(name, fn):
    RELOADERS[name] = fn
