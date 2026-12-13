"""The FluidFlux Panel: an Editor Utility Widget (/FluidFluxPanel/EUW_FluidFluxPanel) whose Blueprint is just an empty
box named FFP_Root. Everything inside is built here, at runtime, in the live panel instance:
    top row      domain picker + Refresh / Start / Stop / Reset / Select / Settings, then the message line
    scroll box   sources table (sources.py), initial state + static mesh (states.py), Water Look Studio (studio.py), water look (water_look.py),
                 foam (foam.py), rain (rain.py: splashes.py + any kind an add-on adds); from static mesh on, each is a drop-down
A watcher started by init_unreal.py builds any open panel that isn't built yet (also a tab the editor restores from its
layout), and a Slate tick polls the widgets (Python can't bind spin box value events).
"""
import builtins
import os
import time
import traceback

import unreal

from . import bake, checks, config, events, flux, foam, particles, rain, sources, states, studio, water_look
from .widgets import UI, slot_fill, tip, widget_tree, scolor

ROOT = 'FFP_Root'
OK = unreal.LinearColor(1.0, 1.0, 1.0, 1.0)
WARN = unreal.LinearColor(1.0, 0.45, 0.2, 1.0)
POLL = 0.1   # s between widget polls

T = {
    'picker': 'Which FluidFlux domain the buttons act on. "All domains" = every domain for Start/Stop/Reset/Select; the '
              'initial state and static mesh actions need ONE domain, so pick it by name when the level has several.',
    'refresh': 'Rebuild the whole panel: re-list the domains, sources and water surfaces of the current level (use after '
               'adding, deleting or renaming actors). Switching levels rebuilds it automatically.',
    'start': 'Start the editor simulation of the picked domain(s) (runs until Stop). The editor sim pauses while Unreal '
             'is not the front window, and only runs while viewport Realtime is on (Ctrl+R); the panel warns if '
             'it is off. Once the water runs, rain, floating trash and plants on it are reconnected to it, which restarts '
             'their particles.',
    'stop': 'Stop the editor simulation of the picked domain(s); the water stays as it is.',
    'reset': 'Restart the picked domain(s) from their Initial State (or dry if none) and recapture the ground. Reset only '
             'works while the simulation is running: Start, then Reset.',
    'select': 'Select the picked domain actor(s) in the level, so their settings show in Details.',
    'settings': 'Open this project\'s panel settings, Config/FluidFluxPanel.json (created with the defaults the first '
                'time): where states, baked meshes and source sets are saved, which colour presets the pickers list, '
                'and optional project tools. Click Refresh after saving it.',
    'msg': 'Result of the last action (details also go to the Output Log).',
}


class Ctx:
    """What the sections need from the panel."""

    def __init__(self, panel):
        self.panel = panel
        self.ui = UI(panel)
        self.cbs = []
        self.drops = {}   # drop-down key -> function that opens it (open_drop)
        self.msg = None
        self.picker = None

    def say(self, t, warn=False):
        try:
            self.msg.set_text(('⚠ ' if warn else '') + str(t))
            self.msg.set_color_and_opacity(scolor(WARN if warn else OK))
        except Exception:
            pass
        (unreal.log_warning if warn else unreal.log)('[FluidFluxPanel] ' + str(t))

    def warn(self, t):
        """A problem the user should fix: shown in orange-red with a warning sign."""
        self.say(t, warn=True)

    def choice(self):
        try:
            return str(self.picker.get_selected_option())
        except Exception:
            return None

    def bind(self, button, fn):
        """Bind a button to fn through a per-button UObject (events.py): add_callable's helper object gets garbage-
        collected and the button goes dead. The click objects are kept in self.cbs."""
        def f():
            try:
                fn()
            except checks.Problem as e:
                self.warn(str(e))
            except Exception as e:
                self.warn('Something went wrong: %s (details in the Output Log)' % e)
                unreal.log_error('[FluidFluxPanel] ' + traceback.format_exc())
        self.cbs.append(events.bind(button, f))

    def drop(self, parent, key, title, tip_, indent=0):
        """A drop-down, closed until its heading is clicked: returns (its heading row, its body). Remembers open/closed
        until Unreal restarts."""
        ui = self.ui
        opened = flux.state().setdefault('open', {})
        box = ui.new(unreal.VerticalBox)
        parent.add_child(box).set_padding(unreal.Margin(indent, 1, 0, 1))
        head = ui.row(box)
        btn = ui.add(head, ui.button('', tip_))
        label = btn.get_child_at(0)
        body = ui.new(unreal.VerticalBox)
        box.add_child(body).set_padding(unreal.Margin(14, 1, 0, 3))

        def show():
            o = bool(opened.get(key))
            label.set_text((u'▼  ' if o else u'►  ') + title)
            body.set_visibility(unreal.SlateVisibility.SELF_HIT_TEST_INVISIBLE if o else unreal.SlateVisibility.COLLAPSED)

        def flip():
            opened[key] = not opened.get(key)
            show()
        self.bind(btn, flip)

        def open_():
            opened[key] = True
            show()
        self.drops[key] = open_
        show()
        return head, body

    def open_drop(self, key):
        """Open the drop-down (or section) with this key; False if there is none."""
        f = self.drops.get(key)
        if f:
            f()
        return bool(f)

    def section(self, parent, key, title, tip_):
        """A whole panel section as a drop-down, with a hairline above: returns (its heading row, its body)."""
        sec = self.ui.new(unreal.VerticalBox)
        parent.add_child(sec).set_padding(unreal.Margin(2, 8, 2, 2))
        self.ui.hairline(sec)
        return self.drop(sec, key, title, tip_)

    def check(self, row, label, tip_):
        """A labelled checkbox, e.g. the on/off switch on a drop-down's heading."""
        ui = self.ui
        cb = ui.new(unreal.CheckBox); tip(cb, tip_)
        ui.add(row, ui.text('   ', tip_)); ui.add(row, cb); ui.add(row, ui.text(' ' + label, tip_))
        return cb

    def select(self, path):
        a = unreal.find_object(None, path)
        if flux.valid(a):
            unreal.get_editor_subsystem(unreal.EditorActorSubsystem).set_selected_level_actors([a])
            self.say('selected ' + a.get_actor_label())

    def refresh(self):
        schedule(self.panel)

    def browse(self, folder):
        """Show a content folder in the Content Browser (created first if it doesn't exist yet)."""
        eal = unreal.EditorAssetLibrary
        if not eal.does_directory_exist(folder):
            eal.make_directory(folder)
        try:
            unreal.EditorUtilityLibrary.sync_browser_to_folders([folder])
        except Exception:
            eal.sync_browser_to_objects([folder])
        self.say('Content Browser: ' + folder)

    def explore(self, path):
        """Open a folder on disk in Explorer (created first if needed)."""
        os.makedirs(path, exist_ok=True)
        os.startfile(path)
        self.say('Opened ' + path)


# ------------------------------------------------------------------ build
def find_root(panel):
    wt = widget_tree(panel)
    if not wt:
        return None
    for n in (ROOT, 'VerticalBox_37'):
        o = unreal.find_object(None, wt.get_path_name() + '.' + n)
        if o:
            return o
    return None


def build(panel):
    st = flux.state()
    root = find_root(panel)
    if not root:
        if st.get('no_root') != panel.get_path_name():   # the watcher retries every 2 s: log once
            st['no_root'] = panel.get_path_name()
            flux.log('build: %s not found in the panel widget' % ROOT)
        return False
    for i in range(root.get_children_count() - 1, -1, -1):
        root.remove_child(root.get_child_at(i))
    events.clear()   # the old widgets' click handlers (one panel at a time)
    ctx = Ctx(panel); ui = ctx.ui

    top = ui.row(root, 2.0)
    ui.add(top, ui.text('Domain ', T['picker']))
    ctx.picker = ui.box(top, 190, ui.combo([flux.ALL] + [d.get_actor_label() for d in flux.domains()], T['picker']))
    keep = st.get('pick')
    labels = [flux.ALL] + [d.get_actor_label() for d in flux.domains()]
    if keep not in labels:   # renamed since the last build: follow the actor
        old_path = st.get('picker_paths', {}).get(keep)
        keep = next((d.get_actor_label() for d in flux.domains() if d.get_path_name() == old_path), flux.ALL)
    ctx.picker.set_selected_option(keep or flux.ALL)
    buttons = {}
    for key, label in (('refresh', 'Refresh'), ('start', 'Start'), ('stop', 'Stop'), ('reset', 'Reset'),
                       ('select', 'Select'), ('settings', 'Settings')):
        buttons[key] = ui.add(top, ui.button(label, T[key]))
    ctx.msg = ui.text('', T['msg']); ui.add(root, ctx.msg, 2.0)

    def sim(fn, verb):
        checks.not_playing(verb.lower())
        doms = checks.domains(ctx.choice())
        names = ', '.join(d.get_actor_label() for d in doms)
        if fn in ('StartSimulation', 'ResetSimulation'):
            baked = [d for d in doms if bake.surface_of(d) and bake.live_settings(bake.surface_of(d)) is not None]
            if baked and not checks.confirm(ctx, 'baked:' + fn, '%s\'s surface shows a baked mesh (Use on surface). '
                                            'Running the domain drives that surface with live water while it still uses '
                                            'the baked mesh: click Back to live first.'
                                            % ', '.join(d.get_actor_label() for d in baked)):
                return
        run = [checks.running(d) for d in doms]
        if fn == 'ResetSimulation' and not any(run):
            # FluidFlux ignores Reset on a stopped domain
            if not checks.confirm(ctx, 'reset', 'Reset only works while the simulation is RUNNING, and %s is not '
                                  'running (its sim time is not advancing). Click Start first, keep Unreal in front, '
                                  'then Reset.' % names):
                return
        for d in doms:
            if fn == 'StartSimulation':
                flux.refresh_sources(d)   # rebuild source materials first: a stale source can stay dry
            flux.sim_call(d, fn)
        msg = '%s: %s' % (verb.capitalize(), names)
        if fn == 'StopSimulation' and all(r is False for r in run):
            msg += ' (it was not running anyway)'
        if fn == 'StartSimulation':
            msg += '. Keep Unreal in front: the editor simulation pauses while another window is active.'
        ctx.say(msg)
        if fn == 'StartSimulation':
            checks.probe_start(doms[0])   # tick() warns a second later if viewport Realtime is off
            particles.request(doms)       # tick() reconnects rain, trash and plants once the water runs
        elif fn == 'StopSimulation':
            particles.cancel(doms)

    def select_domains():
        doms = checks.domains(ctx.choice())
        unreal.get_editor_subsystem(unreal.EditorActorSubsystem).set_selected_level_actors(doms)
        ctx.say('Selected %d domain(s): %s' % (len(doms), ', '.join(d.get_actor_label() for d in doms)))

    def settings():
        p = config.ensure_file()
        try:
            os.startfile(p)
        except Exception:
            pass
        ctx.say('settings: %s (click Refresh after saving it)' % p)

    ctx.bind(buttons['refresh'], ctx.refresh)
    ctx.bind(buttons['start'], lambda: sim('StartSimulation', 'started'))
    ctx.bind(buttons['stop'], lambda: sim('StopSimulation', 'stopped'))
    ctx.bind(buttons['reset'], lambda: sim('ResetSimulation', 'reset'))
    ctx.bind(buttons['select'], select_domains)
    ctx.bind(buttons['settings'], settings)

    scroll = ui.new(unreal.ScrollBox)   # vertical only: a horizontal one would stop the number columns stretching
    try:
        scroll.set_always_show_scrollbar(True)
    except Exception:
        pass
    slot_fill(root.add_child(scroll))
    body = ui.new(unreal.VerticalBox)
    scroll.add_child(body)

    secs, failed = [], []
    for cls in (sources.Section, states.Section, studio.Section, water_look.Section, foam.Section, rain.Section):
        try:
            s = cls(ctx)
            s.build(body)
            secs.append(s)
        except Exception as e:
            failed.append(cls.__module__.split('.')[-1])
            ctx.say('%s section failed: %s' % (failed[-1], e))
            unreal.log_error('[FluidFluxPanel] ' + traceback.format_exc())
    st['picker_labels'] = [flux.ALL] + [d.get_actor_label() for d in flux.domains()]
    st['picker_paths'] = {d.get_actor_label(): d.get_path_name() for d in flux.domains()}
    st.update({'panel': panel, 'ctx': ctx, 'secs': secs, 'world': flux.world().get_path_name(), 't_poll': 0.0})
    n = len(secs[0].rows) if secs and isinstance(secs[0], sources.Section) else 0
    note = next((getattr(x, 'pinned_note', None) for x in secs if getattr(x, 'pinned_note', None)), None)
    if note:
        ctx.warn(note)
    elif not failed:
        ctx.say('%d sources, %d domain(s) in %s' % (n, len(flux.domains()), flux.level_name()))
    return True


# ------------------------------------------------------------------ tick
def sync_picker(ctx):
    """Keep the Domain list in step with the level: renamed, added or deleted domains. A renamed domain stays
    picked (matched by its actor, not its label)."""
    st = flux.state()
    doms = flux.domains()
    labels = [flux.ALL] + [d.get_actor_label() for d in doms]
    if labels == st.get('picker_labels'):
        return
    by_path = {d.get_path_name(): d.get_actor_label() for d in doms}
    cur = ctx.choice()
    cur_path = st.get('picker_paths', {}).get(cur)
    ctx.picker.clear_options()
    for l in labels:
        ctx.picker.add_option(l)
    if cur in labels:
        new = cur
    elif cur_path in by_path:
        new = by_path[cur_path]
        ctx.say('Domain "%s" was renamed to "%s"; still picked.' % (cur, new))
    else:
        new = flux.ALL
        if cur and cur != flux.ALL and st.get('picker_labels'):
            ctx.warn('Domain "%s" is gone from the level; the Domain list is back on "All domains".' % cur)
    ctx.picker.set_selected_option(new)
    st['picker_labels'] = labels
    st['picker_paths'] = {d.get_actor_label(): d.get_path_name() for d in doms}


def tick(dt):
    st = flux.state()
    now = time.time()
    if now - st.get('t_poll', 0) < POLL:
        return
    st['t_poll'] = now
    if flux.world() is None:
        return   # between two levels: leave the panel and the picked domain alone until the next one is open
    try:
        panel = st.get('panel')
        if not flux.valid(panel):
            stop(); return
        ctx = st['ctx']
        st['pick'] = ctx.choice()
        if now - st.get('t_clock', 0) >= 0.5:   # sim clocks: a domain whose clock advances is running
            st['t_clock'] = now
            sync_picker(ctx)
            clocks = st.setdefault('simclock', {})
            for d in flux.domains():
                t = checks.sim_time(d)
                prev = clocks.get(d.get_path_name())
                if prev is None:
                    clocks[d.get_path_name()] = (t, 0.0)
                elif t != prev[0]:
                    clocks[d.get_path_name()] = (t, now)
        if flux.world().get_path_name() != st.get('world'):
            schedule(panel); return
        if checks.probe_poll(now):
            ctx.warn(checks.REALTIME_OFF)
        particles.poll(ctx)
        for s in st.get('secs', []):
            try:
                if s.tick(now):
                    return   # the section asked for a rebuild
            except Exception as e:
                flux.log('%s tick: %s' % (s.__class__.__module__.split('.')[-1], e))
    except Exception as e:
        flux.log('tick error: %s' % e)


def stop():
    st = flux.state()
    if st.get('h'):
        try:
            unreal.unregister_slate_post_tick_callback(st['h'])
        except Exception:
            pass
    st['h'] = None


def schedule(panel):
    """Build (or rebuild) the panel on the next Slate tick: never inside the panel's Construct or a button callback,
    whose widgets the rebuild removes."""
    st = flux.state()
    stop()
    st['pending'] = panel
    if st.get('h0'):
        return

    def first(dt):
        if flux.world() is None:
            return   # between two levels: build on a later tick
        unreal.unregister_slate_post_tick_callback(st['h0'])
        st['h0'] = None
        p = st.pop('pending', None)
        try:
            if p is not None and flux.valid(p) and build(p):
                st['h'] = unreal.register_slate_post_tick_callback(tick)
        except Exception:
            unreal.log_error('[FluidFluxPanel] build failed\n' + traceback.format_exc())
    st['h0'] = unreal.register_slate_post_tick_callback(first)


# ------------------------------------------------------------------ open / watch
def instances():
    try:
        if not unreal.EditorAssetLibrary.does_asset_exist(config.PANEL):   # load_class would log a warning every time
            return []
        cls = unreal.load_class(None, config.PANEL_CLASS)
    except Exception:
        return []
    if not cls:
        return []
    return [w for w in unreal.ObjectIterator(cls) if not w.get_name().startswith('Default__')]


def live_panel():
    try:
        w = unreal.get_editor_subsystem(unreal.EditorUtilitySubsystem).find_utility_widget_from_blueprint(
            unreal.load_asset(config.PANEL))
        if w:
            return w
    except Exception:
        pass
    ws = instances()
    return ws[-1] if ws else None


def open_panel():
    unreal.get_editor_subsystem(unreal.EditorUtilitySubsystem).spawn_and_register_tab(unreal.load_asset(config.PANEL))
    p = live_panel()
    if p:
        schedule(p)


def _playing():
    try:
        return unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).is_in_play_in_editor()
    except Exception:
        return False


def watch():
    """Every 2 s: build an open panel that isn't built (a tab restored from the editor layout, or a panel opened from
    the Content Browser). Started once by init_unreal.py."""
    st = flux.state()
    if st.get('watch'):
        return
    since = [0.0]

    def wtick(dt):
        since[0] += dt
        if since[0] < 2.0:
            return
        since[0] = 0.0
        if _playing() or st.get('h0') or flux.world() is None:
            return
        try:
            ws = instances()
            if not ws:
                return
            cur = st.get('panel')
            if flux.valid(cur) and cur in ws and st.get('h'):
                return
            schedule(ws[-1])
        except Exception:
            pass   # the editor isn't ready yet; next round
    st['watch'] = unreal.register_slate_post_tick_callback(wtick)


def register_menu():
    menus = unreal.ToolMenus.get()
    tools = menus.find_menu('LevelEditor.MainMenu.Tools')
    if tools is None:
        return
    entry = unreal.ToolMenuEntry(name='FluidFluxPanelOpen', type=unreal.MultiBlockType.MENU_ENTRY)
    entry.set_label(unreal.Text('FluidFlux Panel'))
    entry.set_tool_tip(unreal.Text('Open the FluidFlux Panel: domains, live sources table, initial states, static water '
                                   'meshes and water colour presets'))
    entry.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, '',
                             'import fluidfluxpanel; fluidfluxpanel.open()')
    tools.add_menu_entry('FluidFluxPanel', entry)
    menus.refresh_all_widgets()
