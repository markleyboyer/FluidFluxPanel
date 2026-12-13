"""Initial state + static water mesh section. Works on the ONE domain picked at the top ("All domains" is refused when
the level has more than one domain).
    water states:  <states_folder>/<Level>/PDA_<name>  (PDA_FluxSimulationState)
    static meshes: <baked_folder>/SM_<name>  + actor Water_<name>
"""
import time

import unreal

from . import bake, checks, config, flux

CURRENT = 'Current water (export now)'
NONE = '(none - start dry)'


def tips():
    states = config.value('states_folder'); baked = config.value('baked_folder')
    mi = config.value('static_material').split('/')[-1]
    return {
        'head': 'Initial state = the water a domain starts with when the simulation restarts (Reset button, Play, level '
                'load). Without one the domain starts dry and has to fill from its sources every time.',
        'cur': 'The picked domain\'s Initial State right now (its InitialState property). Reset restarts the editor '
               'simulation from this water; Play starts from it too.',
        'name': 'Name for the saved state (letters, digits, _ ). Saved as %s/<level>/PDA_<name>. An existing name is '
                'overwritten.' % states,
        'save': 'Export the picked domain\'s water AS IT IS NOW into PDA_<name> and make it the domain\'s Initial State. '
                'Let the sim run until the water looks right first (Start, wait, then Stop or keep running). The domain '
                'must be square with a power-of-two size (512, 1024, 2048 cells).',
        'list': 'Saved water states for this level (A-Z), then states in %s (Baked/...), plus whatever state the domain '
                'already uses. Pick one and click Use, or pick one as the Source of a static mesh below.' % baked,
        'use': 'Make the state picked on the left the domain\'s Initial State, then click Reset (top row) to restart the '
               'sim from it. Picking "(none - start dry)" is the same as Clear.',
        'clear': 'Remove the domain\'s Initial State so the sim starts dry. The state asset is kept; Use brings it back.',
        'mhead': 'Static water mesh = a frozen copy of the water surface as an ordinary static mesh (no simulation cost, '
                 'renders anywhere, e.g. distant water or a still pond). Built from a water state.',
        'src': 'What the mesh is built from: "Current water (export now)" exports the picked domain\'s water first (into '
               '%s/PDA_<mesh name>); or pick a saved state from the list.' % baked,
        'lod': 'Mesh detail: 1 = one vertex per sim cell (finest). Too fine runs out of Blueprint loop iterations and '
               'gives 0 triangles: the limit depends on how much of the domain holds water. A 2048-cell domain needs 4 or '
               'coarser (a state covering most of the domain may need 6-8); 1024 cells: 2+; 512 cells: 1+. Very coarse '
               '(16) can also give 0. FluidFlux needs MaximumLoopIterationCount raised in DefaultEngine.ini '
               '([/Script/Engine.Engine], e.g. 10000000) for the finer levels.',
        'tol': 'Simplify tolerance in cm: higher merges more flat triangles (lighter mesh, rougher shoreline). 0 = no '
               'simplification.',
        'mname': 'Name for the mesh: saved as %s/SM_<name> and placed as actor Water_<name> in outliner folder %s/Baked. An '
                 'existing mesh and actor of the same name are replaced.' % (baked, config.value('outliner_folder')),
        'prev': 'Build a preview of the mesh on the WaterBakeGenerator actor (placed at the domain). Check the triangle '
                'count in the message line; change LOD / Simplify and preview again until it looks right.',
        'msave': 'Save the previewed mesh as SM_<name>, place it as actor Water_<name> (no collision, no shadow%s) and '
                 'remove the preview. The mesh gets its own material MI_<name>: a copy of %s holding what the picked '
                 'domain\'s surface would give it (the water state\'s textures, the domain\'s position and size, the '
                 'colour presets as they are now, the foam look of its material), so the actor looks like the surface without it. Keep the actor where '
                 'it is (the look is fixed to that spot), and save again after changing colour presets.'
                 % ((', layer ' + config.value('bake_layer')) if config.value('bake_layer') else '', mi),
        'mhide': "Remove the WaterBakeGenerator preview from the level. (Only hiding it was not enough: Unreal doesn't save "
                 'a temporary hide, so it came back as frozen water when the level was reopened.) Preview mesh makes a new '
                 'one.',
        'sdir': "Show this level's saved water states in the Content Browser (%s/<level>)." % states,
        'surf': 'What the picked domain\'s FluidFlux surface shows: the live simulation, or a baked mesh (Use on '
                'surface).',
        'usesurf': 'FluidFlux\'s own static-water method: the domain\'s surface renders the saved mesh SM_<Name> itself '
                   '(Surface Mesh Mode = Domain Generated Mesh, Generated Static Mesh = SM_<Name>, Surface Over Baked '
                   'Material = %s) with the water state the mesh was built from, so it keeps its colour presets and '
                   'FluidFlux shading with no simulation running. Save static mesh first. The domain is stopped; for a '
                   'surface that stays static in Play, delete or disable the domain (it drives the surface again when it '
                   'runs). Back to live undoes it.' % mi,
        'live': 'Put the surface back on the live simulation: its earlier Surface Mesh Mode and baked material come back, '
                'the baked mesh is removed from it and its Simulation State is cleared, so it follows the domain again. Then Start (and Reset) the domain.',
        'mdir': 'Show the baked static meshes (SM_*) and the states exported for them in the Content Browser (%s).'
                % baked,
    }


def state_dir():
    return config.value('states_folder') + '/' + flux.level_name()


def _prop(obj, names, value=None, write=False):
    for n in names:
        try:
            if write:
                obj.set_editor_property(n, value); return True
            return obj.get_editor_property(n)
        except Exception:
            continue
    if write:
        raise RuntimeError('property %s not found on %s' % (names[0], obj.get_name()))
    return None


def get_initial(dom):
    return _prop(dom, ('initialState', 'InitialState'))


def set_initial(dom, st):
    with unreal.ScopedEditorTransaction('Flux initial state'):
        dom.modify()
        _prop(dom, ('initialState', 'InitialState'), st, write=True)


def list_states(dom=None):
    """[(label, package path)]: this level's state folder (A-Z), then the baked folder, then the domain's current state
    if it lives elsewhere."""
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    out = []
    for folder, prefix in ((state_dir(), ''), (config.value('baked_folder'), 'Baked/')):
        try:   # state assets only (an export also writes _Ground/_Height/_Velocity textures next to the state)
            for a in reg.get_assets_by_path(folder, False):
                if 'FluxSimulationState' in str(a.asset_class_path.asset_name):
                    p = str(a.package_name)
                    out.append((prefix + p.split('/')[-1], p))
        except Exception:
            pass
    out.sort(key=lambda t: (t[0].startswith('Baked/'), t[0].lower()))
    cur = get_initial(dom) if dom else None
    if cur:
        cp = cur.get_path_name().split('.')[0]
        if cp not in [p for _, p in out]:
            out.append((cp.split('/')[-1] + '  (' + '/'.join(cp.split('/')[:-1]) + ')', cp))
    return out


class Section:
    def __init__(self, ctx):
        self.ctx = ctx
        self.paths = {}
        self.t = 0.0
        self.check_at = 0
        self.dom_label = None

    def dom(self, quiet=False):
        d, why = flux.one_domain(self.ctx.choice())
        if not d and not quiet:
            self.ctx.say(why)
        return d

    def build(self, parent):
        ui = self.ctx.ui; T = tips()
        sec = ui.new(unreal.VerticalBox)
        s = parent.add_child(sec)
        try:
            s.set_padding(unreal.Margin(2, 8, 2, 2))
        except Exception:
            pass

        ui.hairline(sec)
        ui.add(sec, ui.text('Initial state (picked domain)', T['head'], size=10))
        r = ui.row(sec)
        ui.add(r, ui.text('Starts from: ', T['cur']))
        self.cur = ui.box(r, 170, ui.text('-', T['cur']))
        self.sname = ui.name_box(r, 'Start_' + time.strftime('%m%d_%H%M'), T['name'], 140)
        b_save = ui.add(r, ui.button('Save water as initial state', T['save']))
        ui.add(r, ui.text('   '))
        self.slist = ui.box(r, 190, ui.combo([], T['list']))
        b_use = ui.add(r, ui.button('Use', T['use']))
        b_clear = ui.add(r, ui.button('Clear', T['clear']))
        b_sdir = ui.add(r, ui.button('Open folder', T['sdir']))

        _, mesh = self.ctx.section(parent, 'mesh', 'Static water mesh', T['mhead'])
        r = ui.row(mesh)
        ui.add(r, ui.text('Source ', T['src']))
        self.msrc = ui.box(r, 210, ui.combo([], T['src']))
        ui.add(r, ui.text('  LOD ', T['lod']))
        self.lod = ui.box(r, 46, ui.spin(1, 16, 1, 8, 1, 0, T['lod']))
        ui.add(r, ui.text('  Simplify ', T['tol']))
        self.tol = ui.box(r, 56, ui.spin(0, 50, 0, 5, 0.1, 1, T['tol'])); self.tol.set_value(0.5)
        ui.add(r, ui.text('  Name ', T['mname']))
        self.mname = ui.name_box(r, 'Water_' + flux.level_name().replace('L_', ''), T['mname'], 150)
        b_prev = ui.add(r, ui.button('Preview mesh', T['prev']))
        b_msave = ui.add(r, ui.button('Save static mesh', T['msave']))
        b_hide = ui.add(r, ui.button('Remove preview', T['mhide']))
        b_mdir = ui.add(r, ui.button('Open folder', T['mdir']))
        r = ui.row(mesh)
        ui.add(r, ui.text('On the surface: ', T['surf']))
        self.sstat = ui.box(r, 300, ui.text('-', T['surf']))
        b_use_s = ui.add(r, ui.button('Use on surface', T['usesurf']))
        b_live = ui.add(r, ui.button('Back to live', T['live']))

        for b, fn in ((b_save, self.on_save), (b_use, self.on_use), (b_clear, self.on_clear),
                      (b_prev, self.on_preview), (b_msave, self.on_msave), (b_hide, self.on_hide)):
            self.ctx.bind(b, fn)
        self.ctx.bind(b_sdir, lambda: self.ctx.browse(state_dir()))
        self.ctx.bind(b_mdir, lambda: self.ctx.browse(config.value('baked_folder')))
        self.ctx.bind(b_use_s, self.on_use_surface)
        self.ctx.bind(b_live, self.on_back_live)
        self.refresh_lists(set_lod=True)
        return sec

    def refresh_lists(self, set_lod=False):
        d = self.dom(quiet=True)
        cur = get_initial(d) if d else None
        self.cur.set_text(cur.get_name() if cur else ('(none - starts dry)' if d else '(pick one domain)'))
        states = list_states(d)
        self.paths = {lab: p for lab, p in states}
        for c, first in ((self.slist, [NONE]), (self.msrc, [CURRENT])):
            keep = str(c.get_selected_option() or '')
            c.clear_options()
            for o in first + [lab for lab, _ in states]:
                c.add_option(o)
            c.set_selected_option(keep if keep and keep in first + list(self.paths) else first[0])
        if cur:
            cp = cur.get_path_name().split('.')[0]
            for lab, p in states:
                if p == cp:
                    self.slist.set_selected_option(lab)
        if set_lod and d:
            n = d.get_editor_property('areaResolution').x
            self.lod.set_value(4 if n >= 2048 else 2 if n >= 1024 else 1)
        self.dom_label = d.get_actor_label() if d else None
        self.show_surface(d)

    def show_surface(self, d):
        try:
            txt = bake.surface_status(bake.surface_of(d)) if d else '(pick one domain)'
            if str(self.sstat.get_text()) != txt:
                self.sstat.set_text(txt)
        except Exception:
            pass

    def tick(self, now):
        if self.check_at and now >= self.check_at:
            self.check_at = 0
            n = bake.generator_tris()
            if getattr(self, 'preview', None):
                self.preview['tris'] = n
            if n == 0:
                self.ctx.warn(self.check_msg + ': 0 triangles at LOD %d -> LOD too fine for this much water (FluidFlux '
                             'hit its loop limit: try a coarser LOD, e.g. 6 or 8), or the state holds no water (run the '
                             'sim first)' % self.lod.get_value())
            else:
                self.ctx.say('%s: %s triangles (LOD %d, simplify %.1f). Save static mesh when it looks right.'
                             % (self.check_msg, n, self.lod.get_value(), self.tol.get_value()))
        if now - self.t < 1.0:
            return
        self.t = now
        d = self.dom(quiet=True)
        lab = d.get_actor_label() if d else None
        cur = get_initial(d) if d else None
        want = cur.get_name() if cur else ('(none - starts dry)' if d else '(pick one domain)')
        if lab != self.dom_label or str(self.cur.get_text()) != want:
            self.refresh_lists(set_lod=lab != self.dom_label)
        else:
            self.show_surface(d)

    # -- actions (each runs checks first: checks.Problem stops it with a message, checks.confirm asks for a 2nd click)
    def _domain(self, what):
        checks.not_playing(what)
        checks.fluidflux()
        return checks.one_domain(self.ctx.choice())

    def on_save(self):
        d = self._domain('saving a water state')
        checks.exportable(d)
        name = checks.name(self.sname.get_text(), 'water state')
        path = state_dir() + '/PDA_' + name
        t = checks.sim_time(d)
        if t is not None and t <= 0 and not checks.confirm(
                self.ctx, 'save:' + path, '%s has no simulated water yet (sim time 0 s since the last Reset), so the '
                'state would be DRY. Click Start and let the water build up first (keep Unreal in front).'
                % d.get_actor_label()):
            return
        if checks.asset_exists(path) and not checks.confirm(
                self.ctx, 'save:' + path, 'A state named PDA_%s already exists for this level and will be '
                'OVERWRITTEN.' % name):
            return
        self.ctx.say('Exporting %s water to %s ...' % (d.get_actor_label(), path))
        st = bake.export_state(d, path)
        set_initial(d, st)
        self.refresh_lists()
        self.ctx.say('Saved %s water (%.0f s of sim) to %s and made it the Initial State. Reset restarts from it; '
                     'SAVE THE LEVEL to keep the setting.' % (d.get_actor_label(), t or 0, path))

    def on_use(self):
        d = self._domain('changing the initial state')
        lab = str(self.slist.get_selected_option() or '')
        if not lab or lab == NONE:
            return self.on_clear()
        if lab not in self.paths:
            raise checks.Problem('"%s" is not in the list any more: click Refresh and pick again.' % lab)
        st = unreal.load_asset(self.paths[lab])
        if not st:
            raise checks.Problem('Could not load %s (deleted or moved?). Click Refresh.' % self.paths[lab])
        sr, dr = checks.state_resolution(st), checks.resolution(d)
        if sr and sr != dr and not checks.confirm(
                self.ctx, 'use:' + lab, '%s was saved from a %d x %d domain but %s is %d x %d cells: the water will '
                'not line up.' % (lab, sr[0], sr[1], d.get_actor_label(), dr[0], dr[1])):
            return
        cur = get_initial(d)
        if cur and cur.get_path_name().split('.')[0] == self.paths[lab]:
            self.ctx.say('%s already starts from %s. Click Reset (while running) to restart from it.'
                         % (d.get_actor_label(), lab))
            return
        set_initial(d, st)
        self.refresh_lists()
        self.ctx.say('%s now starts from %s. Click Reset (while running) to restart from it; SAVE THE LEVEL to keep '
                     'the setting.' % (d.get_actor_label(), lab))

    def on_clear(self):
        d = self._domain('changing the initial state')
        if not get_initial(d):
            self.ctx.say('%s has no Initial State: it already starts dry.' % d.get_actor_label())
            return
        set_initial(d, None)
        self.refresh_lists()
        self.ctx.say('%s Initial State cleared: it starts dry after Reset (the state asset is kept). SAVE THE LEVEL '
                     'to keep the setting.' % d.get_actor_label())

    def on_preview(self):
        d = self._domain('building a mesh preview')
        name = checks.name(self.mname.get_text(), 'mesh')
        src = str(self.msrc.get_selected_option() or CURRENT)
        lod, tol = self.lod.get_value(), self.tol.get_value()
        # no undo transaction here: the mesh generator skips its rebuild inside one (0 triangles)
        if src == CURRENT or src not in self.paths:
            checks.exportable(d)
            t = checks.sim_time(d)
            if t is not None and t <= 0 and not checks.confirm(
                    self.ctx, 'prev:' + name, '%s has no simulated water yet (sim time 0 s since the last Reset): '
                    'the mesh would be empty. Click Start and let the water build up, or pick a saved state as Source.'
                    % d.get_actor_label()):
                return
            cells = checks.resolution(d)[0]
            adv = checks.lod_advice(cells, lod)
            if adv and not checks.confirm(self.ctx, 'prev:' + name, adv):
                return
            path = config.value('baked_folder') + '/PDA_' + name
            self.ctx.say('Exporting %s water to %s ...' % (d.get_actor_label(), path))
            st = bake.export_state(d, path)
            label = 'Exported %s -> PDA_%s, preview' % (d.get_actor_label(), name)
        else:
            st = unreal.load_asset(self.paths[src])
            if not st:
                raise checks.Problem('Could not load %s (deleted or moved?). Click Refresh.' % self.paths[src])
            sr = checks.state_resolution(st)
            adv = checks.lod_advice(sr[0], lod) if sr else None
            if adv and not checks.confirm(self.ctx, 'prev:' + src, adv):
                return
            label = 'Preview from ' + src
        bake.build_preview(st, d, lod, tol)
        self.preview = {'name': name, 'tris': None, 'label': label}
        self.ctx.say(label + ' ... counting triangles')
        self.check_at = time.time() + 1.0   # the count is only right after the rebuild has run
        self.check_msg = label

    def on_msave(self):
        checks.not_playing('saving a static mesh')
        checks.fluidflux()
        name = checks.name(self.mname.get_text(), 'mesh')
        g = bake.generator(create=False)
        if not g:
            raise checks.Problem('There is no preview in this level yet: click Preview mesh first, check the triangle '
                                 'count, then Save static mesh.')
        if g.is_temporarily_hidden_in_editor():
            raise checks.Problem('The preview is hidden: click Preview mesh again first, so you save what you see.')
        tris = bake.generator_tris()
        if tris == 0:
            raise checks.Problem('The preview has 0 triangles, so there is nothing to save. Preview again with a '
                                 'coarser LOD (e.g. 6 or 8) or from a state that holds water.')
        pv = getattr(self, 'preview', None)
        if pv and pv['name'] != name and not checks.confirm(
                self.ctx, 'msave:' + name, 'The preview was built as "%s" but the Name box now says "%s".'
                % (pv['name'], name)):
            return
        path = config.value('baked_folder') + '/SM_' + name
        if checks.asset_exists(path) and not checks.confirm(
                self.ctx, 'msave:' + name, 'SM_%s already exists and will be REPLACED, together with its placed actor '
                '(other levels using that mesh change too).' % name):
            return
        d, _ = flux.one_domain(self.ctx.choice())
        msg = bake.save_mesh(name, bake.surface_of(d) if d else None)
        if not msg.startswith('saved'):
            raise checks.Problem('Save static mesh failed: %s.' % msg)
        self.ctx.say(msg[0].upper() + msg[1:] + '. SAVE THE LEVEL to keep the placed actor.')

    def on_hide(self):
        n = bake.remove_preview()
        self.ctx.say('Preview removed (Preview mesh makes a new one when needed).' if n else
                     'There is no preview in this level.')

    def on_use_surface(self):
        d = self._domain('changing the surface')
        surf = bake.surface_of(d)
        if not surf:
            raise checks.Problem('%s has no water surface (its Surface Actor Reference is empty), so there is nothing to '
                                 'show the mesh on.' % d.get_actor_label())
        name = checks.name(self.mname.get_text(), 'mesh')
        path = config.value('baked_folder') + '/SM_' + name
        if not checks.asset_exists(path):
            raise checks.Problem('SM_%s doesn\'t exist yet: click Save static mesh first (or type the name of a mesh you '
                                 'saved before).' % name)
        sm = unreal.load_asset(path)
        st = bake.mesh_state(sm)
        alt = config.value('baked_folder') + '/PDA_' + name
        if not st and checks.asset_exists(alt):
            st = unreal.load_asset(alt)
        if not st:
            raise checks.Problem('Can\'t tell which water state SM_%s was built from (it was saved before the panel '
                                 'recorded that). Preview and save it again, then Use on surface.' % name)
        sr, dr = checks.state_resolution(st), checks.resolution(d)
        if sr and sr != dr and not checks.confirm(
                self.ctx, 'usesurf:' + name, 'SM_%s was built from a %d x %d state but %s is %d x %d cells: the surface\'s '
                'textures will not line up.' % (name, sr[0], sr[1], d.get_actor_label(), dr[0], dr[1])):
            return
        stopped = ''
        if checks.running(d):
            flux.sim_call(d, 'StopSimulation')
            stopped = ' The domain was stopped.'
        bake.use_on_surface(surf, sm, st, bake.static_material())
        self.show_surface(d)
        self.ctx.say('%s now shows SM_%s with water state %s (its colour presets still apply).%s Start, Reset and Play '
                     'run the domain, which drives the surface again: click Back to live first, or delete/disable the '
                     'domain for water that stays static. SAVE THE LEVEL to keep it.'
                     % (surf.get_actor_label(), name, st.get_name(), stopped))

    def on_back_live(self):
        d = self._domain('changing the surface')
        surf = bake.surface_of(d)
        if not surf:
            raise checks.Problem('%s has no water surface (its Surface Actor Reference is empty).' % d.get_actor_label())
        if bake.live_settings(surf) is None:
            self.ctx.say('%s already shows the live simulation.' % surf.get_actor_label())
            return
        bake.back_to_live(surf, d)
        self.show_surface(d)
        self.ctx.say('%s follows the live simulation again. Click Start (then Reset) to run it. SAVE THE LEVEL to keep '
                     'the change.' % surf.get_actor_label())
