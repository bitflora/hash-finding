"""Rule-built 16/15/15 core pairs (F62): F61's pipeline on cores chosen by what
random-start races say good cores look like (core_atlas.py), far from every
known elite family.

Rules (from 1,615 free race winners of F43/F61, results/core_atlas/features.txt):
  * m0: its low 18 bits are in the F53 core-scan table below 0.40 (the (2, 17)
    cell; winners with a near-1/3 cell are 5x as often in the best decile as
    winners above 0.40), and m0 = +-3 (mod 8).
  * m1: congruent mod 8 to the scan entry's m1 class, restricted to +-1 (mod 8),
    with 5*m1, 7*m1 or 9*m1 the sparsest small multiple (best-decile shares
    0.12-0.13, against 0.01-0.07 for k = 3, 11, 13, 15).
  * Novelty: folded core pair at least NOVEL bits from each family with a
    mixer below 0.11 (results/core_atlas/families.csv).
Groups: near3 (scan < 0.3345) and low40 (0.3345 <= scan < 0.40).
Writes results/<dir>/stage1.csv in native_cores.py's format; the rest is
native_cores.py screen1/stage2/exact and basin_search.py races, unchanged, so
F61's random pool is the equal-budget control. No scoring here (CLAUDE.md).

Usage: python analysis/rule_cores.py --dir rule_cores_2026_11_30 [--pairs 100000] [--seed 21] [--novel 5]
"""
import csv, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core_atlas as A  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
M16 = 0xFFFF


def opt(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def main():
    d = ROOT / "results" / opt("--dir", "rule_cores_2026_11_30")
    n, seed, novel = opt("--pairs", 100000), opt("--seed", 21), opt("--novel", 5)
    rng = random.Random(seed)
    elite = []
    for r in csv.DictReader(open(ROOT / "results" / "core_atlas" / "families.csv", newline="")):
        a, b = r["core"].split("/")
        elite.append((int(a, 16), int(b, 16)))
    m0s = {}  # m0 low 16 -> (group, m1 class mod 8 set)
    for r in csv.DictReader(open(ROOT / "results" / "core_scan" / "16_15_15_j2_below040.csv", newline="")):
        c0, c1, v = int(r["m0_core"], 16), int(r["m1_core"]), float(r["max_abs"])
        if A.pm8(c0) != "±3" or A.pm8(c1) != "±1":
            continue
        g = "near3" if v < 0.3345 else "low40"
        cur = m0s.get(c0 & M16)
        if cur is None or (g == "near3" and cur[0] != "near3"):
            m0s[c0 & M16] = (g, set())
        if m0s[c0 & M16][0] == g:
            m0s[c0 & M16][1].add(c1)
    keys = sorted(m0s)
    pairs, tries = {}, 0
    while len(pairs) < n and tries < 50 * n:
        tries += 1
        c0 = rng.choice(keys)
        g, cls = m0s[c0]
        c1 = (rng.getrandbits(13) << 3) | rng.choice(sorted(cls))
        if A.small_mult(c1)[1] not in (5, 7, 9):
            continue
        k = (A.fold(c0), A.fold(c1))
        if k in pairs or min(bin(k[0] ^ e0).count("1") + bin(k[1] ^ e1).count("1") for e0, e1 in elite) < novel:
            continue
        pairs[k] = (g, c0, c1)
    highs = [(rng.getrandbits(16), rng.getrandbits(16)) for _ in range(2)]
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "stage1.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["spec", "pair", "group", "draw"])
        w.writeheader()
        for k, (g, c0, c1) in pairs.items():
            for h, (h0, h1) in enumerate(highs):
                w.writerow(dict(spec=f"[16 {h0 << 16 | c0:08x} 15 {h1 << 16 | c1:08x} 15]",
                                pair=f"{k[0]:04x}/{k[1]:04x}", group=g, draw=h))
    print(f"{len(keys)} m0 cores ({sum(v[0] == 'near3' for v in m0s.values())} near3); "
          f"{len(pairs)} pairs ({sum(v[0] == 'near3' for v in pairs.values())} near3) -> {d / 'stage1.csv'}")


if __name__ == "__main__":
    main()
