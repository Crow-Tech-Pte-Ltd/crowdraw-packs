"""Read pack files with common path, size and ZIP checks."""

import os
from pathlib import Path
import stat
import struct
import zipfile


MIB = 1024 * 1024
ENTRY_LIMIT = 16 * MIB
ARCHIVE_LIMIT = 64 * MIB
TOTAL_LIMIT = 128 * MIB
COUNT_LIMIT = 2000
COMPRESSION = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)


def safe_path(name, *, directory=False):
    if directory and name.endswith("/"):
        name = name[:-1]
    return (bool(name) and "\\" not in name and ":" not in name and
            not any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in name) and
            all(part not in ("", ".", "..") for part in name.split("/")))


def _has_zip64(extra):
    offset = 0
    while offset + 4 <= len(extra):
        field, size = struct.unpack_from("<HH", extra, offset)
        if field == 1:
            return True
        offset += 4 + size
    return False


class Source:
    def __init__(self, path, error):
        self.path = Path(path)
        self.entries = {}
        self.archive = None
        self.error = error
        self.count = self.total = 0

    def __enter__(self):
        try:
            if self.path.is_symlink():
                self.error("pack", "symbolic link is forbidden")
            elif self.path.is_dir():
                self._directory()
            else:
                self._zip()
        except (OSError, zipfile.BadZipFile, NotImplementedError, UnicodeError, ValueError, struct.error) as exc:
            self.error("pack", f"cannot open pack: {exc}")
        if self.count > COUNT_LIMIT:
            self.error("pack", f"contains more than {COUNT_LIMIT:,} entries")
        if self.total > TOTAL_LIMIT:
            self.error("pack", "unpacked size exceeds 128 MB")
        return self

    def __exit__(self, *_):
        if self.archive is not None:
            self.archive.close()

    def _directory(self):
        for root, dirs, files in os.walk(self.path, onerror=lambda exc: self.error("pack", str(exc))):
            for name in sorted(dirs + files):
                path = Path(root, name)
                name = path.relative_to(self.path).as_posix()
                mode = path.lstat()
                if not safe_path(name):
                    self.error(name, "unsafe relative path")
                    if path.name in dirs:
                        dirs.remove(path.name)
                elif stat.S_ISLNK(mode.st_mode):
                    self.error(name, "symbolic link is forbidden")
                    if path.name in dirs:
                        dirs.remove(path.name)
                elif stat.S_ISREG(mode.st_mode):
                    self._add(name, mode.st_size, path)
                elif not stat.S_ISDIR(mode.st_mode):
                    self.error(name, "must be a regular file")

    def _add(self, name, size, entry):
        self.count += 1
        self.total += size
        if size > ENTRY_LIMIT:
            self.error(name, "entry exceeds 16 MB")
        elif entry is not None:
            self.entries[name] = (size, entry)

    def _zip(self):
        if self.path.stat().st_size > ARCHIVE_LIMIT:
            self.error("pack", "archive exceeds 64 MB")
            return
        # Inspect the end record and local extra fields as well as the central directory.
        with self.path.open("rb") as stream:
            end = zipfile._EndRecData(stream)
            if end is None:
                raise zipfile.BadZipFile("missing end of central directory")
            if end[0] == zipfile.stringEndArchive64:
                self.error("pack", "ZIP64 is forbidden")
                return
            if end[1] or end[2] or end[3] != end[4]:
                self.error("pack", "split archives are forbidden")
                return
            self.archive = zipfile.ZipFile(self.path)
            seen = set()
            for info in self.archive.infolist():
                name = info.orig_filename
                directory = info.is_dir()
                problems = []
                if not safe_path(name, directory=directory) or name != info.filename:
                    problems.append("unsafe relative path")
                key = name.rstrip("/")
                if key in seen:
                    problems.append("duplicate entry")
                seen.add(key)
                mode = stat.S_IFMT(info.external_attr >> 16)
                if mode == stat.S_IFLNK:
                    problems.append("symbolic link is forbidden")
                elif mode not in (0, stat.S_IFREG, stat.S_IFDIR):
                    problems.append("must be a regular file or directory")
                stream.seek(info.header_offset)
                header = stream.read(30)
                if len(header) != 30 or header[:4] != b"PK\x03\x04":
                    problems.append("invalid ZIP local header")
                else:
                    flags, method = struct.unpack_from("<HH", header, 6)
                    name_len, extra_len = struct.unpack_from("<HH", header, 26)
                    stream.seek(name_len, os.SEEK_CUR)
                    extra = stream.read(extra_len)
                    if info.flag_bits & 0x41 or flags & 0x41:
                        problems.append("encryption is forbidden")
                    if info.compress_type not in COMPRESSION or method not in COMPRESSION:
                        problems.append("ZIP entry must be stored or deflated")
                    elif method != info.compress_type:
                        problems.append("ZIP compression methods disagree")
                    if (_has_zip64(info.extra) or _has_zip64(extra) or
                            0xFFFFFFFF in struct.unpack_from("<II", header, 18)):
                        problems.append("ZIP64 is forbidden")
                for problem in problems:
                    self.error(name, problem)
                self._add(name, info.file_size, None if directory or problems else info)

    def read(self, name):
        _, entry = self.entries[name]
        if self.archive:
            return self.archive.read(entry)
        with entry.open("rb") as stream:
            data = stream.read(ENTRY_LIMIT + 1)
        if len(data) > ENTRY_LIMIT:
            raise ValueError("entry exceeds 16 MB")
        return data
