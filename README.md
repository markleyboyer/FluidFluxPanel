# FluidFlux Panel

A dockable Unreal Engine editor panel for [Fluid Flux](https://www.fab.com/listings/196c70cd-1283-4249-bf6b-c3019d1cbe11) 3.x by Imaginary Blend. In one tab it gives you:

- **Domains:** pick a simulation domain, then Start / Stop / Reset / Select it.
- **Sources table (live):** every Fluid Flux source in the level, one row each. Edit Type, Shape, Volume, Intensity, Height above the landscape, Edge, Duration and Velocity as you drag. Each row has an on/off switch that remembers the values, a select button and up/down ordering. Five sort modes, and named sets of source values per level.
- **Initial state:** save the domain's current water as its Initial State, switch between saved states, or clear it.
- **Static water mesh:** bake the water (live, or from a saved state) to a static mesh with a preview and triangle count, then place it in the level.
- **Water Look Studio and water look:** the surface's colour, clarity, foam and flow look in plain-language controls, plus each surface's Base and Shore colour presets.
- **Foam:** the domain's foam simulation and foam presets you can save and reuse.
- **Rain:** the look of Fluid Flux rain splashes and rings.

Every control has a tooltip. The panel is plain Python building UMG widgets inside an Editor Utility Widget, so there is nothing to compile.

The user guide is [Docs/USER_GUIDE.md](Docs/USER_GUIDE.md).

## Requirements

- **Unreal Engine 5.8.** The plugin's two small assets are saved in 5.8, so older engines can't open them.
- **Fluid Flux 3.x in the project**, bought separately on Fab. It normally lives in `/Game/FluidFlux`; another folder can be set in the settings. This plugin contains no Fluid Flux files: it drives Fluid Flux's own Blueprints and utilities (the source component, simulation domain, `BPU_ExportSimulationState`, `BP_FluxSurfaceMeshGenerator`, `EUW_FluxSurfaceEditor`, `MI_RiverSurfaceOverStatic`).
- Fluid Flux's own **project settings** (see its documentation): DBuffer decals, Custom Depth, the velocity pass, and the other settings it lists. The simulation only runs in the editor while the viewport's **Realtime** is on (Ctrl+R).
- The engine plugins Python Editor Script Plugin, Editor Scripting Utilities and Geometry Scripting. They are switched on automatically as dependencies.

## Install

1. Close the editor.
2. Put the plugin in your project's `Plugins` folder, so that you have `<YourProject>/Plugins/FluidFluxPanel/FluidFluxPanel.uplugin`. Either:
   - download the zip from the [Releases](../../releases) page and unzip it there, or
   - clone it:
     ```powershell
     git clone https://github.com/markleyboyer/FluidFluxPanel.git <YourProject>\Plugins\FluidFluxPanel
     ```
3. Open the project. The plugin is enabled automatically. If it isn't, use **Edit > Plugins**, search for "FluidFlux Panel", tick it and restart.
4. Open the panel with **Tools > FluidFlux Panel**. Dock the tab wherever you like; the editor reopens it with your layout.

To update, replace the folder (or `git pull`) and restart the editor.

## Settings (per project)

What the panel creates belongs to the project, not the plugin. The **Settings** button opens `<Project>/Config/FluidFluxPanel.json`; the first click creates it with every default. All keys are optional:

| Key | Default | What |
|---|---|---|
| `fluidflux_root` | `/Game/FluidFlux` | Where FluidFlux is installed |
| `states_folder` | `/Game/FluidFluxPanel/States` | Saved initial states, in `<folder>/<Level>/PDA_<name>` |
| `baked_folder` | `/Game/FluidFluxPanel/Baked` | Baked meshes `SM_<name>` and the states exported for them |
| `static_material` | `/Game/FluidFluxPanel/Baked/MI_FluxWaterStatic` | Material for baked meshes; copied from FluidFlux's static river material if it's missing |
| `materials_folder` | `/Game/FluidFluxPanel/Materials` | Foam section's "Make own copy" of a FluidFlux template over-material |
| `outliner_folder` | `FluidFlux` | Outliner folders `<folder>/Bake` (preview generator) and `<folder>/Baked` (meshes) |
| `bake_layer` | `Water_FluidFlux` | Editor layer for the baked meshes (`""` = none) |
| `sets_folder` | `Saved/FluidFluxPanel/Sets` | Source sets and row order on disk, in `<folder>/<Level>/<name>.json` (relative to the project) |
| `preset_folders` | `["/Game"]` | Where to look for colour presets |
| `preset_allowlist` | `[]` | Preset names the pickers show (`[]` = all found) |
| `preset_looks` | `{}` | Linked looks: a Base preset that brings its own over-material and Shore preset (see the user guide) |
| `foam_presets_folder` | `/Game/FluidFluxPanel/FoamPresets` | The project's foam presets (`FFP_FoamPreset` data assets) |
| `sort_tag_groups` | `[]` | `[[tag, group], ...]` for Sort > Tag (`[]` = by first tag) |
| `play_preset`, `own_look_tag` | `""`, `OwnWaterLook` | Optional: if a runtime system applies `play_preset` in Play, the panel tags surfaces that keep their own look |

After editing the file, click **Refresh** in the panel.

## Extending the panel

Another editor plugin can add to the panel without changing it, through `fluidfluxpanel.extensions`. At the moment an add-on can add a **kind of rain** to the Rain section (its own drop-down with an On switch) and a **reload hook**. The add-on depends on this plugin in its `.uplugin` (`"Plugins": [{"Name": "FluidFluxPanel", "Enabled": true}]`) and registers from its own `Content/Python/init_unreal.py`:

```python
import fluidfluxpanel
from fluidfluxpanel import extensions

extensions.add_rain(extensions.RainKind(
    'myrain', MyRainSection,          # class with title, tip, build(parent), tick(now), actors
    owns=lambda a: ...,               # is this actor one of mine?
    switch_off=lambda a: ...,         # extra work when switched off; a returned number is kept on the actor
    switch_on=lambda a, value: ...))  # extra work when switched back on
extensions.add_reloader('myaddon', my_reload)   # run by fluidfluxpanel.reload()
fluidfluxpanel.refresh()
```

`config.FILL_TEX` can also be set to a 16x8 texture for the spin box fill (gray, last 3 px black); the panel uses a flat fill without one.

## Layout of the repo

```
FluidFluxPanel.uplugin
LICENSE
Content/EUW_FluidFluxPanel.uasset     the panel widget (an empty box, FFP_Root; Python builds the rest)
Content/FFP_FoamPreset.uasset         data asset class for foam presets
Content/Python/init_unreal.py         runs at editor start: menu entry + panel watcher
Content/Python/fluidfluxpanel/
    panel.py       top row, build/rebuild, tick, watcher, menu
    extensions.py  hooks for add-on plugins
    checks.py      the checks buttons run first (hard problems stop, soft ones ask for a second click)
    events.py      button click objects (UFUNCTION targets that survive garbage collection)
    sources.py     live sources table, on/off, sort, sets
    states.py      initial state + static water mesh section
    bake.py        state export, mesh preview/save (Fluid Flux utilities)
    studio*.py     Water Look Studio
    water_look.py  colour preset section
    foam.py        foam section (domain foam simulation + surface material foam look)
    rain.py        rain section: drop-downs and on/off switches
    splashes.py    Fluid Flux rain rows (rain actor + splash and ring materials)
    particles.py   reconnects rain, trash and plants to the water after Start
    flux.py        Fluid Flux actor helpers (sources, domains, ground trace)
    widgets.py     UMG widget helpers and styles
    config.py      settings file + defaults
Docs/USER_GUIDE.md
Tests/ffp_smoketest.py                 opens the panel in a project and writes Saved/ffp_smoketest.json
```

## Developer notes

- **Widget names:** never give a runtime widget a fixed name. `new_object` with the name of an existing object of another class is a FATAL editor error, so widgets get engine-made unique names.
- **Button callbacks:** never use `on_clicked.add_callable`. Dynamic delegates hold their target weakly, so the helper object add_callable creates is deleted by the next garbage collection and the button goes dead. Each button instead binds to the UFUNCTION of its own `FluidFluxPanelClick` object (`events.py`), which the panel keeps referenced.
- **Mesh generator:** never wrap the FluidFlux mesh generator build or save in a `ScopedEditorTransaction`, which gives 0 triangles. Read the triangle count about 1 s after building.
- **Source footprints:** a source's footprint is its source *component*'s world location, not the actor's.
- **Value polling:** spin box changes are read by a Slate tick (every 0.1 s), and actor values are re-read every 1 s.
- **Reloading after edits:** `import fluidfluxpanel; fluidfluxpanel.reload()`.
- **Smoke test:** in a project with Fluid Flux and this plugin, start the editor with
  `-ExecCmds="py <path>/Tests/ffp_smoketest.py"` (not `-ExecutePythonScript`, which closes the editor when the script returns). It opens the panel on the current level and writes `Saved/ffp_smoketest.json`.

## License

MIT, see [LICENSE](LICENSE). Fluid Flux is a separate product by Imaginary Blend under its own Fab license; this plugin does not include any of it.
