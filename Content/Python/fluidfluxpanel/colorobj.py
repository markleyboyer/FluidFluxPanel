"""Holder object for the Foam section's colour picker.

The panel shows FoamColor with a SinglePropertyView (Unreal's own property editor), which gives the standard colour
swatch: click it for the colour picker (wheel, eyedropper, RGB/HSV, alpha). The panel copies the value to the material's
FoamColorBase. Like events.py, this module is never reloaded by fluidfluxpanel.reload(): re-defining a uclass is avoided.
"""
import unreal


@unreal.uclass()
class FluidFluxPanelFoamColor(unreal.Object):
    FoamColor = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Foam colour'})
