"""Water Look Studio: every control, in plain language, and the FluidFlux setting(s) it really drives.

A control is a dict:
    key     unique id (also the key in saved Look files)
    group   'colour' | 'surface' | 'foam' | 'wet'
    label   plain name shown in the panel
    hint    short plain sentence shown next to the control
    tip     longer hover text; the raw FluidFlux name is appended automatically
    src     where the value lives:
              ('zone', field, ch)  a colour-preset field, once per zone (Deep = Base preset, Shallows = Shore preset);
                                   ch = 'rgb' (colour picker), 'a' or None (number)
              ('mat', param, ch)   the surface's over-material: scalar (ch None), vector channel 'r'/'g'/'b'/'a',
                                   vector colour 'rgb', or static switch (kind 'switch')
              ('wet', param, ch)   the surface's wet / caustics decal material, same channels
    kind    'num' (default) | 'color' | 'switch'
    map     how the panel number maps to the raw value:
              ('lin',)                     same number
              ('log', a, b)                panel 0..100 -> a * (b/a)^(u/100); 0 means raw 0 when a < b
              ('transmit',)                colour picker <-> FluidFlux Absorption rgb / 255 (see absorb_to_color)
    ui      (min, max, slider min, slider max, step, digits) of the panel number
    prop    colour holder property name (kind 'color'), with zone prefix Deep/Shallow added for zone controls

First draft (2026-12-12): the mappings follow FluidFlux's parameter names, the river template defaults and our tests.
Controls whose effect isn't verified yet say so in
their tip; the calibration pass on the reference stream will fix ranges and curves.
"""

GROUPS = [
    ('colour', 'Water colour',
     'The colour of the water itself. Deep = open / deep water (the surface\'s Base colour preset); Shallows = edges and '
     'thin water (the Shore preset). FluidFlux blends from Shallows to Deep as the water gets deeper.'),
    ('surface', 'Surface: shine, ripples, flow',
     'How the top of the water looks: reflections, how much it bends the view of the bed, small ripples and how fast '
     'the surface seems to move. Set on the surface\'s over-material.'),
    ('foam', 'Foam',
     'How foam is DRAWN (over-material): the only place in the panel that edits the foam look. WHERE foam forms and '
     'how much of it the water carries is decided by the simulation: see the Foam section below (its presets set both).'),
    ('wet', 'Wet banks and caustics',
     'The dark, shiny band water leaves on banks, walls and props, and the moving light patterns (caustics) on the '
     'bed. Set on the surface\'s wet decal material; objects need Receives Decals on.'),
]

C = []


def add(**kw):
    kw.setdefault('kind', 'num')
    kw.setdefault('map', ('lin',))
    C.append(kw)


# ---------------------------------------------------------------- colour (per zone)
add(key='water_color', group='colour', label='Water colour', kind='color', src=('zone', 'Absorption', 'rgb'),
    map=('transmit',), prop='Water',
    hint='colour the water turns as it gets deeper',
    tip='The colour deep water takes on. FluidFlux calls it Absorption, but a HIGHER channel means MORE of that colour '
        'stays (tested: the old inverse mapping turned a magenta pick green). The picker is the raw value / 255, so it '
        'can go above 1 (template blue-green is about 0.27, 0.71, 1.29). Strong in clear water; in very murky water '
        'the Murk colour wins.')
add(key='color_depth', group='colour', label='Colour build-up', src=('zone', 'Absorption', 'a'), map=('log', 0.05, 2000.0),
    ui=(0, 100, 0, 100, 0.5, 1),
    hint='how fast that colour builds with depth (0 none, 100 instant); murk shows only above ~40',
    tip='How quickly the water colour builds up with depth: high = full colour after a few cm, low = only deep pools '
        'get it. It also gates the murk: below about 40, even Murkiness 100 leaves the water dark; murk turns milky only '
        'above that (tested on live water and a baked mesh, 2026-12-13). Panel 0..100 is a log scale from 0.05 to 2000.')
add(key='murk_color', group='colour', label='Murk colour', kind='color', src=('zone', 'Scattering', 'rgb'), prop='Murk',
    hint='colour of silt / sewage / algae floating in it',
    tip='The colour of the stuff suspended in the water that light bounces off (silt, sewage, algae). Murky water looks '
        'this colour whatever is under it. Black = clear.')
add(key='murkiness', group='colour', label='Murkiness', src=('zone', 'Scattering', 'a'), map=('log', 0.00001, 0.05),
    ui=(0, 100, 0, 100, 0.5, 1),
    hint='0 see the bed, 100 milky and opaque',
    tip='How cloudy the water is. 0 = you see the bed clearly; 100 = milky, you see only the murk colour. Panel 0..100 '
        'is a log scale from 0.00001 to 0.05.')
add(key='clarity', group='colour', label='Clarity', src=('zone', 'Clarity', None), ui=(0.01, 4, 0.01, 2, 0.01, 2),
    hint='FluidFlux master: raises colour build-up, lowers murk',
    tip='FluidFlux\'s Clarity multiplies Colour build-up and divides Murkiness. Low values make water PALE and milky, '
        'not dark (tested 2026-12-12). Usually leave at 1 and use the two controls above.')
add(key='paint_color', group='colour', label='Paint colour', kind='color', src=('zone', 'Overlay', 'rgb'), prop='Paint',
    hint='flat colour laid on top, same at every depth',
    tip='A flat colour painted over the water, the same in thin and deep water. Use it for solid, opaque or stylised '
        'water (e.g. the hi-viz look). Shows only if Paint amount (below) is above 0.')
add(key='bed_color', group='colour', label='Bed tint', kind='color', src=('zone', 'Behind', 'rgb'), prop='Bed',
    hint='tint on what you see THROUGH the water',
    tip='A colour multiplied onto everything seen through the water (the bed, rocks, trash under the surface). White = '
        'no change; darker = the bed looks darker through the water.')
add(key='bed_amount', group='colour', label='Bed tint amount', src=('zone', 'Behind', 'a'), ui=(0, 1, 0, 1, 0.01, 2),
    hint='how strongly the bed tint applies',
    tip='Strength of Bed tint.')
add(key='sun_glow', group='colour', label='Sun glow', src=('zone', 'PhaseG', None), ui=(-1, 1, -1, 1, 0.01, 2),
    hint='+ murk glows looking toward the sun, - with sun behind you',
    tip='Which way murky water lights up: + = it glows when you look toward the sun (back-lit), - = when the sun is '
        'behind you. 0 = the same from all sides. (FluidFlux PhaseG.)')
add(key='paint_limit', group='colour', label='Paint amount (both zones)', src=('mat', 'SurfaceOverlayAlpha', None),
    ui=(0, 1, 0, 1, 0.01, 2),
    hint='how much Paint colour shows: 0 none, 0.1 a tint, 1 opaque',
    tip='How much the Paint colour covers the water, for both zones (FluidFlux: the over-material\'s '
        'SurfaceOverlayAlpha, which caps the colour presets\' own Overlay strength). The presets\' own strength made no '
        'visible difference in tests, so this is the one control; the old per-zone "Paint amount" was removed. '
        'FluidFlux\'s river template ships with 0.1 (a faint tint); 1 covers the water completely.')

# ---------------------------------------------------------------- surface
add(key='roughness', group='surface', label='Roughness', src=('mat', 'WaterRoughnessMin', None), ui=(0, 1, 0, 0.5, 0.005, 3),
    hint='0 mirror-sharp reflections, higher = blurry sheen',
    tip='How rough the water surface is for reflections. 0 = mirror; 0.2+ = a soft sheen.')
add(key='bend_near', group='surface', label='Bending (close)', src=('mat', 'WaterRefractionNear', None),
    ui=(1, 1.5, 1, 1.33, 0.005, 3),
    hint='how much the bed looks bent / wobbly up close',
    tip='How strongly the water bends the view of the bed when the camera is close. 1 = not at all; 1.33 = real water.')
add(key='bend_far', group='surface', label='Bending (far)', src=('mat', 'WaterRefractionFar', None),
    ui=(1, 1.5, 1, 1.33, 0.005, 3),
    hint='the same, seen from far away',
    tip='How strongly the water bends the view of the bed at a distance.')
add(key='bend_dist', group='surface', label='Bending close -> far at', src=('mat', 'WaterRefractionDistanceScale', None),
    ui=(0, 50000, 0, 10000, 50, 0),
    hint='distance (cm) where "close" turns into "far"',
    tip='Distance from the camera (cm) over which Bending (close) changes into Bending (far).')
add(key='ripples_on', group='surface', label='Small ripples', kind='switch', src=('mat', 'UseDetailWave', None),
    hint='material ripples on top of the simulated water',
    tip='Extra small ripples drawn by the material on top of the simulated water. Off = glassy. Changing it recompiles '
        'the material (a moment).')
add(key='ripple_height', group='surface', label='Ripple height', src=('mat', 'DetailWaveHeight', None),
    ui=(0, 200, 0, 60, 0.5, 1),
    hint='cm; 15-18 looks natural',
    tip='Height of the small ripples (cm). 15-18 looks natural on a stream.')
add(key='ripple_size', group='surface', label='Ripple size', src=('mat', 'DetailWaveLength', None),
    ui=(50, 5000, 100, 3000, 10, 0),
    hint='cm between ripples; smaller = finer',
    tip='Size of the small ripples (cm). Smaller = finer, busier water.')
add(key='ripple_range', group='surface', label='Ripples visible to', src=('mat', 'DetailWaveRange', None),
    ui=(500, 500000, 500, 100000, 500, 0),
    hint='cm from camera; raise for long-lens shots',
    tip='Ripples fade out beyond this distance from the camera (cm). Raise it for long-lens shots from far away.')
add(key='flow_speed', group='surface', label='Flow speed (look)', src=('mat', 'StateVelocityScale', None),
    ui=(-3, 5, -1, 3, 0.01, 2),
    hint='how fast the surface and foam appear to move',
    tip='Scales how fast the surface pattern and foam move with the simulated flow. Look only: the simulation is not '
        'changed. 1 = as simulated; 0.6-0.7 often reads better; negative runs backwards.')

# ---------------------------------------------------------------- foam (look)
add(key='foam_on', group='foam', label='Foam drawn', kind='switch', src=('mat', 'UseFoam', None),
    hint='draw foam at all (recompiles the material)',
    tip='Draw foam on this surface at all. Shows nothing while Foam amount is 0.')
add(key='foam_amount', group='foam', label='Foam amount', src=('mat', 'FoamIntensity', None), ui=(0, 5, 0, 2, 0.01, 2),
    hint='master: 0 = no foam whatever else is set',
    tip='The master foam amount. FluidFlux\'s river template ships with 0, so no foam shows until this is raised.')
add(key='foam_color', group='foam', label='Foam colour', kind='color', src=('mat', 'FoamColorBase', 'rgb'), prop='FoamColor',
    hint='white = clean, grey/brown = dirty',
    tip='Colour of the foam. Near white = clean / detergent foam; grey or brown = dirty foam.')
add(key='foam_opacity', group='foam', label='Foam opacity', src=('mat', 'FoamColorBase', 'a'), ui=(0, 1, 0, 1, 0.01, 2),
    hint='how solid the foam colour is',
    tip='Alpha of the foam colour: lower = more see-through foam.')
add(key='foam_shallow', group='foam', label='Simulated foam shows', src=('mat', 'FoamShallowScale', None),
    ui=(0, 1, 0, 0.05, 0.001, 3),
    hint='0 hides the simulated foam; ~0.02 and up shows it fully (amount: Foam section)',
    tip='Whether the simulated (shallow-water) foam is drawn. Tested 2026-12-13: it acts almost like a switch. 0 hides '
        'it; from about 0.02 up to 1 the visible foam barely changes. HOW MUCH foam there is comes from the simulation '
        '(Foam section: Shallow foam, Shallow depth, Fade); how it looks from Foam amount / opacity / colour. Was '
        '"Shallow" in the Foam section\'s old Look row.')
add(key='foam_soft', group='foam', label='Soft foam', src=('mat', 'FoamSoftIntensity', None), ui=(0, 10, 0, 4, 0.05, 2),
    hint='the soft haze around foam patches',
    tip='Strength of the soft, spread-out foam: the haze around the sharper foam patches. Was "Soft" in the Foam '
        'section\'s old Look row.')
add(key='foam_soft_max', group='foam', label='Soft foam cap', src=('mat', 'FoamSoftMax', None), ui=(0, 10, 0, 4, 0.05, 2),
    hint='upper limit for the soft foam (unverified)',
    tip='Probably caps how dense the soft foam can get. Raised in heavy, dirty foam looks; not verified yet.')
add(key='foam_shallow_offset', group='foam', label='Simulated foam offset', src=('mat', 'FoamShallowOffset', None),
    ui=(-1, 1, -0.5, 0.5, 0.01, 2),
    hint='shifts how much simulated foam it takes to show (unverified)',
    tip='Probably an offset paired with Simulated foam shows: raises or lowers how much simulated foam is needed before '
        'any is drawn. Template 0.1. Not verified yet.')
add(key='foam_slope', group='foam', label='Foam on steep flow', src=('mat', 'StateFoamSlope', None),
    ui=(0, 10, 0, 5, 0.05, 2),
    hint='material foam where the water surface slopes, e.g. riffles (unverified)',
    tip='StateFoamSlope: probably adds foam where the simulated water surface is steep (riffles, drops, fast shallows). '
        'Template 2. Not verified yet.')
add(key='foam_divergence', group='foam', label='Foam where flow spreads', src=('mat', 'StateFoamDivergence', None),
    ui=(0, 0.05, 0, 0.01, 0.0001, 4),
    hint='material foam where the flow splits or spreads out (unverified)',
    tip='StateFoamDivergence: probably adds foam where the simulated flow diverges (splits around rocks, fans out). '
        'Template 0.001. Not verified yet.')
add(key='foam_soft_base', group='foam', label='Soft foam base', src=('mat', 'FoamSoftBase', None),
    ui=(0, 2, 0, 1, 0.01, 2),
    hint='soft haze present even without much foam (unverified)',
    tip='FoamSoftBase: probably the minimum soft foam haze. Template 0.3. Not verified yet.')
add(key='foam_soft_velocity', group='foam', label='Soft foam from speed', src=('mat', 'FoamSoftVelocity', None),
    ui=(0, 5, 0, 2, 0.01, 2),
    hint='more soft haze where the water moves fast (unverified)',
    tip='FoamSoftVelocity: probably how much the soft foam grows with flow speed. Template 0.5. Not verified yet.')
add(key='foam_hard', group='foam', label='Foam patch strength', src=('mat', 'FoamHardnessIntensity', None),
    ui=(0, 1, 0, 0.3, 0.005, 3),
    hint='strength of the sharp foam patches, as against the soft haze (unverified)',
    tip='FoamHardnessIntensity: probably the strength of the hard (sharp-edged) foam, the counterpart of Soft foam. '
        'Template 0.05. Not verified yet.')
add(key='foam_scale', group='foam', label='Foam scale', src=('mat', 'FoamUVScale', None), map=('log', 0.01, 0.0003),
    ui=(0, 100, 0, 100, 0.5, 1),
    hint='size of the foam texture: 0 fine grain, 100 big blotches',
    tip='Tiling of the foam texture: how big the foam pattern is drawn, not how much foam there is. Panel 0..100 = '
        'FoamUVScale 0.01 (fine) down to 0.0003 (big), log scale. Was "Bubbles" in the Foam section\'s old Look row.')
add(key='foam_eddy', group='foam', label='Eddy foam', src=('mat', 'WaveDetailFastFoam', None), ui=(0, 10, 0, 3, 0.05, 2),
    hint='extra foam the material adds in eddies',
    tip='Material-only foam in eddies and backwaters, on top of the simulated foam.')
add(key='foam_banks', group='foam', label='Foam spread', src=('mat', 'FoamHardnessWidth', None),
    ui=(-1, 1, -1, 0.99, 0.01, 2),
    hint='how far foam patches spread; near 1 they sheet over everything, and AT 1 foam and clear water swap',
    tip='Widens (+) or tightens (-) the foam patches; was "Shore" in the Foam section\'s old Look row. From the river '
        'default -0.31 down to -1 changes little; toward +1 the foam sheets over the pool. 1 itself is a cliff, not '
        'the top of a smooth range: between 0.99 and 1 the foam pattern INVERTS (foam where the water was clear and '
        'the other way round; seen 2026-12-13 on the reference stream). The slider stops at 0.99; type 1 to get the '
        'inverted look on purpose.')
add(key='foam_drift', group='foam', label='Foam pattern speed', src=('mat', 'FoamUVSpeed', None), ui=(0, 5, 0, 3, 0.05, 2),
    hint='how fast the foam texture churns',
    tip='How fast the foam texture animates, separately from the flow.')
add(key='foam_murk', group='foam', label='Foam clouds water', src=('mat', 'FoamScatteringScale', None),
    ui=(0, 20, 0, 8, 0.1, 1),
    hint='how much foam makes the water murkier',
    tip='How much foam adds murk under it. Uses the Murk colour, not the foam colour.')

# ---------------------------------------------------------------- wet banks / caustics
add(key='wet_line', group='wet', label='Wet line height', src=('wet', 'StateWetOffset', None), ui=(-100, 200, -20, 60, 0.5, 1),
    hint='cm above the highest water the band reaches',
    tip='Moves the top of the wet band up (+) or down (cm), relative to the highest water level reached.')
add(key='wet_soft', group='wet', label='Wet edge softness', src=('wet', 'StateWetBlend', None), ui=(0.1, 200, 0.1, 60, 0.5, 1),
    hint='cm; how gradual the wet edge is',
    tip='How soft the edge of the wet band is (cm).')
add(key='wet_color', group='wet', label='Wet colour', kind='color', src=('wet', 'WetColor', 'rgb'), prop='WetColor',
    hint='colour wet surfaces turn toward (dark)',
    tip='The colour wet surfaces are pushed toward. Near black = ordinary darkening.')
add(key='wet_dark', group='wet', label='Wet darkening', src=('wet', 'WetColor', 'a'), ui=(0, 1, 0, 1, 0.01, 2),
    hint='how strongly wet surfaces darken',
    tip='Alpha of the wet colour: how strongly wet surfaces take it.')
add(key='wet_rough', group='wet', label='Wet roughness', src=('wet', 'RoughnessBase', None), ui=(0, 1, 0, 1, 0.01, 2),
    hint='lower = glossier wet surfaces',
    tip='Roughness of wet surfaces: lower = glossier. It rises with water depth.')
add(key='wet_spec', group='wet', label='Wet reflections', src=('wet', 'SpecularWet', None), ui=(0, 1, 0, 1, 0.01, 2),
    hint='strength of reflections on wet surfaces',
    tip='Specular strength of wet surfaces.')
add(key='caustics', group='wet', label='Caustics brightness', src=('wet', 'CausticsIntensityScale', None),
    ui=(0, 20, 0, 10, 0.1, 1),
    hint='moving light patterns on the bed',
    tip='Brightness of the caustics (moving light patterns) on the bed.')
add(key='caustics_depth', group='wet', label='Caustics down to', src=('wet', 'VisibilityEndDepth', None),
    ui=(0, 10000, 0, 3000, 10, 0),
    hint='cm of water depth where caustics fade out (unverified)',
    tip='Probably the water depth (cm) at which caustics fade out. Not verified yet.')


# ---------------------------------------------------------------- what matters (measured)
# Sweep of 2026-12-12 on a reference stream (a baked FluidFlux mesh, murky green look): each control set to
# its slider ends, one fixed view of the main pool, mean pixel change vs the baseline (0..255; animation noise ~3.5).
# Wet controls not measured (no decal on a
# baked mesh). Main = clearly visible; the rest go in "Fine-tuning" with what they touch and when they matter.
MEASURED = {'foam_banks': 47.2, 'murk_color': 39.4, 'color_depth': 20.4, 'paint_limit': 18.9, 'water_color': 16.4,
            'murkiness': 12.1, 'paint_color': 11.8, 'clarity': 11.0, 'foam_color': 9.4, 'foam_on': 9.1,
            'flow_speed': 9.0, 'foam_opacity': 9.0, 'foam_amount': 8.9, 'sun_glow': 8.5, 'bed_amount': 4.7,
            'bed_color': 4.1, 'ripple_size': 4.1, 'bend_far': 3.5, 'ripple_height': 3.3, 'foam_scale': 3.2,
            'roughness': 3.2, 'ripples_on': 3.1, 'bend_near': 3.0, 'foam_eddy': 3.0, 'foam_murk': 3.0,
            'foam_drift': 2.9, 'bend_dist': 2.8, 'ripple_range': 2.7}
MAIN = {'water_color', 'color_depth', 'murk_color', 'murkiness', 'clarity', 'paint_color',
        'paint_limit', 'sun_glow', 'flow_speed', 'foam_on', 'foam_amount', 'foam_shallow', 'foam_soft', 'foam_scale', 'foam_color', 'foam_opacity',
        'foam_banks',
        'wet_line', 'wet_dark', 'caustics'}
# Second sweep (same day): dependent controls tested where they can show. Clear water (murkiness 0, build-up 5,
# clarity 1): build-up 17.6, water colour 11.9, clarity 10.6, murk colour 3.4 (needs murk), sun glow 3.8 (needs murk);
# bed tint / bending / roughness stay at the noise floor even then (this water never shows its bed clearly).
# Paint limit 1: paint colour 24.4 but paint amount 1.9 (no effect: the limit IS the amount). Foam amount 2: foam
# colour / opacity ~4, the other foam controls at the noise floor. Scores: sweep/scores4.md, sheet4.png.
NEEDS = {   # shown in front of the hint: what has to be up for this control to show
    'murk_color': 'needs Murkiness above 0 and Colour build-up above ~40',
    'murkiness': 'needs Colour build-up above ~40',
    'sun_glow': 'needs Murkiness above 0',
    'paint_color': 'needs Paint amount above 0',
    'foam_amount': 'needs Foam drawn on',
    'foam_color': 'needs Foam drawn + Foam amount',
    'foam_opacity': 'needs Foam drawn + Foam amount',
    'foam_banks': 'needs Foam drawn + Foam amount',
    'foam_shallow': 'needs Foam drawn + Foam amount, and simulated foam (Foam section)',
    'foam_soft': 'needs Foam drawn + Foam amount',
    'foam_soft_max': 'needs Foam drawn + Foam amount + Soft foam',
    'foam_scale': 'needs Foam drawn + Foam amount',
    'foam_shallow_offset': 'needs Foam drawn + Foam amount, and simulated foam (Foam section)',
    'foam_slope': 'needs Foam drawn + Foam amount',
    'foam_divergence': 'needs Foam drawn + Foam amount',
    'foam_soft_base': 'needs Foam drawn + Foam amount',
    'foam_soft_velocity': 'needs Foam drawn + Foam amount',
    'foam_hard': 'needs Foam drawn + Foam amount',
    'foam_eddy': 'needs Foam drawn + Foam amount',
    'foam_murk': 'needs Foam drawn + Foam amount',
    'foam_drift': 'needs Foam drawn + Foam amount',
    'ripple_height': 'needs Small ripples on',
    'ripple_size': 'needs Small ripples on',
    'ripple_range': 'needs Small ripples on',
    'bed_color': 'needs clear water (low Murkiness and Colour build-up)',
    'bed_amount': 'needs clear water (low Murkiness and Colour build-up)',
    'bend_near': 'needs clear water',
    'bend_far': 'needs clear water',
    'bend_dist': 'needs clear water',
    'wet_soft': 'needs a wet band (Wet darkening above 0)',
    'wet_color': 'needs Wet darkening above 0',
}
NOTES = {   # fine-tuning controls: the obscure bit of the look they touch, and when they matter
    'bed_color': 'tints the riverbed seen THROUGH the water; faint unless the water is clear and shallow',
    'bed_amount': 'strength of that bed tint; faint unless the water is clear and shallow',
    'roughness': 'blur of sky / sun reflections; shows at low camera angles and in sun glints',
    'bend_near': 'refraction (wobble of the bed) up close; only seen through clear water',
    'bend_far': 'refraction seen from afar; only seen through clear water',
    'bend_dist': 'where close refraction hands over to far; only seen through clear water',
    'ripples_on': 'fine material ripples on top of the simulation: sparkle and sheen up close',
    'ripple_height': 'height of those fine ripples; sparkle up close, invisible from a few metres',
    'ripple_size': 'spacing of those fine ripples; grain of the sparkle up close',
    'ripple_range': 'how far away the fine ripples still draw; only for long-lens shots',
    'foam_scale': 'size of the foam texture (fine grain vs blotches), not how much foam',
    'foam_soft_max': 'cap on the soft foam haze (unverified)',
    'foam_eddy': 'faint extra foam streaks the material adds in eddies',
    'foam_murk': 'foam clouds the water just under it a little (uses the Murk colour)',
    'foam_drift': 'how fast the foam texture churns; motion only, invisible in a still',
    'wet_soft': 'how gradual the top edge of the wet band is',
    'wet_color': 'hue wet surfaces take; near black = plain darkening',
    'wet_rough': 'gloss of wet surfaces; shows in reflections',
    'wet_spec': 'reflection strength on wet surfaces',
    'caustics_depth': 'water depth where caustics fade out (unverified)',
}


def _rating(c):
    m = MEASURED.get(c['key'])
    if m is None:
        return 'not measured yet'
    w = 'strong' if m >= 15 else 'clear' if m >= 7 else 'small' if m >= 4 else 'not visible'
    extra = ' in that murky test water' if m < 7 else ''
    return 'measured effect %s (%.1f)%s' % (w, m, extra)


for _c in C:
    _c['tier'] = 'main' if _c['key'] in MAIN else 'minor'
    _c['note'] = NOTES.get(_c['key'], '')
    _c['needs'] = NEEDS.get(_c['key'], '')
    _c['tip'] = _c['tip'] + '\n\nTest on the reference stream: ' + _rating(_c) + '.' + \
        ('\nDepends on: ' + _c['needs'] + '.' if _c['needs'] else '')
    if _c['tier'] == 'minor' and _c['note']:
        _c['hint'] = _c['note']
    if _c['needs']:
        _c['hint'] = '[' + _c['needs'] + ']  ' + _c['hint']


def by_group(g, tier=None):
    return [c for c in C if c['group'] == g and (tier is None or c['tier'] == tier)]


def raw_name(c):
    s = c['src']
    if s[0] == 'zone':
        return '%s preset field %s%s' % ('colour', s[1], '' if not s[2] else ' (%s)' % ('colour' if s[2] == 'rgb' else 'alpha'))
    where = 'over-material' if s[0] == 'mat' else 'wet decal material'
    ch = s[2]
    if c['kind'] == 'switch':
        return '%s static switch %s' % (where, s[1])
    return '%s parameter %s%s' % (where, s[1], '' if not ch else ' (%s)' % ('colour' if ch == 'rgb' else ch.upper()))



def foam_look_params():
    """The over-material foam parameters the Studio owns, as (param, channel, kind) with kind 'switch' or 'num' and
    channel None (scalar) or 'rgba' (a whole vector, e.g. FoamColorBase): the ONE list of them. The Foam section
    (foam.py) reads it for its summary and its presets, so the two can't drift apart."""
    out = {}
    for c in by_group('foam'):
        s = c['src']
        if s[0] != 'mat':
            continue
        out[s[1]] = (s[1], None, 'switch') if c['kind'] == 'switch' else (s[1], None if s[2] is None else 'rgba', 'num')
    return list(out.values())
