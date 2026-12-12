"""Second look at screened 16/15/15 core pairs far from every known good core.

Every 16/15/15 campaign (native_cores.py layout: stage1.csv + screen1.csv)
screened tens of thousands of core pairs at 2^22 and only took its top 300 to
stage 2. This collects every such pair with its mean stage-1 sampled ms (read
from the campaigns' screen1.csv files, no scoring here, CLAUDE.md) and keeps
those that are
  - far from the known good cores: Hamming distance >= --far (default 6) over
    the folded low-16 cores (F12, basin_search.py's novelty) from every
    16/15/15 pair below 0.115 in explored32.csv, and
  - never exactly scored themselves (folded pair not in explored32.csv),
then writes the best --top of them by mean ms as a new campaign directory
(stage1.csv with their original specs, screen1.csv with the original scores),
ready for native_cores.py stage2/exact and basin_search.py races.

--stage2 reads each campaign's stage2.csv + screen2.csv (8 fresh draws per
pair, the campaigns' top 300) instead, so it finds stage-2 pairs that were
never exactly scored (each campaign scored only its top 100 exactly).

--exclude DIR (repeatable, relative to results/) drops every pair already in
DIR/stage2.csv, i.e. taken to stage 2 by an earlier round of this mining.

Usage: python analysis/mine_far_screened.py --dir DIR [--top 3000] [--far 6] [--stage2] [--exclude DIR ...]
"""
import csv, glob, statistics, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
M16 = 0xFFFF


def opt(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def fold(c):
    return min(c & M16, (-c) & M16)


def cores(spec):
    p = spec.strip("[]").split()
    return fold(int(p[1], 16)), fold(int(p[3], 16))


def main():
    out = ROOT / "results" / opt("--dir", "")
    top, far = opt("--top", 3000), opt("--far", 6)
    good, exact = set(), set()
    with explored32_io.open_all() as f:
        for r in csv.DictReader(f):
            if (r["s0"], r["s1"], r["s2"]) == ("16", "15", "15"):
                k = cores(r["spec"])
                exact.add(k)
                if float(r["bias"]) < 0.115:
                    good.add(k)
    by = {}  # folded pair -> [ms...], first stage1 row per spec
    rows = {}
    st, sc = ("stage2.csv", "screen2.csv") if "--stage2" in sys.argv else ("stage1.csv", "screen1.csv")
    for s1 in sorted(glob.glob(str(ROOT / "results" / "**" / st), recursive=True)):
        d = Path(s1).parent
        if d == out or st == "stage1.csv" and d.parent == out.parent and d.name.startswith("c") or not (d / sc).exists():
            continue
        with open(d / sc, newline="") as f:
            ms = {r["spec"]: float(r["sampled_ms"]) for r in csv.DictReader(f)
                  if r["samples"] == str(1 << 22)}
        with open(s1, newline="") as f:
            for r in csv.DictReader(f):
                p = r["spec"].strip("[]").split()
                if (p[0], p[2], p[4]) != ("16", "15", "15") or r["spec"] not in ms:
                    continue
                k = cores(r["spec"])
                by.setdefault(k, []).append(ms[r["spec"]])
                rows.setdefault(k, []).append(r["spec"])
    skip = set()
    for i, a in enumerate(sys.argv):
        if a == "--exclude":
            with open(ROOT / "results" / sys.argv[i + 1] / "stage2.csv", newline="") as f:
                skip |= {tuple(int(x, 16) for x in r["pair"].split("/")) for r in csv.DictReader(f)}
    keys = [k for k in by if k not in exact and k not in skip]
    g = np.array(sorted(good), dtype=np.uint32)
    gk = (g[:, 0] << 16) | g[:, 1]
    ka = np.array([(a << 16) | b for a, b in keys], dtype=np.uint32)
    dist = np.full(len(ka), 99, dtype=np.int32)
    for x in gk:  # 217 known cores: popcount of xor, vectorised over candidates
        v = ka ^ x
        c = np.zeros(len(ka), dtype=np.int32)
        for b in range(32):
            c += (v >> b) & 1
        dist = np.minimum(dist, c)
    far_keys = [k for k, dd in zip(keys, dist) if dd >= far]
    print(f"{len(by)} screened pairs, {len(keys)} never exact, {len(far_keys)} at distance >= {far} "
          f"from {len(good)} known good cores")
    far_keys.sort(key=lambda k: statistics.mean(by[k]))
    pick = far_keys[:top]
    dmap = dict(zip(keys, dist))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "stage1.csv", "w", newline="") as f1, open(out / "screen1.csv", "w", newline="") as f2:
        w1 = csv.DictWriter(f1, fieldnames=["spec", "pair", "group", "draw"])
        w2 = csv.writer(f2)
        w1.writeheader()
        w2.writerow(["spec", "sampled_ms", "samples", "seed", "seconds"])
        for k in pick:
            for h, (sp, m) in enumerate(zip(rows[k], by[k])):
                w1.writerow(dict(spec=sp, pair=f"{k[0]:04x}/{k[1]:04x}", group=f"far{min(dmap[k], 9)}", draw=h))
                w2.writerow([sp, m, 1 << 22, "", ""])
    ms = [statistics.mean(by[k]) for k in pick]
    allms = sorted(statistics.mean(v) for v in by.values())
    print(f"picked {len(pick)}; mean ms {ms[0]:.3e} .. {ms[-1]:.3e} "
          f"(all screened: best {allms[0]:.3e}, 1% {allms[len(allms) // 100]:.3e})")


if __name__ == "__main__":
    main()
