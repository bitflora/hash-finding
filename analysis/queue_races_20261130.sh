#!/bin/sh
# 2026-11-30 race queue (F60). Two campaigns, run concurrently on the GPU:
#  A. Fresh seeds (3, 4, 5) on the 9 low-|corr| frontier points of the README
#     table: exact-BIC-constrained races, C = each start's own exact worst
#     |corr| (F55: "more seeds on the current frontier points").
#  B. Fresh seeds on the 15 distinct sub-0.10704 core pairs (best spec per
#     template + low-16-bit core in explored32.csv): unconstrained races
#     aimed at the record (race_list.py, 3 seeds each, base seed 901).
# Then `exact --bic` of every accepted/winning spec. Resumable.
cd "$(dirname "$0")/.." || exit 1
B=harness/target/racebin/mixlab.exe
export MIXLAB="$PWD/$B"
R=results/races_2026_11_30
mkdir -p $R/frontier $R/record
Q=$R/queue.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }

if [ ! -f $R/frontier/map.csv ]; then
  cat > $R/frontier/specs.txt <<'EOF'
[16 4b0332d3 15 549a3597 15]
[16 9c013335 15 335a2d97 15]
[16 21f0aaad 15 735a2d97 15]
[16 750732cb 15 42d72537 14]
[16 760f3553 15 26521a93 14]
[16 f4032ad3 15 51b94597 13]
[16 e3fd2ab3 15 89b22d37 13]
[16 30094ccb 15 2e90b597 12]
[16 f83cd553 15 9acb1ad9 12]
EOF
  $B exact --bits 32 --bic --list $R/frontier/specs.txt --out $R/frontier/map.csv
fi
if [ ! -f $R/record/starts.csv ]; then
  python - > $R/record/starts.csv <<'EOF'
import csv
rows = sorted((r for r in csv.DictReader(open("results/explored32.csv")) if float(r["bias"]) < 0.10704),
              key=lambda r: float(r["bias"]))
seen = set()
print("spec")
for r in rows:
    c = (r["s0"], r["s1"], r["s2"], int(r["m0"], 16) & 0xffff, int(r["m1"], 16) & 0xffff)
    if c not in seen:
        seen.add(c); print(r["spec"])
EOF
fi

say "races start"
python analysis/bic_frontier_races.py list --map $R/frontier/map.csv --top 9 --seeds 3,4,5 \
  --out $R/frontier > $R/frontier/run.out 2>&1 &
RACE=15 SEEDS=3 SEED=901 python analysis/race_list.py $R/record $R/record/starts.csv > $R/record/run.out 2>&1
wait
say "races done"

say "exact BIC of race specs"
{ grep -h ',improved,' $R/frontier/*.csv $R/record/race_*.csv | cut -d, -f3
  grep -h '^best ' $R/frontier/*.log | sed 's/^best \(\[[^]]*\]\).*/\1/'
  grep -ho '^best \[[^]]*\]' $R/record/*.done | sed 's/^best //'
} | sort -u > $R/race_specs.txt
$B exact --bits 32 --bic --list $R/race_specs.txt --out $R/exact_bic.csv
say "queue done"
