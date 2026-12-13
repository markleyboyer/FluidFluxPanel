"""Holder object for the Water Look Studio's colour pickers.

Each colour is shown with a SinglePropertyView (Unreal's own property editor): click the swatch for the colour picker
(wheel, eyedropper, RGB/HSV). The Studio copies the values to the presets and materials. Like events.py and
colorobj.py, this module is never reloaded by fluidfluxpanel.reload(): re-defining a uclass is avoided.
"""
import unreal


@unreal.uclass()
class FluidFluxPanelStudioColors(unreal.Object):
    DeepWater = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Deep'})
    ShallowWater = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Shallows'})
    DeepMurk = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Deep'})
    ShallowMurk = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Shallows'})
    DeepPaint = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Deep'})
    ShallowPaint = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Shallows'})
    DeepBed = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Deep'})
    ShallowBed = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Shallows'})
    FoamColor = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Foam'})
    WetColor = unreal.uproperty(unreal.LinearColor, meta={'DisplayName': 'Wet'})
