# Brush settings

Omit a setting to use its default. Ranges are inclusive.
The edge defaults apply when edgeWidth is greater than zero.

| Setting | Range or values | Default | Effect |
| --- | --- | --- | --- |
| `id` | 1 to 60 lower-case letters, digits or hyphens, starting with a letter or digit | Required | Permanent identifier. |
| `name` | Up to 40 characters | Required | Name shown to the artist. |
| `category` | Up to 40 characters | "Custom" | Category assigned to the brush. |
| `author` | Up to 80 characters | "CrowDraw" | Author shown in Brush Studio. |
| `isBuiltin` | Boolean | false | Marks a stock preset in the app. |
| `shapeTexture` | File path or stock name | Omitted | Tip PNG path or stock shape name. Omit for a procedural tip. |
| `tip` | round / square | "round" | Procedural tip shape. |
| `tipStyle` | tint / shaded / colour | "tint" | Use the drawing colour, light it with green-channel shading, or use the tip's own RGBA. |
| `tipFrames` | 1 to 16 | 1 | Number of square frames across the tip strip. |
| `tipOrder` | random / sequence | "random" | Choose frames at random or cycle from the first frame. |
| `hardness` | 0 to 1 | 1 | Fraction of the round tip with a solid centre. |
| `roundness` | 0.01 to 1 | 1 | Tip height as a fraction of its width. |
| `shapeAngle` | -360 to 360 | 0 | Base tip angle in degrees. |
| `rotationMode` | fixed / followStroke / azimuth / random | "fixed" | Set the orientation from the canvas, stroke, Pencil or random angle. |
| `startsAlongStroke` | Boolean | Omitted | Orient the first dab once the stroke direction is known. |
| `bendsAlongStroke` | Boolean | Omitted | Bend each repeat along the stroke. Older versions of CrowDraw lay straight pieces. |
| `rotationJitter` | 0 to 1 | 0 | Random rotation up to 180 degrees either way at full strength. |
| `shapeInvert` | Boolean | false | Invert the coverage of a textured tip. |
| `randomFlip` | Boolean | false | Randomly mirror the tip on each axis. |
| `stampCount` | 1 to 16 | 1 | Number of impressions at each dab position. |
| `stampCountJitter` | 0 to 1 | 0 | Random variation in the number of impressions. |
| `grainTexture` | File path or stock name | Omitted | Greyscale grain PNG path or stock grain name. |
| `grainMode` | moving / texturized | "texturized" | Carry the grain with each dab or anchor it to the canvas. |
| `grainScale` | 0.01 to 20 | 1 | Scale of the grain tile. |
| `grainDepth` | 0 to 1 | 1 | Strength of the grain's effect. |
| `grainContrast` | 0 to 5 | 1 | Contrast of the grain. |
| `grainBrightness` | -1 to 1 | 0 | Lighten or darken the grain. |
| `grainRandomOffset` | Boolean | false | Give each moving grain impression a random offset. |
| `grainBlend` | multiply / height | "multiply" | Multiply coverage by the grain or treat it as paper height. |
| `grainFollowsSize` | Boolean | false | Express moving grain scale relative to the dab diameter. |
| `spacing` | 0.005 to 10 | 0.08 | Distance between dabs, as a fraction of the diameter. |
| `spacingJitter` | 0 to 1 | 0 | Random variation in spacing. |
| `scatter` | 0 to 20 | 0 | Sideways scatter in dab diameters. |
| `streamline` | 0 to 1 | 0.25 | Smooth the input into a flowing path. |
| `stabilization` | 0 to 1 | 0 | Average incoming points to steady the stroke. |
| `accumulation` | over / max | "over" | Build up overlapping dabs or keep maximum coverage. |
| `falloff` | 0 to 1 | 0 | Fade the stroke as distance increases. |
| `pixelSnap` | Boolean | false | Snap dabs to whole pixels and use hard edges. |
| `taperStart` | 0 to 20 | 0 | Touch stroke start taper in dab diameters. |
| `taperEnd` | 0 to 20 | 0 | Touch stroke end taper in dab diameters. |
| `pencilTaperStart` | 0 to 20 | 0 | Pencil stroke start taper in dab diameters. |
| `pencilTaperEnd` | 0 to 20 | 0 | Pencil stroke end taper in dab diameters. |
| `taperSize` | 0 to 1 | 1 | How much the taper narrows the tip. |
| `taperOpacity` | 0 to 1 | 0 | How much the taper fades the tip. |
| `pencilTaper` | Boolean | false | Use touch taper lengths on Pencil strokes when both Pencil lengths are zero. |
| `minSize` | 0.1 to 2000 | 1 | Smallest brush diameter in pixels. |
| `maxSize` | minSize + 0.5 to 4000 | 120 | Largest brush diameter in pixels, at least minSize + 0.5. |
| `defaultSize` | 0 to 1 | 0.25 | Initial size slider position. |
| `defaultOpacity` | 0.01 to 1 | 1 | Initial opacity slider position. |
| `flow` | 0 to 1 | 1 | Amount of paint deposited by each dab. |
| `pressureSize` | -1 to 1 | 0.8 | How pressure changes the dab diameter. |
| `pressureOpacity` | -1 to 1 | 0 | How pressure changes opacity. |
| `pressureFlow` | -1 to 1 | 0 | How pressure changes paint deposition. |
| `pressureHardness` | 0 to 1 | 0 | Soften the procedural edge at lighter pressure. |
| `pressureGamma` | 0.1 to 5 | 1 | Exponent applied to pressure before brush dynamics. |
| `tiltSize` | -1 to 1 | 0 | How Pencil tilt changes the dab diameter. |
| `tiltOpacity` | 0 to 1 | 0 | How much Pencil tilt reduces opacity. |
| `tiltFlatten` | 0 to 1 | 0 | How much Pencil tilt widens and flattens the dab along its azimuth. |
| `speedSize` | -1 to 1 | 0 | How speed changes dab diameter. |
| `speedOpacity` | -1 to 1 | 0 | How speed changes opacity. |
| `sizeJitter` | 0 to 1 | 0 | Random variation in dab diameter. |
| `opacityJitter` | 0 to 1 | 0 | Random reduction in dab opacity. |
| `hueJitter` | 0 to 1 | 0 | Random hue variation per dab. |
| `saturationJitter` | 0 to 1 | 0 | Random saturation variation per dab. |
| `brightnessJitter` | 0 to 1 | 0 | Random brightness variation per dab. |
| `strokeHueJitter` | 0 to 1 | 0 | Random hue variation per stroke. |
| `strokeSaturationJitter` | 0 to 1 | 0 | Random saturation variation per stroke. |
| `strokeBrightnessJitter` | 0 to 1 | 0 | Random brightness variation per stroke. |
| `wetMix` | Boolean | false | Pick up and mix paint already on the canvas. |
| `dilution` | 0 to 1 | 0 | Water added to wet paint. |
| `charge` | 0 to 1 | 1 | Fresh paint carried by the wet brush. |
| `pull` | 0 to 1 | 0.5 | How much existing paint the wet brush drags. |
| `attack` | 0 to 1 | 0.8 | Amount of wet paint deposited per dab. |
| `grade` | 0 to 1 | 0 | How much pressure replenishes fresh paint. |
| `wetnessJitter` | 0 to 1 | 0 | Random variation in wetness per dab. |
| `smudgeCarry` | 0 to 1 | 0.25 | How far the smudge brush carries paint. |
| `blendMode` | 0 to 25 | 0 | Brush blend mode as a numeric index. See the index below. |
| `edgeWidth` | 0 to 0.25 | Omitted | Width of the stroke edge as a fraction of the initial diameter. |
| `edgeInterior` | paper / clear / brushColour | "paper" | Fill of the outlined stroke interior. |
| `edgeBurn` | 0 to 1 | 0.6 | Darkening applied to the stroke edge. |
| `edgeStyle` | smooth / grit / broken / flick | "smooth" | Texture along the stroke edge. |
| `importedDynamics` | Object | Omitted | Optional controls for imported brush dynamics. |
| `importedInfo` | Object | Omitted | Optional details of a brush conversion. |
| `notes` | Up to 2000 characters | "" | Notes shown in Brush Studio. |
| `created` | Finite number | Omitted | Creation date in seconds since 1 January 2001 UTC. |

## Blend mode indices

0 `normal`, 1 `multiply`, 2 `darken`, 3 `colorBurn`, 4 `linearBurn`, 5 `darkerColor`, 6 `lighten`, 7 `screen`, 8 `colorDodge`, 9 `add`, 10 `lighterColor`, 11 `overlay`, 12 `softLight`, 13 `hardLight`, 14 `vividLight`, 15 `linearLight`, 16 `pinLight`, 17 `hardMix`, 18 `difference`, 19 `exclusion`, 20 `subtract`, 21 `divide`, 22 `hue`, 23 `saturation`, 24 `color`, 25 `luminosity`

## Imported dynamics

| Setting | Range or values | Default | Effect |
| --- | --- | --- | --- |
| `minOpacity` | 0 to 1 | Omitted | Lower limit of the opacity slider. |
| `maxOpacity` | 0 to 1 | Omitted | Upper opacity limit, at least minOpacity. |
| `pencilTaperSize` | 0 to 1 | Omitted | Pencil-only override for taper size. |
| `pencilTaperOpacity` | 0 to 1 | Omitted | Pencil-only override for taper opacity. |
| `longitudinalScatter` | 0 to 20 | Omitted | Random offset along the stroke, in dab diameters. |
| `speedSpacing` | 0 to 4 | Omitted | Increase in spacing at high speed. |
| `followStroke` | -1 to 1 | Omitted | Multiplier for the stroke direction angle. |
| `pencilAzimuth` | Boolean | Omitted | Use imported Pencil rotation behaviour when set. |
| `pencilRoll` | Boolean | Omitted | Add barrel roll in imported azimuth mode. |
| `strokeRotationJitter` | Boolean | Omitted | Rotate the whole stroke by a random angle. |
| `flipX` | Boolean | Omitted | Override randomFlip horizontally. |
| `flipY` | Boolean | Omitted | Override randomFlip vertically. |
| `countJittersDown` | Boolean | Omitted | Subtract rather than add the stamp count variation. |
| `speedUsesFullRange` | Boolean | Omitted | Map positive speed dynamics over the full response range. |
| `fixedGrainOffset` | Boolean | Omitted | Start each stroke's moving grain at the origin. |

## Import information

If supplied, include substitutions, adjustments and omittedSettings.

| Setting | Range or values | Default | Effect |
| --- | --- | --- | --- |
| `substitutions` | Up to 6 strings of up to 160 characters | [] | Visible substitutions recorded during import. |
| `adjustments` | Up to 12 strings of up to 160 characters | Omitted | Conversion notes shown in Brush Studio. |
| `omittedSettings` | 0 to 1024 | Omitted | Number of settings omitted during import. |
| `omittedGroups` | Up to 8 strings of up to 64 characters | Omitted | Groups omitted during import. |
