"""Signed-digit (arithmetic) move descent for 2-round 32-bit xmx mixers at 16/15/15.

Races (F85) and the high-half descents (F77-F84) move a multiplier by XOR bit
flips. In signed-digit (NAF) terms, which is how good multipliers are described
(F71/F72/F79), a 1-3 bit flip is usually a large, chaotic change, while simple
signed-digit changes are often many bit flips apart. The one large move that
paid off, negation (F70, F86), is a single signed-digit operation. This script
searches with moves that are small in signed-digit terms.

Moves on one odd 32-bit word m (all results odd, mod 2^32):
  add      m +- 2^k, k = 1..31. Covers every one-digit change: moving a digit
           one place, flipping its sign, inserting or deleting a digit.
  reloc    move one NAF digit s*2^p to any other position q: m - s*2^p + s*2^q
  neghi    negate the digits above k: 2*(m mod 2^k) - m, k = 1..31
  neglo    negate the digits below k: m - 2*(m mod 2^k), k = 2..31
  cmphi    complement bits k..31: m ^ (~0 << k), k = 1..31 (k = 1 is -m)
Phase 1 (single): best-improvement descent over every single-word move of
either word. Phase 2 (pair): one cheap move (add/neghi/neglo/cmphi) on m0 and
one on m1 at the same time (F85: moves that change both words were never
sampled), first improvement in batches. After a pair move, phase 1 runs again.
At the end the endpoint's high halves are polished by F80's byte-2-first
descent (byte2_search.descend) and, if that moves, the search repeats.

Scores come from `mixlab exact --list` (CLAUDE.md); Python only builds specs.
Every score is cached in results/digit_moves/<name>/scores.csv (spec,bias),
which collect_explored32.py picks up.

Usage (repository root):
  python analysis/digit_moves.py test                         # move-generator self-test
  python analysis/digit_moves.py one NAME M0 M1 [--pairs 1]   # descend from [16 M0 15 M1 15]
  python analysis/digit_moves.py batch [--n 30] [--pairs 1]   # best descended endpoints (resumable)
"""
import csv, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import byte2_search as b2  # noqa: E402

ROOT = b2.ROOT
R = ROOT / "results" / "digit_moves"
M = 0xFFFFFFFF
BATCH = 400


def arg(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def naf(m):
    """Signed digits of m (as an unsigned 32-bit value) as [(pos, sign)], non-adjacent form."""
    out, p = [], 0
    while m:
        if m & 1:
            d = 2 - (m & 3)  # +1 if m = 1 mod 4, -1 if 3 mod 4
            out.append((p, d))
            m -= d
        m >>= 1
        p += 1
    return [(p, s) for p, s in out if p < 32]


def moves(m, cheap=False):
    """{new word: move label} for one odd word."""
    out = {}

    def put(w, lab):
        w &= M
        if w & 1 and w != m and w not in out:
            out[w] = lab

    for k in range(1, 32):
        put(m + (1 << k), f"+2^{k}")
        put(m - (1 << k), f"-2^{k}")
        lo = m & ((1 << k) - 1)
        put(2 * lo - m, f"neghi{k}")
        if k >= 2:
            put(m - 2 * lo, f"neglo{k}")
        put(m ^ (M << k), f"cmphi{k}")
    if not cheap:
        for p, s in naf(m):
            for q in range(32):
                if q != p:
                    put(m - s * (1 << p) + s * (1 << q), f"reloc{p}>{q}")
    return out


def test():
    import random
    rnd = random.Random(1)
    for _ in range(2000):
        m = rnd.getrandbits(32) | 1
        d = naf(m)
        assert sum(s << p for p, s in d) & M == m, hex(m)
        assert all(b[0] - a[0] >= 2 for a, b in zip(d, d[1:])), hex(m)
        mv = moves(m)
        assert all(w & 1 for w in mv) and m not in mv
    # cmphi1 is negation; the record's m1 is the negation of F61's
    assert moves(0x2e35cb29)[0xd1ca34d7] == "cmphi1"
    assert (-0x2e35cb29) & M == 0xd1ca34d7
    m = 0xc7032ab3
    print(f"ok: naf({m:08x}) weight {len(naf(m))}, {len(moves(m))} moves ({len(moves(m, True))} cheap)")


def spec(m0, m1):
    return b2.spec(m0, m1)


def single(score, m0, m1, b, log):
    """Best-improvement descent over single-word moves. Returns (m0, m1, b)."""
    while True:
        cand = {spec(w, m1): f"m0 {lab}" for w, lab in moves(m0).items()}
        cand.update({spec(m0, w): f"m1 {lab}" for w, lab in moves(m1).items()})
        t = time.time()
        s = score(list(cand))
        best = min(s, key=s.get)
        log(f"  single: {len(cand)} moves, best {best} {s[best]:.6f} ({cand[best]}) [{time.time() - t:.0f}s]")
        if s[best] >= b:
            return m0, m1, b
        w = best.strip("[]").split()
        m0, m1, b = int(w[1], 16), int(w[3], 16), s[best]
        log(f"  -> {best} {b!r}  ({cand[best]})")


def pairs(score, m0, m1, b, log):
    """First-improvement over cheap m0 move x cheap m1 move, in batches. Returns (m0, m1, b) or None."""
    a, c = moves(m0, True), moves(m1, True)
    cand = [(spec(w0, w1), f"m0 {l0} + m1 {l1}") for w0, l0 in a.items() for w1, l1 in c.items()]
    log(f"  pairs: {len(cand)} candidates")
    t = time.time()
    for i in range(0, len(cand), BATCH):
        chunk = cand[i:i + BATCH]
        s = score([x for x, _ in chunk])
        x, lab = min(chunk, key=lambda xl: s[xl[0]])
        if s[x] < b:
            log(f"  -> {x} {s[x]!r}  ({lab}) after {i + len(chunk)} [{time.time() - t:.0f}s]")
            w = x.strip("[]").split()
            return int(w[1], 16), int(w[3], 16), s[x]
    log(f"  pairs: none better [{time.time() - t:.0f}s]")
    return None


def descend(name, m0, m1, do_pairs=True):
    d = R / name
    done = d / "result.csv"
    if done.exists():
        r = next(csv.DictReader(open(done, newline="")))
        return r["end"], float(r["bias"])
    d.mkdir(parents=True, exist_ok=True)
    score = b2.Scorer(d)
    logf = open(d / "log.txt", "a")

    def log(msg):
        print(msg, flush=True)
        logf.write(msg + "\n"); logf.flush()

    start = spec(m0, m1)
    b = score([start])[start]
    b_start = b
    log(f"{name}: start {start} {b!r}")
    while True:
        m0, m1, b = single(score, m0, m1, b, log)
        if do_pairs:
            r = pairs(score, m0, m1, b, log)
            if r:
                m0, m1, b = r
                continue
        # polish the high halves (F80); resume the move search if that moves
        p0, p1, pb, _ = b2.descend(f"../digit_moves/{name}/polish_{m0:08x}_{m1:08x}", m0, m1)
        if pb < b:
            log(f"  polish -> {spec(p0, p1)} {pb!r}")
            m0, m1, b = p0, p1, pb
            continue
        break
    end = spec(m0, m1)
    log(f"{name}: end {end} {b!r} (start {b_start!r}, {len(score.s)} scored here)")
    with open(done, "w", newline="\n") as f:
        f.write(f"start,start_bias,end,bias\n{start},{b_start!r},{end},{b!r}\n")
    return end, b


def batch():
    import endpoint_races as er
    n, do_pairs = arg("--n", 30), arg("--pairs", 1)
    seen = er.descended()
    starts = sorted(seen.values())[:n]
    rows = []
    for i, (b, s) in enumerate(starts):
        m0, m1 = er.words(s)
        name = f"{i:02d}_{m0:08x}_{m1:08x}"
        end, eb = descend(name, m0, m1, bool(do_pairs))
        rows.append((name, s, b, end, eb))
        with open(R / "batch.csv", "w", newline="\n") as f:
            f.write("name,start,start_bias,end,bias\n" + "".join(f"{a},{x},{y!r},{z},{w!r}\n" for a, x, y, z, w in rows))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "test":
        test()
    elif cmd == "one":
        descend(sys.argv[2], int(sys.argv[3], 16), int(sys.argv[4], 16), bool(arg("--pairs", 1)))
    elif cmd == "batch":
        batch()
