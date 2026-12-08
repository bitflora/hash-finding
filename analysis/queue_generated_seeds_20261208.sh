#!/bin/bash
# 2026-12-08 (F74): extra race seeds for F73's generated-core campaign
# (results/generated_cores_2026_12_07).
#  A. The 4ccb/4b97 basin: seeds 2-7 (arms free, pin16) from g6 start 85, whose seed-1 free race
#     found it (0.10759 before polish); and seeds 1-6 free from the polished endpoint
#     [16 7ff4b335 15 cd164b97 15] = 0.10371 (as queue_basinccd3_20261205.sh).
#  B. Seeds 2-4 (arms free, pin16) for every start whose seed-1 winner (either arm) was below
#     0.122 at distance >= 4 from every known good core: g6 6,9,12,15,22,32,45,64 and
#     g4 3,5,13,21,31,33,35,41,43,54,61,73,74,75,86.
#  C. F45 polish (climb + top-byte sweeps) of the best new seed winners: up to 6 per set,
#     skipping specs already polished in F73.
# Resumable: rerun to continue.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
B=generated_cores_2026_12_07
LOG=results/queue_generated_seeds_2026_12_08.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }
S() { c=$1; shift; python analysis/basin_search.py $c "$@"; }

say "seed queue start"
# A1: from the polished endpoint
D=results/$B/g6/basin_4ccb; mkdir -p $D
E="[16 7ff4b335 15 cd164b97 15]"
run() { [ -f $D/s$1.log ] && grep -q '^best ' $D/s$1.log && return
  $MIXLAB race --bits 32 --start "$E" --iters 25 --patience 6 --neighbors 96 --seed $1 --fix-shifts --out $D/s$1.csv > $D/s$1.log 2>&1; }
for s in 1 2 3; do run $s & done; wait
for s in 4 5 6; do run $s & done; wait
say "basin_4ccb endpoint seeds: $(grep -h '^best ' $D/s*.log | awk '{print $NF}' | sort -g | tr '\n' ' ')"
# A2 + B
for s in 2 3 4 5 6 7; do
  say "g6 seed $s"
  if [ $s -le 4 ]; then ONLY=6,9,12,15,22,32,45,64,85; else ONLY=85; fi
  S races --dir $B/g6 --top 105 --workers 4 --arms free,pin16 --seed $s --only $ONLY
done
for s in 2 3 4; do
  say "g4 seed $s"
  S races --dir $B/g4 --top 105 --workers 4 --arms free,pin16 --seed $s --only 3,5,13,21,31,33,35,41,43,54,61,73,74,75,86
done
for set in g6 g4; do S summary --dir $B/$set > results/$B/$set/summary.txt; done
say "seed races done"

# C: polish (functions as queue_generated_20261207.sh)
polish() {  # polish SPEC OUTDIR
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
for set in g6 g4; do
  G=results/$B/$set R=results/$B/$set/followup_seeds
  mkdir -p $R
  # seed >= 2 winners only, both arms; core held for pin16 winners is not needed: polish free.
  [ -f $R/winners_seeds.csv ] || awk -F, 'NR==1 || $1 ~ /_s[0-9]/' $G/winners.csv > $R/winners_seeds.csv
  [ -f $R/picks.tsv ] || python analysis/pick_followup.py $R/winners_seeds.csv 6 --far 3 \
      --skip $G/followup_free --skip $G/followup_pin16 | tr -d '\r' > $R/picks.tsv
  while IFS=$'\t' read -r spec tag; do polish "$spec" $R/$tag; done < $R/picks.tsv
done
say "seed queue done"
