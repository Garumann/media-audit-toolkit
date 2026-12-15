# Media Audit Toolkit

Inventory a local folder, compare files by SHA-256, and review matching paths in a CSV. The tool reports what it finds. It does not move, delete, rename, or edit files.

## Run an audit

Requires Python 3.10 or newer. No packages to install. Write the report **outside** the directory being scanned, so it does not become another input file.

```sh
python media_audit.py "/path/to/media" > audit.csv
```

The report contains `relative_path`, `bytes`, `sha256`, and `identical_paths`. A value of 2 means two paths in this scan have the same length and SHA-256. It includes the current row in that count. The report uses UTF-8; import it as UTF-8 in a spreadsheet if needed. A progress summary and warnings go to standard error, separate from the CSV.

Exit status: **0** for a completed scan, **1** for a partial inventory with read errors, and **2** when the input directory is invalid. Links, junctions, and non-regular entries are skipped and counted separately, not treated as successful reads.

## Try it with synthetic files

From the repository root in a POSIX shell:

```sh
demo=$(mktemp -d)
mkdir "$demo/media"
printf 'abc' > "$demo/media/frame-a.txt"
printf 'abc' > "$demo/media/frame-b.txt"
printf 'xyz' > "$demo/media/notes.txt"
python media_audit.py "$demo/media" > "$demo/audit.csv"
cat "$demo/audit.csv"
```

The two frame paths share the digest starting with `ba7816bf` and show `identical_paths=2`. Notes shows `identical_paths=1`.

## What this does not prove

- A match is a content match, not a recommendation to delete. Hard links can give one physical file multiple matching paths, so the count is not a storage savings estimate.
- It does not identify visually similar pictures or compare embedded metadata apart from hashing the complete file.
- It streams file contents in 1 MiB chunks and retains inventory rows in memory. Large trees can take time.
- Run it on a stable, trusted directory for a reliable result. It detects common concurrent changes while reading a file but is not a filesystem snapshot or a security boundary for concurrently edited directory trees.
- Reports reveal filenames and content fingerprints. Review them before sharing.

## Tests

```sh
python -B -m unittest discover -s tests -v
```
