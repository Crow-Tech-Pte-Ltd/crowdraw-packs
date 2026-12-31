# CrowDraw packs

Packs add brushes, patterns, palettes, gradients, shapes, stickers, templates, looks, generators and drawing prompts to
[CrowDraw](https://crow.sg/apps/crowdraw/), a free drawing app for iPad and iPhone. This repository has everything you need to make your own:

- [the pack format](docs/crowpack-format.md)
- `crowpack`, a small Python tool that starts, checks, builds and previews packs
- [examples](examples/) you can copy from
- the packs people have [submitted](packs/)

A pack is a zip of settings, images, SVG drawings and formulas. It never contains code, so packs are safe to share and safe to open.

## Make one without a computer

In CrowDraw, open **Packs › ··· › Make a pack**, choose your own brushes, patterns, palettes and stickers, and share the `.crowpack` file. Anyone can open it in CrowDraw.

## Make one with the tool

You need Python 3.9 or later with NumPy and Pillow.

```sh
pip install numpy pillow
python3 -m crowpack new my-pack --id yourname.my-pack --name "My pack"
# edit my-pack/pack.json and add your pictures
python3 -m crowpack check my-pack
python3 -m crowpack preview my-pack -o my-pack-preview
python3 -m crowpack build my-pack -o my-pack.crowpack
```

Send `my-pack.crowpack` to your iPad or iPhone with AirDrop or Files, and open it in CrowDraw.

To share only one kind of what is in it, add `--only brushes` to `build` (or `patterns`, `shapes`…). The [part](docs/crowpack-format.md#parts) it makes joins the rest of
the pack in CrowDraw 2.9.0 or later.

Good places to start:

- [Brush settings](crowpack/brush_fields.md), with what each one does
- [`schema/crowpack.schema.json`](crowpack/schema/crowpack.schema.json): point your editor at it for completion and checks while you type
- `examples/line-repeat`: a stitched line that joins itself along a stroke
- `examples/leaf-scatter`: a brush with four tips, so a scatter doesn't look stamped
- `examples/rosette`: a generator, which draws from a formula with sliders

## Share it with everyone

Packs in CrowDraw's own library are free for everybody. [How to submit yours](CONTRIBUTING.md).

## Licence

The tool, the format and the examples are under the [MIT licence](LICENSE). Each submitted pack keeps the licence named in its `pack.json`.
CrowDraw itself isn't open source and isn't in this repository.
