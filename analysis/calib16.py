"""Calibrate the 32-bit search pipeline on a width where the answer is known.

`mixlab exhaust --bits W --shifts S0/S1/S2 --table F.f32` writes the exact bias
of every odd 2-round pair at width W (16 bits: 2^30 pairs). This script only
looks scores up in that table (no score is computed here) and replays our
search methods on it:

  landscape   global optimum, 1-flip and race-move local optima, negation twins
  cores       core = low W/2 bits of both words (the F10/F71 "low-bit core");
              exact best of every core vs a fixed-high-half screen (F71/F76)
  greedy      best-improvement 1-flip descent from random starts (basin shares)
  races       mixlab-race-like search: 1-3 flips in one word, 96 per iteration,
              best improving neighbour accepted, patience 6
  pipeline    race -> high-half coordinate descent (F77/F78/F80 analog) ->
              sign escapes (F70 analog) -> descent again
  digits      signed-digit (NAF) move set and partial negation (proposal 1)

Usage (all arguments required; there is no --help mode that runs):
  python analysis/calib16.py --table results/exhaust16/tables/s8_7_9.f32 \
      --bits 16 --shifts 8/7/9 --out results/calib16/s8_7_9 --seed 1
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

P = argparse.ArgumentParser()
P.add_argument("--table", required=True)
P.add_argument("--bits", type=int, required=True)
P.add_argument("--shifts", required=True)
P.add_argument("--out", required=True)
P.add_argument("--seed", type=int, required=True)
P.add_argument("--greedy-starts", type=int, default=1_000_000)
P.add_argument("--races", type=int, default=4000)
P.add_argument("--screen-highs", type=int, default=16)
P.add_argument("--race-iters", type=int, default=25)  # F43 used 25 iterations
args = P.parse_args()

W = args.bits
H = W - 1  # index bits per word (bit 0 of a multiplier is always 1)
MASKW = (1 << W) - 1
HALF = W // 2  # core width
OUT = Path(args.out)
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(args.seed)
LOG = open(OUT / "report.txt", "w", encoding="utf-8")


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    LOG.write(s + "\n")
    LOG.flush()


T0 = time.time()
t = np.fromfile(args.table, dtype=np.float32)
assert t.size == 1 << (2 * H), f"table has {t.size} entries, want {1 << 2 * H}"
N = t.size


def idx(m0, m1):
    return ((np.asarray(m0, np.int64) >> 1) << H) | (np.asarray(m1, np.int64) >> 1)


def words(i):
    i = np.asarray(i, np.int64)
    return ((i >> H) << 1) | 1, ((i & ((1 << H) - 1)) << 1) | 1


def spec(i):
    m0, m1 = words(i)
    s = args.shifts.split("/")
    w = (W + 3) // 4
    return f"[{s[0]} {int(m0):0{w}x} {s[1]} {int(m1):0{w}x} {s[2]}]"


def neg(m):
    return (-np.asarray(m, np.int64)) & MASKW


def q(v, ps=(0, 0.001, 0.01, 0.1, 0.5, 0.9)):
    return "  ".join(f"q{p:g}={np.quantile(v, p):.4f}" for p in ps)


# ---------------------------------------------------------------- landscape
say(f"# calib16: {args.shifts} at {W} bits, table {args.table}, seed {args.seed}")
order_top = np.argpartition(t, 2000)[:2000]
order_top = order_top[np.argsort(t[order_top])]
G = int(order_top[0])
gv = float(t[G])
say(f"\n## Landscape\nglobal optimum {spec(G)} = {gv:.5f}")
say("distribution of all pairs:", q(t))
say("top 10:", ", ".join(f"{spec(i)}={t[i]:.4f}" for i in order_top[:10]))
g0, g1 = words(G)
for name, a, b in (("neg m0", neg(g0), g1), ("neg m1", g0, neg(g1)), ("neg both", neg(g0), neg(g1))):
    j = int(idx(a, b))
    rank = int((t < t[j]).sum())
    say(f"  twin {name}: {spec(j)} = {t[j]:.5f} (rank {rank})")

# 1-flip local optima (no strictly better single-bit neighbour)
loc = np.ones(N, dtype=bool)
for b in range(2 * H):
    v = t.reshape(-1, 2, 1 << b)
    lv = loc.reshape(-1, 2, 1 << b)
    lv[:, 0, :] &= v[:, 0, :] <= v[:, 1, :]
    lv[:, 1, :] &= v[:, 1, :] <= v[:, 0, :]
L1 = np.flatnonzero(loc).astype(np.int64)
del loc
L1v = t[L1]
o = np.argsort(L1v)
L1, L1v = L1[o], L1v[o]
say(f"1-flip local optima: {L1.size} ({L1.size / N:.2e} of pairs); values {q(L1v)}")
say("  best 10 local optima:", ", ".join(f"{t[i]:.4f}" for i in L1[:10]))

# race move set: 1-3 distinct flips within one word (bits 1..W-1)
offs = []
for w0 in (0, H):
    bits = range(H)
    for a in bits:
        offs.append(1 << (a + w0))
        for b in range(a + 1, H):
            offs.append((1 << (a + w0)) | (1 << (b + w0)))
            for c in range(b + 1, H):
                offs.append((1 << (a + w0)) | (1 << (b + w0)) | (1 << (c + w0)))
RACE_OFFS = np.array(offs, dtype=np.int64)
keep = np.zeros(L1.size, dtype=bool)
CH = max(1, 20_000_000 // RACE_OFFS.size)
for s in range(0, L1.size, CH):
    blk = L1[s : s + CH]
    nb = t[blk[:, None] ^ RACE_OFFS[None, :]]
    keep[s : s + CH] = (nb >= t[blk][:, None]).all(axis=1)
LR = L1[keep]
say(f"race-move local optima (1-3 flips in one word, {RACE_OFFS.size} moves): {LR.size}; values {q(t[LR])}")
say(f"  global optimum is a race-move optimum: {bool((LR == G).any())}")
for pct in (1, 2, 5, 10):
    say(f"  race-move optima within {pct}% of the global: {int((t[LR] <= gv * (1 + pct / 100)).sum())}")
np.savetxt(OUT / "race_optima_top200.csv", np.c_[LR[:200], t[LR[:200]]], fmt=["%d", "%.6f"],
           header="index,bias", comments="")
with open(OUT / "race_optima_top200_specs.csv", "w") as f:
    f.write("spec,bias\n")
    for i in LR[:200]:
        f.write(f"{spec(i)},{t[i]:.6f}\n")


def ham(a, b):
    return bin(int(a) ^ int(b)).count("1")


say("  best race optima and their distance to the global (bits flipped in m0/m1):")
for i in LR[:12]:
    a0, a1 = words(i)
    tw = []
    for name, x0, x1 in (("", g0, g1), ("-m0", neg(g0), g1), ("-m1", g0, neg(g1)), ("-both", neg(g0), neg(g1))):
        tw.append(f"{name or 'G'}:{ham(a0, x0)}/{ham(a1, x1)}")
    say(f"    {spec(i)} = {t[i]:.4f}  dist " + " ".join(tw))

# ---------------------------------------------------------------- cores
say(f"\n## Cores (low {HALF} bits of each word)")
nc = 1 << (HALF - 1)
nh = 1 << (W - HALF)
# index bits of a word: low HALF-1 bits are core bits 1..HALF-1, top W-HALF are the high half
T4 = t.reshape(nh, nc, nh, nc)  # (h0, c0, h1, c1)
core_best = T4.min(axis=(0, 2))  # (c0, c1)
gc0 = (int(g0) & ((1 << HALF) - 1)) >> 1
gc1 = (int(g1) & ((1 << HALF) - 1)) >> 1
cb = core_best.ravel()
grank = int((cb < core_best[gc0, gc1]).sum())
say(f"exact best of every core pair ({cb.size} cores): {q(cb)}")
say(f"global optimum's core c0={int(g0) & ((1 << HALF) - 1):x} c1={int(g1) & ((1 << HALF) - 1):x} is rank {grank} by core best")
hs = rng.integers(0, nh, size=(args.screen_highs, 2))
screen = np.median(np.stack([T4[h0, :, h1, :] for h0, h1 in hs]), axis=0)
srank = int((screen < screen[gc0, gc1]).sum())
rho = spearmanr(screen.ravel(), cb).statistic
say(f"screen = median over {args.screen_highs} fixed random high pairs: Spearman(screen, core best) = {rho:.3f}")
for frac in (0.01, 0.05):
    k = max(10, int(frac * cb.size))
    top = np.argsort(screen.ravel())[:k]
    say(f"  inside the screen's top {frac:.0%} ({k} cores): Spearman(screen, core best) = {spearmanr(screen.ravel()[top], cb[top]).statistic:.3f}")
say(f"  global optimum's core ranks {srank} of {cb.size} by screen (top {100 * (srank + 1) / cb.size:.2f}%)")
for frac in (0.001, 0.01, 0.05, 0.1):
    k = max(1, int(frac * cb.size))
    top = np.argsort(screen.ravel())[:k]
    say(f"  best core among screen top {frac:.1%} ({k} cores): {cb[top].min():.4f}"
        f"  (global in it: {int(gc0 * nc + gc1) in set(top.tolist())})")
c0_eff = np.log(core_best).mean(axis=1)
c1_eff = np.log(core_best).mean(axis=0)
lg = np.log(core_best)
tot = ((lg - lg.mean()) ** 2).sum()
say(f"  variance of log(core best): c0 main {(nc * ((c0_eff - lg.mean()) ** 2).sum()) / tot:.3f},"
    f" c1 main {(nc * ((c1_eff - lg.mean()) ** 2).sum()) / tot:.3f}")
# per-core: is the core best a coordinate-wise optimum reachable by alternating high-half scans?


def high_descent(i, max_rounds=20):
    """Alternate exact scans of m1's and m0's high half (core fixed) until stable."""
    i = np.asarray(i, np.int64).copy()
    hv = np.arange(nh, dtype=np.int64) << (HALF - 1)
    lowmask = (1 << (HALF - 1)) - 1
    for _ in range(max_rounds):
        prev = i.copy()
        for w0 in (0, H):  # m1 first (F80: m1 carries more), then m0
            base = i & ~(((1 << H) - 1 - lowmask) << w0)
            cand = base[:, None] | (hv[None, :] << w0)
            j = np.argmin(t[cand], axis=1)
            i = cand[np.arange(i.size), j]
        if (i == prev).all():
            break
    return i


# coordinate descent from random high halves on every core: does it reach the core best?
c_all = np.arange(nc * nc)
st = (rng.integers(0, nh, c_all.size) << (HALF - 1 + H)) | ((c_all // nc) << H) | \
     (rng.integers(0, nh, c_all.size) << (HALF - 1)) | (c_all % nc)
ends = high_descent(st)
hit = np.isclose(t[ends], cb[c_all])
say(f"high-half coordinate descent from one random high pair per core reaches the core's exact best on {hit.mean():.3f} of cores;"
    f" median excess {np.median(t[ends] / cb[c_all] - 1):.4f}")
say(f"  on the global optimum's core: end {t[ends[gc0 * nc + gc1]]:.4f} vs best {cb[gc0 * nc + gc1]:.4f}")

# restarts on the best 2% of cores (where the 32-bit descents work): one descent per core vs several
topk = np.argsort(cb)[: max(10, cb.size // 50)]
bst = np.full(topk.size, np.inf)
for k in range(1, 17):
    s0 = (rng.integers(0, nh, topk.size) << (HALF - 1 + H)) | ((topk // nc) << H) |          (rng.integers(0, nh, topk.size) << (HALF - 1)) | (topk % nc)
    bst = np.minimum(bst, t[high_descent(s0)])
    if k in (1, 2, 4, 8, 16):
        say(f"  best {topk.size} cores, {k} random-restart descents: reach the core best on {np.isclose(bst, cb[topk]).mean():.3f};"
            f" max excess {np.max(bst / cb[topk] - 1):.4f}")


def core_of(i):
    i = np.asarray(i, np.int64)
    return ((i >> H) & ((1 << (HALF - 1)) - 1)) * nc + (i & ((1 << (HALF - 1)) - 1))




# ---------------------------------------------------------------- greedy 1-flip


FLIP = (1 << np.arange(2 * H, dtype=np.int64))


def greedy(i, offs, max_steps=200):
    i = np.asarray(i, np.int64).copy()
    for _ in range(max_steps):
        nb = i[:, None] ^ offs[None, :]
        v = t[nb]
        j = np.argmin(v, axis=1)
        better = v[np.arange(i.size), j] < t[i]
        if not better.any():
            break
        i[better] = nb[better, j[better]]
    return i


def basin_report(name, ends):
    v = t[ends]
    gfrac = (ends == G).mean()
    top10 = set(order_top[:10].tolist())
    say(f"{name}: P(end = global) = {gfrac:.2e}; P(end in top 10 pairs) = {np.isin(ends, list(top10)).mean():.2e};"
        f" ends {q(v, (0, 0.01, 0.1, 0.5))}")
    return gfrac


say("\n## Greedy descents from uniform random starts")
S = rng.integers(0, N, args.greedy_starts)
e1 = greedy(S, FLIP)
basin_report("best-improvement 1-flip descent", e1)
e3 = greedy(S[: args.greedy_starts // 10], RACE_OFFS)
basin_report("best-improvement race-move descent (1-3 flips in a word)", e3)

# ---------------------------------------------------------------- races
say(f"\n## Races (1-3 flips in one word, p=.6/.3/.1; 96 neighbours/iteration; best improving accepted; patience 6; max {args.race_iters} iterations)")


def race(starts, k=96, patience=6, max_iter=None):
    max_iter = max_iter or args.race_iters
    cur = np.asarray(starts, np.int64).copy()
    stale = np.zeros(cur.size, np.int64)
    evals = np.zeros(cur.size, np.int64)
    for _ in range(max_iter):
        act = stale < patience
        if not act.any():
            break
        a = np.flatnonzero(act)
        n = a.size
        word = rng.integers(0, 2, (n, k)) * H
        r = rng.random((n, k))
        nfl = np.where(r < 0.6, 1, np.where(r < 0.9, 2, 3))
        m = np.zeros((n, k), np.int64)
        for f in range(3):
            b = rng.integers(0, H, (n, k))
            m ^= np.where(f < nfl, 1 << (b + word), 0)
        nb = cur[a][:, None] ^ m
        v = t[nb]
        v[m == 0] = np.inf
        j = np.argmin(v, axis=1)
        better = v[np.arange(n), j] < t[cur[a]]
        evals[a] += k
        cur[a[better]] = nb[better, j[better]]
        stale[a[better]] = 0
        stale[a[~better]] += 1
    return cur, evals


R = args.races
rs = rng.integers(0, N, R)
re, rev = race(rs)
pr = basin_report(f"{R} races from uniform random starts", re)
say(f"  median exact lookups per race {np.median(rev):.0f}")
ue, _ = race(rs, max_iter=1000)
basin_report("  same starts, no iteration cap", ue)
# starts from screen-good cores (F72/F73 analog): top 1% of cores by screen, random high halves
topc = np.argsort(screen.ravel())[: max(1, cb.size // 100)]
pick = topc[rng.integers(0, topc.size, R)]
gs = (rng.integers(0, nh, R) << (HALF - 1 + H)) | ((pick // nc) << H) | (rng.integers(0, nh, R) << (HALF - 1)) | (pick % nc)
ge, _ = race(gs)
basin_report(f"{R} races from screen top-1% cores with random high halves", ge)

# ---------------------------------------------------------------- pipeline
say("\n## Pipeline: race -> high-half descent -> sign escapes -> descent")


def sign_escape(i):
    best = i.copy()
    for which in ("m0", "m1", "both"):
        m0, m1 = words(i)
        if which in ("m0", "both"):
            m0 = neg(m0)
        if which in ("m1", "both"):
            m1 = neg(m1)
        j = high_descent(idx(m0, m1))
        better = t[j] < t[best]
        best[better] = j[better]
    return best


for name, ends in (("random-start races", re), ("good-core races", ge)):
    d = high_descent(ends)
    s = sign_escape(d)
    s2, _ = race(s)
    s2 = high_descent(s2)
    say(f"[{name}]")
    basin_report("  after race", ends)
    basin_report("  + high-half descent", d)
    basin_report("  + sign escapes", s)
    basin_report("  + race and descent again", s2)
    cc = core_of(d)
    good = np.isin(cc, topk)
    say(f"  descent from the race end reaches its core's exact best on {np.isclose(t[d], cb[cc]).mean():.3f} of runs"
        f" ({np.isclose(t[d][good], cb[cc][good]).mean():.3f} of the {good.sum()} runs whose core is in the best 2%)")
    # how many races until the global is found at least once, by bootstrap
    hitp = (s2 == G).mean()
    if hitp > 0:
        say(f"  expected pipeline runs to find the global: {1 / hitp:.0f}")
    gap = np.median(t[s2]) / gv - 1
    say(f"  median pipeline end is {100 * gap:.1f}% above the global; best 1% end is {100 * (np.quantile(t[s2], 0.01) / gv - 1):.1f}% above")

# ---------------------------------------------------------------- digit moves
say("\n## Signed-digit (NAF) moves and partial negation")


def naf(m):
    d = []
    while m:
        if m & 1:
            z = 2 - (m & 3)
            m -= z
        else:
            z = 0
        d.append(z)
        m >>= 1
    return d


def digit_moves(m):
    """All odd W-bit words one signed-digit move from odd m."""
    out = set()
    d = naf(m)
    val = lambda x: x & MASKW
    for p, z in enumerate(d):
        if z == 0:
            continue
        for np_ in (p - 1, p + 1):
            if 0 <= np_ < W:
                out.add(val(m - z * (1 << p) + z * (1 << np_)))
        out.add(val(m - 2 * z * (1 << p)))  # sign flip
        if p > 0:
            out.add(val(m - z * (1 << p)))  # delete
    for p in range(1, W):
        if p >= len(d) or d[p] == 0:
            out.add(val(m + (1 << p)))
            out.add(val(m - (1 << p)))
    for k in range(1, W):  # partial negation: complement bits k..W-1 (k=1 is -m)
        out.add(m ^ (MASKW ^ ((1 << k) - 1)))
    out.discard(m)
    return sorted(x for x in out if x & 1)


words_all = np.arange(1, 1 << W, 2)
lists = [digit_moves(int(m)) for m in words_all]
K = max(len(x) for x in lists)
NB = np.array([[x >> 1 for x in l] + [m >> 1] * (K - len(l)) for m, l in zip(words_all, lists)], dtype=np.int64)
say(f"digit neighbours per word: median {np.median([len(x) for x in lists]):.0f}, max {K}")


def digit_greedy(i, include_flips, max_steps=200):
    i = np.asarray(i, np.int64).copy()
    lowm = (1 << H) - 1
    for _ in range(max_steps):
        a0, a1 = i >> H, i & lowm
        c = [(NB[a0] << H) | a1[:, None], (a0[:, None] << H) | NB[a1]]
        if include_flips:
            c.append(i[:, None] ^ FLIP[None, :])
        nb = np.concatenate(c, axis=1)
        v = t[nb]
        j = np.argmin(v, axis=1)
        better = v[np.arange(i.size), j] < t[i]
        if not better.any():
            break
        i[better] = nb[better, j[better]]
    return i


Sd = S[: args.greedy_starts // 4]
say("(every single-bit flip of bits 1..W-1 is itself a digit move, so the digit set contains the 1-flip set)")
basin_report("best-improvement digit-move descent", digit_greedy(Sd, False))
# escapes: from race-move local optima, how many have an improving digit move, and where does descent go?
lo = LR[: min(LR.size, 20000)]
esc = digit_greedy(lo, True)
moved = t[esc] < t[lo]
say(f"of the best {lo.size} race-move local optima, {moved.mean():.3f} have an improving digit move;"
    f" descent from them reaches the global from {(esc == G).mean():.4f}")
for i in lo[:10]:
    j = int(digit_greedy(np.array([i]), True)[0])
    say(f"  {spec(i)} = {t[i]:.4f} -> {spec(j)} = {t[j]:.4f}")
# digit-move pipeline: races then digit descent
for name, ends in (("random-start races", re), ("good-core races", ge)):
    d = digit_greedy(high_descent(ends), True)
    basin_report(f"[{name}] race + high descent + digit descent", d)

say(f"\n(done in {time.time() - T0:.0f}s)")
