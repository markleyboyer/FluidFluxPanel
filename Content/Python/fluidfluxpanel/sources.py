"""Live sources table: one row per FluidFlux source actor in the current editor level, showing and editing Type (mode),
Shape, Volume, Intensity, Height above the visible landscape, Edge, Duration and Velocity X/Y. Edits apply to the source
as you drag or type (one undo step each); values changed elsewhere show up within about a second.
Save set / Load set store every source's values + height as JSON in <sets_folder>/<level>/<name>.json, matched by actor
label. The custom row order and the sort choice are saved per level in _order.json there.
"""
import json
import os
import time

import unreal

from . import checks, config, flux
from .flux import MODES, SHAPES
from .widgets import FONT, tip

APPLY_GAP = 0.2   # s: at most 5 writes per second per source while dragging
SYNC = 1.0        # s between re-reads of the actors (changes made elsewhere)

COLS = [  # key, header, width, tooltip
    ('move', 'Order', 38,
     'Move this source up or down the list. Doing so switches Sort to Custom, and your order is saved for this level '
     '(<sets_folder>/<level>/_order.json), so it survives Refresh and reopening the panel. New sources are added at the '
     'bottom.'),
    ('sel', '', 20, 'Select this source in the level (Outliner + Details), e.g. to move or scale it.'),
    ('copy', 'Copy', 26,
     'Copy this source\'s values (Type, Shape, Volume, Intensity, Edge, Duration, Vel X/Y), everything but Height, to the '
     'panel\'s clipboard. A switched-off source gives its remembered Volume and Intensity. The clipboard lasts until '
     'Unreal restarts, also across levels.'),
    ('paste', 'Paste', 28,
     'Paste the copied values into this source: everything but Height, so it stays where it is. One undo step (Ctrl+Z). A '
     'switched-off source stays off and remembers the pasted Volume and Intensity. Changing a source restarts the editor '
     'simulation (FluidFlux behaviour).'),
    ('focus', 'Focus', 28,
     'Select this source and move the viewport camera to it, like pressing F in the viewport.'),
    ('on', 'On', 22,
     'Switch this source on or off without losing its settings. Off: its Volume and Intensity are remembered and both '
     'set to 0 (Intensity 0 also silences Set/Adjust sources); the boxes turn gray and show the remembered values. On: '
     'the remembered values come back exactly. The memory is an actor tag (FluxOff|v=..|i=..), so it is saved with the '
     'level and survives closing the panel or restarting the editor. Saved sets record on/off too. Note: other tools '
     '(Blueprints, a HUD, scripts) that write volumes directly can bring an "off" source back to life.'),
    ('label', 'Source', 176,
     'The source actor\'s outliner label. Hover a row\'s name for its tags, domain and position. Rows are matched by '
     'this label when a saved set is loaded, so renaming a source breaks the link to old sets.'),
    ('mode', 'Type', 74,
     'FluidFlux mode.\n- Add: pours water in every step (amount ~ Volume x Intensity); the water can only rise up to the '
     'source\'s own height, so Height caps it. Negative Volume drains.\n- Set: forces the water surface to Height + Volume '
     'above the ground under it (fills or empties to that level).\n- Adjust: pulls the water toward the same target level as '
     'Set, and also fills dry ground up to it (FluidFlux\'s docs don\'t spell out how it differs from Set).\n\n'
     'ADJUST (and SET) ARE RISKY IN A FLOWING CHANNEL. Use them mainly on still water bodies (ponds, wetland cells, '
     'basins, a river held at a level).\n'
     'Why: every step they pull the water inside the footprint toward the target level, and Intensity is how hard. Water '
     'only flows because of slopes, so a strong pull (e.g. 0.5) flattens the slope back before it can build: the speed '
     'inside drops to ~0, so there are no ripples and no foam, and the water looks glassy and frozen. The target is '
     'measured from the ground under each point, so over a bumpy bed the surface copies the bumps (lumpy). Reset does '
     'not help: sources upstream refill the box within seconds and the source reshapes that water again.\n'
     'If you use Adjust: keep Intensity low (0.01-0.05) so it nudges instead of clamps, use a soft Edge so it blends '
     'into the water around it, and keep the footprint off the flowing channel. To feed or drain a channel use Add '
     '(negative Volume drains).\n\n'
     'Changing any source restarts the editor simulation.'),
    ('shape', 'Shape', 70,
     'Footprint of the source: Rect = the actor\'s box (scale X/Y = size, 1 = 10 m), Circle = round footprint of the same '
     'size, Fill = the whole domain.'),
    ('volume', 'Volume', 66,
     'How much water. Add: water added per step (x Intensity); negative values remove water (drains). Set/Adjust: target '
     'depth in cm added on top of the source height. Drag the box sideways or type a value.'),
    ('intensity', 'Intens', 58,
     'Scales the source\'s effect (0-1 normal). Add: multiplies the amount added and the velocity push. Set/Adjust: how '
     'strongly the water is pulled to the target each step (low = gentle).'),
    ('height', 'Height', 66,
     'Height of the source footprint above the VISIBLE landscape directly under its centre, in cm (a line trace that '
     'only hits visible landscapes). Editing it moves the source up or down to ground + this value. For Add it caps the '
     'water level; for Set/Adjust it is the base of the target level. Note: the simulation\'s own captured ground can sit '
     'above the visible landscape (e.g. in a narrow channel), so a source exactly on the ground may make no water: lift '
     'it. Shows ? if no landscape is under the source.'),
    ('edge', 'Edge', 52,
     'Softness of the footprint edge. Higher = harder edge; low = a soft falloff that blends into surrounding water. '
     'Useful for filling a vessel evenly.'),
    ('duration', 'Dur', 52,
     'How long the source runs: -1 = forever, 0 = a single frame then off, > 0 = that many seconds after the sim starts.'),
    ('vx', 'Vel X', 54, 'Velocity pushed into the water inside the footprint, world X (scaled by Intensity). Use it to '
                        'push flow downstream.'),
    ('vy', 'Vel Y', 54, 'Velocity pushed into the water inside the footprint, world Y. See Vel X.'),
]
SMALL = ('copy', 'paste', 'focus')   # tiny headings over tiny buttons
TIP = {c[0]: c[3] for c in COLS}
WID = {c[0]: c[2] for c in COLS}
NUM_KEYS = ('volume', 'intensity', 'height', 'edge', 'duration', 'vx', 'vy')   # these columns stretch to fill the row

SPIN = {  # key: (min, max, slider min, slider max, delta, digits)
    'volume': (-1000, 1000, -2, 2, 0.001, 3),
    'intensity': (0, 100, 0, 1, 0.01, 2),
    'height': (-2000, 20000, -100, 500, 1, 1),
    'edge': (0, 1000, 0, 20, 0.1, 1),
    'duration': (-1, 100000, -1, 120, 1, 1),
    'vx': (-100000, 100000, -500, 500, 1, 0),
    'vy': (-100000, 100000, -500, 500, 1, 0),
}

SORTS = ['Custom', 'Name', 'Type', 'Tag', 'Domain']
SORT_TIP = ('Order of the rows:\n- Custom: your own order (use the up/down buttons; saved per level)\n- Name: alphabetical by '
            'label\n- Type: Add, then Set, then Adjust\n- Tag: grouped by tag (settings sort_tag_groups names the groups '
            'and their order; without it, by each source\'s first tag)\n- Domain: grouped by the domain each source sits '
            'in (outside every domain last)\nThe choice is saved per level.')

PIN_WARN = ('%s is now %s. Risky in a flowing channel: it pulls the water inside its footprint to a target level every '
            'step, so with a strong Intensity the water there stops flowing and looks static (flat or lumpy and glassy), '
            'and it comes back after Reset. Use it mainly on still water bodies, with a low Intensity (0.01-0.05) and a '
            'soft Edge; use Add to feed or drain a channel. Hover the Type box for details.')

OFF_TAG = 'FluxOff'                    # actor tag 'FluxOff|v=<volume>|i=<intensity>': saved with the level
OFF_KEYS = ('volume', 'intensity')


# ------------------------------------------------------------------ files
def set_dir():
    d = config.disk_path(config.value('sets_folder')) + '/' + flux.level_name()
    os.makedirs(d, exist_ok=True)
    return d


def load_order():
    try:
        with open(set_dir() + '/_order.json', encoding='utf-8') as f:
            d = json.load(f)
        return d.get('sort', 'Custom'), list(d.get('order', []))
    except Exception:
        return 'Custom', []


def save_order(sort, order):
    with open(set_dir() + '/_order.json', 'w', encoding='utf-8') as f:
        json.dump({'sort': sort, 'order': order}, f, indent=1)


# ------------------------------------------------------------------ source values
def _enum_idx(v, names):
    try:
        return int(v.value)
    except Exception:
        s = str(v)
        for i, n in enumerate(names):
            if n.lower() in s.lower():
                return i
        return 0


def read_source(a):
    c = flux.source_comp(a)
    if not c:
        return None
    vel = c.get_editor_property('Velocity')
    g = flux.ground_z(a)
    z = flux.src_point(a).z   # footprint (component) Z = the water level FluidFlux uses
    return {
        'mode': MODES[_enum_idx(c.get_editor_property('Mode'), MODES)],
        'shape': SHAPES[_enum_idx(c.get_editor_property('Shape'), SHAPES)],
        'volume': float(c.get_editor_property('Volume')),
        'intensity': float(c.get_editor_property('Intensity')),
        'height': (z - g) if g is not None else None,
        'edge': float(c.get_editor_property('Edge')),
        'duration': float(c.get_editor_property('Duration')),
        'vx': float(vel.x), 'vy': float(vel.y),
    }


def _enum(comp, prop, names, name):
    cur = comp.get_editor_property(prop); t = type(cur); i = names.index(name)
    for attr in ('NEW_ENUMERATOR%d' % i, name.upper()):
        if hasattr(t, attr):
            return getattr(t, attr)
    return t.cast(i)


def write_source(a, vals):
    """vals: subset of read_source keys. One transaction; component re-fetched before every write (construction
    scripts replace it)."""
    with unreal.ScopedEditorTransaction('Flux source edit ' + a.get_actor_label()):
        a.modify()
        for k, v in vals.items():
            if v is None:
                continue
            c = flux.source_comp(a)
            if not c:
                return
            c.modify()
            if k == 'mode':
                c.set_editor_property('Mode', _enum(c, 'Mode', MODES, v))
            elif k == 'shape':
                c.set_editor_property('Shape', _enum(c, 'Shape', SHAPES, v))
            elif k in ('volume', 'intensity', 'edge', 'duration'):
                c.set_editor_property(k.capitalize(), float(v))
            elif k in ('vx', 'vy'):
                vel = c.get_editor_property('Velocity')
                x = float(v) if k == 'vx' else vel.x
                y = float(v) if k == 'vy' else vel.y
                c.set_editor_property('Velocity', unreal.Vector2D(x, y))
            elif k == 'height':
                g = flux.ground_z(a)
                if g is not None:
                    p = a.get_actor_location()
                    a.set_actor_location(unreal.Vector(p.x, p.y, g + float(v) - flux.src_dz(a)), False, False)


# ------------------------------------------------------------------ on / off
def get_off(a):
    """Stored (volume, intensity) if the source is switched off, else None."""
    for t in a.tags:
        s = str(t)
        if s.startswith(OFF_TAG + '|'):
            d = dict(p.split('=', 1) for p in s.split('|')[1:] if '=' in p)
            try:
                return float(d.get('v', 0)), float(d.get('i', 0))
            except Exception:
                return 0.0, 0.0
    return None


def _drop_off_tags(a):
    a.tags = [t for t in a.tags if not str(t).startswith(OFF_TAG + '|')]


def set_off(a, stash=None):
    """Remember Volume + Intensity in the tag, then zero both (Intensity 0 also silences Set/Adjust sources)."""
    if get_off(a) is not None and stash is None:
        return get_off(a)
    if stash is None:
        c = flux.source_comp(a)
        stash = (float(c.get_editor_property('Volume')), float(c.get_editor_property('Intensity')))
    with unreal.ScopedEditorTransaction('Flux source off ' + a.get_actor_label()):
        a.modify(); _drop_off_tags(a)
        a.tags = list(a.tags) + [unreal.Name('%s|v=%g|i=%g' % (OFF_TAG, stash[0], stash[1]))]
        write_source(a, {'volume': 0.0, 'intensity': 0.0})
    return stash


def set_on(a, values=None):
    """Restore the stored (or given) Volume + Intensity and remove the tag."""
    vals = values or get_off(a)
    with unreal.ScopedEditorTransaction('Flux source on ' + a.get_actor_label()):
        a.modify(); _drop_off_tags(a)
        if vals:
            write_source(a, {'volume': vals[0], 'intensity': vals[1]})
    return vals


# ------------------------------------------------------------------ sorting
def user_tags(a):
    return [t for t in flux.tags(a) if not t.startswith(OFF_TAG + '|')]


def sort_sources(srcs, sort, order):
    """srcs: [(actor, comp)] in level order. Returns them in the requested order (stable: ties keep level order)."""
    lab = lambda a: a.get_actor_label()
    if sort == 'Name':
        return sorted(srcs, key=lambda p: lab(p[0]).lower())
    if sort == 'Type':
        return sorted(srcs, key=lambda p: MODES.index((read_source(p[0]) or {}).get('mode', 'Add')))
    if sort == 'Tag':
        groups = [tuple(g) for g in (config.value('sort_tag_groups') or [])]
        if groups:
            gorder = []
            for _, g in groups:
                if g not in gorder:
                    gorder.append(g)
            gorder.append('other')

            def k(p):
                t = user_tags(p[0])
                g = next((grp for tag, grp in groups if tag in t), 'other')
                return (gorder.index(g), lab(p[0]).lower())
        else:
            def k(p):
                t = user_tags(p[0])
                return (0 if t else 1, t[0].lower() if t else '', lab(p[0]).lower())
        return sorted(srcs, key=k)
    if sort == 'Domain':
        doms = flux.domains()

        def k(p):
            inside = [d.get_actor_label() for d in doms if flux.in_domain(p[0], d)]
            return (0 if inside else 1, inside[0] if inside else '', lab(p[0]).lower())
        return sorted(srcs, key=k)
    pos = {l: i for i, l in enumerate(order)}   # Custom: saved labels first, unknown ones after in level order
    return sorted(srcs, key=lambda p: pos.get(lab(p[0]), len(pos)))


# ------------------------------------------------------------------ table
def _same(a, b):
    if a is None or b is None:
        return a is b
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(a - b) < 1e-4


SMALL_MIN = 2.0   # a source narrower than this many simulation cells can miss every cell centre


def too_small(a, c):
    """(footprint_cm, cell_cm) if the source is narrower than SMALL_MIN cells of its domain, else None.
    The sim only applies a source to cells whose CENTRE is inside its footprint, so a footprint smaller than a cell
    makes water or not depending on where it sits (2026-12-12: wet within ~3 cm of a cell centre, dry from ~6 cm)."""
    try:
        if _enum_idx(c.get_editor_property('Shape'), SHAPES) == 0:   # Fill covers the whole domain
            return None
    except Exception:
        pass
    fp = flux.footprint(c)
    if not fp:
        return None
    for d in flux.domains():
        if flux.in_domain(a, d):
            cs = flux.cell_size(d)
            if cs and min(fp) < SMALL_MIN * cs:
                return min(fp), cs
    return None


def _row_tip(a, c=None):
    p = a.get_actor_location(); s = a.get_actor_scale3d()
    doms = [d.get_actor_label() for d in flux.domains() if flux.in_domain(a, d)]
    fp = flux.footprint(c) if c is not None else None
    t = ('%s\nTags: %s\nDomain: %s\nLocation: %.0f, %.0f, %.0f   Scale: %.2f x %.2f%s\n'
         'Hover each box for what it does.' % (a.get_actor_label(), ', '.join(user_tags(a)) or '-',
                                               ', '.join(doms) or 'OUTSIDE every domain', p.x, p.y, p.z, s.x, s.y,
                                               '   Footprint about %.0f x %.0f cm' % fp if fp else ''))
    small = too_small(a, c) if c is not None else None
    if small:
        t = ('TOO SMALL: about %.0f cm across, but the simulation cells here are %.1f cm. The water only goes into '
             'cells whose centre lies inside the source, so a source this small makes water at some positions and '
             'none a few cm away. Scale the source up to at least %.0f cm (actor Scale %.1f or more), or use a finer '
             'domain.\n\n' % (small[0], small[1], SMALL_MIN * small[1],
                                SMALL_MIN * small[1] / max(small[0], 1e-6) * a.get_actor_scale3d().x)) + t
    return t


class Section:
    def __init__(self, ctx):
        self.ctx = ctx
        self.rows = []
        self.t_sync = time.time()

    # -- widgets <-> values
    @staticmethod
    def _set_widget(row, k, v):
        w = row['w'][k]
        if k in ('mode', 'shape'):
            w.set_selected_option(v)
        elif v is not None:
            w.set_value(float(v))

    @staticmethod
    def _get_widget(row, k):
        w = row['w'][k]
        if k in ('mode', 'shape'):
            return str(w.get_selected_option())
        return float(w.get_value())

    def _row_off_ui(self, row, off, stash=None):
        """Checkbox + gray the Volume/Intensity boxes; while off they show the stored values."""
        row['off'] = off
        try:
            row['w']['on'].set_is_checked(not off)
        except Exception:
            pass
        for k in OFF_KEYS:
            try:
                row['w'][k].set_is_enabled(not off)
            except Exception:
                pass
        if off and stash:
            for k, v in zip(OFF_KEYS, stash):
                row['applied'][k] = v; self._set_widget(row, k, v)

    # -- build
    def build(self, parent):
        ui = self.ctx.ui
        sec = ui.new(unreal.VerticalBox)
        slot = parent.add_child(sec)
        try:
            slot.set_padding(unreal.Margin(2.0, 8.0, 2.0, 2.0))
        except Exception:
            pass
        ui.add(sec, ui.text('Sources in this level (live, edits apply immediately)', size=FONT + 1,
                            tip_='Every FluidFlux source actor in the current level. Change a value and the source '
                                 'updates at once (each change is one undo step, Ctrl+Z). Values changed elsewhere '
                                 'appear within about a second. Changing a source restarts the editor simulation '
                                 '(FluidFlux behaviour).'))
        bar = ui.row(sec)
        b_save = ui.add(bar, ui.button('Save set', 'Save every source\'s values (type, shape, volume, intensity, height, '
                                       'edge, duration, velocity, on/off) under the name in the box, as '
                                       '<sets_folder>/<level>/<name>.json (settings sets_folder, now %s). Positions and '
                                       'sizes are not saved. An existing name is overwritten.'
                                       % config.value('sets_folder')))
        self.name = ui.name_box(bar, 'set_' + time.strftime('%m%d_%H%M'),
                                'Name for Save set (letters, digits, - and _). Saved per level.', 130)
        b_load = ui.add(bar, ui.button('Load set', 'Apply the set picked on the right to the sources with the same labels '
                                       '(values + height; sources are not moved sideways or resized). One undo step. '
                                       'The message line lists sources missing from the level or from the set.'))
        self.sets = ui.box(bar, 170, ui.combo([], 'Saved sets for this level (newest first). Pick one, then Load set.'))
        b_dir = ui.add(bar, ui.button('Open folder', "Open this level's saved sets in Explorer (%s/<level>; settings "
                                      'sets_folder). Sets are JSON files you can copy, rename or delete there; click '
                                      'Refresh afterwards.' % config.value('sets_folder')))
        self.ctx.bind(b_dir, lambda: self.ctx.explore(set_dir()))
        sort, order = load_order()
        ui.add(bar, ui.text('  Sort', SORT_TIP))
        self.sortc = ui.box(bar, 84, ui.combo(SORTS, SORT_TIP))
        self.sortc.set_selected_option(sort if sort in SORTS else 'Custom')
        self.sort = str(self.sortc.get_selected_option())
        head = ui.row(sec)
        for k, h, wdt, tp in COLS:
            if k in NUM_KEYS:
                ui.stretch(head, wdt, ui.text(h, tp))
            elif k in SMALL:
                ui.box(head, wdt, ui.text(h, tp, size=FONT - 3))
            else:
                ui.box(head, wdt, ui.text(h, tp))
        body = ui.new(unreal.VerticalBox); ui.add(sec, body)
        srcs = flux.sources()
        if not srcs:
            ui.add(body, ui.text('(no FluidFlux source in this level)' if flux.src_class() else
                                 '(FluidFlux not found at %s: check settings fluidflux_root)'
                                 % config.value('fluidflux_root')))
        for a, c in sort_sources(srcs, sort, order):
            v = read_source(a)
            if v is None:
                continue
            hb = ui.row(body)
            w = {}
            mv = ui.new(unreal.HorizontalBox); ui.box(hb, WID['move'], mv)
            w['up'] = ui.fixed(mv, 17, 18, ui.dark_button(u'▲', 'Move this source UP one row (switches Sort to '
                                                          'Custom; saved per level).', FONT - 2))
            w['down'] = ui.fixed(mv, 17, 18, ui.dark_button(u'▼', 'Move this source DOWN one row (switches Sort to '
                                                            'Custom; saved per level).', FONT - 2))
            w['sel'] = ui.fixed(hb, WID['sel'], 18, ui.dark_button(u'◎', TIP['sel'], FONT + 1))
            for k, glyph in zip(SMALL, ('C', 'P', 'F')):
                w[k] = ui.fixed(hb, WID[k], 18, ui.dark_button(glyph, TIP[k], FONT - 1))
            cb = ui.new(unreal.CheckBox); tip(cb, TIP['on'])
            w['on'] = ui.fixed(hb, WID['on'], 18, cb)
            lab = ui.text(a.get_actor_label(), _row_tip(a, c))
            lsb = ui.new(unreal.SizeBox); lsb.set_width_override(WID['label']); ui.add(hb, lsb, 0.5)
            lsb.add_child(lab)
            try:
                lab.slot.set_padding(unreal.Margin(4.0, 0, 2.0, 0))   # clear of the buttons on the left
            except Exception:
                pass
            w['label'] = lab
            w['mode'] = ui.box(hb, WID['mode'], ui.combo(MODES, TIP['mode']))
            w['shape'] = ui.box(hb, WID['shape'], ui.combo(SHAPES, TIP['shape']))
            for k in NUM_KEYS:
                w[k] = ui.stretch(hb, WID[k], ui.spin(*SPIN[k], tip_=TIP[k]))
            row = {'path': a.get_path_name(), 'label': a.get_actor_label(), 'w': w, 'applied': dict(v), 'last': 0.0}
            sc = a.get_actor_scale3d(); row['scale'] = (round(sc.x, 4), round(sc.y, 4))
            self._mark_small(row, a, c)
            for k in v:
                self._set_widget(row, k, v[k])
            stash = get_off(a)
            self._row_off_ui(row, stash is not None, stash)
            if v['height'] is None:
                tip(w['height'], TIP['height'] + '\n\nNO LANDSCAPE UNDER THIS SOURCE: height cannot be read or set.')
            self.rows.append(row)
            p, l = row['path'], row['label']
            self.ctx.bind(w['sel'], lambda p=p: self.ctx.select(p))
            self.ctx.bind(w['up'], lambda l=l: self.move(l, -1))
            self.ctx.bind(w['down'], lambda l=l: self.move(l, 1))
            self.ctx.bind(w['copy'], lambda row=row: self.copy_row(row))
            self.ctx.bind(w['paste'], lambda row=row: self.paste_row(row))
            self.ctx.bind(w['focus'], lambda row=row: self.focus_row(row))
        self.ctx.bind(b_save, self.save_set)
        self.ctx.bind(b_load, self.load_set)
        self.list_sets()
        small = [r['label'] for r in self.rows if r.get('small')]
        small_note = ('Too small for the simulation grid: %s. A source narrower than %g cells makes water at some '
                      'positions and none a few cm away. Scale it up (hover its name).'
                      % (', '.join(small), SMALL_MIN)) if small else None
        pinned = [r['label'] for r in self.rows if r['applied'].get('mode') in ('Set', 'Adjust') and not r.get('off')
                  and abs(r['applied'].get('intensity') or 0) > 1e-6]
        if pinned:
            self.pinned_note = ('Note: %s use%s Set/Adjust, which pin%s the water level inside the footprint every step: '
                                'water there looks static and comes back after Reset. Use Add for flowing water.'
                                % (', '.join(pinned), '' if len(pinned) > 1 else 's', '' if len(pinned) > 1 else 's'))
        if small_note:
            self.pinned_note = small_note + ('  ' + self.pinned_note if getattr(self, 'pinned_note', None) else '')
        return sec

    def _mark_small(self, row, a, c=None):
        """Prefix the label with '! ' and put the reason first in its tooltip when the source is too small."""
        if c is None:
            c = next((cc for aa, cc in flux.sources() if aa == a), None)
        small = bool(c is not None and too_small(a, c))
        if small == row.get('small') and row.get('tip_set'):
            return
        row['small'] = small; row['tip_set'] = True
        lab = row['w']['label']
        lab.set_text(('! ' if small else '') + row['label'])
        tip(lab, _row_tip(a, c))
        try:
            lab.set_color_and_opacity(unreal.SlateColor(unreal.LinearColor(1.0, 0.55, 0.15, 1.0) if small
                                                        else unreal.LinearColor(1.0, 1.0, 1.0, 1.0)))
        except Exception:
            pass

    # -- actions
    def _actor(self, row):
        a = unreal.find_object(None, row['path'])
        if not flux.valid(a):
            raise checks.Problem('%s is gone from the level: click Refresh.' % row['label'])
        return a

    def copy_row(self, row):
        a = self._actor(row)
        v = read_source(a)
        v.pop('height', None)
        stash = get_off(a)
        if stash is not None:   # an off source: its remembered values, not the zeros
            v['volume'], v['intensity'] = stash
        flux.state()['source_clip'] = {'from': row['label'], 'values': v}
        self.ctx.say('Copied %s: %s %s, volume %g, intensity %g, edge %g, duration %g, velocity %g, %g (not height). Click '
                     'P on a row to paste.' % (row['label'], v['mode'], v['shape'], v['volume'], v['intensity'], v['edge'],
                                              v['duration'], v['vx'], v['vy']))

    def paste_row(self, row):
        clip = flux.state().get('source_clip')
        if not clip:
            raise checks.Problem('Nothing copied yet: click C on the row to copy first.')
        checks.not_playing('pasting source values')
        a = self._actor(row)
        v = dict(clip['values'])
        vi = (v.pop('volume'), v.pop('intensity'))
        before = (read_source(a) or {}).get('mode')
        with unreal.ScopedEditorTransaction('Paste source values into ' + row['label']):
            write_source(a, v)
            if get_off(a) is not None:
                set_off(a, stash=vi)   # stays off, remembers the pasted values
            else:
                write_source(a, {'volume': vi[0], 'intensity': vi[1]})
        cur = read_source(a)
        row['applied'] = dict(cur)
        for k, x in cur.items():
            self._set_widget(row, k, x)
        stash = get_off(a)
        self._row_off_ui(row, stash is not None, stash)
        row['last'] = time.time()
        if v.get('mode') in ('Set', 'Adjust') and before not in ('Set', 'Adjust') and stash is None and vi[1]:
            self.ctx.warn(PIN_WARN % (row['label'], v['mode']))
        else:
            self.ctx.say('Pasted %s\'s values into %s%s (height kept). Ctrl+Z undoes it.'
                         % (clip['from'], row['label'], ' (still off)' if stash is not None else ''))

    def focus_row(self, row):
        a = self._actor(row)
        unreal.get_editor_subsystem(unreal.EditorActorSubsystem).set_selected_level_actors([a])
        unreal.SystemLibrary.execute_console_command(flux.world(), 'CAMERA ALIGN ACTIVEVIEWPORTONLY')
        self.ctx.say('Focused on %s.' % row['label'])

    def move(self, label, step):
        """Up/down button: switch to Custom (starting from the order on screen), swap with the neighbour, save, rebuild."""
        order = [r['label'] for r in self.rows]
        if label not in order:
            return
        i = order.index(label); j = i + step
        if j < 0 or j >= len(order):
            self.ctx.say('%s is already at the %s' % (label, 'top' if step < 0 else 'bottom')); return
        order[i], order[j] = order[j], order[i]
        _, saved = load_order()
        order += [l for l in saved if l not in order]   # keep labels of sources not in the level right now
        save_order('Custom', order)
        self.ctx.refresh()

    def list_sets(self):
        c = self.sets
        c.clear_options()
        d = set_dir()
        files = sorted((f for f in os.listdir(d) if f.endswith('.json') and not f.startswith('_')),
                       key=lambda f: -os.path.getmtime(d + '/' + f))
        for f in files:
            c.add_option(f[:-5])
        if files:
            c.set_selected_option(files[0][:-5])

    def save_set(self):
        nm = ''.join(ch for ch in str(self.name.get_text()).strip() if ch.isalnum() or ch in '-_') \
            or time.strftime('set_%m%d_%H%M')
        data = {'level': flux.level_name(), 'saved': time.strftime('%Y-%m-%d %H:%M:%S'), 'sources': {}}
        for a, c in flux.sources():
            v = read_source(a)
            if v:
                stash = get_off(a)
                v['on'] = stash is None
                if stash is not None:   # an off source: save the remembered values, not the zeros
                    v['volume'], v['intensity'] = stash
                v['tags'] = user_tags(a)
                data['sources'][a.get_actor_label()] = v
        p = set_dir() + '/' + nm + '.json'
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=1)
        self.list_sets(); self.sets.set_selected_option(nm)
        self.ctx.say('saved %d sources to %s' % (len(data['sources']), p))

    def load_set(self):
        nm = str(self.sets.get_selected_option())
        if not nm:
            self.ctx.say('no set picked'); return
        with open(set_dir() + '/' + nm + '.json', encoding='utf-8') as f:
            data = json.load(f)['sources']
        acts = {a.get_actor_label(): a for a, c in flux.sources()}
        done, missing = [], []
        with unreal.ScopedEditorTransaction('Load flux set ' + nm):
            for lab, v in data.items():
                a = acts.get(lab)
                if not a:
                    missing.append(lab); continue
                write_source(a, {k: v.get(k) for k in ('mode', 'shape', 'height', 'edge', 'duration', 'vx', 'vy')})
                vi = (v.get('volume', 0.0), v.get('intensity', 0.0))
                if v.get('on', True):
                    if get_off(a) is not None:
                        set_on(a, vi)
                    else:
                        write_source(a, {'volume': vi[0], 'intensity': vi[1]})
                else:
                    set_off(a, stash=vi)
                done.append(lab)
        extra = [l for l in acts if l not in data]
        for row in self.rows:   # show the loaded values now
            a = unreal.find_object(None, row['path'])
            cur = read_source(a) if flux.valid(a) else None
            if cur:
                row['applied'] = dict(cur)
                for k, v in cur.items():
                    self._set_widget(row, k, v)
                stash = get_off(a)
                self._row_off_ui(row, stash is not None, stash)
        self.ctx.say('loaded "%s": %d sources%s%s' % (
            nm, len(done), ('; not in level: ' + ', '.join(missing)) if missing else '',
            ('; not in set (unchanged): ' + ', '.join(extra)) if extra else ''))

    # -- tick
    def tick(self, now):
        """Returns True if the panel was asked to rebuild (sort change)."""
        s = str(self.sortc.get_selected_option())
        if s and s != self.sort:
            self.sort = s
            cur = [r['label'] for r in self.rows]
            _, saved = load_order()
            save_order(s, saved or cur)   # Custom keeps the saved order; with nothing saved, keep the current view
            self.ctx.refresh()
            return True
        for row in self.rows:
            try:   # On checkbox
                want_on = bool(row['w']['on'].is_checked())
            except Exception:
                want_on = not row.get('off')
            if want_on == bool(row.get('off')):
                a = unreal.find_object(None, row['path'])
                if flux.valid(a):
                    if want_on:
                        vals = set_on(a)
                        self._row_off_ui(row, False)
                        if vals:
                            for k, v in zip(OFF_KEYS, vals):
                                row['applied'][k] = v; self._set_widget(row, k, v)
                        self.ctx.say('%s on (volume %g, intensity %g)' % (row['label'], *(vals or (0, 0))))
                    else:
                        stash = set_off(a)
                        self._row_off_ui(row, True, stash)
                        self.ctx.say('%s off (remembered volume %g, intensity %g)' % (row['label'], *(stash or (0, 0))))
                    row['last'] = now
                continue
            changed = {}
            for k in row['applied']:
                if row.get('off') and k in OFF_KEYS:
                    continue
                if k == 'height' and row['applied'][k] is None:
                    continue
                try:
                    v = self._get_widget(row, k)
                except Exception:
                    continue
                if not _same(v, row['applied'][k]):
                    changed[k] = v
            if changed and now - row['last'] >= APPLY_GAP:
                a = unreal.find_object(None, row['path'])
                if not flux.valid(a):
                    continue
                write_source(a, changed)
                if changed.get('mode') in ('Set', 'Adjust'):
                    self.ctx.warn(PIN_WARN % (row['label'], changed['mode']))
                row['applied'].update(changed); row['last'] = now
        if now - self.t_sync >= SYNC:   # pick up changes made elsewhere
            self.t_sync = now
            for row in self.rows:
                a = unreal.find_object(None, row['path'])
                if not flux.valid(a) or now - row['last'] < 1.0:
                    continue
                cur = read_source(a)
                if not cur:
                    continue
                sc = a.get_actor_scale3d(); sc = (round(sc.x, 4), round(sc.y, 4))
                if sc != row.get('scale'):   # rescaled: re-check the too-small mark
                    row['scale'] = sc; row['tip_set'] = False
                    self._mark_small(row, a)
                stash = get_off(a)
                if (stash is not None) != bool(row.get('off')):   # switched on/off elsewhere (set load, undo, ...)
                    self._row_off_ui(row, stash is not None, stash)
                for k, v in cur.items():
                    if row.get('off') and k in OFF_KEYS:
                        continue
                    if not _same(v, row['applied'][k]) and _same(self._get_widget(row, k), row['applied'][k]):
                        row['applied'][k] = v
                        self._set_widget(row, k, v)
        return False
