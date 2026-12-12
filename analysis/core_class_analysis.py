"""F76 analysis: what ranks cores inside F72's class, and does the rank predict races?

Reads results/core_class_exhaust/pairs.csv (from core_class_exhaust.py collect;
every scored number in it comes from mixlab exact) and reports:
  1. reliability: Spearman between the H fixed high pairs (is the rank a core
     property or high-half noise?)
  2. additivity: how much of log(median) is c0 main effect + c1 main effect
     (two-way decomposition), and how much is c0 x c1 interaction
  3. features of the c0 and c1 main effects (signs, sign changes, gap pattern)
  4. agreement with F72's 16-high medians for the pairs it scored
  5. known good cores (explored32 < 0.115): where they rank in the class
  6. race validity: Spearman of a F73 start core's class rank with its race winner
  7. the top pairs
Usage: python analysis/core_class_analysis.py   (writes results/core_class_exhaust/analysis.txt)
"""
import csv, math, statistics, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_gen import fold, naf16  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "results" / "core_class_exhaust"
OUT = []


def say(s=""):
    OUT.append(s)
    print(s)


def rank(v):
    o = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2
        i = j + 1
    return r


def pearson(x, y):
    mx, my = statistics.fmean(x), statistics.fmean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    return sxy / math.sqrt(sxx * syy) if sxx and syy else float("nan")


def spearman(x, y):
    return pearson(rank(x), rank(y))


def digits(c):
    """NAF signs low to high, positions."""
    n = naf16(c)
    return [p for p, _ in n], [s for _, s in n]


def changes(signs):
    return sum(a != b for a, b in zip(signs, signs[1:]))


def main():
    rows = list(csv.DictReader(open(D / "pairs.csv", newline="")))
    H = sum(k.startswith("b") for k in rows[0])
    P = {(int(r["c0"], 16), int(r["c1"], 16)): (float(r["median"]), [float(r[f"b{i}"]) for i in range(H)])
         for r in rows}
    keys = list(P)
    med = [P[k][0] for k in keys]
    say(f"{len(P)} pairs, {H} high pairs each. median quality: min {min(med):.4f}, "
        + " ".join(f"q{int(q*100)} {sorted(med)[int(q * (len(med) - 1))]:.4f}" for q in (0.01, 0.1, 0.5, 0.9)))

    say("\n1. Reliability (Spearman between high pairs, all pairs):")
    for i in range(H):
        for j in range(i + 1, H):
            say(f"   h{i} vs h{j}: {spearman([P[k][1][i] for k in keys], [P[k][1][j] for k in keys]):+.3f}")

    say("\n2. Two-way decomposition of log(median):")
    L = {k: math.log(P[k][0]) for k in keys}
    g = statistics.fmean(L.values())
    r0, r1 = defaultdict(list), defaultdict(list)
    for (a, b), v in L.items():
        r0[a].append(v); r1[b].append(v)
    e0 = {a: statistics.fmean(v) - g for a, v in r0.items()}
    e1 = {b: statistics.fmean(v) - g for b, v in r1.items()}
    tot = sum((v - g) ** 2 for v in L.values())
    s0 = sum(len(r0[a]) * e ** 2 for a, e in e0.items())
    s1 = sum(len(r1[b]) * e ** 2 for b, e in e1.items())
    say(f"   c0 main {s0 / tot:.3f}, c1 main {s1 / tot:.3f}, interaction + noise {1 - (s0 + s1) / tot:.3f}")
    add = {k: g + e0[k[0]] + e1[k[1]] for k in keys}
    top = sorted(keys, key=lambda k: P[k][0])[:len(keys) // 100]
    say(f"   additive prediction: Spearman with median {spearman([add[k] for k in keys], med):+.3f}; "
        f"of the true top 1% ({len(top)}), {sum(1 for k in top if add[k] <= sorted(add.values())[len(keys) // 100])} are in the additive top 1%")

    for name, idx in (("c0", 0), ("c1", 1)):
        E = []
        for h in range(H):
            m = defaultdict(list)
            for k in keys:
                m[k[idx]].append(math.log(P[k][1][h]))
            E.append([statistics.fmean(m[c]) for c in sorted(m)])
        say(f"   {name} main effect from one high pair at a time, Spearman between high pairs: "
            + " ".join(f"{spearman(E[i], E[j]):+.2f}" for i in range(H) for j in range(i + 1, H)))

    say("\n3. Main-effect features (Spearman with the c0 / c1 effect, lower effect = better):")
    a0 = sorted(e0)
    sg0 = {a: digits(a)[1] for a in a0}
    feats0 = {"sign changes": lambda a: changes(sg0[a]), "+ digits": lambda a: sg0[a].count(1),
              "top digit sign": lambda a: sg0[a][-1], "low digit sign": lambda a: sg0[a][0]}
    for n, f in feats0.items():
        say(f"   c0 {n}: {spearman([f(a) for a in a0], [e0[a] for a in a0]):+.3f}")
    by = defaultdict(list)
    for a in a0:
        by[changes(sg0[a])].append(e0[a])
    say("   c0 effect by sign changes: " + ", ".join(f"{c}: {statistics.fmean(v):+.3f} (n={len(v)})" for c, v in sorted(by.items())))
    a1 = sorted(e1)
    ps1 = {b: digits(b) for b in a1}
    gaps = lambda b: tuple(q - p for p, q in zip(ps1[b][0], ps1[b][0][1:]))
    feats1 = {"sign changes": lambda b: changes(ps1[b][1]), "+ digits": lambda b: ps1[b][1].count(1),
              "first gap-3 index": lambda b: gaps(b).index(3), "last gap-3 index": lambda b: 5 - gaps(b)[::-1].index(3)}
    for n, f in feats1.items():
        say(f"   c1 {n}: {spearman([f(b) for b in a1], [e1[b] for b in a1]):+.3f}")
    byg = defaultdict(list)
    for b in a1:
        byg["".join(map(str, gaps(b)))].append(e1[b])
    say("   c1 effect by gap pattern: " + ", ".join(f"{p}: {statistics.fmean(v):+.3f}" for p, v in sorted(byg.items(), key=lambda kv: statistics.fmean(kv[1]))))
    say("   best c0: " + " ".join(f"{a:04x}({e0[a]:+.2f})" for a in sorted(a0, key=e0.get)[:10]))
    say("   best c1: " + " ".join(f"{b:04x}({e1[b]:+.2f})" for b in sorted(a1, key=e1.get)[:10]))

    say("\n4. Agreement with F72 (16-high medians, results/core_gen/exact.csv):")
    f72 = defaultdict(list)
    p = ROOT / "results" / "core_gen" / "exact.csv"
    if p.exists():
        for r in csv.DictReader(open(p, newline="")):
            s = r["spec"].strip("[]").split()
            k = (fold(int(s[1], 16)), fold(int(s[3], 16)))
            if k in P:
                f72[k].append(float(r["bias"]))
        ks = [k for k, v in f72.items() if len(v) >= 8]
        if ks:
            say(f"   {len(ks)} shared pairs: Spearman {spearman([P[k][0] for k in ks], [statistics.median(f72[k]) for k in ks]):+.3f}")

    rk = {k: i for i, k in enumerate(sorted(keys, key=lambda k: P[k][0]))}
    say("\n5. Known good cores (16/15/15 below 0.115 in explored32.csv) inside the class:")
    known = {}
    for r in csv.DictReader(explored32_io.open_all()):
        if (r["s0"], r["s1"], r["s2"]) == ("16", "15", "15"):
            k = (fold(int(r["m0"], 16)), fold(int(r["m1"], 16)))
            b = float(r["bias"])
            if b < 0.115 and (k not in known or b < known[k]):
                known[k] = b
    inside = [k for k in known if k in P]
    pct = sorted(rk[k] / len(keys) for k in inside)
    say(f"   {len(inside)} of {len(known)} are in the class; class-rank percentiles: "
        + " ".join(f"q{int(q*100)} {pct[int(q * (len(pct) - 1))] * 100:.1f}%" for q in (0.1, 0.25, 0.5, 0.75)))
    say(f"   in the class top 1%: {sum(x < 0.01 for x in pct)}, top 10%: {sum(x < 0.10 for x in pct)}")
    say(f"   Spearman(class rank, best known bias): {spearman([rk[k] for k in inside], [known[k] for k in inside]):+.3f}")

    say("\n6. Race validity (F73 + F74 races, results/generated_cores_2026_12_07/*/winners.csv):")
    for arm in ("free", "pin16"):
        xs, ys, ss = [], [], []
        for s in ("g6", "g4"):
            for r in csv.DictReader(open(ROOT / "results" / "generated_cores_2026_12_07" / s / "winners.csv", newline="")):
                if r["arm"].split("_s")[0] != arm:
                    continue
                q = r["start"].strip("[]").split()
                k = (fold(int(q[1], 16)), fold(int(q[3], 16)))
                if k in P:
                    xs.append(P[k][0]); ys.append(float(r["bias"])); ss.append(float(r["start_bias"]))
        say(f"   {arm}: {len(xs)} races; Spearman(class quality, winner) {spearman(xs, ys):+.3f}; "
            f"Spearman(start exact bias, winner) {spearman(ss, ys):+.3f}")

    say("\n7. Top 25 pairs by median:")
    for k in sorted(keys, key=lambda k: P[k][0])[:25]:
        d = min((bin(k[0] ^ a).count("1") + bin(k[1] ^ b).count("1"), a, b) for a, b in known)
        say(f"   {k[0]:04x}/{k[1]:04x} {P[k][0]:.4f} [{' '.join(f'{x:.3f}' for x in P[k][1])}] "
            f"nearest known {d[1]:04x}/{d[2]:04x} dist {d[0]}")
    (D / "analysis.txt").write_text("\n".join(OUT) + "\n")


if __name__ == "__main__":
    main()
