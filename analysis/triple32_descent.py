"""Exact-scored descent searches for three-round, 32-bit mixers.

Every move is judged by mixlab's exact bias over all 2^32 inputs; no sampling.
Modes:
  restarts   random odd multipliers on a fixed schedule, each descended
  ils        iterated local search: kick the incumbent with K random bit flips,
             descend, keep the result if it is no worse
  radius2    score every configuration one or two steps away, then descend
             the best few
  schedules  score shift schedules with transplanted multipliers, then descend
             the best ones
  windows    score every setting of each W-bit window of each multiplier,
             then descend the best few
  probe      one descent from START with the chosen move set
  high       F80's byte-2-first high-half search per multiplier, alternated
             with bit-flip descent, from START and its sign variants (F70)
  highscan   all 65,536 high halves of one multiplier of START (F77/F78)

A step flips one of bits 1-31 of a multiplier or moves one shift by one
(`--moves xor`, the default). `--moves arith` also allows m +- 2^k for
k = 1..31, which changes a run of bits when the carry propagates.
ILS kicks (`--kick`): `bits` (random bit flips), `arith` (random m +- 2^k),
`window` (randomise a contiguous 4-8 bit window of a multiplier), `shift`
(move one or two shifts by 1 or 2), or `mixed` (one of those at random);
`sign` negates m0, m2 or both, then flips 0-2 random bits (F86), and
`signmixed` picks `sign` or `bits` at random.
Descent scores shuffled neighbours in chunks and moves to the best improving
neighbour of the first chunk that has one; it stops when all neighbours are
no better. All exact scores go to RUN/exact.csv (resumable) and every
descent to RUN/descents.csv.
"""

import argparse
import csv
import random
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from triple32_memetic import DATA, MULTIPLIERS, SHIFTS, fmt, neighbors, parse, replace  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / "harness" / "target-triple32" / "release" / "mixlab"
RECORD = "[17 88bb3153 13 238e8679 17 7da6b66b 17]"


class Scorer:
    def __init__(self, run):
        self.run = run
        self.path = run / "exact.csv"
        self.cache = {}
        for path in DATA.rglob("*.csv"):
            if path == self.path:
                continue
            with path.open() as stream:
                reader = csv.DictReader(stream)
                if not reader.fieldnames or "spec" not in reader.fieldnames or "bias" not in reader.fieldnames:
                    continue
                if path.name in ("schedules.csv", "schedules_polished.csv") or "screen" in path.name:
                    continue
                for row in reader:
                    try:
                        self.cache[parse(row["spec"])] = float(row["bias"])
                    except (ValueError, KeyError, TypeError):
                        pass
        self.prior = len(self.cache)
        if self.path.exists():
            with self.path.open() as stream:
                for row in csv.DictReader(stream):
                    self.cache[parse(row["spec"])] = float(row["bias"])
        self.new = len(self.cache) - self.prior
        # One long-running exact worker keeps CUDA initialised between batches.
        self.worker = subprocess.Popen(
            [str(BINARY), "exact", "--gpu", "--bits", "32", "--stream"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
        )
        if self.worker.stdout.readline().strip() != "spec,bias,max_abs":
            raise RuntimeError("mixlab exact --stream did not start")

    def close(self):
        self.worker.stdin.close()
        self.worker.wait()

    def __call__(self, candidates):
        todo = [c for c in dict.fromkeys(candidates) if c not in self.cache]
        if todo:
            rows = []
            # Small slices so neither pipe fills while the other side waits.
            for i in range(0, len(todo), 64):
                part = todo[i:i + 64]
                self.worker.stdin.write("".join(fmt(c) + "\n" for c in part))
                self.worker.stdin.flush()
                for _ in part:
                    line = self.worker.stdout.readline()
                    if not line:
                        raise RuntimeError("mixlab exact --stream worker stopped")
                    spec, bias, max_abs = line.strip().rsplit(",", 2)
                    rows.append({"spec": spec, "bias": bias, "max_abs": max_abs})
            fresh = not self.path.exists()
            with self.path.open("a", newline="") as stream:
                w = csv.writer(stream)
                if fresh:
                    w.writerow(("spec", "bias", "max_abs"))
                for row in rows:
                    c = parse(row["spec"])
                    self.cache[c] = float(row["bias"])
                    w.writerow((fmt(c), row["bias"], row["max_abs"]))
            self.new += len(rows)
            if any(c not in self.cache for c in todo):
                raise RuntimeError("exact output differs from requested candidates")
        return {c: self.cache[c] for c in candidates}


def arith_neighbors(c):
    """m +- 2^k for k = 1..31, skipping results a single bit flip reaches."""
    for i in MULTIPLIERS:
        for k in range(1, 32):
            for v in ((c[i] + (1 << k)) & 0xFFFFFFFF, (c[i] - (1 << k)) & 0xFFFFFFFF):
                if v and bin(v ^ c[i]).count("1") > 1:
                    yield replace(c, i, v)


def moveset(c, moves):
    hood = list(neighbors(c))
    if moves == "arith":
        hood += [n for n in dict.fromkeys(arith_neighbors(c)) if n not in set(hood)]
    return hood


def descend(score, start, rng, chunk=34, mults_only=False, moves="xor"):
    current = start
    best = score([start])[start]
    steps = 0
    while True:
        hood = [n for n in moveset(current, moves)
                if not (mults_only and n[0::2] != current[0::2])]
        rng.shuffle(hood)
        moved = False
        for i in range(0, len(hood), chunk):
            scores = score(hood[i:i + chunk])
            cand = min(scores, key=scores.get)
            if scores[cand] < best:
                current, best, moved = cand, scores[cand], True
                steps += 1
                break
        if not moved:
            return current, best, steps


class Log:
    def __init__(self, run):
        self.path = run / "descents.csv"
        fresh = not self.path.exists()
        self.stream = self.path.open("a", newline="")
        self.w = csv.writer(self.stream)
        if fresh:
            self.w.writerow(("mode", "label", "start", "start_bias", "end", "end_bias", "steps"))

    def __call__(self, mode, label, start, sb, end, eb, steps):
        self.w.writerow((mode, label, fmt(start), sb, fmt(end), eb, steps))
        self.stream.flush()
        print(f"{mode} {label}: {fmt(start)} {sb:.6f} -> {fmt(end)} {eb:.8f} ({steps} steps)", flush=True)


def done_labels(log, mode):
    with log.path.open() as stream:
        return {r["label"] for r in csv.DictReader(stream) if r["mode"] == mode}


def restarts(args, score, log):
    shifts = [int(s) for s in args.schedule.split("/")]
    done = done_labels(log, "restarts")
    for k in range(args.count):
        label = f"{args.schedule}#{args.seed}.{k}"
        rng = random.Random(f"{args.seed}:{k}")
        # Best of a small random pool as the start.
        pool = [tuple(v for pair in zip(shifts, [rng.getrandbits(32) | 1 for _ in range(3)] + [None])
                      for v in pair if v is not None) for _ in range(args.pool)]
        if label in done:
            continue
        s = score(pool)
        start = min(s, key=s.get)
        end, eb, steps = descend(score, start, rng, mults_only=args.fix_shifts)
        log("restarts", label, start, s[start], end, eb, steps)


def kick(c, kind, k, rng):
    if kind == "sign":
        # F86: negate m0, m2 or both (negating m1 costs 10-15%), then k bit flips
        c = negate(c, rng.choice((1, 4, 5)))
        kind = "bits"
    for _ in range(k):
        if kind == "shift":
            while True:
                i = rng.choice(SHIFTS)
                v = c[i] + rng.choice((-2, -1, 1, 2))
                if 1 <= v <= 31:
                    c = replace(c, i, v)
                    break
            continue
        i = rng.choice(MULTIPLIERS)
        if kind == "bits":
            v = c[i] ^ (1 << rng.randrange(1, 32))
        elif kind == "arith":
            v = (c[i] + rng.choice((-1, 1)) * (1 << rng.randrange(1, 32))) & 0xFFFFFFFF
        elif kind == "window":
            w = rng.randrange(4, 9)
            lo = rng.randrange(1, 33 - w)
            m = ((1 << w) - 1) << lo
            v = (c[i] & ~m) | (rng.getrandbits(32) & m)
        else:
            raise ValueError(kind)
        if v:
            c = replace(c, i, v | 1)
    return c


def probe(args, score, log):
    start = parse(args.start)
    sb = score([start])[start]
    end, eb, steps = descend(score, start, random.Random(args.seed), moves=args.moves)
    log("probe", f"{args.moves}#{args.seed}", start, sb, end, eb, steps)


def ils(args, score, log):
    # Resumable: the path depends only on the seed and on exact scores, so a
    # rerun replays logged iterations from the cache without logging them again.
    done = done_labels(log, "ils")
    rng = random.Random(args.seed)
    inc = parse(args.start)
    inc_b = score([inc])[inc]
    for it in range(args.iters):
        kind = rng.choice(["bits", "arith", "window", "shift"]) if args.kick == "mixed" else args.kick
        if args.kick == "signmixed":
            kind = rng.choice(["sign", "bits"])
        if kind == "sign":
            k = rng.choice((0, 1, 2))
        elif kind == "window":
            k = rng.choice((1, 2))
        elif kind == "shift":
            k = rng.choice((1, 2))
        else:
            k = rng.choice(range(args.kick_min, args.kick_max + 1))
        kicked = kick(inc, kind, k, rng)
        kb = score([kicked])[kicked]
        end, eb, steps = descend(score, kicked, rng, mults_only=args.fix_shifts, moves=args.moves)
        label = f"{args.seed}.{it}.k{k}" if args.kick == "bits" else f"{args.seed}.{it}.{kind}{k}"
        if label not in done:
            log("ils", label, kicked, kb, end, eb, steps)
        if eb <= inc_b:
            inc, inc_b = end, eb
            print(f"  incumbent {fmt(inc)} {inc_b:.10f}", flush=True)


def radius2(args, score, log):
    """Score every configuration one or two steps from START exactly, then
    descend from the best few."""
    center = parse(args.start)
    one = set(neighbors(center))
    two = {n2 for n in one for n2 in neighbors(n)} - one - {center}
    hood = [center] + sorted(one) + sorted(two)
    print(f"radius two: {len(one)} one-step, {len(two)} two-step", flush=True)
    s = score(hood)
    with (score.run / "neighborhood.csv").open("w", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(("spec", "distance", "bias"))
        for c in sorted(hood, key=s.get):
            w.writerow((fmt(c), 0 if c == center else 1 if c in one else 2, s[c]))
    rng = random.Random(args.seed)
    done = done_labels(log, "radius2")
    for i, c in enumerate(sorted(hood, key=s.get)[:args.top]):
        label = f"{fmt(center)}#{i}"
        if label in done:
            continue
        end, eb, steps = descend(score, c, rng)
        log("radius2", label, c, s[c], end, eb, steps)


def windows(args, score, log):
    """Score every setting of each W-bit window (bits lo..lo+W-1, lo >= 1) of
    each multiplier of START exactly, then descend from the best few."""
    center = parse(args.start)
    w = args.width
    hood = {center: (None, None)}
    for i in MULTIPLIERS:
        for lo in range(1, 33 - w):
            m = ((1 << w) - 1) << lo
            for v in range(1 << w):
                c = replace(center, i, (center[i] & ~m) | (v << lo))
                hood.setdefault(c, (i, lo))
    print(f"windows of {w} bits: {len(hood)} specs", flush=True)
    s = score(list(hood))
    ranked = sorted(hood, key=s.get)
    with (score.run / f"windows{w}.csv").open("w", newline="") as stream:
        out = csv.writer(stream)
        out.writerow(("spec", "multiplier", "lo", "bias"))
        for c in ranked:
            i, lo = hood[c]
            out.writerow((fmt(c), "" if i is None else MULTIPLIERS.index(i), "" if lo is None else lo, s[c]))
    rng = random.Random(args.seed)
    done = done_labels(log, "windows")
    for k, c in enumerate([c for c in ranked if c != center][:args.top]):
        label = f"w{w}#{k}"
        if label in done:
            continue
        end, eb, steps = descend(score, c, rng, moves=args.moves)
        log("windows", label, c, s[c], end, eb, steps)


K_TOPS, T_BYTE2, STEP = 8, 4, 0x25


def search_high(score, c, i):
    """F80's byte-2-first search of multiplier i's high half (bits 16-31), the
    rest of c fixed: all 256 byte-2 values at 8 top bytes t0 + 0x25*k, then all
    256 top bytes for the 4 best byte-2 values. About 3,000 exact specs."""
    low, t0 = c[i] & 0xFFFF, c[i] >> 24
    mk = lambda h: replace(c, i, h << 16 | low)
    tops = [(t0 + STEP * k) & 255 for k in range(K_TOPS)]
    s1 = score([mk(t << 8 | b) for b in range(256) for t in tops])
    best_b = sorted(range(256), key=lambda b: min(s1[mk(t << 8 | b)] for t in tops))[:T_BYTE2]
    s2 = score([mk(t << 8 | b) for b in best_b for t in range(256)] + [c])
    end = min(s2, key=s2.get)
    return end, s2[end]


def high_descent(score, start, rng, log_steps):
    """Alternate a bit-flip/shift descent with byte-2-first searches of each
    multiplier's high half until a full pass moves nothing."""
    cur = start
    b = score([cur])[cur]
    log_steps("start", cur, b)
    while True:
        moved = False
        nxt, nb, steps = descend(score, cur, rng)
        if nb < b:
            cur, b, moved = nxt, nb, True
        log_steps(f"flips({steps})", cur, b)
        for i in reversed(MULTIPLIERS):
            nxt, nb = search_high(score, cur, i)
            if nb < b:
                cur, b, moved = nxt, nb, True
            log_steps(f"high m{MULTIPLIERS.index(i)}", cur, b)
        if not moved:
            return cur, b


def negate(c, mask):
    for k, i in enumerate(MULTIPLIERS):
        if mask >> k & 1:
            c = replace(c, i, -c[i] & 0xFFFFFFFF)
    return c


def high(args, score, log):
    """High-half descent from START and from its sign variants (negating any
    subset of the multipliers, the F70 escape) within --within of START."""
    center = parse(args.start)
    variants = {mask: negate(center, mask) for mask in range(8)}
    s = score(list(variants.values()))
    b0 = s[center]
    jobs = [(m, c) for m, c in variants.items() if m == 0 or s[c] <= b0 * (1 + args.within)]
    print(f"{fmt(center)} {b0:.8f}: sign variants " +
          " ".join(f"{m}:{s[c] / b0 - 1:+.3%}" for m, c in variants.items() if m) +
          f"; descending masks {[m for m, _ in jobs]}", flush=True)
    done = done_labels(log, "high")
    rng = random.Random(args.seed)
    for mask, c in jobs:
        label = f"{fmt(center)}^neg{mask}"
        if label in done:
            continue
        t = time.time()
        steps_path = score.run / "high_steps.csv"
        fresh = not steps_path.exists()
        with steps_path.open("a", newline="") as stream:
            w = csv.writer(stream)
            if fresh:
                w.writerow(("label", "step", "spec", "bias"))

            def log_steps(step, cand, bias):
                w.writerow((label, step, fmt(cand), bias))
                stream.flush()
                print(f"  {label} {step}: {fmt(cand)} {bias:.8f} [{time.time() - t:.0f}s]", flush=True)

            end, eb = high_descent(score, c, rng, log_steps)
        log("high", label, c, s[c], end, eb, 0)


def highscan(args, score, log):
    """Every 16-bit high half of one multiplier of START (65,536 exact specs),
    the rest fixed: the F77/F78 check, and ground truth for search_high."""
    center = parse(args.start)
    i = MULTIPLIERS[args.index]
    hood = [replace(center, i, h << 16 | (center[i] & 0xFFFF)) for h in range(1 << 16)]
    s = score(hood)
    ranked = sorted(hood, key=s.get)
    with (score.run / f"highscan_m{args.index}.csv").open("w", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(("rank", "spec", "bias"))
        for r, c in enumerate(ranked):
            w.writerow((r, fmt(c), s[c]))
    heur, hb = search_high(score, center, i)
    rank = ranked.index(heur)
    print(f"m{args.index}: centre rank {ranked.index(center)} ({s[center]:.8f}); best {fmt(ranked[0])} "
          f"{s[ranked[0]]:.8f}; byte-2-first search ends at rank {rank} ({hb:.8f})", flush=True)


def schedules(args, score, log):
    lo, hi = (int(x) for x in args.range.split(".."))
    donors = [parse(s) for s in args.donors]
    grid = []
    for a in range(lo, hi + 1):
        for b in range(lo, hi + 1):
            for c in range(lo, hi + 1):
                for d in range(lo, hi + 1):
                    for m in donors:
                        grid.append((a, m[1], b, m[3], c, m[5], d))
    print(f"schedule grid: {len(grid)} specs", flush=True)
    s = score(grid)
    best = {}
    for cand, b in s.items():
        key = cand[0::2]
        if key not in best or b < s[best[key]]:
            best[key] = cand
    ranked = sorted(best.values(), key=s.get)
    with (score.run / "schedule_grid.csv").open("w", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(("schedule", "spec", "bias"))
        for c in ranked:
            w.writerow(("/".join(map(str, c[0::2])), fmt(c), s[c]))
    done = done_labels(log, "schedules")
    rng = random.Random(args.seed)
    for c in ranked[:args.top]:
        label = "/".join(map(str, c[0::2]))
        if label in done:
            continue
        end, eb, steps = descend(score, c, rng, mults_only=True)
        log("schedules", label, c, s[c], end, eb, steps)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run", type=Path)
    sub = p.add_subparsers(dest="mode", required=True)
    r = sub.add_parser("restarts")
    r.add_argument("--schedule", default="17/11/15/14")
    r.add_argument("--count", type=int, default=20)
    r.add_argument("--pool", type=int, default=32)
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--fix-shifts", action="store_true")
    i = sub.add_parser("ils")
    i.add_argument("--start", default=RECORD)
    i.add_argument("--iters", type=int, default=50)
    i.add_argument("--kick-min", type=int, default=3)
    i.add_argument("--kick-max", type=int, default=6)
    i.add_argument("--seed", type=int, default=1)
    i.add_argument("--fix-shifts", action="store_true")
    i.add_argument("--kick", choices=["bits", "arith", "window", "shift", "mixed", "sign", "signmixed"], default="bits")
    i.add_argument("--moves", choices=["xor", "arith"], default="xor")
    pr = sub.add_parser("probe")
    pr.add_argument("--start", default=RECORD)
    pr.add_argument("--moves", choices=["xor", "arith"], default="arith")
    pr.add_argument("--seed", type=int, default=1)
    q = sub.add_parser("radius2")
    q.add_argument("--start", default=RECORD)
    q.add_argument("--top", type=int, default=5)
    q.add_argument("--seed", type=int, default=1)
    wn = sub.add_parser("windows")
    wn.add_argument("--start", default=RECORD)
    wn.add_argument("--width", type=int, default=8)
    wn.add_argument("--top", type=int, default=10)
    wn.add_argument("--moves", choices=["xor", "arith"], default="xor")
    wn.add_argument("--seed", type=int, default=1)
    s = sub.add_parser("schedules")
    s.add_argument("--range", default="13..19")
    s.add_argument("--donors", nargs="+", default=[RECORD])
    s.add_argument("--top", type=int, default=20)
    s.add_argument("--seed", type=int, default=1)
    hi = sub.add_parser("high")
    hi.add_argument("--start", default=RECORD)
    hi.add_argument("--within", type=float, default=0.02)
    hi.add_argument("--seed", type=int, default=1)
    hs = sub.add_parser("highscan")
    hs.add_argument("--start", default=RECORD)
    hs.add_argument("--index", type=int, choices=[0, 1, 2], required=True)
    args = p.parse_args()
    args.run.mkdir(parents=True, exist_ok=True)
    # One writer per run directory: two concurrent copies interleave exact.csv.
    lock = args.run / "LOCK"
    try:
        lock.open("x").close()
    except FileExistsError:
        sys.exit(f"{lock} exists: another copy is running here (delete it if not)")
    try:
        run(args)
    finally:
        lock.unlink()


def run(args):
    score = Scorer(args.run)
    print(f"cache: {score.prior} prior exact scores, {score.new} from this run", flush=True)
    log = Log(args.run)
    try:
        {"restarts": restarts, "ils": ils, "radius2": radius2, "schedules": schedules, "windows": windows, "probe": probe,
         "high": high, "highscan": highscan}[args.mode](args, score, log)
    finally:
        score.close()
    print(f"done; {score.new} exact scores in this run", flush=True)


if __name__ == "__main__":
    main()
