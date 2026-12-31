"""Validate a pack manifest and its referenced assets."""

from dataclasses import asdict, dataclass, field
import io
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib

import numpy as np
from PIL import Image

from .archive import MIB, Source, safe_path
from .bend import bends
from .generator import GeneratorError, prepare
from .svg import parse_svg


ROOT = Path(__file__).parent
SCHEMA = json.loads((ROOT / "schema/crowpack.schema.json").read_text(encoding="utf-8"))
LICENCES = frozenset(line for line in (ROOT / "schema/spdx-ids.txt").read_text(encoding="utf-8").splitlines()
                     if line and not line.startswith("#")) | {"CrowDraw-Pack-1.0"}
STOCK = {file.stem: file for file in (ROOT / "stock").glob("*.png")}
STOCK_SHADED = frozenset(("shape-rhinestone shape-pearl shape-sequin shape-chain-stitch shape-gemstone "
                         "shape-glitter-glue shape-confetti shape-sprinkles shape-satin-ribbon shape-lace-trim "
                         "shape-ric-rac shape-cross-stitch shape-running-stitch shape-twine shape-fairy-lights "
                         "shape-bubble shape-petal").split())


@dataclass
class Issue:
    level: str
    path: str
    message: str


@dataclass
class Report:
    issues: list = field(default_factory=list)
    manifest: dict = field(default_factory=dict)
    files: set = field(default_factory=set)
    colour_tips: set = field(default_factory=set)

    @property
    def ok(self):
        return not any(issue.level == "error" for issue in self.issues)

    def error(self, path, message):
        self.issues.append(Issue("error", path, message))

    def warn(self, path, message):
        self.issues.append(Issue("warning", path, message))

    def json(self):
        return {"ok": self.ok, "issues": [asdict(issue) for issue in self.issues]}


def _type(value, kind):
    if kind == "number":
        return type(value) in (int, float) and (type(value) is int or math.isfinite(value))
    return type(value) is {"integer": int, "array": list, "object": dict, "string": str, "boolean": bool}[kind]


def _join(path, key):
    return f"{path}.{key}" if path else key


def _validate(value, rule, path, report):
    if "$ref" in rule:
        rule = SCHEMA["$defs"][rule["$ref"].rsplit("/", 1)[-1]]
    if "type" in rule and not _type(value, rule["type"]):
        report.error(path or "pack.json", f"must be of type {rule['type']}")
        return
    if "const" in rule and value != rule["const"]:
        message = f"must be {rule['const']!r}"
        if path == "formatVersion" and value > 1:
            message = f"format {value} requires a newer version of CrowDraw"
        report.error(path, message)
    if "enum" in rule and not any(type(value) is type(choice) and value == choice for choice in rule["enum"]):
        report.error(path, f"must be one of {', '.join(map(str, rule['enum']))}")
    low, high = rule.get("minimum"), rule.get("maximum")
    if low is not None and not low <= value <= high:
        report.error(path, f"must be {low:g} to {high:g}")
    if "exclusiveMinimum" in rule and value <= rule["exclusiveMinimum"]:
        report.error(path, f"must be greater than {rule['exclusiveMinimum']:g}")
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            report.error(path, "must contain valid Unicode")
        if "pattern" in rule and not re.fullmatch(rule["pattern"], value):
            report.error(path, f"must match {rule['pattern']}")
        if "maxLength" in rule and len(value) > rule["maxLength"]:
            report.error(path, f"must be at most {rule['maxLength']:,} characters")
        if "minLength" in rule and len(value) < rule["minLength"]:
            report.error(path, "must not be empty")
    if isinstance(value, list):
        minimum, maximum = rule.get("minItems", 0), rule.get("maxItems", math.inf)
        if not minimum <= len(value) <= maximum:
            if maximum == math.inf:
                message = f"must contain at least {minimum:,} entries"
            elif minimum == maximum:
                message = f"must contain {minimum:,} entries"
            else:
                message = f"must contain {minimum:,} to {maximum:,} entries"
            report.error(path, message)
        for i, item in enumerate(value[:min(len(value), maximum)]):
            subrules = rule.get("prefixItems", ())
            if i < len(subrules):
                _validate(item, subrules[i], f"{path}[{i}]", report)
            elif "items" in rule:
                _validate(item, rule["items"], f"{path}[{i}]", report)
    if isinstance(value, dict):
        for key in rule.get("required", ()):
            if key not in value:
                report.error(_join(path, key), "is required")
        for key, subrule in rule.get("properties", {}).items():
            if key in value:
                _validate(value[key], subrule, _join(path, key), report)
        excluded = rule.get("not", {}).get("required", ())
        if excluded and all(key in value for key in excluded):
            report.error(path, f"specify only one of {' or '.join(excluded)}")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _bad_constant(value):
    raise ValueError(f"{value} is not a JSON number")


def _finite_double(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{value} is outside the finite number range")
    return result


def _integer(value):
    result = int(value)
    if result.bit_length() > 1023:
        raise ValueError("integer is outside the finite number range")
    return result


def seam_score(pixels, axis):
    """Compare the step across one seam with the normal adjacent-pixel steps."""
    pixels = np.asarray(pixels, dtype=np.float32)
    steps = np.mean(np.abs(np.diff(pixels, axis=axis)), axis=tuple(i for i in range(pixels.ndim) if i != axis))
    edge = float(np.abs(np.take(pixels, 0, axis=axis) - np.take(pixels, -1, axis=axis)).mean())
    typical = float(np.percentile(steps, 90)) if steps.size else 0.0
    return edge, typical


def _has_seam(pixels):
    return any(edge > max(10, normal * 2.5) for edge, normal in (seam_score(pixels, 0), seam_score(pixels, 1)))


class Checker:
    def __init__(self, report, source):
        self.report, self.source = report, source

    def data(self, name, label, limit, size_message):
        if not safe_path(name):
            self.report.error(label, f"{name!r} is not a safe relative file path")
        elif name == "pack.json" and label != "pack.json":
            self.report.error(label, "must reference an asset file")
        elif name not in self.source.entries:
            self.report.error(label, f"file {name!r} is missing or unreadable")
        else:
            self.report.files.add(name)
            if self.source.entries[name][0] > limit:
                self.report.error(label, size_message)
            else:
                try:
                    return self.source.read(name)
                except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
                    self.report.error(label, f"cannot read {name!r}: {exc}")
        return None

    def png(self, name, label, limit, *, frames=1):
        data = self.data(name, label, 16 * MIB, "entry exceeds 16 MB")
        if data is None:
            return None
        try:
            if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
                raise ValueError("must be PNG")
            if data[24] != 8:
                raise ValueError("PNG must have 8 bits per channel")
            with Image.open(io.BytesIO(data)) as image:
                w, h = image.size
                strip = frames and frames > 1
                if limit is not None and (h > limit or w > limit * (frames if strip else 1)):
                    raise ValueError(f"PNG dimensions exceed {limit} × {limit}")
                if strip and w * h > 16_777_216:
                    raise ValueError("a strip of tips has at most 16,777,216 pixels")
                if frames and frames > 1 and w != h * frames:
                    raise ValueError(f"must have {frames} square frames in a horizontal strip")
                image.verify()
            with Image.open(io.BytesIO(data)) as image:
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("PNG must be a still image")
                pixels = np.asarray(image.convert("RGBA")) if limit is not None else None
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
            self.report.error(label, f"{name!r}: {exc}")
            return None
        if len(data) > 4 * MIB or w * h > 8_388_608:
            self.report.warn(label, f"huge PNG {name!r} ({w} × {h}, {len(data):,} bytes)")
        return (pixels if limit is not None else (h, w)), data[25]

    def svg(self, name, label):
        data = self.data(name, label, 4 * MIB, "SVG exceeds 4 MB")
        if data is not None:
            try:
                parse_svg(data)
            except (ValueError, ET.ParseError, LookupError) as exc:
                self.report.error(label, f"{name!r}: {exc}")

    def _greyscale(self, pixels, label):
        if np.any(pixels[..., 0] != pixels[..., 1]) or np.any(pixels[..., 0] != pixels[..., 2]) or np.any(pixels[..., 3] != 255):
            self.report.error(label, "must be greyscale with opaque pixels")

    def brush(self, item, label):
        minimum = item.get("minSize", 1) + 0.5
        if item.get("maxSize", 120) < minimum:
            self.report.error(f"{label}: maxSize", f"must be {minimum:g} to 4000")
        dynamics = item.get("importedDynamics", {})
        if dynamics.get("maxOpacity", 1) < dynamics.get("minOpacity", 0):
            self.report.error(f"{label}.importedDynamics.maxOpacity", "must be at least minOpacity")
        style, frames = item.get("tipStyle", "tint"), item.get("tipFrames", 1)
        shape = item.get("shapeTexture")
        if style == "colour" and item.get("wetMix", False):
            self.report.error(f"{label}: tipStyle", "colour tips are for dry brushes only")
        if not shape and (style != "tint" or frames != 1):
            self.report.error(f"{label}: shapeTexture", "a styled or framed tip needs a PNG")
        repeat = item.get("rotationMode") == "followStroke" and item.get("startsAlongStroke", False)
        if item.get("bendsAlongStroke") and not bends(item):
            self.report.warn(f"{label}: bendsAlongStroke", "has no effect: only a tip PNG with rotationMode followStroke bends, without "
                             "rotationJitter, tiltFlatten, wetMix or pixelSnap")
        for key, kind in (("shapeTexture", "shape"), ("grainTexture", "grain")):
            name = item.get(key)
            if name is None:
                continue
            field = f"{label}: {key}"
            if name in STOCK and name.startswith(kind + "-"):
                if kind == "shape" and (frames != 1 or style == "colour"):
                    self.report.error(field, "stock tips have one frame and cannot be colour tips")
                continue
            loaded = self.png(name, field, 2048, frames=frames if kind == "shape" else 1)
            if loaded is None:
                continue
            pixels, colour_type = loaded
            if kind == "grain":
                self._greyscale(pixels, field)
                if _has_seam(pixels[..., 0]):
                    self.report.warn(field, "grain edges have a visible step when tiled")
                continue
            h, w = pixels.shape[:2]
            if w != h * frames:
                self.report.error(field, f"must have {frames} square tip frame(s) in a horizontal strip")
                continue
            if style == "tint":
                self._greyscale(pixels, field)
            elif style == "shaded":
                if np.any(pixels[..., 1] > pixels[..., 0]) or np.any(pixels[..., 3] != 255):
                    self.report.error(field, "shaded green must not exceed red coverage and pixels must be opaque")
            else:
                self.report.colour_tips.add(name)
                if colour_type != 6:
                    self.report.error(field, "colour tips must be RGBA PNGs")
            coverage = pixels[..., 3 if style == "colour" else 0]
            if item.get("shapeInvert", False) and style != "colour":
                coverage = 255 - coverage
            strips = np.split(coverage, frames, axis=1)
            if any(np.max(np.r_[frame[0], frame[-1], frame[:, 0], frame[:, -1]]) > 16 for frame in strips):
                self.report.warn(field, "tip has ink on its border")
            if item.get("rotationMode") == "followStroke":
                spacing = item.get("spacing", 0.08)
                if shape and repeat and any(_repeat_mismatch(frame, spacing) for frame in strips):
                    self.report.warn(f"{label}: spacing", "followStroke tip coverage does not match this repeat distance")
                if repeat and (item.get("pressureSize", 0.8) or item.get("sizeJitter", 0) or item.get("spacingJitter", 0)):
                    self.report.warn(f"{label}: spacing", "pressure, size jitter or spacing jitter can disturb a line repeat")

    def item(self, kind, item, label):
        if kind == "brushes":
            self.brush(item, label)
        elif kind in ("patterns", "stickers"):
            field = f"{label}: image"
            pattern = kind == "patterns"
            loaded = self.png(item["image"], field, 2048 if pattern else 4096)
            if loaded is not None:
                pixels, _ = loaded
                if pattern:
                    if "colours" in item and np.any(pixels[..., :3].sum(axis=2, dtype=np.uint16) > 255):
                        self.report.error(field, "tone map RGB channels must sum to at most 255 per pixel")
                    if _has_seam(pixels[..., :3]):
                        self.report.warn(field, "pattern edges have a visible step when tiled")
                elif np.all(pixels[..., 3] == 255):
                    self.report.error(field, "stickers must contain transparent pixels")
        elif kind == "gradients":
            _stop_order(item["stops"], f"{label}: stops", self.report)
        elif kind == "shapes":
            self.svg(item["svg"], f"{label}: svg")
        elif kind == "templates":
            if sum(layer.get("reference", False) for layer in item["layers"]) > 1:
                self.report.error(f"{label}: layers", "at most one layer may be a reference")
            for index, layer in enumerate(item["layers"]):
                field = f"{label}.layers[{index}]"
                if "svg" in layer:
                    self.svg(layer["svg"], f"{field}.svg")
                if "image" in layer:
                    self.png(layer["image"], f"{field}.image", 4096)
        elif kind == "looks":
            for index, step in enumerate(item["steps"]):
                if "gradient" in step:
                    _stop_order(step["gradient"], f"{label}.steps[{index}].gradient", self.report)
        elif kind == "generators":
            try:
                prepare(item)
            except GeneratorError as exc:
                self.report.error(f"{label}.{exc.field}", str(exc))


def _stop_order(stops, label, report):
    if any(b["at"] < a["at"] for a, b in zip(stops, stops[1:])):
        report.error(label, "stops must be in ascending position order")


def _repeat_mismatch(frame, spacing):
    width = frame.shape[1]
    distance = int(spacing * width + 0.5)
    cols = np.flatnonzero(np.max(frame, axis=0) > 25)
    if not cols.size:
        return False
    span = cols[-1] - cols[0] + 1
    if distance == 0:
        return True
    if span <= distance * 1.07:
        return False
    if distance >= width:
        return False
    left, right = cols[0], cols[-1] + 1 - distance
    if left >= right:
        return False
    a = frame[:, left:right]
    b = frame[:, left+distance:right+distance]
    union = np.maximum(a, b).sum()
    return union > 0 and np.minimum(a, b).sum() < 0.78 * union


def _item_label(kind, index, item):
    suffix = ""
    if isinstance(item, dict) and isinstance(item.get("id"), str):
        suffix = " " + json.dumps(item["id"][:60])
    return f"{kind}[{index}]{suffix}"


def _check_source(source, report):
    checker = Checker(report, source)
    data = checker.data("pack.json", "pack.json", 2 * MIB, "manifest exceeds 2 MB")
    if data is None:
        return
    try:
        pack = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_bad_constant, parse_float=_finite_double, parse_int=_integer)
    except (ValueError, RecursionError) as exc:
        report.error("pack.json", f"invalid UTF-8 JSON: {exc}")
        return
    root_rules = {**SCHEMA, "properties": {k: v for k, v in SCHEMA["properties"].items() if k != "contents"}}
    _validate(pack, root_rules, "", report)
    if not isinstance(pack, dict):
        return
    report.manifest = pack
    author = pack.get("author")
    if isinstance(pack.get("id"), str) and pack["id"].startswith("crowdraw."):
        if not isinstance(author, dict) or author.get("name") != "Crow Tech":
            report.error("id", "crowdraw. is reserved for Crow Tech")
    minimum = pack.get("minAppVersion")
    if isinstance(minimum, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", minimum):
        parts = tuple(int(part.lstrip("0") or "0") if len(part.lstrip("0")) <= 5 else 100000
                      for part in minimum.split("."))
        if parts < (2, 8, 0):
            report.error("minAppVersion", "format 1 requires CrowDraw 2.8.0 or later")
        elif "part" in pack and parts < (2, 9, 0):
            report.error("minAppVersion", "a part of a pack requires CrowDraw 2.9.0 or later")
    elif "part" in pack and minimum is None:
        report.error("minAppVersion", "is required in a part of a pack")
    if isinstance(pack.get("licence"), str) and pack["licence"] not in LICENCES:
        report.error("licence", "must be an SPDX licence identifier or CrowDraw-Pack-1.0")
    if isinstance(pack.get("cover"), str) and pack["cover"]:
        result = checker.png(pack["cover"], "cover", None)
        if result is not None:
            height, width = result[0]
            if width < 900 or height < 600 or width * 2 != height * 3:
                report.error("cover", "must be 3:2 and at least 900 × 600 pixels")
    contents = pack.get("contents")
    if not isinstance(contents, dict):
        if "contents" in pack:
            report.error("contents", "must be of type object")
        return
    if isinstance(pack.get("part"), list):
        here = [kind for kind in SCHEMA["properties"]["contents"]["properties"] if contents.get(kind)]
        if any(kind not in here for kind in pack["part"]) or any(kind not in pack["part"] for kind in here):
            report.error("part", "must name the kinds in contents, and only those")
        elif len(set(pack["part"])) != len(pack["part"]):
            report.error("part", "names a kind twice")
    for kind, rule in SCHEMA["properties"]["contents"]["properties"].items():
        items = contents.get(kind, [])
        if not isinstance(items, list):
            report.error(kind, "must be of type array")
            continue
        if len(items) > rule["maxItems"]:
            report.error(kind, "must contain at most 400 items")
        ids = set()
        for index, item in enumerate(items[:400]):
            label = _item_label(kind, index, item)
            before = len(report.issues)
            # Put immediate field errors after the item identifier for a readable diagnostic.
            _validate(item, rule["items"], label, report)
            for issue in report.issues[before:]:
                if issue.path.startswith(label + "."):
                    field = issue.path[len(label) + 1:]
                    if "." not in field and "[" not in field:
                        issue.path = f"{label}: {field}"
            valid = len(report.issues) == before
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                if item["id"] in ids:
                    report.error(f"{label}: id", "duplicate item id within this kind")
                ids.add(item["id"])
            if valid:
                checker.item(kind, item, label)
    for name in sorted(set(source.entries) - report.files):
        report.warn(name, "file is unused")


def check(path):
    """Return a structured report for a source directory or archive."""
    report = Report()
    with Source(path, report.error) as source:
        if source.count <= 2000 and source.total <= 128 * MIB:
            _check_source(source, report)
    return report
