"""FluidFlux rain rows (inside the Rain section, rain.py): the look of the splashes a FluidFlux rain actor makes where its drops hit the water.

Works with any particle actor that has SplashSize / SplashLifetime variables and a particle system with user parameters
of the same names. Where each value is kept:
- size, duration and drops per second: on the ACTOR (saved with the level);
- whiteness, opacity and rings: in the system's splash and ring MATERIAL INSTANCES (shared assets, saved with Save).
All of it changes live, without recompiling or restarting the rain.
"""
import unreal

from . import checks, flux, particles
from .foam import set_quiet

MEL = unreal.MaterialEditingLibrary
APPLY_GAP = 0.1

# key, label, (min, max, slider min, slider max, delta, digits), tooltip
ACTOR = [
    ('SplashSize', 'Size', (1, 500, 5, 80, 0.5, 1),
     'Width of each splash in cm. The rings around it grow and shrink with it.'),
    ('SplashLifetime', 'Duration', (0.05, 5, 0.1, 2, 0.01, 2),
     'How long each splash and its rings last, in seconds. Shorter = fewer on the water at once.'),
    ('SpawnRate', 'Drops / s', (0, 100000, 0, 3000, 10, 0),
     'Rain drops per second in the rain volume. Every drop that lands makes one splash, so this is how BUSY the water '
     'looks. It also thins or thickens the falling rain.'),
]
SPLASH = [
    ('WhiteOutline', 'Whiteness', (0, 10, 0, 3, 0.01, 2),
     'Splash material WhiteOutline: how white the splash is. Lower this first if the splashes look like foam.'),
    ('Visibility', 'Opacity', (0, 10, 0, 4, 0.01, 2),
     'Splash material Visibility: how solid the splash is. 0 = invisible. The splash is quite see-through even at 1.5, so '
     'low values disappear quickly.'),
]
RINGS = [
    ('White', 'Whiteness', (0, 1, 0, 0.1, 0.0005, 4),
     'Ring material White: how white the ripple rings are. Very small numbers are normal (the original is 0.005).'),
    ('Circles', 'Count', (0, 20, 0, 10, 0.1, 1),
     'Ring material Circles: how many ripple rings each splash has.'),
    ('Refractrion', 'Distortion', (0, 1, 0, 0.3, 0.001, 3),
     'Ring material Refractrion (the name is misspelled in FluidFlux): how strongly the rings bend what is seen through '
     'the water.'),
]
T_HEAD = ('The look of the splashes rain makes on the water. These are only visual: they never add water or real foam to '
          'the simulation (for that, see the Foam section).')
T_ACTOR = ('Kept on the rain actor, so SAVE THE LEVEL to keep these. Every rain actor in the level that uses the same '
           'particle system changes together.')
T_SPLASH = 'The little splash at the impact point. Kept in the splash material: click Save look to keep changes.'
T_RINGS = 'The ripple rings around each splash. Kept in the ring material: click Save look to keep changes.'
T_SAVE = ('Save the splash and ring materials. Size, duration and drops per second are kept on the rain actor, so save the '
          'level (Ctrl+S) as well to keep those.')
T_BACK = ('Put every value back to what it was at the last Save look, or when the panel first showed this rain. One undo '
          'step.')
T_SELECT = 'Select the rain actor(s) in the level.'


def _prop(a, key):
    try:
        return float(a.get_editor_property(key))
    except Exception:
        return None


def _param(a, key):
    """The value the particle system is using, or None if it has no such parameter."""
    c = particles.niagara(a)
    r = c.get_variable_float(key) if c else None
    if isinstance(r, tuple):
        r = r[0] if r[1] else None
    return None if r is None else float(r)


def rain_actors():
    """Actors with splash settings; those on the first one's particle system."""
    out = [a for a in particles.particle_actors()
           if _prop(a, 'SplashSize') is not None and _param(a, 'SplashSize') is not None]
    if not out:
        return []
    sys0 = particles.niagara(out[0]).get_asset()
    return [a for a in out if particles.niagara(a).get_asset() == sys0]


def look_materials(system):
    """(splash, ring) material instances drawn by the system's sprites; recognised by their parameters."""
    found = [None, None]
    prefix = system.get_path_name() + ':'
    for r in unreal.ObjectIterator(unreal.NiagaraSpriteRendererProperties):
        if not r.get_path_name().startswith(prefix):
            continue
        m = r.get_editor_property('material')
        if not isinstance(m, unreal.MaterialInstanceConstant):
            continue
        names = set(str(n) for n in MEL.get_scalar_parameter_names(m))
        for i, rows in enumerate((SPLASH, RINGS)):
            if found[i] is None and all(k in names for k, _, _, _ in rows):
                found[i] = m
    return found


class Section:
    """The FluidFlux rain rows; rain.py adds the heading and the on/off switch."""
    title = 'FluidFlux rain'
    tip = T_HEAD

    def __init__(self, ctx):
        self.ctx = ctx
        self.w = {}          # (group, key) -> spin box
        self.applied = {}    # (group, key) -> value last read or set
        self.actors, self.mats = [], [None, None]
        self.last = self.t_sync = 0.0
        self.paths = None

    def build(self, parent):
        ui = self.ctx.ui
        sec = parent
        r = ui.row(sec)
        self.info = ui.add(r, ui.text('-', T_HEAD))
        for group, label, rows, tp in (('actor', 'Rain', ACTOR, T_ACTOR), ('splash', 'Splash', SPLASH, T_SPLASH),
                                       ('rings', 'Rings', RINGS, T_RINGS)):
            r = ui.row(sec)
            ui.box(r, 70, ui.text(label, tp))
            for key, lab, rng, t in rows:
                ui.box(r, 62, ui.text(' ' + lab + ' ', t))
                self.w[(group, key)] = ui.box(r, 80, ui.spin(*rng, tip_=t))
        r = ui.row(sec)
        for label, tp, fn in (('Save look', T_SAVE, self.on_save), ('Put back', T_BACK, self.on_back),
                              ('Select rain', T_SELECT, self.on_select)):
            self.ctx.bind(ui.add(r, ui.button(label, tp)), fn)
        self.load()
        return sec

    # -- values
    def _mat(self, group):
        return self.mats[0] if group == 'splash' else self.mats[1]

    def _read(self, group, key):
        if group == 'actor':
            if not self.actors:
                return None
            v = _prop(self.actors[0], key)
            return v if key == 'SpawnRate' or v else _param(self.actors[0], key)   # 0 = the system's own value
        m = self._mat(group)
        return float(MEL.get_material_instance_scalar_parameter_value(m, key)) if m else None

    def _write(self, changed):
        """changed: {(group, key): value}. One undo step."""
        with unreal.ScopedEditorTransaction('Rain splashes'):
            for (group, key), v in changed.items():
                if group == 'actor':
                    for a in self.actors:
                        a.modify()
                        set_quiet(a, key, v)   # quiet: a notified change re-runs construction and restarts the rain
                        particles.niagara(a).set_variable_float(key, v)
                else:
                    m = self._mat(group)
                    m.modify()
                    MEL.set_material_instance_scalar_parameter_value(m, key, v)
        self.applied.update(changed)

    def load(self):
        self.actors = rain_actors()
        self.paths = [a.get_path_name() for a in self.actors]
        self.mats = look_materials(particles.niagara(self.actors[0]).get_asset()) if self.actors else [None, None]
        self.applied = {}
        for k, w in self.w.items():
            v = self._read(*k)
            w.set_is_enabled(v is not None)
            if v is not None:
                w.set_value(v); self.applied[k] = v
        if not self.actors:
            self.info.set_text('No rain with splash settings in this level.')
            return
        self.info.set_text('%s%s' % (', '.join(a.get_actor_label() for a in self.actors),
                                     '' if all(self.mats) else '   (splash or ring material is not a material instance: '
                                                               'those boxes are off)'))
        base = flux.state().setdefault('splash_base', {})
        if base.get('paths') != self.paths:
            self._remember()

    def _remember(self):
        flux.state()['splash_base'] = {'paths': self.paths, 'values': dict(self.applied)}

    # -- buttons
    def _need(self):
        checks.not_playing('changing the rain splashes')
        if not self.actors or not all(flux.valid(a) for a in self.actors):
            raise checks.Problem('There is no rain with splash settings in this level.')

    def on_save(self):
        self._need()
        bad = [m.get_name() for m in self.mats if m and not unreal.EditorAssetLibrary.save_loaded_asset(m, False)]
        if bad:
            raise checks.Problem('Could not save %s (read-only or open elsewhere?).' % ', '.join(bad))
        self._remember()
        self.ctx.say('Saved the splash materials. Save the level (Ctrl+S) too: size, duration and drops per second are kept '
                     'on the rain actor.')

    def on_back(self):
        self._need()
        old = flux.state().get('splash_base', {}).get('values', {})
        changed = {k: v for k, v in old.items() if k in self.applied and abs(v - self.applied[k]) > 1e-6}
        if changed:
            self._write(changed)
            for k, v in changed.items():
                self.w[k].set_value(v)
        self.ctx.say('Rain splashes: %s' % ('%d value(s) put back.' % len(changed) if changed else 'nothing to put back.'))

    def on_select(self):
        self._need()
        unreal.get_editor_subsystem(unreal.EditorActorSubsystem).set_selected_level_actors(self.actors)
        self.ctx.say('Selected ' + ', '.join(a.get_actor_label() for a in self.actors))

    # -- tick
    def tick(self, now):
        if now - self.t_sync >= 1.0:   # rain added or deleted, values changed in Details or the material, undo
            self.t_sync = now
            if [a.get_path_name() for a in rain_actors()] != self.paths:
                self.load(); return
            for k, v in list(self.applied.items()):
                cur = self._read(*k)
                if cur is not None and abs(cur - v) > 1e-6 and abs(self.w[k].get_value() - v) < 1e-5:
                    self.applied[k] = cur; self.w[k].set_value(cur)
        if now - self.last < APPLY_GAP or not all(flux.valid(a) for a in self.actors):
            return
        changed = {k: float(self.w[k].get_value()) for k, v in self.applied.items()
                   if abs(float(self.w[k].get_value()) - v) > 1e-5}
        if changed:
            self._write(changed); self.last = now
            names = {(g, k): lab for g, rows in (('actor', ACTOR), ('splash', SPLASH), ('rings', RINGS))
                     for k, lab, _, _ in rows}
            self.ctx.say('Rain splashes: ' + ', '.join('%s %s %g' % (k[0] if k[0] != 'actor' else 'rain', names[k].lower(), v)
                                                       for k, v in changed.items()))
