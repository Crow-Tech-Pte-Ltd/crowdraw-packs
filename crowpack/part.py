"""Take the items of one kind out of a built pack, as a pack file of its own."""

import json
import struct
import zipfile
import zlib

from .check import SCHEMA, STOCK


KINDS = tuple(SCHEMA["properties"]["contents"]["properties"])
# The first version that joins parts. An older one would put a part in place of the whole pack.
MIN_APP = (2, 9, 0)
EXTERNAL = 0o100644 << 16
DATE = 1 << 5 | 1   # 1 January 1980


def kinds(manifest):
    """The kinds a pack has items of, in the format's order."""
    contents = manifest.get("contents") or {}
    return [kind for kind in KINDS if contents.get(kind)]


def parts(manifest):
    """The kinds a pack can be split into: none unless it has two or more, and none for a part."""
    found = kinds(manifest)
    return found if len(found) > 1 and "part" not in manifest else []


def files(manifest):
    """Every file the manifest names."""
    contents = manifest.get("contents") or {}
    names = [manifest.get("cover")]
    for brush in contents.get("brushes") or []:
        names += [brush[key] for key in ("shapeTexture", "grainTexture") if brush.get(key) and brush[key] not in STOCK]
    for kind in ("patterns", "stickers"):
        names += [item["image"] for item in contents.get(kind) or []]
    names += [item["svg"] for item in contents.get("shapes") or []]
    for template in contents.get("templates") or []:
        names += [layer.get(key) for layer in template["layers"] for key in ("svg", "image")]
    return {name for name in names if name}


def _raw(archive, info):
    """An entry as it is stored: the split copies it, so its bytes don't depend on this machine's zlib."""
    stream = archive.fp
    stream.seek(info.header_offset)
    name, extra = struct.unpack_from("<HH", stream.read(30), 26)
    stream.seek(name + extra, 1)
    return stream.read(info.compress_size)


def _zip(entries):
    """A plain ZIP of (name, method, crc, size, raw) with nothing in it that varies."""
    body, directory = bytearray(), bytearray()
    for name, method, crc, size, raw in entries:
        encoded = name.encode("utf-8")
        fields = struct.pack("<5H3L2H", 20, 0 if name.isascii() else 0x800, method, 0, DATE, crc, len(raw), size, len(encoded), 0)
        directory += b"PK\x01\x02" + struct.pack("<H", 3 << 8 | 20) + fields + struct.pack("<3H2L", 0, 0, 0, EXTERNAL, len(body)) + encoded
        body += b"PK\x03\x04" + fields + encoded + raw
    end = struct.pack("<4H2LH", 0, 0, len(entries), len(entries), len(directory), len(body), 0)
    return bytes(body + directory + b"PK\x05\x06" + end)


def split(pack, kind):
    """The part of a built pack (a path or an open file) that holds its items of `kind`, as bytes.

    The same pack always gives the same bytes. Only pack.json is written anew.
    """
    with zipfile.ZipFile(pack) as archive:
        manifest = json.loads(archive.read("pack.json"))
        found = kinds(manifest)
        if "part" in manifest:
            raise ValueError("this file is already a part of a pack")
        if kind not in found:
            raise ValueError(f"the pack has no {kind}")
        if len(found) < 2:
            raise ValueError(f"the pack has only {kind}, so the whole pack is that part")
        manifest["part"] = [kind]
        manifest["contents"] = {kind: manifest["contents"][kind]}
        needs = tuple(map(int, manifest.get("minAppVersion", "0.0.0").split(".")))
        manifest["minAppVersion"] = ".".join(map(str, max(needs, MIN_APP)))
        data = (json.dumps(manifest, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        packer = zlib.compressobj(9, zlib.DEFLATED, -15)
        entries = [("pack.json", zipfile.ZIP_DEFLATED, zlib.crc32(data), len(data), packer.compress(data) + packer.flush())]
        for name in sorted(files(manifest)):
            info = archive.getinfo(name)
            entries.append((name, info.compress_type, info.CRC, info.file_size, _raw(archive, info)))
    return _zip(sorted(entries))
