"""Search for new 16/15/15 basins (F61): F43's unseen-core sweep, plus pinned races.

F43 raced 1,005 unseen cores, but 968 races changed the low-16-bit core and
winners drifted back to the known 2aab/35xx basin. Here every start is raced
twice, with the same race seed:
  free    mixlab race --fix-shifts                     (F43's arm)
  pinned  mixlab race --fix-shifts --fix-low-bits 12   (the start's low 12
          bits of both multipliers never change (pin16: all 16, so the core
          never leaves its map region), so the race has to find the
          best mixer *for that core* instead of leaving it)
Each winner's novelty is its distance from the known good cores: the smallest
popcount(f0 ^ k0) + popcount(f1 ^ k1) over the sign-folded low-16 cores (F12)
of every 16/15/15 mixer below 0.115 in explored32.csv, taken before this run.

Stages 1-3 are native_cores.py with --template 16/15/15 --dir DIR (gen,
screen1, stage2, exact); this script adds the races and the summary.
Python only builds specs, runs mixlab and reads its output (CLAUDE.md).

Usage (repository root):
  python analysis/basin_search.py novelty-ref   # freeze the known-core set
  python analysis/basin_search.py races   [--workers 3] [--top 300] [--arms free,pinned,pin16] [--seed 1]
      seed 1 races are named <arm>_r<k>, other seeds <arm>_s<seed>_r<k>;
      --only K1,K2,... races just those start indices (k in winners.csv)
  python analysis/basin_search.py summary
State: results/<--dir>/, default basins_2026_11_30 (resumable: a race with a 'best' line is skipped).
"""
import csv, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
MIXLAB = Path(os.environ.get("MIXLAB", ROOT / "harness" / "target" / "racebin" / f"mixlab{EXE}"))
M16 = 0xFFFF
ARMS = {"free": [], "pinned": ["--fix-low-bits", "12"], "pin16": ["--fix-low-bits", "16"]}


def opt(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


D = ROOT / "results" / opt("--dir", "basins_2026_11_30")


def fold(c):
    return min(c & M16, (-c) & M16)


def cores(spec):
    p = spec.strip("[]").split()
    return fold(int(p[1], 16)), fold(int(p[3], 16))


def novelty_ref():
    known = set()
    with explored32_io.open_all() as f:
        for r in csv.DictReader(f):
            if (r["s0"], r["s1"], r["s2"]) == ("16", "15", "15") and float(r["bias"]) < 0.115:
                known.add(cores(r["spec"]))
    with open(D / "known_cores.csv", "w", newline="\n") as f:
        f.write("c0,c1\n" + "".join(f"{a:04x},{b:04x}\n" for a, b in sorted(known)))
    print(f"{len(known)} known good core pairs -> {D / 'known_cores.csv'}")


def load_known():
    with open(D / "known_cores.csv", newline="") as f:
        return [(int(r["c0"], 16), int(r["c1"], 16)) for r in csv.DictReader(f)]


def distance(spec, known):
    a, b = cores(spec)
    return min(bin(a ^ k0).count("1") + bin(b ^ k1).count("1") for k0, k1 in known)


def starts(top):
    with open(D / "exact.csv", newline="") as f:
        rows = [(float(r["bias"]), r["spec"]) for r in csv.DictReader(f)]
    # exact.csv also holds 5 transplant controls (known cores): race them as controls.
    return sorted(rows)[:top]


def race(job):
    name, spec, seed, arm = job
    log = D / "races" / f"{name}.log"
    if log.exists() and any(l.startswith("best ") for l in log.read_text().splitlines()):
        return
    t = time.time()
    with open(log, "w") as f:
        subprocess.run([str(MIXLAB), "race", "--bits", "32", "--start", spec, "--iters", "25",
                        "--patience", "6", "--neighbors", "96", "--seed", str(seed), "--fix-shifts",
                        *ARMS[arm], "--out", str(D / "races" / f"{name}.csv")],
                       stdout=f, stderr=subprocess.STDOUT, check=False)
    best = next((l for l in log.read_text().splitlines() if l.startswith("best ")), "no best line")
    with open(D / "races" / "queue.log", "a") as f:
        f.write(f"{time.strftime('%F %T')} {name} start {spec} -> {best} [{time.time() - t:.0f}s]\n")


def races():
    top, workers = int(opt("--top", 300)), int(opt("--workers", 3))
    (D / "races").mkdir(exist_ok=True)
    arms, seed = opt("--arms", "free,pinned").split(","), int(opt("--seed", 1))
    tag = "" if seed == 1 else f"_s{seed}"
    jobs = []
    only = {int(x) for x in opt("--only", "").split(",") if x}
    for k, (bias, spec) in enumerate(starts(top)):
        if only and k not in only:
            continue
        for arm in arms:
            jobs.append((f"{arm}{tag}_r{k:03d}", spec, seed, arm))
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(race, jobs))


def summary():
    known = load_known()
    st = {spec: bias for bias, spec in starts(10 ** 9)}
    rows = []
    for log in sorted((D / "races").glob("*.log")):
        txt = log.read_text().splitlines()
        b = next((l for l in txt if l.startswith("best ")), None)
        m = b and re.match(r"best (\[[^]]*\])\s+score (\S+)", b)
        if not m:
            continue
        arm, k = log.stem.split("_r")  # arm is e.g. "free" or "free_s2"
        start = next(l for l in open(D / "races" / "queue.log") if f" {log.stem} start " in l).split(" start ")[1].split(" ->")[0]
        rows.append(dict(arm=arm, k=int(k), start=start, start_bias=st.get(start, ""),
                         start_dist=distance(start, known), winner=m.group(1), bias=float(m.group(2)),
                         dist=distance(m.group(1), known),
                         core_moved=int(cores(start) != cores(m.group(1)))))
    with open(D / "winners.csv", "w", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    for arm in sorted({x["arm"] for x in rows}):
        r = sorted((x for x in rows if x["arm"] == arm), key=lambda x: x["bias"])
        if not r:
            continue
        q = lambda p: r[min(len(r) - 1, int(p * len(r)))]["bias"]
        print(f"\n{arm}: {len(r)} races, core moved {sum(x['core_moved'] for x in r)}, "
              f"winners at distance <= 3 from a known core: {sum(x['dist'] <= 3 for x in r)}")
        print("  quantiles 1/5/10/25/50%: " + " ".join(f"{q(p):.5f}" for p in (0.01, 0.05, 0.10, 0.25, 0.50)))
        print(f"  below 0.10704: {sum(x['bias'] < 0.10704 for x in r)}, below 0.11: {sum(x['bias'] < 0.11 for x in r)}")
        for x in r[:12]:
            print(f"  {x['bias']:.5f} {x['winner']} dist {x['dist']:2d} (start {x['start_bias'] and round(x['start_bias'], 4)}, dist {x['start_dist']})")
    print(f"\nwinners -> {D / 'winners.csv'}")


if __name__ == "__main__":
    {"novelty-ref": novelty_ref, "races": races, "summary": summary}[sys.argv[1]]()
