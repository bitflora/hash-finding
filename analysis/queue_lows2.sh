#!/bin/sh
# 2026-11-28 queue (F52): low-s2 templates cut the exact worst single-bit
# |corr| 4-10x, but only ~130 specs at s2 = 13/14 had ever been scored. For
# each template: a native core screen (native_cores.py, 20k random + arith
# core pairs, 2 high halves, 2^22), stage 2 (top 300 x 8 draws), exact bias
# of 40 finalists + 5 controls, exact BIC of those, then exact-BIC-constrained
# races (shifts free, --clean-shifts), seeds 1 and 2. Each start races at C =
# its own exact worst |corr|: the 8 lowest-bias finalists and the 4 least
# correlated of the better half. (A first 16/15/14 pass at a fixed C = 0.10
# from starts above C never moved: the worst cell is a core constant.) First, a C = 0.30 level on the F52 map tests
# whether 16/15/15 races can get under the ~1/3 floor. Resumable per stage.
cd "$(dirname "$0")/.." || exit 1
B=harness/target-bic2/release/mixlab.exe
export MIXLAB="$PWD/$B"
Q=results/lows2/queue.log
mkdir -p results/lows2
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }

say "C=0.30 level on the F52 map"
python analysis/bic_frontier_races.py run --levels 0.30

for t in 16/15/14 17/15/14 16/16/14 16/15/13 17/15/13; do
  d=lows2/$(echo $t | tr / _); D=results/$d
  N="python analysis/native_cores.py"
  [ -f $D/stage1.csv ] || { say "$t gen"; $N gen --template $t --pairs 20000 --seed 7 --dir $d; }
  [ -f $D/screen1.csv ] || { say "$t screen1"; $N screen1 --template $t --dir $d --log2 22; }
  [ -f $D/screen2.csv ] || { say "$t stage2"; $N stage2 --template $t --dir $d --top 300 --draws 8 --log2 22; }
  [ -f $D/exact.csv ] || { say "$t exact"; $N exact --template $t --dir $d --top 40; }
  [ -f $D/exact_bic.csv ] || { say "$t exact BIC"; $B exact --bits 32 --bic --list $D/finalists.txt --out $D/exact_bic.csv; }
  say "$t races"
  python analysis/bic_frontier_races.py list --map $D/exact_bic.csv --top 8 --out $D/races
done
say "queue done"
