"""Score cores from analysis/core_gen.py by shape (F72).

Same controlled design as F71 and its replication: each core is scored against
the same 16 high-half pairs (seeds 501/502, as in
results/core_quality/replication, so the groups there are direct
comparisons), and a core's quality is the median exact bias. All scores come
from `mixlab exact --bits 32`.

Groups:
  c0:<shape>  40 c0 of that shape (60 for even8), c1 fixed at 0x34d7
  c1:<shape>  40 c1 of that shape, c0 fixed at 0x2ab3
  gen         100 (c0, c1) pairs from the default generator (even8 x w7:14)

Usage:
  python analysis/core_gen_test.py            # score if needed, then analyse
  python analysis/core_gen_test.py --analyze  # reuse exact.csv
"""
import csv
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
import scipy.stats as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_gen import CoreGen, naf16  # noqa: E402
from core_quality import BIN  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "core_gen"
REP = ROOT / "results" / "core_quality" / "replication" / "cores.csv"
SHAPES = ("even8", "w8x", "w7:13", "w7:14", "w7:15")
GOOD_C0, GOOD_C1 = 0x2AB3, 0x34D7


def highs():
    out = []
    for seed in (501, 502):
        h = random.Random(seed)
        out += [(h.getrandbits(16), h.getrandbits(16)) for _ in range(8)]
    return out


def entries():
    out = []
    for i, s in enumerate(SHAPES):
        g = CoreGen(seed=100 + i, c0_shape=s, c1_shape=s)
        n = 60 if s == "even8" else 40
        c0s = [c for c in dict.fromkeys(g.core(s) for _ in range(20 * n)) if c != GOOD_C0][:n]
        out += [(f"c0:{s}", c, GOOD_C1) for c in c0s]
        c1s = [c for c in dict.fromkeys(g.core(s) for _ in range(20 * n)) if c != GOOD_C1][:40]
        out += [(f"c1:{s}", GOOD_C0, c) for c in c1s]
    out += [("gen", a, b) for a, b in CoreGen(seed=7).pairs(100)]
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    H = highs()
    ent = entries()
    meta, specs = [], set()
    for g, a, b in ent:
        for s in CoreGen.specs([(a, b)], H):
            meta.append((g, a, b, s))
            specs.add(s)
    (OUT / "specs.txt").write_text("\n".join(sorted(specs)) + "\n")
    exact = OUT / "exact.csv"
    if "--analyze" not in sys.argv:
        subprocess.run([str(BIN), "exact", "--bits", "32", "--list", str(OUT / "specs.txt"),
                        "--out", str(exact)], check=True)
    bias = {r["spec"]: float(r["bias"]) for r in csv.DictReader(open(exact, newline=""))}

    per = {}
    for g, a, b, s in meta:
        per.setdefault((g, a, b), []).append(bias[s])
    rows = [dict(group=g, c0=f"{a:04x}", c1=f"{b:04x}", med=float(np.median(v)),
                 signs0="".join("+" if z > 0 else "-" for _, z in naf16(a)))
            for (g, a, b), v in per.items()]
    with open(OUT / "cores.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def meds(g):
        return [r["med"] for r in rows if r["group"] == g]

    L = ["Core shapes from analysis/core_gen.py: median exact bias over 16 high pairs (seeds 501/502)", ""]
    for g in [f"c0:{s}" for s in SHAPES] + [f"c1:{s}" for s in SHAPES] + ["gen"]:
        m = np.array(meds(g))
        L.append(f"  {g:10s} n={len(m):3d}  median {np.median(m):.4f}  q25 {np.quantile(m, .25):.4f}  "
                 f"q75 {np.quantile(m, .75):.4f}  frac<0.4 {np.mean(m < 0.4):.2f}  best {m.min():.4f}")
    L += ["", "Same high halves, from results/core_quality/replication:"]
    ref = {}
    for r in csv.DictReader(open(REP, newline="")):
        ref.setdefault(r["group"], []).append(float(r["med"]))
    for g in ("rand", "filt", "ctl13", "near13"):
        L.append(f"  {g:10s} n={len(ref[g]):3d}  median {np.median(ref[g]):.4f}")
    L += ["", "Mann-Whitney p:",
          f"  gen vs filt       {st.mannwhitneyu(meds('gen'), ref['filt']).pvalue:.2g}"]
    for k in ("c0", "c1"):
        base = meds(f"{k}:{'even8' if k == 'c0' else 'w7:14'}")
        for s in SHAPES:
            if (k, s) in (("c0", "even8"), ("c1", "w7:14")):
                continue
            L.append(f"  {k}: {'even8' if k == 'c0' else 'w7:14'} vs {s:6s} "
                     f"{st.mannwhitneyu(base, meds(f'{k}:{s}')).pvalue:.2g}")
    # sign pattern of even8 c0: number of sign changes
    e8 = [r for r in rows if r["group"] == "c0:even8"]
    sc = [sum(x != y for x, y in zip(r["signs0"], r["signs0"][1:])) for r in e8]
    L.append(f"\nc0:even8 Spearman(sign changes, median) {st.spearmanr(sc, [r['med'] for r in e8]).correlation:+.3f}")
    gen = sorted((r for r in rows if r["group"] == "gen"), key=lambda r: r["med"])
    L.append("Best gen pairs: " + ", ".join(f"{r['c0']}/{r['c1']} {r['med']:.3f}" for r in gen[:6]))
    L.append(f"Best single spec: {min(bias, key=bias.get)} = {min(bias.values()):.5f}; "
             f"below 0.10704: {sum(v < 0.10704 for v in bias.values())}")
    text = "\n".join(L) + "\n"
    (OUT / "summary.txt").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
