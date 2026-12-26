"""Do avalanche bias and max|corr| predict hash-table performance?

Standing assignment (large-budget item 4): simulate existing mixers in a real
hash table and ask whether the avalanche-bias score and the BIC worst-correlation
(max|corr|) predict how they behave -- and where those metrics fail.

Everything here is on EXISTING mixers only: no new-hash search, no CPU-heavy
campaign, small bounded tables. Method:

  * Mixers: the F57 metric-validation set
    (results/metric_validation/{set,metrics_s1}.csv) = exact bias + BIC worst
    correlation for ~65 mixers spanning bias 0.0997..16.1.
  * The xmx *function* is applied to keys exactly as the README writes it
    (x ^= x>>s0; x *= m0; x ^= x>>s1; x *= m1; x ^= x>>s2, mod 2^32). This is the
    hash FUNCTION, not the bias SCORE: the avalanche-bias metric is never
    recomputed -- bias and bic_worst_corr are read from the repo's CSVs.
  * Calibration: a few deliberately-broken hashes (identity, low-bits-only,
    multiply-only) prove the simulation discriminates; they are reported
    separately and excluded from correlations.
  * Key families: sequential, strided, clustered, low-entropy, structured,
    random, single-bit (single-bit stresses the diffusion the bias metric
    measures).
  * Indexing: mask (low bits) and multiply-shift (high bits).
  * Tables: open-addressing linear probing (mean / p99 / max probe length,
    exact sequential insertion) and separate chaining (max chain length), at
    several load factors.
  * Spearman rho of each table metric against bias and against bic_worst_corr,
    over ALL mixers and over the "good" subset (bias < 0.13).

Usage: python analysis/htable_metrics.py [fast]
  fast = a few mixers/families/one alpha, for iterating on the script.
"""
import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from shared_props32 import spearman  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "results/metric_validation"

CAP = 1 << 15          # table size (power of two); load factor set by N
ALPHAS = [0.75, 0.9, 0.95]
GOLDEN64 = 0x9E3779B97F4A7C15
M32 = (1 << 32) - 1
GOOD_CUT = 0.13        # "good" subset: mixers with exact bias below this


def parse_spec(spec):
    parts = spec.strip().strip("[]").split()
    return int(parts[0]), int(parts[1], 16), int(parts[2]), int(parts[3], 16), int(parts[4])


def xmx(keys, s0, m0, s1, m1, s2):
    """Vectorised 2-round xmx. keys: uint64 array -> uint32-range uint64 array.

    This is the hash function applied to keys (allowed); it is not a score."""
    x = keys.astype(np.uint64)
    x ^= x >> s0
    x = (x * np.uint64(m0)) & M32
    x ^= x >> s1
    x = (x * np.uint64(m1)) & M32
    x ^= x >> s2
    return x & M32


def selftest():
    """A correct xmx is a permutation: 2^21 distinct inputs -> 0 collisions."""
    s0, m0, s1, m1, s2 = parse_spec("[16 c7032ab3 15 d1ca34d7 15]")
    keys = np.arange(1 << 21, dtype=np.uint64) * np.uint64(2654435761) & M32
    out = xmx(keys, s0, m0, s1, m1, s2)
    uniq = len(np.unique(out))
    print(f"self-test: {len(keys)} inputs -> {uniq} distinct outputs "
          f"(0 collisions expected for a bijection): {'OK' if uniq == len(keys) else 'FAIL'}")


def load_mixers():
    """Return list of (spec, bias, bic_worst_corr) from the repo CSVs."""
    bias = {r["spec"]: float(r["exact_bias"])
            for r in csv.DictReader(open(D / "set.csv"))}
    rows = {r["spec"]: r for r in csv.DictReader(open(D / "metrics_s1.csv"))}
    return [(s, bias[s], float(rows[s]["bic_worst_corr"]))
            for s in bias if s in rows]


# ---- key families -------------------------------------------------------
def keys_seq(n):        return np.arange(n, dtype=np.uint64)
def keys_stride(step, n): return (np.arange(n, dtype=np.uint64) * np.uint64(step)) & M32
def keys_cluster(n):
    centers = np.arange(0, M32, 1 << 20, dtype=np.uint64)
    c = np.random.RandomState(1).choice(centers, size=n)
    return (c + np.random.RandomState(2).randint(0, 1 << 12, n).astype(np.uint64)) & M32
def keys_lowent(n):     # only low 12 bits + a few high bits vary
    return ((np.random.RandomState(3).randint(0, 1 << 12, n).astype(np.uint64))
            | (np.random.RandomState(4).randint(0, 8, n).astype(np.uint64) << 29)) & M32
def keys_struct(n):     # (a<<16)|b with a,b from small sets: spreads across both halves
    a = np.random.RandomState(5).randint(0, 1 << 12, n).astype(np.uint64)
    b = np.random.RandomState(6).randint(0, 1 << 12, n).astype(np.uint64)
    return ((a << 16) | b) & M32
def keys_rand(n):
    r = np.random.RandomState(7)
    return (((r.randint(0, 1 << 16, n).astype(np.uint64) << 16)
             | r.randint(0, 1 << 16, n).astype(np.uint64)) & M32)
def keys_bitflip(n):    # each key is one random base with a single bit flipped
    r = np.random.RandomState(11)
    bases = (((r.randint(0, 1 << 16, n).astype(np.uint64) << 16)
              | r.randint(0, 1 << 16, n).astype(np.uint64)) & M32)
    bit = r.randint(0, 32, n)
    mask = np.left_shift(1, bit).astype(np.uint64)
    return (bases ^ mask) & M32


FAMILIES = {
    "sequential": keys_seq,
    "stride3": lambda n: keys_stride(3, n),
    "stride65537": lambda n: keys_stride(65537, n),
    "clustered": keys_cluster,
    "low-entropy": keys_lowent,
    "structured": keys_struct,
    "random": keys_rand,
    "single-bit": keys_bitflip,
}


def index_mask(h, cap):    return h & (cap - 1)
def index_mulshift(h, cap):
    k = cap.bit_length() - 1
    return ((h * np.uint64(GOLDEN64)) >> (64 - k)) & (cap - 1)


def lp_costs(home, cap):
    """Exact SEQUENTIAL linear-probe counts via union-find next-free-slot.

    Keys are inserted in arrival order; each probes from its home to the first
    free slot. A disjoint-set over slots makes the first-free lookup amortised
    near-O(1), so long probe runs (clustered/adversarial keys) stay fast.
    Returns per-key probe count (>=1)."""
    n = len(home)
    parent = list(range(cap + 1))

    def find(i):
        root = i
        while parent[root] != root:
            root = parent[root]
        j = i
        while parent[j] != root:
            parent[j], j = root, parent[j]
        return root

    cost = np.empty(n, dtype=np.int64)
    for k in range(n):
        h = int(home[k])
        root = find(h)
        cost[k] = (root - h) % cap + 1
        parent[root] = find((root + 1) % cap)
    return cost


def chain_max(home, cap):
    return int(np.bincount(home, minlength=cap).max())


# ---- deliberately-broken hashes, to prove the sim discriminates ---------
def bad_identity(keys, cap):  return keys & (cap - 1)
def bad_top16(keys, cap):     return (keys >> 16) & (cap - 1)          # high half only
def bad_mod997(keys, cap):    return keys % 997                         # only 997 slots
def bad_lowbits(keys, cap):   return (keys & 0xFFFF) % cap              # only low 16 bits
BAD = [("identity", bad_identity), ("top16", bad_top16),
       ("mod997", bad_mod997), ("low-16-bits", bad_lowbits)]


def fmt_rho(r, n):
    return "  nan  " if n < 3 else f"{r:+.3f}"


def main():
    fast = "fast" in sys.argv
    selftest()
    mixers = load_mixers()
    if fast:                      # quick iteration: a few mixers, families, one alpha/indexing
        mixers = mixers[:12] + [m for m in mixers if m[1] > 2][:3]
        fam_names = ["sequential", "stride65537", "random", "single-bit"]
        indexings = ["mask"]
        alphas = [0.9]
    else:
        fam_names = list(FAMILIES)
        indexings = ["mask", "mulshift"]
        alphas = ALPHAS
    specs = [m[0] for m in mixers]
    print(f"loaded {len(mixers)} validation mixers, bias "
          f"{min(m[1] for m in mixers):.4f}..{max(m[1] for m in mixers):.4f}, "
          f"CAP={CAP}, alphas={alphas}" + ("  [FAST]" if fast else ""))

    nmax = int(round(max(alphas) * CAP)) + 1
    keycache = {name: fn(nmax) for name, fn in FAMILIES.items()}

    IDX = {"mask": index_mask, "mulshift": index_mulshift}
    # result[family][indexing][alpha] -> list of (bias, corr, mean, p99, max)
    results = {}
    for fam in fam_names:
        results[fam] = {k: {} for k in indexings}
        for idx_name in indexings:
            idx = IDX[idx_name]
            for a in alphas:
                n = int(round(a * CAP))
                keys = keycache[fam][:n]
                means = []; p99 = []; pmax = []; biases = []; corrs = []
                for spec, bias, corr, _ in [(s, b, c, s) for s, b, c in mixers]:
                    s0, m0, s1, m1, s2 = parse_spec(spec)
                    home = idx(xmx(keys, s0, m0, s1, m1, s2), CAP)
                    c = lp_costs(home, CAP)
                    means.append(float(c.mean()))
                    p99.append(float(np.percentile(c, 99)))
                    pmax.append(float(c.max()))
                    biases.append(bias); corrs.append(corr)
                results[fam][idx_name][a] = list(zip(biases, corrs, means, p99, pmax))

    # ---- 1. CALIBRATION: broken hashes vs the whole real-mixer range ------
    print("\n=== Calibration: broken hashes vs the full range of real mixers ===")
    print("    (proves the simulation discriminates; broken hashes excluded from")
    print("     correlations). mean probe length, linear probing, mask, alpha=0.9)\n")
    n = int(round(0.9 * CAP))
    cal_fams = [f for f in ("sequential", "low-entropy", "random", "single-bit") if f in results][:3]
    for fam in cal_fams:
        keys = keycache[fam][:n]
        data = results[fam]["mask"][0.9]
        mns = np.array([d[2] for d in data])
        print(f"  {fam}: real mixers mean-probe range "
              f"{mns.min():.3f} (best) .. {mns.max():.3f} (worst), "
              f"median {np.median(mns):.3f}")
        for name, fn in BAD:
            c = lp_costs(fn(keys, CAP), CAP)
            flag = "  <-- catastrophic" if c.mean() > 5 else ""
            print(f"    broken {name:11s} mean={c.mean():8.2f} p99={np.percentile(c, 99):7.0f} "
                  f"max={int(c.max()):6d}{flag}")

    # ---- 2. DIAGNOSTIC: spread of each metric across mixers -------------
    print("\n=== Spread of table metrics across all validation mixers (mask, alpha=0.9) ===")
    print("(near-constant => nothing for bias/corr to predict)\n")
    for fam in fam_names:
        data = results[fam]["mask"][0.9]
        mn = np.array([d[2] for d in data]); p9 = np.array([d[3] for d in data]); pm = np.array([d[4] for d in data])
        print(f"  {fam:12s} | mean {mn.min():.3f}-{mn.max():.3f} (uniq{len(np.unique(mn.round(4)))})"
              f" | p99 {p9.min():.0f}-{p9.max():.0f} (uniq{len(np.unique(p9))})"
              f" | max {pm.min():.0f}-{pm.max():.0f} (uniq{len(np.unique(pm))})")

    # ---- 3. CORRELATION: table metric vs bias / vs corr -----------------
    g_all = None
    print(f"\n=== Spearman rho: table metric vs bias / vs bic_worst_corr (good = bias<{GOOD_CUT}) ===")
    print("    all = full set (bad..good);  good = good-mixer subset\n")
    for fam in fam_names:
        for idx_name in indexings:
            for a in alphas:
                data = results[fam][idx_name][a]
                biases = np.array([d[0] for d in data])
                corrs = np.array([d[1] for d in data])
                if g_all is None:
                    g_all = biases < GOOD_CUT
                for label, metric in (("mean", [d[2] for d in data]),
                                      ("p99 ", [d[3] for d in data]),
                                      ("max ", [d[4] for d in data])):
                    m = np.array(metric)
                    rb = spearman(m, biases); rc = spearman(m, corrs)
                    rb2 = spearman(m[g_all], biases[g_all]); rc2 = spearman(m[g_all], corrs[g_all])
                    tag = f"{fam:12s} {idx_name:8s} a={a} {label}"
                    print(f"  {tag} | vs bias all={fmt_rho(rb, len(m))} good={fmt_rho(rb2, int(g_all.sum()))}"
                          f" | vs corr all={fmt_rho(rc, len(m))} good={fmt_rho(rc2, int(g_all.sum()))}")

    # ---- 4. WORST mixers per family -------------------------------------
    print("\n=== Worst 4 mixers by mean probe (mask, alpha=0.9) per family ===")
    for fam in fam_names:
        data = results[fam]["mask"][0.9]
        order = np.argsort(-np.array([d[2] for d in data]))
        print(f"  {fam}:")
        for i in order[:4]:
            bias, corr, mean, p9, pm = data[i]
            print(f"    bias={bias:.4f} corr={corr:.3f} mean={mean:6.2f} p99={p9:5.0f} max={int(pm):5d}")

    # ---- 5. CHAINS at alpha=1.0 -----------------------------------------
    print("\n=== Spearman rho: max chain length (alpha=1.0, mask) vs bias / vs corr ===")
    for fam in fam_names:
        keys = keycache[fam][:CAP]
        biasv = []; corrv = []; mxv = []
        for spec, bias, corr in mixers:
            s0, m0, s1, m1, s2 = parse_spec(spec)
            home = index_mask(xmx(keys, s0, m0, s1, m1, s2), CAP)
            biasv.append(bias); corrv.append(corr); mxv.append(chain_max(home, CAP))
        biasv = np.array(biasv); corrv = np.array(corrv); mxv = np.array(mxv)
        print(f"  {fam:12s} vs bias={spearman(mxv, biasv):+.3f}  vs corr={spearman(mxv, corrv):+.3f}"
              f"  (median maxchain={np.median(mxv):.0f}, range {int(mxv.min())}-{int(mxv.max())})")

    # ---- save full results ----------------------------------------------
    out = ROOT / "results/htable"
    out.mkdir(exist_ok=True)
    with open(out / "table_results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["family", "indexing", "alpha", "spec", "bias", "bic_worst_corr", "mean", "p99", "max"])
        for fam in fam_names:
            for idx_name in indexings:
                for a in alphas:
                    for i, (bias, corr, mean, p9, pm) in enumerate(results[fam][idx_name][a]):
                        w.writerow([fam, idx_name, a, specs[i], bias, corr, mean, p9, pm])
    print("\nwrote", out / "table_results.csv")


if __name__ == "__main__":
    main()