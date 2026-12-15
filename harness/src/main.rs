use mixlab::bias::{estimate_exact, estimate_sampled, Estimate};
use mixlab::extra::{bic_sampled, counter_inputs, lowweight_inputs, rrc_inputs, structured_noise_units};
use mixlab::mixers::Xmx;
use mixlab::refs::{self, Kind};
use mixlab::rng::Xoshiro256;
use mixlab::search::{search, space_size, sweep, SearchCfg};
use mixlab::with_mixer;
use std::collections::HashMap;
use std::fs::File;
use std::io::{BufWriter, Write};
use std::time::Instant;

const USAGE: &str = "\
mixlab — avalanche-bias evaluation and search for xorshift-multiply mixers

USAGE:
  mixlab refs   [--samples N] [--exact32] [--seed S] [--extra]
  mixlab eval   (--name REF | --bits B --spec \"[s m s m s]\") [--exact] [--samples N] [--seed S] [--extra]
  mixlab exact  --bits B --list FILE [--inverse] [--out F.csv]  # batch exact bias, one spec per line (- = stdin);
  mixlab exact  --bits B --stream [--inverse]                  # worker: one spec per stdin line, one flushed CSV line back
                                                               # --inverse scores f^-1 (bits <= 24); CSV spec,bias,max_abs
                                                              # --bic adds exact BIC: bic_rms (1000*rms corr), bic_max, worst cell, bic_exact_pairs
  mixlab exhaust --bits B --shifts S0/S1/S2 --max-score X [--m0 LO:HI] --out F.csv
                # every 2-round [S0 m0 S1 m1 S2] at 9..=16 bits with exact bias <= X (fast16, pruned); CSV spec,bias
  mixlab exhaust --bits B --shifts S0/S1/S2 --table F.f32                 # f32 bias of every odd pair, index (m0>>1)*2^(B-1)+(m1>>1)
  mixlab feed   --bits 32|64 --spec SPEC [--mode counter|rotate|reverse|complement|weyl] [--rot R] [--count N]
                # binary stream mix(input(i)), i = 0, 1, ... for PractRand (stdin32 / stdin64), little-endian;
                # RRC-style inputs after Evensen; runs until stdout closes or N words
  mixlab sample --bits B --list FILE [--samples p30] [--seed S] [--chunk 64] [--out F.csv]
                # batch sampled bias (GPU at 8..32 and 64 bits), common inputs for every spec;
                # CSV spec,score,ms,sd_ms,log2n (score = 1000*sqrt(max(0, debiased ms)))
  mixlab bic    --bits B --spec SPEC [--samples p16] [--seeds 1,2,3]   # sampled BIC, one line per seed
  mixlab bic    --bits B --spec SPEC --exact [--table T.csv]          # exact BIC over all inputs (GPU at 12..32 bits)
  mixlab metrics --bits B (--spec SPEC | --list FILE) [--kctr 24] [--nrand p22] [--ntwo p18] [--nbic p20]
                [--seed S] [--out F.csv]   # 64-bit candidate scorecard (FINDINGS F57), CSV in noise units
  mixlab forced --bits B [--shifts S0/S1[/S2..] | --spec SPEC] [--parity]
                                               # --parity: shortest forced output parity for one schedule
                                               # no schedule: every 2-round template with s2 <= B/2, CSV template,pairs
  mixlab sweep  --bits B [--rounds R] (--exhaustive | --random N) [--seed S] --out FILE.csv
  mixlab search --bits B [--rounds R] [--start SPEC] [--iters N] [--neighbors K]
                [--levels 16,18,20] [--final-samples LOG2] [--seed S] --out FILE.csv
  mixlab surrogate --bits B --spec SPEC [--compare]           # analytic (sampling-free) bias prediction
  mixlab surrogate --bits 32 --list FILE.csv [--baseline p20] # rank-correlate vs published exact biases
  mixlab surrogate --bits B --score-list FILE [--out F.csv]  # batch surrogate bias, CSV spec,surrogate_bias (- = stdin)
  mixlab surrogate --bits 16 --random N [--top 0.1] [--baseline p12] [--seed S] [--out F.csv]
  mixlab scale  (--list FILE.csv | --bits 24 --random N) [--widths 12,16,20,24] [--maps offset:low,prop:high] [--truth]
                [--baseline] [--seed S] --out F.csv   # exact small-width projections vs 32-bit exact
  mixlab race   --bits B --start SPEC [--iters N] [--neighbors K] [--n0 p14] [--cap p28] [--z 3] [--patience P] [--max-s2 S] [--fix-low-bits K] [--max-bic-corr C [--bic-exact]] [--max-core-corr C]
                [--fix-shifts]  # only multiplier moves; the start's shifts never change
                [--clean-shifts]  # never move to shifts that force an exact output pair (F37, F39)
                [--verify-samples p31] [--candidates FILE] [--patience P] [--seed S] --out F.csv  # sequential racing search
  mixlab trace  --bits B (--start SPEC --path L | --list FILE.csv --bases N) [--neighbours K] [--reps R]
                [--n0 p14] [--cap p28] [--zmax 6] [--max-s2 S] [--seed S] [--resume B:R] --out F.csv  # racing trajectories vs exact truth
  mixlab paired --bits B --base SPEC [--others FILE | --neighbours K | --random K] [--samples p20]
                [--reps 32] [--truth] [--seed S] [--out F.csv]  # variance of A-B with/without common inputs

Sample counts may be given as 2^k via 'p<k>', e.g. --samples p24.
Search with bits<=32 uses exact final evaluation unless --final-samples is set.
Exact scores and race sampling run on the GPU when one is available (8-32 bits),
otherwise on the CPU with a note; any command takes --gpu (require the GPU) or
--cpu (never use it). Both give identical counts.";

struct Args {
    cmd: String,
    kv: HashMap<String, String>,
}

impl Args {
    fn parse() -> Args {
        let mut it = std::env::args().skip(1);
        let cmd = it.next().unwrap_or_default();
        let mut kv = HashMap::new();
        let rest: Vec<String> = it.collect();
        let mut i = 0;
        while i < rest.len() {
            let k = rest[i].trim_start_matches("--").to_string();
            if i + 1 < rest.len() && !rest[i + 1].starts_with("--") {
                kv.insert(k, rest[i + 1].clone());
                i += 2;
            } else {
                kv.insert(k, String::new());
                i += 1;
            }
        }
        Args { cmd, kv }
    }
    fn has(&self, k: &str) -> bool {
        self.kv.contains_key(k)
    }
    fn get(&self, k: &str) -> Option<&str> {
        self.kv.get(k).map(|s| s.as_str())
    }
    fn num(&self, k: &str, default: u64) -> u64 {
        match self.get(k) {
            None => default,
            Some(v) => parse_num(v).unwrap_or_else(|| die(&format!("bad number for --{k}: {v}"))),
        }
    }
}

fn parse_num(v: &str) -> Option<u64> {
    if let Some(p) = v.strip_prefix('p') {
        p.parse::<u32>().ok().and_then(|k| 1u64.checked_shl(k))
    } else if let Some(h) = v.strip_prefix("0x") {
        u64::from_str_radix(h, 16).ok()
    } else {
        v.parse().ok()
    }
}

fn die(msg: &str) -> ! {
    eprintln!("error: {msg}\n\n{USAGE}");
    std::process::exit(2)
}

fn fmt_est(e: &Estimate) -> String {
    if e.exact {
        format!("exact  bias={:.17}  max|diff|={:.3e}", e.score, e.max_abs)
    } else {
        format!(
            "n=2^{:.1}  bias={:.5} (display; raw {:.5})  ms={:.6e} ± {:.3e} (approx SE)  max|diff|={:.3e}",
            (e.n as f64).log2(),
            e.debiased,
            e.score,
            e.ms,
            e.se_ms,
            e.max_abs
        )
    }
}

fn evaluate<F: Fn(u64) -> u64 + Sync>(f: &F, bits: u32, a: &Args, force_exact: bool) -> String {
    let seed = a.num("seed", 1);
    let t = Instant::now();
    let exact = (force_exact || a.has("exact")) && bits <= 32;
    let e = if exact {
        estimate_exact(f, bits)
    } else {
        let default = if bits <= 16 { 1 << 20 } else { 1 << 24 };
        let n = a.num("samples", default);
        if n < 32 { die("--samples must be at least 32 for uncertainty estimation"); }
        estimate_sampled(f, bits, n, seed, 16)
    };
    let mut s = format!("{}  [{:.1}s]", fmt_est(&e), t.elapsed().as_secs_f64());
    if a.has("extra") {
        // keep structured sets far smaller than the domain
        let cn = 1u64 << (bits / 2).min(16);
        let ctr = structured_noise_units(f, bits, &counter_inputs(bits, cn));
        let rrc = structured_noise_units(f, bits, &rrc_inputs(bits, cn));
        let lw = structured_noise_units(f, bits, &lowweight_inputs(bits));
        let bic = bic_sampled(f, bits, 1 << 16, seed ^ 0xb1c);
        let (wi, wj, wk, wc) = bic.worst;
        s += &format!(
            "\n      structured avalanche (noise units, ideal≈1): counter={ctr:.2} rrc={rrc:.2} lowweight={lw:.2}\
             \n      BIC (n=2^16): rms z={:.3} (ideal≈1)  max|z|={:.2} (ideal≈{:.2}) worst: in {wi} -> out {wj},{wk} corr {wc:+.4}",
            bic.rms_z, bic.max_z, bic.expected_max_z
        );
    }
    s
}

fn eval_ref(r: &refs::Reference, a: &Args, force_exact: bool) -> String {
    match &r.kind {
        Kind::Xmx(x) => eval_xmx(x, a, force_exact),
        Kind::Custom(g) => evaluate(g, r.bits, a, force_exact),
    }
}

/// Uses the SIMD exact path for xmx mixers of width <= 32, then the generic
/// path for the --extra metrics.
fn eval_xmx(x: &Xmx, a: &Args, force_exact: bool) -> String {
    if (force_exact || a.has("exact")) && (3..=32).contains(&x.bits) {
        let t = Instant::now();
        let c = mixlab::exact::exact_xmx(x, true);
        let e = Estimate { exact: true, n: c.n, score: c.score(), debiased: c.score(), ms: c.ms(), se_ms: 0.0, max_abs: c.max_abs() };
        let mut s = format!("{}  [{:.1}s]", fmt_est(&e), t.elapsed().as_secs_f64());
        if a.has("extra") {
            let mut b = Args { cmd: a.cmd.clone(), kv: a.kv.clone() };
            b.kv.remove("exact");
            b.kv.insert("samples".into(), "p16".into());
            let more = with_mixer!(x, f => evaluate(&f, x.bits, &b, false));
            s += &more[more.find('\n').unwrap_or(more.len())..];
        }
        s
    } else {
        with_mixer!(x, f => evaluate(&f, x.bits, a, force_exact))
    }
}

use mixlab::exact::Backend;

fn main() {
    let a = Args::parse();
    // GPU by default (falling back to the CPU with a note); --cpu / --gpu force one.
    let backend = if a.has("cpu") {
        Backend::Cpu
    } else if a.has("gpu") {
        Backend::Gpu
    } else {
        Backend::Auto
    };
    match mixlab::exact::set_backend(backend) {
        Ok(Some(name)) => eprintln!("scoring on GPU: {name}"),
        Ok(None) => {}
        Err(e) => die(&format!("--gpu: {e}")),
    }
    match a.cmd.as_str() {
        "refs" => {
            for r in refs::all() {
                let exact = r.bits <= 16 || (r.bits == 32 && a.has("exact32"));
                let pubd = r.published.map(|p| format!("  (published {p:.17})")).unwrap_or_default();
                println!("{:<16} {:>2}-bit  {}{}", r.name, r.bits, eval_ref(&r, &a, exact), pubd);
            }
        }
        "bic" => {
            let bits = a.num("bits", 32) as u32;
            let spec = a.get("spec").unwrap_or_else(|| die("need --spec"));
            let x = Xmx::parse(bits, spec).unwrap_or_else(|e| die(&e));
            if a.has("exact") {
                let t = Instant::now();
                let c = mixlab::exact::exact_bic_xmx(&x);
                let s = c.summary();
                let (wi, wj, wk, wc) = s.worst;
                println!(
                    "{x} exact bias={} bic rms={:.6} (x1000) max|corr|={:.10} worst: in {wi} -> out {wj},{wk} corr {wc:+.11} exact_pairs={} undefined={}  [{:.2}s]",
                    s.bias, s.rms, s.max_abs, s.exact_pairs, s.undefined, t.elapsed().as_secs_f64()
                );
                if let Some(p) = a.get("table") {
                    let mut w = BufWriter::new(File::create(p).unwrap_or_else(|e| die(&format!("create {p}: {e}"))));
                    writeln!(w, "input,out_j,out_k,n,flips_j,flips_k,both,corr").unwrap();
                    let b = bits as usize;
                    for i in 0..b {
                        for j in 0..b {
                            for k in (j + 1)..b {
                                let r = c.corr(i, j, k).map_or(String::new(), |v| v.to_string());
                                writeln!(w, "{i},{j},{k},{},{},{},{},{r}", c.n, c.flips(i, j), c.flips(i, k), c.both(i, j, k)).unwrap();
                            }
                        }
                    }
                    w.flush().unwrap();
                }
                return;
            }
            let n = a.num("samples", 1 << 16);
            let seeds: Vec<u64> = a
                .get("seeds")
                .unwrap_or("1")
                .split(',')
                .map(|s| parse_num(s).unwrap_or_else(|| die(&format!("bad seed {s}"))))
                .collect();
            for seed in seeds {
                let t = Instant::now();
                let bic = with_mixer!(x, f => bic_sampled(&f, bits, n, seed ^ 0xb1c));
                let (wi, wj, wk, wc) = bic.worst;
                println!(
                    "{x} n=2^{:.1} seed={seed} rms z={:.3} (ideal≈1)  max|z|={:.2} (ideal≈{:.2}) worst: in {wi} -> out {wj},{wk} corr {wc:+.4}  [{:.1}s]",
                    (n as f64).log2(),
                    bic.rms_z,
                    bic.max_z,
                    bic.expected_max_z,
                    t.elapsed().as_secs_f64()
                );
            }
        }
        "eval" => {
            if let Some(name) = a.get("name") {
                let r = refs::by_name(name).unwrap_or_else(|| die(&format!("unknown reference {name}")));
                println!("{}  {}", r.name, eval_ref(&r, &a, false));
            } else {
                let bits = a.num("bits", 32) as u32;
                let spec = a.get("spec").unwrap_or_else(|| die("need --spec or --name"));
                let x = Xmx::parse(bits, spec).unwrap_or_else(|e| die(&e));
                println!("{x}  {}", eval_xmx(&x, &a, false));
            }
        }
        "sweep" => {
            let bits = a.num("bits", 8) as u32;
            let rounds = a.num("rounds", 2) as usize;
            let out = a.get("out").unwrap_or_else(|| die("need --out"));
            let mut w = BufWriter::new(File::create(out).expect("create output"));
            let total = space_size(bits, rounds);
            let t = Instant::now();
            let report = |d: u64| eprint!("\r{d} configs  [{:.0}s]   ", t.elapsed().as_secs_f64());
            let n = if a.has("exhaustive") {
                if total > 1u128 << 34 {
                    die(&format!("space has {total} configs; too large for --exhaustive"));
                }
                sweep(bits, rounds, 0..total, &mut w, report)
            } else {
                let n = a.num("random", 100_000);
                let mut rng = Xoshiro256::new(a.num("seed", 1));
                let idx = (0..n).map(move |_| {
                    let hi = rng.next_u64() as u128;
                    let lo = rng.next_u64() as u128;
                    ((hi << 64) | lo) % total
                });
                sweep(bits, rounds, idx, &mut w, report)
            }
            .expect("write");
            eprintln!("\nwrote {n} rows to {out} (space size {total})");
        }
        "search" => {
            let bits = a.num("bits", 32) as u32;
            let rounds = a.num("rounds", 2) as usize;
            let levels: Vec<u64> = a
                .get("levels")
                .unwrap_or(if bits <= 32 { "16,18,20,22" } else { "16,18,20,22,24" })
                .split(',')
                .map(|k| 1u64 << k.trim().parse::<u32>().unwrap_or_else(|_| die("bad --levels")))
                .collect();
            let final_samples = match a.get("final-samples") {
                Some(k) => Some(1u64 << k.parse::<u32>().unwrap_or_else(|_| die("bad --final-samples"))),
                None if bits <= 32 => None,
                None => Some(1u64 << 26),
            };
            let cfg = SearchCfg {
                bits,
                rounds,
                iters: a.num("iters", 50) as usize,
                neighbors: a.num("neighbors", 96) as usize,
                levels,
                keep_frac: 0.25,
                finalists: a.num("finalists", 2) as usize,
                final_samples,
                seed: a.num("seed", 1),
            };
            let start = a.get("start").map(|s| Xmx::parse(bits, s).unwrap_or_else(|e| die(&e)));
            let out = a.get("out").unwrap_or_else(|| die("need --out"));
            let mut w = BufWriter::new(File::create(out).expect("create output"));
            writeln!(w, "# {cfg:?}").unwrap();
            writeln!(w, "iter,event,config,score").unwrap();
            let t = Instant::now();
            let (best, score) = search(&cfg, start, |line| {
                writeln!(w, "{line}").unwrap();
                w.flush().unwrap();
                eprintln!("[{:>6.0}s] {line}", t.elapsed().as_secs_f64());
            });
            println!("best {best}  score {score:.10}");
        }
        "exact" => exact_list_cmd(&a),
        "exhaust" => exhaust_cmd(&a),
        "metrics" => metrics_cmd(&a),
        "sample" => sample_cmd(&a),
        "feed" => feed_cmd(&a),
        "surrogate" => surrogate_cmd(&a),
        "forced" => forced_cmd(&a),
        "scale" => scale_cmd(&a),
        "paired" => paired_cmd(&a),
        "design" => design_cmd(&a),
        "race" => race_cmd(&a),
        "trace" => trace_cmd(&a),
        _ => {
            println!("{USAGE}");
        }
    }
}

/// Exhaustive 2-round search over all odd multiplier pairs for one shift
/// triple (optionally an m0 slice, half-open hex or decimal range), keeping
/// every mixer whose exact bias is <= --max-score.
fn exhaust_cmd(a: &Args) {
    let bits = a.num("bits", 16) as u32;
    if !(9..=16).contains(&bits) {
        die("exhaust needs --bits 9..=16");
    }
    let sh: Vec<u32> = a
        .get("shifts")
        .unwrap_or_else(|| die("need --shifts S0/S1/S2"))
        .split('/')
        .map(|t| t.parse().unwrap_or_else(|_| die("bad --shifts")))
        .collect();
    let shifts: [u32; 3] = sh.try_into().unwrap_or_else(|_| die("--shifts needs three values"));
    if shifts.iter().any(|&s| s == 0 || s >= bits) {
        die("shifts must be in 1..bits");
    }
    if let Some(path) = a.get("table") {
        // Full table: f32 little-endian bias of every odd pair, row-major in m0.
        let n_m0 = 1u64 << (bits - 1);
        let t = Instant::now();
        let table = mixlab::fast16::exhaust2_table(bits, shifts, |d| {
            if d % 256 == 0 || d == n_m0 {
                let el = t.elapsed().as_secs_f64();
                eprint!("\r{d}/{n_m0} m0  [{el:.0}s, eta {:.0}s]   ", el / d as f64 * (n_m0 - d) as f64);
            }
        });
        let mut w = BufWriter::new(File::create(path).unwrap_or_else(|e| die(&format!("create {path}: {e}"))));
        for v in &table {
            w.write_all(&v.to_le_bytes()).unwrap();
        }
        w.flush().unwrap();
        let (i, best) = table.iter().enumerate().fold((0, f32::INFINITY), |b, (i, &v)| if v < b.1 { (i, v) } else { b });
        let half = 1usize << (bits - 1);
        eprintln!(
            "\n{}/{}/{}: {} pairs, best m0 {:x} m1 {:x} = {best}  [{:.0}s]",
            shifts[0],
            shifts[1],
            shifts[2],
            table.len(),
            2 * (i / half) + 1,
            2 * (i % half) + 1,
            t.elapsed().as_secs_f64()
        );
        return;
    }
    let max: f64 = a.get("max-score").unwrap_or_else(|| die("need --max-score X")).parse().unwrap_or_else(|_| die("bad --max-score"));
    let limit_ms = (max / 1000.0).powi(2);
    let parse_m = |t: &str| {
        let t = t.trim();
        match t.strip_prefix("0x") {
            Some(h) => u64::from_str_radix(h, 16),
            None => t.parse(),
        }
        .unwrap_or_else(|_| die("bad --m0 bound"))
    };
    let range = match a.get("m0") {
        Some(r) => {
            let (lo, hi) = r.split_once(':').unwrap_or_else(|| die("--m0 needs LO:HI"));
            parse_m(lo)..parse_m(hi).min(1 << bits)
        }
        None => 0..1u64 << bits,
    };
    let out = a.get("out").unwrap_or_else(|| die("need --out"));
    let n_m0 = range.clone().filter(|m| m & 1 == 1).count() as u64;
    let t = Instant::now();
    let hits = mixlab::fast16::exhaust2(bits, shifts, range.clone(), limit_ms, |d| {
        if d % 256 == 0 || d == n_m0 {
            let el = t.elapsed().as_secs_f64();
            eprint!("\r{d}/{n_m0} m0  [{el:.0}s, eta {:.0}s]   ", el / d as f64 * (n_m0 - d) as f64);
        }
    });
    let mut w = BufWriter::new(File::create(out).unwrap_or_else(|e| die(&format!("create {out}: {e}"))));
    writeln!(w, "spec,bias").unwrap();
    let w16 = (bits as usize).div_ceil(4);
    let mut best: Option<(String, f64)> = None;
    for (m0, m1, ms) in &hits {
        let spec = format!("[{} {m0:0w16$x} {} {m1:0w16$x} {}]", shifts[0], shifts[1], shifts[2]);
        let score = 1000.0 * ms.sqrt();
        writeln!(w, "{spec},{score}").unwrap();
        if best.as_ref().is_none_or(|b| score < b.1) {
            best = Some((spec, score));
        }
    }
    w.flush().unwrap();
    eprintln!(
        "\n{}/{}/{} m0 {:#x}..{:#x}: {} pairs scored, {} with bias <= {max}, best {}  [{:.0}s]",
        shifts[0],
        shifts[1],
        shifts[2],
        range.start,
        range.end,
        n_m0 << (bits - 1),
        hits.len(),
        best.map_or("none".into(), |(s, v)| format!("{s} = {v}")),
        t.elapsed().as_secs_f64()
    );
}

/// Read specs one per line (blank lines, '#' comments and a 'spec' header
/// skipped; a leading/trailing '"' is stripped). `-` reads stdin.
fn read_spec_list(bits: u32, path: &str) -> Vec<Xmx> {
    use std::io::{BufRead, BufReader, Read};
    let input: Box<dyn Read> = if path == "-" {
        Box::new(std::io::stdin())
    } else {
        Box::new(File::open(path).unwrap_or_else(|e| die(&format!("open {path}: {e}"))))
    };
    let mut cfgs = Vec::new();
    for (i, line) in BufReader::new(input).lines().enumerate() {
        let line = line.expect("read list");
        let t = line.trim().trim_matches('"');
        if t.is_empty() || t.starts_with('#') || t == "spec" {
            continue;
        }
        cfgs.push(Xmx::parse(bits, t).unwrap_or_else(|e| die(&format!("{path}:{}: {e}", i + 1))));
    }
    cfgs
}

/// Input i of a PractRand feed stream (bits 32 or 64): the RRC-style input
/// transforms of analysis/practrand_feed.c, generalised to 64 bits.
pub fn feed_input(bits: u32, mode: &str, rot: u32, i: u64) -> u64 {
    let m = mixlab::mixers::mask(bits);
    let i = i & m;
    match mode {
        "counter" => i,
        "rotate" if rot == 0 => i,
        "rotate" => ((i << rot) | (i >> (bits - rot))) & m,
        "reverse" => i.reverse_bits() >> (64 - bits),
        "complement" => !i & m,
        "weyl" if bits == 32 => i.wrapping_mul(0x9e3779b9) & m,
        "weyl" => i.wrapping_mul(0x9e3779b97f4a7c15),
        _ => die(&format!("unknown --mode {mode}")),
    }
}

/// Binary mixer output stream for PractRand. Ends quietly when stdout closes.
fn feed_cmd(a: &Args) {
    let bits = a.num("bits", 64) as u32;
    if bits != 32 && bits != 64 {
        die("--bits must be 32 or 64");
    }
    let x = Xmx::parse(bits, a.get("spec").unwrap_or_else(|| die("need --spec"))).unwrap_or_else(|e| die(&e));
    let mode = a.get("mode").unwrap_or("counter").to_string();
    let rot = a.num("rot", 0) as u32;
    if rot >= bits || (rot != 0 && mode != "rotate") {
        die("--rot R needs --mode rotate and R < bits");
    }
    feed_input(bits, &mode, rot, 0); // validate the mode before streaming
    let count = a.get("count").map(|v| parse_num(v).unwrap_or_else(|| die("bad --count")));
    let mut out = std::io::stdout().lock();
    const W: usize = 1 << 14;
    let wb = (bits / 8) as usize;
    let mut buf = vec![0u8; W * wb];
    let mut i = 0u64;
    with_mixer!(x, f => loop {
        let n = count.map_or(W as u64, |c| (c - i).min(W as u64)) as usize;
        if n == 0 {
            break;
        }
        for k in 0..n {
            let y = f(feed_input(bits, &mode, rot, i + k as u64));
            buf[k * wb..(k + 1) * wb].copy_from_slice(&y.to_le_bytes()[..wb]);
        }
        i += n as u64;
        if out.write_all(&buf[..n * wb]).is_err() {
            break;
        }
    });
    let _ = out.flush();
}

/// Batch sampled bias: every spec gets the same `--samples` inputs (seed
/// `--seed`), so differences between specs have common-input variance.
/// Rows are written in input order, a chunk of specs at a time.
fn sample_cmd(a: &Args) {
    let bits = a.num("bits", 64) as u32;
    let n = a.num("samples", 1 << 30);
    let seed = a.num("seed", 1);
    let chunk = a.num("chunk", 64).max(1) as usize;
    let cfgs = read_spec_list(bits, a.get("list").unwrap_or_else(|| die("need --list FILE (or - for stdin)")));
    let out: Box<dyn Write> = match a.get("out") {
        Some(p) => Box::new(File::create(p).unwrap_or_else(|e| die(&format!("create {p}: {e}")))),
        None => Box::new(std::io::stdout().lock()),
    };
    let mut w = BufWriter::new(out);
    writeln!(w, "spec,score,ms,sd_ms,log2n").unwrap();
    let t = Instant::now();
    for (ci, xs) in cfgs.chunks(chunk).enumerate() {
        let seeds = vec![seed; xs.len()];
        let cs = mixlab::exact::sampled_batch(xs, n, &seeds);
        for (x, c) in xs.iter().zip(cs) {
            let ms = c.ms_debiased();
            let sd = mixlab::racing::sd_ms(ms, n, bits);
            writeln!(w, "{x},{},{ms:e},{sd:e},{:.2}", mixlab::search::ms_to_score(ms), (n as f64).log2()).unwrap();
        }
        w.flush().unwrap();
        eprintln!("{} / {} specs  [{:.0}s]", (ci * chunk + xs.len()), cfgs.len(), t.elapsed().as_secs_f64());
    }
}

/// Candidate 64-bit scorecard (FINDINGS F28) for one spec or a list; one CSV
/// row per spec, written as each finishes (each metric is parallel inside).
fn metrics_cmd(a: &Args) {
    use mixlab::metrics::{csv_row, scorecard, MetricsCfg, CSV_HEADER};
    let bits = a.num("bits", 32) as u32;
    let cfgs = match (a.get("spec"), a.get("list")) {
        (Some(s), None) => vec![Xmx::parse(bits, s).unwrap_or_else(|e| die(&e))],
        (None, Some(p)) => read_spec_list(bits, p),
        _ => die("need exactly one of --spec or --list"),
    };
    let d = MetricsCfg::default();
    let c = MetricsCfg {
        kctr: a.num("kctr", d.kctr as u64) as u32,
        nrand: a.num("nrand", d.nrand),
        ntwo: a.num("ntwo", d.ntwo),
        nbic: a.num("nbic", d.nbic),
        seed: a.num("seed", d.seed),
    };
    if c.kctr >= bits {
        die("--kctr must be < bits");
    }
    let out: Box<dyn Write> = match a.get("out") {
        Some(p) => Box::new(File::create(p).unwrap_or_else(|e| die(&format!("create {p}: {e}")))),
        None => Box::new(std::io::stdout().lock()),
    };
    let mut w = BufWriter::new(out);
    writeln!(w, "{CSV_HEADER}").unwrap();
    for x in &cfgs {
        let t = Instant::now();
        let s = scorecard(x, &c);
        writeln!(w, "{}", csv_row(x, &s)).unwrap();
        w.flush().unwrap();
        eprintln!("{x}  [{:.1}s]", t.elapsed().as_secs_f64());
    }
}

/// Batch exact scoring: specs one per line (blank lines, '#' comments and a
/// 'spec' header skipped), parallel over configs, output in input order.
/// Bias is printed in Rust's shortest round-trip form, so it parses back to
/// the identical f64.
fn exact_list_cmd(a: &Args) {
    use rayon::prelude::*;
    use std::io::{BufRead, BufReader, Read};
    let bits = a.num("bits", 32) as u32;
    let inverse = a.has("inverse");
    if inverse && bits > 24 {
        die("--inverse needs --bits <= 24");
    }
    if a.has("bic") {
        if inverse {
            die("--bic and --inverse are exclusive");
        }
        return exact_bic_list(a, bits);
    }
    let score = |x: &Xmx| {
        if inverse {
            mixlab::search::exact_inverse_score_serial(x)
        } else if !mixlab::exact::exact_on_gpu(x) && (3..=32).contains(&x.bits) {
            // one config at a time, so use every CPU thread on it
            let c = mixlab::exact::exact_xmx(x, true);
            (c.score(), c.max_abs())
        } else {
            mixlab::search::exact_score_serial(x)
        }
    };
    if a.has("stream") {
        // Long-running worker: one spec per stdin line, one flushed CSV line
        // back per spec, so a driver keeps CUDA initialised across batches.
        let mut w = std::io::stdout().lock();
        writeln!(w, "spec,bias,max_abs").unwrap();
        w.flush().unwrap();
        for line in std::io::stdin().lock().lines() {
            let line = line.expect("read stdin");
            let t = line.trim();
            if t.is_empty() || t.starts_with('#') || t == "spec" {
                continue;
            }
            let x = Xmx::parse(bits, t).unwrap_or_else(|e| die(&format!("stdin: {e}")));
            let (s, m) = score(&x);
            writeln!(w, "{x},{s},{m}").unwrap();
            w.flush().unwrap();
        }
        return;
    }
    let path = a.get("list").unwrap_or_else(|| die("need --list FILE (or - for stdin)"));
    let input: Box<dyn Read> = if path == "-" {
        Box::new(std::io::stdin())
    } else {
        Box::new(File::open(path).unwrap_or_else(|e| die(&format!("open {path}: {e}"))))
    };
    let mut cfgs = Vec::new();
    for (i, line) in BufReader::new(input).lines().enumerate() {
        let line = line.expect("read list");
        let t = line.trim();
        if t.is_empty() || t.starts_with('#') || t == "spec" {
            continue;
        }
        cfgs.push(Xmx::parse(bits, t).unwrap_or_else(|e| die(&format!("{path}:{}: {e}", i + 1))));
    }
    let t = Instant::now();
    let scores: Vec<(f64, f64)> = if !inverse && cfgs.first().is_some_and(mixlab::exact::exact_on_gpu) {
        // one config at a time: each GPU call already uses the whole device
        cfgs.iter().map(mixlab::search::exact_score_serial).collect()
    } else {
        cfgs.par_iter()
            .map(|x| if inverse { mixlab::search::exact_inverse_score_serial(x) } else { mixlab::search::exact_score_serial(x) })
            .collect()
    };
    let out: Box<dyn Write> = match a.get("out") {
        Some(p) => Box::new(File::create(p).unwrap_or_else(|e| die(&format!("create {p}: {e}")))),
        None => Box::new(std::io::stdout().lock()),
    };
    let mut w = BufWriter::new(out);
    writeln!(w, "spec,bias,max_abs").unwrap();
    for (x, (s, m)) in cfgs.iter().zip(&scores) {
        writeln!(w, "{x},{s},{m}").unwrap();
    }
    w.flush().unwrap();
    eprintln!("scored {} configs{}  [{:.1}s]", cfgs.len(), if inverse { " (inverse)" } else { "" }, t.elapsed().as_secs_f64());
}

/// `exact --bic`: exact bias plus exact single-bit BIC (bic.rs), one config
/// at a time (each score already uses the whole GPU or every CPU thread).
fn exact_bic_list(a: &Args, bits: u32) {
    use std::io::{BufRead, BufReader, Read};
    let header = format!("spec,{}", mixlab::bic::CSV_HEADER);
    let score = |x: &Xmx| mixlab::exact::exact_bic_xmx(x).summary().csv();
    if a.has("stream") {
        let mut w = std::io::stdout().lock();
        writeln!(w, "{header}").unwrap();
        w.flush().unwrap();
        for line in std::io::stdin().lock().lines() {
            let line = line.expect("read stdin");
            let t = line.trim();
            if t.is_empty() || t.starts_with('#') || t == "spec" {
                continue;
            }
            let x = Xmx::parse(bits, t).unwrap_or_else(|e| die(&format!("stdin: {e}")));
            writeln!(w, "{x},{}", score(&x)).unwrap();
            w.flush().unwrap();
        }
        return;
    }
    let path = a.get("list").unwrap_or_else(|| die("need --list FILE (or - for stdin)"));
    let input: Box<dyn Read> = if path == "-" {
        Box::new(std::io::stdin())
    } else {
        Box::new(File::open(path).unwrap_or_else(|e| die(&format!("open {path}: {e}"))))
    };
    let mut cfgs = Vec::new();
    for (i, line) in BufReader::new(input).lines().enumerate() {
        let line = line.expect("read list");
        let t = line.trim();
        if t.is_empty() || t.starts_with('#') || t == "spec" {
            continue;
        }
        cfgs.push(Xmx::parse(bits, t).unwrap_or_else(|e| die(&format!("{path}:{}: {e}", i + 1))));
    }
    let out: Box<dyn Write> = match a.get("out") {
        Some(p) => Box::new(File::create(p).unwrap_or_else(|e| die(&format!("create {p}: {e}")))),
        None => Box::new(std::io::stdout().lock()),
    };
    // Written and flushed per config, so a long list can be watched and resumed.
    let mut w = BufWriter::new(out);
    writeln!(w, "{header}").unwrap();
    let t = Instant::now();
    for x in &cfgs {
        writeln!(w, "{x},{}", score(x)).unwrap();
        w.flush().unwrap();
    }
    eprintln!("scored {} configs (exact BIC)  [{:.1}s]", cfgs.len(), t.elapsed().as_secs_f64());
}

fn sampled_ms(x: &Xmx, n: u64, seed: u64) -> f64 {
    with_mixer!(x, f => {
        let c = mixlab::bias::sampled_serial(&f, x.bits, n, seed);
        c.ms_debiased()
    })
}

fn report_rank(label: &str, truth: &[f64], pred: &[f64]) {
    println!(
        "  {label:<28} spearman={:+.4}  pearson={:+.4}  (n={})",
        mixlab::surrogate::spearman(truth, pred),
        mixlab::surrogate::pearson(truth, pred),
        truth.len()
    );
}

fn surrogate_cmd(a: &Args) {
    use mixlab::surrogate;
    use rayon::prelude::*;
    let bits = a.num("bits", 32) as u32;
    let seed = a.num("seed", 1);
    if let Some(spec) = a.get("spec") {
        let x = Xmx::parse(bits, spec).unwrap_or_else(|e| die(&e));
        let t = Instant::now();
        let pm = if let Some(mode) = a.get("hybrid") {
            let mode: surrogate::Hybrid = mode.parse().unwrap_or_else(|e: String| die(&e));
            let n = a.num("samples", 1 << 16);
            let (m, se) = surrogate::hybrid_matrix(&x, mode, n, seed);
            println!(
                "{x}  hybrid {mode:?} n=2^{:.0}/row  debiased bias={:.6}  raw={:.6}  [{:.2} s]",
                (n as f64).log2(),
                surrogate::debiased_score(&m, &se),
                1000.0 * (m.iter().map(|d| d * d).sum::<f64>() / m.len() as f64).sqrt(),
                t.elapsed().as_secs_f64()
            );
            m
        } else {
            let m = surrogate::matrix(&x);
            let ps = 1000.0 * (m.iter().map(|d| d * d).sum::<f64>() / m.len() as f64).sqrt();
            println!("{x}  surrogate bias={ps:.6}  [{:.2} ms]", t.elapsed().as_secs_f64() * 1e3);
            m
        };
        if a.has("compare") && (3..=32).contains(&bits) {
            let c = mixlab::exact::exact_xmx(&x, true);
            let ex: Vec<f64> = c.diffs().collect();
            let pe: Vec<f64> = pm.iter().map(|v| v.abs()).collect();
            let ee: Vec<f64> = ex.iter().map(|v| v.abs()).collect();
            println!("  exact bias={:.6}", c.score());
            report_rank("per-entry signed diff", &ex, &pm);
            report_rank("per-entry |diff|", &ee, &pe);
            // which entries dominate each
            let top = |v: &[f64]| {
                let mut i: Vec<usize> = (0..v.len()).collect();
                i.sort_by(|&p, &q| v[q].abs().partial_cmp(&v[p].abs()).unwrap());
                i.into_iter().take(5).map(|t| format!("({},{}) {:+.2e}", t / bits as usize, t % bits as usize, v[t])).collect::<Vec<_>>().join("  ")
            };
            println!("  top exact entries (in,out):     {}", top(&ex));
            println!("  top surrogate entries (in,out): {}", top(&pm));
        }
        return;
    }
    if let Some(path) = a.get("score-list") {
        // Batch scoring, no truth column: first CSV column is the spec; a
        // header line starting with "spec" is skipped. Output: spec,surrogate_bias.
        let text = if path == "-" { std::io::read_to_string(std::io::stdin()).expect("read stdin") } else { std::fs::read_to_string(path).expect("read list") };
        let configs: Vec<Xmx> = text
            .lines()
            .map(|l| l.split(',').next().unwrap().trim().trim_matches('"'))
            .filter(|s| !s.is_empty() && !s.starts_with('#') && !s.starts_with("spec"))
            .map(|s| Xmx::parse(bits, s).unwrap_or_else(|e| die(&e)))
            .collect();
        let pred: Vec<f64> = configs.par_iter().map(surrogate::score).collect();
        let mut out: Box<dyn Write> = match a.get("out") {
            Some(f) => Box::new(BufWriter::new(File::create(f).expect("create output"))),
            None => Box::new(std::io::stdout().lock()),
        };
        writeln!(out, "spec,surrogate_bias").unwrap();
        for (x, p) in configs.iter().zip(&pred) {
            writeln!(out, "{x},{p:.10}").unwrap();
        }
        return;
    }
    let baseline = a.get("baseline").map(|v| parse_num(v).unwrap_or_else(|| die("bad --baseline")));
    let (configs, truth): (Vec<Xmx>, Vec<f64>) = if let Some(path) = a.get("list") {
        let text = std::fs::read_to_string(path).expect("read list");
        text.lines()
            .skip(1)
            .filter(|l| !l.trim().is_empty())
            .map(|l| {
                let mut it = l.split(',');
                let spec = it.next().unwrap().trim_matches('"');
                let v: f64 = it.next().unwrap().parse().expect("bias");
                (Xmx::parse(bits, spec).unwrap_or_else(|e| die(&e)), v)
            })
            .unzip()
    } else {
        let n = a.num("random", 2000);
        let rounds = a.num("rounds", 2) as usize;
        let mut rng = Xoshiro256::new(seed);
        let total = space_size(bits, rounds);
        let cfgs: Vec<Xmx> = (0..n)
            .map(|_| {
                let r = ((rng.next_u64() as u128) << 64 | rng.next_u64() as u128) % total;
                mixlab::search::config_from_index(bits, rounds, r)
            })
            .collect();
        let tr: Vec<f64> = cfgs.par_iter().map(|x| mixlab::search::exact_score_serial(x).0).collect();
        (cfgs, tr)
    };
    let t = Instant::now();
    let pred: Vec<f64> = configs.par_iter().map(surrogate::score).collect();
    let ts = t.elapsed().as_secs_f64() / configs.len() as f64;
    println!("surrogate: {:.3} ms/config (12 threads amortised)", ts * 1e3);
    report_rank("surrogate vs exact (all)", &truth, &pred);
    let base: Option<Vec<f64>> = baseline.map(|n| {
        let t = Instant::now();
        let v: Vec<f64> = configs.par_iter().enumerate().map(|(i, x)| sampled_ms(x, n, seed ^ i as u64)).collect();
        println!(
            "sampling baseline n=2^{:.0}: {:.3} ms/config",
            (n as f64).log2(),
            t.elapsed().as_secs_f64() / configs.len() as f64 * 1e3
        );
        report_rank("sampled vs exact (all)", &truth, &v);
        v
    });
    if let Some(frac) = a.get("top").and_then(|v| v.parse::<f64>().ok()) {
        let mut idx: Vec<usize> = (0..truth.len()).collect();
        idx.sort_by(|&i, &j| truth[i].partial_cmp(&truth[j]).unwrap());
        idx.truncate(((truth.len() as f64 * frac).ceil() as usize).max(3));
        let tt: Vec<f64> = idx.iter().map(|&i| truth[i]).collect();
        let pp: Vec<f64> = idx.iter().map(|&i| pred[i]).collect();
        report_rank(&format!("surrogate, best {:.0}% only", frac * 100.0), &tt, &pp);
        if let Some(b) = &base {
            let bb: Vec<f64> = idx.iter().map(|&i| b[i]).collect();
            report_rank(&format!("sampled, best {:.0}% only", frac * 100.0), &tt, &bb);
        }
    }
    if let Some(out) = a.get("out") {
        let mut w = BufWriter::new(File::create(out).expect("create"));
        writeln!(w, "config,exact,surrogate{}", if base.is_some() { ",sampled_ms" } else { "" }).unwrap();
        for i in 0..configs.len() {
            let b = base.as_ref().map(|b| format!(",{:.17e}", b[i])).unwrap_or_default();
            writeln!(w, "\"{}\",{:.10},{:.6e}{}", configs[i], truth[i], pred[i], b).unwrap();
        }
    }
}

/// Width-scaling study. Input CSV: spec,exact_bias[,group]. Rows with
/// exact_bias 0 get it computed (32-bit exact) when --truth is given.
fn scale_cmd(a: &Args) {
    use mixlab::scale::{project, MultMap, ShiftMap};
    use mixlab::surrogate::spearman;
    use rayon::prelude::*;
    let path = a.get("list");
    let seed = a.num("seed", 1);
    let bits = a.num("bits", 32) as u32;
    let mut rows: Vec<(Xmx, f64, String)> = if let Some(n) = a.get("random") {
        // random 2-round configs at `bits` with plausible shifts (half-width ± 3)
        let n: usize = n.parse().unwrap_or_else(|_| die("bad --random"));
        let mut rng = Xoshiro256::new(seed);
        (0..n)
            .map(|_| {
                let shifts = (0..3).map(|_| bits / 2 - 3 + rng.below(7) as u32).collect();
                let mults = (0..2).map(|_| (rng.next_u64() & mixlab::mixers::mask(bits)) | 1).collect();
                (Xmx { bits, shifts, mults }, 0.0, "random".to_string())
            })
            .collect()
    } else {
        let path = path.unwrap_or_else(|| die("need --list or --random"));
        let text = std::fs::read_to_string(path).expect("read list");
        text.lines()
            .skip(1)
            .filter(|l| !l.trim().is_empty())
            .map(|l| {
                let f: Vec<&str> = l.split(',').collect();
                let x = Xmx::parse(bits, f[0].trim_matches('"')).unwrap_or_else(|e| die(&e));
                let v: f64 = f.get(1).and_then(|v| v.parse().ok()).unwrap_or(0.0);
                let g = f.get(2).map(|s| s.to_string()).unwrap_or_else(|| "all".into());
                (x, v, g)
            })
            .collect()
    };
    let missing = rows.iter().filter(|r| r.1 == 0.0).count();
    if missing > 0 {
        if !a.has("truth") && !a.has("random") {
            die(&format!("{missing} rows have no exact bias; pass --truth to compute them"));
        }
        let t = Instant::now();
        eprintln!("computing {missing} exact {bits}-bit truths...");
        let todo: Vec<usize> = (0..rows.len()).filter(|&i| rows[i].1 == 0.0).collect();
        let vals: Vec<f64> = todo.par_iter().map(|&i| mixlab::search::exact_score_serial(&rows[i].0).0).collect();
        for (i, v) in todo.into_iter().zip(vals) {
            rows[i].1 = v;
        }
        eprintln!("  done [{:.0}s]", t.elapsed().as_secs_f64());
    }
    let widths: Vec<u32> = a
        .get("widths")
        .unwrap_or("12,16,20,24")
        .split(',')
        .map(|w| w.trim().parse().unwrap_or_else(|_| die("bad --widths")))
        .collect();
    let maps: Vec<(ShiftMap, MultMap)> = a
        .get("maps")
        .unwrap_or("offset:low,offset:high,prop:low,prop:high")
        .split(',')
        .map(|m| {
            let (s, t) = m.split_once(':').unwrap_or_else(|| die("bad --maps"));
            (s.parse().unwrap_or_else(|e: String| die(&e)), t.parse().unwrap_or_else(|e: String| die(&e)))
        })
        .collect();
    let truth: Vec<f64> = rows.iter().map(|r| r.1).collect();
    let mut cols: Vec<(String, Vec<f64>, f64)> = Vec::new(); // name, values, ms/config
    for &w in &widths {
        for &(sm, mm) in &maps {
            let t = Instant::now();
            let v: Vec<f64> = rows
                .par_iter()
                .map(|r| mixlab::search::exact_score_serial(&project(&r.0, w, sm, mm)).0)
                .collect();
            let ms = t.elapsed().as_secs_f64() * 1e3 / rows.len() as f64;
            cols.push((format!("w{w}_{sm:?}_{mm:?}").to_lowercase(), v, ms));
        }
        if a.has("baseline") {
            // equal cost: exact at width w evaluates (w+1)*2^w mixer calls;
            // sampling at 32 bits costs 33 calls per input.
            let n = (((w as u64 + 1) << w) / (bits as u64 + 1)).max(64);
            let t = Instant::now();
            let v: Vec<f64> =
                rows.par_iter().enumerate().map(|(i, r)| sampled_ms(&r.0, n, seed ^ (i as u64 * 7919))).collect();
            let ms = t.elapsed().as_secs_f64() * 1e3 / rows.len() as f64;
            cols.push((format!("sampled_ms{bits}_eqcost_w{w}"), v, ms));
        }
    }
    // groups: each distinct group label, everything, the best half and best tenth overall
    let mut groups: Vec<(String, Vec<usize>)> = Vec::new();
    let mut labels: Vec<String> = rows.iter().map(|r| r.2.clone()).collect();
    labels.sort();
    labels.dedup();
    let all: Vec<usize> = (0..rows.len()).collect();
    groups.push(("all".into(), all.clone()));
    let mut best = all.clone();
    best.sort_by(|&i, &j| truth[i].partial_cmp(&truth[j]).unwrap());
    let mut tenth = best.clone();
    tenth.truncate(rows.len() / 10);
    best.truncate(rows.len() / 2);
    groups.push(("best half".into(), best));
    if rows.len() >= 100 {
        groups.push(("best 10%".into(), tenth));
    }
    if labels.len() > 1 {
        for l in labels {
            groups.push((l.clone(), all.iter().copied().filter(|&i| rows[i].2 == l).collect()));
        }
    }
    print!("{:<28} {:>9}", "predictor", "ms/cfg");
    for (g, idx) in &groups {
        print!(" {:>14}", format!("{} ({})", &g[..g.len().min(9)], idx.len()));
    }
    println!();
    for (name, v, ms) in &cols {
        print!("{name:<28} {ms:>9.2}");
        for (_, idx) in &groups {
            let tt: Vec<f64> = idx.iter().map(|&i| truth[i]).collect();
            let pp: Vec<f64> = idx.iter().map(|&i| v[i]).collect();
            print!(" {:>14}", format!("{:+.3}", spearman(&tt, &pp)));
        }
        println!();
    }
    if let Some(out) = a.get("out") {
        let mut w = BufWriter::new(File::create(out).expect("create"));
        write!(w, "spec,exact_bias,group").unwrap();
        for (n, _, _) in &cols {
            write!(w, ",{n}").unwrap();
        }
        writeln!(w).unwrap();
        for (i, r) in rows.iter().enumerate() {
            write!(w, "{},{:.17},{}", r.0, r.1, r.2).unwrap();
            for (_, v, _) in &cols {
                write!(w, ",{:.10e}", v[i]).unwrap();
            }
            writeln!(w).unwrap();
        }
    }
}

/// Paired-comparison noise experiment.
fn paired_cmd(a: &Args) {
    use mixlab::racing::{describe_move, paired};
    use rayon::prelude::*;
    let bits = a.num("bits", 32) as u32;
    let seed = a.num("seed", 1);
    let base = Xmx::parse(bits, a.get("base").unwrap_or_else(|| die("need --base"))).unwrap_or_else(|e| die(&e));
    let mut rng = Xoshiro256::new(seed ^ 0xabc);
    let others: Vec<Xmx> = if let Some(path) = a.get("others") {
        std::fs::read_to_string(path)
            .expect("read")
            .lines()
            .skip(1)
            .filter(|l| !l.trim().is_empty())
            .map(|l| Xmx::parse(bits, l.split(',').next().unwrap().trim_matches('"')).unwrap_or_else(|e| die(&e)))
            .collect()
    } else if let Some(k) = a.get("random") {
        let k: usize = k.parse().unwrap_or_else(|_| die("bad --random"));
        (0..k).map(|_| mixlab::search::random_config(bits, base.rounds(), &mut rng)).collect()
    } else {
        let k = a.num("neighbours", 24) as usize;
        let mut v = Vec::new();
        while v.len() < k {
            let y = mixlab::search::neighbor(&base, &mut rng);
            if y.to_string() != base.to_string() && !v.iter().any(|z: &Xmx| z.to_string() == y.to_string()) {
                v.push(y);
            }
        }
        v
    };
    let n = a.num("samples", 1 << 20);
    let reps = a.num("reps", 32) as usize;
    let t = Instant::now();
    let st = paired(&base, &others, n, reps, seed);
    eprintln!("sampling done [{:.0}s]", t.elapsed().as_secs_f64());
    let truth: Option<(f64, Vec<f64>)> = (a.has("truth") && bits <= 32).then(|| {
        let t = Instant::now();
        let tb = mixlab::exact::exact_xmx(&base, true).ms();
        let to: Vec<f64> = others.par_iter().map(|x| mixlab::exact::exact_xmx(x, false).ms()).collect();
        eprintln!("exact truth done [{:.0}s]", t.elapsed().as_secs_f64());
        (tb, to)
    });
    println!(
        "base {base}  n=2^{:.0}  reps={reps}   (ms values x1e9; ratio = var_ind/var_crn; noise-dominated sample saving ~sqrt(ratio))",
        (n as f64).log2()
    );
    println!("{:<34} {:>10} {:>10} {:>10} {:>10} {:>8}", "move", "mean dms", "true dms", "sd_ind", "sd_crn", "ratio");
    let mut lines = Vec::new();
    for (i, s) in st.iter().enumerate() {
        let tru = truth.as_ref().map(|(tb, to)| tb - to[i]);
        let mv = if a.has("random") || a.has("others") { others[i].to_string() } else { describe_move(&base, &others[i]) };
        println!(
            "{:<34} {:>10.4} {:>10} {:>10.4} {:>10.4} {:>8.2}",
            &mv[..mv.len().min(34)],
            s.mean * 1e9,
            tru.map(|v| format!("{:.4}", v * 1e9)).unwrap_or("-".into()),
            s.var_ind.sqrt() * 1e9,
            s.var_crn.sqrt() * 1e9,
            s.var_ind / s.var_crn
        );
        lines.push(format!(
            "\"{}\",\"{}\",{:.6e},{},{:.6e},{:.6e},{:.6e}",
            others[i],
            mv,
            s.mean,
            tru.map(|v| format!("{v:.6e}")).unwrap_or_default(),
            s.var_ind,
            s.var_crn,
            s.var_b
        ));
    }
    let mut r: Vec<f64> = st.iter().map(|s| s.var_ind / s.var_crn).collect();
    r.sort_by(|x, y| x.partial_cmp(y).unwrap());
    let gm = (r.iter().map(|x| x.ln()).sum::<f64>() / r.len() as f64).exp();
    println!("variance ratio: min {:.2}  median {:.2}  max {:.2}  geometric mean {:.2}", r[0], r[r.len() / 2], r[r.len() - 1], gm);
    if let Some(out) = a.get("out") {
        let mut w = BufWriter::new(File::create(out).expect("create"));
        writeln!(w, "# base {base} n={n} reps={reps} seed={seed}").unwrap();
        writeln!(w, "other,move,mean_dms,true_dms,var_ind,var_crn,var_b").unwrap();
        for l in lines {
            writeln!(w, "{l}").unwrap();
        }
    }
}

/// Variance of the raw ms estimate under different input designs.
fn design_cmd(a: &Args) {
    use mixlab::racing::{ms_design, Design};
    use mixlab::rng::stream_seed;
    use rayon::prelude::*;
    let bits = a.num("bits", 32) as u32;
    let x = Xmx::parse(bits, a.get("spec").unwrap_or_else(|| die("need --spec"))).unwrap_or_else(|e| die(&e));
    let n = a.num("samples", 1 << 20);
    let reps = a.num("reps", 32) as usize;
    let seed = a.num("seed", 1);
    let k = a.num("k", 8) as u32;
    let truth = (a.has("truth") && bits <= 32).then(|| mixlab::exact::exact_xmx(&x, true).ms());
    println!("{x}  n=2^{:.0} reps={reps}  (ms x1e9; plain-sampling noise floor 1/n = {:.4})", (n as f64).log2(), 1e9 / n as f64);
    if let Some(t) = truth {
        println!("  exact ms = {:.4}", t * 1e9);
    }
    for d in [Design::Plain, Design::LowBits(k), Design::Affine(k)] {
        let v: Vec<f64> = (0..reps).into_par_iter().map(|r| ms_design(&x, n, stream_seed(seed, r as u64), d)).collect();
        let m = v.iter().sum::<f64>() / reps as f64;
        let sd = (v.iter().map(|y| (y - m).powi(2)).sum::<f64>() / (reps - 1) as f64).sqrt();
        println!("  {:<12} mean raw ms {:>10.4}  sd {:>8.4}   theory sd for plain sqrt(2/N)/n = {:.4}", format!("{d:?}"), m * 1e9, sd * 1e9,
            (2.0 / (bits * bits) as f64).sqrt() / n as f64 * 1e9);
    }
}

fn race_cmd(a: &Args) {
    use mixlab::racing::{race, race_search, RaceCfg};
    let bits = a.num("bits", 32) as u32;
    let start = Xmx::parse(bits, a.get("start").unwrap_or_else(|| die("need --start"))).unwrap_or_else(|e| die(&e));
    let cfg = RaceCfg {
        bits,
        n0: a.num("n0", 1 << 14),
        cap: a.num("cap", if bits <= 32 { 1 << 28 } else { 1 << 31 }),
        z: a.get("z").map(|z| z.parse().unwrap_or_else(|_| die("bad --z"))).unwrap_or(3.0),
        verify_samples: match a.get("verify-samples") {
            Some(v) => Some(parse_num(v).unwrap_or_else(|| die("bad --verify-samples"))),
            None if bits <= 32 => None,
            None => Some(1 << 32),
        },
        seed: a.num("seed", 1),
        max_last_shift: a.get("max-s2").map(|v| v.parse().unwrap_or_else(|_| die("bad --max-s2"))),
        fix_low_bits: a.get("fix-low-bits").map(|v| v.parse().unwrap_or_else(|_| die("bad --fix-low-bits"))),
        max_bic_corr: a.get("max-bic-corr").map(|v| v.parse().unwrap_or_else(|_| die("bad --max-bic-corr"))),
        fix_shifts: a.has("fix-shifts"),
        clean_shifts: a.has("clean-shifts"),
        bic_exact: a.has("bic-exact"),
        max_core_corr: a.get("max-core-corr").map(|v| v.parse().unwrap_or_else(|_| die("bad --max-core-corr"))),
    };
    let t = Instant::now();
    if let Some(path) = a.get("candidates") {
        // one race of a fixed candidate list against --start (validation)
        let cands: Vec<Xmx> = std::fs::read_to_string(path)
            .expect("read")
            .lines()
            .skip(1)
            .filter(|l| !l.trim().is_empty() && !l.starts_with('#'))
            .map(|l| Xmx::parse(bits, l.split(',').next().unwrap().trim_matches('"')).unwrap_or_else(|e| die(&e)))
            .collect();
        let inc = if cfg.verify_samples.is_none() { mixlab::exact::exact_xmx(&start, true).ms() } else { die("--candidates needs bits<=32") };
        let r = race(&cfg, inc, 0.0, cands, 1);
        println!("{cfg:?}
incumbent {start} ms={:.6e}", inc);
        println!("{:<34} {:>9} {:>8} {:>12} {:>12}", "candidate", "verdict", "log2 n", "ms_hat", "verified");
        for d in &r.decisions {
            println!(
                "{:<34} {:>9} {:>8.1} {:>12.4e} {:>12}",
                d.cand.to_string(),
                format!("{:?}", d.verdict),
                (d.n as f64).log2(),
                d.ms_hat,
                d.verified_ms.map(|v| format!("{v:.4e}")).unwrap_or("-".into())
            );
        }
        println!(
            "accepted: {}  inputs=2^{:.2}  exact evals={}  [{:.0}s]",
            r.accepted.map(|(x, m)| format!("{x} ms={m:.6e}")).unwrap_or("none".into()),
            (r.inputs as f64).log2(),
            r.exact_evals,
            t.elapsed().as_secs_f64()
        );
        return;
    }
    let out = a.get("out").unwrap_or_else(|| die("need --out"));
    let mut w = BufWriter::new(File::create(out).expect("create output"));
    writeln!(w, "# {cfg:?}").unwrap();
    writeln!(w, "iter,event,config,score,detail").unwrap();
    let (best, score) = race_search(&cfg, start, a.num("iters", 20) as usize, a.num("neighbors", 96) as usize, a.num("patience", 1000) as usize, |line| {
        writeln!(w, "{line}").unwrap();
        w.flush().unwrap();
        eprintln!("[{:>6.0}s] {line}", t.elapsed().as_secs_f64());
    });
    println!("best {best}  score {score:.10}");
}

fn exact_ms(x: &Xmx) -> f64 {
    mixlab::exact::exact_xmx(x, true).ms()
}

/// Racing trajectories against exact truth, for offline threshold validation.
/// Bases come either from an exact first-improvement climb (`--path L`,
/// generated neighbours, exact truth computed here) or from a list with
/// exact_bias (`--list`, `--bases N` incumbents spread over the ranking,
/// candidates = every other list entry).
fn trace_cmd(a: &Args) {
    use mixlab::racing::trace;
    use mixlab::search::neighbor;
    use rayon::prelude::*;
    let bits = a.num("bits", 24) as u32;
    if bits > 32 { die("trace needs bits <= 32 (exact truth)"); }
    let seed = a.num("seed", 1);
    let k = a.num("neighbours", 96) as usize;
    let reps = a.num("reps", 8);
    let n0 = a.num("n0", 1 << 14);
    let cap = a.num("cap", 1 << 28);
    let zmax: f64 = a.get("zmax").map(|z| z.parse().unwrap_or_else(|_| die("bad --zmax"))).unwrap_or(6.0);
    let max_s2: Option<u32> = a.get("max-s2").map(|v| v.parse().unwrap_or_else(|_| die("bad --max-s2")));
    let t = Instant::now();
    // (base, base_ms, candidates with true ms)
    let mut sets: Vec<(Xmx, f64, Vec<(Xmx, f64)>)> = Vec::new();
    let mut rng = Xoshiro256::new(seed ^ 0x7ace);
    let fresh_neighbours = |x: &Xmx, rng: &mut Xoshiro256| -> Vec<Xmx> {
        let mut seen = std::collections::HashSet::from([x.to_string()]);
        let mut v = Vec::new();
        let mut tries = 0usize;
        while v.len() < k {
            tries += 1;
            if tries > k * 1000 {
                die(&format!("only {} distinct neighbours of {x} satisfy --max-s2", v.len()));
            }
            let y = neighbor(x, rng);
            if max_s2.is_some_and(|m| *y.shifts.last().unwrap() > m) { continue; }
            if seen.insert(y.to_string()) { v.push(y); }
        }
        v
    };
    if let Some(path) = a.get("list") {
        let rows: Vec<(Xmx, f64)> = std::fs::read_to_string(path).expect("read list").lines()
            .filter(|l| !l.starts_with('#') && !l.starts_with("spec") && !l.trim().is_empty())
            .map(|l| {
                let mut f = l.split(',');
                let x = Xmx::parse(bits, f.next().unwrap().trim_matches('"')).unwrap_or_else(|e| die(&e));
                let b: f64 = f.next().and_then(|v| v.parse().ok()).unwrap_or_else(|| die("list needs exact_bias"));
                (x, (b / 1000.0).powi(2))
            })
            .collect();
        let mut order: Vec<usize> = (0..rows.len()).collect();
        order.sort_by(|&p, &q| rows[p].1.partial_cmp(&rows[q].1).unwrap());
        let nb = a.num("bases", 3) as usize;
        for j in 0..nb {
            // incumbents at evenly spaced ranks (excluding the extremes)
            let bi = order[(j + 1) * rows.len() / (nb + 1)];
            let cands = rows.iter().enumerate().filter(|(i, _)| *i != bi).map(|(_, r)| r.clone()).collect();
            sets.push((rows[bi].0.clone(), rows[bi].1, cands));
        }
    } else {
        let mut cur = Xmx::parse(bits, a.get("start").unwrap_or_else(|| die("need --start or --list"))).unwrap_or_else(|e| die(&e));
        let mut cur_ms = exact_ms(&cur);
        let steps = a.num("path", 4) as usize;
        let every = a.num("every", 1).max(1) as usize;
        for step in 0..=steps {
            if step % every == 0 || step == steps {
                let cands = fresh_neighbours(&cur, &mut rng);
                let truth: Vec<f64> = cands.par_iter().map(exact_ms).collect();
                let better = truth.iter().filter(|&&m| m < cur_ms).count();
                eprintln!("[{:>5.0}s] base {step}: {cur} bias={:.5} better={better}/{k}", t.elapsed().as_secs_f64(), 1000.0 * cur_ms.sqrt());
                sets.push((cur.clone(), cur_ms, cands.into_iter().zip(truth).collect()));
            }
            if step == steps { break; }
            // exact first-improvement climb to the next base
            let mut moved = false;
            for _ in 0..40 {
                let cands = fresh_neighbours(&cur, &mut rng);
                let truth: Vec<f64> = cands.par_iter().map(exact_ms).collect();
                if let Some((i, &m)) = truth.iter().enumerate().filter(|(_, &m)| m < cur_ms).min_by(|p, q| p.1.partial_cmp(q.1).unwrap()) {
                    cur = cands[i].clone();
                    cur_ms = m;
                    moved = true;
                    break;
                }
            }
            if !moved { eprintln!("climb stalled at step {step}"); break; }
        }
    }
    let out = a.get("out").unwrap_or_else(|| die("need --out"));
    // --resume B:R keeps every row of (base, rep) < (B, R) from an earlier
    // run with identical settings and continues from there. Seeds depend only
    // on (seed, base, rep), so the result matches an uninterrupted run.
    let resume: Option<(usize, u64)> = a.get("resume").map(|v| {
        let (b, r) = v.split_once(':').unwrap_or_else(|| die("--resume needs BASE:REP"));
        (b.parse().unwrap_or_else(|_| die("bad --resume base")), r.parse().unwrap_or_else(|_| die("bad --resume rep")))
    });
    let header = format!("# trace bits={bits} n0={n0} cap={cap} zmax={zmax} reps={reps} seed={seed}");
    let mut kept = String::new();
    if let Some((rb, rr)) = resume {
        let old = std::fs::read_to_string(out).unwrap_or_else(|_| die("--resume: cannot read existing --out"));
        let mut lines = old.lines();
        if lines.next() != Some(header.as_str()) {
            die("--resume: existing file was made with different settings");
        }
        for l in lines {
            let keep = if l.starts_with('#') || l.starts_with("base,") {
                // base headers / done markers: keep those that belong to kept reps
                match l.strip_prefix("# done base ").or_else(|| l.strip_prefix("# base ")) {
                    Some(rest) => {
                        let mut f = rest.split_whitespace();
                        let b: usize = f.next().and_then(|v| v.parse().ok()).unwrap_or(usize::MAX);
                        if l.starts_with("# done") {
                            let r: u64 = f.nth(1).and_then(|v| v.parse().ok()).unwrap_or(u64::MAX);
                            (b, r) < (rb, rr)
                        } else {
                            b < rb || (b == rb && rr > 0)
                        }
                    }
                    None => true,
                }
            } else {
                let mut f = l.split(',');
                let b: usize = f.next().and_then(|v| v.parse().ok()).unwrap_or(usize::MAX);
                let r: u64 = f.next().and_then(|v| v.parse().ok()).unwrap_or(u64::MAX);
                (b, r) < (rb, rr)
            };
            if keep {
                kept.push_str(l);
                kept.push_str("\n");
            }
        }
        eprintln!("resuming at base {rb} rep {rr}");
    }
    // sidecar: every candidate's spec and truth (always rewritten in full)
    {
        let mut sc = BufWriter::new(File::create(format!("{out}.cands.csv")).expect("create sidecar"));
        writeln!(sc, "base,cand,spec,true_ms,inc_spec,inc_ms").unwrap();
        for (b, (base, bms, cands)) in sets.iter().enumerate() {
            for (i, (x, m)) in cands.iter().enumerate() {
                writeln!(sc, "{b},{i},\"{x}\",{m:.6e},\"{base}\",{bms:.6e}").unwrap();
            }
        }
    }
    let mut w = BufWriter::new(File::create(out).expect("create output"));
    writeln!(w, "{header}").unwrap();
    if resume.is_some() {
        w.write_all(kept.as_bytes()).unwrap();
    } else {
        writeln!(w, "base,rep,cand,true_ms,inc_ms,n,ms_hat").unwrap();
    }
    for (b, (base, bms, cands)) in sets.iter().enumerate() {
        let xs: Vec<Xmx> = cands.iter().map(|c| c.0.clone()).collect();
        for r in 0..reps {
            if resume.is_some_and(|start| (b, r) < start) {
                continue;
            }
            if r == 0 {
                writeln!(w, "# base {b} {base} ms={bms:.6e}").unwrap();
            }
            let tr = trace(bits, *bms, &xs, n0, cap, zmax, stream_seed2(seed, b as u64, r), r);
            for p in &tr {
                writeln!(w, "{b},{r},{},{:.6e},{bms:.6e},{},{:.6e}", p.cand, cands[p.cand].1, p.n, p.ms_hat).unwrap();
            }
            writeln!(w, "# done base {b} rep {r}").unwrap();
            w.flush().unwrap();
            let inputs: u64 = tr.iter().fold(std::collections::HashMap::new(), |mut m, p| { m.insert(p.cand, p.n); m }).values().sum();
            eprintln!("[{:>5.0}s] base {b} rep {r}: {} candidates, inputs=2^{:.1}", t.elapsed().as_secs_f64(), xs.len(), (inputs as f64).log2());
        }
    }
}

fn stream_seed2(seed: u64, a: u64, b: u64) -> u64 {
    mixlab::rng::stream_seed(mixlab::rng::stream_seed(seed, a), b)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn baseline_keeps_negative_estimates_distinct() {
        let x = Xmx::parse(16, "[8 a3d3 7 4b2d 9]").unwrap();
        let estimates: Vec<f64> = (0..32).map(|seed| sampled_ms(&x, 1025, seed)).collect();
        let negative: Vec<f64> = estimates.into_iter().filter(|v| *v < 0.0).collect();
        assert!(negative.len() >= 2);
        assert!(negative.windows(2).any(|p| p[0] != p[1]));
    }
}

/// `mixlab forced`: exact output pairs or shortest forced output parities.
fn forced_cmd(a: &Args) {
    use mixlab::forced::{forced_pairs, forced_pairs_rounds, shortest_forced_parities};
    let bits = a.num("bits", 32) as u32;
    let shifts = a.get("shifts");
    let spec = a.get("spec");
    let parity = a.has("parity");
    if shifts.is_some() && spec.is_some() {
        die("choose either --shifts or --spec");
    }
    if parity && (!(2..=64).contains(&bits) || (shifts.is_none() && spec.is_none())) {
        die("--parity needs 2..=64 bits and either --shifts or --spec");
    }
    let schedule = if let Some(t) = shifts {
        let s: Vec<u32> = t
            .split('/')
            .map(|v| v.parse().unwrap_or_else(|_| die(&format!("bad shift {v}"))))
            .collect();
        if s.len() < 2 || s.len() > 5 || s.iter().any(|&v| v == 0 || v >= bits) {
            die("--shifts needs S0/S1[/S2...] (1-4 rounds), each in 1..bits");
        }
        Some((t.to_string(), s))
    } else {
        spec.map(|t| {
            let x = Xmx::parse(bits, t).unwrap_or_else(|e| die(&e));
            (x.to_string(), x.shifts)
        })
    };
    if let Some((t, s)) = schedule {
        if parity {
            let parities = shortest_forced_parities(bits, &s);
            if let Some(first) = parities.first() {
                println!("{t}: shortest forced parity weight {}", first.output_mask.count_ones());
                for p in parities {
                    let output = (0..bits)
                        .filter(|&bit| p.output_mask & (1 << bit) != 0)
                        .map(|bit| bit.to_string())
                        .collect::<Vec<_>>()
                        .join(",");
                    println!("  input {} -> out {output} parity flip {}", p.input, u8::from(p.flips));
                }
            } else {
                println!("{t}: no forced parity from the F39 prefix rule");
            }
            return;
        }
        let pairs = forced_pairs_rounds(bits, &s);
        if pairs.is_empty() {
            println!("{t}: no forced pair");
        }
        for p in pairs {
            println!("{t}: input {} -> out {},{} corr {:+}", p.input, p.out_lo, p.out_hi, p.sign);
        }
    } else {
        println!("template,pairs");
        for s0 in 1..bits {
            for s1 in 1..bits {
                for s2 in 1..=bits / 2 {
                    println!("{s0}/{s1}/{s2},{}", forced_pairs(bits, s0, s1, s2).len());
                }
            }
        }
    }
}
