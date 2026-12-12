"""Atlas of 16/15/15 core families and basins, plus core features (F62).

Statistics over scores already on file; no scoring here (CLAUDE.md).
  * Families: one per sign-folded low-16-bit core pair (F12) of every exactly
    scored 16/15/15 mixer in results/explored32.csv. Basins: single-linkage
    clusters of families whose folded cores differ in <= LINK bits in all.
  * Core features: m0/m1 mod 8, the sparsest small multiple k*m mod 2^16
    (k odd <= 15, signed NAF weight; F56), NAF weight of each core, and the
    exact (2, 17) cell value from results/core_scan (F53; mixlab's
    core-scan output, > 0.40 when absent from the below-0.40 table).
  * Race winners from random starts (F43 races.csv and F61 winners.csv) are
    the least lineage-confounded sample: Spearman of each feature with the
    winner's exact bias, and the feature mix of the best decile.
Usage: python analysis/core_atlas.py [--elite 0.11] [--link 4]
Writes results/core_atlas/{families.csv,basins.txt,features.txt}.
"""
import csv, statistics, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "core_atlas"
M16 = 0xFFFF


def opt(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


ELITE, LINK = opt("--elite", 0.11), opt("--link", 4)


def fold(c):
    return min(c & M16, (-c) & M16)


def naf(x):
    w = 0
    while x:
        if x & 1:
            x -= 2 - (x & 3)
            w += 1
        x >>= 1
    return w


def snaf16(x):
    """NAF weight of x mod 2^16 read as a signed residue (min of x, 2^16 - x)."""
    x &= M16
    return min(naf(x), naf((1 << 16) - x)) if x else 0


def small_mult(c):
    """(weight, k): sparsest k*c mod 2^16 over odd k <= 15 (F56's sparse small multiples)."""
    return min((snaf16(k * c), k) for k in range(1, 16, 2))


def pm8(c):
    r = c & 7
    return {1: "±1", 7: "±1", 3: "±3", 5: "±3"}[r]


SCAN = {}
with open(ROOT / "results" / "core_scan" / "16_15_15_j2_below040.csv", newline="") as f:
    for r in csv.DictReader(f):
        SCAN[(int(r["m0_core"], 16), int(r["m1_core"]))] = float(r["max_abs"])


def scan(m0, m1):
    # The scan key is (m0 mod 2^18, m1 mod 8) as printed: m0 core in hex, m1 core mod 8.
    for c0 in (m0 & 0x3FFFF, (-m0) & 0x3FFFF):
        for c1 in (m1 & 7, (-m1) & 7):
            if (c0, c1) in SCAN:
                return SCAN[(c0, c1)]
    return None


def features(m0, m1):
    w0, k0 = small_mult(m0)
    w1, k1 = small_mult(m1)
    sc = scan(m0, m1)
    return dict(m0_mod8=pm8(m0), m1_mod8=pm8(m1), m0_kmult_w=w0, m0_k=k0, m1_kmult_w=w1, m1_k=k1,
                m0_naf=snaf16(m0), m1_naf=snaf16(m1), scan_corr=sc if sc is not None else ">0.40")


def ranks(v):
    o = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for t in range(i, j + 1):
            r[o[t]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = statistics.mean(ra), statistics.mean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    return num / (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5


def families():
    fam = defaultdict(list)
    with explored32_io.open_all() as f:
        for r in csv.DictReader(f):
            if (r["s0"], r["s1"], r["s2"]) != ("16", "15", "15"):
                continue
            m0, m1 = int(r["m0"], 16), int(r["m1"], 16)
            fam[(fold(m0), fold(m1))].append((float(r["bias"]), r["spec"], m0, m1))
    return fam


def basins(keys):
    parent = {k: k for k in keys}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    ks = list(keys)
    for i, a in enumerate(ks):
        for b in ks[i + 1:]:
            if bin(a[0] ^ b[0]).count("1") + bin(a[1] ^ b[1]).count("1") <= LINK:
                parent[find(a)] = find(b)
    out = defaultdict(list)
    for k in ks:
        out[find(k)].append(k)
    return list(out.values())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fam = families()
    best = {k: min(v) for k, v in fam.items()}
    elite = {k for k, v in best.items() if v[0] < ELITE}
    rows = []
    for k in sorted(elite, key=lambda k: best[k][0]):
        b, spec, m0, m1 = best[k]
        rows.append(dict(core=f"{k[0]:04x}/{k[1]:04x}", best_bias=b, best_spec=spec, n_specs=len(fam[k]),
                         n_below_10704=sum(x[0] < 0.10704 for x in fam[k]), **features(m0, m1)))
    with open(OUT / "families.csv", "w", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    bs = sorted(basins(elite), key=lambda g: min(best[k][0] for k in g))
    with open(OUT / "basins.txt", "w") as f:
        f.write(f"{len(fam)} families at 16/15/15, {len(elite)} with best < {ELITE}, "
                f"{len(bs)} basins (single linkage, folded core distance <= {LINK})\n\n")
        for g in bs:
            g = sorted(g, key=lambda k: best[k][0])
            hi0 = sorted({best[k][2] >> 16 for k in g})
            f.write(f"basin best {best[g[0]][0]:.5f} {best[g[0]][1]}  families {len(g)}, "
                    f"specs {sum(len(fam[k]) for k in g)}, m0 high halves {len(hi0)}\n")
            for k in g[:8]:
                b, spec, m0, m1 = best[k]
                ft = features(m0, m1)
                f.write(f"   {k[0]:04x}/{k[1]:04x} {b:.5f} {spec} n={len(fam[k])} "
                        f"m0 {ft['m0_mod8']} {ft['m0_k']}*m0 w{ft['m0_kmult_w']}, "
                        f"m1 {ft['m1_mod8']} {ft['m1_k']}*m1 w{ft['m1_kmult_w']}, scan {ft['scan_corr']}\n")
    # Race winners from random starts (F43 and F61): least lineage-confounded.
    wins = []
    for r in csv.DictReader(open(ROOT / "results" / "sweep_16_15_15" / "races.csv", newline="")):
        wins.append(("F43", r["spec"], float(r["bias"])))
    for r in csv.DictReader(open(ROOT / "results" / "basins_2026_11_30" / "winners.csv", newline="")):
        if r["arm"].startswith("free"):
            wins.append(("F61", r["winner"], float(r["bias"])))
    feats = []
    for src, spec, b in wins:
        p = spec.strip("[]").split()
        feats.append((b, features(int(p[1], 16), int(p[3], 16))))
    cut = sorted(b for b, _ in feats)[len(feats) // 10]
    lines = [f"{len(wins)} free race winners from random starts (F43 {sum(w[0] == 'F43' for w in wins)}, "
             f"F61 {sum(w[0] == 'F61' for w in wins)}); best decile = bias < {cut:.5f}\n"]
    bias = [b for b, _ in feats]
    for name in ("m0_kmult_w", "m1_kmult_w", "m0_naf", "m1_naf"):
        lines.append(f"Spearman(bias, {name}) = {spearman(bias, [f[name] for _, f in feats]):+.3f}")
    sc = [(b, f["scan_corr"]) for b, f in feats]
    lines.append(f"scan corr known (< 0.40) for {sum(isinstance(s, float) for _, s in sc)} winners")
    for name in ("m0_mod8", "m1_mod8", "m0_k", "m1_k"):
        allc = defaultdict(int); top = defaultdict(int)
        for b, f in feats:
            allc[f[name]] += 1
            top[f[name]] += b < cut
        lines.append(f"\n{name}: value  n  share-in-best-decile")
        for v in sorted(allc, key=lambda v: -allc[v]):
            lines.append(f"   {v!s:>4} {allc[v]:5d}  {top[v] / allc[v]:.3f}")
    for name in ("m0_kmult_w", "m1_kmult_w"):
        allc = defaultdict(int); top = defaultdict(int)
        for b, f in feats:
            allc[f[name]] += 1
            top[f[name]] += b < cut
        lines.append(f"\n{name}: weight  n  share-in-best-decile")
        for v in sorted(allc):
            lines.append(f"   {v:4d} {allc[v]:5d}  {top[v] / allc[v]:.3f}")
    (OUT / "features.txt").write_text("\n".join(lines) + "\n")
    print((OUT / "basins.txt").read_text()[:4000])
    print("\n".join(lines))


if __name__ == "__main__":
    main()
