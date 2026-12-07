"""Exact BIC of the best sign-variant per signed low-16 core (F70).

Reads an exact-bias CSV (spec,bias,...), groups by the signed low-16 core
pair (m0 & 0xffff, m1 & 0xffff), keeps the lowest-bias spec per core, and
runs `mixlab bic --exact` on it. BIC's worst cell at 16/15/15 is set by the
low bits, so one representative per core classifies every spec with it
(F52). Writes JSON rows (bias, core, max|corr|, in, out_j, out_k, spec).

Usage: python analysis/signed_core_bic.py results/30fc_followup/sub107_signs_exact.csv OUT.json
"""
import csv, json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "harness" / "target" / "release" / ("mixlab.exe" if os.name == "nt" else "mixlab")
PAT = re.compile(r"max\|corr\|=([0-9.]+).*?worst: in (\d+) -> out (\d+),(\d+)")


def core(spec):
    p = spec.strip("[]").split()
    return int(p[1], 16) & 0xFFFF, int(p[3], 16) & 0xFFFF


def main(src, dst):
    best = {}
    with open(src, newline="") as f:
        for r in csv.DictReader(f):
            c, b = core(r["spec"]), float(r["bias"])
            if c not in best or b < best[c][0]:
                best[c] = (b, r["spec"])
    out = []
    for c, (b, spec) in sorted(best.items()):
        txt = subprocess.run([str(BIN), "bic", "--bits", "32", "--spec", spec, "--exact"],
                             capture_output=True, text=True, check=True).stdout
        m = PAT.search(txt)
        if not m:
            sys.exit(f"cannot parse: {txt}")
        out.append(dict(bias=b, core0=c[0], core1=c[1], corr=float(m[1]),
                        i=int(m[2]), j=int(m[3]), k=int(m[4]), spec=spec))
    Path(dst).write_text(json.dumps(out))
    out.sort(key=lambda o: o["bias"])
    low = [o for o in out if o["corr"] < 0.4]
    print(f"{len(out)} signed cores; {len(low)} with max|corr| < 0.4")
    print("low-correlation, by bias:")
    for o in low[:12]:
        print(f"  {o['bias']!r} corr {o['corr']:.4f} core {o['core0']:04x}/{o['core1']:04x} {o['spec']}")
    print("overall, by bias:")
    for o in out[:5]:
        print(f"  {o['bias']!r} corr {o['corr']:.4f} core {o['core0']:04x}/{o['core1']:04x}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
