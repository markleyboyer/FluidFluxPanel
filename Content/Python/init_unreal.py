"""FluidFlux Panel plugin startup: the editor runs this when the plugin loads. Adds Tools > FluidFlux Panel and starts
the watcher that builds an open panel (also one the editor restores from its layout before the level has loaded)."""
import traceback

import unreal

try:
    import fluidfluxpanel
    fluidfluxpanel.startup()
except Exception:
    unreal.log_warning('FluidFluxPanel: startup failed\n' + traceback.format_exc())
