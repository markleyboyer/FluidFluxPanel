"""Button click targets.

Dynamic delegates (Button.OnClicked) hold their target WEAKLY. add_callable's hidden helper object has nothing else
keeping it alive, so the next garbage collection deletes it and the button goes dead (seen 2026-12-01: Refresh, Stop and
the state/mesh buttons stopped working while others still worked). Instead each button gets its own FluidFluxPanelClick
object; the panel keeps a Python reference to it (which keeps the UObject alive) and the button binds to its UFUNCTION.

This module is never reloaded by fluidfluxpanel.reload(): re-defining a uclass is avoided.
"""
import unreal

HANDLERS = {}   # click object path -> zero-argument Python callable


@unreal.uclass()
class FluidFluxPanelClick(unreal.Object):

    @unreal.ufunction()
    def fire(self):
        fn = HANDLERS.get(self.get_path_name())
        if fn is not None:
            fn()


def bind(button, fn):
    """Bind button.OnClicked to fn. Returns the click object: the caller must keep it referenced."""
    obj = unreal.new_object(FluidFluxPanelClick)
    HANDLERS[obj.get_path_name()] = fn
    button.on_clicked.add_function(obj, 'fire')
    return obj


def clear():
    HANDLERS.clear()
