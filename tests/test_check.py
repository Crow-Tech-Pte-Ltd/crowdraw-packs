from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import warnings
import zipfile

import numpy as np
from PIL import Image

from crowpack.__main__ import main
from crowpack.archive import MIB
from crowpack.check import check
from crowpack.schema_source import BRUSH, SCHEMA


class PackCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = dict(format="com.crowtech.crowdraw.pack", formatVersion=1, id="example.pack",
                             version="1.0.0", name="Test", licence="CC0-1.0", contents={})

    def save(self):
        path = self.root / "pack.json"
        path.write_text(json.dumps(self.manifest), encoding="utf-8")
        return path

    def item(self, kind, **values):
        item = {"id": "sample", "name": "Sample", **values}
        self.manifest["contents"].setdefault(kind, []).append(item)
        return item

    def png(self, name="image.png", mode="L", size=(24, 24), colour=0):
        Image.new(mode, size, colour).save(self.root / name)
        return name

    def expect(self, fragment, *, level="error", path=None, save=True):
        if save:
            self.save()
        report = check(path or self.root)
        messages = [f"{i.path} {i.message}" for i in report.issues if i.level == level]
        self.assertTrue(any(fragment in message for message in messages), messages)
        self.assertEqual(report.ok, level != "error", report.issues)
        return report

    def zip(self, extra=(), *, manifest_name="pack.json"):
        path = self.root / "archive.crowpack"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(manifest_name, self.save().read_bytes())
            for name, data in extra:
                archive.writestr(name, data)
        return path


class ManifestTests(PackCase):
    def test_root_rules(self):
        defaults = self.manifest.copy()
        bad = [
            ("format", "zip", "format must be"), ("formatVersion", 2, "requires a newer version"),
            ("formatVersion", True, "type integer"), ("id", "Crow.Draw", "id must match"),
            ("id", "a.b", "id must match"), ("id", "crowdraw.pack", "reserved for Crow Tech"),
            ("version", "1.2", "version must match"), ("name", "x"*41, "40 characters"),
            ("summary", "x"*121, "120 characters"), ("description", "x"*2001, "2,000 characters"),
            ("licence", "MIT OR GPL-3.0", "SPDX licence identifier"),
            ("licence", "Fake", "SPDX licence identifier"),
            ("category", "other-app", "category must be one of"), ("tags", [42], "tags[0]"),
            ("author", {"url": "example.com"}, "author.name is required"),
            ("minAppVersion", "2.7.99", "requires CrowDraw 2.8.0"), ("contents", [], "type object"),
        ]
        for field, value, fragment in bad:
            with self.subTest(field=field, value=str(value)[:80]):
                self.manifest = {**defaults, field: value}
                self.expect(fragment)

    def test_required_identity_and_extension_keys(self):
        self.save()
        self.assertTrue(check(self.root).ok)
        self.manifest.update(extra={"unrecognised": True}, id="crowdraw.pack", author={"name": "Crow Tech"})
        self.manifest["contents"].update(futureKind={"sentinel": True})
        self.item("brushes", futureSetting=42)
        self.save()
        self.assertEqual(check(self.root).issues, [])
        for key in ("id", "name", "version", "format", "formatVersion", "licence", "contents"):
            with self.subTest(required=key):
                value = self.manifest.pop(key)
                self.expect(f"{key} is required")
                self.manifest[key] = value

    def test_json_encoding_size_and_depth(self):
        path = self.save()
        for data, message in (
            (b"\xff\xfe", "UTF-8 JSON"), (b'{"name":1,"name":2}', "duplicate key"),
            (b'{"name":NaN}', "not a JSON number"), (b'{"name":1e1000}', "finite number"),
            (b"["*20_000 + b"]"*20_000, "invalid UTF-8 JSON"), (b"0"*(2*MIB+1), "manifest exceeds 2 MB"),
        ):
            with self.subTest(message=message):
                path.write_bytes(data)
                self.expect(message, save=False)
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["check", str(self.root), "--json"]), 1)
        self.assertEqual(json.loads(output.getvalue())["issues"][0]["path"], "pack.json")

    def test_cover(self):
        self.manifest["cover"] = self.png(size=(600, 400))
        self.expect("at least 900")
        self.png(size=(900, 601))
        self.expect("must be 3:2")
        self.png(size=(900, 600))
        self.save()
        self.assertTrue(check(self.root).ok)

    def test_item_count_ids_and_names(self):
        self.manifest["contents"]["prompts"] = [
            {"id": f"p{i}", "name": "Prompt", "text": "A drawing."} for i in range(401)
        ]
        self.expect("at most 400 items")
        del self.manifest["contents"]["prompts"]
        self.item("brushes", id="x")
        self.item("brushes", id="x")
        self.expect("duplicate item id")
        self.manifest["contents"]["brushes"].pop()
        self.item("prompts", id="x", text="A drawing.")
        self.save()
        self.assertTrue(check(self.root).ok)
        self.item("brushes", id="BAD", name="x"*41)
        report = self.expect("id must match")
        self.assertTrue(any("40 characters" in i.message for i in report.issues))

    def test_all_brush_settings_at_defaults_and_range_limits(self):
        item = self.item("brushes")
        for key, (rule, default, _) in BRUSH.items():
            with self.subTest(setting=key):
                if default is not None:
                    item[key] = default
                    self.save()
                    self.assertTrue(check(self.root).ok, check(self.root).issues)
                    del item[key]
                if "maximum" in rule:
                    item[key] = rule["maximum"]+1
                    self.expect(f": {key} must be")
                    del item[key]
        for key, value, message in (
            ("spacing", 0.0049, 'brushes[0] "sample": spacing must be 0.005 to 10'),
            ("minSize", 120, "maxSize must be 120.5 to 4000"),
            ("tipFrames", 1.5, "type integer"),
            ("rotationMode", "spline", "rotationMode must be one of"),
            ("accumulation", "add", "accumulation must be one of"),
            ("pressureSize", True, "type number"),
            ("importedDynamics", {"minOpacity": .8, "maxOpacity": .4}, "must be at least minOpacity"),
            ("importedDynamics", {"longitudinalScatter": 21}, "must be 0 to 20"),
            ("importedInfo", {"substitutions": ["x"*161], "adjustments": [], "omittedSettings": 0}, "160 characters"),
        ):
            with self.subTest(setting=key, value=value):
                item[key] = value
                self.expect(message)
                del item[key]

    def test_assets_and_png_modes(self):
        item = self.item("brushes", shapeTexture="../bad.png")
        self.expect("not a safe relative file path")
        item["shapeTexture"] = "shape-pencil"
        self.save()
        self.assertTrue(check(self.root).ok)
        item["shapeTexture"] = "shape-missing"
        self.expect("missing or unreadable")
        item["shapeTexture"] = self.png(size=(40, 24))
        self.expect("square tip frame")
        item.update(tipFrames=2)
        item["shapeTexture"] = self.png(size=(48, 24))
        self.save()
        self.assertTrue(check(self.root).ok)
        self.png(mode="1", size=(48, 24))
        self.expect("8 bits per channel")
        self.png(mode="RGB", size=(48, 24), colour=(2, 3, 2))
        self.expect("greyscale")
        item.pop("shapeTexture")
        self.expect("framed tip needs a PNG")
        item.update(shapeTexture=self.png(mode="RGB", size=(48, 24), colour=(40, 41, 0)), tipStyle="shaded")
        self.expect("green must not exceed red")
        item.update(tipStyle="colour")
        self.expect("RGBA PNGs")
        self.png(mode="RGBA", size=(48, 24))
        item["wetMix"] = True
        self.expect("dry brushes only")
        del item["wetMix"]
        self.png(mode="RGBA", size=(2100, 1050))
        self.save()
        self.assertTrue(check(self.root).ok)
        self.png(mode="RGBA", size=(4200, 2100))
        self.expect("2048 × 2048")
        item.update(tipFrames=16)
        self.png(mode="RGBA", size=(16 * 1025, 1025))
        self.expect("16,777,216 pixels")

    def test_png_warnings(self):
        item = self.item("brushes", shapeTexture=self.png("tip.png", colour=255),
                         grainTexture=self.png("grain.png"))
        grain = np.tile(np.arange(32, dtype=np.uint8)*8, (32, 1))
        Image.fromarray(grain).save(self.root/"grain.png")
        self.expect("tip has ink on its border", level="warning")
        self.expect("grain edges have a visible step", level="warning")
        item.update(rotationMode="followStroke", startsAlongStroke=True, pressureSize=0, spacing=.3)
        tip = np.zeros((96, 96), dtype=np.uint8)
        tip[40:47, 22:74] = 255
        tip[34:54, 42:55] = 255
        Image.fromarray(tip).save(self.root/"tip.png")
        self.expect("does not match this repeat distance", level="warning")
        item.update(spacing=1, bendsAlongStroke=True)
        self.save()
        self.assertFalse([i for i in check(self.root).issues if "bendsAlongStroke" in str(i)])
        item["rotationJitter"] = .1
        self.expect("bendsAlongStroke has no effect", level="warning")
        del item["rotationJitter"]
        self.png("unused.png")
        self.expect("unused.png file is unused", level="warning")
        self.manifest["cover"] = self.png("big.png", size=(3900, 2600))
        self.expect("huge PNG", level="warning")

    def test_pattern_palette_and_gradient(self):
        pattern = self.item("patterns", image=self.png(mode="RGB", colour=(90, 120, 80)), colours=["#234567", "#FFFFFF"])
        self.expect("sum to at most 255")
        del pattern["colours"]
        self.save()
        self.assertTrue(check(self.root).ok)
        pattern["colours"] = ["#000000"]
        self.expect("2 to 4 entries")
        del pattern["colours"]
        palette = self.item("palettes", colours=["#000000"]*31)
        self.expect("2 to 30 entries")
        palette["colours"] = ["red", "#FFFFFF"]
        self.expect("colours[0] must match")
        palette["colours"][0] = "#AA0033"
        gradient = self.item("gradients", stops=[{"at": 1, "colour": "#AA0033"}, {"at": 0, "colour": "#FFFFFF"}])
        self.expect("ascending position order")
        gradient["stops"][0]["at"] = -.01
        self.expect("stops[0].at must be 0 to 1")
        gradient["stops"] *= 7
        self.expect("2 to 12 entries")

    def test_svg_and_sticker_safety(self):
        self.item("shapes", svg="shape.svg")
        file = self.root/"shape.svg"
        for source, fragment in (
            ("<!DOCTYPE svg><svg/>", "DOCTYPE"),
            ('<!DOCTYPE svg [<!ENTITY x "test">]><svg>&x;</svg>', "entities"),
            ('<svg><script>1</script></svg>', "script"),
            ('<svg><path onload="1"/></svg>', "onload"),
            ('<svg><image href="https://example.com/p.png"/></svg>', "external links"),
            ('<svg><path style="fill:url(https://example.com/p.svg)"/></svg>', "external links"),
            ('<svg><style>@font-face {font-family:a}</style></svg>', "fonts"),
            ('<svg><path style="font-family:Inter"/></svg>', "fonts"),
            ('<svg><text>Text</text></svg>', "forbidden"),
            ("<svg>", "no element found"),
        ):
            with self.subTest(fragment=fragment):
                file.write_text(source, encoding="utf-8")
                self.expect(fragment)
        file.write_bytes("<!DOCTYPE svg><svg/>".encode("utf-16"))
        self.expect("DOCTYPE")
        file.write_bytes(b"<svg/>" + b" "*(4*MIB))
        self.expect("4 MB")
        file.write_text('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 L1 1"/></svg>', encoding="utf-8")
        sticker = self.item("stickers", image=self.png(mode="RGB", colour="white"))
        self.expect("transparent pixels")
        self.png(mode="RGBA", size=(4097, 1))
        self.expect("4096 × 4096")
        self.png(mode="RGBA")
        self.save()
        self.assertTrue(check(self.root).ok)

    def test_template_layers(self):
        template = self.item("templates", width=16, height=16384, layers=[{"name": "Blank"}])
        self.save()
        self.assertTrue(check(self.root).ok)
        template["width"] = 15
        self.expect("16 to 16384")
        template["width"] = 16
        template["layers"] = []
        self.expect("1 to 24 entries")
        layer = {"name": "Both", "image": "image.png", "svg": "asset.svg"}
        template["layers"] = [layer]
        self.expect("only one of svg or image")
        layer.pop("svg")
        layer["image"] = self.png(mode="RGBA")
        layer["opacity"] = 1.5
        self.expect("opacity must be 0 to 1")
        del layer["opacity"]
        layer["blend"] = "unknown"
        self.expect("blend must be one of")
        layer["blend"] = "multiply"
        layer["reference"] = True
        template["layers"].append({"name": "Another", "reference": True})
        self.expect("at most one layer")
        template["layers"] *= 13
        self.expect("1 to 24 entries")

    def test_looks_and_prompts(self):
        look = self.item("looks", steps=[])
        self.expect("1 to 8 entries")
        step = {"adjust": "unknown"}
        look["steps"] = [step]
        self.expect("adjust must be one of")
        step["adjust"] = "curves"
        for key, value, fragment in (
            ("amount", 1.1, "0 to 1"), ("hue", -1.1, "-1 to 1"), ("shadows", [0, 0], "3 entries"),
            ("preserveLuminosity", 1, "type boolean"), ("master", [[0, 1]], "2 to 16 entries"),
            ("red", [[0, 1], [1, 1.5]], "0 to 1"), ("angle", "45", "type number"),
            ("noiseStyle", 3, "0 to 2"), ("noiseColor", 0, "type boolean"),
            ("noiseScale", -.1, "0 to 1"), ("bloomBurn", 2, "0 to 1"), ("vignetteSoftness", 2, "0 to 1"),
            ("chromaticFalloff", -.1, "0 to 1"), ("glitchStyle", 4, "0 to 3"),
            ("halftoneStyle", 1.5, "type integer"),
        ):
            with self.subTest(key=key):
                step[key] = value
                self.expect(fragment)
                del step[key]
        look["steps"] = [step]*9
        self.expect("1 to 8 entries")
        look["steps"] = [step]
        prompt = self.item("prompts", text="x"*161, aspect="panorama")
        self.expect("160 characters")
        self.expect("aspect must be one of")
        prompt.update(text="Draw the room.", aspect="landscape")
        self.save()
        self.assertTrue(check(self.root).ok)

    def test_generator_rules(self):
        control = {"id": "copies", "name": "Copies", "min": 1, "max": 10, "default": 3}
        path = {"repeat": "copies", "points": "20", "x": "cos(t*tau)", "y": "sin(t*tau)"}
        item = self.item("generators", controls=[control], paths=[path])
        self.save()
        self.assertTrue(check(self.root).ok)
        path["repeat"] = "0"
        self.save()
        self.assertTrue(check(self.root).ok)
        path["repeat"] = "copies"
        item["controls"] = [control]*9
        self.expect("0 to 8 entries")
        item["controls"] = [control, control.copy()]
        self.expect("duplicate or reserved name")
        item["controls"] = [control]
        for key, value, error in (
            ("id", "Bad_", "must match"), ("id", "t", "reserved name"),
            ("default", 12, "between min and max"), ("step", 0, "greater than 0"),
        ):
            old = control.get(key)
            control[key] = value
            self.expect(error)
            if old is None:
                del control[key]
            else:
                control[key] = old
        item["paths"] *= 17
        self.expect("0 to 16 entries")
        item["paths"] = [path]
        for key, value, error in (
            ("repeat", "2001", "0 to 2000"), ("repeat", "1/0", "must evaluate"),
            ("points", "1", "2 to 5000"), ("points", "5001", "2 to 5000"),
            ("width", "x"+" "*2000, "2,000 characters"),
            ("x", "unlisted(t)", "unknown function"), ("y", "foo", "unknown name"),
            ("when", "sin(1, 2)", "takes 1 argument"),
            ("let", [["second", "later"], ["later", "1"]], "unknown name"),
            ("let", [["t", "1"]], "reserved name"), ("closed", 1, "type boolean"),
        ):
            with self.subTest(key=key, value=str(value)[:80]):
                old = path.get(key)
                path[key] = value
                self.expect(error)
                if old is None:
                    del path[key]
                else:
                    path[key] = old
        path.update(repeat="20", points="5000")
        self.expect("60,000 points")


    def test_a_path_has_at_most_64_names(self):
        path = {"points": "2", "x": "t", "y": "a0", "let": [[f"a{k}", "t"] for k in range(64)]}
        self.item("generators", controls=[], paths=[path])
        self.save()
        self.assertTrue(check(self.root).ok)
        path["let"].append(["a64", "t"])
        self.expect("0 to 64 entries")

    def test_schema_file_matches_reference(self):
        from crowpack.check import SCHEMA as BUNDLED
        self.assertEqual(BUNDLED, SCHEMA)


class ArchiveTests(PackCase):
    def test_zip_path_rules(self):
        for name in ("/absolute", "../outside", "a/../b", "a/./b", "a//b", "a\\b", "C:/x"):
            with self.subTest(name=name):
                self.expect("unsafe relative path", path=self.zip([(name, b"")]), save=False)
        for name in ("asset/unused", "unused-file"):
            self.expect("file is unused", level="warning", path=self.zip([(name, b"")]), save=False)

    def test_duplicate_symlink_encryption_compression_zip64(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            self.expect("duplicate entry", path=self.zip([("pack.json", b"{}")]), save=False)
        link = zipfile.ZipInfo("link")
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        self.expect("symbolic link", path=self.zip([(link, b"target")]), save=False)
        path = self.zip()
        data = bytearray(path.read_bytes())
        central = data.index(b"PK\x01\x02")
        for bit, fragment in ((1, "encryption"), (64, "encryption")):
            altered = data.copy()
            struct.pack_into("<H", altered, 6, bit)
            struct.pack_into("<H", altered, central+8, bit)
            path.write_bytes(altered)
            self.expect(fragment, path=path, save=False)
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_BZIP2) as archive:
            archive.writestr("pack.json", self.save().read_bytes())
        self.expect("stored or deflated", path=path, save=False)
        with zipfile.ZipFile(path, "w") as archive:
            with archive.open("pack.json", "w", force_zip64=True) as stream:
                stream.write(self.save().read_bytes())
        self.expect("ZIP64", path=path, save=False)

    def test_limits_and_missing_manifest(self):
        path = self.root/"archive.crowpack"
        with path.open("wb") as stream:
            stream.truncate(64*MIB+1)
        self.expect("archive exceeds 64 MB", path=path, save=False)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("nested/pack.json", b"{}")
        self.expect("pack.json file", path=path, save=False)
        path = self.zip([(f"asset{i}", b"") for i in range(2000)])
        self.expect("more than 2,000 entries", path=path, save=False)
        path.unlink()
        for i in range(9):
            with (self.root/f"large{i}").open("wb") as stream:
                stream.truncate(16*MIB + (i == 0))
        self.expect("unpacked size exceeds 128 MB")
        self.expect("entry exceeds 16 MB")

    def test_directory_symlinks_and_bad_archive(self):
        self.save()
        (self.root/"file-link").symlink_to("pack.json")
        (self.root/"broken-link").symlink_to("missing")
        self.expect("symbolic link")
        path = self.root/"invalid.crowpack"
        path.write_bytes(b"invalid")
        self.expect("cannot open pack", path=path, save=False)
