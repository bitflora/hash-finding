#!/bin/sh
# F53: exhaustive (j, j+s2) core scans over s2 = 15 templates (summaries only).
set -e
cd "$(dirname "$0")/.."
BIN=harness/target/release/core-scan
OUT=results/core_scan
mkdir -p "$OUT"
for s1 in 13 14 15 16 17; do
  for s0 in 14 15 16 17 18; do
    f="$OUT/${s0}_${s1}_15_j2.txt"
    [ -s "$f" ] && continue
    "$BIN" --bits 32 --shifts "$s0,$s1,15" --top 10 > "$f.tmp" 2>&1 && mv "$f.tmp" "$f"
    echo "$s0/$s1/15: $(grep 'min max_abs' "$f")"
  done
done
