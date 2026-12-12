"""What makes a good low-16-bit core? A controlled measurement (F71).

F10/F16 showed that the low 16 bits of both multipliers carry most of a
mixer's bias quality. This script asks which properties of those 16 bits
matter. It measures a core's *intrinsic* quality by fixing its low halves and
drawing the high halves at random, with two independent high-half sets shared
by every core (paired design). All scores come from `mixlab exact --bits 32`
(CLAUDE.md); Python only builds specs, parses scores and computes statistics.

Groups:
  random     600 uniform odd core pairs -- the unselected sample used for
             every feature correlation and the cross-validated model.
  top        200 best folded cores in results/explored32.csv (for contrast).
  explored   300 folded cores with best bias >= 0.12, sampled uniformly.
  near13     40 c0 values from the F53 near-1/3 correlation floor, each
             paired with c1 = 0x34d7 (a known good second core).
  near13ctl  40 random c0 with c0 = +-3 (mod 8) (the near13 mod-8 class),
             also paired with c1 = 0x34d7.
  special    eight illustrative c0 values paired with c1 = 0x34d7.

Features (16-bit words, no scoring): signed NAF weight, longest run, bit
transitions, popcount, mod-8 class, sparsest small multiple, 2-adic distance
to +-1/q, spectral figure. Outputs results/core_quality/.

Usage:
  python analysis/core_quality.py            # score if needed, then analyse
  python analysis/core_quality.py --analyze  # reuse results/core_quality/exact.csv
"""
import csv
import math
import os
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "core_quality"
BIN = ROOT / "harness" / "target" / "release" / ("mixlab.exe" if os.name == "nt" else "mixlab")
M16 = 0xFFFF
HIGHS = (8, 8)          # two independent sets of 8 high-half pairs
SEED_CORES = 2026
SEED_HIGHS = (99, 100)
N_RANDOM, N_TOP, N_EXPLORED = 600, 200, 300
N_NEAR, N_CTL = 40, 40
SPECIALS = (0x5555, 0xAAAB, 0x2AB3, 0x3333, 0xCCCD, 0x1AAB, 0x16AB, 0x9999)
FEATS = ("snaf0", "snaf1", "run0", "run1", "trans0", "trans1", "pop0", "pop1",
         "mod8_0", "mod8_1", "kmult_w0", "kmult_w1", "rat3_0", "rat5_0",
         "rat7_0", "prod_snaf", "xor_snaf", "spec0", "spec1")


# ---------------------------------------------------------------- features
def naf(x):
    w = 0
    while x:
        if x & 1:
            x -= 2 - (x & 3)
            w += 1
        x >>= 1
    return w


def snaf16(x):
    x &= M16
    return min(naf(x), naf((1 << 16) - x)) if x else 0


def longest_run(x):
    best = cur = 1
    prev = x & 1
    for i in range(1, 16):
        b = (x >> i) & 1
        cur = cur + 1 if b == prev else 1
        best = max(best, cur)
        prev = b
    return best


def transitions(x):
    return bin((x ^ (x >> 1)) & 0x7FFF).count("1")


def kmult(c):
    """(weight, k) of the sparsest signed small multiple k*c mod 2^16, k odd <= 15."""
    return min((snaf16(k * c), k) for k in range(1, 16, 2))


def v2(x):
    x &= M16
    return 16 if x == 0 else (x & -x).bit_length() - 1


def rat(c, q):
    """2-adic closeness of c to a small rational: max v2(q*c -+ 1)."""
    return max(v2(q * c - 1), v2(q * c + 1))


def spectral2(c):
    mod = 1 << 16
    u, v = [c & M16, mod], [0, mod]

    def n2(w):
        return w[0] * w[0] + w[1] * w[1]

    if n2(u) > n2(v):
        u, v = v, u
    while True:
        q = round((u[0] * v[0] + u[1] * v[1]) / n2(u))
        v = [v[0] - q * u[0], v[1] - q * u[1]]
        if n2(v) >= n2(u):
            break
        u, v = v, u
    return math.sqrt(n2(u)) / math.sqrt(mod)


def features(c0, c1):
    w0, _ = kmult(c0)
    w1, _ = kmult(c1)
    p = (c0 * c1) & M16
    x = c0 ^ c1
    return {
        "snaf0": snaf16(c0), "snaf1": snaf16(c1),
        "run0": longest_run(c0), "run1": longest_run(c1),
        "trans0": transitions(c0), "trans1": transitions(c1),
        "pop0": bin(c0).count("1"), "pop1": bin(c1).count("1"),
        "mod8_0": c0 & 7, "mod8_1": c1 & 7,
        "kmult_w0": w0, "kmult_w1": w1,
        "rat3_0": rat(c0, 3), "rat5_0": rat(c0, 5), "rat7_0": rat(c0, 7),
        "prod_snaf": snaf16(p), "xor_snaf": snaf16(x),
        "spec0": spectral2(c0), "spec1": spectral2(c1),
    }


# ---------------------------------------------------------------- core sets
def fold(c):
    c &= M16
    return min(c, (-c) & M16)


def explored_cores():
    best = {}
    with explored32_io.open_all() as f:
        for r in csv.DictReader(f):
            if (r["s0"], r["s1"], r["s2"]) != ("16", "15", "15"):
                continue
            # this campaign's own controlled specs are in the pool after
            # collect_explored32.py; leave them out so the selection is
            # reproducible from the pre-campaign data
            if "core_quality" in r.get("sources", ""):
                continue
            m0, m1 = int(r["m0"], 16), int(r["m1"], 16)
            b = float(r["bias"])
            k = (fold(m0), fold(m1))
            if k not in best or b < best[k][0]:
                best[k] = (b, m0 & M16, m1 & M16)
    return best


def near13_cores():
    vals = []
    with open(ROOT / "results" / "core_scan" / "16_15_15_j2_below040.csv", newline="") as f:
        for r in csv.DictReader(f):
            if float(r["max_abs"]) <= 0.3334:
                c = int(r["m0_core"], 16) & M16
                if c not in vals:
                    vals.append(c)
    return vals[:N_NEAR]


def build_entries():
    sel = OUT / "selected.csv"
    if sel.exists():
        return [(r["group"], int(r["c0"], 16), int(r["c1"], 16))
                for r in csv.DictReader(open(sel, newline=""))]
    best = explored_cores()
    top = sorted(best.items(), key=lambda kv: kv[1][0])[:N_TOP]
    rng = random.Random(SEED_CORES)
    mid = [kv for kv in best.items() if kv[1][0] >= 0.12]
    explored = rng.sample(mid, min(N_EXPLORED, len(mid)))
    rand = [(rng.getrandbits(16) | 1, rng.getrandbits(16) | 1) for _ in range(N_RANDOM)]
    near = near13_cores()
    # alternating random c0 in the near13 mod-8 class (+-3), same c1
    ctl = []
    while len(ctl) < N_CTL:
        c = rng.getrandbits(16) | 1
        if c & 7 in (3, 5):
            ctl.append(c)

    entries = []  # (group, c0, c1)
    entries += [("top", c0, c1) for _k, (_b, c0, c1) in top]
    entries += [("explored", c0, c1) for _k, (_b, c0, c1) in explored]
    entries += [("random", c0, c1) for c0, c1 in rand]
    entries += [("near13", c0, 0x34D7) for c0 in near]
    entries += [("near13ctl", c0, 0x34D7) for c0 in ctl]
    entries += [("special", c0, 0x34D7) for c0 in SPECIALS]
    with open(sel, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group", "c0", "c1"])
        for group, c0, c1 in entries:
            w.writerow([group, f"{c0:04x}", f"{c1:04x}"])
    return entries


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    entries = build_entries()
    highs = []
    for seed, k in zip(SEED_HIGHS, HIGHS):
        rng = random.Random(seed)
        highs += [(rng.getrandbits(16), rng.getrandbits(16)) for _ in range(k)]
    specs, meta = [], []
    for group, c0, c1 in entries:
        for hi, (h0, h1) in enumerate(highs):
            m0, m1 = (h0 << 16) | c0, (h1 << 16) | c1
            spec = f"[16 {m0:08x} 15 {m1:08x} 15]"
            specs.append(spec)
            meta.append((group, c0, c1, hi, spec))
    uniq = sorted(set(specs))
    (OUT / "specs.txt").write_text("\n".join(uniq) + "\n")

    exact = OUT / "exact.csv"
    if "--analyze" not in sys.argv:
        subprocess.run([str(BIN), "exact", "--bits", "32", "--list", str(OUT / "specs.txt"),
                        "--out", str(exact)], check=True)
    bias = {r["spec"]: float(r["bias"]) for r in csv.DictReader(open(exact, newline=""))}

    per, per_hi = {}, {}
    for group, c0, c1, hi, spec in meta:
        per.setdefault((group, c0, c1), []).append(bias[spec])
        per_hi.setdefault((group, c0, c1), [[], []])[0 if hi < HIGHS[0] else 1].append(bias[spec])
    rows = []
    for (group, c0, c1), vals in per.items():
        v = np.array(vals, float)
        half0, half1 = (np.array(h, float) for h in per_hi[(group, c0, c1)])
        r = dict(group=group, c0=c0, c1=c1, n=len(v),
                 med=float(np.median(v)), mean=float(v.mean()),
                 logmean=float(np.log10(np.maximum(v, 1e-9)).mean()),
                 frac1=float((v < 1.0).mean()), frac05=float((v < 0.5).mean()),
                 med0=float(np.median(half0)), med1=float(np.median(half1)))
        r.update(features(c0, c1))
        rows.append(r)

    with open(OUT / "cores.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["group", "c0", "c1", "n", "med", "mean",
                                          "logmean", "frac1", "frac05", "med0", "med1"] + list(FEATS),
                           extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:04x}" if k in ("c0", "c1") else r[k]) for k in w.fieldnames})

    def rank(a):
        a = np.asarray(a, float)
        o = a.argsort(kind="mergesort")
        out = np.empty(len(a))
        out[o] = np.arange(len(a))
        return out

    def spearman(x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        if x.std() == 0 or y.std() == 0:
            return float("nan")
        return float(np.corrcoef(rank(x), rank(y))[0, 1])

    lines = []
    lines.append("Controlled core quality: median exact bias over %d random high-half pairs"
                 % len(highs))
    lines.append("")
    lines.append("Groups (median of per-core medians):")
    for g in ("top", "explored", "random", "near13", "near13ctl", "special"):
        sub = [r for r in rows if r["group"] == g]
        if not sub:
            continue
        meds = np.array([r["med"] for r in sub])
        lines.append(f"  {g:10s} n={len(sub):3d}  median {np.median(meds):9.4f}  "
                     f"frac<1 {np.mean(meds < 1):.2f}  frac<0.5 {np.mean(meds < 0.5):.2f}")

    rand = [r for r in rows if r["group"] == "random"]
    y = np.array([r["logmean"] for r in rand])
    lines.append("")
    lines.append("Replication: Spearman(set0 median, set1 median) on random cores = "
                 f"{spearman([r['med0'] for r in rand], [r['med1'] for r in rand]):+.3f}")
    lines.append("")
    lines.append("Spearman(feature, log controlled bias) on %d random cores "
                 "(negative = higher feature, lower bias):" % len(rand))
    for k in FEATS:
        lines.append(f"  {k:10s} {spearman([r[k] for r in rand], y):+.3f}")

    # cross-validated linear model on four bit-pattern features
    rng = np.random.default_rng(1)
    idx = rng.permutation(len(rand))
    folds = np.array_split(idx, 10)

    def cv_matrix(X):
        Z = (X - X.mean(0)) / np.where(X.std(0) == 0, 1, X.std(0))
        p = np.empty(len(y))
        for f in folds:
            tr = np.setdiff1d(idx, f)
            b, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(tr)), Z[tr]]), y[tr], rcond=None)
            p[f] = np.column_stack([np.ones(len(f)), Z[f]]) @ b
        r2 = 1 - ((y - p) ** 2).sum() / ((y - y.mean()) ** 2).sum()
        return r2, spearman(y, p)

    for name, names in (("4-feature run0,snaf0,run1,snaf1", ["run0", "snaf0", "run1", "snaf1"]),
                        ("6-feature + mod-8 classes", ["run0", "snaf0", "run1", "snaf1"])):
        X = np.array([[r[k] for k in names] for r in rand], float)
        if "mod-8" in name:
            X = np.column_stack([X,
                                 [1.0 if r["mod8_0"] in (3, 5) else 0.0 for r in rand],
                                 [1.0 if r["mod8_1"] in (1, 7) else 0.0 for r in rand]])
        r2, s = cv_matrix(X)
        lines.append(f"10-fold CV {name}: R2 {r2:.3f}, Spearman {s:+.3f}")

    lines.append("")
    lines.append("Bins on random cores (median of per-core medians):")
    for key, bins in (("run0", [(1, 1), (2, 2), (3, 3), (4, 4), (5, 16)]),
                      ("snaf0", [(1, 5), (6, 6), (7, 7), (8, 8)]),
                      ("run1", [(1, 2), (3, 3), (4, 4), (5, 16)]),
                      ("snaf1", [(1, 5), (6, 6), (7, 7), (8, 8)])):
        for lo, hi in bins:
            g = [r for r in rand if lo <= r[key] <= hi]
            if g:
                lines.append(f"  {key}={lo}-{hi}: n={len(g):3d} median {np.median([r['med'] for r in g]):8.4f}")

    lines.append("")
    lines.append("Illustrative c0 x c1=34d7 values:")
    for r in sorted([r for r in rows if r["group"] == "special"], key=lambda r: r["med"]):
        lines.append(f"  {r['c0']:04x} med {r['med']:8.4f} snaf {r['snaf0']} run {r['run0']} "
                     f"rat3 {r['rat3_0']}")
    text = "\n".join(lines) + "\n"
    (OUT / "features.txt").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
