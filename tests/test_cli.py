import csv
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "media_audit.py"


def invoke(path):
    return subprocess.run(
        [sys.executable, str(CLI), str(path)],
        capture_output=True, encoding="utf-8", check=False, timeout=10,
    )


class AuditTests(unittest.TestCase):
    def test_csv_duplicates_unicode_and_no_changes(self):
        with tempfile.TemporaryDirectory() as target:
            root = Path(target)
            (root / "nested").mkdir()
            payloads = {"=sample.txt": b"abc", "nested/Tokyō, draft.txt": b"abc",
                        "other.txt": b"xyz", "empty.bin": b""}
            for name, payload in payloads.items():
                (root / name).write_bytes(payload)
            before = {p: (p.stat().st_mtime_ns, p.read_bytes())
                      for p in root.rglob("*") if p.is_file()}
            completed = invoke(root)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            entries = list(csv.DictReader(io.StringIO(completed.stdout)))
            self.assertEqual(len(entries), 4)
            self.assertEqual([row["relative_path"] for row in entries],
                             sorted("./" + name for name in payloads))
            for row in entries:
                payload = payloads[row["relative_path"][2:]]
                self.assertEqual(row["bytes"], str(len(payload)))
                self.assertEqual(row["sha256"], hashlib.sha256(payload).hexdigest())
                self.assertEqual(row["identical_paths"], "2" if payload == b"abc" else "1")
            after = {p: (p.stat().st_mtime_ns, p.read_bytes())
                     for p in root.rglob("*") if p.is_file()}
            self.assertEqual(before, after)

    def test_does_not_follow_symlinks(self):
        with tempfile.TemporaryDirectory() as target:
            base = Path(target)
            root = base / "in"
            root.mkdir()
            outside = base / "out"
            outside.mkdir()
            (outside / "outside.txt").write_text("synthetic", encoding="utf-8")
            try:
                (root / "linked-dir").symlink_to(outside, target_is_directory=True)
                (root / "linked-file").symlink_to(outside / "outside.txt")
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlinks unavailable: {exc}")
            completed = invoke(root)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(list(csv.DictReader(io.StringIO(completed.stdout))), [])
            self.assertIn("skipped=2", completed.stderr)
            self.assertEqual(invoke(root / "linked-dir").returncode, 2)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "named pipes unavailable")
    def test_skips_nonregular_files(self):
        with tempfile.TemporaryDirectory() as target:
            os.mkfifo(Path(target) / "pipe")
            completed = invoke(target)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(list(csv.DictReader(io.StringIO(completed.stdout))), [])
            self.assertIn("skipped=1", completed.stderr)

    def test_bad_root_never_prints_csv(self):
        with tempfile.TemporaryDirectory() as target:
            root = Path(target)
            (root / "file").touch()
            for path in (root / "missing", root / "file"):
                completed = invoke(path)
                self.assertEqual(completed.returncode, 2)
                self.assertEqual(completed.stdout, "")

    def test_empty_root_is_valid(self):
        with tempfile.TemporaryDirectory() as target:
            completed = invoke(target)
            self.assertEqual(completed.returncode, 0)
            self.assertEqual(list(csv.DictReader(io.StringIO(completed.stdout))), [])
            self.assertIn("files=0 skipped=0 errors=0", completed.stderr)


if __name__ == "__main__":
    unittest.main()
