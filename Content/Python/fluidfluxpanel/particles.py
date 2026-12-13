"""FluidFlux particle actors (BP_FluxNiagaraActor and children: rain, floating trash, plants) and their link to the water.

Such an actor copies the water surface's maps into its particle system once, when it is constructed. After a level load
that happens BEFORE the editor simulation has made any water maps, so the particles read a constant plane instead of the
water: rain splashes land metres underground and nothing drifts (found 2026-12-09). Start therefore reconnects the actors
of each started domain's surface once that domain's clock is really running. Reconnecting restarts their particles.
"""
import time

import unreal

from . import checks, config, flux

WAIT = 1.0    # s the domain's clock must have been advancing before its actors are reconnected
STEPS = 3     # ... and how many times it must have been seen to advance


def actor_class():
    try:
        return unreal.load_class(None, config.ff('Environment/Niagara/BP_FluxNiagaraActor.BP_FluxNiagaraActor_C'))
    except Exception:
        return None


def particle_actors():
    cls = actor_class()
    if not cls:
        return []
    return [a for a in flux.actors() if unreal.MathLibrary.class_is_child_of(a.get_class(), cls)]


def niagara(a):
    c = a.get_components_by_class(unreal.NiagaraComponent)
    return c[0] if c else None


def water_of(a):
    """The water surface actor this particle actor uses, or None."""
    try:
        return a.call_method('GetWorldSurface')
    except Exception:
        return None


def reconnect(surf):
    """Give every particle actor on this surface the current water maps. Returns (labels done, labels failed)."""
    done, failed = [], []
    for a in particle_actors():
        if water_of(a) != surf:
            continue
        try:
            a.call_method('InitializeNiagara', (surf,))
            done.append(a.get_actor_label())
        except Exception as e:
            failed.append(a.get_actor_label())
            flux.log('reconnecting %s: %s' % (a.get_actor_label(), e))
    return done, failed


# ------------------------------------------------------------------ after Start
def request(doms):
    """Reconnect these domains' particle actors as soon as their simulation runs (called by the Start button)."""
    w = flux.state().setdefault('reconnect', {})
    for d in doms:
        w[d.get_path_name()] = {'dom': d, 't': checks.sim_time(d), 'steps': 0, 'since': None}


def cancel(doms):
    w = flux.state().get('reconnect', {})
    for d in doms:
        w.pop(d.get_path_name(), None)


def poll(ctx):
    """Called on every panel poll. Waits as long as it takes (Realtime off, Unreal in the background)."""
    w = flux.state().get('reconnect')
    if not w:
        return
    for key, p in list(w.items()):
        if not flux.valid(p['dom']):
            w.pop(key); continue
        t = checks.sim_time(p['dom'])
        if t is None or t == p['t']:
            continue
        p['t'] = t; p['steps'] += 1
        p['since'] = p['since'] or time.time()
        if p['steps'] < STEPS or time.time() - p['since'] < WAIT:
            continue
        w.pop(key)
        try:
            surf = p['dom'].get_editor_property('surfaceActorReference')
        except Exception:
            surf = None
        if not surf:
            continue
        done, failed = reconnect(surf)
        if failed:
            ctx.warn('%s is running, but these particle actors could not be reconnected to its water: %s (details in the '
                     'Output Log).' % (p['dom'].get_actor_label(), ', '.join(failed)))
        elif done:
            ctx.say('%s is running; reconnected to its water: %s.' % (p['dom'].get_actor_label(), ', '.join(done)))
