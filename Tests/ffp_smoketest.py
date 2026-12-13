"""Smoke test for the FluidFlux Panel. Start the editor on a level with Fluid Flux in it, with
    -ExecCmds="py <path>/Tests/ffp_smoketest.py"
It opens the panel, checks what it found, and writes <Project>/Saved/ffp_smoketest.json (every step: ok + value, and
the traceback of any that failed). The editor stays open."""
import json, os, traceback
import unreal

OUT = os.path.join(unreal.Paths.project_saved_dir(), 'ffp_smoketest.json')
R = {'steps': [], 'errors': []}
N = {'t': 0, 'h': None}


def step(name, fn):
    try:
        R['steps'].append({'step': name, 'ok': True, 'value': fn()})
    except Exception:
        R['steps'].append({'step': name, 'ok': False})
        R['errors'].append({'step': name, 'tb': traceback.format_exc()})


def label(x):
    a = x[0] if isinstance(x, tuple) else x
    return a.get_actor_label() if hasattr(a, 'get_actor_label') else str(a)


def early():
    import fluidfluxpanel
    from fluidfluxpanel import config, extensions, flux
    step('version', lambda: fluidfluxpanel.__version__)
    step('module_file', lambda: fluidfluxpanel.__file__)
    step('level', flux.level_name)
    step('config_values', config.get)
    step('source_class', lambda: str(flux.src_class()))
    step('domains', lambda: [label(d) for d in flux.domains()])
    step('sources', lambda: [label(s) for s in flux.sources()])
    step('surfaces', lambda: [label(a) for a in flux.actors() if flux.is_surface(a)])
    step('addon_rain_kinds', lambda: [k.key for k in extensions.RAIN])
    step('addon_reloaders', lambda: sorted(extensions.RELOADERS))
    step('open_panel', lambda: fluidfluxpanel.open() or 'called')


def late():
    from fluidfluxpanel import panel, rain
    step('rain_kinds', lambda: [k.key for k in rain.kinds()])

    def tree():
        p = panel.live_panel()
        root = panel.find_root(p) if p else None
        return {'panel': str(p), 'root_children': root.get_children_count() if root else None}
    step('panel_built', tree)
    step('reload', lambda: __import__('fluidfluxpanel').reload() or 'ok')


def tick(dt):
    N['t'] += 1
    if N['t'] == 30:
        early()
    elif N['t'] == 400:
        late()
        R['passed'] = not R['errors']
        with open(OUT, 'w', encoding='utf-8') as f:
            json.dump(R, f, indent=1, default=str)
        unreal.log('FFP_SMOKETEST %s -> %s' % ('PASSED' if R['passed'] else 'FAILED', OUT))
        unreal.unregister_slate_post_tick_callback(N['h'])


N['h'] = unreal.register_slate_post_tick_callback(tick)
