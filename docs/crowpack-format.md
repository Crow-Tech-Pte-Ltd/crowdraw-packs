# CrowDraw packs (`.crowpack`), format 1

A pack adds things to CrowDraw: brushes, patterns, palettes, gradients, shapes, stickers, templates, looks, generators
and drawing prompts. Packs are **data only**. They hold settings, images, SVG drawings and formulas, never code that
runs outside CrowDraw's own drawing tools, so a pack can't read your artwork, use the network or change the app.

- Extension `.crowpack`, type `com.crowtech.crowdraw.pack`, MIME `application/x-crowdraw-pack`.
- Requires CrowDraw 2.8.0.
- Anyone may make, share and publish packs. The tools and examples are open source.

## The file

A ZIP archive with `pack.json` at its root and the files it names. Entries are stored or deflated. Encryption, ZIP64,
symbolic links, absolute paths and `..` are refused. Files that `pack.json` doesn't name are ignored.

| Limit | Value |
|---|---|
| Archive | 64 MB, 128 MB unpacked, 2,000 entries, 16 MB per entry |
| `pack.json` | 2 MB, UTF-8 |
| Items | 400 of each kind |
| Images | PNG, 8 bits per channel. Brush tips and grains up to 2048 × 2048, a strip of tips up to 16,777,216 pixels in total, patterns up to 2048 × 2048, stickers and template layers up to 4096 × 4096 |
| SVG | 4 MB each, no DOCTYPE, entities, scripts, external links or fonts |

CrowDraw refuses a pack that breaks the archive rules. It skips a single item it can't read and says so.

## `pack.json`

```json
{
  "format": "com.crowtech.crowdraw.pack",
  "formatVersion": 1,
  "id": "yourname.garden-inks",
  "version": "1.0.0",
  "name": "Garden inks",
  "summary": "Twelve leafy ink brushes and two palettes.",
  "description": "A longer text shown on the pack's page.",
  "author": { "name": "Your Name", "url": "https://example.com" },
  "licence": "CC-BY-4.0",
  "minAppVersion": "2.8.0",
  "category": "botanical",
  "tags": ["ink", "leaves"],
  "cover": "cover.png",
  "contents": { "brushes": [], "palettes": [] }
}
```

| Field | Rule |
|---|---|
| `id` | `publisher.pack`, lower-case letters, digits and hyphens: `^[a-z0-9][a-z0-9-]{1,29}\.[a-z0-9][a-z0-9-]{1,49}$`. Never change it. `crowdraw.` is reserved for Crow Tech |
| `version` | `major.minor.patch`. A higher version replaces the installed one |
| `name`, `summary`, `description` | up to 40, 120 and 2,000 characters |
| `licence` | an SPDX id (`CC0-1.0`, `CC-BY-4.0`…) or `CrowDraw-Pack-1.0` |
| `category` | `fashion`, `sketch-ink`, `paint`, `texture`, `botanical`, `nature`, `people`, `comics`, `lettering`, `ornament`, `architecture`, `craft`, `effects`, `colour`, `templates`, `tools` or `other` |
| `cover` | optional PNG, 3:2, at least 900 × 600 |

Every item has an `id` (`^[a-z0-9][a-z0-9-]{0,59}$`, unique within its kind, never changed) and a `name` (up to 40
characters). File paths are relative to the archive root. Colours are `"#RRGGBB"`.

Unknown keys are ignored, so a later format can add to this one. A pack whose `formatVersion` is higher than the app
knows is refused with a message to update CrowDraw.

## Brushes

`contents.brushes[]`. Leave out whatever you don't change: every setting has a default. The names are the ones in
Brush Studio and in exported `.crowbrush` files.

```json
{
  "id": "running-stitch", "name": "Running stitch",
  "shapeTexture": "tips/running-stitch.png",
  "tipStyle": "shaded", "tipFrames": 4, "tipOrder": "random",
  "rotationMode": "followStroke", "startsAlongStroke": true,
  "minSize": 6, "maxSize": 120, "defaultSize": 0.4,
  "spacing": 0.5, "pressureSize": 0,
  "notes": "Dashes of twisted thread."
}
```

- `shapeTexture`, `grainTexture`: a PNG in the pack, or the name of a texture built into CrowDraw
  (`"shape-pencil"`, `"grain-canvas"`…).
- **Tips** are square. `tipStyle` says how the PNG is read:
  - `"tint"` (default): greyscale, white is ink, painted in the artist's colour.
  - `"shaded"`: red is coverage, green is coverage × light ÷ 2 (0.5 of the coverage leaves the colour as it is, less
    darkens it, more moves it towards white). Takes the artist's colour and keeps highlights and shadows.
  - `"colour"`: an RGBA picture painted in its own colours. Dry brushes only.
- `tipFrames` (1 to 16, default 1): the PNG is a horizontal strip of that many square tips. `tipOrder` is `"random"`
  (default) or `"sequence"`, which plays them in order from the start of each stroke. CrowDraw draws a strip at up to 4 megapixels, so 16
  tips of 512 px or 4 of 1024 px keep every detail.
- **Grains** are greyscale tiles that repeat without a seam. White lets paint through.
- A tip that repeats along a line (stitches, chains, lace) uses `rotationMode: "followStroke"`,
  `startsAlongStroke: true`, `pressureSize: 0`, and a `spacing` equal to its repeat ÷ tip width.
- `bendsAlongStroke: true` bends such a tip along the stroke: rails stay smooth, repeats keep their length along the middle, and
  a corner is mitred. Set it on every trim that runs on without a break (stitching, zips, ribbon, lace, knit, piping, borders). Leave it out where
  each repeat is a thing of its own (buttons, beads, leaves, chain links). It needs a tip and `rotationMode: "followStroke"`, and does nothing with
  `rotationJitter`, `tiltFlatten`, `wetMix` or `pixelSnap`. CrowDraw 2.8.0 doesn't know it and lays straight pieces, so `minAppVersion` can stay
  `2.8.0`.

## Patterns

`contents.patterns[]`: `{ "id", "name", "image", "colours" }`. The PNG tiles without a seam.

- With `colours` (2 to 4), the PNG is a tone map the artist can recolour: `colours[0]` is the background and red, green
  and blue are the coverage of `colours[1]`, `[2]` and `[3]`. The three channels of a pixel add up to 255 at most.
- Without `colours`, the picture is painted as it is. That suits materials such as denim, gold leaf or marble.

`"material": true` lists it under Materials.

## Palettes and gradients

- `contents.palettes[]`: `{ "id", "name", "colours": ["#0B132B", …] }`, 2 to 30 colours.
- `contents.gradients[]`: `{ "id", "name", "stops": [{ "at": 0, "colour": "#0B132B" }, …] }`, 2 to 12 stops. They appear
  in Adjustments › Gradient map.

## Shapes and stickers

- `contents.shapes[]`: `{ "id", "name", "svg": "shapes/bow.svg" }`. Placed as editable vector objects.
  `"tint": true` paints black parts in the current colour. A drawing has at most 5,000 objects and 200,000 points. An SVG that
  holds a picture is placed as pixels, without tint.
- `contents.stickers[]`: `{ "id", "name", "image": "stickers/button.png" }`. A PNG, usually with transparency, placed as pixels.

## Templates

`contents.templates[]` start a new canvas.

```json
{
  "id": "croquis-front", "name": "Croquis, front", "width": 2400, "height": 3200, "dpi": 300,
  "background": "#FFFFFF",
  "layers": [
    { "name": "Figure", "svg": "templates/croquis-front.svg", "opacity": 0.4, "locked": true },
    { "name": "Design" }
  ]
}
```

Layers go from the bottom up, 1 to 24 of them. Each has at most one of `svg` or `image`, fitted to the canvas. A layer
with neither is empty. `opacity` 0 to 1, `blend` a CrowDraw blend mode name, `locked`, `reference` (at most one) and
`vector` (keep the SVG editable). The last unlocked layer is the active one. `width` and `height` are 16 to 16,384 px, `dpi`
is 264 if left out.

Fills and the magic wand use the `reference` layer's lines instead of the active layer's. Set it for line art people colour in, not for
a guide they draw over: fills would then ignore their own lines.

## Looks

`contents.looks[]` run several adjustments as one step.

```json
{ "id": "faded-print", "name": "Faded print", "steps": [
  { "adjust": "curves", "master": [[0, 0.08], [1, 0.94]] },
  { "adjust": "gradientMap", "amount": 0.25, "gradient": [{ "at": 0, "colour": "#2B1B3D" }, { "at": 1, "colour": "#FFE9C9" }] },
  { "adjust": "noise", "amount": 0.12, "noiseScale": 0.1 }
] }
```

One to eight steps. `adjust` is one of `hueSaturationBrightness`, `colorBalance`, `curves`, `gradientMap`,
`gaussianBlur`, `motionBlur`, `perspectiveBlur`, `sharpen`, `noise`, `bloom`, `glitch`, `halftone`,
`chromaticAberration`, `invert`, `posterize`, `threshold` or `vignette`. The other keys are that adjustment's settings (`angle` on
`perspectiveBlur` or `chromaticAberration` makes it directional):

| Keys | Range |
|---|---|
| `amount` | 0 to 1 |
| `hue`, `saturation`, `brightness` | -1 to 1 |
| `shadows`, `midtones`, `highlights` (colour balance: cyan–red, magenta–green, yellow–blue), `preserveLuminosity` | three numbers -1 to 1, boolean |
| `master`, `red`, `green`, `blue` (curves) | 2 to 16 points `[x, y]`, 0 to 1 |
| `gradient` | stops as above |
| `angle` | degrees |
| `noiseStyle`, `noiseScale`, `noiseOctaves`, `noiseTurbulence`, `noiseColor` | 0 to 2, 0 to 1, 0 to 1, 0 to 1, boolean |
| `bloomTransition`, `bloomSize`, `bloomBurn`, `vignetteSize`, `vignetteSoftness`, `chromaticFalloff` | 0 to 1 |
| `glitchStyle`, `halftoneStyle` | 0 to 3, 0 to 2 |

## Generators

`contents.generators[]` draw with formulas. The artist moves the sliders, sees the result and adds it to the canvas as
vector lines.

```json
{
  "id": "rosette", "name": "Rosette",
  "controls": [
    { "id": "petals", "name": "Petals", "min": 3, "max": 24, "default": 8, "step": 1 },
    { "id": "depth", "name": "Depth", "min": 0, "max": 0.6, "default": 0.25 },
    { "id": "rings", "name": "Rings", "min": 1, "max": 12, "default": 5, "step": 1 }
  ],
  "paths": [
    { "repeat": "rings", "points": "petals * 24", "closed": true,
      "let": [["r", "(i + 1) / rings * (1 - depth * (0.5 + 0.5 * cos(petals * t * tau)))"]],
      "x": "r * cos(t * tau)", "y": "r * sin(t * tau)", "width": "1" }
  ]
}
```

- Up to 8 `controls`: `id` (`^[a-z][a-zA-Z0-9]{0,15}$`), `name`, `min`, `max`, `default`, optional `step`.
- Up to 16 `paths`. For each, `repeat` (default 1, up to 2,000) copies are drawn, each through `points` (2 to 5,000)
  points. A drawing has at most 60,000 points.
- `x` and `y` place a point. The centre is 0, 0 and the shorter side of the drawing area runs from -1 to 1, y downwards.
- `width` (default 1) scales the artist's line width and `when` (default 1) leaves a copy out when it is 0. They are
  worked out once per copy, with `t` = 0.
- `closed` joins the ends, `fill` fills the shape, `smooth` (default true) draws curves through the points, false draws
  straight lines.
- `let` names intermediate values, in order, worked out for every point.
- A point that isn't a finite number breaks the line there.

Formulas have `+ - * / % ^`, brackets, comparisons (`< <= > >= == !=`, 1 or 0), `a ? b : c` and these names:

| Names | Meaning |
|---|---|
| `t` | position along the path, 0 to 1 (a closed path stops one step short of 1) |
| `p`, `i`, `n` | point number, copy number, number of copies, from 0 |
| `pi`, `tau`, `e`, `phi` | constants |
| `seed` | changes with the artist's Shuffle button |
| `sin cos tan asin acos atan atan2 sinh cosh tanh` | radians |
| `sqrt abs sign floor ceil round fract exp log pow hypot min max mod` | `mod` is never negative for a positive divisor |
| `clamp(x, a, b) mix(a, b, u) step(edge, x) smoothstep(a, b, x)` | as in shaders |
| `rand(x)`, `noise(x)`, `noise(x, y)` | repeatable: 0 to 1, smooth -1 to 1; both depend on `seed` |

`^` binds tighter than a leading minus and to the right: `-2 ^ 2` is -4. All comparisons have the same precedence, below `+` and `-`, and
read from left to right. `%` keeps the sign of its left side (`-5 % 3` is -2), `mod(-5, 3)` is 1, `round(-2.5)` is -3 and `mix(a, b, u)` is
`a + (b - a) * u`. A formula is at most 2,000 characters
and 64 levels deep: brackets, function arguments, signs, powers and choices inside one another each count as one.

`repeat` can use the controls and constants. `points` can also use `i`, `n` and the names in `let` (up to 64). `repeat` may be 0. A filled path has no
outline. The first `seed` is 0. A drawing becomes at most 2,000 objects: more than 60 copies of a path are joined, one object for each line
width. A drawing that goes over a limit isn't cut short: the artist sees a message.

`rand(x)` is defined so every reader draws the same picture: take `h = mix64(bits(x + 0.0) ^ mix64(seed))`, where `bits`
is the IEEE 754 double as a 64-bit integer (0 for -0), `seed` a 64-bit integer and `mix64` SplitMix64's finaliser
(`z += 0x9E3779B97F4A7C15; z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9; z = (z ^ z >> 27) * 0x94D049BB133111EB; z ^= z >> 31`,
modulo 2^64), and return `(h >> 11) / 2^53`. `noise(x)` mixes `rand(k) * 2 - 1` at the two whole numbers around `x`
with `u * u * (3 - 2 * u)`. `noise(x, y)` does the same over four corners, whose value is `rand(kx + ky * 57.31) * 2 - 1`.

## Prompts

`contents.prompts[]`: `{ "id", "name", "text", "aspect": "portrait" }`. Text up to 160 characters. They join the Drawing
idea card. `aspect` is `square`, `portrait` or `landscape`.

## Parts

A pack with two or more kinds of items can also be had in parts. A part is all of its items of one kind, for someone who wants
only its brushes, for example. `python3 -m crowpack build garden --only brushes -o garden-brushes.crowpack` makes one, from a
pack's folder or from the built pack.

A part is an ordinary `.crowpack` with the pack's own `id`, `version`, name, author, licence and cover, and only what it holds:

```json
{ "id": "yourname.garden-inks", "version": "1.0.0", "minAppVersion": "2.9.0", "part": ["brushes"], "contents": { "brushes": [] } }
```

- `part` names the kinds in `contents`, and only those. The tool writes it. A whole pack doesn't have it.
- `minAppVersion` is at least `2.9.0`. CrowDraw 2.8.0 doesn't know parts: it would put one in place of the whole pack, so this
  makes it ask for an update instead. The whole pack works in 2.8.0 as before.
- A part holds the files its items use, byte for byte as they are in the whole pack. The same pack gives the same part every time.

Parts of a pack join into one installed pack. A part replaces the items of its own kinds and leaves the rest, so opening one over
the whole pack loses nothing. A whole pack replaces everything. Parts of different versions can meet when they come from files. The pack then counts
as the oldest of them until the others are updated. A file older than anything that is installed of its pack is refused.

## The catalogue

CrowDraw's own library is a static site at `https://packs.crow.sg/v1/`.

- `catalogue.signed`: the first line is `<key id> <base64 ML-DSA-87 signature>`, the rest is the catalogue JSON, byte for
  byte what was signed. The app refuses a catalogue it can't verify and keeps the last good one.
- `catalogue.json`: the same JSON without the signature line, for websites.
- `packs/<id>/<version>/pack.zip`: the `.crowpack`. Published versions never change.
- `packs/<id>/<version>/parts/<kind>.zip`: its items of one kind, for packs with two or more kinds.
- `packs/<id>/<version>/cover.webp` and `previews/<kind>/<item id>.webp`.

```json
{
  "format": 1, "generated": "2026-12-31T08:00:00Z",
  "packs": [{
    "id": "crowdraw.topstitching", "version": "1.0.0", "name": "Topstitching", "summary": "…", "description": "…",
    "author": { "name": "Crow Tech" }, "licence": "CrowDraw-Pack-1.0", "category": "fashion", "tags": ["stitch"],
    "minAppVersion": "2.8.0", "added": "2026-12-31", "updated": "2026-12-31", "featured": true,
    "bytes": 812345, "sha512": "…",
    "items": { "brushes": [["running-stitch", "Running stitch"]], "palettes": [["threads", "Threads", "#1F3B2D #3F6B4A"]] },
    "parts": { "brushes": { "bytes": 790123, "sha512": "…" }, "palettes": { "bytes": 41234, "sha512": "…" } }
  }]
}
```

Each entry in `items` is `[id, name]`. Palettes, gradients and prompts have no preview picture and carry a third string to draw
them from: a palette's colours (`"#1F3B2D #3F6B4A"`), a gradient's stops (`"0 #1B1836 0.55 #C4574A 1 #F8E4B8"`) or a
prompt's text. Readers ignore further elements.

`parts` has the size and SHA-512 of each part. A pack of one kind doesn't have it, and readers from before 2.9.0 ignore it.

The app checks the size and SHA-512 of every download before it opens the pack.
