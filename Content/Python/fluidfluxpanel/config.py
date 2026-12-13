"""Settings for the FluidFlux Panel.

The plugin itself lives at /FluidFluxPanel (its widget and UI texture). What a project makes with the panel stays in the
project, so updating the plugin never overwrites it. Where things go is set per project in
    <Project>/Config/FluidFluxPanel.json
Every key is optional; missing keys use DEFAULTS below. The panel's Settings button creates the file with the defaults
the first time and opens it. Paths starting with /Game are content folders; other paths are files on disk, relative to the
project folder unless absolute.
"""
import json
import os
import re

import unreal

PLUGIN = '/FluidFluxPanel'
PANEL = PLUGIN + '/EUW_FluidFluxPanel'          # EditorUtilityWidgetBlueprint (an empty root; Python builds the rest)
PANEL_CLASS = PANEL + '.EUW_FluidFluxPanel_C'
FILL_TEX = None   # optional 16x8 texture for the spin box fill (gray, last 3 px black); an add-on may set it. None = flat gray
FILE_NAME = 'FluidFluxPanel.json'

DEFAULTS = {
    # where FluidFlux is installed in the project (Fab installs it at /Game/FluidFlux)
    'fluidflux_root': '/Game/FluidFlux',
    # water states saved with "Save water as initial state": <states_folder>/<Level>/PDA_<name>
    'states_folder': '/Game/FluidFluxPanel/States',
    # static water meshes + the states exported for them: <baked_folder>/SM_<name>, PDA_<name>
    'baked_folder': '/Game/FluidFluxPanel/Baked',
    # material given to baked meshes; created as a copy of FluidFlux's MI_RiverSurfaceOverStatic if it doesn't exist
    'static_material': '/Game/FluidFluxPanel/Baked/MI_FluxWaterStatic',
    # where "Make own copy" (Foam section) puts copies of FluidFlux template over-materials
    'materials_folder': '/Game/FluidFluxPanel/Materials',
    # outliner folder for the bake preview generator (<folder>/Bake) and the placed meshes (<folder>/Baked)
    'outliner_folder': 'FluidFlux',
    # editor layer the placed meshes join ('' = none)
    'bake_layer': 'Water_FluidFlux',
    # the project's foam presets: one FFP_FoamPreset data asset each (FP_<name>), made by Save as preset in Foam
    'foam_presets_folder': '/Game/FluidFluxPanel/FoamPresets',
    # saved source sets + the custom row order: <sets_folder>/<Level>/<name>.json  (on disk)
    'sets_folder': 'Saved/FluidFluxPanel/Sets',
    # content folders searched (recursively) for FluidFlux colour presets for the Water look pickers
    'preset_folders': ['/Game'],
    # preset names shown in the pickers; [] = every preset found (presets a surface uses always show)
    'preset_allowlist': [],
    # optional linked looks: {base preset name: {"over_material": "/Game/...MI_x", "shore": "CP_x_Shore"}}. Picking that
    # Base preset in Water look also switches the surface to that over-material and Shore preset; picking a preset not
    # listed here puts back the over-material and Shore preset the surface had before (kept in an actor tag).
    'preset_looks': {},
    # Sort > Tag groups: [[tag, group], ...] in display order; [] = group by each source's first tag
    'sort_tag_groups': [],
    # optional: a preset some runtime system (e.g. a HUD) applies in Play to every surface that lacks own_look_tag.
    # When set, the panel tags surfaces whose Base preset differs with own_look_tag, so they keep their own look.
    'play_preset': '',
    'own_look_tag': 'OwnWaterLook',
}


def project_dir():
    return unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()).replace('\\', '/').rstrip('/')


def path():
    return project_dir() + '/Config/' + FILE_NAME


_cache = {'mtime': None, 'data': dict(DEFAULTS)}


def get():
    """Settings merged over DEFAULTS (re-read when the file changes)."""
    p = path()
    try:
        mt = os.path.getmtime(p)
    except OSError:
        _cache['mtime'] = None
        _cache['data'] = dict(DEFAULTS)
        return _cache['data']
    if mt != _cache['mtime']:
        d = dict(DEFAULTS)
        try:
            with open(p, encoding='utf-8') as f:
                d.update(json.load(f))
        except Exception as e:
            unreal.log_error('[FluidFluxPanel] %s: %s (using defaults)' % (p, e))
        _cache['mtime'] = mt
        _cache['data'] = d
    return _cache['data']


def value(key):
    return get().get(key, DEFAULTS.get(key))


def disk_path(p):
    """A settings path on disk: absolute as given, otherwise relative to the project folder."""
    p = str(p).replace('\\', '/')
    return p if os.path.isabs(p) else project_dir() + '/' + p


def ff(rel):
    """Object path inside the FluidFlux install, e.g. ff('Simulation/Blueprints/X.X_C')."""
    return value('fluidflux_root').rstrip('/') + '/' + rel


def ensure_file():
    """Create the settings file with every default (so the keys are visible) if it doesn't exist. Returns its path."""
    p = path()
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(DEFAULTS, f, indent=2)
    return p


def add_to_list(key, names):
    """Append names to a list setting in the settings file (creating it if needed). Only that key's line is
    rewritten, so the rest of the file keeps its layout. Returns the names actually added."""
    p = ensure_file()
    with open(p, encoding='utf-8') as f:
        text = f.read()
    data = json.loads(text)
    cur = list(data.get(key) or [])
    new = [n for n in names if n not in cur]
    if not new:
        return []
    cur += new
    line = '"%s": %s' % (key, json.dumps(cur))
    pat = re.compile(r'"%s"\s*:\s*\[[^\]]*\]' % re.escape(key))
    if pat.search(text):
        text = pat.sub(lambda m: line, text, count=1)
    else:
        data[key] = cur
        text = json.dumps(data, indent=2)
    json.loads(text)   # never write a broken file
    with open(p, 'w', encoding='utf-8') as f:
        f.write(text)
    _cache['mtime'] = None
    return new
