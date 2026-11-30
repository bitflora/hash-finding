"""Random odd multiplier pairs on fixed 64-bit 2-round templates (FINDINGS F59).

Writes a spec list for `mixlab sample --list` (scoring stays in mixlab), and
filters a scored CSV for the next pass of the funnel.

usage: python analysis/random64.py gen OUT.txt N SEED S0/S1/S2 [S0/S1/S2 ...]
       python analysis/random64.py keep SCORED.csv OUT.txt LOG2N K_SD
       (keep specs with ms < K_SD * floor sd, floor sd = sqrt(2/(n^2 * 4096)))
"""
import csv
import random
import sys


def gen(out, n, seed, templates):
    rng = random.Random(seed)
    specs = []
    for t in templates:
        s0, s1, s2 = t.split("/")
        for _ in range(n):
            m0 = rng.getrandbits(64) | 1
            m1 = rng.getrandbits(64) | 1
            specs.append(f"[{s0} {m0:016x} {s1} {m1:016x} {s2}]")
    open(out, "w").write("\n".join(specs) + "\n")
    print(f"{len(specs)} specs -> {out}")


def keep(scored, out, log2n, k):
    n = 2.0 ** log2n
    sd = (2 / (n * n * 4096)) ** 0.5
    rows = list(csv.DictReader(open(scored)))
    sel = sorted((r for r in rows if float(r["ms"]) < k * sd), key=lambda r: float(r["ms"]))
    open(out, "w").write("".join(r["spec"] + "\n" for r in sel))
    print(f"{len(sel)} of {len(rows)} below {k} x {sd:.3e} -> {out}")


if __name__ == "__main__":
    if sys.argv[1] == "gen":
        gen(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5:])
    else:
        keep(sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]))
