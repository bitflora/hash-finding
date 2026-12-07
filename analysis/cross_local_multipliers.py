"""Cross the best m0 values with the best m1 values from the F70 campaign.

Reads every exact-bias CSV under results/30fc_followup/, keeps for each
distinct multiplier the lowest bias it reached with any partner, takes the
top N by that score, and writes the N x N cross at 16/15/15 for
`mixlab exact --list`. This answers "do the good m0s and good m1s combine
better than the record?" without assuming the F61 pairing.

Usage: python analysis/cross_local_multipliers.py OUTDIR [N]
"""
import csv, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "results" / "30fc_followup"


def main(outdir, n):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    best0, best1 = {}, {}
    for p in SRC.rglob("*.csv"):
        if "screen" in p.name:
            continue
        try:
            rows = csv.DictReader(open(p, newline=""))
            if "bias" not in (rows.fieldnames or []):
                continue
            for r in rows:
                parts = r["spec"].strip("[]").split()
                if len(parts) != 5:
                    continue
                m0, m1 = int(parts[1], 16), int(parts[3], 16)
                b = float(r["bias"])
                if m0 not in best0 or b < best0[m0]:
                    best0[m0] = b
                if m1 not in best1 or b < best1[m1]:
                    best1[m1] = b
        except (OSError, ValueError):
            continue
    top0 = sorted(best0.items(), key=lambda kv: kv[1])[:n]
    top1 = sorted(best1.items(), key=lambda kv: kv[1])[:n]
    with open(out / "m0_pool.txt", "w") as f:
        for m0, b in top0:
            f.write(f"{m0:08x} {b!r}\n")
    with open(out / "m1_pool.txt", "w") as f:
        for m1, b in top1:
            f.write(f"{m1:08x} {b!r}\n")
    with open(out / "cross.txt", "w") as f:
        for m0, _ in top0:
            for m1, _ in top1:
                f.write(f"[16 {m0:08x} 15 {m1:08x} 15]\n")
    seen = set()
    with open(out / "cross_signs.txt", "w") as f:
        for m0, _ in top0:
            for m1, _ in top1:
                for a in (1, -1):
                    for b in (1, -1):
                        spec = f"[16 {(a*m0)&0xffffffff:08x} 15 {(b*m1)&0xffffffff:08x} 15]"
                        if spec not in seen:
                            seen.add(spec)
                            f.write(spec + "\n")
    print(f"{len(top0)} m0 x {len(top1)} m1 = {len(top0) * len(top1)} specs -> {out / 'cross.txt'}")
    print(f"{len(seen)} distinct specs with all sign combinations -> {out / 'cross_signs.txt'}")
    print("m0 pool:")
    for m0, b in top0[:10]:
        print(f"  {m0:08x} best {b!r}")
    print("m1 pool:")
    for m1, b in top1[:10]:
        print(f"  {m1:08x} best {b!r}")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 50)
