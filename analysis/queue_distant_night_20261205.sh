#!/bin/bash
# 2026-12-05: rest of the night. c3 campaign after the c seeds; polish of c2 and c3 race
# winners (queue_distant_polish_20261204.sh) after the set-c polish. Resumable.
cd "$(dirname "$0")/.." || exit 1
L=results/queue_distant_2026_12_04.log P=results/queue_distant_polish_2026_12_04.log
( until grep -q "c seeds done" $L; do sleep 30; done
  bash analysis/queue_distant_20261204.sh c3 >> results/queue_distant_2026_12_04.out 2>&1 ) &
until grep -q "distant polish done" $P; do sleep 30; done
bash analysis/queue_distant_polish_20261204.sh c2 >> results/queue_distant_polish_2026_12_04.out 2>&1
until grep -q "c3 campaign done" $L; do sleep 30; done
bash analysis/queue_distant_polish_20261204.sh c3 >> results/queue_distant_polish_2026_12_04.out 2>&1
wait
