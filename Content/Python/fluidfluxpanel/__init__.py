"""FluidFlux Panel: a dockable editor panel for FluidFlux 3.x (see the plugin's README and Docs/USER_GUIDE.md).

    import fluidfluxpanel
    fluidfluxpanel.open()      # open/dock the panel (same as Tools > FluidFlux Panel)
    fluidfluxpanel.refresh()   # rebuild the open panel
    fluidfluxpanel.reload()    # developer: re-import the package after editing it, then rebuild
"""
import importlib

__version__ = '0.1.0'


def startup():
    from . import panel
    panel.register_menu()
    panel.watch()


def open():
    from . import panel
    panel.open_panel()


def refresh():
    from . import panel
    p = panel.live_panel()
    if p:
        panel.schedule(p)


def reload():
    """Re-import the package and every loaded panel module, then rebuild the open panel. events.py is skipped (its
    uclass must not be redefined), and so is extensions.py (add-on registrations). Add-ons' reloaders run after. The watcher keeps running: importlib.reload updates modules in place."""
    import sys
    from . import extensions
    from . import panel as old
    old.stop()
    importlib.reload(sys.modules[__name__])   # this file too, so a newer module list or reload() is picked up
    order = ['config', 'flux', 'checks', 'widgets', 'bake', 'states', 'water_look', 'studio_spec', 'studio', 'foam', 'particles', 'splashes',
             'rain', 'sources', 'panel']
    loaded = [n.split('.', 1)[1] for n in list(sys.modules) if n.startswith(__name__ + '.')]
    for name in order + sorted(n for n in loaded if n not in order and n not in ('events', 'colorobj', 'studiocolor', 'extensions')):
        mod = sys.modules.get(__name__ + '.' + name)
        if mod is not None:
            importlib.reload(mod)
        else:
            importlib.import_module(__name__ + '.' + name)
    for name, fn in list(extensions.RELOADERS.items()):   # add-on plugins reload their own modules
        try:
            fn()
        except Exception as e:
            import unreal
            unreal.log_warning('FluidFluxPanel: reloading %s failed: %s' % (name, e))
    refresh()
