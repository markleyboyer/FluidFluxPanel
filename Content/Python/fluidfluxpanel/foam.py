"""Foam section: how much foam the picked domain's simulation makes, plus foam presets.

Where FluidFlux foam comes from:
- the SIMULATION makes it (domain: FoamShallowGenerate / FoamShallowDepth / FoamWaveGenerate / FoamFadeSpeed) and carries
  it along with the water's velocity; it is stored in the alpha channel of the velocity/depth/foam map, so saved
  states and baked meshes contain it. This section edits that.
- the SURFACE MATERIAL draws it (over-material Foam parameters, UseFoam switch, FoamColorBase). Only the Water Look
  Studio edits those (its Foam group, studio_spec.foam_look_params() is the one list): this section shows a read-only
  summary and an "Edit in Studio" button. Presets set both halves; their look half is written through the Studio, so it
  obeys the Studio's rules (look copies only, unless "Edit shared anyway"; never FluidFlux templates).
"""
import json
import os
import time

import unreal

from . import checks, config, flux, studio, studio_spec
from .widgets import tip

APPLY_GAP = 0.2

# key, label, (min, max, slider min, slider max, delta, digits), tooltip
SIM = [
    ('foamShallowGenerate', 'Shallow foam', (0, 10, 0, 2, 0.001, 3),
     'Domain FoamShallowGenerate: how much foam forms where the water is shallow (see Shallow depth) and moving. The main '
     'foam source in streams and channels. 0 = none.'),
    ('foamShallowDepth', 'Shallow depth', (0, 100000, 0, 300, 1, 0),
     'Domain FoamShallowDepth (cm): water shallower than this counts as shallow for Shallow foam. Lower = only the '
     'thinnest water foams. Tested 2026-12-13 on a stream: 20 removed the white film on the banks, 300 and 800 looked '
     'the same (all the water already counts as shallow), so the slider stops at 300 (type a value to go higher).'),
    ('foamWaveGenerate', 'Wave foam', (0, 10, 0, 1, 0.01, 3),
     'Domain FoamWaveGenerate: foam made by waves (wave modifiers, ocean edges). 0 = none. No effect without waves: '
     'tested 2026-12-13 on a stream, 0 and 2 looked the same.'),
    ('foamFadeSpeed', 'Fade', (0, 1, 0, 0.02, 0.0001, 4),
     'Domain FoamFadeSpeed: how fast foam disappears. Lower = foam lingers and builds long trails; higher = foam only '
     'where it is made. The useful range is small: 0 lets foam pile up without limit, and above about 0.02 it is gone '
     'within seconds, so the slider stops at 0.02 (type a value to go higher).'),
]
T_HEAD = ('Foam: the SIMULATION makes it (Simulation row, the picked domain) and carries it with the flow; the SURFACE MATERIAL '
          'draws it, and that look is edited in the Water Look Studio (Foam group). Foam is saved in water states and '
          'baked meshes, so re-save / re-bake after changing the simulation row. Presets set both.')
T_SIM = ("SIMULATION: how much foam EXISTS. These are settings on the picked domain, so they change the foam the simulation "
         "creates and carries along with the water:\n"
         "- Shallow foam: how much foam forms where the water is shallow and moving.\n"
         "- Shallow depth: how shallow (cm) the water must be to count.\n"
         "- Wave foam: foam made by waves.\n"
         "- Fade: how fast foam disappears (lower = longer trails).\n"
         "This foam is part of the water data: it builds up over time, drifts downstream, and is saved in water states and "
         "baked meshes. A change takes a moment to show as new foam forms or old foam fades. Changes don't restart the "
         "simulation (one undo step each).\n\n"
         "Foam in the wrong places, or too much or too little of it? Adjust this row. In the right places but too faint, "
         "too strong or the wrong colour? Adjust the look in the Water Look Studio.")
T_LOOK = ("LOOK: how the foam is DRAWN (the surface's over-material). Read-only here: the Water Look Studio's Foam group is the "
          "one place that edits it, so the two can't disagree. Click Edit in Studio to open it.")
T_STUDIO = 'Open the Water Look Studio section (its Foam group edits the foam look of the same target).'
T_TARGET = ('What this section reads: select a baked water mesh (Water_<name>) or a water surface; with neither selected it '
            'uses the picked domain\'s surface. A baked mesh has no Simulation row: the amount and position of its foam '
            'were baked into its water state, so change those by running the simulation and saving the mesh again.')
T_PRESET = ('Foam presets: each sets the domain\'s foam simulation (Simulation row), the foam look and the foam colour at '
            'once, as one undo step (Ctrl+Z). The look is written through the Water Look Studio, so it lands only on look '
            'copies (Studio: Make look copies) unless the Studio\'s Edit shared anyway is on. The plugin ships FluidFlux '
            'river defaults; this project\'s presets are data assets (FFP_FoamPreset) in settings foam_presets_folder. '
            'Hover the list for the picked preset\'s description.')
T_APPLY = ('Apply the picked preset: simulation values to the picked domain, look and colour through the Water Look Studio. '
           'Save all (Studio) keeps the look. Re-save / re-bake states afterwards if you want them to carry the new foam.')
T_SAVEP = ('Save the current foam settings (Simulation row + the foam look and colour) as a data asset FP_<name> in settings '
           'foam_presets_folder. An existing preset of yours with that name is replaced; built-in presets are never '
           'overwritten.')
T_FOLDER = ('Show this project\'s foam presets in the Content Browser (settings foam_presets_folder). Each is an FFP_FoamPreset '
            'data asset: double-click one to edit its values in the Details panel, duplicate it to make a variant, or '
            'Migrate it to another project. The list picks up changes the next time you click Apply, Save as preset or '
            'this button.')
BUILTIN = os.path.join(os.path.dirname(__file__), 'foam_presets.json')
PRESET_CLASS = config.PLUGIN + '/FFP_FoamPreset.FFP_FoamPreset_C'
SIM_PROPS = {'foamShallowGenerate': 'FoamShallowGenerate', 'foamShallowDepth': 'FoamShallowDepth',
             'foamWaveGenerate': 'FoamWaveGenerate', 'foamFadeSpeed': 'FoamFadeSpeed'}   # domain -> asset variable


def presets_folder():
    return config.value('foam_presets_folder').rstrip('/')


def asset_name(name):
    import re
    return 'FP_' + (re.sub(r'[^A-Za-z0-9]+', '_', str(name).strip()).strip('_') or 'Preset')


def display_name(asset):
    n = asset.get_name()
    return (n[3:] if n.startswith('FP_') else n).replace('_', ' ')


def preset_class():
    try:
        return unreal.load_class(None, PRESET_CLASS)
    except Exception:
        return None


def from_asset(a):
    """An FFP_FoamPreset asset as a preset dict (same shape as the JSON ones)."""
    p = {'note': str(a.get_editor_property('Note') or ''), 'look': {}, 'asset': a.get_path_name()}
    if a.get_editor_property('HasSimulation'):
        p['sim'] = {k: float(a.get_editor_property(v)) for k, v in SIM_PROPS.items()}
    for k, v in dict(a.get_editor_property('Look') or {}).items():
        p['look'][str(k)] = float(v)
    if a.get_editor_property('HasColor'):
        c = a.get_editor_property('FoamColor')
        p['color'] = [float(c.r), float(c.g), float(c.b), float(c.a)]
    return p


def to_asset(a, p):
    a.modify()
    a.set_editor_property('Note', p.get('note', ''))
    sim = p.get('sim')
    a.set_editor_property('HasSimulation', bool(sim))
    for k, v in SIM_PROPS.items():
        a.set_editor_property(v, float((sim or {}).get(k, 0.0)))
    a.set_editor_property('Look', {unreal.Name(k): float(v) for k, v in (p.get('look') or {}).items()})
    c = p.get('color')
    a.set_editor_property('HasColor', bool(c))
    a.set_editor_property('FoamColor', unreal.LinearColor(*[float(x) for x in (c or (1, 1, 1, 1))]))


def preset_assets():
    """The project's FFP_FoamPreset assets (in foam_presets_folder, recursively)."""
    eal = unreal.EditorAssetLibrary
    folder = presets_folder()
    if not eal.does_directory_exist(folder):
        return []
    out = []
    for path in eal.list_assets(folder, recursive=True, include_folder=False):
        try:
            ad = eal.find_asset_data(path)
            if str(ad.asset_class_path.asset_name) != 'FFP_FoamPreset_C':
                continue
            a = ad.get_asset()
            if a:
                out.append(a)
        except Exception:
            continue
    return out


def save_preset_asset(name, p, replace=False):
    """Create (or, with replace, overwrite) FP_<name> in foam_presets_folder from preset dict p; saves it."""
    eal = unreal.EditorAssetLibrary
    path = presets_folder() + '/' + asset_name(name)
    if eal.does_asset_exist(path):
        if not replace:
            raise checks.Problem('%s already exists: pick another name.' % path)
        a = unreal.load_asset(path)
    else:
        cls = preset_class()
        if cls is None:
            raise checks.Problem('The plugin\'s foam preset class %s is missing.' % PRESET_CLASS)
        f = unreal.DataAssetFactory()
        f.set_editor_property('data_asset_class', cls)
        a = unreal.AssetToolsHelpers.get_asset_tools().create_asset(asset_name(name), presets_folder(), None, f)
        if a is None:
            raise checks.Problem('Could not create %s.' % path)
    to_asset(a, p)
    eal.save_loaded_asset(a, False)
    return a


def load_presets():
    """(name -> preset, names of the project's own presets): the plugin's built-in JSON presets, then the project's
    FFP_FoamPreset assets (a project preset with a built-in's name replaces it)."""
    out, mine = {}, set()
    try:
        with open(BUILTIN, encoding='utf-8') as f:
            d = json.load(f)
        out.update({k: v for k, v in d.items() if not k.startswith('_') and isinstance(v, dict)})
    except Exception:
        pass
    for a in preset_assets():
        try:
            n = display_name(a)
            out[n] = from_asset(a)
            mine.add(n)
        except Exception as e:
            flux.log('foam preset %s: %s' % (a.get_path_name(), e))
    return out, mine


def set_quiet(actor, prop, value):
    """Set a property WITHOUT the editor change notification. A notified change re-runs the domain's construction
    script, which restarts the simulation; the foam settings don't need that: InitializeFoamParameters pushes them into
    the running simulation (2026-12-02)."""
    try:
        actor.set_editor_property(prop, value, unreal.PropertyAccessChangeNotifyMode.NEVER)
    except TypeError:
        actor.set_editor_property(prop, value)


class Section:
    def __init__(self, ctx):
        self.ctx = ctx
        self.applied = {}
        self.last = 0.0
        self.t_sync = 0.0
        self.dom_path = None
        self.tkey = None
        self.st = None

    def build(self, parent):
        ui = self.ctx.ui
        _, sec = self.ctx.section(parent, 'foam', 'Foam (picked domain and its surface)', T_HEAD)
        self.w = {}
        r = ui.row(sec)
        ui.box(r, 70, ui.text('Simulation', T_SIM))
        for key, label, rng, tp in SIM:
            ui.add(r, ui.text(' ' + label + ' ', tp))
            self.w[key] = ui.box(r, 70, ui.spin(*rng, tip_=tp))
        r = ui.row(sec)
        ui.box(r, 70, ui.text('Target', T_TARGET))
        self.mat = ui.add(r, ui.text('-', T_TARGET))
        r = ui.row(sec)
        ui.box(r, 70, ui.text('Look', T_LOOK))
        b_studio = ui.add(r, ui.button('Edit in Studio', T_STUDIO))
        self.ctx.bind(b_studio, self.on_studio)
        ui.add(r, ui.text('  '))
        self.look = ui.add(r, ui.text('-', T_LOOK))
        r = ui.row(sec)
        ui.box(r, 70, ui.text('Presets', T_PRESET))
        self.plist = ui.box(r, 230, ui.combo([], T_PRESET))
        b_apply = ui.add(r, ui.button('Apply', T_APPLY))
        ui.add(r, ui.text('   '))
        self.pname = ui.name_box(r, 'my_foam_' + time.strftime('%m%d_%H%M'), T_SAVEP, 150)
        b_savep = ui.add(r, ui.button('Save as preset', T_SAVEP))
        ui.add(r, ui.text('   '))
        b_folder = ui.add(r, ui.button('Show presets', T_FOLDER))
        self.ctx.bind(b_folder, self.on_folder)
        self.ctx.bind(b_apply, self.on_apply)
        self.ctx.bind(b_savep, self.on_save_preset)
        self.list_presets()
        self.load()
        return sec

    # -- target: the same one the Studio edits
    def target(self):
        return studio.Target(self.ctx.choice())

    def domain(self):
        return flux.target(self.ctx.choice())['dom']

    def load(self):
        """Read the simulation values into the widgets and refresh the look summary."""
        d = self.domain()
        self.st = self.target()
        self.dom_path = d.get_path_name() if d else None
        self.tkey = self.st.key()
        self.applied = {}
        for key, _, _, _ in SIM:
            on = d is not None
            self.w[key].set_is_enabled(on)
            if on:
                v = float(d.get_editor_property(key))
                self.w[key].set_value(v); self.applied[key] = v
        t = self.st
        if not t.actor:
            self.mat.set_text('(pick one domain, or select a water surface or a baked water mesh)')
        elif t.kind == 'mesh':
            self.mat.set_text('Static mesh %s: %s   (Simulation row off: the foam is baked into its water state)'
                              % (t.label(), t.mi.get_name() if t.mi else '-'))
        else:
            self.mat.set_text('%s %s: %s%s' % ('Selected' if t.kind == 'surface' else 'Surface', t.label(),
                                               t.mi.get_name() if t.mi else 'no over-material',
                                               '' if d else '   (no domain: Simulation row off)'))
        self.show_look()

    def show_look(self):
        """One read-only line: the main foam look values, from the Studio's own list of controls."""
        t = self.st
        if not t or not t.mi:
            self.look.set_text('-')
            return
        parts = []
        for c in studio_spec.by_group('foam', 'main'):
            s = c['src']
            v = t.read_param(s[0], s[1], s[2], c['kind'])
            if v is None:
                continue
            if c['kind'] == 'switch':
                parts.append('drawn' if v else 'NOT DRAWN')
            elif c['kind'] == 'color':
                parts.append('%s %.2f %.2f %.2f' % (c['label'].lower(), v[0], v[1], v[2]))
            else:
                parts.append('%s %g' % (c['label'].lower(), round(v, 4)))
        lock = '' if t.can_mat() else '   [locked: Make look copies in the Studio]'
        self.look.set_text('  |  '.join(parts) + lock)
        tip(self.look, T_LOOK + '\n\nNow: %s' % t.mi.get_path_name())

    def on_studio(self):
        if not self.ctx.open_drop('studio'):
            self.ctx.say('Open the Water Look Studio section (above) and use its Foam group.')

    # -- presets
    def list_presets(self, pick=None):
        self.presets, mine = load_presets()
        keep = pick or str(self.plist.get_selected_option() or '')
        self.plist.clear_options()
        names = [n for n in self.presets if n not in mine] + sorted(mine)
        for n in names:
            self.plist.add_option(n)
        if names:
            self.plist.set_selected_option(keep if keep in names else names[0])
        tip(self.plist, T_PRESET + '\n\n' + '\n'.join('- %s%s: %s' % (n, ' (yours)' if n in mine else '',
                                                                       self.presets[n].get('note', ''))
                                                       for n in names))

    def _need(self, what):
        checks.not_playing(what)
        t = self.target()
        if not t.actor:
            raise checks.Problem('Pick ONE domain in the Domain list at the top, or select a water surface or a baked '
                                 'water mesh, first.')
        return self.domain(), t

    def on_folder(self):
        folder = presets_folder()
        eal = unreal.EditorAssetLibrary
        if not eal.does_directory_exist(folder):
            eal.make_directory(folder)
        assets = preset_assets()
        try:
            if assets:
                eal.sync_browser_to_objects([a.get_path_name().split('.')[0] for a in assets])
            else:
                eal.sync_browser_to_objects([folder])
        except Exception as e:
            flux.log('content browser sync: %s' % e)
        self.list_presets()
        self.ctx.say('Content Browser: %s (%d foam preset asset%s).' % (folder, len(assets), '' if len(assets) == 1 else 's'))

    def on_apply(self):
        d, t = self._need('applying a foam preset')
        name = str(self.plist.get_selected_option() or '')
        self.list_presets(pick=name)   # pick up hand edits to the presets file
        p = self.presets.get(name)
        if not p:
            raise checks.Problem('Pick a preset in the list first.')
        look = {'mat': dict(p.get('look') or {})}
        if p.get('color'):
            look['mat']['FoamColorBase'] = [float(x) for x in p['color']]
        owned = set(k for k, _, _ in studio_spec.foam_look_params())
        unknown = sorted(k for k in look['mat'] if k not in owned)
        skipped = []
        with unreal.ScopedEditorTransaction('Foam preset ' + name):
            if d:
                d.modify()
                for k, v in (p.get('sim') or {}).items():
                    try:
                        set_quiet(d, k, float(v))
                    except Exception:
                        skipped.append(k)
            if t.mi:
                skipped += studio.apply_to(t, look)
        try:
            if d:
                d.call_method('InitializeFoamParameters')
        except Exception:
            pass
        self.load()
        no_look = 'over-material' in skipped or not t.mi
        msg = 'Applied foam preset "%s": simulation %s; look %s.' % (
            name, 'on ' + d.get_actor_label() if d else 'skipped (a baked mesh has no foam simulation)',
            'NOT written (locked: click Make look copies in the Water Look Studio, or turn on Edit shared anyway)'
            if no_look else 'on ' + t.mi.get_name() + ' (Studio: Save all keeps it)')
        rest = [k for k in skipped if k != 'over-material'] + unknown
        if rest:
            msg += '  Not set: %s.' % ', '.join(rest)
        self.ctx.say(msg + '  Ctrl+Z undoes it.', warn=bool(no_look or rest))
        if not no_look and t.read_param('mat', 'UseFoam', None, 'switch') is False:
            self.ctx.warn('Foam drawing is off on %s: turn on Foam drawn in the Studio to see it.' % t.mi.get_name())

    def on_save_preset(self):
        d, t = self._need('saving a foam preset')
        if not t.mi:
            raise checks.Problem('%s has no material to read the foam look from.' % t.label())
        name = str(self.pname.get_text() or '').strip()
        if not name:
            raise checks.Problem('Type a name for the preset first.')
        presets, mine = load_presets()
        key = asset_name(name)[3:].replace('_', ' ')   # the name the list will show
        if key in presets and key not in mine:
            raise checks.Problem('"%s" is a built-in preset: pick another name.' % key)
        if key in mine and not checks.confirm(self.ctx, 'foamp:' + key, 'Your preset "%s" will be replaced.' % key):
            return
        p = {'note': 'Saved %s from %s / %s' % (time.strftime('%Y-%m-%d %H:%M'), d.get_actor_label() if d else t.label(),
                                                t.mi.get_name()), 'look': {}}
        if d:   # from a baked mesh: look and colour only (Apply then leaves the domain's foam simulation alone)
            p['sim'] = {k: float(d.get_editor_property(k)) for k, _, _, _ in SIM}
        for param, ch, kind in studio_spec.foam_look_params():
            if kind == 'switch':
                continue   # presets never switched foam drawing on or off
            v = t.read_param('mat', param, ch, kind)
            if v is None:
                continue
            if param == 'FoamColorBase':
                p['color'] = [round(x, 4) for x in v]
            else:
                p['look'][param] = float(v)
        a = save_preset_asset(name, p, replace=key in mine)
        self.list_presets(pick=key)
        self.ctx.say('Saved foam preset "%s" as %s.' % (key, a.get_path_name().split('.')[0]))

    # -- tick
    def tick(self, now):
        d = self.domain()
        t = self.target()
        if (d.get_path_name() if d else None) != self.dom_path or t.key() != self.tkey:
            self.load()   # other domain picked or other water selected, or the surface material changed
            return
        self.st = t
        if now - self.last >= APPLY_GAP:
            changed_sim = {}
            for key, _, _, _ in SIM:
                if d and key in self.applied:
                    v = float(self.w[key].get_value())
                    if abs(v - self.applied[key]) > 1e-7:
                        changed_sim[key] = v
            if changed_sim:
                with unreal.ScopedEditorTransaction('Flux foam ' + d.get_actor_label()):
                    d.modify()
                    for k, v in changed_sim.items():
                        set_quiet(d, k, v)
                try:
                    d.call_method('InitializeFoamParameters')
                except Exception:
                    pass
                self.applied.update(changed_sim); self.last = now
                self.ctx.say('%s: %s' % (d.get_actor_label(), ', '.join('%s %g' % (k, v) for k, v in changed_sim.items())))
        if now - self.t_sync >= 1.0:   # values changed elsewhere (Details, undo, the Studio)
            self.t_sync = now
            self.show_look()
            if now - self.last < 1.0:
                return
            for key, _, _, _ in SIM:
                if d and key in self.applied:
                    v = float(d.get_editor_property(key))
                    if abs(v - self.applied[key]) > 1e-7 and abs(self.w[key].get_value() - self.applied[key]) < 1e-7:
                        self.applied[key] = v; self.w[key].set_value(v)
