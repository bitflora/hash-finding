#!/bin/bash
# 2026-12-07 (F73): races from F72's generated cores (analysis/core_gen.py: c0 = sum +-4^i,
# c1 shape w7:14), built by analysis/generated_core_set.py. Set g6: 3000 generated pairs at
# distance >= 6 from every known good core (as F68's mined set c); g4: 3000 at distance 4-5.
# Each set runs F68's pipeline: screen1 (2^22, 2 high halves), stage 2 top 300 x 8 draws, exact
# top 100, races seed 1 in arms free and pin16; then F45 polish of 6 free winners (>= 4 at
# distance >= 5) and the 3 best pin16 winners with the core held. Polish of g6 runs alongside
# g4's campaign. Resumable: rerun to continue.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
export SCREEN_GPU=1
B=generated_cores_2026_12_07
LOG=results/queue_generated_2026_12_07.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }

campaign() {  # campaign SET FAR NEAR
  local DIR=$B/$1 D=results/$B/$1
  N() { c=$1; shift; python analysis/native_cores.py $c --template 16/15/15 --dir $DIR "$@"; }
  S() { c=$1; shift; python analysis/basin_search.py $c --dir $DIR "$@"; }
  [ -f $D/stage1.csv ] || python analysis/generated_core_set.py --dir $DIR --pairs 3000 --far $2 --near $3 --seed 1 | tee -a $LOG
  [ -f $D/known_cores.csv ] || S novelty-ref
  [ -f $D/screen1.csv ] || { say "$1 screen1"; N screen1 --log2 22; }
  [ -f $D/screen2.csv ] || { say "$1 stage2"; N stage2 --top 300 --draws 8 --log2 22 --seed 2; }
  [ -f $D/exact.csv ] || { say "$1 exact"; N exact --top 100; }
  say "$1 races"; S races --top 105 --workers 4 --arms free,pin16 --seed 1
  S summary > $D/summary.txt
  say "$1 campaign done"
}

polish() {  # polish SPEC OUTDIR (as queue_distant_polish_20261204.sh)
  local C="$1" D="$2"
  mkdir -p $D
  [ -f $D/done.txt ] && return
  for cyc in 1 2 3 4; do
    say "$D cycle $cyc climb from $C"
    [ -f $D/climb$cyc/climb.log ] && grep -q '] end ' $D/climb$cyc/climb.log || bash results/family_followup/climb.sh "$C" $D/climb$cyc 6 > /dev/null
    C2=$(grep '] end ' $D/climb$cyc/climb.log | tail -1 | sed 's/.* end \(\[[^]]*\]\).*/\1/')
    for m in m0 m1; do [ -f $D/tb${cyc}_$m/exact.csv ] || python analysis/topbyte_sweep.py run "$C2" $m $D/tb${cyc}_$m > /dev/null; done
    C3=$(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1)
    [ -z "$C2" ] || [ -z "$C3" ] && { say "$D cycle $cyc: no climb or sweep result, pick left unfinished"; return 1; }
    say "$D cycle $cyc: climb end $C2 $(grep '] end ' $D/climb$cyc/climb.log | tail -1 | awk '{print $NF}'), best top byte $(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1,2)"
    [ "$C3" = "$C" ] && break
    C=$C3
  done
  echo "$C" > $D/done.txt
  say "$D done at $C"
}

followup() {  # followup SET ARM N FAR
  local G=results/$B/$1 R=results/$B/$1/followup_$2
  mkdir -p $R
  [ -f $R/winners_$2.csv ] || awk -F, -v a="$2" 'NR==1 || $1==a' $G/winners.csv > $R/winners_$2.csv
  [ -f $R/picks.tsv ] || python analysis/pick_followup.py $R/winners_$2.csv $3 --far $4 | tr -d '\r' > $R/picks.tsv
  while IFS=$'\t' read -r spec tag; do polish "$spec" $R/$tag; done < $R/picks.tsv
}

pol() {
  followup $1 free 6 4
  ( export FIX_SHIFTS=1 FIX_LOW=16; followup $1 pin16 3 0 )
}

say "generated queue start"
grep -q "g6 campaign done" $LOG || campaign g6 6 99
( pol g6 ) &
grep -q "g4 campaign done" $LOG || campaign g4 4 5
wait
pol g4
say "generated queue done"
