# mixlab — mixer evaluation & search harness

Rust, multi-threaded (rayon). Builds with `target-cpu=native` (see
`.cargo/config.toml`), so the binary is tuned for this machine.

```
cargo build --release
cargo test --release                 # fast checks (bijection, inverses, 16-bit published values, fast path == generic)
cargo test --release -- --ignored    # slow: exact 32-bit published values, sampled-estimator convergence
```

## Commands

### Batch screening of supplied 32-bit candidates

```
cargo build --release --example screen_list
target/release/examples/screen_list INPUT.csv OUTPUT.csv 22 2401
```

The first input column must be `spec`. This example calls the existing SIMD
sampler and writes signed debiased `sampled_ms`, sample count, seed and runtime.
It resumes by skipping completed specs and rejects changes to the sample budget
or seed. It does not estimate uncertainty or establish improvements; use fresh
samples for selection and `mixlab eval --exact` for final verification.

`analysis/new_core_search.py` uses this wrapper for the reproducible 2026-11-24
small-denominator and shared-low-11-bit core search. Run its `generate`, `screen`,
`exact`, `bounded`, `verify`, `history`, and `summary` stages in order from the repository root.

### Independent spectral seed search

`seed-search` explores multiplier populations independently of the local-neighbour
search. It uses the same evaluator, with a fixed sample budget per candidate.
Build with `cargo build --release --bin seed-search` (ordinary `cargo run` still
defaults to `mixlab`). From `harness/`:

```
target/release/seed-search --source spectral --bits 32 --count 64 --samples p20 --seed 1 --verify 4 --out ../results/spectral32.csv
target/release/seed-search --source random   --bits 32 --count 64 --samples p20 --seed 1 --verify 4 --out ../results/random32.csv
target/release/seed-search --source matched  --bits 32 --count 64 --samples p20 --seed 1 --verify 4 --out ../results/matched32.csv
target/release/seed-search --source mixer    --bits 32 --count 64 --samples p20 --seed 1 --verify 4 --out ../results/mixer32.csv
```

- `spectral`: ordered pairs from Steele–Vigna Tables 4–7; provenance and the
  exact source version are in `data/README.md`. The default uses full-width
  constants (two per word width), with three choices for each shift around
  half-width, hence 108 distinct default candidates.
- `random`: uniform odd multipliers across the full word domain.
- `matched`: random odd multipliers with lengths drawn from the spectral pool,
  to distinguish spectral selection from the effect of multiplier length.
- `mixer`: recombinations of constants from the existing two-round Xmx reference
  mixers, with the same shift grid. This is a seed-pool control, not a replay of
  the original reference functions or the local-search algorithm.

`--min-mult-bits 1` includes shorter table constants at their original word
width; it filters the spectral/mixer pools and the matched lengths, but does
not restrict `random`. `--shifts 15,16,17` sets the common grid (up to nine
distinct shifts). Generation is deterministic, without duplicate configurations;
requests larger than a finite pool fail. No constants are truncated to fit.

Use `--generate-only` to export without evaluating. The first column is a mixer
specification, so generated or screened CSVs feed the existing 32-bit search:

```
target/release/mixlab race --bits 32 --start "[16 21f0aaad 15 735a2d97 15]" --candidates ../results/spectral32.csv --seed 2
```

Screening retains **signed** debiased mean-square scores, approximate standard
errors, seeds and cumulative elapsed seconds. `--verify K` selects the K lowest
screening scores and writes `OUT.csv.verified.csv`: exact enumeration at 32 bits,
fresh samples at 64 bits (`--verify-samples p26` by default). Zero is the default
verification count. Output files are not overwritten. Use different output paths
for different runs. At 64 bits a sampled winner is not an exact record or a
statistically established improvement; screening can miss good candidates.

The commands above equalize candidate counts, sample counts and finalist counts,
not elapsed time. Compare recorded runtime too, and repeat over multiple seeds
before interpreting transfer from spectral quality to mixer quality. Finalists
can then seed ordinary local searches. No carry-state surrogate or alternative
linear-layer architecture is implemented by this command.

```
mixlab refs   [--exact32] [--samples p26] [--extra]       # table of literature mixers
mixlab eval   --name lowbias32 --exact [--extra]
mixlab eval   --bits 32 --spec "[16 21f0aaad 15 735a2d97 15]" --exact
mixlab eval   --bits 64 --spec "[27 3c79ac492ba7b653 33 1c69b3f74ac4ae35 27]" --samples p28
mixlab sweep  --bits 8  --exhaustive --out ../results/sweep8.csv
mixlab sweep  --bits 16 --random 100000 --seed 1 --out ../results/sweep16.csv
mixlab search --bits 32 --start "[16 21f0aaad 15 735a2d97 15]" --iters 40 --seed 1 --out ../results/search32.csv
mixlab search --bits 64 --rounds 2 --iters 100 --final-samples 26 --seed 1 --out ../results/search64.csv
mixlab forced --bits 32 --shifts 14/15/15   # exact output pairs the shifts force for any multipliers (F37)
mixlab forced --bits 32 --spec "[16 4b0332d3 15 549a3597 15]" --parity
mixlab forced --bits 32                    # CSV template,pairs for every template with s2 <= bits/2
```

`p<k>` means 2^k.

### Exact-scoring worker

```
mixlab exact --bits 32 --stream   # one spec per stdin line, one flushed CSV line (spec,bias,max_abs) back
```

The worker prints the CSV header, then answers each spec as it arrives. A
driver keeps one worker for a whole search, so CUDA initialisation and the
NVRTC kernel compile (~3 s per process) happen once. `analysis/triple32_descent.py`
uses it; at three rounds, starting a process per batch cost more than the scoring.

## Metrics

- **bias**: hash-prospector's score, `1000·sqrt(mean_jk diff²)`, where
  `diff = (count_jk − n/2)/(n/2)`. Exact over all 2^bits inputs for widths of
  32 bits or fewer. This reproduces the published 32-bit values to 17 digits.
  hash-prospector's *16-bit* figures leave out the ×1000; this tool always
  includes it.
- **sampled bias**: the unbiased mean-square estimate is
  `(n*raw_ms - 1)/(n-1)`, which can legitimately be negative. Rankings and
  baseline CSV columns (`sampled_ms`, `sampled_ms32_eqcost_w...`) retain that
  signed value. Only the displayed bias uses `1000*sqrt(max(0, ms))`.
  Uncertainty is reported on the mean-square scale. Weighted batch residuals
  estimate the covariance of SAC entries; a Gaussian batch approximation
  estimates the variance of the **pooled** point estimate. All requested
  inputs are used, including batch remainders. This is approximate, not an
  always-valid confidence bound; `eval` needs at least 32 inputs.
- `--extra`:
  - **structured avalanche** reports `ms·n` on counter inputs, on RRC-style
    inputs (reversed, rotated and complemented counters) and on
    low-Hamming-weight inputs. A value near 1 means it looks ideal; much larger
    than 1 means structure is leaking through.
  - **BIC** gives the z-scores of the pairwise correlation between output-bit
    flips. An RMS near 1 is ideal; compare the max against the stated
    expected max.
- `mixlab metrics` (`src/metrics.rs`, 64bit branch): the candidate 64-bit
  scorecard of FINDINGS F57 at any width, one CSV row per spec, all in noise
  units (ideal ≈ 1, a defect grows ∝ n): counter / bit-reversed / high-half
  counter avalanche, adjacent two-bit and additive-difference avalanche, plain
  avalanche, every two-bit flip except the structural j − i = s0 pairs (mean and
  worst), BIC, and the exact `sparse` screen (min NAF density of {m0, 3·m0}
  mod 2^j). Takes about 15–25 s per 32-bit mixer at the defaults and about 2 min per
  64-bit mixer at `--kctr 22 --ntwo p20`.

## Analytic surrogate (`surrogate.rs`)

```
mixlab surrogate --bits 32 --spec "[16 21f0aaad 15 735a2d97 15]" --compare
mixlab surrogate --bits 32 --list ../results/published_2round32.csv --baseline p20 --top 0.5 --out F.csv
mixlab surrogate --bits 16 --random 5000 --baseline p12 --top 0.1
```

- This is a carry-chain differential model (Markov assumption), about 0.05 ms
  per 32-bit configuration.
- It is near-exact for one multiply. For 2-round mixers its absolute values
  collapse to about 10⁻¹¹, so use it **only for ranking**.
- Family-screening performance is tentative. Historical sampling baselines
  clipped negative estimates before ranking and must be recomputed.
- `--hybrid A|B1|B --samples p24` runs the ablation estimators (exact
  difference up to the last multiply, modelled after it). They showed that these approximations missed substantial bias on two
  mixers; they do not rule out every Markov-style model.

## Width scaling (`scale.rs`)

```
mixlab scale --list ../results/published_2round32.csv --widths 12,16,20,24 --baseline --out F.csv
mixlab scale --bits 24 --random 1200 --seed 7 --widths 12,16,20 --baseline --out F.csv
```

- Projects each mixer to smaller widths: shifts with `prop` or `offset`,
  multipliers with `low` or `high` (choose with `--maps offset:low,...`).
- Scores each projection exactly and reports its Spearman ρ against the
  full-width exact bias, per group, for the best half and for the best 10%.
- `--baseline` adds equal-cost sampling of the real mixer.
- `--truth` computes missing full-width exact values.
- **Result:** projection is a poor predictor, and sampling at equal cost wins.
  See `../plan.md`.

## Noise control (`racing.rs`)

```
mixlab paired --bits 32 --base "[16 21f0aaad 15 735a2d97 15]" --neighbours 24 --samples p18 --reps 32 --truth --out F.csv
mixlab design --bits 32 --spec "[16 21f0aaad 15 735a2d97 15]" --samples p20 --reps 24 --k 10
python ../analysis/racing_cost.py F.csv 32 1.1458e-8 3
```

- `paired` measures the variance of ms(A) − ms(B) over replicates, with
  independent inputs and with common inputs, against neighbours of a base
  mixer (or `--random K` configurations, or an `--others` list). `--truth`
  adds exact differences (32 bits or fewer).
- `design` compares i.i.d., low-bit-stratified and affine-subspace input
  designs.
- **Result:** sd(mŝ) ≈ √(2/N)/n for good mixers (N = bits²). Common inputs and
  the tested input designs gave little saving. The historical cost model
  predicted about ×11 from adaptive budgets; this is not a calibrated
  sequential-testing guarantee. See
  `../plan.md`.

## Racing search (`race`, recommended)

```
mixlab race --bits 32 --start "[16 21f0aaad 15 735a2d97 15]" --iters 12 --neighbors 96 --seed 11 --out F.csv
mixlab race --bits 32 --start SPEC --candidates LIST.csv          # one race of a fixed list (validation)
mixlab race --bits 64 --start SPEC --verify-samples p32 --cap p31 --out F.csv
```

Each iteration races K fresh neighbours against the incumbent:
1. Every candidate that is still undecided gets its sample count doubled,
   starting at 2^14.
2. A z-test uses the approximate noise law: sd ≈ √((4·ms/n + 2/n²)/N).
   The nominal `--z` (default 3) becomes `sqrt(z² + 2*ln(K*(L+1)))`,
   allocating Gaussian tail probability across K candidates, L possible
   sampling looks and one verification per candidate. This corrects peeking
   within a race under the model; correlated entries, non-Gaussian tails and
   repeated search iterations still prevent a rigorous overall guarantee.
   Candidates worse by this threshold are dropped; better ones are verified.
3. Candidates still undecided at the cap (2^28 by default) are verified in
   order of their estimate, best first.
4. The first verified improvement is accepted. Unfinished candidates remain
   eligible for later iterations rather than being permanently blacklisted.

Verification is exact for 32 bits or fewer. For 64 bits it is a fresh sample
of `--verify-samples` inputs that must itself win at the adjusted threshold, and the new incumbent
is then re-estimated from another fresh sample.

The log's `detail` column shows how many candidates were dropped and at what
sample count, plus the inputs and exact evaluations spent.

**Historical validation (before review fixes; timings need rerunning):**
- Against the record's 24 known-worse neighbours, all were dropped correctly
  using 2^29.7 inputs, in 54 s (exact scoring takes about 12 min).
- Starting from 0.1076, racing the 57 issue #19 constants found a verified
  better one (0.10734) in 187 s (exact scoring takes about 28 min).

## Search (older, fixed successive halving; can drop the true best on noise)

`search` is a local search with successive halving. Each iteration:
1. Generate K neighbours of the current configuration: change one shift by ±1,
   or flip 1–3 bits of one multiplier.
2. Score them on 2^16, then 2^18, then 2^20, then 2^22 random inputs, keeping
   the best quarter after each round. All candidates in a round use the same
   inputs (common random numbers).
3. Give the finalists an exact evaluation (32-bit or smaller) or a 2^26-sample
   evaluation with a fixed seed (64-bit).
4. Accept a finalist only if it beats the current configuration.

For 64-bit results, re-check any winner with a fresh `--seed` and more
samples before claiming anything.

## Performance (Ryzen 5 5600H, 12 threads)

- Exact 32-bit, 2-round: about 29 s per configuration (AVX2 path, `fast32.rs`).
- Exact 16-bit sweep: about 3,800 configurations per second (20,000 random
  2-round configurations in 5.2 s, parallel across configurations).
- 64-bit sampled, 2³⁰ inputs: about 15 s per mixer on the CPU (2026-11-29
  hardware), about 0.25 s on the GPU (RTX 5080, ~2^32 inputs/s, batched).

### GPU scoring (`gpu.rs`, default)

The GPU is the default backend. Every exact score runs there: `eval --exact`,
`exact --list` (but not `--inverse`), race and search verification, traces,
`paired --truth`, `surrogate --compare` and seed-search verification. So does
race and trace sampling, which batches all live candidates of a round into
one set of launches and generates the same xoshiro256** inputs as
`bias::sampled` on the GPU. This covers 8–32 bits and 64 bits (`sampled64_r*`,
u64 lanes), 1–4 rounds; other mixers stay on the CPU. `mixlab sample --list`
scores a batch of specs this way, all on the same inputs. `mixlab feed` streams
a mixer's output (32 or 64 bits, RRC-style inputs) for PractRand. Search's successive-halving sampling also stays on
the CPU, because it uses a different, unchunked input stream. The switch
lives in `exact.rs`.

- With no flag, the GPU is used if it can be initialised. Otherwise one note
  is printed and everything runs on the CPU.
- `--gpu` requires the GPU and fails at startup without it.
- `--cpu` never uses it.
- `seed-search` takes the same flags.

Both backends give identical counts, so results and logs do not depend on the
backend. The CUDA kernels (`gpu_kernel.cu`) use the same counting scheme as
`fast32.rs` and are compiled at runtime by NVRTC. The GPU needs an NVIDIA
driver and the CUDA 13.x Toolkit with its NVRTC DLL on PATH. Building needs
neither, and `--no-default-features` drops the `gpu` feature entirely.
`cargo test --release --test gpu` checks that the exact and sampled counts
equal the CPU's.

Full-domain 32-bit exact scores use a pair-symmetric kernel (`exact_pair_r*`).
Flipping input bit j gives the same output difference from x and from
x ^ 2^j, so each pair is counted once and doubled. The partner's output is
already in registers for bits 0-3 and one warp shuffle away for bits 12-16.
For the other bits, inputs with bit j set are skipped, and the skip is
uniform across each warp. Partial ranges (`counts_range`) keep the plain
kernel, and the tests check that both give identical counts. On the RTX 5080
the pair kernel scores in 0.052 s (3 rounds) or 0.044 s (2 rounds), against
0.126 s and 0.106 s for the plain kernel (2.4x). Knock-out timings of the
3-round kernel (2026-11-27) put about 40% of its time in counting, 30% in the
flipped-input mixer evaluations and 9% in the unflipped ones.
`cargo run --release --example gpu_bench KERNEL.cu SPEC` times a kernel variant
against production and fails unless its counts match bit for bit.

Measured on the laptop RTX 3050 (CUDA 13.0) against the 5600H CPU path, with
the machine otherwise idle:
- Exact 32-bit, 2-round scores take about 0.9 s per configuration in
  `exact --list` (18 configurations in 16.2 s). The CPU takes 14.2 s for one
  `eval --exact`, or 19 s per configuration in a list (6 in 114.9 s).
- Whole runs (3 iterations, 32 neighbours, seed 11, from
  `[16 21f0aaad 15 735a2d97 15]`) give logs identical to `--cpu`. `race`
  takes 12 s against 171 s (14×); with only exact scoring on the GPU it took
  31 s. `search` takes 9 s against 102 s (11×). A GPU race now spends most of
  its time on exact verification.

The hybrid B estimator computes joint carry correlations in O(bits) per
sample using `Cov(c_k, c_{k+s}) = 2^-s Var(c_k)`, with stack storage for carry
marginals. Previously it replayed the carry chain per output bit and allocated
a vector per sample. In a local release-build comparison (three runs each),
the command below improved from a median 1.07 s to 0.12 s (about 9×), with
identical displayed scores. Timings depend on the machine; floating-point
rounding can differ. Exhaustive 2–8-bit addition validates the joint model.

```
mixlab surrogate --bits 32 --spec "[16 21f0aaad 15 735a2d97 15]" --hybrid B --samples p16
```
