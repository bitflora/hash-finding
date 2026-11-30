#!/bin/sh
# 2026-11-30 race queue, round 2 (F60). Round 1 moved the s2 = 13 frontier
# point e3fd2ab3/89b22d37 (0.14911) to efbf2ab3/d9b22d37 (0.13579) at the
# same max |corr|, so frontier points can still move under new seeds.
# Map: every exact-BIC row under results/ (latest wins), best spec per
# low-16-bit core pair, per final shift s2 in {12, 13, 14}, max |corr| <= CMAX.
# Races: bic_frontier_races.py list (C = each start's own max), seeds 6-8 at
# s2 = 13 and 6-7 at 12 and 14, the three shifts in parallel. Then `exact
# --bic` of every accepted/winning spec. Resumable.
cd "$(dirname "$0")/.." || exit 1
B=harness/target/racebin/mixlab.exe
export MIXLAB="$PWD/$B"
R=results/races_2026_11_30b
mkdir -p $R
Q=$R/queue.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }

[ -f $R/map13.csv ] || python - $R <<'EOF'
import csv, glob, os, sys
out = sys.argv[1]
rows = {}
for f in sorted(glob.glob("results/**/*.csv", recursive=True), key=os.path.getmtime):
    with open(f, newline="") as fh:
        rd = csv.DictReader(fh)
        if not rd.fieldnames or not {"spec", "bias", "bic_max"} <= set(rd.fieldnames):
            continue
        for r in rd:
            try:
                rows[r["spec"]] = (float(r["bias"]), float(r["bic_max"]))
            except ValueError:
                pass
for s2, cmax in (("12", 0.03), ("13", 0.06), ("14", 0.15)):
    best = {}
    for s, (b, m) in rows.items():
        p = s.strip("[]").split()
        if p[4] != s2 or m > cmax:
            continue
        c = (p[0], p[2], int(p[1], 16) & 0xffff, int(p[3], 16) & 0xffff)
        if c not in best or b < best[c][0]:
            best[c] = (b, m, s)
    with open(f"{out}/map{s2}.csv", "w", newline="\n") as fh:
        fh.write("spec,bias,bic_max\n")
        for b, m, s in sorted(best.values()):
            fh.write(f"{s},{b!r},{m!r}\n")
EOF

say "races start"
L="python analysis/bic_frontier_races.py list"
$L --map $R/map13.csv --top 10 --seeds 6,7,8 --out $R/s13 > $R/s13.out 2>&1 &
$L --map $R/map14.csv --top 8 --seeds 6,7 --out $R/s14 > $R/s14.out 2>&1 &
$L --map $R/map12.csv --top 6 --seeds 6,7 --out $R/s12 > $R/s12.out 2>&1
wait
say "races done"

say "exact BIC of race specs"
{ grep -h ',improved,' $R/s1?/*.csv | cut -d, -f3
  grep -h '^best ' $R/s1?/*.log | sed 's/^best \(\[[^]]*\]\).*/\1/'
} | sort -u > $R/race_specs.txt
$B exact --bits 32 --bic --list $R/race_specs.txt --out $R/exact_bic.csv
say "queue done"
