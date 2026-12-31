from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from crowpack.__main__ import main
from crowpack.build import build, build_part
from crowpack.check import check
from crowpack.part import KINDS, files, parts, split
from crowpack.starter import new


class PartTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source, self.pack = self.root/"source", self.root/"whole.crowpack"
        new(self.source, "examples.garden", "Garden")
        build(self.source, self.pack)

    def change(self, **fields):
        path = self.source/"pack.json"
        manifest = json.loads(path.read_text())
        manifest.update(fields)
        path.write_text(json.dumps(manifest))
        build(self.source, self.pack)
        return manifest

    def test_each_part_is_a_pack_with_one_kind_and_its_files(self):
        with zipfile.ZipFile(self.pack) as whole:
            manifest = json.loads(whole.read("pack.json"))
            self.assertEqual(parts(manifest), list(KINDS))
            for kind in KINDS:
                output = self.root/f"{kind}.crowpack"
                size, sha = build_part(self.pack, output, kind)
                self.assertEqual((size, sha), (output.stat().st_size, hashlib.sha512(output.read_bytes()).hexdigest()))
                self.assertLess(size, self.pack.stat().st_size)
                report = check(output)
                self.assertTrue(report.ok, report.issues)
                self.assertFalse([issue for issue in report.issues if "unused" in issue.message])
                part = report.manifest
                self.assertEqual(part["part"], [kind])
                self.assertEqual(part["contents"], {kind: manifest["contents"][kind]})
                self.assertEqual(part["minAppVersion"], "2.9.0")
                same = [key for key in manifest if key not in ("contents", "minAppVersion")]
                self.assertEqual({key: part[key] for key in same}, {key: manifest[key] for key in same})
                with zipfile.ZipFile(output) as archive:
                    self.assertEqual(set(archive.namelist()), files(part) | {"pack.json"})
                    for name in files(part):
                        self.assertEqual(archive.read(name), whole.read(name))

    def test_the_same_pack_always_gives_the_same_bytes(self):
        first = split(self.pack, "shapes")
        self.assertEqual(first, split(io.BytesIO(self.pack.read_bytes()), "shapes"))
        # From the source as well, and whatever order the manifest is written in.
        path = self.source/"pack.json"
        path.write_text(json.dumps(dict(reversed(json.loads(path.read_text()).items()))))
        output = self.root/"shapes.crowpack"
        build_part(self.source, output, "shapes")
        self.assertEqual(first, output.read_bytes())
        # And of an archive in another order.
        shuffled = io.BytesIO()
        with zipfile.ZipFile(self.pack) as whole, zipfile.ZipFile(shuffled, "w") as archive:
            for info in reversed(whole.infolist()):
                archive.writestr(info, whole.read(info), info.compress_type, 9)
        self.assertEqual(first, split(shuffled, "shapes"))

    def test_a_later_version_keeps_its_own_needs(self):
        self.change(minAppVersion="3.1.0")
        build_part(self.pack, self.root/"part", "looks")
        self.assertEqual(check(self.root/"part").manifest["minAppVersion"], "3.1.0")

    def test_what_cannot_be_split_is_refused(self):
        manifest = json.loads((self.source/"pack.json").read_text())
        build_part(self.pack, self.root/"part", "looks")
        with self.assertRaisesRegex(ValueError, "already a part"):
            split(self.root/"part", "looks")
        self.change(contents={"looks": manifest["contents"]["looks"], "shapes": []})
        self.assertEqual(parts(check(self.pack).manifest), [])
        with self.assertRaisesRegex(ValueError, "only looks"):
            split(self.pack, "looks")
        with self.assertRaisesRegex(ValueError, "no shapes"):
            split(self.pack, "shapes")
        with self.assertRaisesRegex(ValueError, "overwrite"):
            build_part(self.pack, self.pack, "looks")

    def test_check_refuses_a_part_that_misleads(self):
        def problems(**fields):
            self.source.joinpath("pack.json").write_text(json.dumps({**manifest, **fields}))
            return {issue.path for issue in check(self.source).issues if issue.level == "error"}

        manifest = json.loads((self.source/"pack.json").read_text())
        manifest["contents"] = {kind: manifest["contents"][kind] for kind in ("looks", "palettes")}
        self.assertEqual(problems(minAppVersion="2.9.0", part=["palettes", "looks"]), set())
        self.assertEqual(problems(minAppVersion="2.8.0", part=["palettes", "looks"]), {"minAppVersion"})
        for part in (["looks"], ["looks", "palettes", "shapes"], ["looks", "palettes", "looks"]):
            self.assertEqual(problems(minAppVersion="2.9.0", part=part), {"part"})
        for part in ([], "looks", ["holograms"], [{}]):
            self.assertTrue(problems(minAppVersion="2.9.0", part=part), part)
        del manifest["minAppVersion"]
        self.assertEqual(problems(part=["palettes", "looks"]), {"minAppVersion"})

    def test_command_line(self):
        def run(*arguments):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                return main(["build", *map(str, arguments)])

        output = self.root/"out.crowpack"
        self.assertEqual(run(self.source, "--only", "prompts", "-o", output), 0)
        self.assertEqual(check(output).manifest["part"], ["prompts"])
        self.assertEqual(run(self.pack, "--only", "looks", "-o", output), 0)
        self.assertEqual(check(output).manifest["part"], ["looks"])
        self.assertEqual(run(output, "--only", "looks", "-o", self.root/"again"), 1)
        self.assertFalse((self.root/"again").exists())


if __name__ == "__main__":
    unittest.main()
