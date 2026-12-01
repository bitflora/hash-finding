"""64-bit low-bit core experiments (FINDINGS F64). Builds spec lists only;
scoring is `mixlab sample --bits 64 --list` and `mixlab bic`.

A core is the low CB bits of both multipliers (default 32); a high half is
the remaining 64 - CB bits. Every spec keeps its core's shifts.

usage:
  python analysis/core64.py controls OUT.txt SEED NHIGH [CB]
      the good cores below plus as many random control cores, each with the
      same NHIGH random high-half pairs (paired design, as F16 at 32 bits)
  python analysis/core64.py search OUT.txt SEED NCORES NHIGH TEMPLATE [CB [MIN_NAF [MOD8]]]
      NCORES random cores on TEMPLATE (S0/S1/S2), NHIGH random high halves
      each (fresh per core). MIN_NAF > 0 keeps only cores whose two CB-bit
      halves both have NAF weight >= MIN_NAF; MOD8 = pm3 also requires
      both = 3 or 5 mod 8 (F64: both predict a low bias floor)
  python analysis/core64.py attach OUT.txt SEED NHIGH CB SPEC [SPEC ...]
      NHIGH fresh random high halves for the core of each SPEC (@FILE reads
      one spec per line)
"""
import random
import sys

GOOD = {
    "ed28": "[32 ed28512f362b0ab5 28 7a62d6b836947145 28]",
    "23bc": "[32 23bc9bca8db54b53 28 fe375f5ae4b95717 27]",
    "c94e": "[32 c94eec5ca1662659 27 6fb88d3dc4d5c9db 27]",
    "d079": "[32 d079ca1ab95674a3 28 443ca6a9ab44c749 27]",
    "2274": "[32 2274bd3d5f35694d 28 61ca26c5b921aaf5 27]",
    "fmix64": "[32 ff51afd7ed558ccd 28 c4ceb9fe1a85ec53 27]",
    "moremur": "[32 3c79ac492ba7b653 28 1c69b3f74ac4ae35 27]",
}


def parse(spec):
    f = spec.strip("[]").split()
    return (int(f[0]), int(f[2]), int(f[4])), (int(f[1], 16), int(f[3], 16))


def fmt(shifts, m0, m1):
    return f"[{shifts[0]} {m0:016x} {shifts[1]} {m1:016x} {shifts[2]}]"


def with_high(shifts, core, high, cb):
    lo = (1 << cb) - 1
    return fmt(shifts, (high[0] << cb) | (core[0] & lo), (high[1] << cb) | (core[1] & lo))


def rand_high(rng, cb):
    return rng.getrandbits(64 - cb), rng.getrandbits(64 - cb)


def rand_core(rng, cb):
    return rng.getrandbits(cb) | 1, rng.getrandbits(cb) | 1


def naf_weight(x):
    """Nonzero digits of the non-adjacent form of x >= 0."""
    w = 0
    while x:
        if x & 1:
            x -= 2 - (x & 3)
            w += 1
        x >>= 1
    return w


def designed_core(rng, cb, min_naf, mod8):
    while True:
        c = rand_core(rng, cb)
        if all(naf_weight(m) >= min_naf for m in c) and (mod8 != "pm3" or all(m % 8 in (3, 5) for m in c)):
            return c


def main():
    mode, out, seed = sys.argv[1], sys.argv[2], int(sys.argv[3])
    rng = random.Random(seed)
    lines = []
    if mode == "controls":
        nhigh = int(sys.argv[4])
        cb = int(sys.argv[5]) if len(sys.argv) > 5 else 32
        highs = [rand_high(rng, cb) for _ in range(nhigh)]
        cores = [(name, *parse(spec)) for name, spec in GOOD.items()]
        for r in range(len(GOOD)):
            cores.append((f"random{r}", (32, 28, 27), rand_core(rng, cb)))
        for name, shifts, core in cores:
            for h, high in enumerate(highs):
                lines.append(f"{name},{h},{with_high(shifts, core, high, cb)}")
        open(out, "w").write("core,high,spec\n" + "\n".join(lines) + "\n")
    elif mode == "search":
        ncores, nhigh = int(sys.argv[4]), int(sys.argv[5])
        shifts = tuple(int(s) for s in sys.argv[6].split("/"))
        cb = int(sys.argv[7]) if len(sys.argv) > 7 else 32
        min_naf = int(sys.argv[8]) if len(sys.argv) > 8 else 0
        mod8 = sys.argv[9] if len(sys.argv) > 9 else ""
        for c in range(ncores):
            core = designed_core(rng, cb, min_naf, mod8)
            for h in range(nhigh):
                lines.append(with_high(shifts, core, rand_high(rng, cb), cb))
        open(out, "w").write("\n".join(lines) + "\n")
    elif mode == "attach":
        nhigh, cb = int(sys.argv[4]), int(sys.argv[5])
        specs = []
        for a in sys.argv[6:]:
            specs += [l.strip() for l in open(a[1:]) if l.strip()] if a.startswith("@") else [a]
        for spec in specs:
            shifts, core = parse(spec)
            for h in range(nhigh):
                lines.append(with_high(shifts, core, rand_high(rng, cb), cb))
        open(out, "w").write("\n".join(lines) + "\n")
    else:
        sys.exit(__doc__)
    print(f"{len(lines)} specs -> {out}")


if __name__ == "__main__":
    main()
