"""A local SVG reader and supersampled renderer for the pack drawing subset."""

from collections import defaultdict
import math
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageColor, ImageDraw


RESAMPLE = getattr(Image, "Resampling", Image)

SVG = "http://www.w3.org/2000/svg"
NUM = r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
PATH_TOKEN = re.compile(rf"{NUM}|[AaCcHhLlMmQqSsTtVvZz]")
SEPARATORS = re.compile(r"[\s,]*")
URL = re.compile(r"url\(\s*['\"]?([^)'\"]+)", re.IGNORECASE)
TRANSFORM = re.compile(r"([a-zA-Z]+)\s*\(([^)]*)\)")


def _tag(name):
    return name.rsplit("}", 1)[-1]


def parse_svg(data):
    # Check declarations before the XML parser can expand them, including UTF-16/32.
    if re.search(br"<!\s*(doctype|entity)\b|<\?xml-stylesheet\b", data.replace(b"\0", b""), re.I):
        raise ValueError("DOCTYPE, entities and external stylesheets are forbidden")
    root = ET.fromstring(data)
    if root.tag not in ("svg", f"{{{SVG}}}svg"):
        raise ValueError("root element must be svg")
    for element in root.iter():
        tag = _tag(element.tag).lower()
        if tag in {"script", "foreignobject", "text", "tspan", "textpath", "font", "font-face", "font-face-src",
                   "font-face-uri", "font-face-name", "iframe", "object", "embed", "animate", "animatemotion",
                   "animatetransform", "set", "audio", "video"} or tag.startswith("font-"):
            raise ValueError(f"SVG element {tag!r} is forbidden")
        for key, value in element.attrib.items():
            key = _tag(key).lower()
            if key.startswith("on") or key.startswith("font"):
                raise ValueError(f"SVG attribute {key!r} is forbidden")
            if ((key in {"href", "src", "base"} and not value.strip().startswith("#"))
                    or _external_style(value)):
                raise ValueError("SVG external links, scripts and fonts are forbidden")
        if tag == "style" and _external_style("".join(element.itertext())):
            raise ValueError("SVG external links and fonts are forbidden")
    return root


def _external_style(value):
    # CSS escapes and comments can disguise URL and import tokens.
    value = re.sub(r"/\*.*?\*/", "", value, flags=re.S)
    value = re.sub(r"\\([0-9a-fA-F]{1,6})\s?", lambda m: chr(min(int(m[1], 16), 0x10FFFF)), value)
    value = re.sub(r"\\([^\n])", r"\1", value)
    lowered = value.lower()
    return ("@import" in lowered or "@font-face" in lowered or "javascript:" in lowered
            or re.search(r"(?:^|[;{])\s*font(?:-[a-z-]+)?\s*:", lowered)
            or any(not match[1].strip().startswith("#") for match in URL.finditer(value)))


def _matches(text, pattern):
    end = 0
    for match in re.finditer(pattern, text):
        if not SEPARATORS.fullmatch(text[end:match.start()]):
            raise ValueError(f"invalid SVG syntax near {text[end:match.start() + 12]!r}")
        yield match
        end = match.end()
    if not SEPARATORS.fullmatch(text[end:]):
        raise ValueError(f"invalid SVG syntax near {text[end:end + 24]!r}")


def _number(text):
    result = float(text)
    if not math.isfinite(result):
        raise ValueError("non-finite SVG coordinate")
    return result


def _numbers(text):
    return [_number(m[0]) for m in _matches(text, NUM)]


def _measure(text, default):
    if text is None:
        return default
    match = re.match(NUM, text.strip())
    if match is None:
        return default
    return _number(match[0])


def _matrix(a=1, b=0, c=0, d=1, x=0, y=0):
    return np.array([[a, c, x], [b, d, y], [0, 0, 1]], dtype=float)


def _transform(text):
    result = _matrix()
    for match in _matches(text, TRANSFORM):
        name, args = match[1], _numbers(match[2])
        if name == "matrix" and len(args) == 6:
            matrix = _matrix(*args)
        elif name == "translate" and len(args) in (1, 2):
            matrix = _matrix(x=args[0], y=args[1] if len(args) == 2 else 0)
        elif name == "scale" and len(args) in (1, 2):
            matrix = _matrix(a=args[0], d=args[-1])
        elif name == "rotate" and len(args) in (1, 3):
            theta = math.radians(args[0])
            c, s = math.cos(theta), math.sin(theta)
            matrix = _matrix(c, s, -s, c)
            if len(args) == 3:
                x, y = args[1:]
                matrix = _matrix(x=x, y=y) @ matrix @ _matrix(x=-x, y=-y)
        elif name in ("skewX", "skewY") and len(args) == 1:
            skew = math.tan(math.radians(args[0]))
            matrix = _matrix(c=skew) if name == "skewX" else _matrix(b=skew)
        else:
            raise ValueError(f"invalid SVG transform {name!r}")
        result = result @ matrix
    return result


def _curve_knots(points):
    length = sum(np.linalg.norm(b - a) for a, b in zip(points, points[1:]))
    return np.linspace(0, 1, int(min(64, max(8, length / 3))) + 1)[1:, None]


def _arc(start, end, rx, ry, angle, large, sweep):
    rx, ry = abs(rx), abs(ry)
    if not rx or not ry or np.array_equal(start, end):
        return [end]
    theta = math.radians(angle % 360)
    c, s = math.cos(theta), math.sin(theta)
    basis = np.array([[c, -s], [s, c]])
    x, y = (basis.T @ ((start - end) / 2))
    scale = math.hypot(x / rx, y / ry)
    if scale > 1:
        rx, ry = rx * scale, ry * scale
    u, v = x / rx, y / ry
    q = u * u + v * v
    factor = math.sqrt(max(0, 1 / q - 1)) * (-1 if large == sweep else 1)
    cx, cy = factor * v, -factor * u
    a = math.atan2(v - cy, u - cx)
    delta = (math.atan2(-v - cy, -u - cx) - a) % math.tau
    if not sweep:
        delta -= math.tau
    t = a + np.linspace(0, delta, max(8, math.ceil(abs(delta) * 16)) + 1)[1:]
    points = np.column_stack((rx * (cx + np.cos(t)), ry * (cy + np.sin(t))))
    points = points @ basis.T + (start + end) / 2
    points[-1] = end
    return points


def path_points(text):
    """Flatten SVG path commands to subpaths of points and closure flags."""
    tokens = [m[0] for m in _matches(text, PATH_TOKEN)]
    arity = dict(M=2, L=2, H=1, V=1, C=6, S=4, Q=4, T=2, A=7)
    parts, points = [], []
    pos = np.zeros(2)
    start = pos.copy()
    command = previous = ""
    control = pos.copy()
    i = 0
    while i < len(tokens):
        if tokens[i][0].isalpha():
            command = tokens[i]
            i += 1
        code = command.upper()
        relative = command.islower()
        if code == "Z":
            if not points:
                raise ValueError("SVG path close command without a subpath")
            parts.append((np.asarray(points), True))
            pos, points, command, previous = start, [], "", "Z"
            continue
        size = arity.get(code, 0)
        if not size or (not points and previous != "Z" and code != "M"):
            raise ValueError("SVG path must begin with a move command")
        args = tokens[i:i + size]
        # Arc flags are single digits and may be adjacent to each other and the x coordinate.
        if code == "A":
            for index in (3, 4):
                at = i + index
                if at >= len(tokens) or tokens[at][0] not in "01":
                    raise ValueError("SVG arc flags must be 0 or 1")
                if len(tokens[at]) > 1:
                    tokens[at:at + 1] = [tokens[at][0], tokens[at][1:]]
            args = tokens[i:i + size]
        if len(args) != size or any(arg[0].isalpha() for arg in args):
            raise ValueError(f"SVG path command {command} needs {size} arguments")
        vals = np.array([_number(token) for token in args])
        i += size
        origin = pos if relative else 0
        if code == "M":
            if points:
                parts.append((np.asarray(points), False))
            pos = start = vals + origin
            points = [pos]
            command = "l" if relative else "L"
        else:
            if not points:
                points, start = [pos], pos
            if code == "H":
                end = np.array((vals[0] + (pos[0] if relative else 0), pos[1]))
            elif code == "V":
                end = np.array((pos[0], vals[0] + (pos[1] if relative else 0)))
            else:
                end = vals[-2:] + origin
            if code in ("C", "S"):
                one = vals[:2] + origin if code == "C" else 2 * pos - control if previous in ("C", "S") else pos
                control = vals[-4:-2] + origin
                t = _curve_knots((pos, one, control, end))
                u = 1 - t
                points.extend(u**3 * pos + 3 * u*u*t * one + 3 * u*t*t * control + t**3 * end)
            elif code in ("Q", "T"):
                if code == "Q":
                    control = vals[:2] + origin
                else:
                    control = 2 * pos - control if previous in ("Q", "T") else pos
                t = _curve_knots((pos, control, end))
                points.extend((1 - t)**2 * pos + 2 * (1 - t)*t * control + t*t * end)
            elif code == "A":
                points.extend(_arc(pos, end, *vals[:5]))
            else:
                points.append(end)
            pos = end
        previous = code
    if points:
        parts.append((np.asarray(points), False))
    return parts


def _shapes(element):
    tag, g = _tag(element.tag), element.get
    if tag == "path":
        return path_points(g("d", ""))
    if tag in ("polygon", "polyline"):
        return [(np.array(_numbers(g("points", ""))).reshape(-1, 2), tag == "polygon")]
    def v(key, default=0):
        return _measure(g(key), default)

    if tag == "line":
        return [(np.array([(v("x1"), v("y1")), (v("x2"), v("y2"))]), False)]
    if tag in ("ellipse", "circle"):
        t = np.linspace(0, math.tau, 128, endpoint=False)
        rx, ry = (v("r"), v("r")) if tag == "circle" else (v("rx"), v("ry"))
        if rx <= 0 or ry <= 0:
            return []
        return [(np.column_stack((v("cx") + rx * np.cos(t), v("cy") + ry * np.sin(t))), True)]
    if tag == "rect":
        x, y, w, h = v("x"), v("y"), v("width"), v("height")
        if w <= 0 or h <= 0:
            return []
        rx = min(w / 2, v("rx", v("ry")))
        ry = min(h / 2, v("ry", v("rx")))
        if rx <= 0 or ry <= 0:
            return [(np.array([(x, y), (x + w, y), (x + w, y + h), (x, y + h)]), True)]
        arcs = []
        for index, (cx, cy) in enumerate(((x+w-rx, y+ry), (x+w-rx, y+h-ry), (x+rx, y+h-ry), (x+rx, y+ry))):
            t = np.linspace((index - 1) * math.pi / 2, index * math.pi / 2, 17)
            arcs.extend(zip(cx + rx*np.cos(t), cy + ry*np.sin(t)))
        return [(np.array(arcs), True)]
    return []


def _paint_colour(value, opacity, tint, current):
    if value == "none" or value.startswith("url("):
        return None
    rgb = ImageColor.getcolor(current if value == "currentColor" else value, "RGBA")
    if tint and rgb[:3] == (0, 0, 0):
        rgb = (*tint, rgb[3])
    return (*rgb[:3], round(min(1, max(0, opacity)) * rgb[3]))


def _fill_mask(size, parts, evenodd):
    """Rasterise compound paths by accumulating signed scan-line intersections."""
    width, height = size
    events = defaultdict(list)
    for points, _ in parts:
        for (x1, y1), (x2, y2) in zip(points, np.roll(points, -1, axis=0)):
            if y1 == y2:
                continue
            start = max(0, math.ceil(min(y1, y2) - .5))
            stop = min(height, math.ceil(max(y1, y2) - .5))
            slope = (x2 - x1) / (y2 - y1)
            direction = 1 if y2 > y1 else -1
            for y in range(start, stop):
                x = x1 + (y + .5 - y1) * slope
                events[y].append((x, direction))
    mask = Image.new("L", size)
    draw = ImageDraw.Draw(mask)
    for y, row in events.items():
        winding = 0
        previous = 0
        for x, direction in sorted(row):
            stop = min(width, math.ceil(x - .5))
            if (winding % 2 if evenodd else winding) and stop > previous:
                draw.line((previous, y, stop - 1, y), fill=255)
            previous = max(0, stop)
            winding += direction
    return mask


def render_svg(data, size, *, tint=None):
    """Render common SVG shapes, paths and affine transforms to a transparent image."""
    root = parse_svg(data)
    if "viewBox" in root.attrib:
        x, y, w, h = _numbers(root.get("viewBox"))
    else:
        x, y, w, h = 0, 0, _measure(root.get("width"), 300), _measure(root.get("height"), 150)
    if w <= 0 or h <= 0:
        raise ValueError("SVG viewport must have positive dimensions")
    ss = 3
    sw, sh = (side * ss for side in size)
    scale = min(sw / w, sh / h)
    matrix = _matrix(a=scale, d=scale, x=(sw - w * scale) / 2 - x * scale, y=(sh - h * scale) / 2 - y * scale)
    canvas = Image.new("RGBA", (sw, sh))
    ids = {el.get("id"): el for el in root.iter() if el.get("id")}
    defaults = {"fill": "black", "stroke": "none", "stroke-width": "1", "fill-opacity": "1",
                "stroke-opacity": "1", "fill-rule": "nonzero", "color": "black"}
    visits = 0

    def render(element, transform, inherited, opacity, active):
        nonlocal visits
        visits += 1
        if visits > 20_000 or len(active) > 100:
            raise ValueError("SVG drawing is too deeply nested or complex")
        tag = _tag(element.tag)
        if tag in ("defs", "style", "metadata", "title", "desc"):
            return
        attributes = dict(element.attrib)
        attributes.update(pair.strip().split(":", 1) for pair in attributes.get("style", "").split(";") if ":" in pair)
        attributes = {key.strip(): value.strip() for key, value in attributes.items()}
        if attributes.get("display") == "none":
            return
        if "transform" in attributes:
            transform = transform @ _transform(attributes["transform"])
        style = {**inherited, **{k: attributes[k] for k in defaults if k in attributes}}
        opacity *= _measure(attributes.get("opacity"), 1)
        if tag == "use":
            target = ids.get(element.get("href", element.get("{http://www.w3.org/1999/xlink}href", ""))[1:])
            if target is not None and target not in active:
                render(target, transform @ _matrix(x=_measure(element.get("x"), 0), y=_measure(element.get("y"), 0)),
                       style, opacity, (*active, element))
            return
        parts = _shapes(element)
        if parts:
            projected = [(p @ transform[:2, :2].T + transform[:2, 2], close) for p, close in parts if len(p) >= 2]
            if any(not np.isfinite(p).all() for p, _ in projected):
                raise ValueError("non-finite SVG coordinates after transform")
            fill = _paint_colour(style["fill"], opacity * _measure(style["fill-opacity"], 1), tint, style["color"])
            stroke = _paint_colour(style["stroke"], opacity * _measure(style["stroke-opacity"], 1), tint, style["color"])
            if fill:
                mask = _fill_mask(canvas.size, [(p, close) for p, close in projected if len(p) >= 3],
                                  style["fill-rule"] == "evenodd")
                ink = Image.new("RGBA", canvas.size, fill)
                ink.putalpha(mask.point(lambda v: v * fill[3] // 255))
                canvas.alpha_composite(ink)
            weight = _measure(style["stroke-width"], 1) * math.sqrt(abs(np.linalg.det(transform[:2, :2])))
            if stroke and weight > 0:
                ink = Image.new("RGBA", canvas.size)
                draw = ImageDraw.Draw(ink)
                for points, close in projected:
                    if close:
                        points = np.vstack((points, points[0]))
                    draw.line(list(map(tuple, np.clip(points, -1e7, 1e7))), fill=stroke,
                              width=round(min(2 * max(canvas.size), max(weight, 1))), joint="curve")
                canvas.alpha_composite(ink)
        for child in element:
            render(child, transform, style, opacity, (*active, element))

    render(root, matrix, defaults, 1, ())
    return canvas.resize(size, RESAMPLE.LANCZOS)
