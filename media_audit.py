#!/usr/bin/env python3
"""Print a read-only, SHA-256 file inventory as CSV."""

import argparse
import csv
import hashlib
import os
from pathlib import Path
import stat
import sys
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    path: str
    size: int
    digest: str


def stamp(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def hash_file(path: Path, expected: os.stat_result) -> tuple[int, str]:
    digest = hashlib.sha256()
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as handle:
        before = os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode) or stamp(before) != stamp(expected):
            raise OSError("entry changed before it could be read")
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
        if (stamp(before) != stamp(os.fstat(handle.fileno()))
                or stamp(before) != stamp(path.lstat())):
            raise OSError("entry changed while being read")
    return before.st_size, digest.hexdigest()


def is_redirect(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def scan(root: Path) -> tuple[list[Entry], int, int]:
    entries: list[Entry] = []
    skipped = 0
    errors = 0
    pending = [root]

    def problem(path: Path, exc: OSError) -> None:
        nonlocal errors
        errors += 1
        print(f"warning: {str(path.relative_to(root))!r}: {exc.strerror or str(exc)}",
              file=sys.stderr)

    while pending:
        directory = pending.pop()
        try:
            current = directory.lstat()
            if is_redirect(current) or not stat.S_ISDIR(current.st_mode):
                raise OSError("directory changed during the scan")
            with os.scandir(directory) as listing:
                children = sorted(listing, key=lambda item: item.name)
        except OSError as exc:
            problem(directory, exc)
            continue
        for child in children:
            path = Path(child.path)
            try:
                info = path.lstat()
                if is_redirect(info):
                    skipped += 1
                elif stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                elif stat.S_ISREG(info.st_mode):
                    size, digest = hash_file(path, info)
                    # The relative path prefix also prevents CSV formula interpretation.
                    entries.append(Entry("./" + path.relative_to(root).as_posix(),
                                         size, digest))
                else:
                    skipped += 1
            except OSError as exc:
                problem(path, exc)
    return sorted(entries, key=lambda item: item.path), skipped, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="local directory to audit")
    args = parser.parse_args()
    root = args.directory
    try:
        # Refuse a symlink/junction as the requested root, then take its absolute path.
        info = root.lstat()
        if is_redirect(info) or not stat.S_ISDIR(info.st_mode):
            raise OSError("root must be a directory, not a symlink or junction")
        root = root.resolve(strict=True)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="")
    entries, skipped, errors = scan(root)
    counts = Counter((item.size, item.digest) for item in entries)
    writer = csv.writer(sys.stdout, lineterminator="\r\n")
    writer.writerow(("relative_path", "bytes", "sha256", "identical_paths"))
    for item in entries:
        writer.writerow((item.path, item.size, item.digest,
                         counts[item.size, item.digest]))
    print(f"files={len(entries)} skipped={skipped} errors={errors}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
