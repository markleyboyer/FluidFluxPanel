"""Water Look Studio section: the whole water look in plain-language controls (studio_spec.py), applied live to the
selected water surface (or baked water mesh, or the picked domain's surface).

What it edits, per target:
  surface      its Base / Shore colour presets (Deep / Shallows zones), its over-material, its wet decal material
  baked mesh   its own material (the zones are written as the material numbers a surface would make from presets)
It never edits FluidFlux's own template assets: "Make look copies" duplicates the surface's presets and materials into
<materials_folder>/Looks/<name>/ and puts the copies on the surface.

A LOOK is every Studio value in one JSON file (<sets_folder>/_looks/<name>.json): Save look captures the target, Apply
look writes it onto the target (use it to carry a look from the reference stream to a live surface). A and B hold two
looks in memory for quick comparison.
"""
import json
import math
import os
import re
import time

import unreal

from . import checks, config, flux, studio_spec as spec, studiocolor, water_look
from .widgets import tip

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
ZONES = ('deep', 'shallow')
ZPROP = {'deep': 'Deep', 'shallow': 'Shallow'}
SLOT = {'deep': '0', 'shallow': 'Shoreline'}   # baked mesh material parameter suffixes
FIELDS = ['Overlay', 'Scattering', 'Behind', 'Clarity', 'Absorption', 'PhaseG']
APPLY_GAP = 0.15
CLARITY_TAG = 'WLS_Clarity_'

T_HEAD = ('Water Look Studio: the whole water look in plain words. Select a water surface (or a baked water mesh) and '
          'move the controls: it updates at once. Hover any control for what it does and which FluidFlux setting it '
          'changes.\n\nIt never changes FluidFlux\'s own template assets: if the surface still uses them, click Make look '
          'copies first. Presets and materials are shared assets: other surfaces using the same ones change too, and '
          'you must save them (Save all) to keep the look.\n\nSave look / Apply look carry a whole look from one surface '
          'to another (e.g. from the reference stream to a live simulation). A and B are two quick-compare slots.')
T_TARGET = 'What the Studio is editing now: the selected water surface or baked water mesh, else the picked domain\'s surface.'
T_COPIES = ('Duplicate this surface\'s colour presets, over-material and wet decal material into '
            '<materials_folder>/Looks/<name>/ (name = the box on the Look row) and use the copies on this surface, so '
            'the Studio can change them without touching FluidFlux\'s templates or other levels. Save the level to keep '
            'the swap.')
T_NAME = 'Name for Save look and for Make look copies (letters, digits, _).'
T_SAVE = 'Save every Studio value of the current target as a look file under the name in the box (replaces one of the same name).'
T_LIST = 'Saved looks (<sets_folder>/_looks/*.json).'
T_APPLY = 'Write the picked look onto the current target (one undo step). Save the presets / materials afterwards to keep it.'
T_STORE = 'Remember the current look in slot %s (until Unreal restarts).'
T_SHOW = 'Put the look stored in slot %s back on the current target (one undo step).'
T_LINK = ('On: changing a Deep value changes the Shallows value too, so the water looks the same at every depth. Off: '
          'the two zones are set separately.')
T_SHARED = ('Off (safe): the Studio only edits look copies (made by Make look copies), so other levels and surfaces that '
            'share a preset or material are never changed by accident. On: it also edits the shared presets and '
            'materials this surface uses (never FluidFlux\'s own templates). Resets when Unreal restarts.')
T_FINE = ('Controls with a small or situational effect, measured on the reference stream (2026-12-12). Each line '
          'says which bit of the look it touches and when it matters (many only show in clear water or up close).')
GROUP_FONT = 11
T_SAVEALL = 'Save the presets and materials the Studio is editing (the level is not saved).'


# ------------------------------------------------------------------ value mapping
def lin_to_srgb(x):
    x = max(0.0, min(1.0, x))
    return 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055


def srgb_to_lin(s):
    s = max(0.0, min(1.0, s))
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def absorb_to_color(rgb):
    """FluidFlux 'Absorption' rgb (about 0..330) -> the colour shown in the picker. Despite the name, a HIGHER channel
    means MORE of that colour stays in deep water (tested 2026-12-12: magenta in the old inverse mapping turned the
    water green). So the picker colour is simply the value / 255 (linear; may go above 1, the picker allows HDR)."""
    return tuple(v / 255.0 for v in rgb)


def color_to_absorb(rgb):
    return tuple(round(255.0 * v, 3) for v in rgb)


def to_raw(c, u):
    m = c['map']
    if m[0] == 'log':
        a, b = m[1], m[2]
        if a < b and u <= 0:
            return 0.0
        return a * (b / a) ** (u / 100.0)
    return u


def to_ui(c, raw):
    m = c['map']
    if m[0] == 'log':
        a, b = m[1], m[2]
        if raw <= 0:
            return 0.0 if a < b else 100.0
        return max(0.0, min(100.0, 100.0 * math.log(raw / a) / math.log(b / a)))
    return raw


def lc(v):
    return unreal.LinearColor(*[float(x) for x in v])


def tup(c):
    return (float(c.r), float(c.g), float(c.b), float(c.a))


def same(a, b, eps=1e-6):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(abs(x - y) <= eps * max(1.0, abs(y)) for x, y in zip(a, b))
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    return abs(a - b) <= eps * max(1.0, abs(b))


def is_template(o):
    return bool(o) and o.get_path_name().startswith(config.value('fluidflux_root').rstrip('/') + '/')


def is_own(o):
    """A look copy made by the Studio (under <materials_folder>/Looks/): safe to edit."""
    return bool(o) and o.get_path_name().startswith(config.value('materials_folder').rstrip('/') + '/Looks/')


SHARED = {'ok': False}   # "Edit shared anyway" (until Unreal restarts)
SHORE_SWITCHES = ('UseOcean', 'UseCoastline', 'UseCoastlineData')


def editable(o):
    return bool(o) and not is_template(o) and (is_own(o) or SHARED['ok'])


def looks_dir():
    return config.disk_path(config.value('sets_folder')) + '/_looks'


def clean(name):
    return re.sub(r'[^A-Za-z0-9_]', '_', str(name or '').strip()).strip('_')   # str(): widgets return unreal.Text


# ------------------------------------------------------------------ target
class Target:
    """What is being edited, and how to read / write each kind of value on it."""

    def __init__(self, choice):
        t = flux.target(choice)
        self.kind = t['kind']
        self.actor = t['actor'] if t['actor'] and flux.valid(t['actor']) else None
        self.surf = t['surf'] if t['surf'] and flux.valid(t['surf']) else None
        self.mi = t['mi']
        self.wet = water_look.wet_material(self.surf) if self.surf else None
        self.presets = {'deep': None, 'shallow': None}
        if self.surf and self.kind != 'mesh':
            b, sh = water_look.get_presets(self.surf)
            self.presets = {'deep': b, 'shallow': sh}

    def key(self):
        p = lambda o: o.get_path_name() if o else None
        return (self.kind, p(self.actor), p(self.mi), p(self.wet), p(self.presets['deep']), p(self.presets['shallow']))

    def label(self):
        return self.actor.get_actor_label() if self.actor else '?'

    # which parts can be written
    def can_zone(self, z):
        if self.kind == 'mesh':   # baked meshes draw the Deep colours only (Shallows had no effect, tested 2026-12-12)
            return self.mi is not None and z == 'deep'
        p = self.presets[z]
        if z == 'shallow' and not self.shore_drawn():
            return False
        return editable(p) and not (z == 'shallow' and p == self.presets['deep'])

    def shore_drawn(self):
        """FluidFlux blends in the Shore preset only by coastline data (MF_SurfaceFlux_Coastline: UseOcean ->
        UseCoastline -> UseCoastlineData, else a constant 0). With those over-material switches off the Shore weight is
        0 everywhere, and every Shallows value changes nothing (tested on live water 2026-12-13)."""
        for sw in SHORE_SWITCHES:
            if self.read_param('mat', sw, None, 'switch'):
                return True
        return False

    def can_mat(self):
        return editable(self.mi) or (self.kind == 'mesh' and self.mi is not None)

    def can_wet(self):
        return self.kind != 'mesh' and editable(self.wet)

    def can(self, c, z=None):
        s = c['src'][0]
        return self.can_zone(z) if s == 'zone' else self.can_mat() if s == 'mat' else self.can_wet()

    # zones: the six preset fields as plain values
    def read_zone(self, z):
        if self.kind == 'mesh':
            return self._read_mesh_zone(z)
        p = self.presets[z] or (self.presets['deep'] if z == 'shallow' else None)
        if not p:
            return None
        d = {}
        for f in FIELDS:
            try:
                v = p.get_editor_property(f)
                d[f] = tup(v) if hasattr(v, 'r') else float(v)
            except Exception:
                pass
        return d

    def write_zone(self, z, d):
        if self.kind == 'mesh':
            return self._write_mesh_zone(z, d)
        p = self.presets[z]
        p.modify()
        for f, v in d.items():
            try:
                p.set_editor_property(f, lc(v) if isinstance(v, (tuple, list)) else float(v))
            except Exception as e:
                flux.log('studio: %s.%s: %s' % (p.get_name(), f, e))

    def _read_mesh_zone(self, z):
        if not self.mi:
            return None
        s = SLOT[z]
        try:
            c = float(EAL.get_metadata_tag(self.mi, CLARITY_TAG + s) or 1.0)
        except Exception:
            c = 1.0
        g = lambda n: tup(MEL.get_material_instance_vector_parameter_value(self.mi, n))
        sc, ab = g('SurfaceScattering' + s), g('SurfaceAbsorption' + s)
        return {'Overlay': g('SurfaceOverlay' + s), 'Behind': g('ColorBehind' + s),
                'Scattering': (sc[0], sc[1], sc[2], sc[3] * c), 'Absorption': (ab[0], ab[1], ab[2], ab[3] / max(c, 1e-4)),
                'Clarity': c, 'PhaseG': float(MEL.get_material_instance_scalar_parameter_value(self.mi, 'SurfacePhaseG' + s))}

    def _write_mesh_zone(self, z, d):
        """As FluidFlux's surface turns a preset into material values (water_look.preset_params)."""
        s = SLOT[z]
        cur = self._read_mesh_zone(z)
        cur.update(d)
        c = max(float(cur['Clarity']), 1e-4)
        sc, ab = cur['Scattering'], cur['Absorption']
        self.mi.modify()
        for n, v in (('SurfaceOverlay' + s, cur['Overlay']), ('ColorBehind' + s, cur['Behind']),
                     ('SurfaceScattering' + s, (sc[0], sc[1], sc[2], sc[3] / c)),
                     ('SurfaceAbsorption' + s, (ab[0], ab[1], ab[2], ab[3] * c))):
            MEL.set_material_instance_vector_parameter_value(self.mi, n, lc(v))
        MEL.set_material_instance_scalar_parameter_value(self.mi, 'SurfacePhaseG' + s, float(cur['PhaseG']))
        EAL.set_metadata_tag(self.mi, CLARITY_TAG + s, '%g' % c)

    # materials: scalar / vector channel / colour / switch
    def mat_of(self, where):
        return self.mi if where == 'mat' else self.wet

    def read_param(self, where, param, ch, kind):
        m = self.mat_of(where)
        if not m:
            return None
        try:
            if kind == 'switch':
                return bool(MEL.get_material_instance_static_switch_parameter_value(m, param))
            if ch is None:
                return float(MEL.get_material_instance_scalar_parameter_value(m, param))
            v = tup(MEL.get_material_instance_vector_parameter_value(m, param))
            return v if ch == 'rgba' else v[:3] if ch == 'rgb' else v['rgba'.index(ch)]
        except Exception:
            return None

    def write_param(self, where, param, ch, kind, val):
        m = self.mat_of(where)
        m.modify()
        if kind == 'switch':
            MEL.set_material_instance_static_switch_parameter_value(m, param, bool(val))
            MEL.update_material_instance(m)
            return
        if ch is None:
            MEL.set_material_instance_scalar_parameter_value(m, param, float(val))
            return
        v = list(tup(MEL.get_material_instance_vector_parameter_value(m, param)))
        if ch == 'rgba':
            v = list(val)
        elif ch == 'rgb':
            v[:3] = list(val)[:3]
        else:
            v['rgba'.index(ch)] = float(val)
        MEL.set_material_instance_vector_parameter_value(m, param, lc(v))

    def refresh(self):
        if self.surf and self.kind != 'mesh':
            water_look.refresh_surface(self.surf)
        # other surfaces using the same colour presets (only when shared presets are edited) see the change too
        mine = [p for p in self.presets.values() if p]
        if mine:
            for s in water_look.surfaces():
                if s != self.surf and any(p in mine for p in water_look.get_presets(s)):
                    water_look.refresh_surface(s)

    def assets(self):
        """The assets the Studio writes to (for Save all)."""
        out = [self.mi] if self.can_mat() else []
        if self.can_wet():
            out.append(self.wet)
        if self.kind != 'mesh':
            out += [self.presets[z] for z in ZONES if self.can_zone(z)]
        return [a for a in out if a]


# ------------------------------------------------------------------ looks (whole-look snapshots)
def mat_controls(where):
    """(param, channel, kind) of every material value the Studio controls on 'mat' or 'wet', merged per parameter."""
    out = {}
    for c in spec.C:
        s = c['src']
        if s[0] != where:
            continue
        if c['kind'] == 'switch':
            out[s[1]] = (s[1], None, 'switch')
        elif s[2] is None:
            out[s[1]] = (s[1], None, 'num')
        else:
            out[s[1]] = (s[1], 'rgba', 'num')   # a vector: keep all four channels
    return list(out.values())


def capture(t):
    look = {'version': 1, 'saved': time.strftime('%Y-%m-%d %H:%M'), 'from': t.label(), 'zones': {}, 'mat': {}, 'wet': {}}
    for z in ZONES:
        d = t.read_zone(z)
        if d:
            look['zones'][z] = {k: list(v) if isinstance(v, tuple) else v for k, v in d.items()}
    for where in ('mat', 'wet'):
        for param, ch, kind in mat_controls(where):
            v = t.read_param(where, param, ch, kind)
            if v is not None:
                look[where][param] = list(v) if isinstance(v, tuple) else v
    return look


def apply_to(t, look):
    """Write a look onto target t; returns the parts skipped (not writable on this target)."""
    skipped = []
    for z in ZONES:
        d = look.get('zones', {}).get(z)
        if not d:
            continue
        if t.can_zone(z):
            t.write_zone(z, {k: tuple(v) if isinstance(v, list) else v for k, v in d.items()})
        elif z == 'shallow' and t.kind != 'mesh' and t.presets['shallow'] is None:
            skipped.append('Shallows (no Shore preset: Make look copies)')
        else:
            skipped.append(ZPROP[z])
    for where, ok in (('mat', t.can_mat()), ('wet', t.can_wet())):
        vals = look.get(where) or {}
        if not vals:
            continue
        if not ok:
            skipped.append('over-material' if where == 'mat' else 'wet decal')
            continue
        m = t.mat_of(where)
        have = {'switch': set(str(n) for n in MEL.get_static_switch_parameter_names(m)),
                'num': set(str(n) for n in MEL.get_scalar_parameter_names(m)) | set(
                    str(n) for n in MEL.get_vector_parameter_names(m))}
        for param, ch, kind in mat_controls(where):
            if param not in vals:
                continue
            if param not in have[kind]:
                skipped.append(param); continue
            cur = t.read_param(where, param, ch, kind)
            v = vals[param]
            if cur is not None and same(cur, tuple(v) if isinstance(v, list) else v):
                continue   # unchanged: don't recompile switches needlessly
            t.write_param(where, param, ch, kind, tuple(v) if isinstance(v, list) else v)
    t.refresh()
    return skipped


def list_looks():
    try:
        return sorted(f[:-5] for f in os.listdir(looks_dir()) if f.endswith('.json'))
    except Exception:
        return []


# ------------------------------------------------------------------ section
class Section:
    def __init__(self, ctx):
        self.ctx = ctx
        self.ents = []      # one per widget: {'c', 'z', 'w', 'applied'}
        self.t = None
        self.tkey = None
        self.last = 0.0
        self.t_sync = 0.0
        self.slots = {}
        self.colors = None
        self.views = {}

    # -- build
    def build(self, parent):
        ui = self.ctx.ui
        _, sec = self.ctx.section(parent, 'studio', 'Water Look Studio', T_HEAD)
        r = ui.row(sec)
        ui.box(r, 70, ui.text('Editing', T_TARGET))
        self.tgt = ui.add(r, ui.text('-', T_TARGET))
        r = ui.row(sec)
        ui.box(r, 70, ui.text('', ''))
        self.note = ui.add(r, ui.text('', ''))
        r = ui.row(sec)
        ui.box(r, 70, ui.text('Look', T_SAVE))
        self.name = ui.name_box(r, 'MyLook', T_NAME, 120)
        self.ctx.bind(ui.add(r, ui.button('Make look copies', T_COPIES)), self.on_copies)
        self.ctx.bind(ui.add(r, ui.button('Save look', T_SAVE)), self.on_save)
        self.looks = ui.box(r, 150, ui.combo([], T_LIST))
        self.ctx.bind(ui.add(r, ui.button('Apply look', T_APPLY)), self.on_apply)
        self.ctx.bind(ui.add(r, ui.button('Save all', T_SAVEALL)), self.on_save_all)
        self.shared = self.ctx.check(r, 'Edit shared anyway', T_SHARED)
        self.shared.set_is_checked(SHARED['ok'])
        r = ui.row(sec)
        ui.box(r, 70, ui.text('Compare', T_STORE % 'A / B'))
        for s in ('A', 'B'):
            self.ctx.bind(ui.add(r, ui.button('Store ' + s, T_STORE % s)), lambda s=s: self.on_store(s))
        ui.add(r, ui.text('   '))
        for s in ('A', 'B'):
            self.ctx.bind(ui.add(r, ui.button('Show ' + s, T_SHOW % s)), lambda s=s: self.on_show(s))
        self.list_looks()

        try:
            self.colors = unreal.new_object(studiocolor.FluidFluxPanelStudioColors)
        except Exception as e:
            flux.log('studio colour holder: %s' % e)
        self.link = None
        # main controls: always shown, the ones that clearly change the picture (measured, studio_spec.MAIN)
        self._block(sec, 'main')
        # fine-tuning: everything else, each with the obscure bit of the look it touches
        _, fine = self.ctx.drop(sec, 'studio_fine', 'Fine-tuning: small effects', T_FINE)
        self._block(fine, 'minor')
        self.load()
        return sec

    def _block(self, parent, tier):
        ui = self.ctx.ui
        for g, title, gtip in spec.GROUPS:
            cs = spec.by_group(g, tier)
            if not cs:
                continue
            h = ui.row(parent)
            if g == 'wet':
                title += '  (live surfaces only; not measured yet)'
            ui.box(h, 150, ui.text(title, gtip, size=GROUP_FONT))
            if g == 'colour':
                ui.box(h, 170, ui.text('Deep (Base preset)', spec.GROUPS[0][2]))
                ui.box(h, 170, ui.text('Shallows (Shore preset)', spec.GROUPS[0][2]))
                if tier == 'main':
                    self.link = self.ctx.check(h, 'Shallows follow Deep', T_LINK)
                    self.link.set_is_checked(False)
            for c in cs:
                self._row(parent, c)

    def _tip(self, c):
        return '%s\n\nFluidFlux: %s.' % (c['tip'], spec.raw_name(c))

    def _widget(self, row, c, z):
        ui = self.ctx.ui
        tp = self._tip(c)
        if c['kind'] == 'color':
            prop = (ZPROP[z] + c['prop']) if z else c['prop']
            if self.colors is None:
                return ui.box(row, 170, ui.text('(no picker)', tp)), prop
            view = ui.new(unreal.SinglePropertyView)
            view.set_object(self.colors)
            view.set_property_name(prop)
            tip(view, tp)
            ui.box(row, 170, view)
            self.views[prop] = view
            return view, prop
        if c['kind'] == 'switch':
            cb = ui.new(unreal.CheckBox); tip(cb, tp)
            ui.box(row, 170, cb)
            return cb, None
        return ui.box(row, 170, ui.spin(*c['ui'], tip_=tp)), None

    def _row(self, body, c):
        ui = self.ctx.ui
        r = ui.row(body)
        ui.box(r, 150, ui.text(c['label'], self._tip(c)))
        zones = ZONES if c['src'][0] == 'zone' else (None,)
        for z in zones:
            w, prop = self._widget(r, c, z)
            self.ents.append({'c': c, 'z': z, 'w': w, 'prop': prop, 'applied': None})
        if len(zones) == 1:
            ui.box(r, 170, ui.text(''))
        ui.add(r, ui.text('  ' + c['hint'], self._tip(c)))

    # -- reading / writing one control
    def read(self, e, zcache):
        """Current value of a control, in panel units (number, bool, or rgb tuple)."""
        c, z = e['c'], e['z']
        s = c['src']
        if s[0] == 'zone':
            if z not in zcache:
                zcache[z] = self.t.read_zone(z)
            d = zcache[z]
            if not d or s[1] not in d:
                return None
            v = d[s[1]]
            if s[2] == 'rgb':
                return absorb_to_color(v[:3]) if c['map'][0] == 'transmit' else tuple(v[:3])
            raw = v[3] if s[2] == 'a' else v
            return to_ui(c, float(raw))
        v = self.t.read_param(s[0], s[1], s[2], c['kind'])
        if v is None or c['kind'] in ('switch', 'color'):
            return v
        return to_ui(c, v)

    def wval(self, e):
        """The widget's value, in panel units."""
        w = e['w']
        if e['c']['kind'] == 'color':
            if self.colors is None:
                return None
            v = self.colors.get_editor_property(e['prop'])
            return (float(v.r), float(v.g), float(v.b))
        if e['c']['kind'] == 'switch':
            return bool(w.is_checked())
        return float(w.get_value())

    def show(self, e, v):
        """Put value v into the widget (no write)."""
        if v is None:
            return
        if e['c']['kind'] == 'color':
            if self.colors is not None:
                try:
                    self.colors.set_editor_property(e['prop'], unreal.LinearColor(v[0], v[1], v[2], 1.0))
                    self.views[e['prop']].set_object(self.colors)   # redraw the swatch
                except Exception:
                    pass
        elif e['c']['kind'] == 'switch':
            e['w'].set_is_checked(bool(v))
        else:
            e['w'].set_value(float(v))

    def write(self, changes):
        """changes: [(entry, panel value)]. Grouped: one zone write per zone, then the material values."""
        zones = {}
        for e, v in changes:
            c, z = e['c'], e['z']
            s = c['src']
            if s[0] == 'zone':
                d = zones.setdefault(z, dict(self.t.read_zone(z) or {}))
                if s[2] == 'rgb':
                    rgb = color_to_absorb(v) if c['map'][0] == 'transmit' else tuple(v)
                    old = d.get(s[1], (0, 0, 0, 1))
                    d[s[1]] = (rgb[0], rgb[1], rgb[2], old[3])
                elif s[2] == 'a':
                    old = d.get(s[1], (0, 0, 0, 0))
                    d[s[1]] = (old[0], old[1], old[2], to_raw(c, v))
                else:
                    d[s[1]] = to_raw(c, v)
            else:
                self.t.write_param(s[0], s[1], s[2], c['kind'],
                                   v if c['kind'] in ('switch', 'color') else to_raw(c, v))
        for z, d in zones.items():
            self.t.write_zone(z, d)
        self.t.refresh()

    # -- load
    def load(self):
        self.t = Target(self.ctx.choice())
        self.tkey = self.t.key()
        t = self.t
        zc = {}
        for e in self.ents:
            v = self.read(e, zc)
            ok = v is not None and t.can(e['c'], e['z'])
            e['w'].set_is_enabled(ok)
            e['applied'] = v
            self.show(e, v)
        if t.kind is None or not t.actor:
            self.tgt.set_text('(select a water surface or baked water mesh, or pick ONE domain at the top)')
            self.note.set_text('')
            return
        what = 'baked mesh %s (material %s)' % (t.label(), t.mi.get_name() if t.mi else '-') if t.kind == 'mesh' else \
            '%s   presets %s / %s   over-material %s   wet %s' % (
                t.label(), water_look.name_of(t.presets['deep']), water_look.name_of(t.presets['shallow']),
                water_look.name_of(t.mi), water_look.name_of(t.wet))
        self.tgt.set_text(what)
        self.note.set_text(self.problems())
        tip(self.note, self.problems() + '\n\n' + T_COPIES)

    def problems(self):
        t = self.t
        out = []
        if t.kind == 'mesh':
            out.append('Baked mesh: its own material is edited directly. It draws only the Deep colours, so Shallows '
                       'is off; there is no wet decal, so Wet banks is off.')
        if t.kind != 'mesh':
            parts = [o for o in (t.presets['deep'], t.presets['shallow'], t.mi, t.wet) if o]
            tmpl = [water_look.name_of(o) for o in parts if is_template(o)]
            shared = [water_look.name_of(o) for o in parts if not is_template(o) and not is_own(o)]
            if tmpl:
                out.append('FluidFlux templates (always locked): %s.' % ', '.join(tmpl))
            if shared:
                out.append('Shared assets (%s): %s.' % ('EDITING ANYWAY' if SHARED['ok'] else 'locked', ', '.join(shared)))
            if tmpl or (shared and not SHARED['ok']):
                out.append('Click Make look copies to edit safely.')
            if t.presets['deep'] is None:
                out.append('No Base preset: Make look copies.')
            if not t.shore_drawn():
                out.append('Shallows is off: FluidFlux draws the Shore preset only with coastline data (over-material '
                           'switches %s all off), so Shallows values change nothing here.' % ' / '.join(SHORE_SWITCHES))
            if t.presets['shallow'] is None:
                out.append('No Shore preset: Shallows follow Deep; Make look copies to set them apart.')
            elif t.presets['shallow'] == t.presets['deep']:
                out.append('Base and Shore are the same preset: Shallows locked.')
            others = [s.get_actor_label() for s in water_look.surfaces() if s != t.surf and
                      any(p and p in water_look.get_presets(s) for p in t.presets.values())]
            if others:
                out.append('Presets also used by: %s.' % ', '.join(others))
        return '  '.join(out) or 'All parts editable.'

    # -- actions
    def _need(self, what):
        checks.not_playing(what)
        t = Target(self.ctx.choice())
        if not t.actor:
            raise checks.Problem('Select a water surface or baked water mesh first (or pick ONE domain at the top).')
        return t

    def on_copies(self):
        t = self._need('making look copies')
        if t.kind == 'mesh':
            raise checks.Problem('A baked mesh already has its own material: no copies needed.')
        name = clean(self.name.get_text())
        if not name:
            raise checks.Problem('Type a look name in the box first.')
        folder = '%s/Looks/%s' % (config.value('materials_folder').rstrip('/'), name)
        plan = [('surfaceOverMaterial', t.mi, 'MI_%s_Over' % name), ('baseColorPreset', t.presets['deep'], 'CP_%s_Deep' % name),
                ('shoreColorPreset', t.presets['shallow'] or t.presets['deep'], 'CP_%s_Shallow' % name),
                ('CausticsWetMaterial', t.wet, 'MI_%s_Wet' % name)]
        exist = [n for _, src, n in plan if src and EAL.does_asset_exist(folder + '/' + n)]
        if exist and not checks.confirm(self.ctx, 'wlscopy:' + folder, '%s already holds %s: the surface will use those '
                                        'existing copies (click again).' % (folder, ', '.join(exist))):
            return
        made = []
        with unreal.ScopedEditorTransaction('Look copies ' + name):
            t.surf.modify()
            for prop, src, n in plan:
                if not src:
                    continue
                dst = folder + '/' + n
                if not EAL.does_asset_exist(dst):
                    EAL.duplicate_asset(src.get_path_name().split('.')[0], dst)
                    EAL.save_asset(dst, only_if_is_dirty=False)
                    made.append(n)
                t.surf.set_editor_property(prop, unreal.load_asset(dst))
        water_look.refresh_surface(t.surf)
        self.load()
        self.ctx.say('%s now uses look copies in %s (%s). SAVE THE LEVEL to keep the swap.' % (
            t.label(), folder, ', '.join(made) if made else 'existing'))

    def on_save(self):
        t = self._need('saving a look')
        name = clean(self.name.get_text())
        if not name:
            raise checks.Problem('Type a look name in the box first.')
        os.makedirs(looks_dir(), exist_ok=True)
        path = looks_dir() + '/' + name + '.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(capture(t), f, indent=1)
        self.list_looks(pick=name)
        self.ctx.say('Saved look "%s" from %s (%s).' % (name, t.label(), path))

    def on_apply(self):
        t = self._need('applying a look')
        name = str(self.looks.get_selected_option() or '')
        if not name:
            raise checks.Problem('Pick a saved look in the list first.')
        with open(looks_dir() + '/' + name + '.json', encoding='utf-8') as f:
            look = json.load(f)
        self._apply(t, look, 'look "%s"' % name)

    def _apply(self, t, look, what):
        with unreal.ScopedEditorTransaction('Water look ' + what):
            skipped = apply_to(t, look)
        self.load()
        self.ctx.say('%s on %s. Ctrl+Z undoes it; Save all keeps it.%s' % (
            what[0].upper() + what[1:], t.label(), ('  Not written: %s.' % ', '.join(skipped)) if skipped else ''),
            warn=bool(skipped))

    def on_store(self, s):
        t = self._need('storing a look')
        self.slots[s] = capture(t)
        self.ctx.say('Stored the look of %s in slot %s.' % (t.label(), s))

    def on_show(self, s):
        t = self._need('showing a stored look')
        if s not in self.slots:
            raise checks.Problem('Slot %s is empty: click Store %s first.' % (s, s))
        self._apply(t, self.slots[s], 'slot ' + s)

    def on_save_all(self):
        t = self._need('saving')
        done, failed = [], []
        for a in t.assets():
            (done if EAL.save_loaded_asset(a, False) else failed).append(a.get_name())
        self.ctx.say('Saved %s.%s' % (', '.join(done) or 'nothing', ('  FAILED: %s' % ', '.join(failed)) if failed else ''),
                     warn=bool(failed))

    def list_looks(self, pick=None):
        names = list_looks()
        keep = pick or str(self.looks.get_selected_option() or '')
        self.looks.clear_options()
        for n in names:
            self.looks.add_option(n)
        if names:
            self.looks.set_selected_option(keep if keep in names else names[0])

    # -- tick
    def tick(self, now):
        if bool(self.shared.is_checked()) != SHARED['ok']:
            SHARED['ok'] = bool(self.shared.is_checked())
            self.load()
            if SHARED['ok']:
                self.ctx.warn('Editing shared presets / materials: other surfaces and levels using them change too.')
            return
        t = Target(self.ctx.choice())
        if t.key() != self.tkey:
            self.load()   # other water selected, or its presets / materials were swapped
            return
        self.t = t
        if now - self.last >= APPLY_GAP:
            link = self.link is not None and self.link.is_checked()
            changes = []
            for e in self.ents:
                if e['applied'] is None or not t.can(e['c'], e['z']):
                    continue
                v = self.wval(e)
                if v is not None and not same(v, e['applied']):
                    changes.append((e, v))
            if link:   # a Deep change carries to Shallows
                deep = {e['c']['key']: v for e, v in changes if e['z'] == 'deep'}
                for e in self.ents:
                    if e['z'] == 'shallow' and e['c']['key'] in deep and e['applied'] is not None and \
                            t.can(e['c'], 'shallow'):
                        v = deep[e['c']['key']]
                        self.show(e, v)
                        changes = [(x, y) for x, y in changes if x is not e] + [(e, v)]
            if changes:
                with unreal.ScopedEditorTransaction('Water Look Studio'):
                    self.write(changes)
                for e, v in changes:
                    e['applied'] = v
                self.last = now
                self.ctx.say('%s: %s (Save all keeps it)' % (t.label(), ', '.join(sorted(set(
                    e['c']['label'] + ('' if not e['z'] else ' ' + e['z']) for e, _ in changes)))))
        if now - self.t_sync >= 1.0 and now - self.last >= 1.0:   # changed elsewhere (Details, undo, other sections)
            self.t_sync = now
            zc = {}
            for e in self.ents:
                if e['applied'] is None:
                    continue
                if not same(self.wval(e) if self.wval(e) is not None else e['applied'], e['applied']):
                    continue   # the user is changing it right now
                v = self.read(e, zc)
                if v is not None and not same(v, e['applied'], 1e-5):
                    e['applied'] = v
                    self.show(e, v)
