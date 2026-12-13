"""Water state export + static water mesh bake (FluidFlux's BPU_ExportSimulationState and BP_FluxSurfaceMeshGenerator).

Gotchas (verified 2026-12-01):
- no ScopedEditorTransaction around the mesh generator build or save: inside one it skips its rebuild (0 triangles);
- the triangle count is only right ~1 s after the build (the panel reads it later);
- an export also writes _Ground/_Height/_Velocity textures beside the state asset;
- the static water material only looks right with the values a FluidFlux surface gives it (the state's textures, the
  domain's position and size, the colour presets). On a plain mesh actor nothing sets them (placeholder textures, odd
  colours), so each saved mesh gets its own material instance holding the values the surface would set, plus the foam
  look of the surface's own over-material (2026-12-11).
"""
import re

import unreal

from . import config, flux

GEN_LABEL = 'WaterBakeGenerator'
STATE_TAG = 'FluidFluxPanel.SourceState'   # metadata on baked meshes: the state they were built from
BASE_TAG = 'FluidFluxPanel.BasePreset'     # metadata on a baked mesh's material: the colour presets it shows
SHORE_TAG = 'FluidFluxPanel.ShorePreset'
LIVE_TAG = 'FluxLive'                      # actor tag on a surface showing a baked mesh: its live settings


def clean(name, default=''):
    return re.sub(r'[^A-Za-z0-9_]', '_', str(name or '').strip()).strip('_') or default


def state_class():
    return unreal.load_class(None, config.ff('Simulation/Blueprints/PDA_FluxSimulationState.PDA_FluxSimulationState_C'))


def export_state(dom, path):
    """Export dom's water into the state asset at path (created if missing). Returns the asset."""
    res = dom.get_editor_property('areaResolution')
    if res.x != res.y or res.x <= 0 or (res.x & (res.x - 1)):
        raise RuntimeError('%s is %dx%d cells; export needs a square power of two (512, 1024, 2048)'
                           % (dom.get_actor_label(), res.x, res.y))
    eal = unreal.EditorAssetLibrary
    folder, name = path.rsplit('/', 1)
    st = unreal.load_asset(path) if eal.does_asset_exist(path) else None
    if not st:
        f = unreal.DataAssetFactory()
        f.set_editor_property('data_asset_class', state_class())
        st = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, None, f)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    keep = eas.get_selected_level_actors()
    eas.set_selected_level_actors([dom])   # the export utility works on the selected domain
    util = unreal.new_object(unreal.load_class(
        None, config.ff('Editor/Blueprints/BPU_ExportSimulationState.BPU_ExportSimulationState_C')))
    # height 256, velocity 5, no compression, LOD 0, don't push the state onto the live surface
    util.call_method('FluxExportSimulationState', (st, 256.0, 5.0, False, 0, False))
    eas.set_selected_level_actors(keep)
    eal.save_asset(path, only_if_is_dirty=False)
    return st


def generator(dom=None, create=True):
    for a in flux.actors():
        if a.get_actor_label() == GEN_LABEL:
            return a
    if not create:
        return None
    loc = dom.get_actor_location() if dom else unreal.Vector(0, 0, 0)
    a = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).spawn_actor_from_class(
        unreal.load_class(None, config.ff(
            'Tools/ProceduralMesh/BP_FluxSurfaceMeshGenerator.BP_FluxSurfaceMeshGenerator_C')), loc)
    a.set_actor_label(GEN_LABEL)
    a.set_folder_path(config.value('outliner_folder').rstrip('/') + '/Bake')
    return a


def _enum(obj, prop, idx):
    t = type(obj.get_editor_property(prop))
    if hasattr(t, 'NEW_ENUMERATOR%d' % idx):
        return getattr(t, 'NEW_ENUMERATOR%d' % idx)
    return t.cast(idx)


def build_preview(state_asset, dom, lod, tol):
    """Preview the mesh of state_asset on the generator actor (placed at the domain). Read the triangle count with
    generator_tris() about a second later."""
    g = generator(dom)
    g.modify()
    if dom:
        g.set_actor_location(dom.get_actor_location(), False, False)
    g.set_editor_property('sourceDataAsset', state_asset)
    # remember the state ASSET on the generator: its sourceDataAsset reads back as an object inside the level, whose
    # package is the map, so save_mesh recorded the level as the mesh's state (2026-12-11)
    g.tags = [t for t in g.tags if not str(t).startswith(STATE_TAG + '=')] + \
        [unreal.Name('%s=%s' % (STATE_TAG, state_asset.get_path_name().split('.')[0]))]
    surf = surface_of(dom) if dom else None
    if surf:   # as in FluidFlux's own workflow: the generator's Source Actor is the domain's surface
        try:
            g.set_editor_property('sourceActor', surf)
        except Exception:
            pass
    g.set_editor_property('baseLevelOfDetail', max(1, min(16, int(round(lod)))))
    g.set_editor_property('simplifyTolerance', float(tol))
    g.set_editor_property('previewMode', _enum(g, 'previewMode', 0))   # PreviewEditor_GeneratorMesh
    g.set_is_temporarily_hidden_in_editor(False)
    try:
        g.mark_for_mesh_rebuild(True, True)   # GeneratedDynamicMeshActor: rebuild now
    except Exception:
        g.mark_for_mesh_rebuild()
    return g


def remove_preview():
    """Delete the preview generator(s). A temporary editor hide is not saved with the level, so a hidden preview came
    back as frozen lumpy water every time the level was reopened (2026-12-02). Preview mesh recreates it when needed.
    Returns how many were removed."""
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    gens = [a for a in flux.actors() if a.get_actor_label() == GEN_LABEL or 'SurfaceMeshGenerator' in a.get_class().get_name()]
    for a in gens:
        eas.destroy_actor(a)
    return len(gens)


def generator_tris():
    g = generator(create=False)
    if not g:
        return '?'
    try:
        return g.get_component_by_class(unreal.DynamicMeshComponent).get_dynamic_mesh().get_triangle_count()
    except Exception:
        return '?'


def static_material():
    eal = unreal.EditorAssetLibrary
    p = config.value('static_material')
    if not eal.does_asset_exist(p):
        eal.duplicate_asset(config.ff('Surface/Templates/River/Materials/MI_RiverSurfaceOverStatic'), p)
        eal.save_asset(p, only_if_is_dirty=False)
    return unreal.load_asset(p)


def _meshes(folder):
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    return {str(a.package_name) for a in reg.get_assets_by_path(folder, False)
            if str(a.asset_class_path.asset_name) == 'StaticMesh'}


SURF_KEYS = ('surfaceMeshMode', 'generatedStaticMesh', 'surfaceOverBakedMaterial', 'simulationState')


def _mid_values(mid):
    out = {'tex': {}, 'vec': {}, 'sca': {}}
    for arr, k in (('texture_parameter_values', 'tex'), ('vector_parameter_values', 'vec'),
                   ('scalar_parameter_values', 'sca')):
        for v in mid.get_editor_property(arr):
            out[k][str(v.get_editor_property('parameter_info').name)] = v.get_editor_property('parameter_value')
    return out


def surface_values(surf, sm, state, mat):
    """The parameter values FluidFlux's surface gives its baked material when it shows sm with state: the surface is put
    in baked mode for a moment, its material read, and every setting put back. None if they couldn't be read."""
    old = {k: surf.get_editor_property(k) for k in SURF_KEYS}
    try:
        surf.set_editor_property('surfaceMeshMode', type(old['surfaceMeshMode']).DOMAIN_GENERATED_MESH)
        surf.set_editor_property('generatedStaticMesh', sm)
        surf.set_editor_property('surfaceOverBakedMaterial', mat)
        surf.set_editor_property('simulationState', state)
        try:
            surf.call_method('RefreshMaterials')
        except Exception:
            pass
        for c in surf.get_components_by_class(unreal.StaticMeshComponent):
            for m in c.get_materials():
                if isinstance(m, unreal.MaterialInstanceDynamic) and m.get_editor_property('parent') == mat:
                    v = _mid_values(m)
                    if v['tex']:
                        return v
        return None
    finally:
        for k in reversed(SURF_KEYS):
            surf.set_editor_property(k, old[k])
        try:
            surf.call_method('RefreshMaterials')
        except Exception:
            pass


def foam_values(mi):
    """The foam look of a surface's over-material: every Foam* scalar, vector and static switch, and WaveDetailFastFoam.
    The static water material is a copy of FluidFlux's template, whose FoamIntensity is 0 (no foam), so a baked mesh
    showed no foam although its water state holds it (2026-12-11)."""
    mel = unreal.MaterialEditingLibrary
    out = {'tex': {}, 'vec': {}, 'sca': {}, 'switch': {}}
    if not isinstance(mi, unreal.MaterialInstance):
        return out
    is_foam = lambda n: 'Foam' in n
    for n in map(str, mel.get_scalar_parameter_names(mi)):
        if is_foam(n):
            out['sca'][n] = mel.get_material_instance_scalar_parameter_value(mi, n)
    for n in map(str, mel.get_vector_parameter_names(mi)):
        if is_foam(n):
            out['vec'][n] = mel.get_material_instance_vector_parameter_value(mi, n)
    for n in map(str, mel.get_static_switch_parameter_names(mi)):
        if is_foam(n):
            out['switch'][n] = bool(mel.get_material_instance_static_switch_parameter_value(mi, n))
    return out


def mesh_material(name, values, base):
    """<baked>/MI_<name>: a child of the static water material holding values (from surface_values). Replaced if it
    exists."""
    eal, mel = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
    folder = config.value('baked_folder')
    path = folder + '/MI_' + name
    mi = unreal.load_asset(path) if eal.does_asset_exist(path) else None
    if mi and not isinstance(mi, unreal.MaterialInstanceConstant):
        raise RuntimeError('%s exists and is not a material instance' % path)
    if not mi:
        mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            'MI_' + name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, base)
    mel.clear_all_material_instance_parameters(mi)
    for n, t in values['tex'].items():
        mel.set_material_instance_texture_parameter_value(mi, n, t)
    for n, c in values['vec'].items():
        mel.set_material_instance_vector_parameter_value(mi, n, c)
    for n, x in values['sca'].items():
        mel.set_material_instance_scalar_parameter_value(mi, n, float(x))
    for n, on in values.get('switch', {}).items():
        mel.set_material_instance_static_switch_parameter_value(mi, n, on)
    mel.update_material_instance(mi)
    eal.save_asset(path, only_if_is_dirty=False)
    return mi


def save_mesh(name, surf=None):
    """Save the previewed mesh as <baked>/SM_<name> and place it as actor Water_<name> (no collision, no shadow). With the
    domain's surface given, the mesh gets its own material MI_<name> that looks like that surface (see mesh_material);
    otherwise the plain static water material. Returns a message."""
    g = generator(create=False)
    if not g:
        return 'no preview in this level: click Preview mesh first'
    baked = config.value('baked_folder')
    eal = unreal.EditorAssetLibrary
    path = baked + '/SM_' + name
    g.set_editor_property('targetStaticMesh', unreal.load_asset(path) if eal.does_asset_exist(path) else None)
    g.set_editor_property('assetName', 'SM_' + name)
    before = _meshes(baked)
    g.call_method('SaveToStaticMeshAsset')
    sm = g.get_editor_property('targetStaticMesh')
    if not sm:
        new = sorted(_meshes(baked) - before)
        sm = unreal.load_asset(new[0]) if new else None
    if not sm:
        return 'no static mesh was written'
    if sm.get_path_name().split('.')[0] != path:
        eal.rename_asset(sm.get_path_name().split('.')[0], path)
        sm = unreal.load_asset(path)
    src = next((str(t).split('=', 1)[1] for t in g.tags if str(t).startswith(STATE_TAG + '=')), None)
    base = mi = static_material()
    note = ''
    state = unreal.load_asset(src) if src and eal.does_asset_exist(src) else None
    if not surf or not state:
        note = '; it has the plain static water material (no %s), so it won\'t look like the river' % (
            'surface on the domain' if not surf else 'water state')
    else:
        vals = surface_values(surf, sm, state, base)
        if vals:
            look = foam_values(surf.get_editor_property('surfaceOverMaterial'))
            for k in look:   # the foam look first, so the values the surface sets win
                vals[k] = dict(look[k], **vals.get(k, {}))
            mi = mesh_material(name, vals, base)
            for tag, prop in ((BASE_TAG, 'baseColorPreset'), (SHORE_TAG, 'shoreColorPreset')):
                p = surf.get_editor_property(prop)
                eal.set_metadata_tag(mi, tag, p.get_name() if p else '(none)')
            eal.save_loaded_asset(mi, False)
        else:
            note = '; could not read the surface\'s water look, so it has the plain static water material'
    sm.set_material(0, mi)
    if src:   # remember which state the mesh came from: "Use on surface" gives that state to the surface
        eal.set_metadata_tag(sm, STATE_TAG, src)
    else:
        eal.remove_metadata_tag(sm, STATE_TAG)
    eal.save_asset(path, only_if_is_dirty=False)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    lab = name if name.startswith('Water') else 'Water_' + name
    for a in flux.actors():
        if a.get_actor_label() == lab:
            eas.destroy_actor(a)
    a = eas.spawn_actor_from_object(sm, g.get_actor_location(), g.get_actor_rotation())
    a.set_actor_label(lab)
    a.set_actor_scale3d(g.get_actor_scale3d())
    a.set_folder_path(config.value('outliner_folder').rstrip('/') + '/Baked')
    a.static_mesh_component.set_cast_shadow(False)
    a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    layer = config.value('bake_layer')
    if layer:
        lss = unreal.get_editor_subsystem(unreal.LayersSubsystem)
        if not lss.is_layer(layer):
            lss.create_layer(layer)
        lss.add_actor_to_layer(a, layer)
    remove_preview()
    return 'saved %s with material %s, placed actor %s (keep it where it is: the water look is fixed to this spot); ' \
           'preview removed%s' % (path, mi.get_name(), lab, note)


# ------------------------------------------------------------------ baked mesh on the FluidFlux surface
# FluidFlux's own static workflow: the surface renders the saved mesh itself (Surface Mesh Mode = Domain_GeneratedMesh,
# Generated Static Mesh, Surface Over Baked Material) with the exported state's textures, so it keeps its colour presets
# and FluidFlux shading without a running simulation.
def surface_of(dom):
    try:
        return dom.get_editor_property('surfaceActorReference')
    except Exception:
        return None


def mesh_state(sm):
    """The state a baked mesh was built from (metadata written by save_mesh), or None."""
    p = unreal.EditorAssetLibrary.get_metadata_tag(sm, STATE_TAG)
    a = unreal.load_asset(p) if p and unreal.EditorAssetLibrary.does_asset_exist(p) else None
    # meshes saved before 2026-12-11 recorded the LEVEL here: only accept a real state
    cls = state_class()
    return a if a and cls and unreal.MathLibrary.class_is_child_of(a.get_class(), cls) else None


def _enum_name(v):
    return str(v).split('.')[-1].split(':')[0].strip('<> ')


def live_settings(surf):
    """The surface's remembered live settings (from its FluxLive tag), or None if it is live."""
    for t in surf.tags:
        s = str(t)
        if s.startswith(LIVE_TAG + '|'):
            return dict(p.split('=', 1) for p in s.split('|')[1:] if '=' in p)
    return None


def surface_status(surf):
    if not surf:
        return 'no surface'
    if live_settings(surf) is not None:
        m = surf.get_editor_property('generatedStaticMesh')
        return 'showing baked mesh %s' % (m.get_name() if m else '?')
    return 'live (%s)' % _enum_name(surf.get_editor_property('surfaceMeshMode')).replace('_', ' ').lower()


def use_on_surface(surf, sm, state, mat):
    with unreal.ScopedEditorTransaction('Use baked water mesh on ' + surf.get_actor_label()):
        surf.modify()
        if live_settings(surf) is None:   # remember the live settings once, so "Back to live" can restore them
            old_mat = surf.get_editor_property('surfaceOverBakedMaterial')
            surf.tags = list(surf.tags) + [unreal.Name('%s|mode=%s|baked=%s' % (
                LIVE_TAG, _enum_name(surf.get_editor_property('surfaceMeshMode')),
                old_mat.get_path_name().split('.')[0] if old_mat else ''))]
        mode_t = type(surf.get_editor_property('surfaceMeshMode'))
        surf.set_editor_property('surfaceMeshMode', mode_t.DOMAIN_GENERATED_MESH)
        surf.set_editor_property('generatedStaticMesh', sm)
        surf.set_editor_property('surfaceOverBakedMaterial', mat)
        surf.set_editor_property('simulationState', state)
    try:
        surf.call_method('RefreshMaterials')
    except Exception:
        pass


def back_to_live(surf, dom):
    live = live_settings(surf)
    with unreal.ScopedEditorTransaction('Live water on ' + surf.get_actor_label()):
        surf.modify()
        mode_t = type(surf.get_editor_property('surfaceMeshMode'))
        name = (live or {}).get('mode') or 'DOMAIN_SURFACE_MESH'
        surf.set_editor_property('surfaceMeshMode', getattr(mode_t, name, mode_t.DOMAIN_SURFACE_MESH))
        surf.set_editor_property('generatedStaticMesh', None)
        old = (live or {}).get('baked')
        surf.set_editor_property('surfaceOverBakedMaterial', unreal.load_asset(old) if old else None)
        # live mode: no Simulation State. The domain feeds the surface its live water itself; a state set here makes the
        # surface draw that state's stored textures, which stay as frozen lumpy water after a Reset (2026-12-02)
        surf.set_editor_property('simulationState', None)
        surf.tags = [t for t in surf.tags if not str(t).startswith(LIVE_TAG + '|')]
    try:
        surf.call_method('RefreshMaterials')
    except Exception:
        pass
