"""Core pairs from a region of the 16/15/15 constant map (viz/constellation32.html).

The map (folded low-16 cores, F12) shows almost no scored mixers where either
folded core lies in GAP = [0x36b0, 0x4650]: the central box (both cores in GAP)
and the "beams" (one core in GAP, the other in the populated range
[0x1000, 0x7000] outside GAP). This draws uniformly random odd core pairs from
one region, skipping folded pairs already in results/explored32.csv, and gives
each the same H random high halves, writing stage1.csv in native_cores.py's
format. The rest of the campaign is native_cores.py screen1/stage2/exact and
basin_search.py races, unchanged. No scoring here (CLAUDE.md).

Regions: gap (both in GAP), vbeam (m0 in GAP, m1 outside), hbeam (m1 in GAP,
m0 outside). The sign of each core (c or 2^16 - c) is drawn at random.

Usage: python analysis/region_cores.py --dir DIR --region gap|vbeam|hbeam [--pairs 33000] [--seed 31]
"""
import csv, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
M16 = 0xFFFF
H = 2  # high halves per pair, as native_cores.py
GAP = (0x36B0, 0x4650)
POP = (0x1000, 0x7000)


def opt(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def fold(c):
    return min(c & M16, (-c) & M16)


def draw(rng, lo, hi, exclude=None):
    while True:
        f = rng.randrange(lo, hi + 1) | 1
        if f > hi or (exclude and exclude[0] <= f <= exclude[1]):
            continue
        return f if rng.random() < 0.5 else (-f) & M16


def main():
    d = ROOT / "results" / opt("--dir", "")
    region, n, seed = opt("--region", "gap"), opt("--pairs", 33000), opt("--seed", 31)
    rng = random.Random(f"{region}/{seed}")
    seen = set()
    with explored32_io.open_all() as f:
        for r in csv.DictReader(f):
            if (r["s0"], r["s1"], r["s2"]) == ("16", "15", "15"):
                seen.add((fold(int(r["m0"], 16)), fold(int(r["m1"], 16))))
    pairs = {}
    while len(pairs) < n:
        if region == "gap":
            c0, c1 = draw(rng, *GAP), draw(rng, *GAP)
        elif region == "vbeam":
            c0, c1 = draw(rng, *GAP), draw(rng, *POP, exclude=GAP)
        elif region == "hbeam":
            c0, c1 = draw(rng, *POP, exclude=GAP), draw(rng, *GAP)
        else:
            sys.exit(f"bad --region {region}")
        k = (fold(c0), fold(c1))
        if k not in seen and k not in pairs:
            pairs[k] = (c0, c1)
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "stage1.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["spec", "pair", "group", "draw"])
        w.writeheader()
        for k, (c0, c1) in pairs.items():
            for h in range(H):
                h0, h1 = rng.getrandbits(16), rng.getrandbits(16)
                w.writerow(dict(spec=f"[16 {h0 << 16 | c0:08x} 15 {h1 << 16 | c1:08x} 15]",
                                pair=f"{k[0]:04x}/{k[1]:04x}", group=region, draw=h))
    print(f"{len(pairs)} {region} pairs, {H * len(pairs)} specs -> {d / 'stage1.csv'}")


if __name__ == "__main__":
    main()
