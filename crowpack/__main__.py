"""Command line entry point for the CrowDraw pack toolkit."""

import argparse
import json
from pathlib import Path
import sys
import zipfile

from .build import build, build_part
from .check import check
from .formula import vector_table
from .part import KINDS
from .preview import preview
from .starter import new


def _issues(report):
    for issue in report.issues:
        field, separator, setting = issue.path.partition(": ")
        if separator:
            print(f"{issue.level}: {field}: {setting} {issue.message}", file=sys.stderr)
        else:
            print(f"{issue.level}: {issue.path}: {issue.message}", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m crowpack", description="Make and preview CrowDraw packs.")
    commands = parser.add_subparsers(dest="command", required=True)
    starter = commands.add_parser("new", help="Create a starter pack.")
    starter.add_argument("path", type=Path, metavar="DIR")
    starter.add_argument("--id", required=True)
    starter.add_argument("--name", required=True)
    checker = commands.add_parser("check", help="Validate a directory or archive.")
    checker.add_argument("path", type=Path, metavar="DIR|FILE")
    checker.add_argument("--json", action="store_true", help="Report machine-readable issues.")
    builder = commands.add_parser("build", help="Build a deterministic archive.")
    builder.add_argument("path", type=Path, metavar="DIR|FILE", help="A pack directory. With --only, also a built pack.")
    builder.add_argument("-o", "--output", type=Path, required=True)
    builder.add_argument("--only", choices=KINDS, metavar="KIND", help=f"Build the part with one kind: {', '.join(KINDS)}.")
    painter = commands.add_parser("preview", help="Render items and a pack contact sheet.")
    painter.add_argument("path", type=Path, metavar="DIR|FILE")
    painter.add_argument("-o", "--output", type=Path, required=True)
    commands.add_parser("vectors", help="Print the format 1 formula test vectors.")
    args = parser.parse_args(argv)
    try:
        if args.command == "vectors":
            print(vector_table())
            return 0
        if args.command == "new":
            new(args.path, args.id, args.name)
            print(args.path / "pack.json")
            return 0
        report = check(args.path)
        if args.command == "check" and args.json:
            print(json.dumps(report.json(), indent=2))
        else:
            _issues(report)
        if not report.ok:
            return 1
        if args.command == "check":
            if not args.json:
                print(f"{args.path}: valid CrowDraw pack")
        elif args.command == "build":
            size, sha = build_part(args.path, args.output, args.only, report) if args.only else build(args.path, args.output, report)
            print(f"{args.output}  {size:,} bytes  SHA-512 {sha}")
        else:
            print(preview(args.path, args.output, report))
        return 0
    except (ValueError, OSError, zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
