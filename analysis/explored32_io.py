"""Read and write the explored32 table, split into bias bands.

results/explored32/ holds one CSV per 0.01 band of exact bias
(explored32_0.09.csv = [0.09, 0.10), ...) plus explored32_0.30plus.csv for
everything at or above TAIL. A score never changes, so a row stays in its band
and a new campaign only rewrites the bands it adds mixers to (small git diffs,
every file far below GitHub's 100 MB limit). Each file has the same header and
is sorted by bias; reading the bands in name order gives the whole table sorted.

    import explored32_io
    for r in csv.DictReader(explored32_io.open_all()): ...
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "results" / "explored32"
HEADER = ["spec", "s0", "m0", "s1", "m1", "s2", "bias", "n_sources", "sources"]
TAIL = 0.30


def band_name(bias):
    if bias >= TAIL:
        return f"explored32_{TAIL:.2f}plus.csv"
    return f"explored32_{int(bias * 100) / 100:.2f}.csv"


def paths():
    """Band files in bias order (the tail file sorts last)."""
    return sorted(DIR.glob("explored32_*.csv"))


class open_all:
    """File-like iterable over all bands as one CSV (a single header line).
    Usable as `with open_all() as f:` and passed to csv.DictReader."""

    def __iter__(self):
        first = True
        for p in paths():
            with open(p, newline="") as f:
                head = next(f, None)
                if head is None:
                    continue
                if first:
                    yield head
                    first = False
                yield from f

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def write(rows):
    """rows: lists in HEADER order, sorted by bias (column 6). Rewrites DIR."""
    DIR.mkdir(parents=True, exist_ok=True)
    bands = {}
    for row in rows:
        bands.setdefault(band_name(float(row[6])), []).append(row)
    for p in paths():
        if p.name not in bands:
            p.unlink()
    for name, rs in bands.items():
        with open(DIR / name, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(HEADER)
            w.writerows(rs)
