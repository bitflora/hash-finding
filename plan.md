> **Review correction (2026-11-19):** This is a historical experiment log.
> Exact scores remain valid, but old baseline correlations, uncertainty bars,
> search timings and categorical conclusions are superseded by the corrections
> in `FINDINGS.md` and `results/REVIEW_STATUS.md`. The universal single-bit parity
> claim needs shift conditions; the entire mixer is not a T-function; tested
> surrogate failures do not rule out every Markov model.

# Plan: Searching for better integer mixer constants (`mixing-functions/`)

## Context
New line of research (the folder is currently empty). The topic is the small "finalizer" functions used in hash tables and PRNGs (for example the MurmurHash3 fmix, SplitMix64/Stafford Mix13, lowbias32 and triple32). They are built from a few xorshift and multiply steps, and their quality depends heavily on the constants chosen. Hobbyists have done almost all the work, and improvements keep coming (the most recent is TheIronBorn's 0.1076 to 0.10704 two-round 32-bit constants). The 64-bit space is especially under-explored because exact evaluation is impossible there. The goal is to (1) record the literature, (2) build a fast, reproducible evaluation harness, (3) look for better constants, and especially for *why* some constants are good, and (4) give a plain-language explainer.

## Key sources (to go in `mixing-functions/sources.md`)
- skeeto, *Prospecting for Hash Functions* (2018), https://nullprogram.com/blog/2018/07/31/ and the repo github.com/skeeto/hash-prospector. Defines the bias metric. Baselines: lowbias32 0.1735, triple32 0.0209 (about the random-permutation floor).
- hash-prospector issue #19 (TheIronBorn): best known two-round constants `[16 21f0aaad 15 d35a2d97 15]`, bias 0.1076, later 0.10704. Found by a metaheuristic, then an exact search around the best points.
- hash-prospector issue #28: the lowest-bias function is *not* always best on PractRand/RRC. Bias alone is not enough.
- David Stafford, *Better Bit Mixing* (2011), zimbry.blogspot.com/2011/09/better-bit-mixing-improving-on.html. Mix01–Mix14; Mix13 = SplitMix64's finalizer.
- Pelle Evensen, *Mostly Mangling* blog: rrmxmx (2018), Moremur (2019-12), NASAM (2020-01), and the RRC-64-xx-TF2-0.94 test methodology (counters fed in reversed, rotated and complemented forms, scored with PractRand).
- Jon Kågström (Maiga): mx3, *The construction of bit mixers*, *Tuning bit mixers* (jonkagstrom.com). Uses stack-machine program search for mixer structures.
- Steele & Vigna, *LXM* paper (vigna.di.unimi.it/ftp/papers/LXM.pdf). Compares the Stafford, Lea and degski mixers.
- Webster & Tavares (CRYPTO '85): the Strict Avalanche Criterion (SAC). Bit Independence Criterion (BIC).
- SMHasher / SMHasher3 (rurban, Frank Wojcik): broader hash test suites.

## Layman explainer (to be written to `mixing-functions/README.md`)
**What a mixer is for.** Computers often need to turn a number like 1, 2, 3… into something that *looks* random, for example to spread items evenly across a hash table or to produce random numbers from a counter. A mixer is a tiny recipe that scrambles a number's bits so that similar inputs give wildly different outputs.

**The recipe.** It alternates two cheap steps. *Xorshift* folds the top half of the number onto the bottom half, so information flows downward. *Multiply by a large odd constant* pushes information upward, because each bit affects every bit above it. Alternate them two or three times and every input bit ends up affecting every output bit. Both steps can be undone, so no two inputs ever collide. The only free choices are the shift amounts and the multipliers, and those "magic numbers" are what people search for.

**How quality is judged (avalanche).** Flip one input bit. In an ideal mixer each output bit then flips exactly half the time, like a fair coin, independently of the others. Measure how far each of the 32×32 (or 64×64) "flip input bit i → output bit j changes" probabilities strays from 50%, and combine those deviations into a single *bias* score. Lower is better. A truly random scrambler still scores about 0.02 at 32 bits, just from chance, so that is the floor.

**Why it's hard.** There are about 2³¹ choices for each 32-bit multiplier and about 2⁶³ for each 64-bit one, so the space can't be fully explored. At 32 bits you can test *all* 4 billion inputs exactly in seconds. At 64 bits you can only sample, so scores are noisy, and noise can make a mediocre candidate look like a winner. A good bias score also doesn't guarantee the output passes tougher randomness test suites (PractRand), so you need several yardsticks.

**Why it matters.** These functions run trillions of times a day inside Java, Zig, Rust crates, game engines and databases. A better constant costs nothing to adopt, because the speed is identical and only the quality improves.

## Research directions (most promising first)
1. **Small-width "model organisms."** Each *single configuration* can be evaluated exactly at 8–24 bits. The *whole* two-round space can only be covered at 8 bits (7³·128² ≈ 5.6M configs); at 16 bits it has 15³·2³⁰ ≈ 3.6·10¹² configs, so use large random samples plus exhaustive slices (for example, one multiplier fixed). *(Revised 2026-11-18: the 16-bit space was originally assumed to be enumerable.)* Find out which properties of good multipliers predict low bias: popcount, bit-run structure, spectral-test figure of merit, how the multiplier interacts with the shift amounts, and the sign of the multiplicative inverse. Then check whether those predictors carry over to 32 and 64 bits. This is the most *understudied* angle, since prior work has been black-box search.
2. **Beat the 32-bit two-round record (0.10704).** Use the predictors from (1) to choose where to start, then run a noise-aware local search (cheap sampled estimate, *racing* or successive halving to discard weak candidates, exact 2³² evaluation for finalists).
3. **64-bit two-round and three-round constants.** The space is barely mapped beyond Murmur, Stafford, Moremur and NASAM. Use sampled bias with confidence intervals and successive halving, plus a sparse-input (low-Hamming-weight and counter) avalanche test that catches the failures Evensen's RRC exposes.
4. **Multi-objective view.** Trace the Pareto frontier of bias versus higher-order avalanche (2-bit flips) versus BIC versus the PractRand failure length. Report it as a front, not a single winner, which addresses issue #28.
5. (Stretch) **Alternative cheap operations.** Examples: rotate-xor, `x ^ (x >> a) ^ (x >> b)`, multiply-high folding (mum) and 32-bit sub-lane multiplies. Also try GPU evaluation on the RTX 3050 via wgpu or CUDA.

## Deliverables / layout
- `README.md`: the layman explainer, the current best-known table and a summary of findings.
- `sources.md`: annotated bibliography (above).
- `plan.md`: this research plan and a log of experiments.
- `harness/`: Rust crate (cargo is installed; no C compiler is present). Uses `rayon` across 12 threads.
  - `mixers.rs`: generic parametrised `xmx…` mixers for widths 16/32/64, plus known reference mixers.
  - `bias.rs`: exact bias (full domain, 32-bit and below) and sampled bias with standard error. Uses the same formula as hash-prospector so numbers are comparable.
  - `extra.rs`: BIC, 2-bit-flip avalanche, sparse-input/counter avalanche.
  - `search.rs`: exhaustive (16-bit), random-restart hill climbing / simulated annealing with racing (32/64-bit).
  - CLI: `eval`, `search`, `sweep16`; results written as CSV/JSON to `results/`.
- `analysis/`: Python notebooks or scripts that read `results/` and fit the predictors for direction (1).
- PractRand (download the source and build it) is optional and needs the user's OK. A compiler (MSYS2/MinGW or WSL) would be needed. Deferred until stage 3.

## Execution steps
1. Create the folder, `README.md` (explainer), `sources.md` and `plan.md`.
2. Build the harness. **Validate first** by reproducing the published numbers: lowbias32 ≈ 0.1735, triple32 ≈ 0.0209, TheIronBorn ≈ 0.1076, and the Murmur3 fmix32 value from the README. If these don't match, nothing downstream can be trusted.
3. Run the 64-bit references (fmix64, Mix13, Moremur, rrmxmx, NASAM, mx3) under the sampled metric to establish baselines with error bars.
4. Run the exhaustive 16-bit sweep, then the predictor analysis (direction 1).
5. Run a guided 32-bit search (direction 2), followed by an exact re-evaluation of the top candidates.
6. Run the 64-bit search (direction 3) and the Pareto report (direction 4).
7. Write up findings in the README.

## Verification
- `cargo test`: unit tests check that every mixer is a bijection (16-bit exhaustive, invertibility via explicit inverse functions) and that the bias of known functions matches published values to 4 significant figures.
- The sampled-estimator test checks that the sampled bias of triple32 converges to the exact value as the sample count increases.
- Any "new record" claim needs exact evaluation (32-bit) or ≥2³⁰ samples with a non-overlapping confidence interval (64-bit). Every run must record its seed.

## Experiment log

### 2026-11-18: Harness built and validated
- `harness/` (Rust, `mixlab`). It reproduces the hash-prospector exact
  32-bit bias for lowbias32, both TheIronBorn functions, prospector32 and
  triple32 to 17 significant digits. It also reproduces the 16-bit values
  (hp16 omits the ×1000 factor).
- Exact 32-bit 2-round evaluation takes about 29 s (AVX2 path). The first
  scalar version took 187 s.
- Bug found and fixed: structured-input avalanche double-counted pairs when
  both x and x⊕e_j were in the input set, which inflated the baseline to
  about 1.5. Inputs are now canonicalised to unique pairs, and the baseline
  is about 1.0.

### 2026-11-18: Reference table (`results/refs.txt`, seed 1, 64-bit at 2³⁰ samples)
See the README table. Key points:
- Only fmix64 (0.0183 ± 0.0024) and Moremur (0.0139 ± 0.0041) are
  measurably biased at 2³⁰ samples. The rest are consistent with 0, so
  sampled avalanche bias can't rank good 64-bit mixers.
- BIC exposes perfectly correlated output-bit pairs (|z| = √n) in
  lowbias32, prospector32, fmix32, both 16-bit references and Stafford
  Mix13.

### 2026-11-18: Structural parity weakness of 2-round xmx (constant-independent)
- Derivation: multiply is a T-function; bit s1 of z = m·u depends on
  u_{s1} only linearly. So y_0 = z_0 ⊕ z_{s1} always flips when u_{s1}
  flips, and so does w_0 (an odd multiply preserves bit 0). The final
  xorshift then gives w_0 = XOR of output bits {0, s2, 2·s2, …}.
- Input bits that flip only u_{s1}: x_{s1} (when s1 < s0) and x_{s0+s1}
  (when it is < bits).
- Verified: 100.00% over 20k random inputs for lowbias32 (out 0,16), for
  TheIronBorn 0.10704 (out 0,15,30), and for random constants.
- Implication: 2-round constant searches can't fix this. Searches aimed at
  PRNG-grade quality should target ≥3 rounds or rotation-augmented forms.

### 2026-11-18: Analytic carry-chain surrogate (`harness/src/surrogate.rs`)
**Model.** For each input bit, propagate per-bit flip correlations
c = 1 − 2p:
- Xorshift: piling-up rule.
- Multiply: convert to an additive difference with random signs, then build
  D = m·a from signed shifted copies of m. Get the output XOR difference from
  the exact 2-state carry chain of (z + D) ⊕ z with z taken as uniform.
- Round 1 enumerates the sign patterns of D exactly. Later rounds assume
  independent bits (the Markov assumption).
- All arithmetic is in the correlation domain, to avoid cancellation near
  p = ½.
- Cost: about 0.05 ms per 32-bit configuration and 0.3 ms per 64-bit one.

**Results.**
1. **A single multiply is modelled almost exactly.** Per-entry Pearson
   correlation with the exact matrix is 0.997 for `[16 21f0aaad 15]`, and the
   model reproduces the deterministic entries. There is a regression test.
2. **Absolute bias collapses for 2-round mixers.** The model predicts about
   10⁻¹¹ against an exact 0.107. The independence assumption between rounds
   discards everything that causes the bias. **So the avalanche bias of good
   2-round mixers comes almost entirely from correlations between bits of the
   intermediate difference, and from the dependence between value and
   difference, not from how well single bits diffuse.**
3. **Ranking power (Spearman ρ against exact):**

   | set | n | surrogate | sampling 2²⁰ (≈600× the cost) | sampling 2¹¹ (≈equal cost) |
   |---|---|---|---|---|
   | published 2-round 32-bit, all | 116 | 0.44 | 0.35 | 0.06 |
   | published, best half | 58 | 0.68 | 0.26 | −0.40 |
   | record's single-bit neighbours (issue #19) | 37 | 0.25 | −0.07 | — |
   | 450c2d35 family | 14 | −0.29 | −0.30 | — |
   | README list (diverse) | 62 | 0.15 | 0.27 | — |
   | random 16-bit configs, all / best 10% | 5000 / 500 | 0.78 / 0.31 | 1.00 / 0.99 (2¹²) | — |

   The surrogate separates **families** (different shifts or multiplier
   lineages) much better than sampling at equal cost. It is **weak within a
   family**, and it gives identical scores to constants that differ only in
   the high bits of the last multiplier. At 16 bits, sampling is cheap and
   nearly exact, so the surrogate isn't needed there.
4. **Method error caught and fixed:** an early breakdown used CSV values
   printed with 10 fixed decimals. That created ties, which were broken by
   row order, and the list was sorted by the true answer. This inflated the
   within-family ρ to 0.6–1.0. The CSV now uses `%e`, and the analysis uses
   average ranks for ties. The table above is the corrected one.

**Verdict.** Useful as a cheap, noise-free *coarse screen*: pick shift
triples and multiplier families before spending exact or sampled compute. It
is not a replacement for fine ranking. To improve it, keep second-order
(pairwise) difference correlations between rounds, or treat the low bits of
the difference exactly (T-function window).

### 2026-11-18: Second-order surrogate: ablation of where 2-round bias lives
**Why ablate instead of building a pairwise model directly:** a
pairwise-correlation model isn't closed under xorshift. One bit of
Δ ⊕ (Δ >> s) already needs 4-point correlations. So
`surrogate::hybrid_matrix` keeps the difference *exact* up to the last
multiply, taken from sampled input pairs, and models only the rest:
- **A**: exact XOR difference Δy before the last multiply, then the
  independent-bit model.
- **B1**: exact additive difference D = m·(y′ − y), then the exact carry chain
  with w uniform and independent of D. The final xorshift uses the piling-up
  rule.
- **B**: like B1, with the final xorshift parity taken jointly from the carry
  chain. (B and B1 differ by < 10⁻⁵: carries decorrelate within a few bits.)

**Sanity check:** on 1-round `[16 21f0aaad 15]`, A and B both match the exact
table (per-entry Pearson 0.997).

**Results:** exact 2-round bias recovered, as a fraction of the exact
mean-square, with scores in brackets. A used 2¹⁸ samples per row and B1 used
2²⁴, both debiased.

| variant | record [16 21f0aaad 15 735a2d97 15] = 0.10704 | lowbias32 = 0.17353 |
|---|---|---|
| Markov surrogate | ≈0% (≈10⁻¹¹) | ≈0% |
| A: exact Δy | 0.8% (0.0097) | 2.2% (0.0258) |
| B1: exact D, w ⟂ D | 21% (0.049 ± ~0.006) | 54% (0.128) |

**Conclusions:**
1. Keeping all correlations *across the round boundary* (A) recovers almost
   none of the bias. This tested cross-round approximation failed on the two examined mixers. The bias
   depends on the joint bit structure of the signed sum D (a sum of about n/2
   signed shifted copies of m), which takes ~2^{n/2} sign patterns to
   represent exactly.
2. Even with D exact, assuming the value w is independent of D (B1) loses
   46–79% of the bias. The rest comes from dependence between the actual
   values and the differences, which every Markov-style analysis assumes away.
3. As an estimator, B gives almost no variance reduction: the per-sample
   variance is about 0.21, against 0.25 for plain sampling. So it is no
   shortcut for 64-bit evaluation either.
4. **Overall:** the avalanche bias of good 2-round xmx mixers is a "global"
   property. The tested Markov approximations did not predict it quantitatively;
   broader impossibility claims are not supported by these experiments. For quantitative work at 64 bits, sampling
   (with noise control) or exact evaluation at reduced width are the remaining
   options. The first-order surrogate is still useful as a cheap family-level
   screen.

### 2026-11-19: Width-scaling study (`harness/src/scale.rs`, `mixlab scale`)
**Question.** Can exact evaluation of a *shrunken* copy of a mixer (cheap)
rank candidates for the full-width mixer (expensive, or impossible at 64
bits)?

**Projection** from width b to w:
- Shifts: `prop` s·w/b rounded, or `offset` w/2 + (s − b/2), which keeps
  15/16/17 distinct.
- Multipliers: `low` m mod 2^w, or `high` the leading w bits. Both forced odd.
- All four combinations were tested.

**Baseline:** sampling the real full-width mixer at **equal cost**, meaning the
same number of mixer calls. Exact at width w costs (w+1)·2^w calls; sampling
costs b+1 calls per input.

**Results (Spearman ρ against the exact full-width bias).** Data are in
`results/scale_published32.csv` and `results/scale_random24.csv`.

| set | best projection (w = target − 4) | best projection, other widths | equal-cost sampling |
|---|---|---|---|
| 116 published 32-bit, all | 0.57 (w24 offset:low) | −0.56 … +0.41 at w12–20, sign flips between widths | **0.88** (2^23.6) |
| published, best half | −0.17 (w24) | −0.65 … +0.52 | **0.58** |
| 1200 random 24-bit (shifts 9–15), all | 0.85 (w20 prop:low) | 0.60 (w12), 0.74 (w16) | **1.00** (from w16 cost) |
| random 24-bit, best 10% | 0.38 (w20 offset:low) | 0.30 (w12), 0.32 (w16) | 0.25 / **0.94** / **1.00** (w12/16/20 cost) |

**Conclusions:**
1. **Projection doesn't work as a predictor.** Even a 4-bit gap keeps only
   ρ ≈ 0.35–0.38 among good configurations. For published 32-bit
   constants, the ranking is unstable from one width to the next (ρ goes from
   −0.38 at w20 to +0.57 at w24 on the same set). That instability is the
   signature of an unrelated function, not a coarse version of the same one.
   Mapping the low bits of the multiplier beats mapping its leading bits.
2. **Noise floor isn't the reason.** The projected mixers score 20–150× above
   the 1/2^w random floor. They have strong structural defects of their own,
   which don't track the full-width mixer's defects. Avalanche bias depends on
   the exact constant at the exact width.
3. **Sampling the real mixer wins at equal cost, and also at equal wall time.**
   At 24 bits, 2^16-equivalent sampling (0.9 ms) already beats the
   20-bit projection (4.5 ms).
4. **For 64 bits:** use noisy-but-unbiased sampling with successive halving
   and common random numbers (the existing `search`). Don't use small-width
   proxies. The within-family 32-bit run (record neighbours, about 33 min) was
   skipped: projections of single-bit multiplier changes are often identical
   under `low`/`high`, so they can only tie or do worse.

### 2026-11-19: Noise control for sampled comparisons (`racing.rs`, `mixlab paired` / `design`)
**Question.** If we have to sample, how cheaply can "is candidate B better
than A?" be settled?

**Noise law (verified).** With N = bits² matrix entries and n i.i.d. inputs,
the debiased mean-square estimate has

  Var(mŝ) ≈ (4·ms/n + 2/n²) / N.

For good mixers the 2/n² term (the fluctuation of the noise floor itself)
dominates up to n ≈ 1/(2·ms): about 2^25.6 at 32 bits for the record and
about 2^31 at 64 bits for Moremur. So in practice **sd(mŝ) ≈ √(2/N)/n**. The
noise falls as 1/n, not 1/√n. The measured sd matches this formula within
replicate error at 32 bits (2^18, 2^20, 2^22) and at 64 bits (2^24).

**Variance-reduction tricks tried:**

| trick | variance saving |
|---|---|
| common random numbers (same inputs for A and B), 24 neighbours of the 32-bit record | ×1.09 (geometric mean; range 0.5–2.0) |
| the same, 16 neighbours of Moremur (64-bit, 2^24, 8 reps) | ×1.20 (range 0.4–3.6, noisy) |
| stratified low bits (blocks over all 2^10 low-bit values) | **worse**: biased mean, sd ×1.0–1.5 |
| random affine subspaces of dimension 10 (Gray-code walk) | ×1.0–1.4 (≈ none) |

The flip events of two different mixers on the same input are effectively
independent, even for single-bit neighbours, and so are the flip events within
a structured input block. **No black-box input design beats i.i.d. sampling
here.** The noise-floor fluctuation is a hard limit.

**Sample counts needed.** Two mixers differing by Δms need about
n ≈ z·2/(bits·|Δms|) inputs each to decide at z σ. For the record's 24
neighbours, with exact truths computed (all 24 are worse, confirming a local
optimum), at z = 3:
- Required n ranges from 2^17.2 (s2−1) to 2^29.0 (s0−1, only 1.1% worse in ms).
  3, 15 and 23 of the 24 are decided within 2^20, 2^24 and 2^28 inputs
  respectively.
- **Sequential testing** (stop each comparison as soon as it is decided):
  2^30.2 inputs in total, against 2^33.6 for a fixed budget that resolves the
  hardest case. That is a **×10.9 saving**, and about 85× fewer inputs than
  exact evaluation of all 24 (24·2^32).
- Moremur (ms ≈ 1.9·10⁻¹⁰) needs about 2^29 inputs just to show its *own*
  bias is nonzero at 3σ. Neighbour gaps of 10⁻¹⁰ to 10⁻¹¹ need 2^30 to 2^33 per
  comparison: about 1.5–13 min each on this machine.

**Consequences for the search:**
1. The current successive halving (2^16 → 2^22, keep the best quarter) works
   inside the noise for most good neighbours. At 2^22 only about half of the
   record's neighbours are distinguishable from it. So it can drop the true
   best candidate on noise. It should be replaced by **sequential racing
   against the incumbent**: a z-test after each doubling of n, drop when worse
   at z σ, promote when better, with a cap.
2. At 64 bits, 2-round avalanche bias sits close to the measurement floor.
   A local search is feasible but slow, about hours per accepted step. The
   2-round 64-bit objective is nearly saturated, so for 64 bits the extra
   metrics (structured inputs, BIC) may discriminate more than bias does.

Cost model: `analysis/racing_cost.py`. Data: `results/paired32_record_n18.*`
and `results/paired64_moremur_n24.*`.

### 2026-11-19: Sequential racing search (`racing::race_search`, `mixlab race`)
**Prior work.** Maron and Moore described statistical racing for model
selection at NIPS 1993. The method drops candidates as evidence accumulates
and spends more computation on close comparisons. Birattari et al. extended
the approach to algorithm configuration with F-Race at GECCO 2002.
[Maron and Moore, *Hoeffding Races* (1993)](https://papers.neurips.cc/paper_files/paper/1993/hash/02a32ad2669e6fe298e607fe7cc0e1a0-Abstract.html) ·
[Birattari et al., *A Racing Algorithm for Configuring Metaheuristics* (2002)](https://eden.dei.uc.pt/~paquete/papers/gecco2002.pdf)

**Design.** Each iteration races K = 96 fresh neighbours against the
incumbent:
- Undecided candidates have their sample count doubled each round,
  starting at 2^14.
- A z = 3 test against the noise law decides each one: drop it if worse,
  verify it exactly if better.
- Candidates still undecided at the 2^28 cap are verified exactly, best
  estimate first.
- The first exactly verified improvement is accepted.

**Validation:**
- The record's 24 neighbours, all known worse: all dropped correctly in
  2^29.7 inputs and 54 s, against about 12 min exact.
- Starting from 0.1076 and racing the 57 issue #19 constants: it found a
  verified better one (`f35a2d97`, 0.10734) in 187 s, against about 28 min
  exact.

**Runs** (12 iterations each, z = 3, cap 2^28; all reported scores are exact):

| start | result | time | notes |
|---|---|---|---|
| record [16 21f0aaad 15 735a2d97 15] 0.10704 | no improvement | 20 min | 1,152 random 1–3-step neighbours raced; 1,132 dropped by sampling (median at 2^23), 20 exact checks. No improvement found in this sampled neighborhood. |
| lowbias32 [16 7feb352d 15 846ca68b 16] 0.17353 | **[16 93f3352d 15 042cb68b 16] 0.14182** | 31 min | 10 of 12 iterations improved |
| arbitrary [16 2b9e1a3f 15 9d2c5689 16] 1.7233 | [16 3d9e1b2d 14 8d0c9299 16] 0.15338 | 16.5 min | every iteration improved |
| *old fixed-halving `search` from lowbias32* (20 iterations) | [16 7f8f352d 15 dc6ca64b 16] 0.14919 | 27.5 min | stalled from iteration 7 to 15 at 0.1495 |

**Comparison at about 27 min from lowbias32:** racing reached 0.1423 and the
old search 0.1492. The old search's long stall fits the predicted failure:
it drops close competitors on noise at 2^16–2^22. This is one run each, so
the comparison is indicative, not conclusive.

**Assessment.** Racing is now the default way to search: it decides most
neighbours at 2^20–2^24 and spends exact evaluations only on genuinely close
calls. Neither run gets near the record. *(Corrected 2026-11-19.)* 0.14182 beats every
entry in the hash-prospector README list, whose best is
[15 d168aaad 15 af723597 15] at 0.15984. It does not beat the issue #19
families: the record family at 0.10704, 450c2d35/caf649a9 at 0.12243 and
d30332d3/c865c965 at 0.12786. Beating
0.10704 would need either other families or larger neighbourhoods, for
example simultaneous shift and multiplier moves.

### 2026-11-19: Long racing runs from distinct families (`analysis/run_family_races.sh`)
Setup: 25 iterations, 96 neighbours per iteration, stop after 6 iterations
without improvement, z = 3, cap 2^28. The script is resumable. Total wall time
about 2.3 h. All scores are exact; the two headline results were re-checked
with `mixlab eval --exact`.

| family (start) | start bias | result | iterations / time |
|---|---|---|---|
| README best [15 d168aaad 15 af723597 15] | 0.15984 | **[16 7870aaad 15 be523597 15] 0.11527** | 25 / 73 min, **still improving at the iteration cap** |
| #19 [16 450c2d35 15 caf649a9 16] | 0.12243 | [16 450c2d35 15 8af649a9 16] 0.12122 | 8 / 14 min (stopped by patience) |
| #19 [16 d30332d3 15 c865c965 15] | 0.12786 | no improvement | 7 / 13 min (stopped by patience) |
| README [17 9e485565 16 ef1d6b47 16] | 0.16143 | [17 19085565 16 af1d6b47 16] 0.14014 | 12 / 20 min (stopped by patience) |
| our lowbias32 descendant | 0.14182 | [16 81e3352d 15 042cb68b 16] 0.13873 | 10 / 18 min (stopped by patience) |

**Findings:**
1. **[16 7870aaad 15 be523597 15] = 0.11527 is the best 2-round 32-bit mixer
   we know of outside the record's own `21f0aaad/735a2d97` lineage.** That
   lineage holds 0.10704–0.1133. This mixer beats the best other published
   families: 450c at 0.1224 and d303 at 0.1279.
   - Extra metrics: structured avalanche counter 0.90, RRC 1.05, low-weight
     1.05 (all ideal).
   - BIC max |z| = 86.64, at input 17 → outputs (2, 17), corr +0.3384.
     This is *identical* to the record's and to 0.1076's worst entry (same
     sampling seed), which supports the low-bit-core idea below.
     *(Corrected: an earlier note said the record has 256; that value belongs
     to lowbias32 and others.)*
2. **The search converged on familiar low bits.** It started from d168aaad,
   which already ends in `aaad` like the record's 21f0aaad, and the second
   multiplier drifted to end in `…3597`, close to the record's `…2d97`.
   Multiplication is a T-function, but right shifts make this inference
   invalid for the full mixer; fixed low multiplier bits do not fix low outputs. This suggests a shared "good low-bit core" that the high
   bits then tune. Worth testing directly: fix the low 16 bits and search the
   high bits.
3. The 450c and d303 families are tight local optima under 1–3-bit moves, like
   the record. The search makes big gains only from starting points that
   weren't already locally optimised: README entries, which came from
   hash-prospector's own noisy search.

### Next candidates (not started)
- Continue the d168 → 7870aaad run (it was still improving), then a
  low-bit-core experiment: fix the low 16 bits of both multipliers to
  aaad/…97 patterns and race over the high bits.
- 64-bit racing search (verification by a 2^32 fresh sample; hours per run).
- Spectral-test and NAF-weight features versus exact bias over a large
  random 16-bit sweep.
- Automatic structural screen (T-function window analysis) for any
  candidate design.

### 2026-11-19: Continuation of the 7870aaad run (corrected racing code)
- Start: [16 7870aaad 15 be523597 15], 0.11527.
- Settings: 96 neighbours per iteration, nominal z = 3, adjusted for multiple
  looks to about 4.9; cap 2^28; patience 6; seed 124.
- **Result: no improvement.** Over 6 iterations (22 min), 576 random
  1–3-step neighbours were raced. 553 were dropped by sampling, with the
  median drop at 2^24 (one doubling later than the uncorrected runs' 2^23,
  as expected from the stricter threshold). 23 needed exact checks, and all
  were worse. Log: `results/family_races/famd168_cont.log`.
- **Interpretation (exploratory):** the earlier run's last gains were large
  (0.1236 → 0.1187 → 0.1153 in iterations 22–25), but no further 1–3-bit move
  in this sample improves on it. This is *not* proof of a local optimum:
  only a random subset of the neighbourhood was tried, and the
  false-elimination rate is still unmeasured. Larger moves (4–6-bit flips,
  combined shift and multiplier moves) and the racing validation are the
  next tests.

### 2026-11-20: Racing validation against exact truth (`mixlab trace`, `analysis/race_validation.py`)
- New `trace` command. It records every candidate's estimate after each
  doubling and stops a candidate only at |gap| > 6 sd or at the cap. Policies
  can then be scored offline.
  - `--resume B:R` gives byte-identical output to an uninterrupted run
    (tested).
  - `--max-s2` filters generated neighbours.
  - A `.cands.csv` sidecar records each candidate's spec.
- **24 bits** (`trace24_{a,b}`): 32 races × 96 neighbours, looks from 2^10 to
  2^24.
  - The exact climbs stalled after 7–8 steps at bias about 1.15, giving 2
    bases each. The gaps were large, so this is the easy case.
- **32 bits, issue #19** (`trace32_issue19`): incumbents ranked 25%, 50% and
  75% (0.128, 0.135, 0.147) against the other 56, with 4 replicates each.
  - The run was interrupted and resumed with `--resume 0:4`.
  - Two copies of the script ran at once by accident: an orphaned queue
    script. Their output was byte-identical, which I checked: no duplicate
    keys, and 56 candidates in each of the 12 blocks.
- **32 bits, de0f5553** (`trace32_negrec`): 64 fresh neighbours with
  s2 ≤ 15, exact truth (31 min), 4 replicates. Only one neighbour is truly
  better: 5e0f5553, at 0.10936.
- **Results** (see FINDINGS F13):
  - The noise model is calibrated: sd 1.02–1.08.
  - There were zero false drops at the adjusted threshold in every set, and
    one at plain z = 3 (24-bit).
  - The tightest true gaps (0.2–0.9 sd at 2^28) always reach the cap and get
    an exact check.
  - Promoting at z ≤ 2 wastes exact checks and accepts smaller gains.
  - Plain z = 3 saves 1.4–2.8× inputs, but captures about 0.7 of the best
    gain against about 0.9.
  - Decision: keep the current threshold.
- Coordination: these runs were scheduled around the other session's
  negation races, so they did not share the CPU with them. The `target-trace/`
  build directory at the repo root was only needed while that race held
  target/release/mixlab.exe.

### 2026-11-20: Prior art, refs rerun, BIC, core controls, seed search
- Prior art: all 32 hash-prospector issues and the web; no pure-xmx 2-round
  32-bit constant below 0.1153 outside the 21f0aaad lineage (F9). A CRC32C
  2-step function reaches 0.0511, but uses a different operation set.
- `refs_corrected.txt`: the corrected estimator confirms that only fmix64
  and Moremur are measurably biased at 2^30 (F2).
- New `mixlab bic` subcommand; 13 mixers × 5 seeds at 2^20. The (2,17)
  worst pair at ≈ 1/3 is identical across aaad-core mixers at every seed (F15).
- Core controls: 7 cores × 16 shared random high halves, all exact. Every
  good mixer's core is good, with medians of 0.27–0.36 against 3.16 for
  random mixers (F16).
- Seed search: the spectral pool is no better than length-matched random
  multipliers; recombined published constants are best (F17).

### 2026-11-20 (afternoon): BIC as a second objective; races from other cores
- Exact check: the record's (2,17) pair flips together with P = 0.33337
  (corr +0.33337), close to but not exactly 1/3. Within the aaad core the
  worst pair is set by s2 alone: 0.034 / 0.102 / 0.127 / 0.334 at s2 =
  12 / 13 / 14 / 15 (F15).
- New `race --max-bic-corr C` (2^16 BIC filter on neighbours).
  C = 0.05 gives `[16 d610aaad 15 4d90b597 12]` 0.20300, rms z 1.19;
  C = 0.15 with s2 ≤ 14 gives `[16 6870aaad 15 f452f593 14]` 0.13168,
  worst pair 0.08 (F18).
- Core races (best F16 draw per core, s2 moved to 15): d303 0.11992,
  lowbias32 0.12561, 450c 0.12797, 19085565 0.13568. These are new family
  bests for d303, lowbias32 and 19085565 (F19).
- Script: `analysis/queue_bic_cores.sh`; logs `results/bic_frontier/`,
  `results/core_races/`, `results/queue_bic_cores.log`.

### 2026-11-21: TheIronBorn's method (F20)
- Read TheIronBorn's account in issue #19: a memetic algorithm, pattern
  mining, and an exhaustive exact search within 4 steps (details in
  `sources.md`).
- Radius-2 check: all 2,343 neighbours of the record were raced in 22 min,
  and none is better. New second-best mixer: `[16 21f0aaad 15 535a2d97 15]`
  at 0.10731.
- Crossover: 791 children of 31 parents, screened at 2^26; the top 15 were
  scored exactly. One genuine cross, `130332d3 × 919a4597`, scored 0.11558
  and raced to **`[16 d40332d3 15 919a4597 15]` 0.10882**. That is the best
  non-aaad mixer, though its BIC worst correlation is 0.60.
- Also fixed the campaign's 0.25 level: it now starts at s2 = 14, and the
  old no-op results are in `results/campaign/void_c25_s2start15/`.
- **Crossover generation 1 (F21):** 687 genuine children (new core pairs)
  from 40 parents; 20 scored exactly; the 3 best distinct ones raced. The
  lowbias32-core × record-lineage cross raced to **`[16 9c013335 15
  335a2d97 15]` = 0.10207 exact**, 4.6% below the 2022 record.
  - Confirmed by the generic scalar counter (`examples/exact_generic.rs`),
    which also reproduces the old record to 17 digits.
  - Radius-2 optimum: 2,343 neighbours, none better.
  - BIC worst correlation 0.40.

### 2026-11-21/22: Gen-1 extra races and crossover generation 2 (F22)
- All 10 gen-1 races: 7 of 10 finish below 0.115. Best besides F21:
  `[16 6f0f32d3 15 2d66b9a9 15]` 0.10799.
- Gen 2: 51 parents, 1,015 genuine children, 5 races. The best are
  `[16 ec013335 15 cca5d269 15]` 0.10344 and `[16 02fccd35 15 b15a3597 15]`
  0.10447; the latter is the best mixer without the 2d97 m1 core.
- No new record: 0.10207 stands.

## 2026-11-22
- Crossover gen 3 (whole/half/uniform, 3 seeds per finalist): paused at 11/18 races. Half-swap race found `[16 b20332d3 15 d21a3597 15]` = 0.10091 (both exact counters), best bias so far but BIC 0.60 vs F21 0.40 (FINDINGS F23). Resume with `analysis/queue_crossover_gen3.sh`.
- 2026-11-23: gen 3 finished (18/18; half 0.10091, whole 0.10464, uniform 0.11060). 39 hand-picked core pairings (FINDINGS F24): best race 0.10477, no record.
- 2026-11-23: beam search past radius 2 around F23 (FINDINGS F25): `[16 b20332d3 15 549a3597 15]` = 0.10076, verified on both exact counters; best issue-#12 too. BIC still 0.60.
- 2026-11-23: local search around F25 (FINDINGS F26): `[16 e00332d3 15 549a3597 15]` = 0.09967, first below 0.1; both exact counters. BIC still 0.60.
- 2026-11-23: shared properties of good 32-bit mixers (FINDINGS F56): m0 ≡ ±3 mod 8 and high NAF weight hold up on random populations; m1 ≡ ±1 is lineage. Sparse small multiples (3·m0 mod 2^j) predict a two-bit-flip defect (ρ −0.87).
- 2026-11-23: candidate 64-bit metrics validated at 32 bits (FINDINGS F57, now `mixlab metrics`): the old record's lineage has a large adjacent two-bit defect (adj2 164 vs 1.1 for F21/F26); the two-bit metric matches PractRand order on 3 mixers, BIC does not. 64-bit pilot: fmix64/Mix13 fail BIC, Moremur fails the bit-reversed counter (18.6).
- 2026-11-24: 64-bit work now lives on the `64bit` branch (worktree `../hash-finding-64bit`). `mixlab metrics` (src/metrics.rs, with tests) replaces the example and reproduces the F57 rows exactly.
- 2026-11-25: shift-forced exact pairs at 64 bits (FINDINGS F58): 12 of 14 Stafford mixers (incl. Mix13 = SplitMix64) and XXH64_avalanche are forced, confirmed by BIC; fmix64, Lea64, Mix02, Mix05 sit 1 bit inside the boundary with |corr| 0.25-0.96. Next: BIC worst |corr| vs slack on random multipliers.
- 2026-11-29: `64bit` merged into main (64-bit findings renumbered F56-F58). GPU 64-bit sampling (`sampled64_r*`, ~2^32 inputs/s) and `mixlab sample --list`.
- 2026-11-30: 64-bit two-round search (FINDINGS F59): races stall at the sampling floor; a transplant screen shows the template matters most (s0 32, s1 27-28, s2 27-28); random multipliers there reach bias 0.00065 (BIC 0.116) and 0.00070 (BIC 0.030) at 2^40, vs moremur 0.0130 and SplitMix64 0.00158. Next: PractRand and the F57 scorecard on the frontier; a BIC-aware objective.
- 2026-12-01: PractRand (F63): every two-round 64-bit mixer fails BRank on the bit-reversed counter at 1-2 MiB; ed28/c94e are clean to 4 GiB on the other four streams, SplitMix64/fmix64 are not. The F57 scorecard is at noise for the whole frontier.
- 2026-12-01: 64-bit cores (F64): the low 32 bits fix the bias floor and the worst BIC pair; core NAF weight predicts quality (rho -0.60). A designed-core search (NAF >= 13, +-3 mod 8) finds `[32 029da1728ce6d4b3 28 c6a870c3a6ac8a33 27]` = 0.000570 at 2^42, BIC 0.021, the new 64-bit best.

## 2026-11-24: new core search (F27)
- Screened 516 previously unscored sign-folded low-16-bit core pairs plus
  six known controls, each with three matched high-half extensions. Of the
  new pairs, 476 were also absent from prior generated candidate lists.
- Tested small-denominator residuals (q=3/5/7/9/17), shared low-11-bit
  second cores, and matched random first-core controls. q=5's coarse-screen
  share below the 0.2 bias scale was 18.75%, versus 3.47% for random.
- Independently rescreened 62 starts, scored 17 exactly, and refined four
  distinct first cores with two seeds each under a fixed budget. Retained
  two exact improvements from an interrupted adaptive pilot as well.
- Best previously unseen pair: d2d3/34d7, full spec
  `[16 9c04d2d3 15 335a34d7 15]`, exact bias 0.11717554315024437.
  Best previously unscored pairing: 3335/4597, full spec
  `[16 e0073335 15 509a4597 15]`, exact bias 0.11599999499509583.
- No new record. BIC remains poor; details and reproducible scripts are in
  F27 and `results/new_cores_2026_11_24/`.

## 2026-11-24: local search around F26 (F29)
- Radius 2 + 2-step beam centred on F26 (8,438 candidates, 3.1 h). Radius 2
  and beam 1 found nothing better. Beam 2 found `[16 cb0332d3 15 549a3597 15]`
  = 0.09908, a new best, verified on both exact counters. BIC still 0.60.
- Also verified the F25 radius-2 hit that F26 did not report:
  `[16 f00332d3 15 549a3597 15]` = 0.09994.
- Next: an exact sweep of m0's top byte, and a beam on the F21 core.

## Planned (not started): shift templates, then cheaper mixers
Order: finish F29 (top-byte sweep, F21-core beam) → Plan A → Plan B.

*Status 2026-11-25:* A1 and A2 are done (F34). 16/15/15 wins under equal
budget, and 15/15/15 is the next best, 10% above it. The A3 gate is not met.
A4 is done (F35): m0's step follows s1, not s0. F35 also found that 31 of
the 144 templates have a shift-forced exact BIC pair, and that a native core
search at 15/15/15 races no better than transplanted cores (best 0.12521).
F36 ran that search at 16/14/15: native cores screen better there, but the
best race (0.14373) is still 0.039 behind 16/15/15. Plan A closes with
16/15/15 as the template to keep searching.
F38 removed F34's one bias (the control's starts reused 16/15/15-tuned cores):
from random starts only, 20 races each, 16/15/15 beats 15/15/15 by 0.023 in
median (best 0.11561 vs 0.13663). F37 derives the forced pairs:
at 32 bits a template is clean iff s0 + s1 >= 2*s2 and s0 - s1 <= 32 - 2*s2
(`mixlab forced`). F39 extends the rule to any number of rounds and adds
`mixlab race --clean-shifts`.

### Plan A: other shift templates for 2-round 32-bit xmx
**Why.** Of the ~1,500 exactly scored configs in `results/explored32.csv`,
995 use 16/15/15. Most others are ±1 shift moves on multipliers tuned for
16/15/15, which is an unfair test because shifts and multipliers co-adapt.
Even so, 15/15/15 reached 0.1128 in 27 configs. The question: is 16/15/15
really the best template, or only the one that got all the effort?

**Constraints.** s2 ≤ 15 (F11: s2 ≥ 16 always leaves an exact output pair).
Every score is from mixlab (CLAUDE.md); Python only picks configs and
reads results.

**A0. Harness prerequisites.**
- `mixlab race --fix-shifts`: race moves currently include shift ±1, so a
  race would drift back toward 16/15/15. With the flag, only multiplier
  moves are allowed. Add a test in `harness/tests/`.
- A batch sampled screen of a spec list at a chosen sample count, if
  `screen_list` does not already cover arbitrary templates.

**A1. Wide screen (cheap, a few hours).**
- Grid: s0 ∈ 13..18, s1 ∈ 12..17, s2 ∈ 12..15 (144 templates).
- Per template, two kinds of starts: 64 random odd multiplier pairs, and the
  ~20 best known low-16-bit core pairs (F16, F27) with random high halves.
- Screen all starts at 2^22 samples; also get the F4 surrogate score per
  template as a second ranking.
- Rank templates by the 10th-percentile and best start score, not by the
  single best. 16/15/15 goes through the same protocol as the control.

**A2. Equal-budget races (the main experiment).**
- Take the top ~6 templates from A1 plus 16/15/15 as control.
- Per template: the 3 best starts × 2 seeds, `--fix-shifts`, same patience
  and iteration cap. Exact score every race winner.
- Estimate: ~1–2 h per race, 42 races, so roughly 2–3 days of queued runs
  through `campaign.py` (pausable).
- Result: per-template distribution of race winners. The claim is
  "template T reaches X under budget B, against 16/15/15's Y under the same
  B", never a comparison against the record, which had far more effort.

**A3. Follow-up only if a template gets close.** If a non-16/15/15 template's
best race is within ~5% of 16/15/15's best under the same budget: crossover
within that template (F21 method), then a radius-2 beam around its winner.

**A4. Structure.** For each template's winners: BIC at 2^20 over 5 seeds.
Check whether the worst pair sits at (k, k+s2) as F10/F11 predict, and
whether low-bit cores transfer across templates (does a 16/15/15 core stay
good at 15/15/15?). Also run `analysis/bit_sensitivity.py --base SPEC` on
each template's best winner: F33 found steps in bit importance at m0 bit
14/15 and m1 bit 21/22 under 16/15/15, and only another template can show
whether they move with the shifts.

**Deliverable.** A FINDINGS entry with a template × (best, median race
winner, BIC) table, and a README/record update if anything beats the current
best (0.09873, F30). Also keep every exactly scored mixer below 0.10704
(TheIronBorn's published best), whatever its template: `summary` writes them
to `below_10704.csv`, and `collect_explored32.py` picks up the race logs.
These are the starting points for A3 and later searches, as the published
0.107-0.113 mixers were for ours.

**Tooling status (2026-11-24): built, not run.**
- `mixlab race --fix-shifts` (only multiplier moves) and
  `mixlab surrogate --score-list FILE` (batch surrogate, CSV
  spec,surrogate_bias), both tested in `harness/tests/shift_templates.rs`.
- `analysis/shift_templates.py`: `starts` → `screen` → `rank` → `jobs` →
  (`campaign.py run` with `CAMPAIGN_DIR=results/shift_templates/campaign`) →
  `summary`. 144 templates × (64 random + 20 known cores) = 12,096 starts;
  screened at 2^22 by `examples/screen_list`. `jobs` takes the top 6 plus
  16/15/15: 3 starts × 2 seeds each = 42 races, interleaved so a pause
  leaves every template with the same number of finished races.
- `campaign.py` status/summary now list whatever campaigns its jobs.csv has.
- Rebuild `examples/screen_list` before `screen` if its source has changed
  (it was locked by a running job when this was built; the source is unchanged).

### Plan B: fewer instructions, similar quality
**Goal.** A front of quality (exact bias, BIC, the F11 defect) against speed,
not a single winner. Reference point: the current best 2-round xmx is
8 ops (3 × shift+xor, 2 multiplies), critical path ≈ 12 cycles on x86-64
(3-cycle multiply, 1-cycle shift and xor).

**B0. Measure speed properly (harness).**
- Add `mixlab bench`: latency-bound (each output feeds the next input) and
  throughput-bound (independent inputs) loops in Rust, with the mixer
  inlined. Report ns/hash and the op count. Speed is not a score, but it
  sits next to the mixers, so it belongs in the harness.
- Benchmark lowbias32, the record, triple32, and fmix32 first as anchors.

**B1. Generalise the mixer form (harness).** Replace the fixed
`[s0 m0 s1 m1 s2]` shape with an op list, for example
`xs16 m:cb0332d3 xs15 m:549a3597 xs15`, plus the new ops below. Keep the
AVX2 exact path for plain xmx, and add a generic exact path for the rest.
Measure how much slower generic exact evaluation is; if it is minutes per
config, add SIMD paths only for the families that survive B2.

**B2. Candidate families, cheapest to test first.**
1. **Truncated xmx.** Drop one op from the 2-round form: no first xorshift
   (`m0 xs m1 xs`), no last xorshift, or 1.5 rounds. 6–7 ops. Needs only B1.
   Note: without a final xorshift, high input bits can reach low output bits
   only through the earlier xorshift, so expect a weak worst pair. BIC will
   show it.
2. **1-round xmx** (`[s0 m s1]`, 5 ops). Race with a fresh template scan, to
   get the floor of what 5 ops buys.
3. **64-bit multiply, 32-bit result.** On x86-64 and ARM64, a 64-bit
   multiply costs the same as a 32-bit one. For example
   `p = (u64)x * M; h = (u32)(p >> 32) ^ (u32)p`, then one xorshift or
   multiply. 3–5 ops, but generally **not a bijection**, so add a collision
   count to mixlab next to bias (exact over 2^32 inputs is cheap).
4. **CRC32C as the linear step.** `crc32c(x)` is one instruction (SSE4.2,
   ARMv8 CRC), invertible and linear over GF(2), and mixes in both
   directions, unlike a right xorshift. Try `crc → mul → xs` and
   `mul → crc → mul`. Exact evaluation can use a precomputed linear map.
5. **Rotate instead of shift** where it shortens the path, for example
   `x ^= rotr(x, a)` patterns. Mostly a test of whether low-bit cores
   (F10/F16) still matter without the triangular structure.

**B3. Search.** For each surviving family: screen (sampled), race with the
existing racing code once B1 makes it family-agnostic, then exact-verify
winners. Reuse core and crossover ideas only where the family keeps the
multiply-then-right-shift structure.

**B4. Report.** Bias, BIC max|z|, collisions, ops, and latency/throughput
on this machine for each family's best, as a front. A PractRand run would
help a lot here (needs a C toolchain, so ask first).

**Branch note.** Plan B stays 32-bit and goes on `main`, even though some
families use 64-bit instructions internally. Anything producing 64-bit
outputs goes to the `64bit` branch.

## 2026-11-24: exact sweep of m0's top byte (F30)
- All 256 values of F29's m0 bits 24-31 scored exactly (65 min,
  `analysis/topbyte_sweep.py`). Best: `[16 4b0332d3 15 549a3597 15]`
  = 0.09873, a new best, F29's radius-1 neighbour; verified on both exact
  counters. BIC still 0.60; issue-#12 slightly worse than F29.
- The byte is not bit-separable: good values are scattered.
- Next: sweep m1's top byte with m0 = 4b0332d3.
- m1's top byte, swept exactly with m0 = 4b0332d3 (F31): `54` is already
  optimal (next best d4 0.09906). No new best; the alternating byte sweeps
  converged after one round. m1's byte is driven by its low bits (low
  nibble 4 is best), unlike m0's.

## 2026-11-24/25: joint sweep of both top bytes (F32)
- Calibrated the sampled screen on the 511 known exact specs (2^24 too
  noisy), then screened all 65,536 top-byte pairs at 2^26, rescreened the
  best 4,096 at 2^28, and scored 64 + 24 (additive-model picks) exactly.
- No new best: F30 stays at 0.09873. The bytes act almost additively
  (residuals under 8e-4), so F30 is the joint optimum under that model.
- Next: bits 16-23, or validation of F30 (PractRand, hash-prospector -e).

## 2026-11-26: random-core sweep at 16/15/15 (F43) and radius-3 check (F44)
On the new hardware a race costs ~12 s. A sweep of 1,005 one-seed races
from never-seen low-16-bit cores (201,628 pairs screened) found 6 new
sub-0.10704 mixers, best `[16 e63f2ab3 15 7291c9a9 15]` = 0.10394, no new
best; winners drift back to m0 cores near 2aab and m1 cores near 35xx, and
start bias does not predict race outcome (Spearman 0.07). The current best
(F30) is a radius-3 local optimum (52,601 neighbours). Next candidates:
multi-seed races from the sweep's best and most distinct winners
(e63f2ab3/7291c9a9, 354b/52e7), and the memetic loop seeded with them.

## 2026-11-26: F43 family follow-up (F45)
Multi-seed races showed F43's best was a lucky race, but radius-3 checks
plus an iterated radius-3 climb took the new 354b/52e7 family to
`[16 87c0cab5 15 62b9ad19 15]` = 0.10018, a second basin 1.5% above the
current best. Next: crossover between this family and the current best's
lineage (F21 method), the full joint top-byte sweep when the CPU is free,
and more F43-style sweep races, since one of 1,005 found this basin.

