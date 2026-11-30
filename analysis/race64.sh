#!/usr/bin/env bash
# 64-bit 2-round racing campaign (sampled bias on the GPU, FINDINGS F59).
# Usage: analysis/race64.sh OUTDIR "SPEC" SEED [extra mixlab race args...]
# One race per call; the log is OUTDIR/race_<tag>_s<SEED>.csv. Runs a copy of mixlab
# (target/racebin, copy it there after a build) so rebuilding never hits a locked exe.
# BIC=C sets --max-bic-corr (default 0.1, sampled at 2^16).
set -euo pipefail
out=$1; spec=$2; seed=$3; shift 3
mkdir -p "$out"
tag=$(echo "$spec" | tr -d '[]' | awk '{print $1"_"substr($2,1,6)"_"$3"_"substr($4,1,6)"_"$5}')
log="$out/race_${tag}_s${seed}.csv"
exec "${MIXLAB:-$(dirname "$0")/../harness/target/racebin/mixlab}" race --bits 64 --start "$spec" \
  --clean-shifts --max-bic-corr ${BIC:-0.1} --seed "$seed" "$@" --out "$log"
