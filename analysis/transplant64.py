"""Transplant screen for 64-bit 2-round mixers (FINDINGS F59).

Every 2-round multiplier pair from results/forced64/mixers.txt on every shift
template s0, s2 in S02 and s1 in S1 whose slack against the forced-pair
boundary (F58: forced iff max(s0-1, 63-s0) >= s1 + max(0, 64-2*s2)) is at
least MIN_SLACK. Writes the spec list; scoring is `mixlab sample --list`.

usage: python analysis/transplant64.py OUT.txt [MIN_SLACK]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S02 = range(23, 37)
S1 = range(24, 38)


def slack(s0, s1, s2):
    return s1 + max(0, 64 - 2 * s2) - max(s0 - 1, 63 - s0)


def pairs():
    out = []
    for line in (ROOT / "results/forced64/mixers.txt").read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        name, spec, _ = line.split("|")
        f = spec.strip("[]").split()
        if len(f) == 5:
            out.append((name, f[1], f[3]))
    return out


def main():
    dst = Path(sys.argv[1])
    min_slack = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    specs = []
    for _, m0, m1 in pairs():
        for s0 in S02:
            for s1 in S1:
                for s2 in S02:
                    if slack(s0, s1, s2) >= min_slack:
                        specs.append(f"[{s0} {m0} {s1} {m1} {s2}]")
    dst.write_text("\n".join(specs) + "\n")
    print(f"{len(specs)} specs, {len(pairs())} pairs, min slack {min_slack} -> {dst}")


if __name__ == "__main__":
    main()
