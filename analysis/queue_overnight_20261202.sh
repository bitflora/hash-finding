#!/bin/bash
# 2026-12-02 overnight queue (runs until 07:00 on 2026-12-03, then stops
# before starting the next job). Resumable: rerun to continue.
#  A. F45 follow-up (alternating radius-3 climbs and m0/m1 top-byte sweeps,
#     at most 4 cycles) on F62's 30 best race winners not yet polished.
#  B. A replicate of F62's rule-core campaign: rule_cores.py --seed 22
#     (elites = all 41 atlas families below 0.11), stage 2 with a new seed
#     (F62 reused the default), exact top 300, free races seeds 1 and 2.
#  C. Follow-up on B's 20 best winners.
#  D/E. Same again with --seed 23 / stage-2 seed 3, and its follow-up.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
LOG=results/overnight_2026_12_02.log
DEADLINE=$(date -d "2026-12-03 07:00" +%s)
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }
late() { [ "$(date +%s)" -ge "$DEADLINE" ] && { say "deadline reached, stopping"; exit 0; }; }

polish() {  # polish SPEC OUTDIR
  local C="$1" D="$2"
  mkdir -p $D
  [ -f $D/done.txt ] && return
  for cyc in 1 2 3 4; do
    late
    say "$D cycle $cyc climb from $C"
    [ -f $D/climb$cyc/climb.log ] && grep -q '] end ' $D/climb$cyc/climb.log || bash results/family_followup/climb.sh "$C" $D/climb$cyc 6 > /dev/null
    C2=$(grep '] end ' $D/climb$cyc/climb.log | tail -1 | sed 's/.* end \(\[[^]]*\]\).*/\1/')
    for m in m0 m1; do [ -f $D/tb${cyc}_$m/exact.csv ] || python analysis/topbyte_sweep.py run "$C2" $m $D/tb${cyc}_$m > /dev/null; done
    C3=$(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1)
    say "$D cycle $cyc: climb end $C2 $(grep '] end ' $D/climb$cyc/climb.log | tail -1 | awk '{print $NF}'), best top byte $(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1,2)"
    [ "$C3" = "$C" ] && break
    C=$C3
  done
  echo "$C" > $D/done.txt
  say "$D done at $C"
}

followup() {  # followup WINNERS.csv OUTDIR N [extra pick args]
  local W=$1 R=$2 N=$3; shift 3
  mkdir -p $R
  [ -f $R/picks.tsv ] || python analysis/pick_followup.py $W $N "$@" | tr -d '\r' > $R/picks.tsv
  while IFS=$'\t' read -r spec tag; do polish "$spec" $R/$tag; done < $R/picks.tsv
}

campaign() {  # campaign DIR RULESEED STAGE2SEED
  local DIR=$1 D=results/$1
  mkdir -p $D
  N() { c=$1; shift; python analysis/native_cores.py $c --template 16/15/15 --dir $DIR "$@"; }
  S() { c=$1; shift; python analysis/basin_search.py $c --dir $DIR "$@"; }
  late; [ -f $D/stage1.csv ] || { say "$DIR gen"; python analysis/rule_cores.py --dir $DIR --pairs 100000 --seed $2 --novel 5; }
  [ -f $D/known_cores.csv ] || S novelty-ref
  late; [ -f $D/screen1.csv ] || { say "$DIR screen1"; N screen1 --log2 22; }
  late; [ -f $D/screen2.csv ] || { say "$DIR stage2"; N stage2 --top 1000 --draws 8 --log2 22 --seed $3; }
  late; [ -f $D/exact.csv ] || { say "$DIR exact"; N exact --top 300; }
  late; say "$DIR races seed 1"; S races --top 305 --workers 3 --arms free --seed 1
  late; say "$DIR races seed 2"; S races --top 305 --workers 3 --arms free --seed 2
  S summary > $D/summary.txt
  say "$DIR campaign done"
}

say "queue start"
followup results/rule_cores_2026_11_30/winners.csv results/rule_cores_2026_11_30/followup2 30 \
  --skip results/rule_cores_2026_11_30/followup
campaign rule_cores_2026_12_02a 22 2
followup results/rule_cores_2026_12_02a/winners.csv results/rule_cores_2026_12_02a/followup 20
campaign rule_cores_2026_12_02b 23 3
followup results/rule_cores_2026_12_02b/winners.csv results/rule_cores_2026_12_02b/followup 20
say "queue done"
