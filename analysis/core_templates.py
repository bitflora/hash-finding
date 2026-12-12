"""One core pair at other shift templates (F65 follow-up: d52d/cb47).

Takes a low-16-bit core pair (m0 core, m1 core), finds every known 16/15/15
mixer with that core in explored32.csv, and moves the best of them, plus
random high halves of the core, onto every clean 2-round template (no
shift-forced exact pair, `mixlab forced`) in a shift box. Then races the best
specs of the best templates with --fix-shifts, so each race stays on its
template. Python only builds specs, runs mixlab and reads its output
(CLAUDE.md).

Usage (repository root):
  python analysis/core_templates.py screen  --core d52d/cb47 [--known 8] [--draws 8] [--seed 1]
      exact bias of every (spec, template) pair -> DIR/templates_exact.csv (mixlab exact)
  python analysis/core_templates.py races   --core d52d/cb47 [--templates 12] [--per 2] [--seeds 1,2] [--workers 3]
      races (--fix-shifts) from the --per best specs of the --templates best
      templates other than 16/15/15 -> DIR/races/
  python analysis/core_templates.py summary --core d52d/cb47
      per-template table, race winners (with exact bias) -> DIR/winners.csv,
      DIR/bic.csv (mixlab exact --bic on the winners)
Shift box: s0 12-20, s1 11-19, s2 10-16 (override with --box s0lo-s0hi/s1lo-s1hi/s2lo-s2hi).
State: results/core_templates_<core with _>/ (resumable).
"""
import csv, os, random, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
MIXLAB = ROOT / "harness" / "target" / "release" / f"mixlab{EXE}"


def opt(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


C0, C1 = (int(x, 16) for x in opt("--core", "d52d/cb47").split("/"))
D = ROOT / "results" / f"core_templates_{C0:04x}_{C1:04x}"
BOX = [tuple(int(v) for v in r.split("-")) for r in opt("--box", "12-20/11-19/10-16").split("/")]


def fmt(s0, m0, s1, m1, s2):
    return f"[{s0} {m0:08x} {s1} {m1:08x} {s2}]"


def parse(spec):
    s0, m0, s1, m1, s2 = spec.strip("[]").split()
    return int(s0), int(m0, 16), int(s1), int(m1, 16), int(s2)


def tmpl(spec):
    s0, _, s1, _, s2 = parse(spec)
    return f"{s0}/{s1}/{s2}"


def clean_templates():
    out = subprocess.run([str(MIXLAB), "forced", "--bits", "32"], capture_output=True, text=True, check=True).stdout
    pairs = {}
    for line in out.splitlines()[1:]:
        t, p = line.strip().split(",")
        pairs[tuple(int(x) for x in t.split("/"))] = int(p)
    return [t for t in sorted(pairs) if pairs[t] == 0 and all(lo <= v <= hi for v, (lo, hi) in zip(t, BOX))]


def known_family(n):
    rows = []
    with explored32_io.open_all() as f:
        for r in csv.DictReader(f):
            if (int(r["s0"]), int(r["s1"]), int(r["s2"])) != (16, 15, 15):
                continue
            m0, m1 = int(r["m0"], 16), int(r["m1"], 16)
            if m0 & 0xFFFF == C0 and m1 & 0xFFFF == C1:
                rows.append((float(r["bias"]), m0, m1))
    return [(m0, m1) for _, m0, m1 in sorted(rows)[:n]]


def exact(specs, out, bic=False):
    lst = out.with_suffix(".txt")
    lst.write_text("".join(s + "\n" for s in specs))
    subprocess.run([str(MIXLAB), "exact", "--bits", "32", "--list", str(lst), "--out", str(out), *(["--bic"] if bic else [])],
                   stdout=subprocess.DEVNULL, check=True)
    with open(out) as f:
        return list(csv.DictReader(f))


def screen():
    D.mkdir(parents=True, exist_ok=True)
    if (D / "templates_exact.csv").exists():
        print("templates_exact.csv exists"); return
    fam = known_family(int(opt("--known", 8)))
    rng = random.Random(int(opt("--seed", 1)))
    draws = [(rng.getrandbits(16) << 16 | C0, rng.getrandbits(16) << 16 | C1) for _ in range(int(opt("--draws", 8)))]
    pairs = [("known", m0, m1) for m0, m1 in fam] + [("draw", m0, m1) for m0, m1 in draws]
    ts = clean_templates()
    print(f"{len(fam)} known + {len(draws)} drawn multiplier pairs x {len(ts)} clean templates = {len(pairs) * len(ts)} specs")
    with open(D / "pairs.csv", "w", newline="\n") as f:
        f.write("kind,m0,m1\n" + "".join(f"{k},{a:08x},{b:08x}\n" for k, a, b in pairs))
    exact([fmt(t[0], m0, t[1], m1, t[2]) for t in ts for _, m0, m1 in pairs], D / "templates_exact.csv")


def load_screen():
    with open(D / "templates_exact.csv") as f:
        rows = [(float(r["bias"]), r["spec"]) for r in csv.DictReader(f)]
    by = {}
    for b, s in sorted(rows):
        by.setdefault(tmpl(s), []).append((b, s))
    return by


def race(job):
    name, spec, seed = job
    log = D / "races" / f"{name}.log"
    if log.exists() and any(l.startswith("best ") for l in log.read_text().splitlines()):
        return
    t = time.time()
    with open(log, "w") as f:
        subprocess.run([str(MIXLAB), "race", "--bits", "32", "--start", spec, "--iters", "25", "--patience", "6",
                        "--neighbors", "96", "--seed", str(seed), "--fix-shifts", "--out", str(D / "races" / f"{name}.csv")],
                       stdout=f, stderr=subprocess.STDOUT, check=False)
    best = next((l for l in log.read_text().splitlines() if l.startswith("best ")), "no best line")
    with open(D / "races" / "queue.log", "a") as f:
        f.write(f"{time.strftime('%F %T')} {name} start {spec} -> {best} [{time.time() - t:.0f}s]\n")


def races():
    by = load_screen()
    best = sorted((v[0][0], t) for t, v in by.items() if t != "16/15/15")[:int(opt("--templates", 12))]
    (D / "races").mkdir(exist_ok=True)
    jobs = []
    for _, t in best:
        for k, (_, spec) in enumerate(by[t][:int(opt("--per", 2))]):
            for seed in (int(s) for s in opt("--seeds", "1,2").split(",")):
                jobs.append((f"{t.replace('/', '_')}_k{k}_s{seed}", spec, seed))
    print(f"{len(jobs)} races over {len(best)} templates")
    with ThreadPoolExecutor(int(opt("--workers", 3))) as ex:
        list(ex.map(race, jobs))


def summary():
    by = load_screen()
    print("template  best screen spec                  bias      median")
    for t, v in sorted(by.items(), key=lambda kv: kv[1][0][0])[:25]:
        print(f"{t:9} {v[0][1]:32} {v[0][0]:.5f}  {v[len(v) // 2][0]:.5f}")
    rows = []
    for log in sorted((D / "races").glob("*.log")):
        b = next((l for l in log.read_text().splitlines() if l.startswith("best ")), None)
        m = b and re.match(r"best (\[[^]]*\])", b)
        if m:
            start = next(l for l in open(D / "races" / "queue.log") if f" {log.stem} start " in l).split(" start ")[1].split(" ->")[0]
            rows.append((log.stem, start, m.group(1)))
    if not rows:
        return
    ex = {r["spec"]: r for r in exact(sorted({w for _, _, w in rows} | {s for _, s, _ in rows}), D / "winners_exact.csv", bic=True)}
    with open(D / "winners.csv", "w", newline="\n") as f:
        f.write("race,template,start,start_bias,winner,bias,bic_max,core_kept\n")
        for name, s, w in rows:
            kept = int(parse(w)[1] & 0xFFFF == C0 and parse(w)[3] & 0xFFFF == C1)
            f.write(f"{name},{tmpl(w)},{s},{ex[s]['bias']},{w},{ex[w]['bias']},{ex[w].get('bic_max', '')},{kept}\n")
    print("\nrace winners (best first):")
    for name, s, w in sorted(rows, key=lambda r: float(ex[r[2]]["bias"])):
        print(f"{name:16} {float(ex[s]['bias']):.5f} -> {w} {float(ex[w]['bias']):.5f}  bic_max {ex[w].get('bic_max', '')}")


{"screen": screen, "races": races, "summary": summary}[sys.argv[1]]()
