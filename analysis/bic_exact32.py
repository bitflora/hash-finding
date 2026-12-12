"""Exact single-bit BIC for 2-round 32-bit mixers we already know (F52).

Python only chooses specs, runs mixlab and does statistics; every score
comes from `mixlab exact --bic` (harness/src/bic.rs).

Modes
  score   pick specs from results/explored32.csv (all with exact bias below
          --below, every spec outside the 16/15/15 template, references, and
          --extra FILE lines) and score them with a `mixlab exact --bic
          --stream` worker, appending to OUT/exact_bic.csv (resumable).
  report  Pareto frontier of (exact bias, max |corr|), Spearman correlations,
          per-template summaries and recurring worst cells, from every
          exact_bic.csv under results/ (or --csv FILES).

Usage (repository root):
  python analysis/bic_exact32.py score [--below 0.12] [--extra FILE] [--out results/bic_exact32]
  python analysis/bic_exact32.py report [--csv A.csv,B.csv] [--out results/bic_exact32]

The worker binary defaults to harness/target-bic/release/mixlab (a copy, so
the harness can be rebuilt while a run is going); override with MIXLAB=...
"""
import argparse
import csv
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
MIXLAB = Path(os.environ.get("MIXLAB", ROOT / "harness" / "target-bic" / "release" / f"mixlab{EXE}"))

REFERENCES = [
    "[16 85ebca6b 13 c2b2ae35 16]",  # murmur3 fmix32
    "[15 2c1b3c6d 12 297a2d39 15]",  # prospector32
    "[16 7feb352d 15 846ca68b 16]",  # lowbias32
    "[16 21f0aaad 15 d35a2d97 15]",  # TheIronBorn 0.1076
    "[16 21f0aaad 15 735a2d97 15]",  # TheIronBorn 0.10704
    "[16 4b0332d3 15 549a3597 15]",  # F30 record
    "[16 9c013335 15 335a2d97 15]",  # F21
    "[16 6870aaad 15 f452f593 14]",  # F18, C = 0.15, s2 <= 14
    "[16 d610aaad 15 4d90b597 12]",  # F18, C = 0.05
    "[16 7870aaad 15 be523597 12]",  # F18 start
    "[16 7870aaad 15 be523597 14]",  # F18 start
]


def template(spec):
    p = spec.strip("[]").split()
    return "/".join(p[0::2])


def load_scored(paths):
    rows = {}
    for path in paths:
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                try:
                    rows[r["spec"]] = {
                        "spec": r["spec"],
                        "bias": float(r["bias"]),
                        "rms": float(r["bic_rms"]),
                        "max": float(r["bic_max"]),
                        "cell": (int(r["bic_in"]), int(r["bic_j"]), int(r["bic_k"])),
                        "corr": float(r["bic_corr"]),
                        "exact_pairs": int(r["bic_exact_pairs"]),
                    }
                except (KeyError, ValueError):
                    pass
    return rows


def score(args):
    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    path = out / "exact_bic.csv"
    done = set(load_scored([path])) if path.exists() else set()
    specs = []
    with explored32_io.open_all() as f:
        for r in csv.DictReader(f):
            if float(r["bias"]) < args.below or template(r["spec"]) != "16/15/15":
                specs.append((float(r["bias"]), r["spec"]))
    specs.sort()
    want = list(REFERENCES) + [s for _, s in specs]
    if args.extra:
        want += [l.strip() for l in open(args.extra) if l.strip().startswith("[")]
    seen, todo = set(), []
    for s in want:
        if s not in seen and s not in done:
            seen.add(s)
            todo.append(s)
    print(f"{len(done)} already scored, {len(todo)} to score", flush=True)
    if not todo:
        return
    new = not path.exists()
    w = subprocess.Popen([str(MIXLAB), "exact", "--bits", "32", "--bic", "--stream"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    header = w.stdout.readline().strip()
    t0 = time.time()
    with open(path, "a", newline="") as f:
        if new:
            f.write(header + "\n")
        for n, s in enumerate(todo, 1):
            w.stdin.write(s + "\n")
            w.stdin.flush()
            f.write(w.stdout.readline())
            f.flush()
            if n % 100 == 0:
                el = time.time() - t0
                print(f"{n}/{len(todo)}  {el / n:.2f} s/spec  eta {(len(todo) - n) * el / n / 60:.0f} min", flush=True)
    w.stdin.close()
    w.wait()


def spearman(a, b):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra) ** 0.5
    vb = sum((y - mb) ** 2 for y in rb) ** 0.5
    return cov / (va * vb)


def frontier(rows, key="max"):
    """Points not dominated in (bias, key): sorted by bias, key strictly falling."""
    best, out = float("inf"), []
    for r in sorted(rows, key=lambda r: (r["bias"], r[key])):
        if r[key] < best:
            best = r[key]
            out.append(r)
    return out


def report(args):
    paths = [Path(p) for p in args.csv.split(",")] if args.csv else sorted((ROOT / "results").rglob("exact_bic.csv"))
    rows = list(load_scored(paths).values())
    print(f"{len(rows)} specs from {len(paths)} files")
    b = [r["bias"] for r in rows]
    print(f"spearman(bias, max|corr|) = {spearman(b, [r['max'] for r in rows]):+.3f}")
    print(f"spearman(bias, rms corr)  = {spearman(b, [r['rms'] for r in rows]):+.3f}")
    sub = [r for r in rows if r["bias"] < 0.10704]
    if len(sub) > 2:
        print(f"below 0.10704 ({len(sub)}): spearman(bias, max) = "
              f"{spearman([r['bias'] for r in sub], [r['max'] for r in sub]):+.3f}, "
              f"max|corr| range {min(r['max'] for r in sub):.4f}..{max(r['max'] for r in sub):.4f}")
    print("\nPareto frontier (exact bias vs max |corr|):")
    print("| spec | template | exact bias | max |corr| | worst (in -> out j,k) | rms corr x1000 |")
    print("|---|---|---:|---:|---|---:|")
    for r in frontier(rows):
        i, j, k = r["cell"]
        print(f"| `{r['spec']}` | {template(r['spec'])} | {r['bias']:.5f} | {r['max']:.4f} | {i} -> {j},{k} ({r['corr']:+.4f}) | {r['rms']:.3f} |")
    print("\nPareto frontier (exact bias vs rms corr):")
    for r in frontier(rows, "rms"):
        print(f"  {r['spec']}  bias {r['bias']:.5f}  rms {r['rms']:.3f}  max {r['max']:.4f}")
    print("\nPer template (n >= 5): best bias, lowest max|corr|, and the lowest max|corr| with bias < 0.13")
    by = defaultdict(list)
    for r in rows:
        by[template(r["spec"])].append(r)
    for t, rs in sorted(by.items(), key=lambda kv: min(r["bias"] for r in kv[1])):
        if len(rs) < 5:
            continue
        lo = min(rs, key=lambda r: r["bias"])
        lc = min(rs, key=lambda r: r["max"])
        good = [r for r in rs if r["bias"] < 0.13]
        lg = min(good, key=lambda r: r["max"]) if good else None
        print(f"  {t:9s} n={len(rs):5d}  best bias {lo['bias']:.5f} (max {lo['max']:.3f})  "
              f"lowest max {lc['max']:.3f} (bias {lc['bias']:.4f})"
              + (f"  <0.13: max {lg['max']:.3f} (bias {lg['bias']:.4f})" if lg else ""))
    print("\nMost common worst cells among specs below 0.12:")
    c = Counter(r["cell"] for r in rows if r["bias"] < 0.12)
    for cell, n in c.most_common(8):
        print(f"  in {cell[0]} -> out {cell[1]},{cell[2]}: {n}")
    for cut in (0.30, 0.25, 0.15, 0.10, 0.08, 0.05, 0.025):
        ok = [r for r in rows if r["max"] <= cut]
        if ok:
            r = min(ok, key=lambda r: r["bias"])
            print(f"  max|corr| <= {cut:5.3f}: {len(ok):5d} specs, best {r['spec']} bias {r['bias']:.5f} (max {r['max']:.4f})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["score", "report"])
    ap.add_argument("--below", type=float, default=0.12)
    ap.add_argument("--extra")
    ap.add_argument("--csv")
    ap.add_argument("--out", default="results/bic_exact32")
    args = ap.parse_args()
    score(args) if args.mode == "score" else report(args)


if __name__ == "__main__":
    sys.exit(main())
