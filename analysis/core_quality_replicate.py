"""Independent replication of F71 (core quality), with new cores and new high halves.

Uses the same design as analysis/core_quality.py, but draws new random cores
(seed 31337) and a new set of 16 high-half pairs (two sets of 8, seeds 501 and
502), so nothing is shared with the original run. All scores come from
`mixlab exact --bits 32` (CLAUDE.md); Python only builds specs and computes
statistics.

Groups:
  rand    400 uniform random odd core pairs.
  filt    100 random cores that pass the F71 filter (both halves longest run
          <= 3 and signed NAF weight >= 7).
  ctl13   40 random c0 matched to the near-1/3 cores (+-3 mod 8, NAF >= 7,
          run <= 3), paired with c1 = 0x34d7.
  near13  the 27 F53 near-1/3 c0 values from F71, paired with c1 = 0x34d7.

Tests: F71's 4-feature model, fitted once on F71's 600 random cores and
applied unchanged to the new cores; whether the mod-8 class of c0 still
matters once run and NAF weight are accounted for; the filter's effect; and
the near-1/3 cores against NAF/run-matched controls.

Usage:
  python analysis/core_quality_replicate.py            # score if needed, then analyse
  python analysis/core_quality_replicate.py --analyze  # reuse exact.csv
"""
import csv
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
import scipy.stats as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_quality import BIN, features, longest_run, snaf16  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "results" / "core_quality"
OUT = SRC / "replication"
SEED_CORES, SEED_HIGHS = 31337, (501, 502)


def passes_filter(a, b):
    return (longest_run(a) <= 3 and longest_run(b) <= 3
            and snaf16(a) >= 7 and snaf16(b) >= 7)


def build():
    rng = random.Random(SEED_CORES)
    rand = [(rng.getrandbits(16) | 1, rng.getrandbits(16) | 1) for _ in range(400)]
    filt = []
    while len(filt) < 100:
        a, b = rng.getrandbits(16) | 1, rng.getrandbits(16) | 1
        if passes_filter(a, b):
            filt.append((a, b))
    ctl = []
    while len(ctl) < 40:
        a = rng.getrandbits(16) | 1
        if a & 7 in (3, 5) and snaf16(a) >= 7 and longest_run(a) <= 3:
            ctl.append((a, 0x34D7))
    near = [(int(r["c0"], 16), 0x34D7)
            for r in csv.DictReader(open(SRC / "cores.csv", newline="")) if r["group"] == "near13"]
    highs = []
    for seed in SEED_HIGHS:
        h = random.Random(seed)
        highs += [(h.getrandbits(16), h.getrandbits(16)) for _ in range(8)]
    entries = ([("rand", *c) for c in rand] + [("filt", *c) for c in filt]
               + [("ctl13", *c) for c in ctl] + [("near13", *c) for c in near])
    specs, meta = set(), []
    for g, a, b in entries:
        for i, (h0, h1) in enumerate(highs):
            s = f"[16 {(h0 << 16) | a:08x} 15 {(h1 << 16) | b:08x} 15]"
            specs.add(s)
            meta.append((g, f"{a:04x}", f"{b:04x}", i, s))
    (OUT / "specs.txt").write_text("\n".join(sorted(specs)) + "\n")
    return meta


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = build()
    exact = OUT / "exact.csv"
    if "--analyze" not in sys.argv:
        subprocess.run([str(BIN), "exact", "--bits", "32", "--list", str(OUT / "specs.txt"),
                        "--out", str(exact)], check=True)
    bias = {r["spec"]: float(r["bias"]) for r in csv.DictReader(open(exact, newline=""))}

    per = {}
    for g, a, b, _i, s in meta:
        per.setdefault((g, a, b), []).append(bias[s])
    rows = []
    for (g, a, b), v in per.items():
        v = np.array(v)
        r = dict(group=g, c0=a, c1=b, med=float(np.median(v)), logmean=float(np.log10(v).mean()),
                 med0=float(np.median(v[:8])), med1=float(np.median(v[8:])))
        r.update(features(int(a, 16), int(b, 16)))
        rows.append(r)
    with open(OUT / "cores.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def grp(g):
        return [r for r in rows if r["group"] == g]

    def mwu(x, y):
        return st.mannwhitneyu(x, y).pvalue

    L = ["F71 replication: new cores (seed %d), new high halves (seeds %s)" % (SEED_CORES, SEED_HIGHS), ""]
    for g in ("rand", "filt", "ctl13", "near13"):
        m = np.array([r["med"] for r in grp(g)])
        L.append(f"  {g:7s} n={len(m):3d}  median {np.median(m):.4f}  frac<1 {np.mean(m < 1):.2f}  "
                 f"frac<0.5 {np.mean(m < 0.5):.2f}")
    R = grp("rand")
    y = np.array([r["logmean"] for r in R])
    L += ["", "Split-half Spearman on rand: %+.3f" % st.spearmanr([r["med0"] for r in R],
                                                                    [r["med1"] for r in R]).correlation,
          "", "Spearman(feature, log controlled bias) on rand:"]
    for k in ("snaf0", "snaf1", "run0", "run1", "trans0", "trans1", "pop0", "pop1",
              "kmult_w0", "kmult_w1", "rat3_0", "prod_snaf", "xor_snaf", "spec0", "spec1"):
        L.append(f"  {k:10s} {st.spearmanr([r[k] for r in R], y).correlation:+.3f}")

    old = [r for r in csv.DictReader(open(SRC / "cores.csv", newline="")) if r["group"] == "random"]
    K = ["run0", "snaf0", "run1", "snaf1"]
    b, *_ = np.linalg.lstsq(np.array([[1] + [float(r[k]) for k in K] for r in old]),
                            np.array([float(r["logmean"]) for r in old]), rcond=None)
    p = np.array([[1] + [r[k] for k in K] for r in R]) @ b
    r2 = 1 - ((y - p) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    L += ["", f"F71 4-feature model (fitted on F71's 600, frozen) on rand: R2 {r2:.3f}, "
              f"Spearman {st.spearmanr(p, y).correlation:+.3f}"]

    m3 = np.array([r["mod8_0"] in (3, 5) for r in R])
    res = y - p
    L += ["", "Mod-8 class of c0 (+-3 = 3 or 5, +-1 = 1 or 7):",
          f"  rand raw median: +-3 {np.median([r['med'] for r, m in zip(R, m3) if m]):.3f} "
          f"(n={m3.sum()}), +-1 {np.median([r['med'] for r, m in zip(R, m3) if not m]):.3f} (n={(~m3).sum()})",
          f"  mean snaf0: +-3 {np.mean([r['snaf0'] for r, m in zip(R, m3) if m]):.2f}, "
          f"+-1 {np.mean([r['snaf0'] for r, m in zip(R, m3) if not m]):.2f}",
          f"  rand residual of the frozen model, log10 (+-3 minus +-1): {res[m3].mean() - res[~m3].mean():+.4f}, "
          f"Mann-Whitney p {mwu(res[m3], res[~m3]):.3f}"]
    F = grp("filt")
    fm = np.array([r["mod8_0"] in (3, 5) for r in F])
    a3 = [r["med"] for r, m in zip(F, fm) if m]
    a1 = [r["med"] for r, m in zip(F, fm) if not m]
    L.append(f"  filt: +-3 {np.median(a3):.3f} (n={len(a3)}), +-1 {np.median(a1):.3f} (n={len(a1)}), "
             f"Mann-Whitney p {mwu(a3, a1):.3f} (post hoc)")

    n13 = [r["med"] for r in grp("near13")]
    c13 = [r["med"] for r in grp("ctl13")]
    L += ["", f"near13 {np.median(n13):.3f} vs NAF/run/mod-8-matched ctl13 {np.median(c13):.3f}, "
              f"Mann-Whitney p {mwu(n13, c13):.2g}",
          "", "Best filt cores: " + ", ".join(f"{r['c0']}/{r['c1']} {r['med']:.3f}"
                                             for r in sorted(F, key=lambda r: r["med"])[:5]),
          f"Best single spec: {min(bias, key=bias.get)} = {min(bias.values()):.5f}"]
    text = "\n".join(L) + "\n"
    (OUT / "summary.txt").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
