#!/bin/sh
# 2026-11-30 race queue, round 3 (F60): re-race every race end of rounds 1-2
# at s2 <= 14 that moved away from its start (chained races: e3fd2ab3 needed
# two rounds to reach efbf2ab3). C = each end's own exact worst |corr|, seeds
# 9 and 10, then `exact --bic` of every accepted/winning spec. Resumable.
cd "$(dirname "$0")/.." || exit 1
B=harness/target/racebin/mixlab.exe
export MIXLAB="$PWD/$B"
R=results/races_2026_11_30c
mkdir -p $R
Q=$R/queue.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }
[ -f $R/map.csv ] || python - $R <<'PY'
import csv, glob, re, sys
out = sys.argv[1]
ex = {}
for f in ("results/races_2026_11_30/exact_bic.csv", "results/races_2026_11_30b/exact_bic.csv"):
    for r in csv.DictReader(open(f, newline="")):
        ex[r["spec"]] = (float(r["bias"]), float(r["bic_max"]))
ends = set()
for f in glob.glob("results/races_2026_11_30/frontier/queue.log") + glob.glob("results/races_2026_11_30b/s1?/queue.log"):
    for line in open(f):
        m = re.search(r"start (\[[^]]*\]).*-> best (\[[^]]*\])", line)
        if m and m.group(1) != m.group(2) and int(m.group(2).strip("[]").split()[4]) <= 14:
            ends.add(m.group(2))
with open(f"{out}/map.csv", "w", newline="\n") as fh:
    fh.write("spec,bias,bic_max\n")
    for s in sorted(ends, key=lambda s: ex[s]):
        fh.write(f"{s},{ex[s][0]!r},{ex[s][1]!r}\n")
PY
n=$(($(wc -l < $R/map.csv) - 1))
say "races start ($n ends)"
python analysis/bic_frontier_races.py list --map $R/map.csv --top $n --seeds 9 --out $R/races > $R/s9.out 2>&1 &
python analysis/bic_frontier_races.py list --map $R/map.csv --top $n --seeds 10 --out $R/races > $R/s10.out 2>&1
wait
say "races done"
{ grep -h ',improved,' $R/races/*.csv | cut -d, -f3
  grep -h '^best ' $R/races/*.log | sed 's/^best \(\[[^]]*\]\).*/\1/'
} | sort -u > $R/race_specs.txt
$B exact --bits 32 --bic --list $R/race_specs.txt --out $R/exact_bic.csv
say "queue done"
