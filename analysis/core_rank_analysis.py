"""F82 analysis: what predicts a core's exact best mixer (byte2_search.py rank labels)?

Reads results/byte2_search/rank.csv (every bias in it comes from mixlab exact via
byte2_search.py) and reports, for the cores descended so far:
  1. how much the descent changed the race results, by race rank
  2. how well the race best predicts the descended best
  3. which low halves recur among good cores (c0 and c1 separately)
  4. signed-digit features of c0 and c1 vs the descended best
  5. F76's class median for pairs inside the class
Usage: python analysis/core_rank_analysis.py   (writes results/byte2_search/rank_analysis.txt)
"""
import csv, math, os, statistics, subprocess, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_gen import fold, longest_run, naf16, shape_words  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "results" / "byte2_search"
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


def changes(c):
    s = [z for _, z in naf16(c)]
    return sum(a != b for a, b in zip(s, s[1:]))


def gaps(c):
    p = [q for q, _ in naf16(c)]
    return "".join(str(b - a) for a, b in zip(p, p[1:]))


def main():
    rows = list(csv.DictReader(open(D / "rank.csv", newline="")))
    for r in rows:
        s = r["end_spec"].strip("[]").split()
        r["c0"], r["c1"] = int(s[1], 16) & 0xFFFF, int(s[3], 16) & 0xFFFF
        r["end"], r["ref"] = float(r["end_bias"]), float(r["ref"])
    known = sorted((r for r in rows if r["source"] == "known"), key=lambda r: r["ref"])
    say(f"{len(rows)} cores ({len(known)} known, {len(rows) - len(known)} class); "
        f"exact best below 0.10704: {sum(r['end'] < 0.10704 for r in rows)}")

    say("\n1. Descent vs race, by race rank (known cores):")
    for lo, hi in ((0, 30), (30, 60), (60, 100), (100, 150), (150, len(known))):
        g = known[lo:hi]
        gain = [r["ref"] - r["end"] for r in g]
        say(f"   race ranks {lo + 1}-{hi}: race best {g[0]['ref']:.4f}-{g[-1]['ref']:.4f}; improved {sum(x > 1e-12 for x in gain)}/{len(g)}, "
            f"mean gain {statistics.fmean(gain):.4f}, max {max(gain):.4f}; descended best median {statistics.median(r['end'] for r in g):.4f}")

    say("\n2. Race best as a predictor of the descended best:")
    say(f"   Spearman over {len(known)} known cores: {spearman([r['ref'] for r in known], [r['end'] for r in known]):+.3f}")
    top = sorted(rows, key=lambda r: r["end"])
    say("   descended top 15 (race rank in brackets): " + ", ".join(
        f"{fold(r['c0']):04x}/{fold(r['c1']):04x} {r['end']:.5f} [{known.index(r) + 1 if r in known else 'class'}]" for r in top[:15]))
    q = sorted(r["end"] for r in rows)
    k20 = q[len(q) // 5]
    say(f"   descended top 20% (< {k20:.4f}): {sum(1 for r in known[:30] if r['end'] < k20)}/30 of race top 30, "
        f"{sum(1 for r in known[150:] if r['end'] < k20)}/{len(known) - 150} of race ranks 151+")

    say("\n3. Recurring low halves (folded), at least 4 cores; mean and best descended bias:")
    for name in ("c0", "c1"):
        g = defaultdict(list)
        for r in rows:
            g[fold(r[name])].append(r["end"])
        rec = sorted(((statistics.fmean(v), min(v), len(v), c) for c, v in g.items() if len(v) >= 4))
        say(f"   {name}: {len(g)} distinct; " + ", ".join(f"{c:04x} n{n} mean {m:.4f} best {b:.4f}" for m, b, n, c in rec))
        # how much of the label variance do these words explain (one-way)?
        L = [math.log(r["end"]) for r in rows]
        gm = statistics.fmean(L)
        gl = defaultdict(list)
        for r, x in zip(rows, L):
            gl[fold(r[name])].append(x)
        ss = sum(len(v) * (statistics.fmean(v) - gm) ** 2 for v in gl.values() if len(v) >= 2)
        tot = sum((x - gm) ** 2 for x in L)
        say(f"   {name} one-way share of log-bias variance (words seen twice or more): {ss / tot:.3f}")

    say("\n4. Signed-digit features vs descended best (Spearman, lower bias = better):")
    e0, e1 = set(map(fold, shape_words("even8"))), set(map(fold, shape_words("w7:14")))
    feats = {
        "NAF weight": lambda c: len(naf16(c)),
        "sign changes": changes,
        "longest run": longest_run,
        "top digit position": lambda c: naf16(c)[-1][0],
        "popcount": lambda c: bin(c).count("1"),
    }
    y = [r["end"] for r in rows]
    for name in ("c0", "c1"):
        for fn, f in feats.items():
            x = [f(fold(r[name])) for r in rows]
            say(f"   {name} {fn}: {spearman(x, y):+.3f}  (values {min(x)}-{max(x)})")
    say(f"   c0 in even8: {sum(fold(r['c0']) in e0 for r in rows)}/{len(rows)}; c1 in w7:14: {sum(fold(r['c1']) in e1 for r in rows)}/{len(rows)}")
    for name, cls in (("c0", e0), ("c1", e1)):
        a = [r["end"] for r in rows if fold(r[name]) in cls]
        b = [r["end"] for r in rows if fold(r[name]) not in cls]
        if a and b:
            say(f"   {name} in shape: median {statistics.median(a):.4f} (n={len(a)}), outside: {statistics.median(b):.4f} (n={len(b)})")
    gp = defaultdict(list)
    for r in rows:
        gp[gaps(fold(r["c1"]))].append(r["end"])
    say("   c1 gap pattern (n>=5), median: " + ", ".join(f"{p} {statistics.median(v):.4f} (n={len(v)})"
                                                    for p, v in sorted(gp.items(), key=lambda kv: statistics.median(kv[1])) if len(v) >= 5))

    say("\n5. F76 class median (4 random high pairs) for pairs in the class:")
    z = r"C:\Program Files\zstd-v1.6.0-win64\zstd.exe" if os.name == "nt" else "zstd"
    txt = subprocess.run([z, "-q", "-dc", str(ROOT / "results" / "core_class_exhaust" / "pairs.csv.zst")],
                         check=True, capture_output=True, text=True).stdout
    med = {(int(r["c0"], 16), int(r["c1"], 16)): float(r["median"]) for r in csv.DictReader(txt.splitlines())}
    inc = [(med[(fold(r["c0"]), fold(r["c1"]))], r["end"]) for r in rows if (fold(r["c0"]), fold(r["c1"])) in med]
    if len(inc) >= 5:
        say(f"   {len(inc)} cores in the class: Spearman(F76 median, descended best) {spearman(*zip(*inc)):+.3f}")
    (D / "rank_analysis.txt").write_text("\n".join(OUT) + "\n")


if __name__ == "__main__":
    main()
