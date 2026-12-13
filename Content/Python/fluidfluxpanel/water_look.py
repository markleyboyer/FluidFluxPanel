"""Water look section: one row per FluidFlux surface with its Base and Shore colour presets (PDA_FluxSurfacePreset).

The ways a FluidFlux water surface's look is set (the tooltips repeat the relevant part):
 1. COLOUR PRESETS: every surface has a Base preset (open/deep water) and a Shore preset (edges and shallows). Fields:
    Overlay (tint + strength in alpha), Behind (colour seen through the water + strength), Scattering (murk colour +
    density), Clarity, Absorption (colour lost with depth, rgb ~0-255, density in alpha). THE MAIN CONTROL.
 2. THE SURFACE'S OVER-MATERIAL: defaults the presets don't override. Edit that material instance itself.
 3. Optional: a runtime system that applies a preset in Play (settings play_preset / own_look_tag).
    The Water Look Studio edits presets and the over-material in plain-language terms.
 4. BAKED WATER: static meshes use the static water material, not presets.
"""
import builtins
import time

import unreal

from . import bake, config, flux
from .widgets import FONT, tip

FIELDS = ['Overlay', 'Scattering', 'Behind', 'Clarity', 'Absorption', 'PhaseG']
NONE = '(none)'

T_SECTION = ('How the water looks, surface by surface (and baked water mesh by mesh, marked baked). The main control is the pair of COLOUR PRESETS on each FluidFlux '
             'surface: Base (open/deep water) and Shore (edges, shallows). The surface\'s over-material supplies '
             'defaults the presets don\'t set, and baked water meshes use the static water material, not presets.\n'
             'Presets are shared assets: changing one here changes every level that uses it.')
T_LABEL = 'A FluidFlux water surface actor (the visible water of a domain). Hover for its domain, presets and over-material.'
T_BASE = ('Base colour preset: the look of OPEN / DEEP water on this surface. Pick another preset to switch the look at '
          'once (the surface\'s materials are rebuilt). Presets hold Overlay (tint + strength), Behind (what you see '
          'through the water + strength), Scattering (murk colour + density), Clarity and Absorption. (none) = the '
          'over-material\'s own values.')
T_SHORE = ('Shore colour preset: the look of EDGES and SHALLOW water (blends in where the water is thin). Usually a '
           'slightly lighter, less murky copy of the Base preset. (none) = edges use the Base look.')
T_EDIT = ('Open this preset in its asset editor to change Overlay / Behind / Scattering / Clarity / Absorption by hand. '
          'Changes show on every surface using the preset within about a second (the panel watches presets and refreshes '
          'those surfaces). Save the preset asset to keep the change. The preset may be shared with other levels.')
T_REFRESH = ('Rebuild this surface\'s water materials from its over-material + presets (RefreshMaterials). Use it if the '
             'water looks stale, e.g. after editing the over-material instance.')
T_WET = ('Open this surface\'s WET DECAL (its Caustics Wet Material): the dark, shiny band the water leaves on banks, '
         'walls and props, plus the caustics under the water. It works on any material; the object needs Receives '
         'Decals on.')
# (parameter, what it does): the settings worth tuning, shown with their current values in the button's tooltip
WET_PARAMS = [
    ('StateWetOffset', 'moves the wet edge up (+) or down, cm'),
    ('StateWetBlend', 'how soft the wet edge is, cm'),
    ('WetColor', 'colour of wet surfaces; alpha = how strongly they darken'),
    ('RoughnessBase', 'shine of wet surfaces: lower = glossier'),
    ('SpecularWet', 'strength of the wet reflections'),
    ('StateStaticWetOffset', 'wet edge up / down with a static or baked state, cm'),
    ('StateStaticWetBlend', 'softness of that edge, cm'),
    ('CausticsIntensityScale', 'strength of the caustics under the water'),
]
T_MESH = ('A baked water mesh (made by Save static mesh). It has no colour presets of its own: its material %s holds the '
          'colours as numbers. Picking a preset here copies that preset\'s colours into the material, so the mesh can be '
          'edited the same way as a surface. Save the material (Save) to keep it. Saving the mesh again in Static water '
          'mesh copies the surface\'s look again, over these changes.')
T_ASBAKED = '(as baked)'
T_MSAVE = 'Save this baked mesh\'s own material (its colours and foam) to keep the changes.'
T_SEL = 'Select this water surface in the level (the Details panel shows its presets and materials).'
T_RESCAN = ('Rescan the preset folders (settings preset_folders) for colour presets (assets named CP_* or of a '
            'SurfacePreset class), add any new ones to settings preset_allowlist (except FluidFlux\'s own templates under fluidflux_root), and '
            'rebuild the pickers. Use it after '
            'making or duplicating a preset. With an empty allowlist every preset already shows, so nothing is written.')
T_FFSURF = ('Open FluidFlux\'s own Surface Editor: the full set of surface look settings, including the preset fields. '
            'Select a water surface first (use its target button).')


def t_play():
    return ('Play colour: settings play_preset = %s. A runtime system (e.g. a HUD) applies that preset in Play to every '
            'surface WITHOUT the tag %s. This panel keeps the tag up to date: a surface whose Base preset is not %s gets '
            'the tag, so it keeps its own look in Play. The tag is saved with the level.\n\nThe pickers list '
            'settings preset_allowlist (or every preset found in preset_folders when empty); presets a surface uses '
            'always show.' % (config.value('play_preset'), config.value('own_look_tag'), config.value('play_preset')))


def presets():
    """(shown, every preset found): name -> object path. Presets = assets named CP_* or of a SurfacePreset class."""
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    allp = {}
    for root in config.value('preset_folders'):
        try:
            for d in ar.get_assets_by_path(root, recursive=True):
                n = str(d.asset_name)
                if 'SurfacePreset' in str(d.asset_class_path.asset_name) or (
                        n.startswith('CP_') and 'DataAsset' in str(d.asset_class_path.asset_name)):
                    allp[n] = str(d.package_name) + '.' + n
        except Exception as e:
            flux.log('presets in %s: %s' % (root, e))
    keep = set(config.value('preset_allowlist') or [])
    return ({n: p for n, p in allp.items() if n in keep} if keep else dict(allp)), allp


def rescan_presets(ctx):
    """Scan preset_folders on disk, add presets not yet in preset_allowlist, rebuild the panel."""
    folders = list(config.value('preset_folders') or [])
    try:
        unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(folders, True)
    except Exception as e:
        flux.log('rescan %s: %s' % (folders, e))
    shown, allp = presets()
    if not config.value('preset_allowlist'):
        ctx.say('Presets rescanned: %d found (empty allowlist: all show).' % len(allp))
    else:
        ff = config.value('fluidflux_root').rstrip('/') + '/'   # FluidFlux's own templates stay out
        new = config.add_to_list('preset_allowlist', sorted(n for n, p in allp.items()
                                                            if n not in shown and not p.startswith(ff)))
        ctx.say('Presets rescanned: added %s.' % ', '.join(new) if new else
                'Presets rescanned: no new presets in %s.' % ', '.join(folders))
    ctx.refresh()


def sync_own_tag(s):
    """Tag own_look_tag = a runtime system leaves this surface's presets alone in Play (only when play_preset is set)."""
    hud = config.value('play_preset'); tag = config.value('own_look_tag')
    if not hud or not tag:
        return False
    b = s.get_editor_property('baseColorPreset')
    want = not (b and b.get_name() == hud)
    has = any(str(t) == tag for t in s.tags)
    if want != has:
        s.modify()
        s.tags = [t for t in s.tags if str(t) != tag] + ([unreal.Name(tag)] if want else [])
        return True
    return False


def surfaces():
    return [a for a in flux.actors()
            if 'FluxSurface' in a.get_class().get_name() and 'MeshGenerator' not in a.get_class().get_name()]


def name_of(o):
    try:
        return o.get_name() if o else NONE
    except Exception:
        return NONE


def get_presets(s):
    return s.get_editor_property('baseColorPreset'), s.get_editor_property('shoreColorPreset')


def refresh_surface(s):
    try:
        s.call_method('RefreshMaterials'); return True
    except Exception as e:
        flux.log('RefreshMaterials %s: %s' % (s.get_actor_label(), e)); return False


def set_preset(s, which, path):
    a = unreal.load_asset(path) if path else None
    with unreal.ScopedEditorTransaction('Water preset ' + s.get_actor_label()):
        s.modify()
        s.set_editor_property('baseColorPreset' if which == 'base' else 'shoreColorPreset', a)
    refresh_surface(s)


LOOK_TAG = 'FFP_LookRestore'


def _look_tag(s):
    return next((str(t) for t in s.tags if str(t).startswith(LOOK_TAG + '=')), None)


def apply_look(s, base_name):
    """Linked looks (settings preset_looks): a Base preset listed there brings its own over-material and Shore preset.
    The surface's own ones are kept in the actor tag FFP_LookRestore=<over-material>|<shore> and put back when a Base
    preset that is not listed is picked. Returns a message, or None when nothing changed."""
    looks = config.value('preset_looks') or {}
    look = looks.get(base_name)
    tag = _look_tag(s)
    label = s.get_actor_label()
    if look:
        allp = presets()[1]
        mat = unreal.load_asset(look['over_material']) if look.get('over_material') else None
        shore = unreal.load_asset(allp[look['shore']]) if look.get('shore') in allp else None
        with unreal.ScopedEditorTransaction('Water look ' + label):
            s.modify()
            if tag is None:   # first linked look: remember what the surface had
                om = s.get_editor_property('surfaceOverMaterial'); sh = s.get_editor_property('shoreColorPreset')
                s.tags = list(s.tags) + [unreal.Name('%s=%s|%s' % (LOOK_TAG, om.get_path_name() if om else '',
                                                                   sh.get_path_name() if sh else ''))]
            if mat:
                s.set_editor_property('surfaceOverMaterial', mat)
            if shore:
                s.set_editor_property('shoreColorPreset', shore)
        refresh_surface(s)
        return '%s: look %s (over-material %s%s). Pick another Base preset to go back. SAVE THE LEVEL to keep it.' % (
            label, base_name, mat.get_name() if mat else '(unchanged)', ', shore ' + shore.get_name() if shore else '')
    if tag:
        om_p, _, sh_p = tag.split('=', 1)[1].partition('|')
        look_shores = set(l.get('shore') for l in looks.values())
        with unreal.ScopedEditorTransaction('Water look back ' + label):
            s.modify()
            if om_p:
                s.set_editor_property('surfaceOverMaterial', unreal.load_asset(om_p))
            cur = s.get_editor_property('shoreColorPreset')
            if cur is None or cur.get_name() in look_shores:   # leave a Shore preset picked by hand alone
                s.set_editor_property('shoreColorPreset', unreal.load_asset(sh_p) if sh_p else None)
            s.tags = [t for t in s.tags if str(t) != tag]
        refresh_surface(s)
        return '%s: back to its own over-material %s. SAVE THE LEVEL to keep it.' % (label, om_p.rsplit('.', 1)[-1])
    return None


def signature(p):
    if not p:
        return None
    sig = []
    for f in FIELDS:
        try:
            v = p.get_editor_property(f)
            sig.append(tuple(round(x, 5) for x in (v.r, v.g, v.b, v.a)) if hasattr(v, 'r') else round(float(v), 5))
        except Exception:
            sig.append(None)
    return tuple(sig)


def snapshot(p):
    """COPIES of the preset's values (get_editor_property can hand back a live view of the struct)."""
    d = {}
    for f in FIELDS:
        try:
            v = p.get_editor_property(f)
            d[f] = unreal.LinearColor(v.r, v.g, v.b, v.a) if hasattr(v, 'r') else float(v)
        except Exception:
            pass
    return d


def restore(p, d):
    for f, v in d.items():
        try:
            p.set_editor_property(f, v)
        except Exception:
            pass


def surface_tip(s):
    b, sh = get_presets(s)
    try:
        om = s.get_editor_property('surfaceOverMaterial')
    except Exception:
        om = None
    doms = [d.get_actor_label() for d in flux.domains() if flux.in_domain(s, d)]
    txt = '%s (%s)\nDomain: %s\nBase preset: %s\nShore preset: %s\nOver-material: %s' % (
        s.get_actor_label(), s.get_class().get_name().replace('_C', ''), ', '.join(doms) or '?', name_of(b),
        name_of(sh), name_of(om))
    tag = config.value('own_look_tag')
    if config.value('play_preset') and tag:
        own = any(str(t) == tag for t in s.tags)
        txt += '\nIn Play: %s' % ('keeps its own presets (tag %s)' % tag if own else
                                 'gets %s from the runtime system' % config.value('play_preset'))
    return txt + '\n\n' + T_LABEL


# ------------------------------------------------------------------ baked water meshes (their own material, no presets)
SLOT = {'base': '0', 'shore': 'Shoreline'}
TAGS = {'base': bake.BASE_TAG, 'shore': bake.SHORE_TAG}


def preset_params(p, slot):
    """The material values FluidFlux's surface makes from preset p for one slot (Base -> ...0, Shore -> ...Shoreline):
    Overlay, Behind and PhaseG as they are; Scattering density / Clarity; Absorption density * Clarity (read off a
    surface's material, 2026-12-11)."""
    s = SLOT[slot]
    L = unreal.LinearColor
    o, be = p.get_editor_property('Overlay'), p.get_editor_property('Behind')
    sc, ab = p.get_editor_property('Scattering'), p.get_editor_property('Absorption')
    c = max(float(p.get_editor_property('Clarity')), 1e-4)
    return ({'SurfaceOverlay' + s: L(o.r, o.g, o.b, o.a), 'ColorBehind' + s: L(be.r, be.g, be.b, be.a),
             'SurfaceScattering' + s: L(sc.r, sc.g, sc.b, sc.a / c), 'SurfaceAbsorption' + s: L(ab.r, ab.g, ab.b, ab.a * c)},
            {'SurfacePhaseG' + s: float(p.get_editor_property('PhaseG'))})


def _close(mi, vec, sca):
    mel = unreal.MaterialEditingLibrary
    for n, v in vec.items():
        c = mel.get_material_instance_vector_parameter_value(mi, n)
        if any(abs(a - b) > 1e-3 * max(1.0, abs(b)) for a, b in zip((c.r, c.g, c.b, c.a), (v.r, v.g, v.b, v.a))):
            return False
    return all(abs(mel.get_material_instance_scalar_parameter_value(mi, n) - v) < 1e-3 for n, v in sca.items())


def mesh_preset_names(mi, allp):
    """(base, shore) preset names a baked mesh's material shows: from its metadata, else the preset whose values it holds,
    else '(as baked)'."""
    eal = unreal.EditorAssetLibrary
    out = []
    for slot in ('base', 'shore'):
        n = eal.get_metadata_tag(mi, TAGS[slot])
        if n and (n == NONE or n in allp):
            out.append(n); continue
        found = T_ASBAKED
        for name, path in sorted(allp.items()):
            p = unreal.load_asset(path)
            if p and _close(mi, *preset_params(p, slot)):
                found = name; break
        out.append(found)
    return out


def set_mesh_preset(mi, slot, p, base=None):
    """Write preset p's colours into a baked mesh's material (slot 'base' or 'shore'). Shore (none) = the Base preset's
    colours at the edges, as on a surface."""
    mel = unreal.MaterialEditingLibrary
    src = p or base
    if src is None:
        return
    vec, sca = preset_params(src, slot)
    mi.modify()
    for n, v in vec.items():
        mel.set_material_instance_vector_parameter_value(mi, n, v)
    for n, v in sca.items():
        mel.set_material_instance_scalar_parameter_value(mi, n, v)
    unreal.EditorAssetLibrary.set_metadata_tag(mi, TAGS[slot], p.get_name() if p else NONE)


def open_ff_surface_editor(say):
    try:
        unreal.get_editor_subsystem(unreal.EditorUtilitySubsystem).spawn_and_register_tab(
            unreal.load_asset(config.ff('Editor/Widgets/EUW_FluxSurfaceEditor')))
        say('opened the FluidFlux Surface Editor (select a water surface for it to edit)')
    except Exception as e:
        say('could not open the FluidFlux Surface Editor: %s' % e)


def edit_preset(p, say):
    if not p:
        say('this slot has no preset'); return
    unreal.get_editor_subsystem(unreal.AssetEditorSubsystem).open_editor_for_assets([p])
    say('editing %s (changes show within about a second; save the asset to keep them)' % p.get_name())


# ------------------------------------------------------------------ wet decal
def wet_material(s):
    try:
        return s.get_editor_property('CausticsWetMaterial')
    except Exception:
        return None


def is_shared(m):
    """FluidFlux's own template material, used by every surface that has no copy of its own."""
    return m.get_path_name().startswith(config.ff('').rstrip('/') + '/')


def wet_tip(s):
    m = wet_material(s)
    if not m:
        return T_WET + '\n\nThis surface has no wet decal material.'
    mel = unreal.MaterialEditingLibrary
    lines = []
    for n, what in WET_PARAMS:
        try:
            if n == 'WetColor':
                c = mel.get_material_instance_vector_parameter_value(m, n)
                v = '%.3g, %.3g, %.3g, alpha %.3g' % (c.r, c.g, c.b, c.a)
            else:
                v = '%.3g' % mel.get_material_instance_scalar_parameter_value(m, n)
        except Exception:
            v = '?'
        lines.append('%s = %s: %s' % (n, v, what))
    txt = '%s\n\nMaterial: %s\n\n%s\n\n' % (T_WET, m.get_name(), '\n'.join(lines))
    if is_shared(m):
        txt += ('This is FluidFlux\'s SHARED template: changes reach every level that uses it. To tune one level, duplicate '
                'it and put the copy in the surface\'s Caustics Wet Material slot.\n')
    return txt + ('Tick a setting\'s box to override it, and save the material to keep changes. Drying speed is on the '
                  'DOMAIN (WetmapDryingSpeed), not here.')


def edit_wet(s, ctx):
    m = wet_material(s)
    if not m:
        ctx.warn('%s has no wet decal material (Caustics Wet Material)' % s.get_actor_label()); return
    unreal.get_editor_subsystem(unreal.AssetEditorSubsystem).open_editor_for_assets([m])
    if is_shared(m):
        ctx.warn('editing %s: FluidFlux\'s shared template, so changes reach every level that uses it' % m.get_name())
    else:
        ctx.say('editing %s (search "Wet" in its parameters; save the asset to keep changes)' % m.get_name())


# ------------------------------------------------------------------ section
class Section:
    def __init__(self, ctx):
        self.ctx = ctx
        self.rows = []
        self.opts = {}
        self.t_sig = 0.0

    def build(self, parent):
        ui = self.ctx.ui; say = self.ctx.say
        _, sec = self.ctx.section(parent, 'look', 'Water look (colour presets)', T_SECTION)
        bar = ui.row(sec)
        self.ctx.bind(ui.add(bar, ui.button('FluidFlux surface editor', T_FFSURF)), lambda: open_ff_surface_editor(say))
        self.ctx.bind(ui.add(bar, ui.button('Rescan presets', T_RESCAN)), lambda: rescan_presets(self.ctx))
        if config.value('play_preset'):
            ui.add(bar, ui.text('   Play applies %s (hover)' % config.value('play_preset'), t_play()))
        head = ui.row(sec)
        for h, wdt, tp in (('', 20, T_SEL), ('Surface', 150, T_LABEL), ('Base preset', 170, T_BASE), ('', 30, T_EDIT),
                           ('Shore preset', 170, T_SHORE), ('', 30, T_EDIT), ('', 30, T_WET), ('', 24, T_REFRESH)):
            ui.box(head, wdt, ui.text(h, tp))
        shown, allp = presets()
        surfs = surfaces()
        used = set(name_of(p) for x in surfs for p in get_presets(x)) - {NONE}
        names = [NONE] + sorted(set(shown) | used)
        if not surfs and not flux.baked_actors():
            ui.add(sec, ui.text('(no FluidFlux surface or baked water mesh in this level)'))
        for x in surfs:
            if sync_own_tag(x):
                flux.log('%s: %s tag updated' % (x.get_actor_label(), config.value('own_look_tag')))
            b, sh = get_presets(x)
            hb = ui.row(sec)
            w = {}
            w['sel'] = ui.fixed(hb, 20, 18, ui.dark_button(u'◎', T_SEL, FONT + 1))
            w['label'] = ui.box(hb, 150, ui.text(x.get_actor_label(), surface_tip(x)))
            w['base'] = ui.box(hb, 170, ui.combo(names, T_BASE)); w['base'].set_selected_option(name_of(b))
            w['ebase'] = ui.fixed(hb, 30, 18, ui.dark_button('Edit', T_EDIT, FONT - 1))
            w['shore'] = ui.box(hb, 170, ui.combo(names, T_SHORE)); w['shore'].set_selected_option(name_of(sh))
            w['eshore'] = ui.fixed(hb, 30, 18, ui.dark_button('Edit', T_EDIT, FONT - 1))
            wt = wet_tip(x)
            w['wet'] = ui.fixed(hb, 30, 18, ui.dark_button('Wet', wt, FONT - 1))
            w['ref'] = ui.fixed(hb, 24, 18, ui.dark_button(u'⟳', T_REFRESH, FONT + 1))
            p = x.get_path_name()
            self.rows.append({'path': p, 'w': w, 'applied': {'base': name_of(b), 'shore': name_of(sh)}, 'sig': {},
                              'wet_tip': wt})
            surf = lambda p=p: unreal.find_object(None, p)
            self.ctx.bind(w['sel'], lambda p=p: self.ctx.select(p))
            self.ctx.bind(w['ebase'], lambda surf=surf: edit_preset(get_presets(surf())[0], say))
            self.ctx.bind(w['eshore'], lambda surf=surf: edit_preset(get_presets(surf())[1], say))
            self.ctx.bind(w['wet'], lambda surf=surf: edit_wet(surf(), self.ctx))
            self.ctx.bind(w['ref'], lambda surf=surf: (refresh_surface(surf()),
                                                       say('refreshed ' + surf().get_actor_label())))
        for a in flux.baked_actors():
            self._mesh_row(sec, a, names, allp)
        self.opts = allp
        return sec

    def _mesh_row(self, sec, a, names, allp):
        ui = self.ctx.ui; say = self.ctx.say
        mi = flux.static_mi(a)
        b, sh = mesh_preset_names(mi, allp)
        opts = names + [x for x in (b, sh) if x not in names]
        hb = ui.row(sec)
        w = {}
        t = T_MESH % mi.get_name()
        w['sel'] = ui.fixed(hb, 20, 18, ui.dark_button(u'◎', T_SEL, FONT + 1))
        w['label'] = ui.box(hb, 150, ui.text(a.get_actor_label() + '  (baked)', t))
        w['base'] = ui.box(hb, 170, ui.combo(opts, T_BASE + '\n\n' + t)); w['base'].set_selected_option(b)
        w['ebase'] = ui.fixed(hb, 30, 18, ui.dark_button('Edit', T_EDIT, FONT - 1))
        w['shore'] = ui.box(hb, 170, ui.combo(opts, T_SHORE + '\n\n' + t)); w['shore'].set_selected_option(sh)
        w['eshore'] = ui.fixed(hb, 30, 18, ui.dark_button('Edit', T_EDIT, FONT - 1))
        w['save'] = ui.fixed(hb, 30, 18, ui.dark_button('Save', T_MSAVE, FONT - 1))
        p = a.get_path_name()
        r = {'path': p, 'mesh': mi.get_path_name(), 'w': w, 'applied': {'base': b, 'shore': sh}, 'sig': {}}
        self.rows.append(r)
        self.ctx.bind(w['sel'], lambda p=p: self.ctx.select(p))
        self.ctx.bind(w['ebase'], lambda r=r: edit_preset(self._preset(r['applied']['base']), say))
        self.ctx.bind(w['eshore'], lambda r=r: edit_preset(self._preset(r['applied']['shore']), say))
        self.ctx.bind(w['save'], lambda r=r: self._save_mesh_mi(r))

    def _preset(self, name):
        path = self.opts.get(name)
        return unreal.load_asset(path) if path else None

    def _save_mesh_mi(self, r):
        mi = unreal.load_asset(r['mesh'])
        if not unreal.EditorAssetLibrary.save_loaded_asset(mi, False):
            self.ctx.warn('Could not save %s (read-only or open elsewhere?).' % mi.get_name()); return
        self.ctx.say('Saved %s.' % mi.get_name())

    def _tick_mesh(self, r, slow):
        mi = unreal.load_asset(r['mesh'])
        if not mi:
            return
        a = unreal.find_object(None, r['path'])
        label = a.get_actor_label() if flux.valid(a) else mi.get_name()
        changed = []
        for k in ('base', 'shore'):
            v = str(r['w'][k].get_selected_option())
            if v and v != r['applied'][k]:
                if v == T_ASBAKED:   # nothing to apply: keep what the material holds
                    r['w'][k].set_selected_option(r['applied'][k]); continue
                changed.append(k); r['applied'][k] = v
                r['sig'] = {}   # another preset: start watching it afresh (not an edit of the old one)
        if not changed and slow:   # a preset edited in its asset editor: copy it again
            sig = tuple(signature(self._preset(r['applied'][k])) for k in ('base', 'shore'))
            if r['sig'] and r['sig'].get('v') != sig:
                changed = ['base', 'shore']
            r['sig'] = {'v': sig}
        if not changed:
            return
        base = self._preset(r['applied']['base'])
        with unreal.ScopedEditorTransaction('Water preset ' + label):
            for k in ('base', 'shore'):
                p = self._preset(r['applied'][k])
                if r['applied'][k] == T_ASBAKED or (k == 'base' and not p):
                    continue
                if k in changed or (k == 'shore' and 'base' in changed and r['applied']['shore'] == NONE):
                    set_mesh_preset(mi, k, p, base)
        self.ctx.say('%s: %s (its material %s; click Save in its row to keep it)' % (
            label, ', '.join('%s preset -> %s' % (k, r['applied'][k]) for k in changed), mi.get_name()))

    def tick(self, now):
        """Preset pickers -> surface; preset assets edited elsewhere -> refresh the surfaces using them."""
        if not self.rows:
            return
        slow = now - self.t_sig >= 1.0
        for r in self.rows:
            if r.get('mesh'):
                self._tick_mesh(r, slow)
        for r in self.rows:
            if r.get('mesh'):
                continue
            s = unreal.find_object(None, r['path'])
            if not flux.valid(s):
                continue
            for k in ('base', 'shore'):
                v = str(r['w'][k].get_selected_option())
                if v and v != r['applied'][k]:
                    set_preset(s, k, self.opts.get(v) if v != NONE else None)
                    if k == 'base':
                        msg = apply_look(s, v)
                        if msg:
                            self.ctx.say(msg)
                    sync_own_tag(s)
                    r['applied'][k] = v; r['sig'] = {}
                    self.ctx.say('%s %s preset -> %s' % (s.get_actor_label(), k, v))
        if now - self.t_sig < 1.0:
            return
        self.t_sig = now
        for r in self.rows:
            if r.get('mesh'):
                continue
            s = unreal.find_object(None, r['path'])
            if not flux.valid(s):
                continue
            wt = wet_tip(s)   # keep the values in the Wet tooltip current
            if wt != r['wet_tip']:
                r['wet_tip'] = wt; tip(r['w']['wet'], wt)
            cur = get_presets(s)
            for k, p in zip(('base', 'shore'), cur):   # picker follows changes made in Details
                n = name_of(p)
                if n != r['applied'][k] and str(r['w'][k].get_selected_option()) == r['applied'][k]:
                    r['applied'][k] = n; r['w'][k].set_selected_option(n)
                    sync_own_tag(s)
            sig = tuple(signature(p) for p in cur)
            if r['sig'] and r['sig'].get('v') != sig:
                refresh_surface(s)
            r['sig'] = {'v': sig}
