"""Build a deterministic pack archive and optimise its PNG assets losslessly."""

import hashlib
import io
import json
from pathlib import Path
import tempfile
import zipfile
import zlib

import numpy as np
from PIL import Image, PngImagePlugin

from .archive import ARCHIVE_LIMIT, Source
from .check import check
from .part import split


def optimise_png(data, *, colour_tip=False):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data
    with Image.open(io.BytesIO(data)) as original:
        if getattr(original, "n_frames", 1) != 1:
            return data
        image = original
        info = original.info
        if colour_tip:
            image = original.convert("RGBA")
        elif original.mode != "L" and not info.get("icc_profile") and "transparency" not in info:
            rgba = np.asarray(original.convert("RGBA"))
            grey, green, blue, alpha = np.moveaxis(rgba, -1, 0)
            if np.array_equal(grey, green) and np.array_equal(grey, blue):
                image = Image.fromarray(grey) if np.all(alpha == 255) else Image.fromarray(rgba[..., (0, 3)])
        metadata = PngImagePlugin.PngInfo()
        for key, value in original.text.items():
            metadata.add_text(key, value)
        pos = 8
        while pos + 12 <= len(data):
            length = int.from_bytes(data[pos:pos+4], "big")
            tag = data[pos+4:pos+8]
            if tag == b"IDAT":
                break
            if tag in (b"gAMA", b"cHRM", b"sRGB") or (tag == b"sBIT" and image.mode == original.mode):
                metadata.add(tag, data[pos+8:pos+8+length])
            pos += length + 12
        options = {key: info[key] for key in ("icc_profile", "dpi", "exif", "transparency") if key in info}
        if colour_tip:
            options.pop("transparency", None)
        if image.mode == "P":
            options["bits"] = 8
        output = io.BytesIO()
        image.save(output, "PNG", optimize=True, pnginfo=metadata, **options)
        candidate = output.getvalue()
        if len(candidate) < len(data) or image.mode != original.mode:
            if len(candidate) <= 16 * 1024 * 1024:
                return candidate
        return data


def build(directory, output, report=None):
    """Check the source, then return the archive's byte count and SHA-512."""
    directory, output = Path(directory), Path(output)
    if not directory.is_dir():
        raise ValueError("build expects a pack directory")
    report = check(directory) if report is None else report
    if not report.ok:
        raise ValueError("pack has validation errors")
    if output.resolve() in {(directory / name).resolve() for name in report.files}:
        raise ValueError("output would overwrite a source file")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".crowpack-", dir=output.parent, delete=False) as temp:
        path = Path(temp.name)
    try:
        with Source(directory, report.error) as source, zipfile.ZipFile(path, "w", allowZip64=False) as archive:
            if not report.ok:
                raise ValueError("pack source changed after validation")
            for name in sorted(report.files):
                data = source.read(name)
                if name == "pack.json":
                    data = (json.dumps(report.manifest, sort_keys=True, indent=2) + "\n").encode("utf-8")
                    if len(data) > 2 * 1024 * 1024:
                        # Keep a large but valid manifest in its original representation.
                        data = source.read(name)
                elif data.startswith(b"\x89PNG\r\n\x1a\n"):
                    data = optimise_png(data, colour_tip=name in report.colour_tips)
                entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                packed = zlib.compress(data, level=9)
                if len(packed) < len(data):
                    archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
                else:
                    archive.writestr(entry, data, compress_type=zipfile.ZIP_STORED)
        length = path.stat().st_size
        if length > ARCHIVE_LIMIT:
            raise ValueError("built archive exceeds 64 MB")
        built = check(path)
        if not built.ok:
            report.issues.extend(built.issues)
            raise ValueError("built archive has validation errors")
        digest = hashlib.sha512()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        path.replace(output)
        return length, digest.hexdigest()
    finally:
        path.unlink(missing_ok=True)


def build_part(pack, output, kind, report=None):
    """Write only the items of one kind, from a pack's source or from the pack once it is built.

    Both give the same bytes. Returns the part's byte count and SHA-512.
    """
    pack, output = Path(pack), Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".crowpack-", dir=output.parent) as folder:
        whole, part = pack, Path(folder, "part")
        if pack.is_dir():
            whole = Path(folder, "whole")
            build(pack, whole, report)
        elif output.exists() and output.samefile(pack):
            raise ValueError("output would overwrite the pack")
        data = split(whole, kind)
        part.write_bytes(data)
        built = check(part)
        if not built.ok:
            raise ValueError("built part has validation errors: " + "; ".join(issue.message for issue in built.issues))
        part.replace(output)
    return len(data), hashlib.sha512(data).hexdigest()
