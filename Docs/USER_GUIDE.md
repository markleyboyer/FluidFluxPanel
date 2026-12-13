# FluidFlux Panel: user guide

Open the panel with **Tools > FluidFlux Panel** and dock the tab. Every control has a tooltip, so hover for details. The message line under the top row shows the result of the last action, and details also go to the Output Log (filter on `FluidFluxPanel`).

## Read this first: FluidFlux behaviour worth knowing

1. **Keep Unreal in front.** The editor simulation pauses while Unreal isn't the active window. The domain's clock (`currentStateTime`) stops, so no water forms while you're in another app.
2. **Changing any source restarts the simulation** from the domain's Initial State. This is FluidFlux behaviour; edits in the table trigger it too. Give the water time to build up again after a change.
3. **Reset only works while the simulation is running:** Start, then Reset (then Stop if you like).
4. **Every mode can put water on dry ground.** Add pours water in every step, but only up to the source's own height, so the source's Height caps the water level. Set and Adjust pull the water inside the footprint to a target level and fill dry ground up to it. (An earlier version of this guide said Adjust leaves dry ground dry; Adjust sources in a test level fill dry ground.)
5. **A source sitting exactly on the visible ground may make no water.** Every mode measures against the simulation's own *captured* ground, which can sit above the visible landscape, for example in a narrow channel narrower than a few sim cells. If a source makes nothing, raise its Height (30–150 cm).
6. **Keep Add volumes small.** Values around 0.3–1 with intensity 0.1 are a good start. Big volumes (e.g. 3 at intensity 1) flood the domain, and the surface spikes.
7. **Source shapes don't rotate.** A Rect footprint follows the actor's scale, not its rotation.
8. **Sequencer can freeze the water.** A Level Sequence that drives the FluidFlux water clock freezes the surface at its current frame while it's open, so close it while you work with the panel.

## Warnings and "click again"

Before acting, every button checks for the usual problems. If something is wrong, the message line turns orange-red with a ⚠ and says what to fix; nothing is changed.

- **Hard problems** stop the action:
  - "All domains" is picked where one domain is needed.
  - The picked domain was renamed or deleted.
  - Play (PIE) is running.
  - FluidFlux is not found.
  - The domain is not square or not a power of two.
  - A name box is empty.
  - There is no preview, or the preview is hidden or has 0 triangles.
  - The state can't be loaded.
- **Soft problems** ask for a second click. Click the same button again within 8 s to go ahead anyway:
  - Saving or previewing water from a domain that hasn't simulated yet (the result would be dry).
  - Overwriting an existing state or mesh.
  - An LOD that will probably give 0 triangles.
  - A state from a domain of a different size.
  - The mesh name changed since the preview.
  - Reset on a domain that isn't running.

**Following the level:**
- The Domain list follows the level: renamed, added or deleted domains appear within a second, and a renamed domain stays picked.
- "Running" means the domain's sim clock is advancing. A started domain counts as not running while Unreal is in the background, because the editor simulation pauses then.

## Top row

| Control | What it does |
|---|---|
| Domain | Which domain the buttons act on. "All domains" = every domain for Start/Stop/Reset/Select. The initial state and static mesh actions need ONE domain, so pick it by name when the level has several. The choice is kept across rebuilds. |
| Refresh | Rebuilds the whole panel: domains, sources and surfaces of the current level. Use it after adding, deleting or renaming actors. Switching levels rebuilds the panel automatically. |
| Start / Stop | Runs or pauses the editor simulation of the picked domain(s). About a second after the water starts running, Start also reconnects the particle actors on it (rain, floating trash, plants), which restarts their particles. |
| Reset | Restarts from the Initial State (or dry) and recaptures the ground. The simulation must be running. |
| Select | Selects the picked domain(s), so their settings show in Details. |
| Settings | Opens `Config/FluidFluxPanel.json` for this project (see the README). Click Refresh after saving it. |

## Sources table (live)

Every FluidFlux source actor in the level gets one row: every actor with FluidFlux's `BP_FluxModifierSourceComponent`, including Blueprints that contain one.

| Column | What it does |
|---|---|
| Order (▲ ▼) | Moves the row up or down. This switches Sort to Custom; the order is saved per level and survives Refresh and reopening the panel. New sources go to the bottom. |
| ◎ | Selects the actor in the level. |
| Copy (C) | Copies the row's values to the panel's clipboard: Type, Shape, Volume, Intensity, Edge, Duration and Velocity, everything but Height. A switched-off source gives its remembered Volume and Intensity. The clipboard lasts until Unreal restarts, across levels too. |
| Paste (P) | Pastes the copied values into this source, everything but Height, so it stays where it is. One undo step. A switched-off source stays off and remembers the pasted Volume and Intensity. Like any source change, it restarts the editor simulation. |
| Focus (F) | Selects the source and moves the viewport camera to it, like pressing F in the viewport. |
| On | Untick to switch the source off without losing its settings. Volume and Intensity are remembered in an actor tag (`FluxOff|v=..|i=..`) and both set to 0; Intensity 0 also silences Set and Adjust sources. The boxes gray out and show the remembered values. Ticking it again restores them exactly. The tag is saved with the level, and saved sets record on/off. Other tools that write volumes directly (a HUD, Blueprints, scripts) can revive an "off" source. |
| Source | The actor label. Hover it for the source's tags, domain, location and scale. Saved sets match rows by this label. |
| Type | Add, Set or Adjust (the FluidFlux mode). |
| Shape | Fill (the whole domain), Circle or Rect (scale 1 = 10 m). |
| Volume, Intens, Edge, Dur, Vel X, Vel Y | The source component's values. |
| Height | Centimetres from the VISIBLE landscape under the footprint centre to the footprint, found by a line trace that only hits visible landscapes. Editing it moves the source to ground + this value. Shows `?` when no landscape is under the source. |

- **Editing:** edits apply as you drag or type, at most 5 writes per second per source. Each write is one undo step (Ctrl+Z).
- **Changes made elsewhere:** changes from the Details panel or other tools show in the table within about a second. A row you are editing is left alone.
- **Sort** (saved per level):
  - **Custom:** your up/down order.
  - **Name:** alphabetical.
  - **Type:** Add, then Set, then Adjust.
  - **Tag:** grouped by tag. The setting `sort_tag_groups` names the groups and their order; without it, rows are grouped by each source's first tag.
  - **Domain:** grouped by the domain each source sits in; sources outside every domain go last.
- **Save set:** writes every source's values, height and on/off state to `<sets_folder>/<level>/<name>.json`. Positions and sizes are not saved.
- **Open folder** (sets bar): opens this level's sets folder in Explorer.
- **Load set:** applies the picked set to the sources with the same labels, as one undo step. The message line lists sources missing from the level or from the set.

## Initial state (picked domain)

The Initial State is the water a domain starts with whenever the simulation restarts: on Reset, Play or level load. Without one, the domain starts dry every time.

**Save a starting state**
1. Pick the domain at the top and set up the sources in the table.
2. Click **Start** and let the water settle. Keep Unreal in front.
3. Type a name next to **Save water as initial state** and click it. The water is exported to `<states_folder>/<level>/PDA_<name>` and becomes the domain's Initial State; "Starts from:" shows it.
4. Click **Reset**: the simulation restarts from that water, and Play starts from it too. **Save the level** to keep the setting.

- **Use** makes the state picked in the list the Initial State; then click Reset.
- **Clear** starts dry again. The asset is kept.
- **Open folder** shows this level's states folder in the Content Browser.
- The domain must be square with a power-of-two size: 512, 1024 or 2048 cells.
- Each export also writes `_Ground`, `_Height` and `_Velocity` textures next to the state asset.

## Static water mesh

A drop-down, closed until you click **Static water mesh**.

A frozen copy of the water surface as an ordinary static mesh. It has no simulation cost and renders anywhere, which suits distant water, a still pond or a film shot.

1. **Source:**
   - **Current water (export now)** first exports the live water to `<baked_folder>/PDA_<name>`.
   - Or pick a saved state: this level's, or one under `Baked/...`.
2. **LOD** is set automatically from the domain size: 2048 → 4, 1024 → 2, 512 → 1. Finer levels on big domains run out of loop iterations and give 0 triangles. **Simplify** is in cm; the default is 0.5.
3. Type a **Name**, then click **Preview mesh**. About a second later the message line shows the triangle count. 0 triangles means the LOD is too fine for this much water, or the state holds no water.
   - Too fine: FluidFlux's mesh builder hit the Blueprint loop limit. The Output Log shows "Infinite loop detected ... BuildPlane". Try a coarser LOD; a state that covers most of a 2048 domain may need 6–8.
   - For the finer levels, raise the limit in `Config/DefaultEngine.ini` under `[/Script/Engine.Engine]`: `MaximumLoopIterationCount=10000000`.
4. **Save static mesh** writes `<baked_folder>/SM_<name>` and gives it its own material `<baked_folder>/MI_<name>`, a copy of the static water material holding what the picked domain's surface would give it: the water state's textures, the domain's position and size, the colour presets as they are now, and the foam look (every Foam setting) of the surface's own material. (The panel puts the surface in baked mode for a moment to read them, then puts every setting back.) It places the mesh as actor `Water_<name>` in the outliner folder `<outliner_folder>/Baked` and on the editor layer `<bake_layer>`, with no collision and no shadow, then removes the preview. An existing mesh, material and actor of the same name are replaced. Without a surface on the domain the mesh gets the plain static water material, which doesn't look like the water (placeholder textures).
5. **Open folder** shows the baked meshes folder in the Content Browser.
6. **Remove preview** deletes the `WaterBakeGenerator` preview (Save static mesh does too). A temporary hide is not saved with the level, so a hidden preview used to come back as frozen water when the level was reopened.

The mesh holds only the surface shape. Ripples and flow come from the water material.

### Two ways to use a baked mesh

**A. Separate mesh actor** (Save static mesh): the `Water_<name>` actor with its own material `MI_<name>`, so it looks like the surface without needing it, a domain or a running simulation. You can keep several. **Keep it where it was placed**: the water textures are fixed to that spot in the world, so a moved copy looks wrong. Colour presets and foam (the foam the water state holds, and the foam look) are frozen at the bake: save the mesh again after changing them.

**B. On the FluidFlux surface** (FluidFlux's own method, as in Imaginary Blend's static mesh tutorial): after Save static mesh, click **Use on surface**. The picked domain's surface then renders `SM_<Name>` itself:
- Surface Mesh Mode becomes Domain Generated Mesh.
- Generated Static Mesh is set to `SM_<Name>`.
- Surface Over Baked Material is set to the static water material.
- The surface's Simulation State becomes the water state the mesh was built from (recorded when the mesh is saved; older meshes fall back to `PDA_<Name>` in the baked folder).

The surface keeps its colour presets and FluidFlux shading with no simulation running. The row's status shows what the surface is showing now.

- **The domain:** Use on surface stops it. When it runs again (Start, Reset, Play) it drives the surface with live water, so the panel warns before Start or Reset. For water that stays static in Play, delete or disable the domain, as the tutorial does.
- **Back to live** restores the surface's earlier mode and baked material, removes the mesh from it and clears its Simulation State; then Start (and Reset).
- **A live surface's Simulation State should be empty (None).** The domain feeds the surface its water directly. If a state is set there, the surface draws that state's stored textures, which stay as frozen, lumpy water after a Reset.
- **Static, lumpy, glassy water that comes back after every Reset** is most likely a source in **Set** or **Adjust** mode: those pin the water level inside the footprint every step, so it never flows. Switch the source to **Add**, or switch it off. The panel warns when it opens with such a source active, and when you change one to Set or Adjust.
- **Lumpy, glassy water that ignores Reset** can also be the `WaterBakeGenerator` preview (click **Remove preview**) or a placed `Water_<name>` mesh.
- The surface's earlier settings are stored in an actor tag (`FluxLive|...`), which is saved with the level.
- **Save the level** to keep either change.

## Water look (colour presets)

A drop-down, closed until you click **Water look**.

Each FluidFlux water surface gets one row:

| Control | What it does |
|---|---|
| ◎ | Selects the surface. |
| Surface | The surface name. Hover it for its domain, presets and over-material. |
| Base preset | The look of open, deep water. Picking another preset rebuilds the surface's materials at once. |
| Shore preset | The look of edges and shallows. `(none)` uses the Base look there. FluidFlux blends it in only with coastline data (over-material switches `UseOcean` / `UseCoastline` / `UseCoastlineData`); with those off, as in the FluidFlux river template, the Shore preset changes nothing, and the Water Look Studio greys out its Shallows column. |
| Edit | Opens that preset's asset editor. Changes reach every surface using the preset within about a second. Save the asset to keep a change. |
| Wet | Opens the surface's wet decal material (Caustics Wet Material): the dark, shiny band the water leaves on banks and props, plus the caustics. Hover it for the main settings and their current values. |
| ⟳ | Rebuilds the surface's materials (RefreshMaterials). |

**Baked water meshes** (made by Save static mesh) get a row too, marked `(baked)`. A baked mesh has no colour presets of its own: its material `MI_<name>` holds the colours as numbers. Its Base and Shore pickers copy a preset's colours into that material, so you pick and edit them the same way as on a surface:

- The pickers start on the presets the mesh was baked with. Meshes baked before this feature show the preset whose colours match, or `(as baked)` when none does.
- **Edit** opens the preset. Edits are copied into the mesh's material within about a second.
- **Save** saves the mesh's material. Its colours are kept only once it is saved.
- Saving the mesh again in Static water mesh copies the surface's look again, over these changes.
- A mesh baked after the panel was opened shows up after **Refresh**.

- **FluidFlux surface editor** opens FluidFlux's own surface editor.
- **Linked looks** (setting `preset_looks`): a Base preset can bring its own over-material and Shore preset, for a look that needs material settings no preset holds (for example an opaque colour, which needs `SurfaceOverlayAlpha` 1 and a matching `FoamColorBase` on the over-material). Picking that Base preset switches the surface to them; picking any preset not listed puts back the surface's own over-material and Shore preset (kept in the actor tag `FFP_LookRestore` meanwhile; a Shore preset you picked by hand is left alone). Save the level to keep either. Example:
  `"preset_looks": {"CP_BrightWater": {"over_material": "/Game/MyProject/Water/MI_RiverSurfaceOver_Bright", "shore": "CP_BrightWater_Shore"}}`
- **Rescan presets** looks through the `preset_folders` again, adds any preset not yet in `preset_allowlist` to the settings file, and rebuilds the pickers. Use it after making or duplicating a preset (name it `CP_...`). FluidFlux's own templates (under `fluidflux_root`) are not added; type their names into the allowlist if you want one. With an empty allowlist every preset already shows, so nothing is written.
- The pickers list the presets in the `preset_folders` setting, trimmed to `preset_allowlist` if one is set. Presets a surface already uses always show.
- **Presets are shared assets.** Editing one changes every level that uses it.
- **The wet decal may be shared too.** If the panel warns that it is FluidFlux's template, duplicate it and put the copy in the surface's Caustics Wet Material slot before tuning it for one level.
- **Optional project hooks** (see the README):
  - `play_preset`: the panel keeps an `OwnWaterLook` tag on surfaces whose Base preset differs from the preset a runtime system applies in Play.

## Foam

A drop-down, closed until you click **Foam**. FluidFlux foam has two halves, and each half has one home in the panel:

- **How much foam the water carries** (the simulation): this section's **Simulation** row.
- **How the foam is drawn** (the surface's over-material): the **Water Look Studio**, Foam group. This section only shows those values, read-only, on its **Look** row; **Edit in Studio** opens the Studio. Nothing else in the panel edits the foam look, so the two can't disagree.

**What it reads follows the selection**, the same target the Studio edits:

| Selected | Foam |
|---|---|
| A baked water mesh (`Water_<name>`) | Its own material `MI_<name>`. The Simulation row is off: the amount and position of its foam were baked into its water state. Run the simulation and save the mesh again to change them. |
| A water surface | That surface's material, and its domain's foam simulation. |
| Neither | The picked domain's surface. |

**The simulation makes it.** The **Simulation** row edits the picked domain; changes apply to the running simulation at once.

| Control | Setting | What it does |
|---|---|---|
| Shallow foam | `FoamShallowGenerate` | How much foam forms where water is shallow and moving. The main source in streams and channels. |
| Shallow depth | `FoamShallowDepth` | The depth (cm) below which water counts as shallow. Lower = only the thinnest water foams; on a stream 20 removed the white film on the banks while 300 and 800 looked the same, so the slider stops at 300. |
| Wave foam | `FoamWaveGenerate` | Foam made by waves. No effect without waves (wave modifiers, ocean edges). |
| Fade | `FoamFadeSpeed` | How fast foam disappears. Lower gives longer trails. |

The simulation carries foam along with the flow and stores it in the water state. Saved states and baked meshes therefore contain foam: save or bake again after changing this row.

**The surface material draws it.** Edited in the Water Look Studio, Foam group (main controls first, the rest under Fine-tuning):

| Studio control | Parameter | What it does |
|---|---|---|
| Foam drawn | `UseFoam` (switch) | Draw foam at all; recompiles the material. |
| Foam amount | `FoamIntensity` | **The master: 0 means no foam at all**, whatever else is set. FluidFlux's river template ships with 0. |
| Foam colour, Foam opacity | `FoamColorBase` | Colour of the foam, and how solid it is (alpha). |
| Simulated foam shows | `FoamShallowScale` | Whether the simulated foam is drawn: 0 hides it, and from about 0.02 up it shows fully (slider 0-0.05). How much foam there is comes from the Simulation row. (Was "Shallow".) |
| Soft foam | `FoamSoftIntensity` | The soft haze around foam patches. (Was "Soft".) |
| Foam spread | `FoamHardnessWidth` | How far foam patches spread; toward +1 they sheet over everything. **At exactly 1 the pattern inverts** (foam and clear water swap), so the slider stops at 0.99; type 1 for that look on purpose. (Was "Shore".) |
| Foam scale | `FoamUVScale` | Size of the foam texture (fine grain vs blotches), not how much foam. (Was "Bubbles".) |
| Eddy foam | `WaveDetailFastFoam` | Extra material-only foam in eddies and backwaters. |
| Soft foam cap | `FoamSoftMax` | Probably caps the soft foam; unverified. |
| Foam pattern speed | `FoamUVSpeed` | How fast the foam texture churns. |
| Foam clouds water | `FoamScatteringScale` | How much foam makes the water murkier. (Was "Murk".) |

The Studio's rules apply: it edits look copies only (**Make look copies**) unless **Edit shared anyway** is on, never FluidFlux templates, and **Save all** keeps the change. With **Edit shared anyway** on, every other surface in the level using the same colour presets is refreshed too, so they all show the change at once.

**Foam presets** (last row): pick one and click **Apply**. A preset sets the Simulation row on the domain, and the foam look and colour through the Studio, in one undo step. If the Studio can't write the look (a template or a shared material), the simulation half is still applied and the message says the look was not written.

The plugin ships one built-in preset, **FluidFlux river defaults**, which puts the river template's values back. A project's own presets are **data assets** of the plugin's class `FFP_FoamPreset`, named `FP_<name>`, in the settings folder `foam_presets_folder` (default `/Game/FluidFluxPanel/FoamPresets`). The list shows the asset name without `FP_`, with underscores as spaces.

- **Save as preset** creates `FP_<name>` from the Simulation row plus every Studio foam value, and saves it. Built-in presets can't be overwritten.
- **Show presets** selects them in the Content Browser. Double-click one to edit it in the Details panel (Simulation, Look and colour categories; **Has Simulation** off means Apply leaves the domain alone, **Has Color** off leaves the foam colour alone). Duplicate one to make a variant, or Migrate it to another project. The list rereads the folder on Apply, Save as preset and Show presets.

- **Foam changes don't restart the simulation**, neither presets nor the Simulation row. The panel sets the domain's foam values without the editor change notification that restarts a domain, then pushes them into the running simulation. Source edits in the table still restart it: that's FluidFlux's own behaviour.

## Rain

A drop-down, closed until you click **Rain**. Inside, **FluidFlux rain** is a drop-down of its own. An add-on plugin can add other kinds of rain here (see the README, *Extending the panel*); each gets its own drop-down and **On** box.

- **On (all)** switches every rain together; a dash means some are on and some off. Each rain also has its own **On** box.
- **Off** hides the rain in the editor and in Play and keeps its settings. Save the level to keep it on or off.
- Rain here adds no water to the simulation. Rain that fills the channel is a source, in the sources table.

### FluidFlux rain

The splashes a rain actor makes where its drops hit the water. They are only visual: they add no water and no real foam. Changes show live, without restarting the rain.

| Row | Control | What it does | Kept in |
|---|---|---|---|
| Rain | Size | Width of each splash and its rings, in cm. | the rain actor |
| Rain | Duration | How long a splash lasts, in seconds. | the rain actor |
| Rain | Drops / s | Drops per second. Every drop that lands makes one splash, so this sets how busy the water looks. | the rain actor |
| Splash | Whiteness | How white the splash is. Lower this first if splashes look like foam. | splash material |
| Splash | Opacity | How solid the splash is. Low values disappear quickly. | splash material |
| Rings | Whiteness, Count, Distortion | How white the ripple rings are, how many there are, and how much they bend the view through the water. | ring material |

- **To keep changes:** click **Save look** (the materials) and **save the level** (the rain actor's values).
- **Put back** returns every value to the last Save look, or to when the panel first showed this rain.
- **Select rain** selects the rain actor(s) in the level.
- **Which rain it finds:** particle actors with `SplashSize` and `SplashLifetime` variables, whose particle system has user parameters with the same names. The stock FluidFlux demo rain has neither, so it isn't listed.


## Workflow example: a flowing stream baked to a static mesh

1. Open the panel, pick the domain, and keep Unreal in front.
2. **Fill:**
   - In the table, set the channel sources to **Add**, Volume about **1**, Intensity **0.1**, Height about **30 cm** (the water stops at that height).
   - Click **Start** → **Reset**, and watch until the channel has water along its length.
3. **Flow:**
   - Switch most fill sources **Off**, leaving one upstream source on at a small volume (0.3) as the base flow.
   - Add a drain downstream: an Add source with a negative volume, e.g. −2.
   - Let it settle until the edges stop creeping.
4. **Save set** so you can return to this setup. Optionally save the water as the **initial state**.
5. **Static water mesh:** keep Source = Current water and LOD at its auto value, type a name, then **Preview mesh** → check the triangle count → **Save static mesh**. **Stop** the simulation.

## Troubleshooting

- **The panel is empty.** Wait two seconds (a watcher builds it), or run `import fluidfluxpanel; fluidfluxpanel.refresh()` in the Python console. Check the Output Log for `FluidFluxPanel` errors.
- **"FluidFlux not found".** Set `fluidflux_root` in the settings to where FluidFlux lives in the project.
- **Start does nothing, and the panel warns that Realtime is off.** FluidFlux only steps while the viewport's Realtime is on: click in the viewport and press **Ctrl+R**.
- **Start/Reset do nothing, with no Realtime warning.** The FluidFlux editor tick actor (`EUA_FluxTickableEditor`) may have stopped ticking, for example after a render that froze FluidFlux. Re-enable its ticking, or reopen the level.
- **One source makes no water although its settings match the others.** Most often the source is smaller than the simulation grid. The simulation only puts water into cells whose centre lies inside the source, so a source narrower than a cell (a scale-1 source is about 10 cm; a 512-cell domain 115 m across has 22.5 cm cells) makes water at some positions and none a few cm away. The sources table marks such a source with **!** in orange, and its name's tooltip gives the scale to use; keep sources at least two cells wide. Start also rebuilds every source's material from its settings, and moving a source a little and back rebuilds the whole source.
- **Rain makes no splashes, or trash and plants ignore the water, after opening a level.** They connected before there was any water. Click **Start**, which reconnects them once the water runs. Splashes also can't show outside the simulation domain.
- **A button seems dead after editing the plugin's Python.** Run `fluidfluxpanel.reload()`, or close and reopen the panel.
