"""Render pack items and a labelled contact sheet using Pillow and NumPy."""

import io
import math
from pathlib import Path
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageColor, ImageFilter, ImageEnhance

from .archive import Source
from .blend import composite
from .check import STOCK, STOCK_SHADED, check
from .generator import drawing
from .schema_source import BLENDS, KINDS
from .stroke import render as render_stroke, spline
from .svg import render_svg


PAPER = "#F5F1E9"
INK = "#233946"
MUTED = "#52626A"
CARD = "#FFFCF6"
SIZE = (960, 320)
RESAMPLE = getattr(Image, "Resampling", Image).LANCZOS


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _colour(value):
    return ImageColor.getrgb(value)


def _open(data):
    with Image.open(io.BytesIO(data)) as image:
        return image.copy()


def _place(canvas, image, box):
    x, y, w, h = box
    factor = min(w / image.width, h / image.height)
    image = image.resize((max(1, round(image.width * factor)), max(1, round(image.height * factor))), RESAMPLE)
    canvas.alpha_composite(image.convert("RGBA"), (x + (w - image.width) // 2, y + (h - image.height) // 2))


def _gradient(stops, coordinates):
    xp = [stop["at"] for stop in stops]
    channels = list(zip(*(_colour(stop["colour"]) for stop in stops)))
    return np.stack([np.interp(coordinates, xp, rgb) for rgb in channels], axis=-1)


def _brush(item, source):
    def texture(key):
        name = item.get(key)
        if not name:
            return None
        return _open(STOCK[name].read_bytes() if name in STOCK else source.read(name))

    tip, grain = texture("shapeTexture"), texture("grainTexture")
    brush = item
    if item.get("shapeTexture") in STOCK_SHADED and "tipStyle" not in item:
        brush = {**item, "tipStyle": "shaded"}
    w, h = SIZE
    canvas = Image.new("RGBA", SIZE, CARD)
    draw = ImageDraw.Draw(canvas)
    is_trim = item.get("rotationMode") == "followStroke" and item.get("startsAlongStroke")
    if is_trim:
        t = np.linspace(0, 1, 32)
        nominal = item.get("minSize", 1) + (item.get("maxSize", 120) - item.get("minSize", 1)) * item.get("defaultSize", .25)**2
        large = min(168, max(68, nominal))
        small = min(58, large * .41)
        x = 52 + (w - 104) * t
        path = np.column_stack((x, 96 + 20*np.sin(math.tau*(t - 0.08))))
        canvas.alpha_composite(render_stroke(brush, size=(w, 218), path=path, diameter=large, shape=tip, grain=grain,
                                              colour=INK))
        draw.line((42, 208, w-42, 208), fill="#E3DBCD", width=1)
        path = np.column_stack((x, np.full_like(x, 44)))
        canvas.alpha_composite(render_stroke(brush, size=(w, 88), path=path, diameter=small, shape=tip, grain=grain,
                                              colour=INK), (0, 217))
    else:
        nominal = item.get("minSize", 1) + (item.get("maxSize", 120) - item.get("minSize", 1)) * item.get("defaultSize", .25)**2
        paint = render_stroke(brush, size=SIZE, diameter=min(150, nominal), shape=tip, grain=grain, colour=INK)
        canvas = composite(canvas, paint, BLENDS[item.get("blendMode", 0)])
    return canvas


def _pattern(item, source):
    image = _open(source.read(item["image"])).convert("RGBA")
    if "colours" in item:
        weights = np.asarray(image, dtype=np.float32)[..., :3] / 255
        inks = np.array([_colour(value) for value in item["colours"]], dtype=np.float32)
        active = weights[..., :len(inks) - 1]
        rgb = (1 - active.sum(axis=-1, keepdims=True)) * inks[0] + active @ inks[1:]
        image = Image.fromarray(np.rint(np.clip(rgb, 0, 255)).astype(np.uint8)).convert("RGBA")
    repeat_extent = 3 * max(image.size)
    # Reduce once before tiling so a large source cannot require an oversized preview buffer.
    factor = min(1, min(SIZE) / repeat_extent)
    tile = image.resize((max(1, round(image.width * factor)), max(1, round(image.height * factor))), RESAMPLE)
    repeats = Image.new("RGBA", (tile.width * 3, tile.height * 3))
    for i in range(3):
        for j in range(3):
            repeats.alpha_composite(tile, (i*tile.width, j*tile.height))
    return repeats


def _template(item, source):
    w, h = item["width"], item["height"]
    factor = min(SIZE[0]/w, SIZE[1]/h)
    size = max(1, round(w*factor)), max(1, round(h*factor))
    canvas = Image.new("RGBA", size, item.get("background", "white"))
    for layer in item["layers"]:
        if "svg" in layer:
            art = render_svg(source.read(layer["svg"]), size)
        elif "image" in layer:
            art = _open(source.read(layer["image"])).convert("RGBA").resize(size, RESAMPLE)
        else:
            continue
        opacity = layer.get("opacity", 1)
        if opacity < 1:
            art.putalpha(art.getchannel("A").point(lambda a: round(a * opacity)))
        canvas = composite(canvas, art, layer.get("blend", "normal"))
    return canvas


def _generator(item):
    scale = 3
    w, h = (v * scale for v in SIZE)
    canvas = Image.new("RGBA", (w, h))
    draw = ImageDraw.Draw(canvas)
    centre = np.array((w, h)) / 2
    radius = min(centre) * .91
    for path in drawing(item):
        valid = np.isfinite(path.points).all(axis=1)
        runs = np.split(path.points, np.flatnonzero(~valid))
        if path.closed and len(runs) > 1:  # The edge back to the start stands between two good ends.
            runs = [np.vstack((runs[-1], runs[0])), *runs[1:-1]]
        for run in runs:
            points = run[np.isfinite(run).all(axis=1)]
            if len(points) < 2:
                continue
            closed = path.closed and np.all(valid)
            points = np.clip(points, -1e4, 1e4) * radius + centre
            if path.smooth and len(points) >= 3:
                points = spline(points, closed=closed, max_subdivisions=16)
            elif closed:
                points = np.vstack((points, points[0]))
            coords = [tuple(p) for p in points.tolist()]
            if path.fill and len(coords) > 2:
                draw.polygon(coords, fill=INK)
            if math.isfinite(path.width) and path.width > 0:
                draw.line(coords, fill=INK, width=round(min(w, max(1, path.width * 2 * scale))), joint="curve")
    return canvas.resize(SIZE, RESAMPLE)


def _look(item):
    """Show a reference swatch before and after the supported adjustments."""
    w, h = 432, 246
    original = Image.new("RGB", (w, h), "#CBBF9A")
    draw = ImageDraw.Draw(original)
    for j, colour in enumerate(("#A85640", "#EAA366", "#CBD493", "#7CA59A", "#427282", "#263E55")):
        draw.rectangle((0, j*h//6, w, (j+1)*h//6), fill=colour)
    for i in range(7):
        radius = 26 + i * 12
        draw.arc((w/2-radius, h/2-radius, w/2+radius, h/2+radius), 14+i*22, 293+i*22, fill="#FFEFDB", width=3)
    image = original.copy()
    for step in item["steps"]:
        adjust, amount = step["adjust"], step.get("amount", 1)
        pixels = np.asarray(image, dtype=np.float32) / 255
        luma = pixels @ (.2126, .7152, .0722)
        target = None
        changed = image
        if adjust == "gradientMap" and "gradient" in step:
            target = _gradient(step["gradient"], luma) / 255
        elif adjust == "curves":
            target = pixels.copy()
            for key in ("master", "red", "green", "blue"):
                if key in step:
                    coords, values = zip(*sorted(step[key]))
                    channel = slice(None) if key == "master" else ("red", "green", "blue").index(key)
                    target[..., channel] = np.interp(target[..., channel], coords, values)
        elif adjust == "hueSaturationBrightness":
            hsv = np.asarray(image.convert("HSV")).copy()
            hsv[..., 0] = (hsv[..., 0].astype(float) + 255*step.get("hue", 0)) % 256
            hsv[..., 1] = np.clip(hsv[..., 1].astype(float) * (1 + step.get("saturation", 0)), 0, 255)
            hsv[..., 2] = np.clip(hsv[..., 2].astype(float) + 255*step.get("brightness", 0), 0, 255)
            changed = Image.frombytes("HSV", image.size, hsv.tobytes()).convert("RGB")
        elif adjust == "colorBalance":
            mid = 1 - abs(2*luma-1)
            target = pixels + ((1-luma-mid/2)[..., None]*np.array(step.get("shadows", [0]*3)) +
                               mid[..., None]*np.array(step.get("midtones", [0]*3)) +
                               (luma-mid/2)[..., None]*np.array(step.get("highlights", [0]*3))) * .4
        elif adjust in ("gaussianBlur", "motionBlur", "perspectiveBlur"):
            image = image.filter(ImageFilter.GaussianBlur(amount * 13))
            continue
        elif adjust == "sharpen":
            changed = ImageEnhance.Sharpness(image).enhance(3)
        elif adjust == "invert":
            target = 1 - pixels
        elif adjust == "posterize":
            target = np.rint(pixels*5)/5
        elif adjust == "threshold":
            target = np.repeat((luma > .5)[..., None], 3, axis=2)
        elif adjust == "noise":
            rng = np.random.default_rng(51)
            shape = pixels.shape if step.get("noiseColor", False) else (*pixels.shape[:2], 1)
            target = pixels + rng.normal(0, .28, shape)
        elif adjust == "vignette":
            y, x = np.mgrid[-1:1:complex(0, h), -1:1:complex(0, w)]
            target = pixels * (1 - .7 * np.clip(np.hypot(x, y) - step.get("vignetteSize", .25), 0, 1))[..., None]
        elif adjust == "bloom":
            glow = Image.fromarray(np.rint(np.clip((pixels-.55)*2, 0, 1)*255).astype(np.uint8))
            target = pixels + np.asarray(glow.filter(ImageFilter.GaussianBlur(8))) / 255
        elif adjust == "chromaticAberration":
            target = np.stack([np.roll(pixels[..., i], 5*(i-1), axis=1) for i in range(3)], axis=-1)
        elif adjust == "glitch":
            target = pixels.copy()
            target[::11] = np.roll(target[::11], 13, axis=1)
        elif adjust == "halftone":
            yy, xx = np.ogrid[:h, :w]
            distance = ((xx % 8)-3.5)**2 + ((yy % 8)-3.5)**2
            target = pixels * np.where(distance < (1-luma)*24, .4, 1)[..., None]
        if target is not None:
            changed = Image.fromarray(np.rint(np.clip(target, 0, 1)*255).astype(np.uint8))
        image = Image.blend(image, changed, amount)
    canvas = Image.new("RGB", SIZE, CARD)
    draw = ImageDraw.Draw(canvas)
    for i, (label, example) in enumerate((("Before", original), ("After", image))):
        x = 28 + i*472
        draw.text((x, 16), label, font=_font(22), fill=INK)
        canvas.paste(example, (x, 51))
    return canvas.convert("RGBA")


def render_item(kind, item, source):
    """Return the visual preview for one validated item."""
    canvas = Image.new("RGBA", SIZE, CARD)
    w, h = SIZE
    if kind == "brushes":
        return _brush(item, source)
    if kind == "patterns":
        graphic = _pattern(item, source)
    elif kind == "palettes":
        colours = item["colours"]
        draw = ImageDraw.Draw(canvas)
        for i, colour in enumerate(colours):
            x0, x1 = round(i*w/len(colours)), round((i+1)*w/len(colours))
            draw.rectangle((x0, 0, x1, h), fill=colour)
            if x1 - x0 > 86:
                black = sum(_colour(colour)) > 420
                draw.text(((x0+x1)//2, h-30), colour, font=_font(17), fill="#1D2728" if black else "#FFFDF6", anchor="mm")
        return canvas
    elif kind == "gradients":
        ramp = _gradient(item["stops"], np.linspace(0, 1, w))
        graphic = Image.fromarray(np.repeat(ramp[None], h, axis=0).round().astype(np.uint8))
    elif kind == "stickers":
        graphic = _open(source.read(item["image"]))
    elif kind == "shapes":
        graphic = render_svg(source.read(item["svg"]), (w, h-24), tint=_colour(INK) if item.get("tint") else None)
    elif kind == "templates":
        graphic = _template(item, source)
    elif kind == "generators":
        graphic = _generator(item)
    elif kind == "looks":
        return _look(item)
    elif kind == "prompts":
        draw = ImageDraw.Draw(canvas)
        aspect = item.get("aspect", "square")
        box = {"portrait": (112, 160), "square": (145, 145), "landscape": (166, 112)}[aspect]
        x, y = 55, (h-box[1])//2
        draw.rectangle((x, y, x+box[0], y+box[1]), outline="#A18660", width=2)
        draw.multiline_text((275, h//2), "\n".join(textwrap.wrap(item["text"], 36)), font=_font(30),
                            fill=INK, anchor="lm", spacing=9)
        return canvas
    _place(canvas, graphic, (0, 0, w, h))
    return canvas


def _sheet(manifest, cards, path):
    columns = min(24, max(2, math.ceil(len(cards) / 30)))
    card_w, card_h, gap, margin, top = 628, 245, 20, 30, 112
    rows = max(1, math.ceil(len(cards) / columns))
    # Build a single sheet even for very large packs, with reduced card sizes if needed.
    scale = min(1, 6000 / (2 * margin + columns * (card_w + gap)),
                10000 / (top + rows * (card_h + gap) + margin))
    card_w, card_h, gap, margin, top = (max(2, round(n * scale)) for n in (card_w, card_h, gap, margin, top))
    canvas = Image.new("RGBA", (2*margin + columns*card_w + gap, top+rows*(card_h+gap)+margin-gap), PAPER)
    draw = ImageDraw.Draw(canvas)
    font = _font(max(10, round(34*scale)))
    label_font = _font(max(6, round(20*scale)))
    small = _font(max(5, round(14*scale)))
    draw.text((margin, margin-3), manifest["name"], font=font, fill=INK)
    draw.text((margin, margin+round(44*scale)), f"{len(cards)} items  /  {manifest['version']}", font=small, fill=MUTED)
    for index, (kind, item, image_path) in enumerate(cards):
        x = margin + (index % columns)*(card_w+gap)
        y = top + (index // columns)*(card_h+gap)
        draw.rounded_rectangle((x, y, x+card_w-1, y+card_h-1), radius=max(1, round(9*scale)), fill=CARD)
        with Image.open(image_path) as image:
            _place(canvas, image, (x+2, y+1, card_w-4, card_h-max(11, round(37*scale))))
        offset = max(5, round(14*scale))
        baseline = y+card_h-max(10, round(17*scale))
        draw.text((x+offset, baseline), item["name"], font=label_font, fill=INK, anchor="lm")
        if scale >= .5:
            draw.text((x+card_w-offset, baseline), kind.capitalize(), font=small, fill=MUTED, anchor="rm")
    canvas.convert("RGB").save(path, optimize=True)


def preview(path, output, report=None):
    """Render a valid pack and return the path to its contact sheet."""
    output = Path(output)
    report = check(path) if report is None else report
    if not report.ok:
        raise ValueError("pack has validation errors")
    path = Path(path)
    protected = {(path / name).resolve() for name in report.files} if path.is_dir() else {path.resolve()}
    cards = []
    sheet = output / "contact-sheet.png"
    planned = {sheet.resolve()}
    for kind in KINDS:
        planned.update((output / kind / (item["id"] + ".png")).resolve()
                       for item in report.manifest["contents"].get(kind, []))
    if protected & planned:
        raise ValueError("preview output would overwrite a pack file")
    with Source(path, report.error) as source:
        for kind in KINDS:
            for item in report.manifest["contents"].get(kind, []):
                target = output / kind / (item["id"] + ".png")
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    render_item(kind, item, source).save(target, optimize=True)
                except (ValueError, OSError, OverflowError, RecursionError) as exc:
                    raise ValueError(f"{kind} {item['id']!r}: {exc}") from exc
                cards.append((kind, item, target))
    output.mkdir(parents=True, exist_ok=True)
    _sheet(report.manifest, cards, sheet)
    return sheet
