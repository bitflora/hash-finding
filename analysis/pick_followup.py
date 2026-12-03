"""Pick race winners for the F45 follow-up (climb + top-byte sweeps).

    python analysis/pick_followup.py WINNERS.csv N [--far K] [--skip DIR ...]

Prints `spec<TAB>tag` lines: the N best distinct winners by exact bias, of
which at least K (default 8) are far from known cores (winners.csv `dist`
>= 5), skipping specs already polished under any --skip directory (their
climb1/c.txt holds the start spec).
"""
import csv
import sys
from pathlib import Path


def main():
    path, n = sys.argv[1], int(sys.argv[2])
    far = int(sys.argv[sys.argv.index("--far") + 1]) if "--far" in sys.argv else 8
    skip = set()
    for i, a in enumerate(sys.argv):
        if a == "--skip":
            for c in Path(sys.argv[i + 1]).glob("*/climb1/c.txt"):
                skip.add(c.read_text().splitlines()[1].strip())
    best = {}
    for r in csv.DictReader(open(path, newline="")):
        s = r["winner"].strip()
        if s in skip:
            continue
        b, d = float(r["bias"]), int(r["dist"])
        if s not in best or b < best[s][0]:
            best[s] = (b, d)
    ranked = sorted(best, key=lambda s: best[s][0])
    far_list = [s for s in ranked if best[s][1] >= 5][:far]
    pick = list(far_list)
    for s in ranked:
        if len(pick) >= n:
            break
        if s not in pick:
            pick.append(s)
    pick.sort(key=lambda s: best[s][0])
    for s in pick:
        m0, m1 = s.strip("[]").split()[1], s.strip("[]").split()[3]
        print(f"{s}\t{m0[4:]}_{m1[4:]}_{m0[:4]}")


if __name__ == "__main__":
    main()
