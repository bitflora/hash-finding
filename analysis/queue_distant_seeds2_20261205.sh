#!/bin/bash
# 2026-12-05 morning: extra race seeds (2, 3; arms free and pin16) for the c2 and d starts whose
# seed-1 winner (either arm) was below 0.122 at distance >= 5 from every known good core.
# Resumable: rerun to continue.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
LOG=results/queue_distant_2026_12_04.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }
run() {  # run SET STARTS
  for s in 2 3; do
    say "$1 seeds: seed $s"
    python analysis/basin_search.py races --dir distant_cores_2026_12_04/$1 --top 105 --workers 6 --arms free,pin16 --seed $s --only $2
  done
  python analysis/basin_search.py summary --dir distant_cores_2026_12_04/$1 > results/distant_cores_2026_12_04/$1/summary.txt
}
run c2 5,10,13,20,23,28,46,53,63,65,77
run d 1,13,27,33,40,42,77
say "seeds2 done"
