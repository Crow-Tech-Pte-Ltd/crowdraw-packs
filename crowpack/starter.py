"""Create a starter folder with one example of every item kind."""

import json
from pathlib import Path

from PIL import Image, ImageDraw

from .check import SCHEMA, Report, _validate


RESAMPLE = getattr(Image, "Resampling", Image)

SWATCHES = ["#F6F0DF", "#ABB295", "#C46B48", "#304637"]
LEAF = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
  <path d="M30 91 Q14 38 94 20 Q108 84 30 91 Z" fill="#ABB295"/>
  <path d="M23 101 Q42 72 82 33 M47 69 Q40 55 43 48 M58 57 Q70 56 79 52"
        fill="none" stroke="#304637" stroke-width="3" stroke-linecap="round"/>
</svg>
'''


def new(directory, identifier, name):
    """Create a pack folder without replacing any existing files."""
    root = Path(directory)
    manifest = {
        "format": "com.crowtech.crowdraw.pack", "formatVersion": 1, "id": identifier,
        "version": "1.0.0", "name": name, "summary": "A small set of drawing tools and examples.",
        "author": {"name": "Your name"}, "licence": "CC0-1.0", "category": "other",
        "minAppVersion": "2.8.0", "tags": [], "cover": "cover.png",
        "contents": {
            "brushes": [{"id": "ink", "name": "Ink", "hardness": .9, "minSize": 2, "defaultSize": .55}],
            "patterns": [{"id": "spots", "name": "Spots", "image": "assets/spots.png", "colours": SWATCHES}],
            "palettes": [{"id": "garden", "name": "Garden", "colours": SWATCHES}],
            "gradients": [{"id": "morning", "name": "Morning",
                           "stops": [{"at": a, "colour": c} for a, c in zip([0, .34, .65, 1], reversed(SWATCHES))]}],
            "shapes": [{"id": "leaf", "name": "Leaf", "svg": "assets/leaf.svg"}],
            "stickers": [{"id": "button", "name": "Button", "image": "assets/button.png"}],
            "templates": [{"id": "study", "name": "Leaf study", "width": 900, "height": 1200, "dpi": 150,
                           "background": SWATCHES[0], "layers": [
                               {"name": "Leaf", "svg": "assets/leaf.svg", "opacity": .5, "locked": True, "reference": True},
                               {"name": "Drawing"},
                           ]}],
            "looks": [{"id": "warm", "name": "Warm print", "steps": [
                {"adjust": "gradientMap", "amount": .55, "gradient": [
                    {"at": 0, "colour": "#4C2328"}, {"at": .65, "colour": "#C46B48"},
                    {"at": 1, "colour": "#FFE5B5"},
                ]},
            ]}],
            "generators": [{"id": "rosette", "name": "Rosette", "controls": [
                {"id": "petals", "name": "Petals", "min": 3, "max": 24, "default": 8, "step": 1}
            ], "paths": [{"points": "petals * 24", "closed": True,
                          "let": [["r", "0.72 + 0.19 * cos(petals * t * tau)"]],
                          "x": "r * cos(t * tau)", "y": "r * sin(t * tau)"}]}],
            "prompts": [{"id": "garden-study", "name": "Garden study", "text": "Draw what you find under a leaf.", "aspect": "portrait"}],
        },
    }
    report = Report()
    _validate(manifest, SCHEMA, "", report)
    if not report.ok:
        raise ValueError(f"{report.issues[0].path}: {report.issues[0].message}")
    if identifier.startswith("crowdraw."):
        raise ValueError("id: crowdraw. is reserved for Crow Tech")
    if root.is_symlink() or (root.exists() and (not root.is_dir() or any(root.iterdir()))):
        raise ValueError("starter directory must be empty")
    assets = root / "assets"
    assets.mkdir(parents=True)
    (assets / "leaf.svg").write_text(LEAF, encoding="utf-8")
    dots = Image.new("RGB", (256, 256))
    draw = ImageDraw.Draw(dots)
    for i, (x, y) in enumerate(((64, 64), (192, 64), (64, 192), (192, 192))):
        draw.ellipse((x-24, y-24, x+24, y+24), fill=[(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 0, 0)][i])
    dots.resize((128, 128), RESAMPLE.LANCZOS).save(assets / "spots.png")
    button = Image.new("RGBA", (384, 384))
    draw = ImageDraw.Draw(button)
    draw.ellipse((28, 30, 356, 358), fill="#813D34")
    draw.ellipse((35, 28, 349, 342), fill="#BA6753", outline="#F3B79B", width=15)
    draw.ellipse((78, 70, 306, 298), fill="#CD7B60", outline="#A25245", width=8)
    for x in (147, 237):
        for y in (139, 229):
            draw.ellipse((x-18, y-18, x+18, y+18), fill="#642F2D")
    button.resize((128, 128), RESAMPLE.LANCZOS).save(assets / "button.png")
    cover = Image.new("RGB", (900, 600), SWATCHES[0])
    draw = ImageDraw.Draw(cover)
    for i, colour in enumerate(SWATCHES[1:]):
        draw.rounded_rectangle((93 + 250*i, 160, 307 + 250*i, 440), 90, fill=colour)
    cover.save(root / "cover.png")
    (root / "pack.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
