"""FluidFlux helpers shared by the panel sections: level actors, sources, domains, ground height, panel state."""
import builtins
import time

import unreal

from . import config

MODES = ['Add', 'Set', 'Adjust']      # BE_FluxMode order
SHAPES = ['Fill', 'Circle', 'Rect']   # BE_FluxShape order
ALL = 'All domains'


def log(m):
    unreal.log_warning('[FluidFluxPanel] ' + str(m))


def state():
    """Panel state that survives module reloads (one live panel at a time)."""
    if not hasattr(builtins, '_fluidfluxpanel'):
        builtins._fluidfluxpanel = {}
    return builtins._fluidfluxpanel


def valid(o):
    try:
        return o is not None and unreal.SystemLibrary.is_valid(o)
    except Exception:
        return False


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def level_name():
    w = world()
    return w.get_name() if w else 'NoLevel'


def uname(prefix):
    """Unique object name. NEVER give a runtime widget a fixed name: new_object with the name of an existing object of
    another class is a FATAL editor error."""
    uname.n = getattr(uname, 'n', 0) + 1
    return '%s_%d_%d' % (prefix, int(time.time() * 1000 % 1e9), uname.n)


# ------------------------------------------------------------------ actors
def actors():
    """Every actor in the level; [] while no level is open. get_all_level_actors() is a FATAL editor error without a
    world, and Slate (so the panel's tick) keeps running in the gap while a level is being switched (crash 2026-12-09)."""
    if world() is None:
        return []
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()


def tags(a):
    return [str(t) for t in a.tags]


_src_class = {}


def src_class():
    """The FluidFlux source component class (None if FluidFlux isn't in the project)."""
    p = config.ff('Simulation/Modifiers/Components/BP_FluxModifierSourceComponent.BP_FluxModifierSourceComponent_C')
    if p not in _src_class:
        try:
            _src_class[p] = unreal.load_class(None, p)
        except Exception:
            _src_class[p] = None
    return _src_class[p]


def source_comp(a):
    cls = src_class()
    return a.get_component_by_class(cls) if cls else None


def sources():
    """[(actor, source component)] in level order."""
    cls = src_class()
    if not cls:
        return []
    out = []
    for a in actors():
        c = a.get_component_by_class(cls)
        if c:
            out.append((a, c))
    return out


def is_domain(a):
    return 'SimulationDomain' in a.get_class().get_name()


def domains():
    return [a for a in actors() if is_domain(a)]


def picked_domains(choice):
    """Domains for Start/Stop/Reset/Select: every domain for 'All domains', else the one with that label."""
    doms = domains()
    if choice and choice != ALL:
        doms = [d for d in doms if d.get_actor_label() == choice]
    return doms


def one_domain(choice):
    """(domain, why-not) for actions that need exactly one domain."""
    doms = domains()
    if not doms:
        return None, 'no FluidFlux domain in this level'
    if not choice or choice == ALL:
        if len(doms) == 1:
            return doms[0], ''
        return None, 'pick ONE domain in the domain list at the top (not "All domains")'
    for d in doms:
        if d.get_actor_label() == choice:
            return d, ''
    return None, 'domain "%s" not found - click Refresh' % choice


def src_point(a):
    """World position of the source FOOTPRINT (the source component), not the actor: a component can carry a relative
    offset that the actor scale multiplies, putting the footprint metres away from the actor pivot."""
    c = source_comp(a)
    return c.get_world_location() if c else a.get_actor_location()


def src_dz(a):
    """Footprint Z minus actor Z (0 unless the component has a relative Z offset)."""
    return src_point(a).z - a.get_actor_location().z


def in_domain(a, dom):
    if not dom:
        return True
    origin, ext = dom.get_actor_bounds(False)
    p = src_point(a)
    return abs(p.x - origin.x) <= ext.x and abs(p.y - origin.y) <= ext.y


def ground_z(a):
    """Height of the VISIBLE landscape under the source footprint (None if there is none). The trace ignores everything
    but visible landscapes: big collision shells made it start inside them and return its own start point."""
    p = src_point(a)
    ignore = [x for x in actors() if 'Landscape' not in x.get_class().get_name() or x.is_hidden_ed()]
    hit = unreal.SystemLibrary.line_trace_single(
        world(), unreal.Vector(p.x, p.y, p.z + 3000), unreal.Vector(p.x, p.y, p.z - 6000),
        getattr(unreal.TraceTypeQuery, 'ECC_VISIBILITY', None) or unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
        False, ignore, unreal.DrawDebugTrace.NONE, True)
    if not hit:
        return None
    t = hit.to_tuple()
    if not t[0] or t[1]:   # no blocking hit, or started inside something
        return None
    return t[5].z          # impact point


def sim_call(dom, fn):
    """Call one of the domain's editor functions: StartSimulation / StopSimulation / ResetSimulation."""
    dom.call_method(fn)


# ------------------------------------------------------------------ what the look sections edit
def is_surface(a):
    n = a.get_class().get_name()
    return 'FluxSurface' in n and 'MeshGenerator' not in n


def over_mi(surf):
    """A surface's over-material, if it is a material instance asset (the panel only edits those)."""
    try:
        m = surf.get_editor_property('surfaceOverMaterial')
    except Exception:
        return None
    return m if isinstance(m, unreal.MaterialInstanceConstant) else None


def static_mi(a):
    """The material of a baked water mesh actor made by Save static mesh (MI_<name>, a child of the static water
    material), or None for any other actor."""
    if not isinstance(a, unreal.StaticMeshActor):
        return None
    try:
        m = a.static_mesh_component.get_material(0)
    except Exception:
        return None
    if not isinstance(m, unreal.MaterialInstanceConstant):
        return None
    p = m.get_editor_property('parent')
    return m if p and p.get_path_name().split('.')[0] == config.value('static_material') else None


def baked_actors():
    return [a for a in actors() if static_mi(a)]


def surface_domain(surf):
    for d in domains():
        try:
            if d.get_editor_property('surfaceActorReference') == surf:
                return d
        except Exception:
            pass
    return None


def target(choice):
    """What the Foam section edits: the first selected baked water mesh or water surface, else the picked domain's
    surface. {'kind': 'mesh' | 'surface' | 'domain' | None, 'actor', 'dom', 'surf', 'mi'}."""
    if world() is not None:
        for a in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_selected_level_actors():
            mi = static_mi(a)
            if mi:
                return {'kind': 'mesh', 'actor': a, 'dom': None, 'surf': None, 'mi': mi}
            if is_surface(a):
                return {'kind': 'surface', 'actor': a, 'dom': surface_domain(a), 'surf': a, 'mi': over_mi(a)}
    d, _ = one_domain(choice)
    surf = None
    if d:
        try:
            surf = d.get_editor_property('surfaceActorReference')
        except Exception:
            surf = None
    return {'kind': 'domain' if d else None, 'actor': surf, 'dom': d, 'surf': surf, 'mi': over_mi(surf) if surf else None}


def refresh_sources(dom):
    """Rebuild each source modifier's material from its current settings (BP UpdateMaterial) before Start.
    A source can stay dry with correct settings until it is moved (seen 2026-12-12);
    moving it rebuilds the modifier, and this does the material part of that. Under a millisecond for a few
    sources. Returns the number refreshed."""
    n = 0
    for a, c in sources():
        if not in_domain(a, dom):
            continue
        try:
            c.call_method('UpdateMaterial')
            n += 1
        except Exception:
            pass
    return n


def cell_size(dom):
    """Simulation cell size in cm (Area World Size / Area Resolution, X axis)."""
    try:
        return float(dom.get_editor_property('areaWorldSize').x) / max(1, int(dom.get_editor_property('areaResolution').x))
    except Exception:
        return None


def footprint(c):
    """Approximate source footprint (width, length) in cm: the modifier component's world scale, 1 cm per unit.
    Inferred 2026-12-12 from which source positions made water on a 22.5 cm grid (a scale-1 actor is ~10 cm)."""
    try:
        s = c.get_world_scale()
    except Exception:
        try:
            s = c.get_editor_property('relative_scale3d') * c.get_owner().get_actor_scale3d()
        except Exception:
            return None
    return abs(s.x), abs(s.y)
