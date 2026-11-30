#!/bin/sh
# 2026-11-29 queue (F54): the 16/15/12 follow-up of the F52 low-s2 campaign.
# The s2 = 12 frontier points ([16 78302aad 15 86521593 12] 0.19763 / 0.0132,
# [16 20f0aaad 15 52debcd7 12] 0.21895 / 0.0096) came from the F52 map and were
# never raced, and only ~65 specs at s2 = 12 had been scored. Same pipeline as
# queue_lows2.sh: native core screen (20k random + arith core pairs, 2 high
# halves, 2^22), stage 2 (top 300 x 8 draws), exact bias of 40 finalists + 5
# controls, exact BIC of those, then exact-BIC-constrained races (shifts free,
# --clean-shifts, seeds 1 and 2), each start at C = its own exact worst |corr|.
# Extra starts: the two s2 = 12 map points. Finally every accepted or winning
# race spec is scored with `exact --bic`. Resumable per stage.
cd "$(dirname "$0")/.." || exit 1
B=harness/target-bic2/release/mixlab.exe
export MIXLAB="$PWD/$B"
R=results/lows2_12
Q=$R/queue.log
mkdir -p $R
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }

t=16/15/12; d=lows2_12/16_15_12; D=results/$d
N="python analysis/native_cores.py"
[ -f $D/stage1.csv ] || { say "$t gen"; $N gen --template $t --pairs 20000 --seed 7 --dir $d; }
[ -f $D/screen1.csv ] || { say "$t screen1"; $N screen1 --template $t --dir $d --log2 22; }
[ -f $D/screen2.csv ] || { say "$t stage2"; $N stage2 --template $t --dir $d --top 300 --draws 8 --log2 22; }
[ -f $D/exact.csv ] || { say "$t exact"; $N exact --template $t --dir $d --top 40; }
if [ ! -f $D/exact_bic.csv ]; then
  say "$t exact BIC"
  { cat $D/finalists.txt; echo "[16 78302aad 15 86521593 12]"; echo "[16 20f0aaad 15 52debcd7 12]"; } | sort -u > $D/bic_list.txt
  $B exact --bits 32 --bic --list $D/bic_list.txt --out $D/exact_bic.csv
fi
say "$t races"
python analysis/bic_frontier_races.py list --map $D/exact_bic.csv --top 8 --out $D/races

if [ ! -f $R/exact_bic.csv ]; then
  say "exact BIC of race specs"
  { grep -h ',improved,' $D/races/*.csv | cut -d, -f3
    grep -h '^best ' $D/races/*.log | sed 's/^best \(\[[^]]*\]\).*/\1/'
  } | sort -u > $R/race_specs.txt
  $B exact --bits 32 --bic --list $R/race_specs.txt --out $R/exact_bic.csv
fi
say "queue done"
