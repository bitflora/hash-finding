#!/bin/sh
# 2026-11-29 queue (F53 follow-up): races from the 198 near-1/3 core pairs at
# 16/15/15 with the exact core filter (race --max-core-corr). Waits for the
# core-scan template sweep (queue_core_scan.sh) and the 16/15/12 queue
# (queue_lows2_12.sh) so the runs do not share the machine.
cd "$(dirname "$0")/.." || exit 1
Q=results/near_third/queue.log
mkdir -p results/near_third
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }
say "waiting for the core-scan sweep and the 16/15/12 queue"
until [ -s results/core_scan/18_17_15_j2.txt ] && grep -q "queue done" results/lows2_12/queue.log 2>/dev/null; do sleep 60; done
say "start"
for st in screen exact races bic summary; do
  say "$st"
  python analysis/near_third_cores.py $st >> $Q 2>&1 || { say "$st failed"; exit 1; }
done
say "queue done"
