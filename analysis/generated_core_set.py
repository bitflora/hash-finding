"""Race-campaign start set from analysis/core_gen.py (F73).

Builds stage1.csv for native_cores.py's pipeline (screen1, stage2, exact; then
basin_search.py races), like mine_far_screened.py does for screen leftovers.
The candidates are every folded pair of the F72 generator's default shapes
(c0 even8 = sum +-4^i, c1 w7:14). A distance band to the known good cores
(Hamming distance over the folded pair, as basin_search.py's novelty; known
good = 16/15/15 mixers below 0.115 in explored32.csv) picks how new the cores
are. Pairs that already have an exact 16/15/15 score in explored32.csv are
skipped. Each pair gets H = 2 random high halves (paired design).

Python only builds specs (CLAUDE.md); no scores are computed here.

Usage:
  python analysis/generated_core_set.py --dir NAME [--pairs 3000] [--far 6] [--near 99] [--seed 1]
      pairs with far <= distance <= near, sampled uniformly; state in results/NAME
  python analysis/generated_core_set.py --dir NAME --dist-table
      only print the distance distribution of all generator pairs
"""
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_gen import fold, shape_words  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
H = 2


def opt(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def spec_cores(spec):
    p = spec.strip("[]").split()
    return int(p[1], 16), int(p[3], 16)


def main():
    out = ROOT / "results" / opt("--dir", "")
    npairs, far, near, seed = opt("--pairs", 3000), opt("--far", 6), opt("--near", 99), opt("--seed", 1)
    known, seen = set(), set()
    with explored32_io.open_all() as f:
        for r in csv.DictReader(f):
            if (r["s0"], r["s1"], r["s2"]) != ("16", "15", "15"):
                continue
            a, b = spec_cores(r["spec"])
            k = (fold(a), fold(b))
            seen.add(k)
            if float(r["bias"]) < 0.115:
                known.add(k)
    c0s = sorted({fold(c) for c in shape_words("even8")})
    c1s = sorted({fold(c) for c in shape_words("w7:14")})
    A = np.array(c0s, dtype=np.int64)[:, None]
    B = np.array(c1s, dtype=np.int64)[None, :]
    pc = np.array([bin(i).count("1") for i in range(1 << 16)], dtype=np.int8)
    dist = np.full((len(c0s), len(c1s)), 99, dtype=np.int8)
    for k0, k1 in known:
        dist = np.minimum(dist, pc[A ^ k0] + pc[B ^ k1])
    vals, counts = np.unique(dist, return_counts=True)
    print(f"{dist.size} generator pairs, {len(known)} known good cores; distance: "
          + ", ".join(f"{v}: {c}" for v, c in zip(vals, counts)))
    if "--dist-table" in sys.argv:
        return
    cand = [(c0s[i], c1s[j], int(dist[i, j])) for i, j in zip(*np.nonzero((dist >= far) & (dist <= near)))
            if (c0s[i], c1s[j]) not in seen]
    rng = random.Random(seed)
    pick = rng.sample(cand, min(npairs, len(cand)))
    highs = [(rng.getrandbits(16), rng.getrandbits(16)) for _ in range(H)]
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "stage1.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["spec", "pair", "group", "draw"])
        w.writeheader()
        for c0, c1, d in pick:
            for h, (h0, h1) in enumerate(highs):
                w.writerow(dict(spec=f"[16 {(h0 << 16) | c0:08x} 15 {(h1 << 16) | c1:08x} 15]",
                                pair=f"{c0:04x}/{c1:04x}", group=f"gen{min(d, 9)}", draw=h))
    print(f"{len(cand)} candidates at distance {far}..{near}; picked {len(pick)} -> {out / 'stage1.csv'}")


if __name__ == "__main__":
    main()
