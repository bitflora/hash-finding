"""Races from the near-1/3 low-bit cores at 16/15/15 (F53 follow-up).

F53's exhaustive core scan shows that every 16/15/15 mixer has max |corr| of at
least 0.33328, and only 198 (m0 mod 2^18, m1 mod 8) core pairs are below
0.3334. Only 36 of them had ever been scored. This asks whether one of them
carries a mixer below TheIronBorn's 0.10704 (whose core is one of the 198).
Python only builds specs and reads mixlab output; every score comes from the
harness (CLAUDE.md).

Stages (state in results/near_third/, resumable):
  gen      every near-1/3 core pair x (RANDOM random high parts + the high
           parts of the ELITE best explored 16/15/15 mixers) -> stage1.csv
  screen   sampled bias at 2^22 (examples/screen_list) -> screen1.csv
  exact    exact bias of the best TOP_PER_CORE screened specs per core pair
  races    mixlab race --fix-shifts --max-core-corr C from the best exact
           spec of the best N_RACE core pairs, plus TheIronBorn's mixer,
           seeds 1 and 2 (races/*.log, *.csv)
  bic      exact BIC of every race winner and accepted move -> exact_bic.csv
  summary  tables; below_10704.csv
"""
import csv, os, random, re, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
TARGET = ROOT / "harness" / os.environ.get("MIXLAB_TARGET", "target-core") / "release"
MIXLAB = TARGET / f"mixlab{EXE}"
SCREEN = TARGET / "examples" / f"screen_list{EXE}"
# Other templates (F53 follow-up): TEMPLATE=16/14/15 CORE_CSV=... OUT=... CUT=... RACE_C=...
# The elite high parts always come from the best 16/15/15 mixers.
T = tuple(int(v) for v in os.environ.get("TEMPLATE", "16/15/15").split("/"))
L0 = min(32, 32 - 2 * T[2] + 1 + T[1])  # m0 core bits of the lowest final-shift cell
D = ROOT / "results" / os.environ.get("OUT", "near_third")
CORES = ROOT / "results" / "core_scan" / os.environ.get("CORE_CSV", "16_15_15_j2_below040.csv")
CUT = float(os.environ.get("CUT", 0.3334))        # core pairs taken from the scan
RACE_C = float(os.environ.get("RACE_C", 0.3334))  # --max-core-corr for the races
RANDOM, ELITE = 224, 32
TOP_PER_CORE = 3
N_RACE = int(os.environ.get("N_RACE", 24))  # 198 = every core pair (second pass)
SEEDS = (1, 2)
IRONBORN = "[16 21f0aaad 15 735a2d97 15]"


def spec(m0, m1):
    return f"[{T[0]} {m0:08x} {T[1]} {m1:08x} {T[2]}]"


def parse(s):
    t = s.strip().strip('"').strip("[]").split()
    return int(t[1], 16), int(t[3], 16)


def cores():
    return [(int(r["m0_core"], 16), int(r["m1_core"], 16), float(r["max_abs"]))
            for r in csv.DictReader(open(CORES)) if float(r["max_abs"]) < CUT]


def elite():
    rows = [r for r in csv.DictReader(explored32_io.open_all())
            if (r["s0"], r["s1"], r["s2"]) == ("16", "15", "15")]
    rows.sort(key=lambda r: float(r["bias"]))
    hi, seen = [], set()
    for r in rows:
        h = (int(r["m0"], 16) >> L0, int(r["m1"], 16) >> 3)
        if h not in seen:
            seen.add(h)
            hi.append(h)
        if len(hi) == ELITE:
            break
    return hi


def gen():
    rng = random.Random(53)
    hi = elite()
    rows = []
    for a, b, mx in cores():
        draws = [(rng.getrandbits(32 - L0), rng.getrandbits(29), "random") for _ in range(RANDOM)]
        draws += [(h0, h1, "elite") for h0, h1 in hi]
        for h0, h1, g in draws:
            rows.append((spec((h0 << L0) | a, (h1 << 3) | b), f"{a:x}/{b:x}", g, mx))
    D.mkdir(parents=True, exist_ok=True)
    with open(D / "stage1.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["spec", "core", "group", "core_corr"])
        w.writerows(rows)
    print(f"{len(rows)} specs over {len(rows) // (RANDOM + ELITE)} core pairs")


def screen():
    subprocess.run([str(SCREEN), str(D / "stage1.csv"), str(D / "screen1.csv"), "22", "1"], check=True)


def screened():
    core = {r["spec"]: r["core"] for r in csv.DictReader(open(D / "stage1.csv"))}
    by = {}
    for r in csv.DictReader(open(D / "screen1.csv")):
        by.setdefault(core[r["spec"]], []).append((float(r["sampled_ms"]), r["spec"]))
    return by


def exact():
    by = screened()
    picks = sorted(s for v in by.values() for _, s in sorted(v)[:TOP_PER_CORE])
    extra = [IRONBORN] if T == (16, 15, 15) else []
    (D / "finalists.txt").write_text("\n".join(picks + extra) + "\n")
    subprocess.run([str(MIXLAB), "exact", "--bits", "32", "--list", str(D / "finalists.txt"),
                    "--out", str(D / "exact.csv")], check=True)


def exact_rows():
    return {r["spec"]: float(r["bias"]) for r in csv.DictReader(open(D / "exact.csv"))}


def starts():
    ex = exact_rows()
    best = {}
    for s, b in ex.items():
        a, m = parse(s)
        k = (a & ((1 << L0) - 1), m & 7)
        if k not in best or b < best[k][0]:
            best[k] = (b, s)
    top = sorted(best.values())[:N_RACE]
    if T == (16, 15, 15) and IRONBORN not in [s for _, s in top]:
        top.append((ex.get(IRONBORN, 0.10704308166917044), IRONBORN))
    return top


def races():
    out = D / "races"
    out.mkdir(exist_ok=True)
    for k, (bias, s) in enumerate(starts()):
        for seed in SEEDS:
            name = f"r{k:02d}_s{seed}"
            log = out / f"{name}.log"
            if log.exists() and any(l.startswith("best ") for l in log.read_text().splitlines()):
                continue
            t = time.time()
            with open(log, "w") as f:
                subprocess.run([str(MIXLAB), "race", "--bits", "32", "--start", s, "--iters", "25",
                                "--patience", "6", "--neighbors", "96", "--seed", str(seed),
                                "--fix-shifts", "--max-core-corr", str(RACE_C),
                                "--out", str(out / f"{name}.csv")],
                               stdout=f, stderr=subprocess.STDOUT, check=False)
            best = next((l for l in log.read_text().splitlines() if l.startswith("best ")), "no best line")
            with open(D / "queue.log", "a") as f:
                f.write(f"{time.strftime('%F %T')} {name} start {s} ({bias:.5f}) -> {best} [{time.time() - t:.0f}s]\n")


SPEC = re.compile(r"\[\d+ [0-9a-f]{8} \d+ [0-9a-f]{8} \d+\]")


def race_specs():
    got = set()
    for p in list((D / "races").glob("*.log")) + list((D / "races").glob("*.csv")):
        for line in p.read_text().splitlines():
            f = line.split(",")
            if len(f) > 2 and f[1] in ("start", "improved"):
                got.add(f[2])
            elif line.startswith("best "):
                got.update(SPEC.findall(line))
    return sorted(got)


def bic():
    (D / "bic_list.txt").write_text("\n".join(race_specs()) + "\n")
    subprocess.run([str(MIXLAB), "exact", "--bits", "32", "--bic", "--list", str(D / "bic_list.txt"),
                    "--out", str(D / "exact_bic.csv")], check=True)


def summary():
    rows = list(csv.DictReader(open(D / "exact_bic.csv")))
    rows.sort(key=lambda r: float(r["bias"]))
    print(f"{len(rows)} race specs scored exactly with BIC")
    print("spec,bias,bic_max,worst cell")
    for r in rows[:15]:
        print(f"{r['spec']},{float(r['bias']):.5f},{float(r['bic_max']):.5f},"
              f"{r['bic_in']}->{r['bic_j']},{r['bic_k']}")
    sub = [r for r in rows if float(r["bias"]) < 0.10704]
    with open(D / "below_10704.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["spec", "bias", "bic_max"])
        for r in sub:
            w.writerow([r["spec"], r["bias"], r["bic_max"]])
    print(f"{len(sub)} below 0.10704")
    if (D / "exact.csv").exists():
        ex = sorted(exact_rows().values())
        print(f"exact finalists: {len(ex)}, best {ex[0]:.5f}, median {ex[len(ex) // 2]:.5f}")


if __name__ == "__main__":
    stages = {"gen": gen, "screen": screen, "exact": exact, "races": races, "bic": bic, "summary": summary}
    for c in sys.argv[1:] or ["gen", "screen", "exact", "races", "bic", "summary"]:
        stages[c]()
