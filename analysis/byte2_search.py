"""F80: byte-2-first exact search of a multiplier's high half, and coordinate descent over both.

F77/F78: bits 16-23 (byte 2) of a high half carry most of its effect, and which
byte 2 is good depends on the core. So search byte 2 first, exactly:
  stage 1  score all 256 byte-2 values at 8 top bytes t0 + 0x25*i (i = 0..7, t0 =
           the current top byte), rank byte 2 by its best score;
  stage 2  for the 4 best byte-2 values, score all 256 top bytes.
About 3,000 exact specs instead of 65,536. On the five full scans this finds the
global optimum in 99 of 100 offsets (random top bytes: 79; same-cost uniform
sampling: 9).

`descend` alternates the search on m1's high half and m0's high half until
neither moves: an exact coordinate descent over the 32 high bits. The current
point is always rescored, so a step never makes the spec worse.

Scores come from `mixlab exact --list` (CLAUDE.md); Python builds specs and picks.

Usage (repository root):
  python analysis/byte2_search.py descend NAME M0 M1       # start spec [16 M0 15 M1 15]
  python analysis/byte2_search.py test [--n 6]             # F80 held-out test
  python analysis/byte2_search.py rank [--na 30] [--nb 12] [--spread 0 --deep 2000]  # F81/F82 core ranking (resumable)
  python analysis/byte2_search.py c0sweep --m1 d1ca34d7 [--top 16]  # F83: all even8 c0 words vs one m1 (resumable)
  python analysis/byte2_search.py c1sweep --m0 c7032ab3 [--top 30]  # F91: all w7:14 c1 words vs one m0 (resumable)
  python analysis/byte2_search.py restarts --cores 30 --starts 8 [--first 2ab3/34d7]  # F90: random-restart descents (resumable)
Output: results/byte2_search/NAME/ (scores.csv = every exact spec, steps.csv).
"""
import csv, os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_gen import CoreGen, fold  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
MIXLAB = Path(os.environ.get("MIXLAB", ROOT / "harness" / "target" / "racebin" / f"mixlab{EXE}"))
R = ROOT / "results" / "byte2_search"
K, T, STEP = 8, 4, 0x25


SHIFTS = (16, 15, 15)  # F92: other templates set this (byte2_search.SHIFTS = ...) before descending
M0_PIN = None  # F94: if set (0-3), m0 high-half searches keep m0 bits 16-17 equal to it


def spec(m0, m1):
    a, b, c = SHIFTS
    return f"[{a} {m0:08x} {b} {m1:08x} {c}]"


class Scorer:
    """Exact scores via mixlab, cached in DIR/scores.csv."""

    def __init__(self, d):
        self.d = d
        d.mkdir(parents=True, exist_ok=True)
        self.path = d / "scores.csv"
        self.s = {}
        if self.path.exists():
            self.s = {r["spec"]: float(r["bias"]) for r in csv.DictReader(open(self.path, newline=""))}
        else:
            self.path.write_text("spec,bias\n")

    def __call__(self, specs):
        todo = sorted({x for x in specs if x not in self.s})
        if todo:
            lst, tmp = self.d / "todo.txt", self.d / "part.csv"
            lst.write_text("\n".join(todo) + "\n")
            subprocess.run([str(MIXLAB), "exact", "--bits", "32", "--list", str(lst), "--out", str(tmp)],
                           check=True, stdout=subprocess.DEVNULL)
            new = {r["spec"]: float(r["bias"]) for r in csv.DictReader(open(tmp, newline=""))}
            with open(self.path, "a", newline="\n") as f:
                f.write("".join(f"{k},{v!r}\n" for k, v in new.items()))
            self.s.update(new)
            lst.unlink(); tmp.unlink()
        return {x: self.s[x] for x in specs}


def search_high(score, m0, m1, role):
    """Byte-2-first search of `role`'s high half with the other word fixed. Returns (m0, m1, bias)."""
    cur = m0 if role == "m0" else m1
    low, t0 = cur & 0xFFFF, cur >> 24
    word = lambda h: h << 16 | low
    mk = (lambda h: spec(word(h), m1)) if role == "m0" else (lambda h: spec(m0, word(h)))
    tops = [(t0 + STEP * i) & 255 for i in range(K)]
    # F94: M0_PIN keeps m0 bits 16-17 (the top of the 16/15/15 correlation core, m0 mod 2^18)
    bs = [b for b in range(256) if M0_PIN is None or role != "m0" or (b & 3) == M0_PIN]
    s1 = score([mk(t << 8 | b) for b in bs for t in tops])
    best_b = sorted(bs, key=lambda b: min(s1[mk(t << 8 | b)] for t in tops))[:T]
    s2 = score([mk(t << 8 | b) for b in best_b for t in range(256)] + [mk(cur >> 16)])
    h = min(s2, key=s2.get)
    w = int(h.strip("[]").split()[1 if role == "m0" else 3], 16)
    return (w, m1, s2[h]) if role == "m0" else (m0, w, s2[h])


def descend(name, m0, m1, rounds=4):
    d = R / name
    score = Scorer(d)
    b = score([spec(m0, m1)])[spec(m0, m1)]
    steps = [("start", m0, m1, b)]
    print(f"{name}: start {spec(m0, m1)} {b:.5f}", flush=True)
    # stop once a stage leaves the spec unchanged (after both roles had a stage):
    # the other role was searched at exactly this point already
    for k in range(2 * rounds):
        role = ("m1", "m0")[k % 2]
        t = time.time()
        n0, n1, nb = search_high(score, m0, m1, role)
        moved = (n0, n1) != (m0, m1)
        m0, m1, b = n0, n1, nb
        steps.append((f"r{k // 2}_{role}", m0, m1, b))
        print(f"  round {k // 2} {role}: {spec(m0, m1)} {b:.5f} [{time.time() - t:.0f}s, {len(score.s)} scored]", flush=True)
        if k >= 1 and not moved:
            break
    with open(d / "steps.csv", "w", newline="\n") as f:
        f.write("step,spec,bias\n" + "".join(f"{s},{spec(a, c)},{x!r}\n" for s, a, c, x in steps))
    return m0, m1, b, len(score.s)


def known_cores(n, skip):
    best = {}
    for r in csv.DictReader(explored32_io.open_all()):
        if (r["s0"], r["s1"], r["s2"]) != ("16", "15", "15"):
            continue
        m0, m1, b = int(r["m0"], 16), int(r["m1"], 16), float(r["bias"])
        k = (fold(m0), fold(m1))
        if k not in skip and (k not in best or b < best[k][0]):
            best[k] = (b, m0, m1)
    return sorted(best.values())[:n]


def test():
    """Held-out: for the n best known cores outside the F77/F78 anchors, descend from
    (a) the best known spec (can it improve on the races?) and (b) a rule start
    (CoreGen.high_pair, seed 80) on the same core (does it reach race level from scratch?)."""
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 6
    skip = {(fold(0x2ab3), fold(0x34d7)), (fold(0xb335), fold(0x4b97)), (fold(0x2ab3), fold(0x49a5))}
    g = CoreGen(seed=80)
    rows = []
    for kb, m0, m1 in known_cores(n, skip):
        c0, c1 = m0 & 0xFFFF, m1 & 0xFFFF
        tag = f"{c0:04x}_{c1:04x}"
        a = descend(f"{tag}_known", m0, m1)
        h0, h1 = g.high_pair(c0, c1)
        b = descend(f"{tag}_rule", h0 << 16 | c0, h1 << 16 | c1)
        rows.append((tag, kb, spec(m0, m1), a, b))
        with open(R / "test.csv", "w", newline="\n") as f:
            f.write("core,known_bias,known_spec,polish_spec,polish_bias,polish_scored,rule_spec,rule_bias,rule_scored\n")
            for t, k, ks, x, y in rows:
                f.write(f"{t},{k!r},{ks},{spec(x[0], x[1])},{x[2]!r},{x[3]},{spec(y[0], y[1])},{y[2]!r},{y[3]}\n")


def endpoint(name):
    """Final (spec, bias) of a finished descent, or None."""
    p = R / name / "steps.csv"
    if not p.exists():
        return None
    rows = list(csv.DictReader(open(p, newline="")))
    return rows[0], rows[-1]


def class_pairs():
    """F76's class pairs (c0, c1, median over 4 high pairs), best median first."""
    z = r"C:\Program Files\zstd-v1.6.0-win64\zstd.exe" if os.name == "nt" else "zstd"
    out = subprocess.run([z, "-q", "-dc", str(ROOT / "results" / "core_class_exhaust" / "pairs.csv.zst")],
                         check=True, capture_output=True, text=True).stdout
    return [(int(r["c0"], 16), int(r["c1"], 16), float(r["median"])) for r in csv.DictReader(out.splitlines())]


def rank_cores():
    """F81: the exact best mixer of many cores.
    known: the --na best known folded cores outside the F77/F78 anchors, descended
           from their best known spec (did the races leave anything?).
    class: the --nb best F76 class pairs by median with no known 16/15/15 spec
           below 0.115, descended from a generated start (CoreGen seed 81).
    Resumable: a core whose descent dir has steps.csv is not rerun.
    Writes rank.csv (ref = best known bias for known, F76 median for class)."""
    na = int(sys.argv[sys.argv.index("--na") + 1]) if "--na" in sys.argv else 30
    nb = int(sys.argv[sys.argv.index("--nb") + 1]) if "--nb" in sys.argv else 12
    anchors = {(fold(0x2ab3), fold(0x34d7)), (fold(0xb335), fold(0x4b97)), (fold(0x2ab3), fold(0x49a5))}
    # F82: --spread M adds M cores spaced evenly over known ranks na+1 .. --deep
    spread, deep = (int(sys.argv[sys.argv.index(o) + 1]) if o in sys.argv else d
                    for o, d in (("--spread", 0), ("--deep", 2000)))
    kc = known_cores(max(na, deep), anchors)
    pick = kc[:na] + [kc[na + i * (len(kc) - na) // spread] for i in range(spread)]
    jobs = [("known", f"{m0 & 0xFFFF:04x}_{m1 & 0xFFFF:04x}_known", m0, m1, kb) for kb, m0, m1 in pick]
    seen = {(fold(m0), fold(m1)) for _, m0, m1 in known_cores(10 ** 9, set()) if _ < 0.115}
    g = CoreGen(seed=81)
    for c0, c1, med in class_pairs():
        if sum(j[0] == "class" for j in jobs) >= nb:
            break
        if (fold(c0), fold(c1)) in seen or (fold(c0), fold(c1)) in anchors:
            continue
        h0, h1 = g.high_pair(c0, c1)
        jobs.append(("class", f"{c0:04x}_{c1:04x}_rule", h0 << 16 | c0, h1 << 16 | c1, med))
    print(f"{len(jobs)} cores: {sum(j[0] == 'known' for j in jobs)} known, {sum(j[0] == 'class' for j in jobs)} class", flush=True)
    for src, name, m0, m1, ref in jobs:
        if endpoint(name) is None:
            descend(name, m0, m1)
        write_rank(jobs)


def write_rank(jobs):
    rows = []
    for src, name, m0, m1, ref in jobs:
        e = endpoint(name)
        if e:
            rows.append((float(e[1]["bias"]), src, name, ref, e[0]["spec"], float(e[0]["bias"]), e[1]["spec"]))
    rows.sort()
    with open(R / "rank.csv", "w", newline="\n") as f:
        f.write("rank,source,core,ref,start_spec,start_bias,end_spec,end_bias\n")
        for i, (b, src, name, ref, ss, sb, es) in enumerate(rows):
            f.write(f"{i},{src},{name[:9]},{ref!r},{ss},{sb!r},{es},{b!r}\n")


def c0_sweep():
    """F83: every even8 c0 word (both signs, 256) against one fixed full m1 word.
    prepass  m0 = t<<24 | b<<16 | c0 for all 256 byte-2 values b and the 4 top bytes
             t = 0xc7 + 0x25*i (stage 1 of search_high at K=4, start at the record's top byte),
             m1 fixed; a c0's prepass score is its best (1,024 exact specs per c0).
    descend  the --top best c0 words by prepass, F80's full descent from the prepass-best spec.
    Resumable (cached exact scores; finished descents are not rerun).
    Writes results/byte2_search/c0sweep_<m1>/ (prepass/scores.csv, sweep.csv)."""
    from core_gen import shape_words
    m1 = int(sys.argv[sys.argv.index("--m1") + 1], 16)
    top = int(sys.argv[sys.argv.index("--top") + 1]) if "--top" in sys.argv else 16
    base = R / f"c0sweep_{m1:08x}"
    score = Scorer(base / "prepass")
    tops = [(0xC7 + STEP * i) & 255 for i in range(4)]
    words = shape_words("even8")
    best = {}
    for i in range(0, len(words), 16):
        t = time.time()
        chunk = words[i:i + 16]
        s = score([spec(t8 << 24 | b << 16 | c, m1) for c in chunk for b in range(256) for t8 in tops])
        for c in chunk:
            k = min((x for x in s if int(x.split()[1], 16) & 0xFFFF == c), key=s.get)
            best[c] = (s[k], k)
        print(f"prepass {i + len(chunk)}/{len(words)} [{time.time() - t:.0f}s]", flush=True)
    order = sorted(words, key=lambda c: best[c][0])
    rows = []
    for r, c in enumerate(order):
        e = None
        if r < top:
            m0 = int(best[c][1].split()[1], 16)
            name = f"c0sweep_{m1:08x}/{c:04x}"
            e = endpoint(name)
            if e is None:
                descend(name, m0, m1)
                e = endpoint(name)
        rows.append((r, c, best[c], e))
        with open(base / "sweep.csv", "w", newline="\n") as f:
            f.write("prepass_rank,c0,fold_c0,prepass_spec,prepass_bias,end_spec,end_bias\n")
            for rr, cc, (pb, ps), ee in rows:
                f.write(f"{rr},{cc:04x},{fold(cc):04x},{ps},{pb!r},"
                        f"{ee[1]['spec'] if ee else ''},{ee[1]['bias'] if ee else ''}\n")


def c1_sweep():
    """F91: F83's sweep with the roles swapped. c1 matters three times as much as c0 (F82)
    but had never been swept. Every w7:14 c1 word (both signs, 1,920) against one fixed
    full m0 word.
    prepass  m1 = t<<24 | b<<16 | c1 for all 256 byte-2 values b and the 4 top bytes
             t = 0xd1 + 0x25*i (the record m1's top byte), m0 fixed; a c1's prepass score
             is its best (1,024 exact specs per c1). Words with c1 = 7 or 9 mod 16 (two
             lowest NAF digits 3 apart, F82's lead) go first.
    descend  the --top best c1 words by prepass, F80's full descent (8 rounds) from the
             prepass-best spec.
    Resumable. Writes results/byte2_search/c1sweep_<m0>/ (prepass/scores.csv, sweep.csv)."""
    from core_gen import shape_words
    m0 = int(sys.argv[sys.argv.index("--m0") + 1], 16)
    top = int(sys.argv[sys.argv.index("--top") + 1]) if "--top" in sys.argv else 30
    base = R / f"c1sweep_{m0:08x}"
    score = Scorer(base / "prepass")
    tops = [(0xD1 + STEP * i) & 255 for i in range(4)]
    words = sorted(shape_words("w7:14"), key=lambda c: (c % 16 not in (7, 9), c))
    best = {}
    for i in range(0, len(words), 16):
        t = time.time()
        chunk = words[i:i + 16]
        s = score([spec(m0, t8 << 24 | b << 16 | c) for c in chunk for b in range(256) for t8 in tops])
        for c in chunk:
            k = min((x for x in s if int(x.split()[3], 16) & 0xFFFF == c), key=s.get)
            best[c] = (s[k], k)
        print(f"prepass {i + len(chunk)}/{len(words)} best so far "
              f"{min(v[0] for v in best.values()):.5f} [{time.time() - t:.0f}s]", flush=True)
    order = sorted(words, key=lambda c: best[c][0])
    rows = []
    for r, c in enumerate(order):
        e = None
        if r < top:
            m1 = int(best[c][1].split()[3], 16)
            name = f"c1sweep_{m0:08x}/{c:04x}"
            e = endpoint(name)
            if e is None:
                descend(name, m0, m1, rounds=8)
                e = endpoint(name)
        rows.append((r, c, best[c], e))
        with open(base / "sweep.csv", "w", newline="\n") as f:
            f.write("prepass_rank,c1,fold_c1,prepass_spec,prepass_bias,end_spec,end_bias\n")
            for rr, cc, (pb, ps), ee in rows:
                f.write(f"{rr},{cc:04x},{fold(cc):04x},{ps},{pb!r},"
                        f"{ee[1]['spec'] if ee else ''},{ee[1]['bias'] if ee else ''}\n")


def restarts():
    """F90 (from F89: one high-half descent reaches a 16-bit core's best only ~60% of the
    time, 8 restarts 95-99%): for the --cores best known folded 16/15/15 cores (anchors
    included; best spec per core over explored32), run --starts descents from uniform
    random high halves (seed 90 + core index), up to 8 rounds. --first puts one core first.
    Resumable. Writes results/byte2_search/restarts/restarts.csv (one row per descent)."""
    import random
    arg = lambda o, d: sys.argv[sys.argv.index(o) + 1] if o in sys.argv else d
    nc, ns = int(arg("--cores", 30)), int(arg("--starts", 8))
    cores = known_cores(nc, set())
    if "--first" in sys.argv:
        a, b = (int(x, 16) for x in arg("--first", "").split("/"))
        k = [i for i, (_, m0, m1) in enumerate(cores) if (fold(m0), fold(m1)) == (fold(a), fold(b))]
        cores.insert(0, cores.pop(k[0]))
    rows = []
    for ci, (kb, m0, m1) in enumerate(cores):
        c0, c1 = m0 & 0xFFFF, m1 & 0xFFFF
        rng = random.Random(90 + (fold(c0) << 16 | fold(c1)))
        for i in range(ns):
            h0, h1 = rng.getrandbits(16), rng.getrandbits(16)
            name = f"restarts/{c0:04x}_{c1:04x}/r{i}"
            if endpoint(name) is None:
                descend(name, h0 << 16 | c0, h1 << 16 | c1, rounds=8)
            st, en = endpoint(name)
            rows.append((ci, f"{c0:04x}_{c1:04x}", kb, spec(m0, m1), i, st, en, len(Scorer(R / name).s)))
            with open(R / "restarts" / "restarts.csv", "w", newline="\n") as f:
                f.write("core_rank,core,known_bias,known_spec,start,start_spec,start_bias,end_spec,end_bias,scored\n")
                for r in rows:
                    f.write(f"{r[0]},{r[1]},{r[2]!r},{r[3]},{r[4]},{r[5]['spec']},{r[5]['bias']},"
                            f"{r[6]['spec']},{r[6]['bias']},{r[7]}\n")


if __name__ == "__main__":
    if sys.argv[1] == "descend":
        descend(sys.argv[2], int(sys.argv[3], 16), int(sys.argv[4], 16))
    elif sys.argv[1] == "rank":
        rank_cores()
    elif sys.argv[1] == "c0sweep":
        c0_sweep()
    elif sys.argv[1] == "c1sweep":
        c1_sweep()
    elif sys.argv[1] == "restarts":
        restarts()
    else:
        test()
