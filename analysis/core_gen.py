"""Generate good low-16-bit cores by construction (F72, from F71's rules).

F71 found that a good core is 2-adically complex: many signed digits and short
runs of equal bits. This module works backwards from that. It builds the core
directly from its signed-digit form instead of filtering random words:

    c = sum(s_k * 2**p_k for k) mod 2**16,   s_k in {+1, -1},

with the digit positions p_0 = 0 < p_1 < ... non-adjacent (every gap >= 2).
This is the core's 2-adic non-adjacent form (NAF), truncated to 16 bits, so
its NAF weight is the number of digits and the gap pattern fixes the run
structure.

Shapes (gap pattern of the positions):
  even8     8 digits at 0, 2, ..., 14: c = sum s_i 4**i. 256 words (128 up to
            negation). Every top-200 explored c0 with NAF weight 8 has this
            shape, and its longest run is always <= 2.
  w8x       the other 8-digit shapes (a digit at 15 and one gap of 3).
  w7:T      7 digits, gaps 2..3, highest digit at position T (13, 14 or 15).
            Top-200 c1 values are almost all w7:14 (two gaps of 3).
  w7        any 7-digit shape with gaps 2..3.

High halves (F79, from the exhaustive F77/F78 scans). The two multipliers want
opposite high halves. Count the signed digits of the full 32-bit word's NAF
at positions 16-31 (`high_weight`, carries from the core included), and take
the longest run of equal bits in h:
  m0  weight 3..5, longest run 6..12   (sparse, long runs; 10,793 of 65,536 for
      the record's core)
  m1  weight 6..8, longest run <= 3    (dense, short runs; 18,528)
Each roughly doubles the share of top-1% high halves, and all five scanned
global optima satisfy their rule. F71's core rule (dense, short runs) applies to
m1's high half but is backwards for m0's.

Python here only builds words and specs; every score comes from mixlab
(CLAUDE.md). This module has no scoring code.

Use from Python:
    from core_gen import CoreGen
    g = CoreGen(seed=1)
    g.pair()                 # one (c0, c1) from the default shapes
    g.pairs(100)             # 100 distinct folded pairs
    g.core("w7:14")          # one 16-bit word of a given shape
    high_words("m0", c0)     # every high half h passing the m0 rule for core c0 (sorted)
    g.high_pair(c0, c1)      # one (h0, h1) from the rule sets
    g.specs(pairs, highs)    # full [16 m0 15 m1 15] specs with given high halves

CLI (prints one c0,c1 pair per line, as hex):
    python analysis/core_gen.py N [SEED] [C0_SHAPE] [C1_SHAPE]
"""
import random
import sys
from itertools import product

M16 = 0xFFFF
DEFAULT_C0 = "even8"
DEFAULT_C1 = "w7:14"


def naf16(c):
    """Truncated 2-adic NAF of c mod 2^16 as [(position, sign)], low to high."""
    c &= M16
    out = []
    for i in range(16):
        if c == 0:
            break
        if c & 1:
            z = 2 - (c & 3)
            out.append((i, z))
            c -= z
        c >>= 1
    return out


def word(positions, signs):
    return sum(s * (1 << p) for p, s in zip(positions, signs)) & M16


def fold(c):
    c &= M16
    return min(c, (-c) & M16)


def longest_run(x):
    best = cur = 1
    prev = x & 1
    for i in range(1, 16):
        b = (x >> i) & 1
        cur = cur + 1 if b == prev else 1
        best = max(best, cur)
        prev = b
    return best


def _shapes(weight, gaps):
    """All position tuples starting at 0 with `weight` digits, gaps in `gaps`, top <= 15."""
    out = []
    for gs in product(gaps, repeat=weight - 1):
        pos = [0]
        for g in gs:
            pos.append(pos[-1] + g)
        if pos[-1] <= 15:
            out.append(tuple(pos))
    return out


def shape_words(name):
    """Every distinct odd 16-bit word of a named shape (sorted)."""
    if name == "even8":
        shapes = [tuple(range(0, 16, 2))]
    elif name == "w8x":
        shapes = [s for s in _shapes(8, (2, 3)) if s != tuple(range(0, 16, 2))]
    elif name.startswith("w7"):
        shapes = _shapes(7, (2, 3))
        if ":" in name:
            top = int(name.split(":")[1])
            shapes = [s for s in shapes if s[-1] == top]
    else:
        raise ValueError(f"unknown shape {name!r}")
    words = set()
    for pos in shapes:
        for signs in product((1, -1), repeat=len(pos)):
            c = word(pos, signs)
            # keep only words whose NAF really is this shape (a digit at 15
            # can merge with the sign above it)
            if tuple(p for p, _ in naf16(c)) == pos:
                words.add(c)
    return sorted(words)


HIGH_RULES = {  # (min weight, max weight, min run, max run), F79
    "m0": (3, 5, 6, 12),
    "m1": (6, 8, 1, 3),
}


def high_weight(word32):
    """Number of NAF digits of a 32-bit word at positions 16..31."""
    c = word32 & 0xFFFFFFFF
    n = 0
    for i in range(32):
        if c == 0:
            break
        if c & 1:
            z = 2 - (c & 3)
            n += i >= 16
            c -= z
        c >>= 1
    return n


def high_ok(role, h, low):
    lo_w, hi_w, lo_r, hi_r = HIGH_RULES[role]
    return lo_w <= high_weight(h << 16 | low) <= hi_w and lo_r <= longest_run(h) <= hi_r


_HIGH_CACHE = {}


def high_words(role, low):
    """Every 16-bit high half h for which (h << 16 | low) passes `role`'s rule, sorted."""
    k = (role, low & M16)
    if k not in _HIGH_CACHE:
        _HIGH_CACHE[k] = [h for h in range(1 << 16) if high_ok(role, h, low & M16)]
    return _HIGH_CACHE[k]


class CoreGen:
    def __init__(self, seed=None, c0_shape=DEFAULT_C0, c1_shape=DEFAULT_C1, max_run=3):
        self.rng = random.Random(seed)
        self.pool = {}
        self.c0_shape, self.c1_shape, self.max_run = c0_shape, c1_shape, max_run

    def words(self, shape):
        if shape not in self.pool:
            self.pool[shape] = [c for c in shape_words(shape) if longest_run(c) <= self.max_run]
        return self.pool[shape]

    def core(self, shape):
        return self.rng.choice(self.words(shape))

    def pair(self):
        return self.core(self.c0_shape), self.core(self.c1_shape)

    def pairs(self, n):
        """n pairs, distinct up to negation of each core."""
        total = len({fold(c) for c in self.words(self.c0_shape)}) * \
            len({fold(c) for c in self.words(self.c1_shape)})
        if n > total:
            raise ValueError(f"only {total} distinct folded pairs for these shapes")
        seen, out = set(), []
        while len(out) < n:
            a, b = self.pair()
            k = (fold(a), fold(b))
            if k not in seen:
                seen.add(k)
                out.append((a, b))
        return out

    def high_pair(self, c0, c1):
        """One (h0, h1): h0 from the m0 rule set for c0, h1 from the m1 rule set for c1."""
        return self.rng.choice(high_words("m0", c0)), self.rng.choice(high_words("m1", c1))

    @staticmethod
    def specs(pairs, highs, shifts=(16, 15, 15)):
        s0, s1, s2 = shifts
        return [f"[{s0} {(h0 << 16) | a:08x} {s1} {(h1 << 16) | b:08x} {s2}]"
                for a, b in pairs for h0, h1 in highs]


if __name__ == "__main__":
    args = sys.argv[1:]
    n = int(args[0]) if args else 10
    seed = int(args[1]) if len(args) > 1 else None
    g = CoreGen(seed, *(args[2:4]))
    for a, b in g.pairs(n):
        print(f"{a:04x},{b:04x}")
