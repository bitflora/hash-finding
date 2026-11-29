"""Exact-BIC-constrained races for 2-round 32-bit mixers (F52, section 3).

For each cutoff C on the exact worst single-bit |corr|, pick starts from the
exact BIC map (results/bic_exact32/exact_bic.csv): the lowest-bias specs
that already meet C (at most two per shift template) and the lowest-bias
specs just above C (C < max <= C + 0.05). Race each start with
`mixlab race --max-bic-corr C --bic-exact --clean-shifts`, shifts free,
F18 settings, for each seed. Resumable: a race whose log has a 'best' line
is skipped. Python only picks starts and runs mixlab; every score comes
from the harness.

Usage (repository root):
  python analysis/bic_frontier_races.py plan  [--levels 0.25,0.15,0.10,0.05]
  python analysis/bic_frontier_races.py run   [--levels ...] [--seeds 1,2]
  python analysis/bic_frontier_races.py list  --map CSV --c C --top N --out DIR [--seeds 1,2]
      race the N lowest-bias feasible specs of an `exact --bic` CSV (max <= C);
      without --c, each start races at C = its own max (see main)
Logs go to results/bic_frontier_exact/ (or --out).
"""
import argparse
import csv
import os
import subprocess
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
MIXLAB = Path(os.environ.get("MIXLAB", ROOT / "harness" / "target-bic" / "release" / f"mixlab{EXE}"))
MAP = ROOT / "results" / "bic_exact32" / "exact_bic.csv"
OUT = ROOT / "results" / "bic_frontier_exact"


def template(spec):
    return "/".join(spec.strip("[]").split()[0::2])


def load():
    rows = []
    with open(MAP, newline="") as f:
        for r in csv.DictReader(f):
            try:
                rows.append((float(r["bias"]), float(r["bic_max"]), r["spec"]))
            except (KeyError, ValueError):
                pass
    rows.sort()
    return rows


def starts(rows, c, feasible=4, above=2, per_template=2):
    out, used = [], Counter()
    for bias, mx, spec in rows:
        if mx <= c and used[template(spec)] < per_template and len(out) < feasible:
            used[template(spec)] += 1
            out.append(("in", spec, bias, mx))
    n = 0
    for bias, mx, spec in rows:
        if c < mx <= c + 0.05 and n < above:
            n += 1
            out.append(("above", spec, bias, mx))
    return out


def jobs(levels, seeds):
    rows = load()
    for c in levels:
        for k, (kind, spec, bias, mx) in enumerate(starts(rows, c)):
            for seed in seeds:
                name = f"c{int(round(c * 1000)):03d}_{kind}{k}_s{seed}"
                yield name, c, spec, seed, bias, mx


def race(out, name, c, spec, seed, bias, mx):
    log = out / f"{name}.log"
    if log.exists() and any(l.startswith("best ") for l in log.read_text().splitlines()):
        return
    t = time.time()
    with open(log, "w") as f:
        subprocess.run([str(MIXLAB), "race", "--bits", "32", "--start", spec, "--iters", "25",
                        "--patience", "6", "--neighbors", "96", "--seed", str(seed),
                        "--max-bic-corr", str(c), "--bic-exact", "--clean-shifts",
                        "--out", str(out / f"{name}.csv")], stdout=f, stderr=subprocess.STDOUT, check=False)
    best = next((l for l in log.read_text().splitlines() if l.startswith("best ")), "no best line")
    with open(out / "queue.log", "a") as f:
        f.write(f"{time.strftime('%F %T')} {name} C={c} start {spec} ({bias:.5f}, {mx:.4f}) -> {best} [{time.time() - t:.0f}s]\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "run", "list"])
    ap.add_argument("--map")
    ap.add_argument("--c", type=float)
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--out")
    ap.add_argument("--levels", default="0.25,0.15,0.10,0.05")
    ap.add_argument("--seeds", default="1,2")
    a = ap.parse_args()
    levels = [float(v) for v in a.levels.split(",")]
    seeds = [int(v) for v in a.seeds.split(",")]
    if a.mode == "list":
        out = ROOT / a.out
        out.mkdir(parents=True, exist_ok=True)
        with open(ROOT / a.map, newline="") as f:
            rows = sorted((float(r["bias"]), float(r["bic_max"]), r["spec"]) for r in csv.DictReader(f))
        if a.c is None:
            # Each start races with C = its own exact worst |corr|: lower the
            # bias without becoming more correlated. A start above C never
            # moves, because its worst cell is a core constant (F52). Starts:
            # the `top` lowest-bias specs and the `top // 2` least correlated of
            # the better half by bias.
            pick = rows[:a.top]
            pick += [r for r in sorted(rows[:len(rows) // 2], key=lambda r: r[1]) if r not in pick][:a.top // 2]
            for k, (bias, mx, spec) in enumerate(pick):
                for seed in seeds:
                    race(out, f"auto_r{k}_s{seed}", round(mx + 1e-6, 6), spec, seed, bias, mx)
            return
        rows = [r for r in rows if r[1] <= a.c]
        for k, (bias, mx, spec) in enumerate(rows[:a.top]):
            for seed in seeds:
                race(out, f"c{int(round(a.c * 1000)):03d}_r{k}_s{seed}", a.c, spec, seed, bias, mx)
        return
    todo = list(jobs(levels, seeds))
    if a.mode == "plan":
        for name, c, spec, seed, bias, mx in todo:
            print(f"{name:18s} C={c:.3f} {spec} bias {bias:.5f} max {mx:.4f} seed {seed}")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for name, c, spec, seed, bias, mx in todo:
        race(OUT, name, c, spec, seed, bias, mx)


if __name__ == "__main__":
    main()
