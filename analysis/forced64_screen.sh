#!/usr/bin/env bash
# Shift-forced exact output pairs (FINDINGS F37/F39) in published 64-bit
# mixers, each confirmed by sampled BIC. Everything is computed by mixlab.
# Usage: analysis/forced64_screen.sh   (writes results/forced64/screen.txt)
set -euo pipefail
cd "$(dirname "$0")/.."
M=harness/target/release/mixlab
OUT=results/forced64/screen.txt
: > "$OUT"
grep -v '^#' results/forced64/mixers.txt | while IFS='|' read -r name spec source; do
    shifts=$(echo "$spec" | tr -d '[]' | awk '{s=$1; for (i = 3; i <= NF; i += 2) s = s "/" $i; print s}')
    echo "== $name $spec ($source)" >> "$OUT"
    "$M" forced --bits 64 --shifts "$shifts" --cpu >> "$OUT"
    "$M" bic --bits 64 --spec "$spec" --samples p18 --seeds 1,2 --cpu 2>/dev/null >> "$OUT"
done
echo "wrote $OUT"
