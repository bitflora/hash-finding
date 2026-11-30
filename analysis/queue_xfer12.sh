#!/bin/sh
# 2026-11-29 queue (F55): transplant-seeded 16/15/12 campaign. F54's native
# core screen was weak (best finalist 0.245) and its best race ends came from
# transplanted 16/15/15 cores. Here stage 1 is every known core pair at
# 16/15/s, s in {15,14,13,12} (explored32.csv, sign-folded, ~5,350 pairs),
# each with 2 random high halves plus its best known full multipliers, moved
# to 16/15/12 (native_cores.py gen --xfer). Then the F54 pipeline: 2^22 screen,
# stage 2 (top 300 x 8 draws), exact bias of 40 finalists, exact BIC (plus the
# F54 frontier points), exact-BIC-constrained races (C = each start's own
# worst |corr|, shifts free, --clean-shifts, seeds 1 and 2), and `exact --bic`
# of every accepted or winning race spec. Resumable per stage.
cd "$(dirname "$0")/.." || exit 1
B=harness/target-bic2/release/mixlab.exe
export MIXLAB="$PWD/$B"
R=results/xfer12
Q=$R/queue.log
mkdir -p $R
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }

t=16/15/12; d=xfer12/16_15_12; D=results/$d
N="python analysis/native_cores.py"
[ -f $D/stage1.csv ] || { say "$t gen (xfer)"; $N gen --template $t --xfer 15,14,13,12 --seed 11 --dir $d; }
[ -f $D/screen1.csv ] || { say "$t screen1"; $N screen1 --template $t --dir $d --log2 22; }
[ -f $D/screen2.csv ] || { say "$t stage2"; $N stage2 --template $t --dir $d --top 300 --draws 8 --log2 22; }
[ -f $D/exact.csv ] || { say "$t exact"; $N exact --template $t --dir $d --top 40; }
if [ ! -f $D/exact_bic.csv ]; then
  say "$t exact BIC"
  { cat $D/finalists.txt
    echo "[16 20092ccb 15 2e90b597 12]"; echo "[16 78302aad 15 86521593 12]"; echo "[16 f80cd553 15 9acb1ad9 12]"
  } | sort -u > $D/bic_list.txt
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
