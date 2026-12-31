"""A local, dry-paint model of CrowDraw's brush stroke for pack previews."""

from colorsys import hsv_to_rgb, rgb_to_hsv
from functools import lru_cache
import math

import numpy as np
from PIL import Image, ImageColor

from . import bend
from .schema_source import BRUSH


RESAMPLE = getattr(Image, "Resampling", Image)
DEFAULTS = {name: default for name, (_, default, _) in BRUSH.items() if default is not None}
MASK = (1 << 64) - 1


class _Random:
    def __init__(self, seed):
        self.state = seed & MASK

    def unit(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
        return ((z ^ (z >> 31)) >> 40) / (1 << 24)

    def signed(self):
        return self.unit() * 2 - 1


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _ease(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def spline(points, *, closed=False, max_subdivisions=256):
    """Sample a Catmull–Rom spline, keeping the input's extra columns as linear controls."""
    points = np.asarray(points, dtype=float)
    if len(points) < 2:
        return points
    if closed:
        extended = np.concatenate((points[-1:], points, points[:2]))
    else:
        extended = np.concatenate((points[:1], points, points[-1:]))
    pieces = [points[:1]]
    for a, b, c, d in zip(extended, extended[1:], extended[2:], extended[3:]):
        count = max(1, min(max_subdivisions, math.ceil(math.hypot(*(b[:2] - c[:2])) / 1.5)))
        t = np.linspace(0, 1, count + 1)[1:, None]
        section = b + (c - b) * t
        a, b, c, d = (p[:2] for p in (a, b, c, d))
        section[:, :2] = b + 0.5 * ((c - a)*t + (2*a - 5*b + 4*c - d)*t*t + (3*b - a - 3*c + d)*t*t*t)
        pieces.append(section)
    return np.concatenate(pieces)


def sample_path(size, *, trim=False):
    """Return a controlled test stroke as x, y, pressure, altitude, azimuth and speed."""
    w, h = size
    t = np.linspace(0, 1, 32)
    x = w * (0.08 + 0.84 * t)
    y = h * (0.51 + (0.16 if trim else 0.21) * np.sin((t - 0.12) * math.tau))
    pressure = np.ones_like(t) if trim else 0.18 + 0.82 * np.sin(np.pi * t)**0.75
    return np.column_stack((x, y, pressure, 1.24 - 0.42 * np.sin(np.pi*t), math.tau*t, 250 + 950*t))


def _pressure(strength, pressure, pencil):
    if strength < 0:
        return 1 + strength * pressure if pencil else 1
    return 1 - strength * (1 - pressure)


def _colour_jitter(colour, settings, prefix, rng, *, always=False):
    keys = ("HueJitter", "SaturationJitter", "BrightnessJitter")
    if not prefix:
        keys = tuple(k[0].lower() + k[1:] for k in keys)
    amounts = [settings[prefix + key] for key in keys]
    if not always and not any(amounts):
        return colour
    h, s, v = rgb_to_hsv(*colour)
    dh, ds, dv = (amount * rng.signed() for amount in amounts)
    if not any(amounts):
        return colour
    return hsv_to_rgb((h + 0.5 * dh) % 1, min(1, max(0, s + ds)), min(1, max(0, v + dv)))


def _taper(settings, diameter, pencil):
    b = settings
    imported = b.get("importedDynamics", {})
    start, end = b["taperStart"], b["taperEnd"]
    size, opacity = b["taperSize"], b["taperOpacity"]
    if pencil:
        if b["pencilTaperStart"] or b["pencilTaperEnd"]:
            start, end = b["pencilTaperStart"], b["pencilTaperEnd"]
        elif not b["pencilTaper"]:
            start = end = 0
        size = imported.get("pencilTaperSize", size)
        opacity = imported.get("pencilTaperOpacity", opacity)
    return start * diameter, end * diameter, size, opacity


def stamps(brush, path, diameter, colour, *, seed=17, pencil=True, frames=1):
    """Yield dabs for a path of x, y and optional pressure, altitude, azimuth, speed and roll."""
    for dab, _, _ in _dabs(brush, path, diameter, colour, seed=seed, pencil=pencil, frames=frames):
        yield dab


def _dabs(brush, path, diameter, colour, *, seed, pencil, frames):
    """Dabs, each with its distance along the stroke and how far it lies to the side."""
    b = {**DEFAULTS, **brush}
    imported = b.get("importedDynamics", {})
    path = np.asarray(path, dtype=float)
    if path.ndim != 2 or not 2 <= path.shape[1] <= 7 or not np.isfinite(path).all():
        raise ValueError("stroke path must contain finite x, y and up to five input controls")
    if len(path) == 0:
        return
    samples = np.tile([0., 0., 1., math.pi/2, 0., 0., 0.], (len(path), 1))
    samples[:, :path.shape[1]] = path
    samples[:, [4, 6]] = np.unwrap(samples[:, [4, 6]], axis=0)
    smooth = spline(samples)
    delta = np.diff(smooth[:, :2], axis=0)
    lengths = np.hypot(delta[:, 0], delta[:, 1])
    arc = np.r_[0, np.cumsum(lengths)]
    total = arc[-1]
    rng = _Random(seed)
    frame_rng = _Random(seed ^ 0x5B1C66E29D07F4A3)
    colour = _colour_jitter(colour, b, "stroke", rng, always=True)
    grain_base = (rng.unit() * 4096, rng.unit() * 4096)
    if imported.get("fixedGrainOffset"):
        grain_base = (0, 0)
    base_angle = math.radians(b["shapeAngle"])
    if imported.get("strokeRotationJitter"):
        base_angle += math.tau * rng.unit()
    start_length, end_length, taper_size, taper_alpha = _taper(b, diameter, pencil)
    distance, index, frame_index = 0.0, 0, 0
    while distance <= total + 1e-8:
        while index < len(lengths) - 1 and (arc[index + 1] < distance or lengths[index] < 1e-8):
            index += 1
        direction = 0.0
        if len(delta) and lengths[index] > 1e-8:
            u = (distance - arc[index]) / lengths[index]
            current = smooth[index] + (smooth[index + 1] - smooth[index]) * u
            direction = math.atan2(delta[index, 1], delta[index, 0])
        else:
            current = smooth[index]
        if distance == 0 and not (b.get("startsAlongStroke") and b["rotationMode"] == "followStroke"):
            direction = 0.0  # the first dab lands before the stroke has a direction
        x, y, pressure, altitude, azimuth, speed, roll = current.tolist()
        p = min(1, max(0, pressure)) ** b["pressureGamma"] if pencil else 1
        tilt = min(1, max(0, 1 - altitude / (math.pi/2))) if pencil else 0
        velocity = min(1, max(0, speed / 2500))

        def speed_multiplier(key):
            strength = b[key]
            if strength > 0 and imported.get("speedUsesFullRange"):
                return 1 - strength * (1 - velocity)
            return 1 + strength * velocity

        dab = diameter * _pressure(b["pressureSize"], p, pencil)
        dab *= max(0.05, 1 + b["tiltSize"] * tilt) * max(0.05, speed_multiplier("speedSize"))
        if b["sizeJitter"]:
            dab *= max(0.05, 1 + b["sizeJitter"] * rng.signed())
        alpha = b["flow"] * _pressure(b["pressureFlow"], p, pencil) * _pressure(b["pressureOpacity"], p, pencil)
        alpha *= max(0, 1 - b["tiltOpacity"] * tilt) * max(0, speed_multiplier("speedOpacity"))
        if b["opacityJitter"]:
            alpha *= 1 - b["opacityJitter"] * rng.unit()
        if start_length:
            taper = 1 - _ease(distance / start_length)
            dab *= 1 - taper_size * taper
            alpha *= 1 - taper_alpha * taper
        if b["falloff"]:
            fade_length = max(1, diameter) * (2 + 60 * (1 - b["falloff"])**2)
            alpha *= math.exp(-distance / fade_length)

        rotation = base_angle
        mode = b["rotationMode"]
        if mode == "followStroke":
            rotation += direction * imported.get("followStroke", 1)
        elif mode == "azimuth":
            if "pencilAzimuth" in imported:
                rotation += azimuth + (roll if imported.get("pencilRoll") else 0) if pencil else direction * imported.get("followStroke", 0)
            else:
                rotation += azimuth + roll
        elif mode == "random":
            rotation += math.tau * rng.unit()
        per_stamp_jitter = "importedDynamics" in b
        if b["rotationJitter"] and not per_stamp_jitter:
            rotation += b["rotationJitter"] * math.pi * rng.signed()
        sx, sy = dab, dab * b["roundness"]
        flatten = _ease((tilt - 0.3) / 0.5) * b["tiltFlatten"]
        if flatten > 0.02:
            sx *= 1 + 2.2 * flatten
            sy *= 1 - 0.55 * flatten
            rotation = azimuth
            alpha *= 1 - 0.3 * flatten
        if b["pixelSnap"]:
            sx, sy = max(1, int(sx + 0.5)), max(1, int(sy + 0.5))
        elif max(sx, sy) < 1.2:
            footprint = max(sx, sy)
            alpha *= (footprint / 1.2)**2
            scale = 1.2 / max(footprint, 0.0001)
            sx, sy = sx * scale, sy * scale
        if end_length:
            taper = 1 - _ease((total - distance) / end_length)
            sx *= 1 - taper_size * taper
            sy *= 1 - taper_size * taper
            alpha *= 1 - taper_alpha * taper
        hardness = b["hardness"] * (1 - b["pressureHardness"] * (1 - p))
        ink = _colour_jitter(colour, b, "", rng)
        jitter = int(b["stampCountJitter"] * b["stampCount"] * rng.unit() + 0.5)
        count = max(1, b["stampCount"] + (-jitter if imported.get("countJittersDown") else jitter))
        for _ in range(count):
            across = b["scatter"] * dab * rng.signed() if b["scatter"] else 0
            longitudinal = imported.get("longitudinalScatter", 0)
            along = longitudinal * dab * rng.signed() if longitudinal else 0
            px = x - math.sin(direction) * across + math.cos(direction) * along
            py = y + math.cos(direction) * across + math.sin(direction) * along
            if b["pixelSnap"]:
                px = math.floor(px) + 0.5 if int(sx) % 2 else round(px)
                py = math.floor(py) + 0.5 if int(sy) % 2 else round(py)
            fx = -1 if imported.get("flipX", b["randomFlip"]) and rng.unit() < 0.5 else 1
            fy = -1 if imported.get("flipY", b["randomFlip"]) and rng.unit() < 0.5 else 1
            spin = rng.signed() * b["rotationJitter"] * math.pi if per_stamp_jitter and b["rotationJitter"] else 0
            offset = (rng.unit() * 4096, rng.unit() * 4096) if b["grainRandomOffset"] else grain_base
            if frames > 1 and b["tipOrder"] == "random":
                frame = int(frame_rng.unit() * frames)
            else:
                frame = frame_index % frames
            frame_index += 1
            yield (px, py, sx * fx, sy * fy, rotation + spin, min(1, max(0, alpha)), hardness, ink, offset, frame), distance + along, across
        step = b["spacing"] * max(0.5, dab) * (1 + imported.get("speedSpacing", 0) * velocity)
        distance += max(0.5, step) * (max(0.1, 1 + b["spacingJitter"] * rng.signed()) if b["spacingJitter"] else 1)


def _bilinear(texture, u, v, *, wrap=False):
    h, w = texture.shape[:2]
    x, y = u * w - 0.5, v * h - 0.5
    if not wrap:
        x, y = np.clip(x, 0, w - 1), np.clip(y, 0, h - 1)
    i, j = np.floor(x).astype(np.intp), np.floor(y).astype(np.intp)
    u, v = x - i, y - j
    if wrap:
        i, j = i % w, j % h
        i2, j2 = (i + 1) % w, (j + 1) % h
    else:
        i2, j2 = np.minimum(i + 1, w - 1), np.minimum(j + 1, h - 1)
    if texture.ndim == 3:
        u, v = u[..., None], v[..., None]
    a, b, c, d = texture[j, i], texture[j, i2], texture[j2, i], texture[j2, i2]
    a, c = a + (b - a)*u, c + (d - c)*u
    return a + (c - a)*v


def _sample(at_level, frame, level, u, v, *, wrap=False):
    """Mix the two nearest sizes of a texture, as the GPU does."""
    level = max(0, level)
    low = math.floor(level)
    near = _bilinear(at_level(frame, low), u, v, wrap=wrap)
    if level - low < 0.02:
        return near
    return near + (_bilinear(at_level(frame, low + 1), u, v, wrap=wrap) - near) * (level - low)


def _texture(image, *, frames=1, style="tint"):
    if style == "colour":
        pixels = np.asarray(image.convert("RGBA"), dtype=np.float32) / 255
        pixels[..., :3] *= pixels[..., 3:]
    elif style == "shaded":
        pixels = np.asarray(image.convert("RGB"), dtype=np.float32)[..., :2] / 255
    else:
        pixels = np.asarray(image.convert("RGB"), dtype=np.float32)[..., 0] / 255
    frames = np.split(pixels, frames, axis=1)

    @lru_cache(maxsize=80)
    def at_level(index, level):
        source = frames[index]
        if level <= 0:
            return source
        h, w = source.shape[:2]
        dims = max(1, round(w / 2**level)), max(1, round(h / 2**level))

        def resize(channel):
            return np.asarray(Image.fromarray(channel).resize(dims, RESAMPLE.BOX))

        if source.ndim == 2:
            return resize(source)
        return np.stack([resize(channel.copy()) for channel in source.transpose(2, 0, 1)], axis=-1)

    return at_level, frames[0].shape[1]


def _edge(alpha, rgb, b, diameter, colour):
    radius = max(1, min(1000, round(diameter * b["edgeWidth"])))
    # A four-neighbour erosion approximates the shader's sampled inner boundary.
    padded = np.pad(alpha, radius, constant_values=0)
    h, w = alpha.shape
    inner = np.minimum.reduce([padded[radius+y:radius+y+h, radius+x:radius+x+w]
                               for x, y in ((radius, 0), (-radius, 0), (0, radius), (0, -radius))])
    border = np.maximum(0, alpha - inner)
    burn = b["edgeBurn"]
    style = b["edgeStyle"]
    if style != "smooth":
        y, x = np.ogrid[:h, :w]
        grit = (np.sin(0.89*x + 2.31*y) + np.cos(1.75*x - 0.27*y)) * 0.25 + 0.5
        strength = {"grit": 0.35, "broken": 0.85, "flick": 0.6}[style]
        border *= 1 - strength * grit
    paint = np.divide(rgb, alpha[..., None], out=np.zeros_like(rgb), where=alpha[..., None] > 0)
    edge_ink = paint * (1 - burn * 0.75)
    if b["edgeInterior"] == "clear":
        return border, edge_ink * border[..., None]
    fill = np.ones(3) if b["edgeInterior"] == "paper" else colour
    return alpha, edge_ink * border[..., None] + fill * (alpha - border)[..., None]


def _paint_bent(b, path, diameter, colour, seed, pencil, frames, size, paint):
    """Lays a trim that bends along the stroke, slice by slice."""
    path = np.asarray(path, dtype=float)
    if len(path) == 0:
        return
    marks = list(_dabs(b, path, diameter, colour, seed=seed, pencil=pencil, frames=frames))
    line = spline(path[:, :2])
    arc = np.r_[0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]
    angle, roundness = math.radians(b["shapeAngle"]), b["roundness"]
    c, s = math.cos(angle), math.sin(angle)
    along, across = abs(c) + abs(s) * roundness, abs(s) + abs(c) * roundness
    dabs = [(at, abs(dab[2])) for dab, at, _ in marks]
    trim = bend.Bend(line, arc, diameter, max(max(d for _, d in dabs), 1.2), (along, across))
    for k, first, second, where, sizes in trim.slices(dabs, along):
        dab, _, side = marks[k]
        if dab[5] <= 0 or max(sizes) <= 0:
            continue
        if side:
            first, second = ((p + side * np.array([-math.sin(a), math.cos(a)]), a, np.maximum(0, r + [side, -side])) for p, a, r in (first, second))
        found = bend.pixels(first, second, sizes, *size)
        if found is None:
            continue
        box, owned, t, off = found
        radius = np.maximum((sizes[0] + (sizes[1] - sizes[0]) * t) / 2, 0.5)
        x = (where[0] + (where[1] - where[0]) * t) * radius
        lx, ly = (x*c + off*s) * math.copysign(1, dab[2]), (off*c - x*s) * math.copysign(1, dab[3])
        hx, hy = radius, np.maximum(radius * roundness, 0.5)
        inside = owned & (np.abs(lx) <= hx + 0.5) & (np.abs(ly) <= hy + 0.5)
        yy, xx = np.ogrid[box]
        paint(box, xx + 0.5, yy + 0.5, lx, ly, hx, hy, dab[5:], inside * np.clip(radius * across - np.abs(off) + 0.5, 0, 1))


def render(brush, *, size=(1200, 300), path=None, diameter=None, colour="#172E40",
           shape=None, grain=None, seed=17, pencil=True):
    """Render a brush to RGBA. Supply Pillow images for its tip and grain."""
    b = {**DEFAULTS, **brush}
    if diameter is None:
        diameter = b["minSize"] + (b["maxSize"] - b["minSize"]) * b["defaultSize"]**2
    if not math.isfinite(diameter) or diameter <= 0:
        raise ValueError("diameter must be positive and finite")
    colour = tuple(v / 255 for v in ImageColor.getrgb(colour)[:3])
    if path is None:
        path = sample_path(size, trim=b["rotationMode"] == "followStroke" and b.get("startsAlongStroke", False))
    w, h = size
    alpha = np.zeros((h, w), dtype=np.float32)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    style = b["tipStyle"]
    frames = b["tipFrames"] if shape is not None else 1
    if shape is not None:
        tips, native = _texture(shape, frames=frames, style=style)
    if grain is not None:
        grains, grain_width = _texture(grain)
        tile = grain.width * b["grainScale"]

    def paint(box, xx, yy, lx, ly, hx, hy, mark, inside=None):
        """Lays one mark into `box`. `lx`, `ly`: its pixels from its centre along its own axes."""
        opacity, hardness, ink, offset, frame = mark
        u, v = lx / hx, ly / hy
        wide, narrow = (float(np.max(f(hx, hy))) for f in (np.maximum, np.minimum))
        aa = 0.0001 if b["pixelSnap"] else 1 / narrow

        if shape is None:
            d = np.maximum(np.abs(u), np.abs(v)) if b["tip"] == "square" else np.hypot(u, v)
            a = np.clip(0.5 + (1 - d) / aa, 0, 1)
            if b["tip"] == "round":
                hardness = min(hardness, 0.999)
                a = np.minimum(a, 1 - _smooth((d - hardness) / (1 - hardness)))
        else:
            level = math.log2(max(1, native / (2 * wide)))
            sampled = _sample(tips, frame, level, u*0.5 + 0.5, v*0.5 + 0.5)
            if inside is None:
                inside = (np.abs(u) <= 1) & (np.abs(v) <= 1)
            if style == "colour":
                a = sampled[..., 3]
                ink = np.divide(sampled[..., :3], a[..., None], out=np.zeros_like(sampled[..., :3]),
                                where=a[..., None] > 1e-5)
            else:
                a = sampled[..., 0] if style == "shaded" else sampled
                if b["shapeInvert"]:
                    a = 1 - a
                elif style == "shaded":
                    light = 2 * sampled[..., 1] / np.maximum(a, 0.001)
                    bleach = np.clip(light - 1, 0, 1)[..., None]
                    ink = np.asarray(ink) * np.clip(light, 0, 1)[..., None] * (1 - bleach) + bleach
            gain = 1.8 - 0.8 * _ease((2 * narrow - 3) / 13)
            a = np.minimum(1, a * gain) * inside
            if b["pixelSnap"]:
                a = a >= 0.5

        a = a * opacity
        if grain is not None:
            if b["grainMode"] == "texturized":
                step = max(tile, 1)
                gu, gv = xx / step, yy / step
            elif b["grainFollowsSize"]:
                step = 2 * wide * max(0.01, b["grainScale"])
                gu, gv = lx / step + offset[0] / 512, ly / step + offset[1] / 512
            else:
                step = max(tile, 1)
                gu, gv = (lx + offset[0]) / step, (ly + offset[1]) / step
            level = math.log2(max(1, grain_width / step))
            g = _sample(grains, 0, level, gu, gv, wrap=True)
            g = np.clip((g - 0.5) * b["grainContrast"] + 0.5 + b["grainBrightness"], 0, 1)
            depth = b["grainDepth"]
            if b["grainBlend"] == "height":
                a *= np.clip(1 - depth * (1 - g) * (1.1 - a) / (a + 0.25), 0, 1)
            else:
                a *= 1 - depth * (1 - g)

        destination, painted = alpha[box], rgb[box]
        if b["accumulation"] == "max" and style != "colour":
            np.maximum(painted, a[..., None] * ink, out=painted)
            np.maximum(destination, a, out=destination)
        else:
            painted *= (1 - a[..., None])
            painted += a[..., None] * ink
            destination *= 1 - a
            destination += a

    if bend.bends(b):
        _paint_bent(b, path, diameter, colour, seed, pencil, frames, (w, h), paint)
    else:
        for x, y, sx, sy, rotation, *mark in stamps(brush, path, diameter, colour, seed=seed, pencil=pencil, frames=frames):
            if mark[0] <= 0 or sx == 0 or sy == 0:
                continue
            c, s = math.cos(rotation), math.sin(rotation)
            hx, hy = max(0.5, abs(sx) / 2), max(0.5, abs(sy) / 2)
            ex, ey = hx * abs(c) + hy * abs(s) + 1, hx * abs(s) + hy * abs(c) + 1
            x0, y0 = max(0, math.floor(x - ex)), max(0, math.floor(y - ey))
            x1, y1 = min(w, math.ceil(x + ex)), min(h, math.ceil(y + ey))
            if x0 >= x1 or y0 >= y1:
                continue
            yy, xx = np.ogrid[y0:y1, x0:x1]
            xx, yy = xx.astype(np.float32) + 0.5, yy.astype(np.float32) + 0.5
            dx, dy = xx - x, yy - y
            paint(np.s_[y0:y1, x0:x1], xx, yy, (dx*c + dy*s) * (1 if sx > 0 else -1), (dy*c - dx*s) * (1 if sy > 0 else -1), hx, hy, mark)

    if b.get("edgeWidth", 0) and not b["wetMix"]:
        alpha, rgb = _edge(alpha, rgb, b, diameter, colour)
    opacity = b["defaultOpacity"]
    imported = b.get("importedDynamics", {})
    low, high = imported.get("minOpacity", 0), imported.get("maxOpacity", 1)
    opacity = low + (high - low) * opacity
    straight = np.divide(rgb, alpha[..., None], out=np.zeros_like(rgb), where=alpha[..., None] > 1e-6)
    output = np.dstack((straight, alpha * opacity))
    return Image.fromarray(np.rint(np.clip(output, 0, 1) * 255).astype(np.uint8))
