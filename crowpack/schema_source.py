"""Regenerate the editor schema and brush reference with python -m crowpack.schema_source."""

import json
from pathlib import Path


def obj(properties, required=(), **rules):
    return {"type": "object", "properties": properties, **({"required": list(required)} if required else {}), **rules}


def array(items, minimum=0, maximum=None, **rules):
    return {"type": "array", "items": items, "minItems": minimum,
            **({"maxItems": maximum} if maximum is not None else {}), **rules}


def string(limit=None, **rules):
    return {"type": "string", **({"maxLength": limit} if limit else {}), **rules}


def number(low=None, high=None, *, integer=False, **rules):
    return {"type": "integer" if integer else "number", **({"minimum": low} if low is not None else {}),
            **({"maximum": high} if high is not None else {}), **rules}


def choice(*values):
    return {"enum": list(values)}


def ref(name):
    return {"$ref": "#/$defs/" + name}


def describe(rule, text):
    return {**rule, "description": text}


BOOL = {"type": "boolean"}
PATH = string(minLength=1, description="File path relative to the pack root.")
COLOUR = string(pattern=r"^#[a-fA-F0-9]{6}$", description="An RGB colour in #RRGGBB notation.")
UNIT = number(0, 1)
SIGNED = number(-1, 1)
VERSION = string(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$", description="Version in major.minor.patch form.")
BLENDS = ("normal multiply darken colorBurn linearBurn darkerColor lighten screen colorDodge add lighterColor "
          "overlay softLight hardLight vividLight linearLight pinLight hardMix difference exclusion subtract divide "
          "hue saturation color luminosity").split()
CATEGORY = choice(*"fashion sketch-ink paint texture botanical nature people comics lettering ornament architecture craft effects colour templates tools other".split())
ITEM_ID = string(pattern=r"^[a-z0-9][a-z0-9-]{0,59}$", description="Permanent identifier unique within this kind.")
NAME = string(40, description="Name shown to the artist.")
CONTROL_ID = string(pattern=r"^[a-z][a-zA-Z0-9]{0,15}$")
FORMULA = string(2000, minLength=1, description="A CrowDraw formula evaluated with the generator's variables.")
STOPS = describe(array(obj({
    "at": describe(UNIT, "Position along the gradient from 0 to 1."),
    "colour": COLOUR,
}, ("at", "colour")), 2, 12), "Two to twelve stops in position order.")

DYNAMICS = {
    "minOpacity": (UNIT, None, "Lower limit of the opacity slider."),
    "maxOpacity": (UNIT, None, "Upper opacity limit, at least minOpacity."),
    "pencilTaperSize": (UNIT, None, "Pencil-only override for taper size."),
    "pencilTaperOpacity": (UNIT, None, "Pencil-only override for taper opacity."),
    "longitudinalScatter": (number(0, 20), None, "Random offset along the stroke, in dab diameters."),
    "speedSpacing": (number(0, 4), None, "Increase in spacing at high speed."),
    "followStroke": (SIGNED, None, "Multiplier for the stroke direction angle."),
    "pencilAzimuth": (BOOL, None, "Use imported Pencil rotation behaviour when set."),
    "pencilRoll": (BOOL, None, "Add barrel roll in imported azimuth mode."),
    "strokeRotationJitter": (BOOL, None, "Rotate the whole stroke by a random angle."),
    "flipX": (BOOL, None, "Override randomFlip horizontally."),
    "flipY": (BOOL, None, "Override randomFlip vertically."),
    "countJittersDown": (BOOL, None, "Subtract rather than add the stamp count variation."),
    "speedUsesFullRange": (BOOL, None, "Map positive speed dynamics over the full response range."),
    "fixedGrainOffset": (BOOL, None, "Start each stroke's moving grain at the origin."),
}
INFO = {
    "substitutions": (array(string(160), 0, 6), [], "Visible substitutions recorded during import."),
    "adjustments": (array(string(160), 0, 12), None, "Conversion notes shown in Brush Studio."),
    "omittedSettings": (number(0, 1024, integer=True), None, "Number of settings omitted during import."),
    "omittedGroups": (array(string(64), 0, 8), None, "Groups omitted during import."),
}

BRUSH = {
    "category": (string(40), "Custom", "Category assigned to the brush."),
    "author": (string(80), "CrowDraw", "Author shown in Brush Studio."),
    "isBuiltin": (BOOL, False, "Marks a stock preset in the app."),
    "shapeTexture": (PATH, None, "Tip PNG path or stock shape name. Omit for a procedural tip."),
    "tip": (choice("round", "square"), "round", "Procedural tip shape."),
    "tipStyle": (choice("tint", "shaded", "colour"), "tint", "Use the drawing colour, light it with green-channel shading, or use the tip's own RGBA."),
    "tipFrames": (number(1, 16, integer=True), 1, "Number of square frames across the tip strip."),
    "tipOrder": (choice("random", "sequence"), "random", "Choose frames at random or cycle from the first frame."),
    "hardness": (UNIT, 1, "Fraction of the round tip with a solid centre."),
    "roundness": (number(0.01, 1), 1, "Tip height as a fraction of its width."),
    "shapeAngle": (number(-360, 360), 0, "Base tip angle in degrees."),
    "rotationMode": (choice("fixed", "followStroke", "azimuth", "random"), "fixed", "Set the orientation from the canvas, stroke, Pencil or random angle."),
    "startsAlongStroke": (BOOL, None, "Orient the first dab once the stroke direction is known."),
    "bendsAlongStroke": (BOOL, None, "Bend each repeat along the stroke. Older versions of CrowDraw lay straight pieces."),
    "rotationJitter": (UNIT, 0, "Random rotation up to 180 degrees either way at full strength."),
    "shapeInvert": (BOOL, False, "Invert the coverage of a textured tip."),
    "randomFlip": (BOOL, False, "Randomly mirror the tip on each axis."),
    "stampCount": (number(1, 16, integer=True), 1, "Number of impressions at each dab position."),
    "stampCountJitter": (UNIT, 0, "Random variation in the number of impressions."),
    "grainTexture": (PATH, None, "Greyscale grain PNG path or stock grain name."),
    "grainMode": (choice("moving", "texturized"), "texturized", "Carry the grain with each dab or anchor it to the canvas."),
    "grainScale": (number(0.01, 20), 1, "Scale of the grain tile."),
    "grainDepth": (UNIT, 1, "Strength of the grain's effect."),
    "grainContrast": (number(0, 5), 1, "Contrast of the grain."),
    "grainBrightness": (SIGNED, 0, "Lighten or darken the grain."),
    "grainRandomOffset": (BOOL, False, "Give each moving grain impression a random offset."),
    "grainBlend": (choice("multiply", "height"), "multiply", "Multiply coverage by the grain or treat it as paper height."),
    "grainFollowsSize": (BOOL, False, "Express moving grain scale relative to the dab diameter."),
    "spacing": (number(0.005, 10), 0.08, "Distance between dabs, as a fraction of the diameter."),
    "spacingJitter": (UNIT, 0, "Random variation in spacing."),
    "scatter": (number(0, 20), 0, "Sideways scatter in dab diameters."),
    "streamline": (UNIT, 0.25, "Smooth the input into a flowing path."),
    "stabilization": (UNIT, 0, "Average incoming points to steady the stroke."),
    "accumulation": (choice("over", "max"), "over", "Build up overlapping dabs or keep maximum coverage."),
    "falloff": (UNIT, 0, "Fade the stroke as distance increases."),
    "pixelSnap": (BOOL, False, "Snap dabs to whole pixels and use hard edges."),
    "taperStart": (number(0, 20), 0, "Touch stroke start taper in dab diameters."),
    "taperEnd": (number(0, 20), 0, "Touch stroke end taper in dab diameters."),
    "pencilTaperStart": (number(0, 20), 0, "Pencil stroke start taper in dab diameters."),
    "pencilTaperEnd": (number(0, 20), 0, "Pencil stroke end taper in dab diameters."),
    "taperSize": (UNIT, 1, "How much the taper narrows the tip."),
    "taperOpacity": (UNIT, 0, "How much the taper fades the tip."),
    "pencilTaper": (BOOL, False, "Use touch taper lengths on Pencil strokes when both Pencil lengths are zero."),
    "minSize": (number(0.1, 2000), 1, "Smallest brush diameter in pixels."),
    "maxSize": (number(0.6, 4000), 120, "Largest brush diameter in pixels, at least minSize + 0.5."),
    "defaultSize": (UNIT, 0.25, "Initial size slider position."),
    "defaultOpacity": (number(0.01, 1), 1, "Initial opacity slider position."),
    "flow": (UNIT, 1, "Amount of paint deposited by each dab."),
    "pressureSize": (SIGNED, 0.8, "How pressure changes the dab diameter."),
    "pressureOpacity": (SIGNED, 0, "How pressure changes opacity."),
    "pressureFlow": (SIGNED, 0, "How pressure changes paint deposition."),
    "pressureHardness": (UNIT, 0, "Soften the procedural edge at lighter pressure."),
    "pressureGamma": (number(0.1, 5), 1, "Exponent applied to pressure before brush dynamics."),
    "tiltSize": (SIGNED, 0, "How Pencil tilt changes the dab diameter."),
    "tiltOpacity": (UNIT, 0, "How much Pencil tilt reduces opacity."),
    "tiltFlatten": (UNIT, 0, "How much Pencil tilt widens and flattens the dab along its azimuth."),
    "speedSize": (SIGNED, 0, "How speed changes dab diameter."),
    "speedOpacity": (SIGNED, 0, "How speed changes opacity."),
    "sizeJitter": (UNIT, 0, "Random variation in dab diameter."),
    "opacityJitter": (UNIT, 0, "Random reduction in dab opacity."),
    "hueJitter": (UNIT, 0, "Random hue variation per dab."),
    "saturationJitter": (UNIT, 0, "Random saturation variation per dab."),
    "brightnessJitter": (UNIT, 0, "Random brightness variation per dab."),
    "strokeHueJitter": (UNIT, 0, "Random hue variation per stroke."),
    "strokeSaturationJitter": (UNIT, 0, "Random saturation variation per stroke."),
    "strokeBrightnessJitter": (UNIT, 0, "Random brightness variation per stroke."),
    "wetMix": (BOOL, False, "Pick up and mix paint already on the canvas."),
    "dilution": (UNIT, 0, "Water added to wet paint."),
    "charge": (UNIT, 1, "Fresh paint carried by the wet brush."),
    "pull": (UNIT, 0.5, "How much existing paint the wet brush drags."),
    "attack": (UNIT, 0.8, "Amount of wet paint deposited per dab."),
    "grade": (UNIT, 0, "How much pressure replenishes fresh paint."),
    "wetnessJitter": (UNIT, 0, "Random variation in wetness per dab."),
    "smudgeCarry": (UNIT, 0.25, "How far the smudge brush carries paint."),
    "blendMode": (choice(*range(len(BLENDS))), 0, "Brush blend mode as a numeric index. See the index below."),
    "edgeWidth": (number(0, 0.25), None, "Width of the stroke edge as a fraction of the initial diameter."),
    "edgeInterior": (choice("paper", "clear", "brushColour"), "paper", "Fill of the outlined stroke interior."),
    "edgeBurn": (UNIT, 0.6, "Darkening applied to the stroke edge."),
    "edgeStyle": (choice("smooth", "grit", "broken", "flick"), "smooth", "Texture along the stroke edge."),
    "importedDynamics": (ref("importedDynamics"), None, "Optional controls for imported brush dynamics."),
    "importedInfo": (ref("importedInfo"), None, "Optional details of a brush conversion."),
    "notes": (string(2000), "", "Notes shown in Brush Studio."),
    "created": (number(), None, "Creation date in seconds since 1 January 2001 UTC."),
}


def properties(fields):
    return {key: {**rules, "description": desc, **({"default": default} if default is not None else {})}
            for key, (rules, default, desc) in fields.items()}


ADJUST = choice(*("hueSaturationBrightness colorBalance curves gradientMap gaussianBlur motionBlur perspectiveBlur "
                  "sharpen noise bloom glitch halftone chromaticAberration invert posterize threshold vignette").split())
curve = array(array(UNIT, 2, 2), 2, 16)
STEP = obj({
    "adjust": ADJUST, "amount": UNIT, "hue": SIGNED, "saturation": SIGNED, "brightness": SIGNED,
    **{key: array(SIGNED, 3, 3) for key in ("shadows", "midtones", "highlights")},
    "preserveLuminosity": BOOL, **{k: curve for k in ("master", "red", "green", "blue")},
    "gradient": STOPS, "angle": number(),
    "noiseStyle": number(0, 2, integer=True), "noiseColor": BOOL,
    **{k: UNIT for k in ("noiseScale", "noiseOctaves", "noiseTurbulence", "bloomTransition", "bloomSize",
                         "bloomBurn", "vignetteSize", "vignetteSoftness", "chromaticFalloff")},
    "glitchStyle": number(0, 3, integer=True), "halftoneStyle": number(0, 2, integer=True),
}, ("adjust",))
LAYER = obj({
    "name": string(description="Name of the layer shown in the Layers panel."),
    "svg": describe(PATH, "SVG fitted to the canvas."),
    "image": describe(PATH, "PNG fitted to the canvas."),
    "opacity": describe(UNIT, "Layer opacity."),
    "blend": describe(choice(*BLENDS), "Blend mode for the layer."),
    "locked": describe(BOOL, "Lock the layer for drawing."),
    "reference": describe(BOOL, "Use this layer as the template reference."),
    "vector": describe(BOOL, "Keep the SVG editable."),
}, ("name",), **{"not": {"required": ["svg", "image"]}})
CONTROL = obj({
    "id": describe(CONTROL_ID, "Variable name used in formulas."),
    "name": string(description="Slider label shown to the artist."),
    "min": number(description="Smallest control value."),
    "max": number(description="Largest control value."),
    "default": number(description="Initial value, between min and max."),
    "step": number(exclusiveMinimum=0, description="Optional slider increment."),
}, ("id", "name", "min", "max", "default"))
GEN_PATH = obj({
    "repeat": describe(FORMULA, "Number of copies. Defaults to 1."),
    "points": describe(FORMULA, "Number of points per copy, from 2 to 5000."),
    "closed": describe(BOOL, "Join the final point to the first."),
    "fill": describe(BOOL, "Fill the interior of the path."),
    "smooth": describe(BOOL, "Draw a smooth curve through the points. Defaults to true."),
    "let": {"type": "array", "description": "Intermediate values declared as ordered name and formula pairs.", "maxItems": 64,
            "items": {"type": "array", "prefixItems": [
                string(maxLength=64, pattern=r"^[a-zA-Z_][a-zA-Z0-9_]*$"), FORMULA], "minItems": 2, "maxItems": 2}},
    "x": describe(FORMULA, "Horizontal point coordinate in the drawing area."),
    "y": describe(FORMULA, "Vertical point coordinate, increasing downwards."),
    "width": describe(FORMULA, "Line width multiplier evaluated at the start of each copy."),
    "when": describe(FORMULA, "Draw the copy when this expression is nonzero."),
}, ("points", "x", "y"))
KINDS = {
    "brushes": (properties(BRUSH), (), "A brush preset with optional tip and grain files."),
    "patterns": ({"image": describe(PATH, "Seamless PNG tile."),
                  "colours": describe(array(COLOUR, 2, 4), "Tone map colours, starting with the background."),
                  "material": describe(BOOL, "Show this pattern under Materials.")}, ("image",), "A repeating pattern or material."),
    "palettes": ({"colours": array(COLOUR, 2, 30)}, ("colours",), "An ordered set of swatches."),
    "gradients": ({"stops": STOPS}, ("stops",), "An ordered gradient map."),
    "shapes": ({"svg": PATH, "tint": BOOL}, ("svg",), "An editable vector drawing."),
    "stickers": ({"image": PATH}, ("image",), "A PNG with transparency."),
    "templates": ({"width": number(16, 16384, integer=True, description="Canvas width in pixels."),
                   "height": number(16, 16384, integer=True, description="Canvas height in pixels."),
                   "dpi": number(exclusiveMinimum=0, description="Print resolution in dots per inch."),
                   "background": describe(COLOUR, "Canvas background colour."),
                   "layers": describe(array(LAYER, 1, 24), "Layers in bottom-to-top order.")},
                  ("width", "height", "layers"), "A canvas with layers in bottom-to-top order."),
    "looks": ({"steps": array(STEP, 1, 8)}, ("steps",), "A sequence of adjustments applied as one edit."),
    "generators": ({"controls": array(CONTROL, 0, 8), "paths": array(GEN_PATH, 0, 16)},
                   ("controls", "paths"), "A parameterised drawing defined by formulas."),
    "prompts": ({"text": string(160), "aspect": choice("square", "portrait", "landscape")},
                ("text",), "A drawing idea."),
}
DEFS = {kind: obj({"id": ITEM_ID, "name": NAME, **props}, ("id", "name", *required), description=desc)
        for kind, (props, required, desc) in KINDS.items()}
DEFS.update({"importedDynamics": obj(properties(DYNAMICS)),
             "importedInfo": obj(properties(INFO), ("substitutions", "adjustments", "omittedSettings"))})
SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "CrowDraw pack manifest",
    "description": "The pack.json file at the root of a format 1 CrowDraw pack.",
    **obj({
        "format": {"const": "com.crowtech.crowdraw.pack", "description": "CrowDraw's pack format identifier."},
        "formatVersion": {"type": "integer", "const": 1, "description": "Pack format version."},
        "id": string(pattern=r"^[a-z0-9][a-z0-9-]{1,29}\.[a-z0-9][a-z0-9-]{1,49}$",
                     description="Permanent publisher.pack identifier. Crow Tech reserves crowdraw."),
        "version": VERSION, "name": NAME,
        "summary": string(120, description="One-line description for the pack catalogue."),
        "description": string(2000, description="Long description for the pack page."),
        "author": obj({"name": string(), "url": string()}, ("name",), description="Name and optional website of the author."),
        "licence": string(minLength=1, description="An SPDX licence identifier or CrowDraw-Pack-1.0."),
        "minAppVersion": VERSION, "category": CATEGORY,
        "tags": array(string(), description="Search tags for the catalogue."),
        "cover": string(minLength=1, description="Optional 3:2 PNG cover, at least 900 by 600 pixels."),
        "part": array(choice(*KINDS), 1, len(KINDS), uniqueItems=True,
                      description="The kinds this file holds, when it is a part of the pack. The build tool writes it."),
        "contents": obj({kind: array(ref(kind), 0, 400) for kind in KINDS}, description="Items grouped by kind."),
    }, ("format", "formatVersion", "id", "version", "name", "licence", "contents")),
    "$defs": DEFS,
}


def brush_reference():
    def limits(key, rule):
        if key == "maxSize":
            return "minSize + 0.5 to 4000"
        if "enum" in rule:
            return " / ".join(map(str, rule["enum"])) if key != "blendMode" else f"0 to {len(BLENDS) - 1}"
        if "minimum" in rule:
            return f'{rule["minimum"]} to {rule["maximum"]}'
        if "maxLength" in rule:
            return f'Up to {rule["maxLength"]} characters'
        if "$ref" in rule:
            return "Object"
        if rule["type"] == "array":
            return f'Up to {rule["maxItems"]} strings of up to {rule["items"]["maxLength"]} characters'
        return {"boolean": "Boolean", "string": "File path or stock name", "number": "Finite number"}[rule["type"]]

    def table(fields):
        rows = ["| Setting | Range or values | Default | Effect |", "| --- | --- | --- | --- |"]
        rows.extend(f'| `{key}` | {limits(key, rule)} | {json.dumps(default) if default is not None else "Omitted"} | {desc} |'
                    for key, (rule, default, desc) in fields.items())
        return "\n".join(rows)

    identity = "| `id` | 1 to 60 lower-case letters, digits or hyphens, starting with a letter or digit | Required | Permanent identifier. |\n"
    identity += "| `name` | Up to 40 characters | Required | Name shown to the artist. |\n"
    lines = table(BRUSH).split("\n", 2)
    return ("# Brush settings\n\nOmit a setting to use its default. Ranges are inclusive.\n"
            "The edge defaults apply when edgeWidth is greater than zero.\n\n"
            + "\n".join(lines[:2]) + "\n" + identity + lines[2] +
            "\n\n## Blend mode indices\n\n" + ", ".join(f"{i} `{name}`" for i, name in enumerate(BLENDS)) +
            "\n\n## Imported dynamics\n\n" + table(DYNAMICS) +
            "\n\n## Import information\n\nIf supplied, include substitutions, adjustments and omittedSettings.\n\n"
            + table(INFO) + "\n")


if __name__ == "__main__":
    root = Path(__file__).parent
    (root / "schema/crowpack.schema.json").write_text(json.dumps(SCHEMA, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (root / "brush_fields.md").write_text(brush_reference(), encoding="utf-8")
