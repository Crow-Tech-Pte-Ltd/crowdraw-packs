# CrowDraw pack toolkit

Run the toolkit from the directory that contains `crowpack/`. It uses Python 3.9+, NumPy and Pillow.

```sh
python3 -m crowpack new garden --id studio.garden --name "Garden studies"
python3 -m crowpack check garden
python3 -m crowpack build garden -o garden.crowpack
python3 -m crowpack preview garden.crowpack -o garden-preview
python3 -m crowpack vectors
```

Edit `garden/pack.json` and the assets in the starter folder. It contains one example of every item kind. Give each item a permanent ID and reference its assets by paths from the pack root. Point your JSON editor at [the pack schema](schema/crowpack.schema.json) and use [the brush setting reference](brush_fields.md) when making brushes.

`build garden --only brushes -o garden-brushes.crowpack` makes a part (see Parts in the pack format): the pack's items of one kind, for people who want no more than that. It takes a pack's folder or a built pack, and gives the same bytes every time. Parts need CrowDraw 2.9.0.

Use `check --json` for structured errors and warnings. Validation covers the folder or the archive. A build uses only the manifest and its named assets, and prints the archive size and SHA-512. Preview output includes per-item PNGs and a contact sheet. Stock texture names have bundled, reduced-resolution swatches for offline previews.

Previews use a dry CPU brush model and a subset of SVG focused on paths, basic shapes, affine transforms, fills and strokes. Wet pickup, Pencil input smoothing, stroke edges and adjustment looks can render differently in the app. Generator previews evaluate the default controls with seed zero. Variable copy and point counts are checked at the default controls, and counts are rounded to the nearest whole number.

`python3 -m crowpack.schema_source` regenerates the schema and brush setting table from the common field definitions.
