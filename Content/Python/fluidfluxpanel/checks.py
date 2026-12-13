"""Checks the panel's buttons run before acting, so a problem gets a plain message instead of nothing happening.

    raise Problem('...')   stops the action; the message line shows it as a warning
    confirm(ctx, key, msg) a soft problem: the first click shows msg ("click again to go ahead"), a second click on the
                           same button within CONFIRM_S seconds goes ahead
"""
import time

import unreal

from . import config, flux

CONFIRM_S = 8.0


class Problem(Exception):
    """A reason the action can't run; shown to the user as a warning."""


def domain_names():
    return ', '.join('"%s"' % d.get_actor_label() for d in flux.domains()) or 'none'


# ------------------------------------------------------------------ editor / install
def not_playing(what='this'):
    try:
        playing = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).is_in_play_in_editor()
    except Exception:
        playing = False
    if playing:
        raise Problem('Stop Play (PIE) first: %s needs the editor world (assets can\'t be saved and the editor '
                      'simulation is paused while playing).' % what)


def fluidflux():
    if not flux.src_class():
        raise Problem('FluidFlux was not found at %s. Install FluidFlux 3.x in the project, or set fluidflux_root in '
                      'Settings to where it is.' % config.value('fluidflux_root'))


def content_folder(path, key):
    if not str(path).startswith('/Game/') and not str(path).startswith('/'):
        raise Problem('Settings %s = "%s" is not a content path (it must start with /Game/).' % (key, path))


# ------------------------------------------------------------------ domains
def domains(choice):
    """Domains for Start/Stop/Reset/Select."""
    doms = flux.domains()
    if not doms:
        raise Problem('There is no FluidFlux simulation domain in this level. Place a BP_FluxSimulationDomain, then '
                      'click Refresh.')
    picked = flux.picked_domains(choice)
    if not picked:
        raise Problem('The picked domain "%s" is not in this level any more (renamed or deleted?). Click Refresh and '
                      'pick again. Domains here: %s.' % (choice, domain_names()))
    return picked


def one_domain(choice):
    """The ONE domain the state / mesh actions work on."""
    doms = flux.domains()
    if not doms:
        raise Problem('There is no FluidFlux simulation domain in this level. Place a BP_FluxSimulationDomain, then '
                      'click Refresh.')
    if not choice or choice == flux.ALL:
        if len(doms) == 1:
            return doms[0]
        raise Problem('Pick ONE domain in the Domain list at the top: this level has %d (%s), and "All domains" '
                      'can\'t be used here.' % (len(doms), domain_names()))
    for d in doms:
        if d.get_actor_label() == choice:
            return d
    raise Problem('Domain "%s" is not in this level any more (renamed or deleted?). Click Refresh and pick again. '
                  'Domains here: %s.' % (choice, domain_names()))


def resolution(dom):
    r = dom.get_editor_property('areaResolution')
    return int(r.x), int(r.y)


def exportable(dom):
    x, y = resolution(dom)
    if x != y or x <= 0 or (x & (x - 1)):
        raise Problem('%s is %d x %d cells. Water can only be exported from a SQUARE domain with a power-of-two size '
                      '(512, 1024, 2048): change its Area Resolution in Details.' % (dom.get_actor_label(), x, y))


def sim_time(dom):
    try:
        return float(dom.get_editor_property('currentStateTime'))
    except Exception:
        return None


def running(dom):
    """True if the domain's sim clock advanced in the last ~1.5 s (the panel's tick watches it), None if unknown."""
    seen = flux.state().get('simclock', {}).get(dom.get_path_name())
    if not seen:
        return None
    return time.time() - seen[1] < 1.5


# ------------------------------------------------------------------ viewport Realtime
# FluidFlux steps the editor simulation with level timers, and Unreal only runs those while a level viewport has Realtime
# on. Python can set Realtime but not read it, so Start puts a timer on the domain and the panel's tick looks at it a
# moment later: no time elapsed = level time is stopped. ForceNetUpdate is just a harmless no-argument function to name;
# the timer is removed long before it would fire.
PROBE_FN = 'ForceNetUpdate'
PROBE_WAIT = 1.0    # s
PROBE_POLLS = 5     # panel polls, so one long hitch right after Start isn't taken for stopped time
REALTIME_OFF = ('Started, but the simulation is not running: viewport Realtime is OFF, so level time is stopped. Click in the '
                'viewport and press Ctrl+R (or tick Realtime in its options menu).')


def probe_start(dom):
    """Start checking whether level time runs (called by the Start button)."""
    unreal.SystemLibrary.set_timer(dom, PROBE_FN, 1.0e6, False)
    flux.state()['probe'] = {'dom': dom, 't': time.time(), 'polls': 0}


def probe_poll(now):
    """Called on every panel poll: True once, when the check started by probe_start finds level time stopped."""
    st = flux.state()
    p = st.get('probe')
    if not p:
        return False
    p['polls'] += 1
    if now - p['t'] < PROBE_WAIT or p['polls'] < PROBE_POLLS:
        return False
    st['probe'] = None
    if not flux.valid(p['dom']):
        return False
    elapsed = unreal.SystemLibrary.get_timer_elapsed_time(p['dom'], PROBE_FN)
    unreal.SystemLibrary.clear_timer(p['dom'], PROBE_FN)
    return elapsed == 0.0   # -1 = the timer is gone (level reloaded): unknown, so no warning


# ------------------------------------------------------------------ names / assets
def name(text, what):
    """Asset-safe name from a text box; Problem if empty."""
    import re
    raw = str(text or '').strip()
    clean = re.sub(r'[^A-Za-z0-9_]', '_', raw).strip('_')
    if not clean:
        raise Problem('Type a name for the %s first (letters, digits and _).' % what)
    return clean


def asset_exists(path):
    return unreal.EditorAssetLibrary.does_asset_exist(path)


def state_resolution(st):
    try:
        r = st.get_editor_property('resolution')
        return int(r.x), int(r.y)
    except Exception:
        return None


def lod_advice(cells, lod):
    """A warning for an LOD that is likely to give 0 triangles, or None."""
    lod = int(round(lod))
    need = {512: 1, 1024: 2, 2048: 4}.get(cells, max(1, cells // 512))
    if lod < need:
        return ('LOD %d is finer than a %d-cell state can build (it needs %d or coarser): FluidFlux will hit its loop '
                'limit and make 0 triangles.' % (lod, cells, need))
    if lod >= 16:
        return 'LOD %d is so coarse that the mesh usually comes out empty (0 triangles); 8 or less is safer.' % lod
    return None


# ------------------------------------------------------------------ soft problems
def confirm(ctx, key, msg):
    """First click: show msg and return False. Same key again within CONFIRM_S: return True."""
    st = flux.state()
    last = st.get('confirm')
    now = time.time()
    if last and last[0] == key and now - last[1] < CONFIRM_S:
        st['confirm'] = None
        return True
    st['confirm'] = (key, now)
    ctx.warn(msg + '  Click the button again within %d s to go ahead anyway.' % CONFIRM_S)
    return False
