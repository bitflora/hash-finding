"""16/15/15 core pairs far (in Hamming distance) from every core pair sampled so far.

"Sampled" means any [16 x 15 y 15] spec in results/explored32.csv (exact) or in
any results/**/stage1.csv / screen*.csv / stage2.csv (screened). A core pair is
the two sign-folded low-16 cores (F12), as in basin_search.py. Folded odd cores
are < 0x8000, so bits 1..14 are free and the pair space is 2^28. The distance
from every pair to the nearest sampled pair is an exact Hamming distance
transform over that hypercube: 28 passes of d[x] = min(d[x], d[x ^ e_i] + 1),
which is exact because Hamming distance is a sum over bits (separable L1).

Picking: every pair at the maximum distance R from all samples is a
candidate, ordered by its distance to the exactly scored pairs (explored32.csv)
descending, random within ties. Greedy max-min: a candidate is taken unless it
lies within R-1 of an earlier pick, so picks are also R apart from each other.
Each picked pair gets H random high halves
and a random sign per core, written as stage1.csv in native_cores.py's format,
group "dist<k>" with k its distance at pick time. No scoring here (CLAUDE.md):
the rest is native_cores.py screen1/stage2/exact and basin_search.py races.

With --interior only pairs whose folded cores both lie in [0x1000, 0x7000]
(the populated range of the map) are candidates; the edges are sparse-low-bit
cores, known to be weak.

Usage: python analysis/distant_cores.py --dir DIR [--pairs 33000] [--seed 41] [--interior]
       python analysis/distant_cores.py --hist   (distance histogram only)
"""
import csv, glob, re, sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
M16 = 0xFFFF
H = 2
NB = 28  # free bits: 14 per folded core (bits 1..14)
SPEC = re.compile(rb"\[16 ([0-9a-f]{8}) 15 ([0-9a-f]{8}) 15\]")


def opt(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def fold(c):
    return min(c & M16, (-c) & M16)


def code(f0, f1):  # folded pair -> 28-bit index
    return ((f0 >> 1) & 0x3FFF) | (((f1 >> 1) & 0x3FFF) << 14)


def decode(i):
    return ((i & 0x3FFF) << 1) | 1, (((i >> 14) & 0x3FFF) << 1) | 1


def sampled_codes():
    files = list(explored32_io.paths())
    for pat in ("**/stage1.csv", "**/stage2.csv", "**/screen*.csv"):
        files += [Path(p) for p in glob.glob(str(ROOT / "results" / pat), recursive=True)]
    s = set()
    for p in sorted(set(files)):
        for a, b in SPEC.findall(p.read_bytes()):
            s.add(code(fold(int(a, 16)), fold(int(b, 16))))
    return s


def transform(seen):
    d = np.full(1 << NB, 255, dtype=np.uint8)
    d[np.fromiter(seen, dtype=np.int64)] = 0
    for i in range(NB):
        v = d.reshape(-1, 2, 1 << i)
        a, b = v[:, 0, :], v[:, 1, :]
        na = np.minimum(a, b + 1)  # uint8 255+1 wraps to 0: guard
        nb = np.minimum(b, a + 1)
        na[b == 255] = a[b == 255]
        nb[a == 255] = b[a == 255]
        v[:, 0, :], v[:, 1, :] = na, nb
    return d


def ball_masks(r):
    ms = [0]
    for k in range(1, r + 1):
        for bits in combinations(range(NB), k):
            ms.append(sum(1 << b for b in bits))
    return np.array(ms, dtype=np.int64)


def exact_codes():
    s = set()
    for p in explored32_io.paths():
        for a, b in SPEC.findall(p.read_bytes()):
            s.add(code(fold(int(a, 16)), fold(int(b, 16))))
    return s


def main():
    seen = sampled_codes()
    print(f"{len(seen)} sampled 16/15/15 core pairs")
    d = transform(seen)
    hist = np.bincount(d, minlength=16)[:16]
    print("distance histogram:", {k: int(v) for k, v in enumerate(hist) if v})
    if "--hist" in sys.argv:
        return
    out = ROOT / "results" / opt("--dir", "")
    n, seed = opt("--pairs", 33000), opt("--seed", 41)
    r = int(d.max())
    # Tiebreak: among pairs at the maximum distance from every sample, prefer
    # those farthest from the exactly scored pairs (explored32.csv).
    dx = transform(exact_codes())
    cand = np.flatnonzero(d == r)
    if "--interior" in sys.argv:  # both folded cores in the populated range [0x1000, 0x7000]
        f0, f1 = ((cand & 0x3FFF) << 1) | 1, (((cand >> 14) & 0x3FFF) << 1) | 1
        cand = cand[(f0 >= 0x1000) & (f0 <= 0x7000) & (f1 >= 0x1000) & (f1 <= 0x7000)]
    rng = np.random.default_rng(seed)
    rng.shuffle(cand)
    cand = cand[np.argsort(-dx[cand].astype(np.int16), kind="stable")]
    print(f"{len(cand)} pairs at distance {r}; their distance to exact pairs:",
          {k: int(v) for k, v in enumerate(np.bincount(dx[cand])) if v})
    del dx
    masks = ball_masks(r - 1)
    picked = []
    for i in cand:
        if d[i] < r:
            continue  # within r-1 of an earlier pick
        picked.append((int(i), r))
        d[int(i) ^ masks] = 0
        if len(picked) >= n:
            break
    print(f"{len(picked)} picks at mutual distance >= {r}")
    out.mkdir(parents=True, exist_ok=True)
    prng = __import__("random").Random(f"dist/{seed}")
    with open(out / "stage1.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["spec", "pair", "group", "draw"])
        w.writeheader()
        for i, k in picked:
            f0, f1 = decode(i)
            c0 = f0 if prng.random() < 0.5 else (-f0) & M16
            c1 = f1 if prng.random() < 0.5 else (-f1) & M16
            for h in range(H):
                h0, h1 = prng.getrandbits(16), prng.getrandbits(16)
                w.writerow(dict(spec=f"[16 {h0 << 16 | c0:08x} 15 {h1 << 16 | c1:08x} 15]",
                                pair=f"{f0:04x}/{f1:04x}", group=f"dist{k}", draw=h))
    print(f"{len(picked)} pairs, {H * len(picked)} specs -> {out / 'stage1.csv'}")


if __name__ == "__main__":
    main()
