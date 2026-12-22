# Mixing functions: findings for review (2026-11-19)

> **Review correction (2026-11-19):** Exact scores remain valid. Historical
> sampled comparisons, uncertainty estimates, and search timings below predate
> evaluator/search fixes; see [results/REVIEW_STATUS.md](results/REVIEW_STATUS.md).
> F3 and F10 have been corrected, and F5 narrowed.

**Audience:** agents or people reviewing this line of research. This is a
self-contained summary; the full chronological log is in [plan.md](plan.md)
(section "Experiment log") and the harness is documented in
[harness/README.md](harness/README.md).

**Topic:** constants for multiply-xorshift integer mixers ("finalizers"), in
hash-prospector notation `[s0 m0 s1 m1 s2]`:

    x ^= x >> s0; x *= m0; x ^= x >> s1; x *= m1; x ^= x >> s2

**Metric:** hash-prospector avalanche bias, 1000·sqrt(mean_jk diff²), where
diff = (count_jk − n/2)/(n/2) over the bits×bits table of "flip input bit j →
output bit k flips". It is exact over all 2^32 inputs at 32 bits and sampled
(unbiased mean square `(n*raw_ms - 1)/(n-1)` in current code) at 64 bits.

Each finding below is labelled with a confidence:
- **Solid**: reproduced or exact.
- **Indicative**: real data, but a small sample or a single run.
- **Hypothesis**: an untested idea.

---

## 1. How to reproduce

```
cd harness
cargo build --release
cargo test --release          # 8 fast tests; `-- --ignored` adds the slow 32-bit published-value checks
./target/release/mixlab eval --bits 32 --spec "[16 7870aaad 15 be523597 15]" --exact --extra   # ~29 s
```

- **Machine:** Ryzen 5 5600H (12 threads), Windows, Rust with
  `target-cpu=native` (AVX2).
- **Seeds:** every run records its seed in the result files.

## 2. Findings

### F1. The harness reproduces published values exactly (solid)
- 32-bit exact bias matches hash-prospector to 17 significant digits:
  - lowbias32 0.17353355999581582
  - TheIronBorn 0.10760229515479501 and 0.10704308166917044
  - prospector32 0.34968228323361017
  - triple32 0.02088857891973891
- The 16-bit values match too, after allowing for hash-prospector omitting the
  ×1000 factor at 16 bits.
- Tests: `harness/tests/validate.rs`. Exact 32-bit 2-round evaluation takes
  about 29 s on the AVX2 path (`src/fast32.rs`). It is bit-identical to the
  generic path, and a test checks this.

### F2. Reference table (solid; rerun 2026-11-20, `results/refs_corrected.txt`)
- Rerun with the corrected estimator and pooled SE at 2^30 samples, seed 1.
  Signed mean square ms (× 10⁻¹¹) ± SE, with z = ms/SE:

  | mixer | ms ± SE | z |
  |---|---|---|
  | fmix64 | 33.5 ± 2.7 | 12.4 |
  | Moremur | 19.2 ± 2.0 | 9.7 |
  | Stafford Mix13 | 2.3 ± 2.1 | 1.1 |
  | NASAM | 0.6 ± 2.1 | 0.3 |
  | mx3 | 0.04 ± 2.0 | 0.0 |
  | rrmxmx | −1.0 ± 2.2 | −0.5 |

  The conclusion stands: only fmix64 and Moremur are measurably biased.
  The other four are consistent with 0. The old per-row "±" values (for
  example mx3 ± 0.080 on the score scale) were not valid uncertainties; the
  pooled SE is ≈ 2·10⁻¹¹ in ms for every mixer, as the F7 noise law
  predicts. **Sampled avalanche bias cannot rank good 64-bit mixers at
  affordable sample counts.** The exact 16/32-bit rows and all BIC lines are
  byte-identical to the old run.
- Pairwise output-flip correlation (BIC, 2^16 samples) shows a perfectly
  correlated pair (max |z| = 256 = √n) in fmix32, prospector32, lowbias32,
  both 16-bit references and Stafford Mix13. TheIronBorn's constants have
  max |z| = 86.6. triple32, mx3, NASAM and Moremur are clean (max |z| ≤ 9.2).

### F3. Structural parity relation with conditional single-bit triggers (solid)
The XOR of output bits `{0, s2, 2*s2, ...}` always flips when input bit
`s1` flips **if `s1 < s0`**, or when input bit `s0+s1` flips if that position
is inside the word. For arbitrary shifts, applying the inverse first xorshift
to `1 << s1` gives a possibly multi-bit input difference that always flips
this parity. Odd multiplication is triangular and preserves bit 0.

The original unconditional claim is false: `[2 03 3 05 4]` at 8 bits has
192/256 counterexamples for input bit 3. Exhaustive small-width tests cover
the corrected relation. This limitation is invisible to SAC when the parity
involves multiple output bits; it is not a blanket verdict on PRNG suitability.

### F4. A first-order analytic surrogate shows family-screening potential (indicative)
**Model.** A carry-chain differential model (`src/surrogate.rs`) with a
Markov/independence assumption between rounds, costing about 0.05 ms per
config.

**Results.**
- It is near-exact for one multiply: per-entry Pearson 0.997.
- For 2 rounds its absolute value collapses to about 10⁻¹¹, against an exact
  0.107.
- Rank correlation (Spearman ρ) against the exact bias:
  - all 116 published 32-bit configs: 0.4403
  - best half: 0.6814 (corrected signed-ms sampling at 2^20: 0.3574 / 0.2413)
  - within one family: 0.25 and −0.29, i.e. useless

**Method error caught and fixed:** printing values with 10 fixed decimals
created ties, which were broken by row order, and that order was sorted by
the true answer. This inflated the within-family ρ. The analysis now uses
`%e` output and averaged ranks for ties.

### F5. Tested Markov approximations miss substantial bias (limited negative result)
**Method.** An ablation (`hybrid_matrix`) keeps the difference *exact* up to
the last multiply and models only the rest. Share of the exact mean-square
recovered:

| variant | record 0.10704 | lowbias32 0.17353 |
|---|---|---|
| Markov surrogate | ≈0% | ≈0% |
| exact XOR difference before the last multiply | 0.8% | 2.2% |
| exact additive difference D at the last multiply | 21% | 54% |

**Interpretation.**
- The bias lives in the joint bit structure of D (a signed sum of about n/2
  shifted copies of m).
- It also lives in the dependence between values and differences, which
  the tested approximations assume away. Two ablated mixers do not rule out
  all Markov-style or higher-order models.
- The hybrid also gives no variance reduction (per-sample variance 0.21
  against 0.25), so it is not a faster estimator either.

### F6. Tested small-width proxies rank poorly (historical baselines need rerun)
**Method.** Each mixer was projected to 12/16/20/24 bits (shifts
proportionally or by offset from half-width; multipliers by their low or
high bits) and scored exactly at that width (`src/scale.rs`).

**Rank correlation (Spearman ρ) with the full-width exact score:**

| set | best projection | equal-cost sampling of the real mixer |
|---|---|---|
| 116 published 32-bit, all | 0.57 (w24); ρ flips sign between widths | 0.88 |
| published, best half | −0.17 (w24) | 0.58 |
| 1200 random 24-bit, best 10% | 0.38 (w20) | 0.94 (w16 cost) – 1.00 (w20 cost) |

**Why it fails.** Projected mixers sit 20–150× above their own noise floor.
They have strong defects of their own that don't track the full-width
mixer's defects.

### F7. Approximate sampled-bias noise law and tested variance-reduction methods
**The law.** For N = bits² entries and n i.i.d. inputs:

  Var(mŝ_debiased) ≈ (4·ms/n + 2/n²)/N.

For good mixers the 2/n² term (fluctuation of the noise floor) dominates up
to n ≈ 1/(2·ms): about 2^25.6 for the 32-bit record and about 2^31 for
Moremur. **So sd ≈ √(2/N)/n, which falls as 1/n.** This was verified at 32
bits (2^18–2^22) and at 64 bits (2^24).

**Tricks tried:**

| trick | variance saving |
|---|---|
| common random numbers for A vs B (32-bit, 24 neighbour pairs) | ×1.09 |
| the same at 64 bits (Moremur, 16 pairs, 8 reps, noisy) | ×1.20 |
| low-bit-stratified input blocks | worse (biased, sd ×1.0–1.5) |
| random affine-subspace input blocks (dimension 10) | ≈none |

**Sequential stopping is what works.** Deciding each comparison at z = 3
with as few samples as needed, the inputs needed to settle the record's 24
neighbours range from 2^17.2 to 2^29.0. Sequential stopping costs 2^30.2 in
total, against 2^33.6 for a fixed budget: ×10.9 (`analysis/racing_cost.py`).
Moremur needs about 2^29 samples just to show its own bias is nonzero at 3σ.

### F8. Historical racing validation and one search comparison (indicative)
**Method** (`src/racing.rs`, `mixlab race`). K = 96 neighbours per iteration
(1–3 bit flips in a multiplier, or a shift ±1):
- Each undecided candidate's sample count doubles from 2^14.
- A z-test against the noise law drops or promotes candidates.
- Candidates still undecided at the 2^28 cap are verified exactly.
- The first exact-verified improvement is accepted.

**Validation:**
- All 24 known-worse neighbours of the record were dropped correctly
  (2^29.7 inputs, 54 s, against about 12 min exact).
- Starting from 0.1076, it found the known better constant 0.10734 among 57
  candidates (187 s, against about 28 min exact).

**Comparison (indicative, one run each):** from lowbias32 after about 27 min,
racing reached 0.1423 and the old fixed successive-halving search reached
0.1492. The old search stalled for 8 iterations, which is consistent with it
dropping close competitors on noise.

### F9. New 2-round 32-bit constants (solid as exact values; novelty indicative)
All values are exact over 2^32 inputs. The first two were re-checked with an
independent `mixlab eval --exact`.

| mixer | exact bias | origin |
|---|---|---|
| **[16 7870aaad 15 be523597 15]** | **0.11527422572175930** | racing from the README best [15 d168aaad 15 af723597 15] 0.15984; 25 iterations, 73 min, still improving at the cap |
| [16 450c2d35 15 8af649a9 16] | 0.12121808405781900 | from #19's [16 450c2d35 15 caf649a9 16] 0.12243 |
| [17 19085565 16 af1d6b47 16] | 0.1401417246 | from README [17 9e485565 16 ef1d6b47 16] 0.16143 |
| [16 81e3352d 15 042cb68b 16] | 0.1387283538 | from lowbias32 0.17353, in two runs |
| [16 3d9e1b2d 14 8d0c9299 16] | 0.1533779615 | from an arbitrary start, 1.72 |

**Context:**
- The record [16 21f0aaad 15 735a2d97 15] = 0.10704 was **not beaten**.
  1,152 random 1–3-step neighbours were raced and all were worse.
- The #19 family d30332d3/c865c965 (0.12786) also did not improve.
- **Novelty claim:** 0.11527 is the best value we know of outside the
  record's own `21f0aaad` lineage, which covers 0.10704–0.1133.
  *Prior-art search (2026-11-20):* all 32 hash-prospector issues and PRs,
  including every comment through Jul 2026, the current README, and web
  searches for the constants and for newer 2-round 32-bit work. No pure
  xmx 2-round 32-bit constant below 0.1153 outside the `21f0aaad` lineage
  was found; the best other published family is still 450c2d35 (0.12243).
  The only lower 2-step functions use hardware CRC32C (0.0511; see
  `sources.md`), a different operation set. Node.js/V8's 2026 integer hash
  is 24-bit with random multipliers. Not searched: other people's forks,
  non-English sources, and private code. The claim is now well supported,
  but not proven.
- Extra metrics for 0.11527: structured-input avalanche counter 0.90, RRC
  1.05, low-weight 1.05 (all ideal ≈ 1).

### F10. Hypothesis: good 2-round mixers share a "low-bit core" (hypothesis, with suggestive evidence)
**Observation 1.** The 0.11527 mixer reached from d168aaad keeps the low 16
bits `aaad` of the record's m0. Its m1 converged to `…3597`, close to the
record's `…2d97`.

**Observation 2.** Its BIC worst entry is *identical* to the record's to four
digits: input 17 → outputs (2, 17), corr +0.3384, |z| = 86.64. TheIronBorn's
0.1076 constant shows the same entry.

*Update (2026-11-19, F11):* the worst pair's **location** is set by the shifts
alone. It is (2, 17) = (k, k+s2) for every multiplier pair tested at s2 = 15,
and (4, 18) at s2 = 14. Its **magnitude** matches exactly, across 3 BIC seeds,
for pairs whose multipliers share low bits: the record and 7870aaad (m0 shares
16 low bits, m1 shares 11), and lowbias32 and 81e3352d/042cb68b (16 and 12).
Unrelated multipliers give different values (0.33–0.82). So this entry is
consistent with being fixed by the low multiplier bits. It shows that shared
low bits fix a BIC defect, not that they predict bias.

**Correction to the proposed mechanism.** Multiplication alone is a
T-function; the complete mixer is not, because right shifts move high bits
downward. Keeping the low 16 bits of both multipliers does not fix low output
bits: at input 1, changing the record's m0 from `21f0aaad` to `21f1aaad`
changes output bit 0. Shared low bits remain an empirical hypothesis, not a
consequence of triangular multiplication.

**Untested:** whether fixing a known-good low-bit core and searching only the
high bits beats the record, and whether the core explains most of the gap
between families.

### F11. A final shift s2 ≥ n/2 always leaves an exactly correlated output pair (solid)
**Method.** `results/symmetry_bic/bic_s2_swap.txt`: 7 published multiplier pairs
(record, 7870aaad, lowbias32, 450c2d35, 81e3352d, 19085565, fmix32). Each has its
final shift set to 14, 15, 16 and 17. BIC at 2^16 samples, seeds 1–3.

**Results.**
- **s2 = 16 or 17:** all 7 × 2 × 3 runs show |z| = 256 (corr −1). The trigger is
  input bit s1 and the outputs are {0, s2}, exactly the two-bit parity set F3
  predicts. Avalanche bias cannot detect this.
- **s2 = 15:** max |z| is 86–211, except fmix32's multipliers, which give a second
  exact pair: input 15 → outputs (2, 17). F3 does not explain that pair;
  F37 does (a shift-forced pair at 16/13/15).
- **s2 = 14:** max |z| is 33–89 for all 7. For the record, s2 = 13 gives 25.6 and
  s2 = 12 gives 7.8 (ideal ≈ 4.6).
- **The bias metric pulls the wrong way.** lowbias32 scores 0.1735 at s2 = 16 but
  0.2516 at s2 = 15 (exact). The record goes from 0.10704 to 1.179 at s2 = 14, and
  7870aaad from 0.11527 to 0.2809.

**Consequence for search:** treat s2 < n/2 as a hard constraint, or add a BIC
term. Bias-only searches drift toward s2 = 16. In F9, 450c2d35 (0.12122) and
81e3352d (0.13873) both use s2 = 16 and carry the exact pair. The record and
7870aaad (s2 = 15) do not.

### F12. Negating a multiplier is a near-symmetry of bias (solid at 8/16 bits; indicative at 32)
**Why.** x·(−m) = ~(x·m) + 1. A complement passes through a xorshift as a
constant XOR, which avalanche cannot see, so only the "+1" carry differs. That is
exact for the last multiply up to that carry. For m0, the complement then meets
another multiply, so the symmetry is weaker.

**Method.** `analysis/symmetry_check.py` (exact, scored by `mixlab exact --list`; originally numpy, which reproduced mixlab's 8- and
16-bit values). Controls: flipping the top bit (small change) and a random
replacement multiplier. "Within" is the Spearman correlation inside one shift triple.

| variant | 8-bit (300k configs), within ρ | 16-bit (1500 at [8 _ 7 _ 9]) ρ | 16-bit top-1% overlap |
|---|---|---|---|
| −m1 | 0.70 | **0.996** | 87% |
| −m0 | 0.74 | 0.983 | 53% |
| −m0, −m1 | 0.55 | 0.980 | 73% |
| inverse mixer f⁻¹ | 0.54 | 0.25 | 0% |
| top bit of m1 flipped (control) | 0.99 | 0.998 | 93% |
| random m0 (control) | 0.41 | 0.58 | 20% |
| random m0, m1 (control) | 0.00 | 0.01 | 0% |

**32-bit exact** (`results/symmetry_bic/neg32_exact.txt`):

| mixer | original | −m1 | −m0 | both |
|---|---|---|---|---|
| record 21f0aaad/735a2d97 | 0.10704 | 0.11753 | **0.11123** | 0.11271 |
| 7870aaad/be523597 | 0.11527 | 0.11677 | 0.13454 | 0.13653 |

**Consequences.**
- Negation is a long jump in Hamming distance that keeps most of the quality. It
  is a cheap new move type, and it opens unsearched neighbourhoods. For example,
  `[16 de0f5553 15 735a2d97 15]` = 0.11123 sits next to the record but is far from
  it in bit-flip distance, so neither TheIronBorn's search nor ours has covered it.
  It is not an independent discovery.
- For screening, m and −m are near duplicates, so you need only sample one.
- The inverse mixer's bias is nearly unrelated to the forward bias, and good
  mixers' inverses are not good. It is a separate objective, not a symmetry.
- Top-bit flips change bias by a median of 0.3–0.6%, which confirms that high
  multiplier bits only fine-tune.

**Follow-up race (2026-11-19, `results/negation_races/negrec_m0.*`).** A race from
`[16 de0f5553 15 735a2d97 15]` (0.11123) with `--max-s2 16` improved in its first
iteration to **`[16 5e0f5553 15 735a2d97 15]` = 0.10935989** (exact), 2.2% above
the record. It then stalled for 6 iterations (576 neighbours, 33 exact checks;
31 min). Caveat: −`5e0f5553` = `a1f0aaad`, the record's m0 with only its top bit
flipped. So this point is a negation plus one top-bit flip away from the record,
not an independent family.

**Limits:** the 16-bit sample is 1,500 configs at one shift triple, and its best
is 10.07 (TheIronBorn's best 16-bit 2-round is 7.25). At 32 bits there are only two
mixers.

### F13. Racing thresholds validated against exact truth (solid for these sets; few hard cases at 32 bits)
**Method.** `mixlab trace` follows each candidate on the race's doubling
schedule. It records the estimate at every look and stops only at |gap| > 6 sd
or at the cap. `analysis/race_validation.py` then scores any (z_drop,
z_promote) policy offline, with first-improvement acceptance and exact
verification. Data are in `results/race_validation/`:
- **24 bits:** 32 races of 96 neighbours, from bases on two exact hill-climbs.
  Looks run from 2^10 to 2^24.
- **32 bits, issue #19 set:** 12 races. The incumbents sit at the 25/50/75%
  ranks of the 57 constants (0.128, 0.135, 0.147), raced against the other 56.
  Looks run from 2^14 to 2^28.
- **32 bits, de0f5553 (0.11123):** 4 races of 64 fresh s2 ≤ 15 neighbours.
  Exactly one of them is better: 5e0f5553, at 0.10936.

**Results.**
- **The noise model is calibrated.** At the first look, (ms_hat − true)/sd_model
  has sd 1.02 (issue #19), 1.08 (de0f5553) and 1.04–1.08 (24-bit), with mean
  ≈ 0. The share with |z| > 3 is 0–0.6%, so the tails are slightly heavy at
  24 bits.
- **False drops of truly better candidates:** 0 at the adjusted threshold
  (z ≈ 4.75–4.87) in every set. There is 1 at plain z = 3, in one 24-bit
  set (0.7% of that set's better candidates). No race dropped its best
  candidate or missed an available improvement, for s2 < 16 and s2 = 16 alike.
- **The hardest gaps are not decided by sampling.** The tightest truly
  better candidates were only 0.2–0.9 sd apart even at 2^28. Those reach the cap
  and are verified exactly, so near the record the cost is exact checks, and
  racing cannot cause losses there.
- **Lowering the promote bar is harmful.** With z_promote ≤ 2, races spend 2–15
  exact checks instead of about 1–2, and they accept smaller improvements.
  The accepted share of the best available gain falls to 0.26–0.59, against
  0.86–0.95 at the adjusted symmetric threshold. A strict promote bar works
  like a cheap best-improvement rule.
- **Cost.** Plain z = 3 needs 1.4–2.8× fewer inputs than the adjusted
  threshold, but it accepts smaller gains (0.71–0.75 of the best).

**Recommendation.** Keep the current symmetric adjusted threshold.

**Limits.**
- At 32 bits only 4 + 12 races were run, and only a handful of candidates had
  gaps below 1 sd at the cap.
- The 24-bit climbs stalled at bias ≈ 1.15, so their gaps were large.
- None of this bounds search-wide error over many iterations.

### F14. Overnight 2026-11-20: escapes via negation, and the low-bit core (indicative; one run each)
All scores are exact over 2^32 inputs, with shifts [16 _ 15 _ 15] and `--max-s2 16`.
Logs: `results/negation_races/` (`queue.log` has the timeline; scripts are
`analysis/overnight_queue*.sh` and `gen_topbit_cands.py`). The *sweep* step races
66 candidates: every top-3-bit combination of both multipliers, plus the three negations.

**Escape from stalled local optima (F12 follow-up).**

| start | sweep | then race | earlier status |
|---|---|---|---|
| record 0.10704 | none of 66 better (33 exact checks) | — | local optimum |
| 7870aaad 0.11527 | none of 66 better (35 exact) | — | stalled (F9) |
| d303 `[16 d30332d3 15 c865c965 15]` 0.12786 | **−m1 → 0.12510** | **0.12015** `[16 d70332d3 15 379a369b 15]` | stalled in `famd303` |
| d303 second round, from 0.12015 | none of 66 better (31 exact) | — | — |
| negated record `de0f5553` 0.11123 | (race first) 0.10936 → sweep → a1f0aaad 0.10847 → record | — | — |
| both negated 0.11271 | — | 0.11214 `[16 5e0f5553 15 8ca5d269 15]` | — |
| 7870 −m1 0.11677 | — | no improvement | — |

Negation escaped one of two stalled family optima (d303, −6% overall). From
the record's neighbourhood, every negation path led back to the record. With
top-bit flips and negations added to the move set, the record and 7870aaad are
still local optima.

**Low-bit core test (F10, first direct test).**
- *Direct:* 20 mixers with the record's low 16 bits (`..aaad`, `..2d97`) and
  random high halves, against 20 fully random mixers (`core_exact.csv`).
  - Core: min 0.173, median 0.239, max 0.437.
  - Random: min 0.543, median 3.16, max 16.1.
  - All 400 core-vs-random pairs favour the core.
  - The best core start, with random high halves, already equals lowbias32.
  - Caveat: random cores are the only control here. *F16 now tests six
    other good mixers' cores: none is special; all are good.*
- *Races from that best core start* (0.1734, same seed and budget):
  - `--fix-low-bits 16`: 0.12069 `[16 68f0aaad 15 cd852d97 15]` after 15
    iterations (68 min), still improving.
  - Unrestricted: 0.11994 `[16 68f0aaad 15 ed21ad97 15]` in 29 min. It changed
    only one low bit (bit 15 of m1).
  - Both converged on m0 = `68f0aaad`, next to the `21f0aaad`/`7870aaad` family.
  - A sweep from the unrestricted result then improved it to **0.11813**
    `[16 88f0aaad 15 ed21ad97 15]` (one top-bit change in m0). A second sweep
    round found nothing better (31 exact checks).
- *Reading:* the low halves carry most of the quality and make excellent seeds.
  Locking them gave no search advantage in this one comparison. A
  random-high-half start climbed in about 50 minutes (race plus sweep) to
  0.11813, behind only the record lineage and 7870aaad. It is not independent
  of the record, because it shares the record's core.

### F15. BIC at 2^20 over 5 seeds: the worst output pair is set by the low-bit core (solid)
**Method.** New `mixlab bic --samples p20 --seeds 1,2,3,4,5` (its 2^16 seed-1
output reproduces the earlier `--extra` line exactly). 13 mixers.
Data: `results/bic20/bic20_seeds1-5.txt`.

| mixer | exact bias | rms z | worst pair | corr |
|---|---|---|---|---|
| record 21f0aaad/735a2d97 | 0.10704 | 7.80 | (2,17) | ±0.334 |
| 21f0aaad/d35a2d97 (0.1076) | 0.10760 | 7.80 | (2,17) | ±0.334 |
| 7870aaad/be523597 | 0.11527 | 7.63 | (2,17) | ±0.334 |
| 88f0aaad/ed21ad97 | 0.11813 | 7.61 | (2,17) | ±0.334 |
| 5e0f5553/735a2d97 (−m0 family) | 0.10936 | 8.40 | (2,17) | ±0.334 |
| 5e0f5553/8ca5d269 | 0.11214 | 17.39 | (2,17) | −0.62 |
| d30332d3/c865c965 | 0.12786 | 15.12 | (2,17) | +0.50 |
| d70332d3/379a369b | 0.12015 | 11.97 | (2,17) | −0.60 |
| 450c, 81e3352d, 19085565, lowbias32 (s2 = 16) | 0.121–0.174 | 28–37 | (0,16) | −1 (exact) |
| triple32 (3 rounds, control) | 0.02089 | 1.00 | random | ≈0 |

**Results.**
- For the four mixers that share m0's low 16 bits `aaad` (the record, the
  0.1076 constant, 7870aaad, 88f0aaad), the worst entry is **bit-identical
  at every seed** (for example seed 2: max|z| = 342.79, corr −0.3348), even
  though their m1 differs in 5–16 bits. At a common seed the counted events
  must be the same, so the (2, 17) pair statistic depends only on bits these
  mixers share. The magnitude is ≈ 1/3 (0.3335–0.3348 across seeds).
- The negated-m0 point 5e0f5553/735a2d97 has the same ≈ 1/3 magnitude, but
  different per-seed values: the same defect reached through another
  multiplier. Its sibling with a different m1 jumps to 0.62.
- The d303 family has a *stronger* (2, 17) defect (0.50); the negation escape
  d70332d3 trades it for 0.60 while lowering bias. Lower bias does not mean
  lower worst-pair correlation.
- Every s2 = 16 mixer has the exact F11 pair (in 15 or 16 → out 0, 16),
  with rms z 4× that of the s2 = 15 mixers.
- **rms z ranks the s2 = 15 aaad-core mixers slightly differently from bias:**
  88f0aaad (7.61) and 7870aaad (7.63) are below the record (7.80).

**Exact check** (`analysis/exact_pair_corr.py`, all 2^32 inputs, the record,
input 17): P(out 2 flips) = 0.50010, P(out 17 flips) = 0.49995,
P(both) = 0.333372, corr = **+0.3333741**. So the pair flips together with
probability ≈ 1/3 instead of 1/4, which gives corr ≈ 1/3, but neither value
is exactly 1/3.

**Within the aaad core, the worst pair depends on s2 alone** (`results/bic_frontier/s2_grid.txt`,
2^18 samples). For the record, 7870aaad and 88f0aaad multipliers, the worst
entry is identical across all three at each s2:

| s2 | worst pair | corr | exact bias (record / 7870 / 88f0) |
|---|---|---|---|
| 12 | (8, 20) | 0.034 | 0.728 / **0.246** / 0.491 |
| 13 | (6, 19) | 0.102 | 0.282 / 0.259 / 0.312 |
| 14 | (4, 18) | 0.127 | 1.179 / 0.281 / 0.291 |
| 15 | (2, 17) | 0.334 | 0.107 / 0.115 / 0.118 |

`[16 7870aaad 15 be523597 12]` scores 0.2456 with a worst pair of only 0.034.
That is lower bias than fmix32 (0.264, which has an exact −1 pair), and
better BIC than any s2 = 15 mixer, without any search for this trade-off.

**Consequence.** This resolves threat #6: the identical worst entries are
not a seed artifact. The (2, 17) defect at ≈ 1/3 is a property of the
`aaad`-core lineage. Every s2 = 15 two-round mixer tested has a (2, 17)
defect of at least 0.33, so a BIC objective is a real second axis for
search, not a re-scaling of bias.

### F16. Every good mixer's low-16-bit core carries most of its quality (solid for 7 cores)
**Method.** F14 compared only the record's core against random mixers.
Here, 7 source mixers (record, 7870aaad, 450c, d303, 19085565, lowbias32,
fmix32) each keep their shifts and the low 16 bits of both multipliers. The
**same** 16 random high-half pairs are attached to every core (paired
design, 112 exact evaluations). Scripts: `analysis/gen_core_controls.py`,
`run_core_controls.sh`, `core_controls.py`; data:
`results/core_controls/core_controls_exact.csv`.

| core | source bias | min | median | max | beats record core (paired) |
|---|---|---|---|---|---|
| record | 0.10704 | 0.167 | 0.269 | 1.04 | — |
| 7870aaad | 0.11527 | 0.188 | 0.277 | 0.48 | 10/16 |
| 450c | 0.12243 | 0.198 | 0.304 | 1.07 | 5/16 |
| d303 | 0.12786 | 0.191 | 0.299 | 0.78 | 7/16 |
| 19085565 | 0.14014 | 0.157 | 0.360 | 1.18 | 6/16 |
| lowbias32 | 0.17353 | 0.208 | 0.276 | 1.82 | 8/16 |
| fmix32 | 0.26399 | 0.285 | 0.345 | 1.08 | 4/16 |
| *fully random (F14)* | — | 0.543 | 3.16 | 16.1 | — |

**Results.**
- **The record's core is not special.** Every good mixer's core with random
  high halves gives a median of 0.27–0.36, roughly 10× better than fully
  random mixers. lowbias32's core (median 0.276) is as good as the record's
  (0.269), and no core beats the record's core consistently in paired
  comparisons (4–10 wins out of 16).
- The source mixer's own score predicts its core's quality only weakly
  (Spearman 0.54 for medians, 0.61 for minima, n = 7). Even fmix32's core
  (source 0.264) does far better than random.
- No random draw beats its own source, but the best of 16 comes within
  8–56% of it (fmix32 0.285 vs 0.264; 19085565 0.157 vs 0.140; the record
  0.167 vs 0.107). One draw for 19085565 (0.157) is below lowbias32.

**Reading.** "A good low-16-bit core" is a property that published mixers
share in general, not a signature of the record lineage. This supports
seeding searches from any good core with random high halves (F14 did that
once and reached 0.118). The low halves fix the coarse structure; the high
halves do the final tuning that separates 0.107 from 0.17.

### F17. Spectrally good LCG multipliers are not good mixer seeds (indicative; small pool)
**Method.** `seed-search` at 32 bits with four populations: Steele–Vigna
spectral multipliers, `matched` (random odd multipliers with the same
lengths), uniform `random`, and `mixer` (recombined constants from published
mixers). Each run uses 64 candidates, screening at 2^22, and exact checks of
the best 4, over 3 seeds. A second run uses the extended pool
(`--min-mult-bits 1`) with 256 candidates at 2^20, seed 1, spectral against
matched. Script: `analysis/run_seed_search.sh`; data and table:
`results/seed_search32/` (`summary.txt`).

| population | median bias | 10th pct | best exact (per seed) |
|---|---|---|---|
| spectral (default: only **2** 32-bit multipliers) | 9.51 | 1.26 | 0.941, 0.927, 0.927 |
| matched | 3.82 | 1.01 | 0.361, 0.453, 0.484 |
| random | 3.67 | 1.11 | 0.376, 0.782, 0.556 |
| mixer recombinations | 0.555 | 0.304 | 0.210, 0.210, 0.202 |
| spectral, extended (11 multipliers) | 26.5 | 1.90 | 0.575 |
| matched, extended (511 multipliers) | 24.3 | 2.13 | 0.258 |

**Results.**
- At 32 bits the default spectral pool is degenerate: two multipliers, so
  half its configurations use m0 = m1. It is worse than random at every
  quantile.
- With the extended pool, spectral selection is no better than random
  multipliers of the same lengths (median 26.5 vs 24.3; best 0.575 vs 0.258).
- Recombining published mixer constants is the best seed pool by about 7×
  in median, consistent with F16: those constants already carry good cores.
- Curiosity: the best `matched` candidate, `[16 00032a9d 15 bb8e4d95 15]`
  (exact 0.2576), uses an 18-bit first multiplier.

**Reading.** LCG spectral quality does not transfer to finalizer avalanche
here. Seed searches should start from good cores (F16) or recombined
published constants, not from spectral tables. Caveat: the 32-bit spectral
pool is tiny (11 constants), so this is a weak test of the idea; 64 bits
has a larger pool and is untested.

### F18. BIC-constrained search: bias and worst-pair correlation trade off steeply (exact bias; one run each)
**Method.** New `race --max-bic-corr C`: any neighbour whose worst BIC
|corr| at 2^16 inputs exceeds C is skipped before racing. Both runs start
from 7870aaad with a lower final shift (F15 table), with seed 61, 96
neighbours, patience 6 and at most 25 iterations. Logs:
`results/bic_frontier/`; BIC of winners at 2^20, 3 seeds:
`winners_bic20.txt`.

| constraint | start | result (exact) | worst pair corr | rms z | iterations / time |
|---|---|---|---|---|---|
| C = 0.05 (s2 free) | `[16 7870aaad 15 be523597 12]` 0.24559 | **`[16 d610aaad 15 4d90b597 12]` 0.20300** | 0.020–0.024 | **1.19** | 25 / 72 min, last gain at 18 |
| C = 0.15, s2 ≤ 14 | `[16 7870aaad 15 be523597 14]` 0.28086 | **`[16 6870aaad 15 f452f593 14]` 0.13168** | 0.082 | 3.38 | 16 / 38 min (patience) |
| *reference: record (s2 = 15)* | | 0.10704 | 0.334 | 7.80 | |
| *reference: lowbias32 (s2 = 16)* | | 0.17353 | 1 (exact) | 30.3 | |

**Results.**
- At s2 = 14, bias 0.1317 is reachable with a worst pair of 0.08, a quarter
  of the record's 0.33. That bias is lower than lowbias32 and every
  hash-prospector README entry, and its rms z (3.4) is less than half the
  record's (7.8).
- At s2 = 12, the winner is nearly BIC-clean: rms z 1.19, against ≈ 1 for an
  ideal mixer, with every pair below 0.025. It pays for this with bias 0.203.
- The race lowered the worst pair below the s2-only value of F15: at s2 = 14
  it went from 0.127 to 0.082. So multipliers, not only shifts, set the
  defect size once the core changes. (m1's low bits went from `3597` to
  `f593`.)
- The filter cost is small: 330–930 skipped neighbours over a run, at
  ~0.2 s each.

**Reading.** For 2-round 32-bit mixers, bias alone selects s2 = 15 and a
≈ 1/3 worst pair. The constrained points are a better default wherever
output-bit independence matters (hash-table probing with several output
bits, PRNG use). None of this has been checked with PractRand. Each
constraint level is a single run, so the frontier is only sketched.

### F19. Races from other good cores reach 0.120–0.136 (exact bias; one run each)
The d303, lowbias32 and s2 = 14 headline values were re-checked with an
independent `mixlab eval --exact`.
**Method.** The best random-high-half draw per core from F16 is the start,
with s2 = 16 sources moved to s2 = 15 (F11). Settings match F14's core
race: seed 61, 96 neighbours, patience 6, `--max-s2 16`, at most 25
iterations. Logs: `results/core_races/`.

| core | start (exact) | result (exact) | previous best in that family | BIC worst corr |
|---|---|---|---|---|
| d303 | 0.19106 | **`[16 702f32d3 15 e6134975 15]` 0.11992** | 0.12015 (F14 negation escape) | 0.50 |
| lowbias32 | 0.20520 (s2 → 15) | **`[16 7803352d 15 49eb26cb 15]` 0.12561** | 0.13873 (F9, s2 = 16) | 0.41 |
| 450c | 0.20814 (s2 → 15) | `[16 d50c2d35 15 f2a649a9 15]` 0.12797 | 0.12122 (F9, s2 = 16) | 0.82 |
| 19085565 | 0.31292 (s2 → 15) | `[17 8206552d 16 e5ae2947 15]` 0.13568 | 0.14014 (F9, s2 = 16) | 0.33 |
| *record core (F14)* | 0.17340 | 0.11813 (with sweep) | 0.10704 | 0.33 |

**Results.**
- **Starting from random high halves on a good core beats racing from the
  published constants themselves** in 3 of 4 families: d303 (0.11992, a new
  family best), lowbias32 (0.12561 against 0.13873) and 19085565 (0.13568
  against 0.14014). The exception is 450c: at s2 = 15 it reaches 0.12797,
  worse than its s2 = 16 family (0.12122), but without that family's exact
  output pair. The races took 32–110 min; lowbias32 used all 25 iterations, with its last
  gain at iteration 22, so it may not have converged.
- The lowbias32 race result 0.12561 is the second-best non-`aaad` mixer we
  know of, behind only d303's 0.11992, and both beat 450c's published
  0.12243.
- Races keep the core's characteristic defect: the d303 winner has the same
  0.50 (2, 17) pair as d303, and 19085565 keeps 0.33. The lowbias32 winner
  has 0.41, and the 450c core at s2 = 15 a large 0.82. Bias races do not clean BIC.
- No race beat 7870aaad (0.11527) or the record.

**Reading.** F16's claim holds up in search: a good core plus a short
race is a better starting point than the published constants, which sit
in stalled local optima. The best non-record result is still in the
`aaad` lineage (7870aaad), but d303 is now within 4%. *(Superseded by F20:
a crossover child reaches 0.10882.)*

### F20. TheIronBorn's method, applied: the record is a radius-2 optimum, and crossover finds 0.10882 (exact; one run each)
TheIronBorn's own account of the method is summarised in `sources.md`.
Two pieces of it were missing from our search: an *exhaustive* small-radius
check and recombination of good solutions. Script:
`analysis/queue_ironborn_ideas.sh`; generators `gen_radius2_cands.py` and
`gen_crossover.py`; screen `screen_list.py`; outputs `results/ironborn_ideas/`.

**Radius-2 check of the record.**
- Candidates: every neighbour within two moves of TheIronBorn's move set,
  2,343 in total. A move flips one multiplier bit 1–31, or shifts s0/s1/s2
  by ±1 (s2 ≤ 16).
- These were raced against the record in 6 chunks of about 390 (`race
  --candidates`, z = 3 with the multiple-look adjustment) and took 22 min.
- 2,287 were dropped by sampling and 56 were checked exactly. **None beats
  the record.**
- So the record is an exhaustive radius-2 local optimum under this move
  set. That holds up to the racing false-drop rate, which F13 measured as
  zero in 48 races. Shift ±2 neighbours, missed by the original generator, were scored exactly later (all ≥ 0.135; `shift2_check.txt`).
- The closest exact neighbours are all m1 top-nibble variants:

  | m1 | bias |
  |---|---|
  | `535a2d97` | 0.10731 |
  | `f35a2d97` | 0.10735 |
  | `d35a2d97` | 0.10760 |
  | `935a2d97` | 0.10840 |

- **`[16 21f0aaad 15 535a2d97 15]` = 0.10730718959493174** is a new
  second-best mixer. It is two bit flips from the record and not in issue #19.

**Crossover.**
- Parents: 31 mixers with shifts 16/15/15. These are 11 campaign winners
  plus the 20 best published mixers, many of them #19 variants of the
  record.
- Children: m0 from one parent and m1 from another, giving 791 children,
  449 of them unique. Each was screened at 2^26 samples.
- The 15 best unique children were then scored exactly. The 2^26 screen was
  optimistic for its top picks by up to 0.01 bias (winner's curse).
- Most top children are trivial: the record's m0 with another #19 m1, which
  is just a radius-1 or radius-2 neighbour of the record.
- One child is a **genuine cross that beats both parents**: `[16 130332d3 15
  919a4597 15]` = 0.11558 exact.
  - Its m0 comes from the published d303 variant `[16 130332d3 15 c865c965
    15]` (0.12941).
  - Its m1 comes from the campaign winner `M_16_15_694b_4593` (0.12456).
- That child was raced with the usual settings (96 neighbours, patience 6,
  seed 71, `--max-s2 16`; 16 min). It improved 7 times, all small moves on
  m0's top byte plus one m1 bit, and reached:

  **`[16 d40332d3 15 919a4597 15]` = 0.1088178567 (exact).**

- This is the **best mixer outside the record's immediate neighbourhood.**
  - It is 1.7% above the record.
  - It beats the negated-record line (0.11123, F14), 7870aaad (0.11527) and
    d303's 0.11992 (F19).
  - Its low-16-bit core (32d3 / 4597) is not the record's aaad / 2d97.
- Its BIC is poor: the worst pair is input 0 → outputs (2, 17) at corr
  +0.60, rms z 11.1 at 2^20. This is consistent with F15/F19: s2 = 15
  winners carry a large single-pair defect.

**Reading.**
- The exhaustive radius-2 result strengthens the case that the record is
  hard to improve by local moves. Threat #3 now applies only to radius ≥ 3
  and to the other "local optimum" claims.
- Crossover is the first operator in this project to produce a strong
  mixer from a core *not* in the aaad lineage. A cross of two
  mid-0.12 parents, plus a 16-min race, landed at 0.1088. That suggests
  the population of family winners holds recombinable building blocks, and
  that a few generations of cross-then-race could reach the record's level.
- n = 1: one cross was raced, with one seed. The crossover gain could be
  specific to this pair.

### F21. Crossover generation 1 beats the record: `[16 9c013335 15 335a2d97 15]` = 0.10206799761502400 (exact, two independent counters)

**The new best mixer.**

```c
x ^= x >> 16; x *= 0x9c013335;
x ^= x >> 15; x *= 0x335a2d97;
x ^= x >> 15;
```

- Exact avalanche bias over all 2^32 inputs is **0.10206799761502400**.
  That is 4.6% below TheIronBorn's 0.10704308166917044, the best published
  2-round 32-bit xmx.
- It was confirmed by two independent exact counters:
  - the SIMD Harley–Seal counter (`mixlab eval --exact`);
  - the generic scalar counter (`examples/exact_generic.rs`, 87 s). The same
    run reproduces the old record to all 17 digits.
- **Confirmed externally (2026-11-21).** The user ran hash-prospector
  itself (`./prospector -E -e -p xorr:16,mul:9c013335,xorr:15,mul:335a2d97,xorr:15`)
  and it agrees, with the old record as control. Note that `-E` alone is a
  2^18 sampled estimate (≈ 2 for any good mixer); `-e` is the exact mode.
- Prior art: the constants appear nowhere in hash-prospector issue #19, its
  2026 comments, or the F9 web search. No pure xmx below 0.10704 was known.
- **It also wins under issue #12's metric** (camel-cdr's mean |count − n/2| / n
  ×1000; `examples/metric12.rs`). It reproduces TheIronBorn's published values
  to 17 digits (`d35a2d97` 0.03668391400424298, `f35a2d97` 0.03633152391557815).

  | mixer | issue #12 | hash-prospector |
  |---|---|---|
  | old record `735a2d97` | 0.036194 | 0.107043 |
  | **new `9c013335 / 335a2d97`** | **0.035729** | **0.102068** |
  | neighbour `9c013335 / b35a2d97` | 0.035657 | 0.102149 |

  - The margin is smaller under this metric: 1.3%, against 4.6%.
  - The two metrics disagree about the radius-1 neighbour, as they did in
    2022: `b35a2d97` is best under #12.
  - Values are in `results/ironborn_ideas/metric12.txt`.
- BIC is poor, like every s2 = 15 winner (exact over 2^32: corr +0.40002 for input 1 → outputs (2, 17), `exact_pair_corr.py`; old record +0.33337): the worst pair is input 1 →
  outputs (2, 17) at corr +0.40, rms z 10.5 at 2^20. PractRand: see below.

- **PractRand, bit-reversed counter** (`analysis/practrand_feed.c` mode 2,
  `RNG_test stdin32`; run by the user, 2026-11-21).
  - Both mixers fail clearly, at the same length (results compared at 512 MB).
  - The new mixer's failures are mostly 2–4× weaker:

    | test | old record | new |
    |---|---|---|
    | Gap-16:A | R=+4955 | R=+1265 |
    | BRank(12) | R=+5307 | R=+3435 |
    | BDayS2 | R=+30.8 | R=+24.0 |
    | [Low1/32] Gap-16:B | R=+6207 | R=+2408 |
    | [Low1/32] FPF:all | R=+1082 | R=+304.9 |
    | [Low8/32] FPF:all | R=+201.8 | R=+243.7 |
    | tests with no anomalies | 111 | 122 |

  - The new mixer has 122 tests with no anomalies, against 111 for the old.
    The exception is [Low8/32] FPF:all, where it is slightly worse.
  - Limits: one input pattern and one length. R values show the size of a
    failure; they are not a calibrated quality scale. The plain counter,
    complement, Weyl and rotation patterns are untested.
  - Both mixers fail clearly under a bit-reversed counter, so neither is
    suitable where such inputs occur.

**How it was found.** This is one generation of
`analysis/crossover_round.py`, with outputs in `results/ironborn_ideas/gen1/`.

- *Parents:* 40 mixers with shifts 16/15/15, covering 24 low-16-bit core
  pairs: campaign winners, the 20 best published, and the F14/F19/F20 race
  results (`gen1_extra.csv`).
- *Children:* each child takes m0 from one parent and m1 from another. Only
  genuine children are kept, meaning the child's core pair (m0 & 0xffff,
  m1 & 0xffff) belongs to no parent. That leaves 687; 304 were newly
  screened at 2^26.
- *Exact scoring:* the 20 best by the 2^26 screen were scored exactly.
  The best exact child was 0.11753; the eventual winner's start was 0.12157,
  the 8th-best exact score.
- *Races:* the 3 best exact children with distinct core pairs were raced
  (96 neighbours, patience 6, seeds 81–83, `--max-s2 16`).

| start (exact) | parents | race result (exact) |
|---|---|---|
| `[16 21f0aaad 15 8ca5d269 15]` 0.11753 | #19 record m0 × F14 both-negated m1 | `[16 61f0aaad 15 8ca5d269 15]` 0.10959 |
| `[16 7803352d 15 535a2d97 15]` 0.12157 | F19 lowbias32-core race m0 × F20 0.10731 m1 | **`[16 9c013335 15 335a2d97 15]` 0.10207** |
| `[16 d70332d3 15 db5a2d97 15]` 0.12188 | F14 d303 race m0 × #19 m1 | `[16 d00332d3 15 db5a2d97 15]` 0.11450 |

**The winning race's trajectory** (9 improvements, 28 min, stopped by
patience at iteration 21):

| step | mixer | bias |
|---|---|---|
| start | 7803352d / 535a2d97 | 0.12157 |
| | 78033535 | 0.11634 |
| | 58033535 | 0.11289 |
| | 58033535 / d35a2d97 | 0.11222 |
| | 58033335 | 0.11093 |
| | 58033335 / 935a2d97 | 0.10942 |
| | d8033335 | 0.10892 |
| | d8033335 / 335a2d97 | 0.10748 |
| | dc013335 | 0.10367 |
| end | 9c013335 / 335a2d97 | 0.10207 |

- m0 started from the lowbias32-core race winner (`7803352d`, F19), but
  its low byte changed (2d → 35), so the final core is 3335.
- m1 moved around the record's `?35a2d97` top nibble and settled on
  `335a2d97`. That m1 gives 0.10802 with the record's m0 (F20), so the gain
  comes from the new m0 with the record-lineage m1.

**Reading.**
- Crossover between independently optimised families, followed by a race,
  beat a record that had survived an exhaustive radius-2 check (F20). This
  supports TheIronBorn's memetic design. Their own pattern-mining and
  crossover, by their account, were used for the 16-bit records; they don't
  remember which metaheuristic produced the 32-bit one.
- The 2^26 screen picked a start that was only the 8th-best exact child.
  The screen chooses *where to race*, not which child is already best.
- **Radius-2 check of the new mixer:** all 2,343 neighbours were raced
  (`results/ironborn_ideas/r2_new/`, 26 min, 75 exact checks), and none is
  better. So it is a radius-2 local optimum, like the old record. Shift ±2 neighbours, missed by the original generator, were scored exactly later (all ≥ 0.135; `shift2_check.txt`).
- The closest neighbour is `[16 9c013335 15 b35a2d97 15]` = 0.10215, which
  also beats the old record. Next are m0 variants `dc013335` (0.10367),
  `cc013335` (0.10374) and `dd013335` (0.10377).
- n = 1 generation, one seed per race. The README's BIC column is max|z|
  scaled to 2^16 (0.40 × 256 ≈ 102).

### F22. Ten gen-1 races and generation 2: crosses reliably land low; no new record (exact; one seed per race)
Script `analysis/queue_crossover_gen2.sh`; outputs `results/ironborn_ideas/gen1/`
(races 4–10) and `gen2/`.

**Generation 1, all 10 distinct-core races** (the 3 from F21 plus 7 more,
seeds 81–90). The results are 0.10207, 0.10799, 0.10813, 0.10959, 0.10998,
0.11089, 0.11450, 0.11738, 0.12051 and 0.12462.
- Seven of the ten finished below 0.115, the best that any non-crossover
  race reached outside the record's own neighbourhood (F9/F14/F19).
- The F21 winner was the best draw, but not an outlier from a weak
  distribution.
- New this round: `[16 6f0f32d3 15 2d66b9a9 15]` 0.10799 (d303-core race ×
  multi-start winner) and `[16 8bf8d535 15 b35a2d97 15]` 0.10813.

**Generation 2.**
- Parents: 51, covering 34 core pairs, now including every gen-1 race
  winner (`gen2_extra_full.csv`).
- Children: 1,015 genuine, 396 of them newly screened. The 20 best were
  scored exactly and 5 distinct ones raced (seeds 91–95, about 2 h in all).
- Several exact children were already near the record before any race.
  All of them are the F21 winner's m0 `9c013335` with a gen-1 m1:

  | m1 | exact bias |
  |---|---|
  | `cca5d269` | 0.10462 |
  | `2ca5d269` | 0.10654 |
  | `8ca5d269` | 0.10756 |

| start (exact) | race result (exact) | BIC worst corr (2^20) |
|---|---|---|
| `9c013335 / cca5d269` 0.10462 | `[16 ec013335 15 cca5d269 15]` **0.10344** | 0.66 |
| `b1f8cd35 / b65a3597` 0.12193 | `[16 02fccd35 15 b15a3597 15]` **0.10447** | 0.40 |
| `b1fccd35 / 335a2d97` 0.11205 | `[16 31fccd35 15 b35a2d97 15]` 0.11175 | — |
| `8bf8d535 / 2ca5d269` 0.11464 | no improvement | — |
| `d70332d3 / 2a8649a9` 0.12448 | `[16 e70332d3 15 4ea649a9 15]` 0.11651 | — |

**Reading.**
- **No new record:** 0.10207 (F21) still stands.
- **The population is stronger and more varied.** There are now three
  mixers below 0.105 on three different m1 cores: 2d97 (0.10207), d269
  (0.10344) and 3597 (0.10447).
- `[16 02fccd35 15 b15a3597 15]` = 0.10447 is the best mixer without the
  record lineage's 2d97 m1 core.
  - It came from a weak start (0.12193) via 8 improvements.
  - Its BIC (worst corr 0.40) matches the F21 winner's.
- The best gen-2 race started next to the record (0.10462) and improved
  only 1%. Its BIC is much worse: corr 0.66 on input 27 → (2, 17).
- **Gen 2 improved the population but not the top score.** There are two
  readings, and one more generation should tell them apart:
  - the 0.102–0.104 basin is close to this space's floor;
  - or the operators (whole-multiplier swaps, one seed, patience 6) are now
    the limit.
- The §5 variations (finer crossover, other shift templates, several seeds
  per child) target the second reading.

### F23. Crossover generation 3: half-swap children reach 0.10091, a new best bias but with worse BIC (exact, two independent counters)

Generation 3 tries FINDINGS §5 variations 1 (finer crossover) and 6 (several
race seeds per child): `analysis/crossover_gen3.py`, outputs in
`results/ironborn_ideas/gen3/`. Parents: the 51 gen-2 parents plus the 5 gen-2
race winners (56; `gen3_parents.csv`). Three child kinds, kept apart:
*whole* (as gen 1/2; 1,105 genuine children), *half* (each multiplier = high
16 bits of one top-16 parent | low 16 bits of another; 500 sampled) and
*uniform* (per-bit random mix of two top-16 parents; 500 sampled). Each kind:
2^26 screen, exact top 12, race the 2 best distinct-core children with 3 seeds.
All 18 races done (2026-11-23; paused once at 11/18 and resumed).

- Best exact score before racing: half 0.1135, whole 0.1153, uniform 0.1225
  (most uniform children 0.142-0.153: random bit mixing breaks the parents' structure).
- Race results (exact):

  | kind | start (exact) | seed 0 | seed 1 | seed 2 |
  |---|---|---|---|---|
  | whole | `[16 d8433535 15 d35a2d97 15]` (0.11533) | 0.10748 | 0.10848 | 0.11169 |
  | whole | `[16 d00332d3 15 b15a3597 15]` (0.11672) | 0.10490 | 0.10464 | 0.10490 |
  | half | `[16 d40332d3 15 b35a3597 15]` (0.11350) | **0.10091** | 0.10214 | 0.10800 |
  | half | `[16 02fcd535 15 535a3597 15]` (0.11960) | 0.11599 | 0.10674 | 0.11194 |
  | uniform | `[16 1bfcd535 15 b75a3597 15]` (0.12245) | 0.11484 | 0.11194 | 0.11060 |
  | uniform | `[16 abf8ad2d 15 535a2d97 15]` (0.13078) | 0.12479 | 0.12479 | 0.12479 |

- **`[16 b20332d3 15 d21a3597 15]` = 0.10091140751290814**, 1.1% below F21's
  0.10206799761502400. Confirmed by both exact counters (`mixlab eval --exact`
  and `examples/exact_generic.rs`, 91 s; the same run reproduces F21 to all
  17 digits). Not yet run through hash-prospector itself.
- **It is a radius-2 local optimum** (2026-11-23,
  `results/ironborn_ideas/r2_b203/`, `analysis/queue_r2_b203.sh`): all 2,343
  neighbours (1-2 bit flips of m0/m1, shifts ±1 with s2 ≤ 16) raced against it,
  none accepted. 66 came close enough to be scored exactly; the best,
  `[16 f00332d3 15 d21a3597 15]` and `[16 b70332d3 15 d21a3597 15]`, are
  0.10108 and 0.10111 (≈ 1000·√ms from the race's exact verification), so
  the 32d3 neighbourhood also holds two more mixers below F21's 0.10207. Shift ±2 neighbours, missed by the original generator, were scored exactly later (all ≥ 0.135; `shift2_check.txt`).
- **It is not better on every axis.** Issue #12 metric: 0.035762 vs F21's
  0.035729 (slightly worse). BIC worst-pair correlation 0.60 (in 0 -> out 2,17;
  max|z| 154 at 2^16) vs F21's 0.40 (101). The 0.6022 is identical for every
  `32d3` m0 mixer tried, so it is a property of that core, not of the m1.
  So it is the best bias found but F21 remains the best balanced mixer.
- Seeds matter: one child spanned 0.1009-0.1080 across seeds and another
  0.1067-0.1160; a single seed would have missed the new best. Conversely the
  `d00332d3` child's seeds 0 and 2 converged to the same mixer, so its ~0.1047
  is that family's floor, not bad luck.
- By kind (best seed): half 0.10091, whole 0.10464, uniform 0.11060. Half-swap
  crossover is the useful finer variant; uniform bit mixing gives weak starts
  and weak finishes. Different starts converge: half seed 2 and uniform seed 1
  both ended at `[16 18fcd535 15 cb5e3597 15]` (0.11194), and all three seeds
  of the last uniform child ended at the same mixer.

### F24. 39 hand-picked core pairings: no new record; best race 0.10477 (exact; 2 seeds each)

A reviewer-supplied list of 39 m0/m1 core pairings whose cores had only been
tried with their own partners (heavy on m1 `34d7`, `35a7`, `5269` and m0
`2aad`); `results/ironborn_ideas/core_list.csv`, run by `analysis/race_list.py`
(exact-score all, race the best 5 distinct core pairs with 2 seeds each).

- Exact starting scores: 0.1222-0.2120, median 0.1446. Weaker than gen-3
  crossover starts (0.1135 best): by m1 core, `35a7` 0.1222-0.1838,
  `34d7` 0.1257-0.2120, `5269` 0.1302-0.1600; every `2aad` m0 pairing
  0.1349 or worse.
- Races (exact):

  | start (exact) | seed 0 | seed 1 |
  |---|---|---|
  | `[16 02fccd35 15 535a35a7 15]` (0.12217) | 0.11358 | 0.11276 |
  | `[16 02fccd35 15 735a34d7 15]` (0.12573) | **0.10477** | 0.11054 |
  | `[16 9c013335 15 735a34d7 15]` (0.12597) | 0.10556 | 0.11509 |
  | `[16 8bf8d535 15 ed21ad97 15]` (0.13018) | 0.11318 | 0.11547 |
  | `[16 dbfad52d 15 535a35a7 15]` (0.13068) | 0.11203 | 0.11169 |

- Best: `[16 54fccd35 15 535a34d7 15]` = 0.10477, near gen 2's 0.10447 but
  short of F21 (0.10207) and F23 (0.10091). The `34d7` m1 core does pair
  well outside its own family (two finishes under 0.106), but the gain over
  each family's own best is small.
- Seed spread again large (up to 0.0095 between seeds of one child).

### F25. Beam search past radius 2 finds `[16 b20332d3 15 549a3597 15]` = 0.10075753534782024 (exact, two independent counters)

The F23 mixer `[16 b20332d3 15 d21a3597 15]` (0.10091) is a radius-2 optimum,
so I searched further out with a beam instead of an exhaustive radius-3/4
scan (≈50k / ≈800k candidates): `analysis/beam_step.py`,
`analysis/queue_beam_b203.sh`, outputs in `results/ironborn_ideas/beam_b203/`.
Every candidate is raced against the centre with `race --candidates` (early
acceptance), same move set as the radius-2 check.

- Step 1: all unseen radius-1 neighbours of the 66 radius-2 neighbours that
  the radius-2 check had scored exactly: 3,270 candidates (radius ≤ 3), none
  accepted; closest `[16 b20332d3 15 d49a3597 15]` ≈ 0.10102.
- Step 2: unseen radius-1 neighbours of the 66 best exactly-scored step-1
  candidates: 4,063 candidates (radius ≤ 4). Chunk 4 accepted
  **`[16 b20332d3 15 549a3597 15]`** and stopped early (its remaining
  candidates are untested); the other 5 chunks accepted none.
- It differs from the centre by 4 bit flips in m1 (`d21a3597` -> `549a3597`),
  out of reach of the radius-2 check.
- Exact bias **0.10075753534782024** on both counters (`mixlab eval --exact`,
  `examples/exact_generic.rs`, 106 s): 0.15% below F23, 1.3% below F21.
- Issue #12 metric **0.035309**, now the best of all (F21 0.035729, F23 0.035762).
- BIC unchanged from F23: worst corr 0.60 (in 0 -> out 2,17; max|z| 154 at
  2^16), the `32d3` m0 core's signature. F21 (0.40) remains the best balanced.
- Not yet: hash-prospector `-e`; radius-2 or beam check around the new mixer;
  the untested remainder of step-2 chunk 4.
- Cost: ≈ 2.9 h of racing for 7,333 candidates (vs ≈ 10 h for exhaustive
  radius 3, which would not have reached this radius-4 point).

### F26. Local search around F25 breaks 0.1: `[16 e00332d3 15 549a3597 15]` = 0.09966791588921688 (exact, two independent counters)

Radius-2 check + 2-step beam around F25's `[16 b20332d3 15 549a3597 15]`
with the reusable `analysis/queue_local_search.sh` (+ `filter_seen.py`, which
skipped 66 radius-2 neighbours already raced against F23); outputs in
`results/ironborn_ideas/local_549a/`. All candidates raced against F25 with
early acceptance, so each accepting chunk stopped early (rest untested).

| step | candidates | accepted (exact bias) |
|---|---|---|
| radius 2 | 2,277 | `[16 b70332d3 15 549a3597 15]` 0.10073628061716855 |
| beam 1 | 2,167 | **`[16 e00332d3 15 549a3597 15]` 0.09966791588921688** |
| beam 2 | 4,079 | `[16 e00332d3 15 d49a3597 15]` 0.10004414175138568 |

- **0.09966791588921688 is the first 2-round 32-bit xmx below 0.1** that we
  know of: 1.1% below F25, 2.4% below F21, 6.9% below TheIronBorn's 0.10704.
  Same value on `mixlab eval --exact` and `examples/exact_generic.rs` (78 s).
- It is 3 bit flips from F25, all in m0's top byte (`b2` -> `e0`); the core
  pair `32d3/3597` is unchanged. Earlier hints: `e00332d3` with F23's m1
  was already close (ms 1.0413e-8 in the F25 beam step 1).
- Issue #12 metric 0.035701: better than F21 (0.035729), worse than F25
  (0.035309), so the two metrics now prefer different mixers.
- BIC unchanged: worst corr 0.60 (in 0 -> out 2,17; max|z| 154 at 2^16), the
  `32d3` m0 core's signature. F21 (0.40) remains the best balanced.
- Within one family, repeated local search keeps paying: F23 0.10091 ->
  F25 0.10076 -> F26 0.09967, each a radius-2 optimum or beyond it.
- **PractRand, bit-reversed counter** (`analysis/practrand_feed.c` mode 2,
  `RNG_test stdin32 -tlmax 512MB`; run by the user, 2026-11-23). It fails at
  512 MB like F21 and the old record, but its failures are smaller on almost
  every test (R values at 512 MB; F21 rerun 2026-11-23 reproduced F21's
  numbers exactly):

  | test | old record | F21 | F26 |
  |---|---|---|---|
  | Gap-16:A | +4955 | +1265 | **+152.4** |
  | Gap-16:B | | +920.9 | **+98.1** |
  | BRank(12) | +5307 | +3435 | **+1743** |
  | BDayS2 | +30.8 | +24.0 | **+8.4** |
  | [Low8/32] Gap-16:B | | +172.6 | **+46.8** |
  | [Low8/32] FPF:all | +201.8 | +243.7 | **+115.7** |
  | [Low1/32] Gap-16:A | | +1189 | **+1036** |
  | [Low1/32] Gap-16:B | +6207 | +2408 | **+2137** |
  | [Low1/32] FPF:all | +1082 | +304.9 | **+133.2** |
  | [Low1/32] DC6-9x1Bytes-1 | | **+284.6** | +322.3 |
  | tests with no anomalies | 111 | 122 | **126** |

  - Full-width failures shrink most (Gap-16:A about 8x vs F21); the lowest
    output bit barely improves and now dominates. Only [Low1/32] DC6 is worse.
  - So the worse BIC worst pair (0.60 vs 0.40) does not show up as worse
    PractRand results here. Same limits as F21: one input pattern, R is not a
    calibrated scale; modes 0, 3 and 4 are untested.
- Not yet: hash-prospector `-e`. (The local search centred on F26 is F29.)

### F27. Arithmetic core search finds 476 previously unseen pairs; best reaches 0.11718 (exact bias; one campaign)

2026-11-24. `analysis/new_core_search.py`; all artifacts in
`results/new_cores_2026_11_24/`. The current overall record remains F26's
**0.09966791588921688**. This search found useful new starting points, not a
record or a better demonstrated bias/BIC trade-off.

**Design and novelty.** At shifts 16/15/15, generate first-multiplier cores
`a = q^-1 * r mod 2^16`, with q in {3,5,7,9,17} and 32 small signed odd
residuals per q (16 closest to zero, 16 sampled within +/-1023). Pair them
with second cores 2d97, 3597 and 34d7. Separately vary bits 11-15 of a
second core ending in 0x597, including negation, with first cores 3335,
32d3 and cd35. Include random first-core controls with the same second-core
pool. Deduplicate core pairs after independently identifying each 16-bit
core with its modular negative; this is a search restriction motivated by
F12, not an exact symmetry of score.

- Freeze the prior exact dataset: 2,535 specs, 293 sign-folded core pairs.
- Exclude those pairs from the new groups. This leaves **516 previously
  unscored pairs**: 333 arithmetic, 87 shared-low-11-bit, 96 random.
- Add 6 known control pairs. Attach the same three high-half pairs to each:
  9c01/335a, e003/549a, and the seeded random pair ef87/a5c4.
- Total: **1,566 configurations**, screened at 2^22 inputs, seed 2401.
- Independently rescreen the best extension of the best 8 distinct pairs
  per group at 2^26, seed 2402 (62 configurations; the known group has 6).
- Score 17 finalists exactly: the best 2 per group plus the best 8 overall
  by the independent screen. The F21 control reproduces all 17 digits.
- A separate scan of prior saved specs finds that **476** of the pairs
  were absent even from generated candidate lists. Another 40 had appeared
  in generated lists but had no saved exact score. See `prior_seen.csv`.

**Refinement and exact results.** Select the best four new pairs with
distinct sign-folded first cores. Fix both low 16-bit halves and the shifts.
For each pair, run two seeds with two rounds each: 96 high-bit variants,
2^22 screening, fresh 2^26 rescreening of the top three, exact scoring of
one proposal, and acceptance only on exact improvement. Variants include
all single high-bit flips, short arithmetic steps in the high halves, mixed
2-6-bit flips, and random high-half replacements.

| Low-16-bit pair (raw) | Best full spec | Initial exact bias | Best exact bias | Previously generated pair? | BIC worst abs(corr), 3 seeds |
|---|---|---|---|---|---|
| 3335 / 4597 | `[16 e0073335 15 509a4597 15]` | 0.12141145984169195 | **0.11599999499509583** | yes; previously unscored | 0.398-0.401 |
| d2d3 / 34d7 | `[16 9c04d2d3 15 335a34d7 15]` | 0.13308051097832266 | **0.11717554315024437** | no | 0.648-0.649 |
| 3353 / 34d7 | `[16 e0033353 15 549a34d7 15]` | 0.12560516705290276 | 0.12560516705290276 | no | 0.598-0.600 |
| 552d / 2d97 | `[16 dc01552d 15 335a2d97 15]` | 0.13060397347235267 | 0.13059123885031584 | no | 0.334-0.338 |

An initial adaptive-racing pilot on 3335/4597 accepted two moves before
being interrupted to bound refinement cost across all four pairs. Its last
incumbent was re-evaluated exactly and reused by seed zero of the bounded
search. Thus the first row received extra search effort; do not compare
refinement efficiency between rows. The partial pilot and its status are
retained. All final bias values are full-domain mixlab evaluations; BIC uses
2^18 inputs per seed, seeds 1/2/3, and still shows strong pair correlations.
No new PractRand measurements were made.

**What the arithmetic pattern predicts in this campaign.** The q=5 group
has the largest coarse-screen fraction below ms=4e-8 (bias scale 0.2):
36/192 = **18.75%**, versus 10/288 = **3.47%** for matched random first
cores. The shared-low-11-bit group has the lowest new-group median ms
(1.13e-7 versus 7.29e-7 for random). These are descriptive sampled results,
not exact proportions or independent statistical replications: extensions
and input samples are shared.

The best unseen pair comes from `17 * 0xd2d3 = 14 * 65536 + 3`.
The q=5 finalist satisfies `5 * 0x3353 = 65536 + 159`. However, the q=9
winner also satisfies `3 * 0x552d = 65536 - 121`, so its denominator label
does not establish a distinct mathematical family. The selected pairs are
only 2-3 bit changes from prior exact sign-folded pairs, and d2d3 shares
its bottom 13 bits with 32d3. Novel saved pairs do not imply independent
carry structures.

**Reading.** Small-denominator residuals and the shared low-11-bit pattern
are useful biased candidate generators in this run. They have not exposed
a superior independent basin. The coarse screens can miss promising
extensions (the F26 control's best extension was not the one retained), and
the small refinement budget establishes no local-optimum or family-floor
claim. q=5 enriches promising starts; q=17 supplies the best previously
unseen pair after refinement. Neither improves the current record.

**Reproduction.** Build `harness/examples/screen_list.rs` in release mode,
then run the script's `generate screen exact bounded verify history summary`
stages from the repository root. Existing completed rows/rounds are reused.
To regenerate the extra first-row pilot from scratch, run `refine` until
seed 2500 logs its second accepted move, interrupt it, then run `bounded`;
the retained partial pilot otherwise supplies that starting point.
The Rust wrapper delegates all score computation to the existing SIMD
sampler and retains signed debiased ms. The generic/SIMD sampled-count
regression passed, as did checks of oddness, residual congruences, novelty,
resume behavior and changed-seed rejection. JSON/CSV files retain selection
rules, seeds, budgets, exact proposals, rejected moves and final scores.

### F29. Local search around F26 finds `[16 cb0332d3 15 549a3597 15]` = 0.09908399853581717 (exact, two independent counters)

(Numbered F29 because F27–F28 are on the `64bit` branch.) 2026-11-24.
The F25/F26 recipe, centred on F26 `[16 e00332d3 15 549a3597 15]`:
`bash analysis/queue_local_search.sh "[16 e00332d3 15 549a3597 15]"
results/ironborn_ideas/local_e003 3000 SEEN`, with SEEN listing every
candidate CSV from `local_549a/` and `beam_b203/`. Outputs are in
`results/ironborn_ideas/local_e003/`. Every candidate was raced against F26
with early acceptance. Total run time was 3.1 h.

| step | candidates | accepted (exact bias) |
|---|---|---|
| radius 2 | 2,193 (155 already tried were skipped) | none |
| beam 1 | 2,186 | none |
| beam 2 | 4,059 | **`[16 cb0332d3 15 549a3597 15]` 0.09908399853581717** (chunk 4; the rest of that chunk is untested) |

- **F26 is a radius-2 optimum, and nothing in beam 1 beat it.** The
  improvement came at radius 4: 4 bit flips in m0's top byte (`e0` -> `cb`).
  The core pair `32d3/3597` and m1 are unchanged.
- Exact bias **0.09908399853581717** on `mixlab eval --exact` (26 s) and on
  `examples/exact_generic.rs` (168 s). That is 0.59% below F26, 2.9% below
  F21 and 7.4% below TheIronBorn's 0.10704.
- Issue #12 metric 0.035235, the best yet (F25 0.035309, F26 0.035701).
- BIC (2^16 inputs, seed 1) is the same as F26: worst correlation 0.60
  (input 0 -> outputs 2,17), max|z| 154, the `32d3` signature.
- **Also below 0.1:** the F25 radius-2 race (`local_549a/r2_k0`) had
  accepted `[16 f00332d3 15 549a3597 15]`, but F26 did not report it. It
  scores **0.09994230415343848** on both counters, with issue #12 metric
  0.035508.
- m0's top byte keeps moving within this core: `b2`, `b7`, `e0`, `f0` and
  `cb` all score at or below 0.1008 with m1 `549a3597`. An exhaustive exact
  sweep of that byte (256 specs) is the obvious next check.
- Not yet: PractRand; hash-prospector `-e`; a local search centred on F29;
  the untested rest of beam-2 chunk 4.

### F30. Exact sweep of m0's top byte finds `[16 4b0332d3 15 549a3597 15]` = 0.09873011186879989 (exact, two independent counters)

2026-11-24. All 256 values of bits 24-31 of m0, with the rest of F29
fixed, scored exactly: `python analysis/topbyte_sweep.py run "[16 cb0332d3
15 549a3597 15]" m0 results/ironborn_ideas/topbyte_cb03_m0` (`mixlab exact
--list`, 12 threads, 65 min), then `summary`. Outputs are in
`results/ironborn_ideas/topbyte_cb03_m0/`.

| top byte | exact bias | flips from F29 |
|---|---|---|
| **4b** | **0.09873011186879989** | 1 (bit 31) |
| cb (F29) | 0.09908399853581717 | 0 |
| e0 (F26) | 0.09966791588921688 | 4 |
| f0 | 0.09994230415343848 | 5 |
| 0b | 0.10039535220465691 | 2 |
| b7 | 0.10073628061716855 | 5 |
| b2 (F25) | 0.10075753534782024 | 5 |

- **New best, 0.09873011186879989**, 0.36% below F29. Same value on
  `examples/exact_generic.rs` (84 s). It is F29's radius-1 neighbour, which
  no search had tried: F29 was found by a search centred on F26.
- With the rest fixed, this byte is now exhausted: 4b is its exact optimum.
- Issue #12 metric 0.035315: worse than F29 (0.035235) and F25 (0.035309),
  so the two metrics again prefer different mixers.
- BIC (2^16, seed 1) unchanged: worst corr 0.60 (in 0 -> out 2,17),
  max|z| 154.
- **The byte matters but is not bit-separable.** Bias over the 256 values
  ranges 0.0987-0.1213 (median 0.1081; 4 values below 0.1, 51 below 0.105).
  The largest single-bit effect, the difference in mean bias with the bit
  set versus clear, is only 0.0023 (bit 26), and medians by top nibble range
  0.1068-0.1108. The good values are scattered (4b, cb, e0, f0, 0b), so the
  byte acts jointly, not bit by bit. Every top-byte value that earlier local
  searches accepted (b2, b7, e0, f0, cb) is in the top 7.
- Not yet: the same sweep of m1's top byte with m0 = `4b0332d3` (done:
  F31); PractRand; hash-prospector `-e`.

### F31. Exact sweep of m1's top byte: F30 is already optimal there (exact; no new best)

2026-11-24. All 256 values of bits 24-31 of m1, with F30's m0 `4b0332d3`
and the rest fixed: `python analysis/topbyte_sweep.py run "[16 4b0332d3 15
549a3597 15]" m1 results/ironborn_ideas/topbyte_4b03_m1` (64 min).

| top byte | exact bias | flips from F30 |
|---|---|---|
| **54 (F30)** | **0.09873011186879989** | 0 |
| d4 | 0.09905794251693231 | 1 (bit 31) |
| 94 | 0.10012620964659884 | 2 |
| 74 | 0.10049928261110645 | 1 |
| 14 | 0.10051539973246745 | 1 |
| f4 | 0.10070938244159955 | 2 |

- **F30's `54` is the exact optimum of m1's top byte.** F30 is therefore
  optimal in each top byte separately (m0 by F30, m1 here), so alternating
  byte sweeps have converged after one round. Changing both bytes at once
  is not ruled out.
- **Unlike m0's byte, m1's byte has structure.** Its spread is much wider
  (0.0987-0.2303, median 0.1170), and the low bits of the byte dominate:
  mean bias with bit 24 set vs clear is 0.1333 vs 0.1128 (bit 25: 0.1287 vs
  0.1174; bit 26: 0.1175 vs 0.1286), while bits 29-31 move it by under
  0.002. The 6 best values all have low nibble 4 (`x4`), as do 11 of the
  top 20. The m1 high half F20-F26 settled on (`549a`, also `d49a`) fits
  this pattern.
- Not yet: a joint search over both top bytes (done: F32), or bits 16-23;
  PractRand; hash-prospector `-e`.

### F32. Joint sweep of both top bytes: no pair beats F30; the two bytes act almost additively (exact finalists; sampled screen)

2026-11-24/25. All 65,536 (m0 top byte, m1 top byte) pairs around F30,
everything else fixed. `analysis/joint_topbyte_sweep.py`, outputs in
`results/ironborn_ideas/joint_topbyte_4b03/`.

**Calibration first.** The 511 specs F30/F31 scored exactly were screened
with two seeds per budget. The worst sampled rank (of 511) of a true top-10
spec was 271 at 2^24, 160 at 2^26 and 29 at 2^28. The 2^24 screen was
therefore dropped.

**Pipeline.** Screen all pairs at 2^26 (seed 3101, 4.7 h); rescreen the
best 4,096 with fresh samples at 2^28 (seed 3102, 1.7 h); score the best 64
exactly (22 min). Then, because the screen had missed F29, exactly score
the 24 not-yet-scored two-byte pairs with the best additive prediction
(below; 8 min). 88 new exact scores in all.

| m0 byte / m1 byte | exact bias | source |
|---|---|---|
| **4b / 54 (F30)** | **0.09873011186879989** | finalist |
| 4b / d4 | 0.09905794251693231 | finalist (= F31 runner-up) |
| cb / 54 (F29) | 0.09908399853581717 | missed by the screen |
| cb / d4 | 0.09936563208435061 | additive check |
| e0 / 54 (F26) | 0.09966791588921688 | finalist |
| f0 / 54 | 0.09994230415343848 | missed by the screen |
| e0 / d4 | 0.10004414175138568 | finalist |
| f0 / d4 | 0.10004911977533627 | additive check |

- **No new best.** Every exactly scored pair is worse than F30. Of the 6
  known pairs below 0.1, all use m0 byte 4b, cb, e0 or f0 and m1 byte 54 or
  d4, the best single-byte values of F30 and F31.
- **The two bytes act almost additively.** Predict a pair's bias as F30's
  bias plus each byte's change from F30 in its single-byte sweep. For the 69
  two-byte pairs scored exactly, the error is at most 7.7e-4 (median about
  1.5e-4), small next to the byte effects (up to 0.022 for m0, 0.13 for
  m1). Under this model F30 is the joint optimum, which is consistent with
  the alternating sweeps stopping at F30 after one round.
- **Limits.** The sampled screen is noisy: F30 ranked 178 in the screen and
  33 in the rescreen, and F29 and `f0/54` did not reach the 64 finalists. A
  pair that is much better than additive and ranked poorly in both screens
  is not excluded. The residual range matters here. The cheapest two-byte
  move from F30 (cb with d4) is predicted to cost only 6.8e-4, and the
  most negative residual seen was -7.7e-4. So the residuals alone do not
  rule out a better pair. The 24 best-predicted unscored pairs were scored
  exactly for that reason. None beats F30, and the closest ones have small
  residuals (cb/d4: -4.6e-5).
- Not yet: the same treatment of bits 16-23; PractRand; hash-prospector
  `-e`.

### F33. Bit-position importance around F30: m0 steps down at bit 15, m1 at bit 22; the "16-bit core" is half real (exact; one base mixer, one template)

2026-11-25. Is the low-16-bit core (F10, F14, F16) a property of
multiplication, or of the 16/15/15 shifts? Earlier tests only ever split
at 16. `analysis/bit_sensitivity.py`; data and summary in
`results/bit_sensitivity/` (103 exact scores, 35 min).

**Method.** (a) All 62 single-bit flips of F30's multipliers (bits 1-31;
bit 0 would make them even). (b) Keep the low k bits of both multipliers,
k = 8, 12, 16, 20, 24, and draw the rest at random: 8 draws, the same
draws for every k (paired).

**(a) Single flips, bias / F30's bias.**

| bits | m0 median (range) | m1 median (range) |
|---|---|---|
| 1-14 | 1.75 (1.35-2.41) | 1.81 (1.31-4.95), bits 1-21 |
| 15-21 | 1.24 (1.18-1.41) | (included above) |
| 22-31 | 1.09 (1.00-1.28) | 1.11 (1.00-1.17) |

- **m0 has a step between bits 14 and 15.** Every flip of bits 8-14
  (min 1.53) costs more than every flip of bits 15-21 (max 1.41). The step
  sits at s1 = 15 and next to s0 = 16, so it may be tied to the shifts.
- **m1 has no step at 16.** Bits 16-21 cost almost as much as low bits
  (median 1.60, range 1.36-2.51); the step is between 21 and 22 (min 1.31
  vs max 1.17).
- Above bit 22, both multipliers fall off smoothly toward 1.0 at bit 31,
  which fits F30-F32's small, additive top-byte effects.

**(b) Core width, exact bias of the 8 draws.**

| k | min | median | max | better than k−4, paired |
|---|---|---|---|---|
| 8 | 0.243 | 1.433 | 2.989 | — |
| 12 | 0.243 | 0.739 | 1.556 | 5/8 |
| 16 | 0.152 | 0.204 | 2.030 | 7/8 |
| 20 | 0.139 | 0.200 | 0.451 | 4/8 |
| 24 | 0.116 | 0.131 | 0.159 | 8/8 |

- Bits 12-15 bring the big gain (median 0.74 → 0.20); bits 16-19 bring
  none (4 of 8 draws better); bits 20-23 bring a reliable one (8/8).
- So m1's bits 16-21 matter singly in F30's context (a), but kept on a
  random background they do not help (b). Their good values depend on the
  bits above them, while bits 0-15 are good whatever lies above. F30's core
  with random high halves (median 0.204) is better than the record's (F16,
  0.269 over 16 draws).

**Reading.** Multiplication alone predicts a smooth decline with bit
position (bit j of m reaches only product bits ≥ j and input bits ≤ 31−j).
That holds above bit 22. Below it there are steps that a smooth slope does
not explain: m0's at 14/15, and the core-width plateau at 16-20. That
plateau is why a 16-bit cut looked natural. Whether the steps move with the
shifts is not settled by one template; repeating (a) and (b) at a
non-16/15/15 template in Plan A step A4 would settle it
(`bit_sensitivity.py --base SPEC`).

**No new sub-0.10704 mixers.** 9 of the 103 are below 0.10704 (top-bit
flips), all already scored in F30-F32. Rerunning
`collect_explored32.py` also picked up the campaigns since 2026-11-22:
`explored32.csv` now has 3,365 specs, 551 of them below 0.10704 (was
1,498 and 54).

### F34. Plan A, equal-budget races at 9 shift templates: 16/15/15 still wins by ≥0.011 (exact winners; 6 races per template)

2026-11-25. Plan A steps A1-A2 (plan.md), `analysis/shift_templates.py`;
everything is in `results/shift_templates/` (54 races, ~1.5 h on the GPU
backend).

**A1 screen.** 144 templates (s0 13-18, s1 12-17, s2 12-15) × 84 starts
(64 random odd pairs, plus the 20 best known low-16-bit core pairs with
random high halves), sampled bias at 2^22. Ranked by the 10th percentile
over all starts, 16/15/15 came first, then 17/15/15, 15/15/15, 15/13/15,
18/15/15, 16/13/15, 14/15/15, 14/13/15 and 16/14/15
(`templates_ranked.csv`). The ranking is tilted toward the control because
the core starts reuse cores tuned at 16/15/15. On random starts alone the
best p10s were 16/13/15, 17/13/15 and 16/12/15.

**A2 races.** For the top 8 templates plus 16/15/15, the 3 best starts
(best core start, best random start, best start from another core)
× seeds 1, 2. Settings: `--fix-shifts`, 25 iterations, patience 6,
96 neighbours. Every winner was scored exactly.

| template | best | median | worst | best spec | BIC worst \|corr\| (2^20, 5 seeds) |
|---|---|---|---|---|---|
| 16/15/15 | **0.10471** | 0.12493 | 0.13271 | `[16 f13f3335 15 cca5d269 15]` | 0.656 |
| 15/15/15 | 0.11566 | 0.13765 | 0.18517 | `[15 c6f05553 15 7b5a2d97 15]` | 0.335 |
| 14/15/15 | 0.12879 | 0.14021 | 0.15730 | `[14 c60d1553 15 4c572da3 15]` | 1.000 |
| 17/15/15 | 0.12908 | 0.13643 | 0.17282 | `[17 a20cb335 15 4d6e2d97 15]` | 0.402 |
| 18/15/15 | 0.12959 | 0.14992 | 0.20555 | `[18 f9bc2aad 15 2da9d269 15]` | 1.000 |
| 16/14/15 | 0.14175 | 0.16420 | 0.17760 | `[16 0a3c7335 14 4668ed67 15]` | 0.313 |
| 16/13/15 | 0.15132 | 0.15983 | 0.17588 | `[16 404132cb 13 f1a9b69b 15]` | 1.000 |
| 15/13/15 | 0.16513 | 0.18025 | 0.19353 | `[15 3f587293 13 cea34975 15]` | 1.000 |
| 14/13/15 | 0.18015 | 0.19673 | 0.21400 | `[14 6b183335 13 cb9ad26d 15]` | 1.000 |

- **Under equal budget, 16/15/15 is the best template.** Its best race
  beats the next template (15/15/15) by 0.011, and its median is lower than
  every other template's median. Changing only s0 (14, 15, 17, 18) costs
  less than changing s1 (13, 14). Every s1 ≠ 15 template stays above 0.14.
- **Plan A's A3 gate is not met.** A3 needs another template's best within
  ~5% of the control's (≤ 0.110), and 15/15/15's 0.11566 is 10% above.
- **Exact output-bit pairs.** Five of the nine best winners have a worst
  BIC pair with |corr| = 1.000 (|z| = 1024 = √n). These are 14/15/15,
  18/15/15, 16/13/15, 15/13/15 and 14/13/15. In every template the worst
  output pair is (2, 17), which is s2 = 15 apart. 16/15/15, 15/15/15 and
  17/15/15 avoid an exact pair. Whether this is structural for those
  shift combinations (in the spirit of F3/F11) or specific to these
  multipliers is not yet derived.
- **Limits.** Each race has one seed per start, there are 6 races per
  template, and the budget is short. 16/15/15's record (F30, 0.09873) took
  far more effort than this, so the claim is only about equal budget. All
  templates keep s2 = 15, because no s2 ≤ 14 template reached A1's top 9.

**Sub-0.10704 mixers: 2 new**, both 16/15/15 from race T16_15_15_k0_s1:
`[16 f13f3335 15 cca5d269 15]` = 0.1047107021 and
`[16 b13f3335 15 cca5d269 15]` = 0.1066765664 (`below_10704.csv`). Their
core pairing (…3335 / …d269) is already known: the F21/F22 crossover
family has 7 others below 0.10704, best 0.10344. The race reached it from
a random high half (f13f… instead of …013335). Rerunning
`collect_explored32.py` gives `explored32.csv` 4,013 specs (was 3,365),
553 of them below 0.10704 (was 551).

### F35. Other templates: 31 of 144 have a shift-forced exact BIC pair, and new cores do not lift 15/15/15 (exact winners; one campaign)

2026-11-25. Follow-up to F34: were the other templates held back because
every start reused cores tuned at 16/15/15? Three parts, all scored by
mixlab.

**(a) Exact output pairs are often forced by the shifts.**
`analysis/exact_pair_scan.py`, `results/exact_pair_scan/`. For all 144
Plan A templates, 16 random odd multiplier pairs each, `mixlab bic` at 2^16,
seed 1. In **31 templates every draw** has a pair with |corr| = 1.000, and
in 5 more some draws do. The 31 include every F34 template that showed an
exact pair (14/15/15, 18/15/15, 16/13/15, 15/13/15, 14/13/15), so those
are capped by structure, not by their multipliers. The worst output pair is
always (k, k+s2); the flipped input bit is s0+s1+2 or s1+2 (for
example 14/15/15: input 31; 16/13/15: input 15). Clean s2 = 15 templates
include 16/15/15, 15/15/15, 17/15/15, 16/14/15, 15/16/15 and 16/16/15.
Sampled at 2^16 with one seed, so "exact" here means |corr| printed as
1.0000. F37 derives the mechanism and confirms all 144 templates.

**(b) Bit importance at two more templates** (`bit_sensitivity.py --base`,
`results/bit_sensitivity_15_15_15/`, `results/bit_sensitivity_16_14_15/`;
one base mixer each, the F34 winners).
- 15/15/15: m0's step is at bits 14/15 (flip cost 1.50× vs 1.14×), the
  same place as at 16/15/15 (F33). Changing s0 did not move it.
- 16/14/15: the step is at bits 11/12 (1.95× vs 1.22×). With s1 changed,
  it moved.
- Core width at 15/15/15: median 0.99 / 0.45 / 0.23 / 0.20 / 0.15 for
  k = 8 / 12 / 16 / 20 / 24, the same plateau shape as F33.

**(c) Template-native core search at 15/15/15.**
`analysis/native_cores.py`, `results/native_cores/15_15_15/`.
- Stage 1: 20,000 random sign-folded core pairs and 1,571 F27-style
  arithmetic pairs (q ∈ {3,5,7,9,17}), none in `explored32.csv`, plus the
  30 best 16/15/15 core pairs ("transplant"), each with the same 2 random
  high halves; sampled at 2^22 (43,256 specs, 11 min).
- Stage 2: top 300 pairs by stage-1 mean plus all transplants, 8 fresh
  high halves each, new seed. In the top 40 by median: **24 transplants**
  (of 30), 9 arithmetic (of 1,571), 7 random (of 20,000).
- Exact: best extension of the top 40 non-transplant pairs and the top 5
  transplants. Best native 0.17823, best transplant 0.17766.
- Races (`--fix-shifts`, campaign defaults: 25 iterations, patience 6,
  96 neighbours), top 10 native finalists and top 3 transplants, seeds 1, 2:

  | starts | races | best | median | worst |
  |---|---|---|---|---|
  | native cores | 20 | 0.12521 `[15 d7f34cd3 15 e9173523 15]` | 0.14377 | 0.16844 |
  | transplanted 16/15/15 cores | 6 | 0.12783 `[15 a5c2aaad 15 ca3a3597 15]` | 0.13031 | 0.15123 |
  | F34's 15/15/15 races (for reference) | 6 | 0.11566 | 0.13765 | 0.18517 |

**Reading.**
- At 15/15/15 the transplanted cores were not a handicap: they dominate
  the core screen, and their races match the native ones. That fits (b):
  15/15/15 keeps s1 = 15, and the core seems to follow s1.
- Searching 21,600 new cores found nothing that races better than F34's
  start choice did. 15/15/15 still sits ≥ 0.011 above 16/15/15's F34 best
  under a comparable budget, so the A3 gate stays unmet.
- Templates with s1 ≠ 15 are where native cores should matter most, but
  most of them have a forced exact pair (a); 16/14/15, 15/16/15 and
  16/16/15 are the clean exceptions.
- Limits: one template, one stage-1 seed, short races, n = 1 base mixer
  per bit-importance profile.

**No new sub-0.10704 mixers** (best 0.12521). Rerunning
`collect_explored32.py` gives `explored32.csv` 4,513 specs (was 4,013),
still 553 below 0.10704.

### F36. Native cores at 16/14/15: better screens, slightly better races, still ≥ 0.039 behind 16/15/15 (exact winners; one campaign)

2026-11-25. F35(c) repeated at 16/14/15, the clean template where s1 ≠ 15
and F35(b) showed m0's step moving (bits 11/12). Same script, settings and
budget: `python analysis/native_cores.py <stage> --template 16/14/15`,
`results/native_cores/16_14_15/` (21,628 pairs, 43,256 stage-1 specs,
stage 2 on 322 pairs, 45 exact finalists, 26 races; about 1.3 h).

| | 15/15/15 (F35) | 16/14/15 |
|---|---|---|
| transplants in stage-2 top 40 (of 30) | 24 | 13 |
| best exact finalist, native / transplant | 0.17823 / 0.17766 | **0.20476** / 0.22561 |
| native races (20): best / median | 0.12521 / 0.14377 | 0.14373 / 0.16628 |
| transplant races (6): best / median | 0.12783 / 0.13031 | 0.15730 / 0.16525 |
| F34 races at this template: best | 0.11566 | 0.14175 |

- **Where s1 changes, transplanted cores lose their edge in screening.**
  They fill 13 of the top 40 (24 at 15/15/15), and the best native finalist
  beats the best transplant by 0.021. The best native races beat the best
  transplant race by 0.014, but the medians are equal (0.166 vs 0.165), so
  the race advantage rests on two races.
- **The template is still far behind.** The best of 26 races (0.14373,
  `[16 9cbb674b 14 e1972539 15]`) does not beat F34's 0.14175 there, and is
  0.039 above 16/15/15's F34 best (0.10471) under a comparable budget.
- Together with F35: core origin matters a little when s1 moves, but not
  enough to close the gap between templates. The template ranking from F34
  stands.

**No new sub-0.10704 mixers** (best 0.14373). `explored32.csv` now has
4,793 specs (was 4,513), still 553 below 0.10704.

### F37. The shift-forced exact pairs follow a closed-form rule (solid: derived, exhaustive at 8-12 bits, matches all 144 F35 templates)

2026-11-25. Derives F35(a)'s observation, and with it F11's s2 = 16 pair and
the second fmix32 pair F11 left unexplained. Code: `harness/src/forced.rs`
(`forced_pairs`, `exact_pairs_exhaustive`), `mixlab forced`, tests in
`harness/tests/forced_pairs.rs`.

**Mechanism.** Odd multiplication keeps the lowest bit of an XOR
difference: if a and b first differ at bit t, then m·a and m·b agree below
t and differ at t. Flip input bit i of `[s0 m0 s1 m1 s2]` at width n:
1. v = x ^ (x >> s0) first differs at a = i − s0 (if i ≥ s0) or a = i.
2. w = m0·v first differs at a too.
3. z = w ^ (w >> s1) mixes w_k with w_{k+s1}. If a ≥ s1 + j, z is unchanged
   below bit j. Bit j is also unchanged if a > s1 + j, and always flips if
   a = s1 + j.
4. y = m1·z inherits this, so y_j never flips or always flips.
5. The final xorshift gives out_k = y_k for k ≥ n − s2, and
   out_j = y_j ^ y_{j+s2}. So for j ≥ n − 2·s2,
   Δout_j ^ Δout_{j+s2} = Δy_j is constant.

So input bit i forces the output pair (j, j+s2) for every odd multiplier
pair when max(0, n − 2·s2) ≤ j < n − s2 and s1 + j ≤ a(i) < s1 + j + s2.
The correlation is −1 when a = s1 + j and +1 when a > s1 + j. The upper
bound only excludes cases where both output flips are constant; it never
binds at 32 bits with s2 ≥ 8.

**At 32 bits** (s2 from 8 to 16) this reduces to: a template is clean iff

    s0 + s1 ≥ 2·s2   and   s0 − s1 ≤ 32 − 2·s2

checked against `mixlab forced` on all 8,649 such templates. Otherwise the
worst pair is (32 − 2·s2, 32 − s2), triggered by input s1 + 32 − 2·s2 (when
that is < s0) or s0 + s1 + 32 − 2·s2 (when < 32).
- s2 = 15: clean iff s0 + s1 ≥ 30 and s0 ≤ s1 + 2. At s1 = 15 only
  s0 ∈ {15, 16, 17} are clean, which is exactly F34's split: 14/15/15 and
  18/15/15 carry the pair, 15/15/15 and 17/15/15 do not. 16/14/15 sits on
  both boundaries (30 and 2).
- s2 = 16: the pair is (0, 16) with trigger s1 or s0 + s1, which is F3/F11.
  It is clean only when s0 + s1 ≥ 32 and s0 ≤ s1 (for example 16/16/16).
- F11's unexplained second pair, fmix32's multipliers at 16/13/15 with
  input 15 → (2, 17), is this rule: a = 15 = s1 + 2.
- Of the 14,415 32-bit templates with s2 ≤ 15, 3,815 are forced.

**Checks.**
- The rule matches F35(a) on all 144 templates: the 31 templates where
  every draw had an exact pair are exactly the forced ones. The 5
  templates where only some draws had one are multiplier-specific, not
  shift-forced.
- Exhaustively at 8, 10 and 12 bits, for every template with s2 ≤ n/2 and
  12 random multiplier pairs each (1,327 templates): every predicted
  relation holds for every input. Every predicted pair is a real
  correlation in some draw. Every pair exact in all 12 draws is predicted,
  so at these widths no other multiplier-independent exact pair exists.
- At 32 bits, the predicted relations hold on 20,000 random inputs for 4
  multiplier pairs at each of 6 forced templates.

**Limits.**
- With fewer draws (4), the s2 = n/2 templates at small widths show extra
  pairs that hold for many but not all multipliers. Output bits 0 and 1 of
  a product are linear in the input bits, so a pair through out_0 or out_1
  can be exact whenever, say, bit 1 of m1 is 0. These are
  multiplier-dependent and only reachable at s2 = n/2, which F11 already
  excludes.
- The rule covers 2-round xmx only.

**Consequence for search.** The exact-pair check no longer needs sampling.
Any template search should drop forced templates up front with
`mixlab forced` (s0 + s1 ≥ 2·s2 and s0 − s1 ≤ 32 − 2·s2 at 32 bits). The
clean region is a band around s0 ≈ s1, and it widens as s2 drops: at
s2 = 14 it allows s0 − s1 up to 4 with s0 + s1 ≥ 28. Plan A searched only
s2 ≥ 12 and ranked those templates by bias, so this finding does not
change its conclusion. It does show which templates carry the defect
regardless of multipliers.

No mixers were scored, so there are no new sub-0.10704 mixers.

### F38. Random starts only: 16/15/15 still beats 15/15/15, by more (exact winners; 20 races per template)

2026-11-25. F34's control had a head start: two of each template's three
starts reused low-16-bit cores tuned at 16/15/15. This removes it. Both
templates race only from random odd multiplier pairs: each template's 10
best random starts from F34's 2^22 screen, seeds 3 and 4 (new races; F34
used 1 and 2), same settings (`--fix-shifts`, 25 iterations, patience 6,
96 neighbours). `shift_templates.py jobs --templates 16/15/15,15/15/15
--group random --per 10 --seeds 3,4` with
`CAMPAIGN_DIR=results/shift_templates/random_only`; everything is in that
directory.

| template | races | best | Q1 | median | Q3 | worst | best spec |
|---|---|---|---|---|---|---|---|
| 16/15/15 | 20 | **0.11561** | 0.12978 | 0.13983 | 0.14988 | 0.16909 | `[16 280f366d 15 aa364ae7 15]` |
| 15/15/15 | 20 | 0.13663 | 0.15342 | 0.16296 | 0.18239 | 0.20987 | `[15 761b52ad 15 152dcb27 15]` |

- **The gap survives and widens.** The median gap is 0.023 (F34, with
  cores: 0.013); the best-race gap is 0.021 (F34: 0.011). A 16/15/15 race
  beats a 15/15/15 race in 87% of the 400 pairs (Mann-Whitney U = 348), and
  a permutation test on the median gap gives p < 0.001 (20,000 shuffles).
  9 of the 20 16/15/15 races beat the best 15/15/15 race.
- **Tuned cores helped both templates, not just the control.** Without them
  16/15/15's best drops by 0.011 (0.10471 â†’ 0.11561) and 15/15/15's by 0.021
  (0.11566 â†’ 0.13663). This fits F35: the core follows s1, and 15/15/15
  keeps s1 = 15, so 16/15/15 cores transfer there.
- **BIC** (2^20, 5 seeds, best winner): 16/15/15 worst |corr| 0.426,
  15/15/15 0.354; worst pair (2, 17) in both, no exact pair.
- **Consistency check.** The best random start at 16/15/15 is the one F34
  raced with seeds 1, 2 (0.11796, 0.13189); seeds 3, 4 give 0.13302 and
  0.11561.
- **Limits.** Two templates; one screen seed picks the starts; 2 seeds per
  start. Same iteration budget for both templates. Races took 5-25 s
  against F34's 50-175 s because this ran on new, much faster hardware
  (all 40 races in 8 min); wall times before 2026-11-25 evening are not
  comparable with later ones.

F34's ranking stands, and the reason is not the control's head start:
16/15/15 is the better template from random starts too.

**No new sub-0.10704 mixers** (best 0.11561). `explored32.csv` now has
5,349 specs (was 4,793), still 553 below 0.10704.

### F39. The forced-pair rule extends to any number of rounds, and races can now avoid forced templates (solid: exhaustive at 8-14 bits for 1-4 rounds)

2026-11-25. Generalises F37. Code: `forced::forced_pairs_rounds`,
`forced::shifts_clean`, `mixlab forced --shifts S0/S1/S2/S3...`,
`mixlab race --clean-shifts`; tests in `harness/tests/forced_pairs.rs` and
`harness/tests/shift_templates.rs`.

**Rule.** For a k-round xmx with shifts s0, s1, …, sk, follow c, the
lowest bit at which a run with input bit i flipped differs from the
original:
- The first xorshift gives c = i − s0 (if i ≥ s0) or c = i.
- Every odd multiply keeps c (F37).
- A middle xorshift s gives c → c − s if c ≥ s. Bit c − s then mixes the
  changed bit c into an unchanged bit, and every lower bit mixes two
  unchanged bits. If c < s, the bits below c pick up the multiply's
  unpredictable changes above c, and nothing stays forced.
- After the last multiply, the final xorshift s_k forces (j, j + s_k) for
  max(0, n − 2·s_k) ≤ j < n − s_k with j ≤ c < j + s_k. The correlation is
  −1 when j = c and +1 when j < c.

So a template is forced only if
max(s0 − 1, n − 1 − s0) ≥ s1 + … + s_{k−1} + max(0, n − 2·s_k): the first
xorshift must leave a change high enough to survive every middle shift.
With 2 rounds this is F37; with 1 round there are no middle shifts.

**Checks** (the F37 protocol, 12 random multiplier lists per template; 8
for 4 rounds). Every predicted relation holds for every input. Every
predicted pair is a real correlation in some draw. Every pair exact in all
draws is predicted.
- 1 round at 8, 10, 12 and 14 bits, every template with s1 ≤ n/2: 178 of
  230 forced.
- 2 rounds at 8, 10 and 12 bits (F37).
- 3 rounds at 8 and 10 bits: 332 of 5,017 forced.
- 4 rounds at 8 bits: 79 of 9,604 forced.

At these widths, no other multiplier-independent exact pair exists for
1-4 rounds.

**Published mixers.**
- triple32 `[17 ed5ad4bb 11 ac4c1b51 15 31848bab 14]` is clean with a wide
  margin: it would need c ≥ 11 + 15 + 4 = 30 after the first xorshift, and
  can reach at most 16.
- mx3's 64-bit shifts 32/29/32/29 are clean.
- In general, three or more rounds with shifts near n/2 are clean, because
  the middle shifts add up past anything the first xorshift can leave. The
  defect is a 1- and 2-round problem.

**Race guard.** `mixlab race --clean-shifts` (`RaceCfg::clean_shifts`)
skips every neighbour whose shifts are forced, and logs a `start_forced`
line if the start itself is. This replaces `--max-s2` as the defect guard:
`--max-s2 16` only covers F11's s2 ≥ n/2 case, while the 31 forced F35
templates have s2 ≤ 15. In the 8-bit test, free races from `[4 ad 3 97 3]`
reach forced templates, and the same races with the flag never do. The
flag is opt-in, so earlier campaigns reproduce unchanged. Races with
`--fix-shifts` at a clean template (all Plan A work on 16/15/15) cannot
reach a forced template anyway.

No mixers were scored, so there are no new sub-0.10704 mixers.

### F40. The shortest forced parity has weight three for every recorded sub-0.10704 mixer

`mixlab forced --parity --spec SPEC` reports the smallest number of output
bits whose XOR has a fixed response to a single input-bit flip under the
F39 rule. It prints every witness tied at that weight. The score depends on
the shift schedule and holds for any odd multipliers.

If the lowest difference reaching the final xorshift is bit `c`, the first
`c+1` pre-shift bits have fixed differences. The inverse final shift of
distance `s` expresses pre-shift bit `j` as the XOR of output bits
`j, j+s, j+2s, ...`. Within each residue class modulo `s`, XORing adjacent
fixed rows gives singletons. Keep the last fixed row as a suffix. These
singletons and suffixes form a basis on disjoint supports, so the smallest
basis mask is the minimum over every nonempty combination.

| 32-bit mixer | Exact avalanche bias | Shortest forced parity | Witness |
|---|---:|---:|---|
| F30 `[16 4b0332d3 15 549a3597 15]` | 0.09873 | 3 | Input 15 or 31 flips XOR of outputs 0, 15, 30 |
| F21 `[16 9c013335 15 335a2d97 15]` | 0.10207 | 3 | Same as F30 |
| F18 `[16 6870aaad 15 f452f593 14]` | 0.13168 | 3 | Input 15 or 31 flips XOR of outputs 0, 14, 28 |
| `lowbias32` | 0.17353 | 2 | Input 15 or 31 flips XOR of outputs 0, 16 |
| `[16 de0f5553 16 735a2d97 15]` | 0.19136 | None found | Best bias among such two-round entries in `explored32.csv` |
| `triple32` | 0.02089 | None found | Three-round reference |

The 5,349 entries in `results/explored32.csv` cover 37 shift schedules.
Of those entries, 4,786 have weight three, 552 have weight two, and 11
have no witness under this rule. All 553
entries below 0.10704 use 16/15/15 and share F30's witness. The check
therefore gives no new ordering among those leaders. F18's candidate has
the same weight as F30 despite a much lower measured worst pair correlation,
so both measurements are useful. A schedule with no witness can still have
dependencies outside the propagated-prefix rule.

### F41. Two-bit input differences force output parities even in triple32

The F39/F40 proof extends to a fixed XOR input mask `d`. The first
xorshift turns it into `d ^ (d >> s0)`. Let `a` be the index of the lowest
set bit in that mask. Every odd multiplication preserves that index. If
`a` is at least the sum of the middle shifts, the lowest difference just
before the final xorshift is `c = a - sum(middle shifts)`. Pre-shift bits
below `c` stay fixed and bit `c` always flips. The inverse final
xorshift recovers each such bit `j` as the XOR of output bits
`j, j+s, j+2s, ...`, where `s` is the final shift. If `a` is below
the sum, this rule yields no witness.

In both examples below the two input flips cancel the low copy made by
the first xorshift, leaving bit 31 as the only difference. Bit indices
are zero-based from the least significant bit.

| Mixer | Input bits flipped together | Pre-final lowest difference | Fixed output responses |
|---|---|---:|---|
| F30 `[16 4b0332d3 15 549a3597 15]` | 15, 31 | 16 | Bit 0 stays fixed. Bit 1 always flips. |
| `triple32 [17 ed5ad4bb 11 ac4c1b51 15 31848bab 14]` | 14, 31 | 5 | XOR of bits 4 and 18 stays fixed. XOR of bits 5 and 19 always flips. |

These responses hold for every input and every choice of odd multipliers
at the listed schedules. Spot checks matched all four predictions on
100,000 uniform 32-bit inputs per mixer using Python's
`random.Random(39)` and the listed constants.

The rule gives the following results over all 496 weight-two input masks
at width 32. Each mask is counted once, at its shortest forced output
parity under F40's basis argument. When `0 <= c < s`, that weight is
`1 + floor((31 - c) / s)`. When `c >= s`, two fixed inverse rows
spaced by `s` XOR to a singleton.

| Schedule | Weight 1 | Weight 2 | Weight 3 | No witness under the rule |
|---|---:|---:|---:|---:|
| `16/15/15` (F30) | 2 | 13 | 1 | 480 |
| `16/15/14` (F18) | 3 | 10 | 3 | 480 |
| `16/16/15` | 1 | 13 | 2 | 480 |
| `17/11/15/14` (triple32) | 0 | 2 | 4 | 490 |

Report input-mask weight alongside output-parity weight in future
structural screens. Both `16/16/15` and `triple32` have no single-bit
witness under F40, yet both have two-bit witnesses. A candidate experiment
is to put an invertible rotate-XOR layer between the multiplies and measure
forced parities, avalanche bias, and throughput. Applying another invertible
linear layer only at the output preserves the fixed linear response under
a change of output mask. See the rotate-XOR controls `rrmxmx` and `nasam`
in `harness/src/refs.rs`.

### F42. Round traces for MD5, SHA-256, and SHA3-256

An instrumented Python run used 128 random 32-byte messages from
`random.Random(39).randbytes(32)`. Each message was compared with two
variants, separately flipping the low bit of byte 0 and byte 31. All final
digests matched Python's `hashlib`. The table gives mean Hamming distances
of the working state for the byte-0 flip. An update is one of MD5's 64
steps, one SHA-256 round, or one Keccak-f[1600] round.

| Algorithm | State bits | After 1 update | After 2 | After 3 | After 8 |
|---|---:|---:|---:|---:|---:|
| MD5 | 128 | 1.09 | 3.30 | 6.98 | 55.15 |
| SHA-256 | 256 | 3.65 | 25.95 | 56.95 | 127.27 |
| SHA3-256's Keccak permutation | 1,600 | 21.99 | 335.86 | 800.45 | 798.55 |

- MD5 injects the changed message word through addition and rotation
  into one working word. For byte 0, all four working words differed
  after four steps. The byte-31 flip first entered at step 8.
  [MD5 specification](https://www.rfc-editor.org/rfc/rfc1321.html)
- SHA-256 injects the changed message word into `T1`, which updates two
  working words. For byte 0, all eight working words differed after
  four rounds. The byte-31 flip first entered at round 8.
  [SHA-256 processing specification](https://www.rfc-editor.org/rfc/rfc6234.html#section-6.2)
- Keccak absorbs both tested bytes before the first round. The column
  mixing step `θ` spreads a one-bit difference to exactly 11 bits.
  The rotations `ρ` and lane permutation `π` preserve that count.
  The nonlinear step `χ` produced 16–28 changed bits for the byte-0
  flip in round one. The round constant added by `ι) cancels in the XOR
  difference.
  [Keccak specification](https://keccak.team/keccak_specs_summary.html)

Keccak's designers also tested differences that cancel in the column
parities. Two changed bits in the same column leave every column parity
unchanged, so `θ` passes that difference through unchanged. The
rotations and lane permutation can then move those changes into different
columns. This is the design lesson behind F41. Test input differences
chosen to cancel in the early mixing layer, and track whether later
layers disperse them. The table samples ordinary diffusion at two bit
positions and establishes no all-input property for the full digests.
[Keccak reference, §§2.4.3 and 4](https://keccak.team/files/Keccak-reference-3.0.pdf)
· [On Alignment in Keccak](https://keccak.team/files/KeccakAlignment.pdf)

### F43. A 1,005-race sweep from unseen cores at 16/15/15: 6 new sub-0.10704 mixers (best 0.10394), and races drift back to the known basin (exact winners; one race per start)

2026-11-25, on the new hardware (F38). Do good 16/15/15 mixers exist
outside the lineage that produced the current best? `native_cores.py` with
`--template 16/15/15 --dir sweep_16_15_15` (state in
`results/sweep_16_15_15/`):

- **Stage 1:** 200,000 random odd core pairs (low 16 bits of m0, m1) and
  1,598 F27 arithmetic pairs, all absent from `explored32.csv` after sign
  folding, plus the 30 best known pairs as controls; 2 random high halves
  each, sampled at 2^22 (403,256 specs, 39 min, gen seed 7).
- **Stage 2:** top 2,000 pairs by stage-1 mean plus all controls, 8 fresh
  high halves each (16,208 specs, 2 min).
- **Exact:** best extension of the top 1,000 new pairs and the top 5
  controls (1,005 specs, 108 s).
- **Races:** one race from each (`--fix-shifts`, 25 iterations, patience 6,
  96 neighbours, seed 1): 1,005 races, 3.6 h.

**Screen.** Known cores still lead stage 2 (ranks 1-5 and 20 of the top
40). The best new pair, `5353/4add`, is 6th.

**Races.**

| quantile | 1% | 5% | 10% | 25% | 50% | 75% |
|---|---|---|---|---|---|---|
| exact bias of winner | 0.11205 | 0.11897 | 0.12424 | 0.13238 | 0.14236 | 0.15420 |

8 winners are below 0.11, 24 below 0.115. The 5 control races: best
0.10893, median 0.11562.

| bias | winner | m0 / m1 core (folded) | known before? | BIC worst \|corr\| (2^20, 3 seeds) |
|---|---|---|---|---|
| **0.10394** | `[16 e63f2ab3 15 7291c9a9 15]` | 2ab3 / 3657 | m0 core yes (best 0.1117), m1 no | 0.627 |
| 0.10672 | `[16 9340cab5 15 a2b9ad19 15]` | 354b / 52e7 | neither | 0.667 |
| 0.10683 | `[16 1f00d54d 15 22b5cb29 15]` | 2ab3 / 34d7 | both halves, not as a pair | 0.667 |
| 0.10706 | `[16 c73f2acb 15 d672b635 15]` | 2acb / 49cb | m0 yes, m1 no | |
| 0.10863 | `[16 d83cd54b 15 e9c6b4e5 15]` | 2ab5 / 4b1b | neither | |

The 0.10683 winner was reached twice, from two different starts.

- **Races do not stay where they start.** 968 of 1,005 races changed a
  low-16-bit core, so a start's "new core" is not the winner's. Winners
  drift toward m0 cores near the alternating pattern 2aab/2aad (224 of
  1,005 winners within 3 bits, against 154 starts; 45 of the top 100) and
  m1 cores near 34xx-36xx, the region the current best lives in
  (m1 core 3597).
- **The start's exact bias does not predict the race result.** Spearman
  between start bias and winner bias is 0.07 over 1,005 races. Starts
  ranged 0.149-0.35; the best winner came from a start at 0.319. So the
  screen picks plausible starts, but race luck dominates which ones end
  low. Many short races from diverse starts beat a few chosen ones.
- **No new best.** The best winner, 0.10394, would have ranked among the
  F22-F23 crossover children; it is 5% above the current best (0.09873).
  The one winner with both core halves new (354b/52e7, 0.10672) is the
  most distinct new family.
- **Limits.** One seed per start; each "family" is one race; BIC only for
  the top 3 (none has an exact pair, as F37 predicts for 16/15/15).

**Sub-0.10704 mixers: 6 new**: the 3 winners above (`below_10704.csv`) and
3 earlier incumbents of the 0.10394 race (`[16 a63f2ab3 15 7291c9a9 15]`
0.10519, `8e3f2ab3`/`7291c9a9` 0.10601, `8e3f2ab3`/`f291c9a9` 0.10623).
With F44, rerunning `collect_explored32.py` gives `explored32.csv` 18,416
specs (was 5,349; most of the growth is the sweep's race incumbents), 591
of them below 0.10704 (was 553).

### F44. The current best is a radius-3 local optimum (exact near misses; racing for the rest)

2026-11-26. F30's `[16 4b0332d3 15 549a3597 15]` (0.09873) had never had a
radius-2 check. `gen_radius2_cands.py` now takes a radius argument; radius 3
under TheIronBorn's move set (flip bit 1-31 of m0 or m1, shift Â±1, moves
may repeat) gives 52,601 neighbours. Each was raced against the centre
(`mixlab race --candidates`, z = 3, cap 2^28; 12 chunks, 2 min in all;
`results/radius3_4b03/run.sh`).

- **None is better.** 52,292 were dropped as worse by racing; 309 reached
  the cap without being shown worse, and all 309 were then scored exactly
  (`exact.csv`, 34 s): none beats the centre.
- **The closest neighbours are top-bit flips**, which F30-F32 had already
  swept: `[16 4b0332d3 15 d49a3597 15]` 0.09906 (m1 bit 31),
  F29's `cb0332d3` 0.09908, and both together 0.09937. 104 of the 309 are
  below 0.10704.
- So the current best is a local optimum out to radius 3 under this move
  set. This rests on F13's validated racing drop rate for the 52,292
  sampled verdicts; the 309 near misses are exact. Threat #3 now applies
  only to radius â‰¥ 4 or other move sets.

**Sub-0.10704 mixers: 32 new**, all radius-3 neighbours of F30
(0.09906-0.10703).

### F45. Follow-up of the F43 families: the new 354b/52e7 family climbs to `[16 87c0cab5 15 62b9ad19 15]` = 0.10018 (exact; one climb)

2026-11-26. `analysis/family_followup.py`, `results/family_followup/`.
The two most interesting F43 winners, `2ab3/c9a9` (0.10394) and
`cab5/ad19` (folded 354b/52e7, both halves unseen before F43; 0.10672).

**Multi-seed races** (`--fix-shifts`, campaign budget; 40 jobs, 10 min):

| family | sweep | R: restart from F43 start, seeds 2-9 | C: continue from winner, seeds 2-9 | K: winner's low-16 core, 8 exact high halves â†’ race (4 jobs) |
|---|---|---|---|---|
| 2ab3/c9a9 | 0.10394 | best 0.10649, median 0.13874 | all 0.10394 | best 0.11487, median 0.12281 |
| cab5/ad19 | 0.10672 | best 0.10565, median 0.12424 | best 0.10618 (`a340cab5`) | best 0.12134, median 0.12706 |

- F43's 0.10394 was a lucky race: none of 8 restarts from its start got
  below 0.106. Racing from either winner with new seeds barely moves it.
- Neither family's quality sits in its low 16 bits alone (K arm 0.115+),
  which fits F33 (m1 bits 16-21 matter in context).
- The best cab5 restart drifted to a different core,
  `[16 6900d535 15 92b9b519 15]` = 0.10565.

**Radius-3 checks** (`gen_radius2_cands.py ... 3`, every neighbour raced,
accepted and near-miss neighbours scored exactly; 767 exact):
- `[16 e63f2ab3 15 7291c9a9 15]` and `[16 6900d535 15 92b9b519 15]` are
  radius-3 optima.
- `[16 a340cab5 15 a2b9ad19 15]` is not: m0 top-byte moves win, and
  `[16 87c0cab5 15 a2b9ad19 15]` = **0.10056** exact.

**Iterated radius-3 climb** from 0.10056 (`climb.sh`): step 1 moves m1's
top bits to `62b9ad19` = **0.10018**; step 2 finds nothing better (best
neighbour 0.10023). Exact sweeps of each top byte (256 each) and of the
16 Ã— 16 best byte pairs: 0.10018 is optimal in all three.

| | spec | exact bias | BIC worst \|corr\| (2^20) |
|---|---|---|---|
| current best (F30) | `[16 4b0332d3 15 549a3597 15]` | 0.09873 | 0.602 |
| **new family best** | `[16 87c0cab5 15 62b9ad19 15]` | **0.10018** | 0.667 (3 seeds) |

- **A second basin.** 0.10018 is 1.5% above the current best, from a core
  pair (354b/52e7) that no earlier search had touched, and it got there
  in one sweep race plus 3 local-search steps (about 20 min in all). The
  current best's lineage took F20-F30.
- **The same top-byte effect.** As in F29-F30, the last 5% came from
  m0's and m1's top bits, after the low bits had settled.
- **Limits.** One climb; racing verdicts for the ~50k worse neighbours per
  step (F13 drop rate); the joint top-byte check covered only the 16 best
  values of each byte (F32 found the bytes act almost additively). The
  full 65,536-pair joint sweep was started and stopped, because another
  session's CPU campaign was running on all cores (`joint_p24_partial.csv`).

**Sub-0.10704 mixers: 232 new** (188 now in the cab5 family, 47 in
2ab3). `explored32.csv` now has 20,555 specs (was 18,416), 823 below
0.10704 (was 591).

### F46. Parity-free templates do not race better: 16/16/15 is far behind 16/15/15 (exact winners; 20 races)

2026-11-26. Tests whether removing F40's forced parity buys bias.

**Parity scan.** `mixlab forced --bits 32 --shifts S0/S1/S2 --parity` over
all 405 templates with s0, s1 in 12-20 and s2 in 12-16:

| shortest forced parity | templates | meaning |
|---|---:|---|
| 2 | 120 | the F37 forced pairs |
| 3 | 160 | F37-clean, still a forced 3-bit parity (16/15/15, 15/15/15, 17/15/15, 15/16/15, 17/16/15, 16/15/14) |
| none | 125 | no forced parity under the F39 prefix rule |

The 125 are exactly **s0 ≤ s1 and s0 + s1 ≥ 32**, 25 per s2 value, the same
band for every s2 from 12 to 16. This is read off the grid, not derived.
Before this campaign `explored32.csv` held 1-2 specs for each of these
templates (16/16/15: 2, best 0.191).

**Races.** F38's protocol at 16/16/15: the 10 best random starts of F34's
2^22 screen, seeds 3 and 4, `--fix-shifts`, 25 iterations, patience 6, 96
neighbours, run with `--cpu` (about 2 h, alongside another GPU campaign, so
wall times are not comparable). `CAMPAIGN_DIR=results/shift_templates/random_16_16_15`.

| template | races | best | median | worst |
|---|---|---|---|---|
| 16/15/15 (F38) | 20 | 0.11561 | 0.13983 | 0.16909 |
| 15/15/15 (F38) | 20 | 0.13663 | 0.16296 | 0.20987 |
| 16/16/15 | 20 | **0.16261** `[16 a6f95535 16 a1b25947 15]` | 0.20109 | 0.30144 |

- **16/16/15 is worse than both.** Median gap to 16/15/15 is 0.061, and even
  its best race is 0.047 above 16/15/15's best.
- **No family.** The winners share no core; the second best is
  `[16 20239657 16 f4d734a3 15]` (0.16379).
- **BIC** (2^20, 5 seeds, best winner): worst |corr| 0.335 at pairs (0, 17)
  and (1, 17); no exact pair.
- **Reading.** Having no forced parity under F40's rule does not predict
  low bias in 2-round xmx; the record template carries a weight-3 parity
  and wins by a wide margin. The other parity-free templates (16/16/14,
  15/17/15, 16/17/15, ...) were not raced.
- **Limits.** One template raced; random starts only (F35/F36: cores follow
  s1, so native cores might help, and F36 saw gains of about 0.01 at
  16/14/15); one screen seed picks the starts; the parity scan is the
  prefix rule only (F40's caveat).

**No new sub-0.10704 mixers** (best 0.16261). `collect_explored32.py` now
reports 20,570 exact specs.

### F47. The gaps in the atlas are empty: crosses between families fail, and quality collapses within a few bits of the best (exact; 16 crosses, 1,287 probes)

2026-11-26. Prompted by the Mixer Bit Atlas (`viz/explorer.html`) after
`collect_explored32.py` picked up F43-F46 (1,497 → 20,570 specs). Its
"bias against distance from the reference" panel at 16/15/15 shows clumps:
columns at fixed low-16 distances, and three clumps at all-64 distance from
F30. This tests whether the gaps between them hide good mixers.

**What the clumps are** (distance from F30, negation folded on bit 31 as
the atlas does):

| all-64 distance | specs | best | median | sub-0.10704 | what they are |
|---|---:|---|---|---:|---|
| 0-11 | 568 | 0.09873 | 0.110 | 131 | F30's own family (crossover children, radius-3 neighbours) |
| 12-19 | 210 | 0.10830 | 0.14 | 0 | thin |
| 20-43 | 16,873 | 0.09906 | 0.154 | 548 | race winners from unrelated starts; two unrelated 64-bit words differ in ~32 bits, so they pile up there |
| 48-59 | 474 | 0.10004 | 0.108 | 143 | almost all F30's family in mirrored form (core pair cd2d/ca69: 435): `34fccd2d` = −(`4b0332d3` ^ 0x80000000), core `cd2d` = `32d3` ^ `fffe` |

The low-16 columns are the same effect: crossover children carry family
cores unchanged, so their core distance to F30 takes a few fixed values
(0, 11, 15, 30 = mirrored core). The 48-59 clump is a display artifact of
folding on bit 31 alone; the core matrix already merges c and c ^ `fffe`.

**Whole-multiplier crosses between families.** The atlas's core matrix
lists 71 never-tried pairs among the 12 best m0 and 12 best m1 cores; its
top suggestions cross F30 with F45. The 12 suggested children plus 4 more
F30 × F45 crosses (`results/atlas_untried_crosses.txt`, `mixlab exact
--list`, 2 s): **all 16 lie between 0.10924 and 0.17443.** Best
`[16 783f354b 15 549a3597 15]` = 0.10924 (F45's m0 with F30's m1); F30's
m0 with F45's m1 `62b9ad19` = 0.12888. m0 and m1 are co-adapted: a strong
m1 does not carry over to another family's m0. The matrix's "untried
strong pairs" heuristic is a poor guide.

**Distance profile of F30.** `analysis/distance_profile.py` draws random
mutants of `[16 4b0332d3 15 549a3597 15]` with exactly k flipped bits
(never bit 0), in bits 1-31 of both multipliers ("any"), 1-15 ("low") or
16-31 ("high"); 40 per (region, k), duplicates dropped, 1,287 specs, all
exact (`results/distance_profile/best_f30.*`, 145 s on the GPU).

| k | any: best / median | high only: best / median | low only: best / median |
|---:|---|---|---|
| 1 | 0.09908 / 0.139 | 0.09906 / 0.110 | 0.13354 / 0.151 |
| 2 | 0.10797 / 0.156 | 0.10013 / 0.125 | 0.13036 / 0.250 |
| 3 | 0.12412 / 0.234 | 0.10583 / 0.155 | 0.13766 / 0.387 |
| 4 | 0.16638 / 0.292 | 0.11112 / 0.155 | 0.17704 / 0.436 |
| 8 | 0.22697 / 0.666 | 0.12251 / 0.239 | 0.24642 / 1.461 |
| 16 | 0.29416 / 1.466 | 0.15497 / 0.282 | 0.45731 / 2.318 |
| 24 | 0.61564 / 1.881 | 0.15301 / 0.228 | 0.24521 / 0.925 |

(k = 1 has only 30/13/10 distinct mutants.) Sub-0.10704 probes: 13, all at
k ≤ 3, almost all top-bit flips F44 had already found.

- **The gaps hold bad mixers.** By k = 4 no probe is within 0.004 of
  0.10704; at k ≥ 8 the median is that of a random mixer. The 20-43
  clump's median of 0.154 comes from racing, not from that region being
  good. There are about 5 × 10^14 mixers at distance 16; sampling them at
  random is not a search.
- **The cleanest direct test of the low-bit core so far.** One flipped
  core bit (bits 1-15) already costs ≥ 0.035 (best 0.13354). One flipped
  high bit often costs nothing; even 24 high flips keep the median at
  0.23, far better than 24 low flips' 0.93. This fits F10/F16, and F33's
  caveat that some high bits matter in context.
- **Limits.** One centre (F30); 40 draws per cell; folding on bit 31 in
  the distance table.

**Atlas.** `collect_explored32.py` now labels `distance_profile/` and
`atlas_untried_crosses*` as a "Probes" origin, so they can be
highlighted in the scatter, where they fill the gaps well above the race
floor.

**Sub-0.10704 mixers: 1 new**, `[16 4f0332d3 15 749a3597 15]` = 0.10585
(a k = 2 high-bit probe). `explored32.csv` now has 21,806 specs, 824 below
0.10704.

### F48. Races from mid-distance mutants of F30: its basin is about 4 bits wide, and past 12 flips a start is no better than a random one (exact winners; 112 races)

2026-11-26. Follow-up of F47: instead of sampling the gaps at random, race
from them. `analysis/midstart_races.py` draws 8 starts per arm by flipping
k random bits of F30 `[16 4b0332d3 15 549a3597 15]` (never bit 0): in
bits 1-31 of both multipliers ("any", k = 4, 8, 12, 16, 24) or bits 16-31
only ("high", k = 8, 16). Each start is raced with seeds 1 and 2 under
F38's protocol (`--fix-shifts`, 25 iterations, patience 6, 96 neighbours,
`campaign.py`); everything is in `results/midstart_f30/`. Core distances
below count a multiplier and its negation as the same.

| arm | races | start median | best winner | median | worst | sub-0.10704 | on F30's core | exactly F30 |
|---|---:|---|---|---|---|---:|---:|---:|
| any 4 | 16 | 0.370 | **0.09873** | 0.11358 | 0.13545 | 6 | 7 | 6 |
| any 8 | 16 | 1.309 | 0.10306 | 0.11902 | 0.15007 | 3 | 2 | 0 |
| any 12 | 16 | 0.841 | 0.10571 | 0.12427 | 0.18078 | 1 | 0 | 0 |
| any 16 | 16 | 1.179 | 0.11208 | 0.13997 | 0.18546 | 0 | 0 | 0 |
| any 24 | 16 | 1.223 | 0.11133 | 0.14124 | 0.16778 | 0 | 0 | 0 |
| high 8 | 16 | 0.246 | **0.09873** | 0.10752 | 0.12334 | 8 | 8 | 1 |
| high 16 | 16 | 0.353 | 0.10105 | 0.11754 | 0.14651 | 1 | 3 | 0 |
| F38 random starts | 20 | | 0.11561 | 0.13983 | 0.16909 | 0 | | |

- **The basin is narrow.** From 4 random flips, 6 of 16 races climb back
  to F30 exactly; from 8 flips none do, and from 12 none even keep its
  core. Winners end *further* from F30 than their starts (median all-64
  distance 4 → 7, 8 → 12.5, 12 → 16, 16 → 19.5): racing does not pull
  back toward the best, it settles in whatever basin is nearest.
- **Past about 12 flips the head start is gone.** The any-16 and any-24
  medians (0.1400, 0.1412) match F38's random starts (0.1398). The
  any-16 and any-24 starts sit 6-10 and 9-12 core bits from F30.
- **High-bit perturbations are recoverable, core ones are not.** Starts
  with an intact core (high 8) give the best median (0.1075) and 8 sub-
  0.10704 winners, but race back to F30 itself only once in 16. High 16
  keeps 3 of 16 winners on the core. This repeats F47's asymmetry
  under search.
- **Nearby cores, none better.** Winners below 0.11 sit on 7 cores, all
  within a few bits of F30's: 32d3/3597 (15), 4d2d/3597 (5; core bit 15
  flipped, best `[16 4f0fb2d3 15 ad1a3597 15]` 0.10450), 4cd3/3597
  (0.10532), 32d3/34d7 (`[16 e20332d3 15 84ca34d7 15]` 0.10571),
  34cb/3597, 32cb/3593, 2d2d/4a69. No race found a new family below
  0.10.
- **Seeds disagree.** For 55 of 56 starts the two seeds end at different
  winners, so a single race per start says little about the start.
- **Limits.** One centre; 8 starts per arm; F38 is the only random-start
  comparator at this budget. The first 14 races ran on a mixlab build
  without GPU support (4-12 min each; identical counts), the rest on the
  GPU (median 15 s), so wall times are not comparable within the run.
  `any4_i6_s1` was interrupted and resumed (`campaign.py` continues from
  the last incumbent with a fresh neighbour seed).

**Reading.** Random restarts near F30 are only worth it within about 4-8
flips, and then mostly re-find F30. The gaps between atlas clumps are
neither hiding nor leading to good mixers. New families have to come
from new cores (as F43/F45 did), not from perturbing the current best.

**Sub-0.10704 mixers: 25 new** (all from race incumbents near F30's
core; best `[16 8ffb32d3 15 d49a3597 15]` = 0.10093). `explored32.csv`
now has 23,232 specs, 849 below 0.10704. `collect_explored32.py` labels
these races as "Mid-distance races".

### F49. 16-bit: a 6x faster exact kernel; TheIronBorn's `[8 a3d3 7 4b2d 9]` = 7.25294 is the exact optimum of 8/7/9, and nothing on 12 other exhausted triples comes within 4% (exact; 8 races, 12 exhaustive triples)

2026-11-26. **Kernel.** `harness/src/fast16.rs` scores widths 9-16 in 32
u16 lanes with explicit AVX-512BW intrinsics (`vpmullw`), with a portable
fallback. It tabulates y = x ^ (x >> s0) and h(x) once, then does one
Harley-Seal pass per input bit. Counts are bit-identical to `fast32`
(`tests/fast16.rs`, widths 9-16, 1-4 rounds; the fallback was tested with
`-C target-cpu=x86-64-v3`). Throughput for 16-bit 2-round on 24 threads:

| path | configs/s |
|---|---:|
| GPU (one launch per config; what `exact --list` used by default) | ~5,700 |
| `fast32` CPU | ~26,000 |
| `fast16`, array form (LLVM left it scalar) | ~32,000 |
| **`fast16`, AVX-512BW intrinsics** | **~158,000** |

The array form compiled to scalar `imull`, and the emitted assembly has
no vector multiplies for `fast32` either, so fast32's "auto-vectorises"
note does not hold for this build. `exact::exact_xmx` now sends widths
9-16 to `fast16` on the CPU unless `--gpu` is given. Per row, the
kernel's `exact_ms_bounded` stops once the rows done so far exceed a
bound, but no command uses it yet.

**Races.** `analysis/memetic16.py`: 8 races (seed 1), each from 256 random
2-round mixers with shifts 4-12. Every generation exactly scores 3,000
crossover/mutation children plus the full 1-flip neighbourhood of the top
16 and the 2-flip neighbourhood of the best. The population is 64, with at
most 16 per shift triple; each race has patience 40. In total 682,908
distinct configs over 821 shift triples were scored in a few minutes.
Results are in `results/memetic16/run1/` (`exact.csv.gz` holds every score).

| race | best | bias | gen of best |
|---:|---|---:|---:|
| 2, 7 | `[8 a3d3 7 4b2d 9]` | **7.25294** | 27, 23 |
| 4 | `[8 84d3 7 34d3 9]` | 7.55857 | 9 |
| 5 | `[8 8c4b 7 3cd3 9]` | 7.71893 | 6 |
| 0 | `[8 242d 7 2ccb 9]` | 7.72804 | 10 |
| 1 | `[8 53cb 7 1b2d 7]` | 7.74078 | 6 |
| 6 | `[9 f11b 7 d34b 7]` | 7.81745 | 18 |
| 3 | `[9 7b35 7 eccb 8]` | 8.25851 | 5 |

- Two independent races end exactly on TheIronBorn's published mixer
  (hash-prospector #19, 7.25294). No scored config is below it. The best
  of the other shift triples is `[6 5c23 7 52d3 9]` = 7.56831.
- hash-prospector's `hash16_xm2` (8.59051) is beaten within a few
  generations by every race.
- Every race but 3 ends at s1 = 7, and 5 of 8 at 8/7/9.

**Exhaustive check.** `mixlab exhaust --bits 16 --shifts S0/S1/S2
--max-score 8` scores all 2^30 odd multiplier pairs of one triple with
`exact_ms_bounded`, and keeps every mixer whose bias is <= 8. Rows are
taken from the top input bit down. The test is `exhaust2_matches_brute_force`
(10 bits, all pairs). The run on 8/7/9 took 1,301 s; the others took
15-25 min each, 24 threads. `analysis/queue_exhaust16.sh` queues triples.
Every kept mixer is in `results/exhaust16/s<S0>_<S1>_<S2>.csv`. The
runner-up triples are the next 12 by best race score.

| triple | exact optimum (all 2^30 pairs) | bias | race best | kept (<= 8) |
|---|---|---:|---:|---:|
| 8/7/9 | `[8 a3d3 7 4b2d 9]` | **7.25294** | 7.25294 | 239 |
| 8/7/7 | `[8 dc53 7 64d3 7]` | 7.56300 | 7.74078 | 42 |
| 6/7/9 | `[6 5c23 7 52d3 9]` | 7.56831 | 7.56831 | 74 |
| 7/7/8 | `[7 84d3 7 2f2d 8]` | 7.75270 | 8.6458 | 4 |
| 9/7/7 | `[9 f11b 7 d34b 7]` | 7.81745 | 7.81745 | 3 |
| 9/6/8 | `[9 c363 6 3693 8]` | 7.85868 | 7.85868 | 4 |
| 7/7/7 | `[7 5257 7 f525 7]` | 7.93444 | 8.5444 | 4 |
| 7/7/9 | `[7 5c23 7 2b2d 9]` | 7.93566 | 7.93566 | 6 |
| 9/7/9 | `[9 f2cb 7 f2d3 9]` | 7.96778 | 8.0820 | 2 |
| 8/7/8 | `[8 e3db 7 c5a9 8]` | 7.99459 | 8.0288 | 1 |
| 9/7/8 | none <= 8 | | 8.2585 | 0 |
| 8/6/8 | none <= 8 | | 8.2639 | 0 |
| 7/6/8 | none <= 8 | | 8.4434 | 0 |

- **TheIronBorn's `[8 a3d3 7 4b2d 9]` is the exact optimum of 8/7/9.**
  No other triple searched gets below 7.56. The two next best, 8/7/7 and
  6/7/9, are 4.3% worse.
- Races found the exact optimum on 5 of the 6 triples they had searched
  closely (best race score < 8). On weakly sampled triples they stopped
  0.03-0.6 above it.
- The triples are already sparse at 8.0: only 8/7/9 (239), 6/7/9 (74)
  and 8/7/7 (42) have more than a handful of mixers below 8.

**Reading.** TheIronBorn's mixer is the best 2-round 16-bit mixer on
every shift triple searched exhaustively. Over the remaining triples it
is very likely, though not proven, to be the global 2-round optimum:
races reached 821 triples, and none came within 0.3 of it outside
8/7/9. Proving it for all 3,375 triples at ~22 min each would take
about 52 days on this machine. Covering shifts 5-11 (343 triples) would
take about 5 days.

### F50. Three rounds: exact-scored descent breaks 0.020, reaching `[17 88bb3153 13 238e8679 17 7da6b66b 17]` = 0.019134091125396723 in round four (exact, CPU and GPU agree)

An exact three-round score now costs ~0.13 s on the GPU, so
`analysis/triple32_descent.py` searches with exact scores only. A step
flips one of bits 1-31 of a multiplier or moves one shift by one.
Descent moves to the best improving neighbour in the first improving
chunk of 34 shuffled neighbours. Iterated local search (ILS) kicks the
incumbent with 3-6 random multiplier-bit flips, descends, and keeps the
result if it is no worse. Results are in `results/triple32_memetic/descent/`.

| Run | Descents | Below `triple32` | Best end |
| --- | ---: | ---: | --- |
| ILS from the old record (0.0202413) | 150 | 55 | `[17 895245bb 10 a04c13d1 15 cac49ba3 14]` 0.0201755990 |
| ILS from that | 150 | 72 | `[18 111a45bb 10 e04c12d1 16 a2869b67 15]` **0.0199396273** |
| Random restarts on 17/11/15/14 (best of 32 random starts each) | 30 | 10 | `[17 6c32c163 11 2f92edc9 15 ea50d969 14]` 0.0202651 |
| ILS from that restart | 80 | 33 | `[17 a03ac133 11 ad92e95d 15 994cd969 14]` 0.0200770 |
| Shift grid 13..19 x 2 donors (4,802 specs), multiplier descent of the top 20 | 20 | 8 | `[15 b16b5153 13 3bcf8663 17 5506b66b 19]` 0.0205351 |

The runs added 143,690 exact scores; 1,237 distinct configurations
beat published `triple32` (0.0208886). The new record is 1.49% below
the old record and 4.54% below `triple32`. Its path went through
17/10/15/14 and 18/10/15/14 to 18/10/16/15; every improvement moved
both multipliers and at least one shift.

**Reading.**
- The old record was a local optimum only at radius two. ILS kicks of
  3-6 bits kept finding better basins; improvements arrived at
  iterations 140, 142, 20 and 128, so neither ILS run had converged.
- Good basins are not confined to the `triple32` lineage. A restart
  from random multipliers reached 0.02027 in six steps, and its ILS
  reached 0.02008, also below the old record.
- The shift grid only tuned transplanted multipliers; its ranking of
  schedules is weak evidence. Schedules with s1 = 13 (15/13/17/19,
  14/13/16/14, 17/13/13/16) reached ~0.0205 with four to seven steps.
- F51 measures single-bit BIC and confirms the forced two-bit parities for
  the round-two record (0.0199396).

**Round three** (`analysis/queue_triple32_descent3.sh`) continued ILS
from the three lineage leaders:

| Start | Iterations | Below `triple32` | Best end |
| --- | ---: | ---: | --- |
| Round-two record 0.0199396 | 150 | 113 | `[18 9d2ac69b 10 604c9af1 15 7b269b67 15]` **0.0195741015** |
| Restart lineage 0.0200770 | 80 | 34 | `[16 803ac233 11 ad96a959 15 c96cd969 14]` 0.0200480 |
| Schedule-grid leader 15/13/17/19, 0.0205351 | 60 | 35 | `[17 88bb3153 13 238e8679 17 4da6b66b 17]` 0.0196619 |

The descent runs (all three rounds) now hold 243,876 distinct exact scores, 3,227 of
them below `triple32`. The record is 1.83% below round two and 6.29%
below `triple32`. Its improvements came at iterations 44 (0.0199087) and
55. The schedule-grid lineage is the surprise: from a transplant it
dropped 4.25% in 60 iterations, through 15/13/17/17 to 17/13/17/17, and
is within 0.45% of the record on an unrelated schedule and multipliers.
So the shift schedule is far from settled, and 17/13/17/17 had the
steepest descent of any lineage.

The record run was accidentally executed twice in parallel with the same
seed. Both copies produced identical descents (all 150 iterations), but
their writes interleaved in `ils_record3/exact.csv`; 26 broken lines were
dropped and duplicates merged. The driver now takes a per-run lock.

**Round four** (`analysis/queue_triple32_descent4.sh`), on the faster
scoring path (`mixlab exact --stream` and the pair-symmetric GPU kernel,
0.052 s per exact score):

| Start | Iterations | Below `triple32` | Best end |
| --- | ---: | ---: | --- |
| Round-three record 0.0195741 | 150 | 107 | `[18 1daac69b 10 404c9af9 15 f122bb27 15]` 0.0194893 |
| 17/13/17/17 lineage 0.0196619 | 150 | 102 | `[17 88bb3153 13 238e8679 17 7da6b66b 17]` **0.0191341** |

The 17/13/17/17 lineage overtook the 18/10/15/14 one. Its new record is
2.25% below round three and 8.40% below `triple32`, and it came at
iteration 120. It differs from that run's start only in bits 28 and 29
of the third multiplier, so it is a two-step neighbour that the one-step
descents had not tried. Round five therefore scores both leaders'
two-step neighbourhoods exhaustively (`triple32_descent.py radius2`)
before more ILS. The descent runs now hold 340,045 distinct exact scores,
5,460 of them below `triple32`.

**Round five** (`analysis/queue_triple32_descent5.sh`) found nothing
better. Both leaders are strict minima of their two-step neighbourhoods:
each of the 5,155 configurations within two steps scores worse. Around
the record, the best one-step neighbour, bit 30 cleared in the third
multiplier, scores 0.0193624, and the best two-step neighbour scores
0.0193823. Around `[18 1daac69b 10 404c9af9 15 f122bb27 15]` those are
0.0196130 and 0.0197298. Then 150 ILS iterations from each leader
(kicks of 3–6 bit flips) gave 97 and 99 ends below `triple32`, none
better than its start. These two basins look exhausted at this kick
size. The descent runs now hold 447,106 distinct exact scores, 7,674 of
them below `triple32`.

**Round six** (`analysis/queue_triple32_descent6.sh`) looked for new
basins: 20 random-restart descents (best of 64 random starts each) on
each of six strong schedules, then 100 ILS iterations from the best
restart ends on two different schedules. Of the 120 restart ends, 65
beat `triple32`; the best were `[17 5526ea5d 13 32ef5ecd 17 7a774cd3 17]`
at 0.0201171 and `[18 cb12391b 10 1d6a5771 15 49b4d94b 15]` at 0.0202223.
ILS could not improve the first (best end 0.0203480). It took the second
to `[18 c236395b 10 716b77f9 15 6d94598b 14]` at 0.0200589 by iteration
21, then stalled. Both stay about 5% above the record. Fresh basins start
near 0.0201 and the existing ILS lowers them by at most about 1%, so
random restarts with this ILS are unlikely to reach 0.0191. The descent
runs now hold 560,961 distinct exact scores, 9,098 of them below
`triple32`.

**Round seven** (`analysis/queue_triple32_descent7.sh`) tried new move
types. Descent may now also step m to m ± 2^k (`--moves arith`), which
changes a run of bits when the carry propagates; this adds 90 neighbours
that bit flips do not reach. Neither leader improves under these steps.
ILS then used mixed kicks (`--kick mixed`): random bit flips, random
m ± 2^k, a randomised 4–8 bit window of one multiplier, or one or two
shifts moved by 1–2. It ran 120 iterations from each leader:

| Start | Ends below `triple32` | Back at start | Best other end |
| --- | ---: | ---: | --- |
| Record 0.0191341 | 101 | 10 | `[15 78bb3153 13 238d8279 17 fda6b66b 15]` 0.0195892 (shift kick) |
| `[18 1daac69b 10 404c9af9 15 f122bb27 15]` 0.0194893 | 110 | 14 | `[18 fd9aa69b 10 424c9af9 15 4932db27 17]` 0.0195805 (arith kick) |

The shift and window kicks do leave the basin: some descents ended on
other schedules, such as 15/13/17/15 and 18/10/15/17. But every other
end scored worse than its start. Shift kicks had the lowest median end
around the record (0.02019, against 0.02049 for bit flips), and the
arithmetic kicks did worst there. Both leaders remain the best points
found. The descent runs now hold 676,445 distinct exact scores, 13,581
of them below `triple32`.

**Round eight** (`analysis/queue_triple32_descent8.sh`) scored two
deterministic large neighbourhoods exhaustively. `triple32_descent.py
windows` sets each 8-bit window (bits lo..lo+7, lo = 1..24) of each
multiplier to all 256 values: 9,598 distinct specs per leader. Both
leaders are strict minima of that neighbourhood. The best window moves
all touch the top byte of the third multiplier: 0.0193624 around the
record (`3da6b66b`) and 0.0195682 around the second leader (`6222bb27`).
Descents from the best ten of each returned to the leader or stopped
higher. The `schedules` grid then put both leaders' multipliers on every
schedule with shifts 11..20 (20,000 specs). Only 9 of the 10,000
schedules scored below `triple32` with a transplant. The best other
schedules were 16/13/17/17 (0.0201825), 15/13/17/17 (0.0206328) and
19/12/16/15 (0.0206480). Multiplier-only descent from the best 30 ends
no lower than 0.0201563 (`[17 acbb3153 13 238e8679 17 7d36b66b 16]`).
The round added 43,022 exact scores, 806 below `triple32`; the descent
runs now hold 719,467, 14,387 below `triple32`.

**Round nine** (`analysis/queue_triple32_descent9.sh`) ran 60 ILS
iterations (3–6 bit kicks) from the three best round-eight ends. The two
schedules one shift from the record kept their shifts fixed, so ILS could
not return to the record's basin:

| Start | Ends below `triple32` | Best end |
| --- | ---: | --- |
| 17/13/17/16, 0.0201563 (shifts fixed) | 37 | `[17 a1abb16b 13 238e8471 17 ad36a62b 16]` 0.0197333 (iteration 38) |
| 16/13/17/17, 0.0201825 (shifts fixed) | 34 | `[16 eeb332d3 13 23ce8271 17 4ae4b66b 17]` 0.0197662 (iteration 52) |
| 16/12/16/19, 0.0202662 | 11 | no improvement |

The first two are now the third- and fourth-best basins found, about 3%
above the record. Both dropped 2% in 60 iterations and were still
improving, much as the 17/13/17/17 lineage did in round three, so round
ten continues them.

**Round ten** (`analysis/queue_triple32_descent10.sh`) ran 150 more
iterations from each, with shift moves allowed. Neither improved: 80 and
110 ends beat `triple32`, but none beat its start. Unlike the 17/13/17/17
lineage, these basins stalled near 0.0197. Rounds eight to ten leave the
record as the best of all exact scores. The descent runs now hold
873,820 distinct exact scores, 16,939 of them below `triple32`.


### F51. The three-round record has measurable single-bit correlation and ten forced two-bit pairs

2026-11-26. The F50 leader at `18/10/16/15` has exact RMS avalanche bias
**0.01993962725769077**. In five BIC runs with `2^20` samples each (seeds
1–5), input bit 17 and output bits 3 and 18 were the worst pair every
time, with sample correlations from +0.0099 to +0.0125. Exhaustive counts
confirmed **+0.01243992885**. Two other low-bias descent leaders had
smaller exact correlations on pairs that recurred in the screen.

| Mixer | Exact avalanche bias | Input bit | Output bits | Exact Pearson correlation |
| --- | ---: | ---: | --- | ---: |
| `[18 111a45bb 10 e04c12d1 16 a2869b67 15]` | 0.0199396273 | 17 | 3, 18 | +0.01243992885 |
| `[18 19924dbb 10 e04c13d1 15 4ac49b27 14]` | 0.0199618970 | 17 | 0, 19 | +0.00368014911 |
| `[17 a03ac133 11 ad92e95d 15 994cd969 14]` | 0.0200770344 | 16 | 4, 18 | +0.00384196943 |

**Prediction.** Apply F39–F41 to any nonzero XOR input mask `d`. For shifts
`s0/s1/s2/s3`, compute `c = ctz(d ^ (d >> s0)) - s1 - s2`, where `ctz`
counts trailing zeros. Odd multiplication preserves the lowest changed
bit, and each middle xorshift lowers it by its shift distance when the
bit survives. For `c >= 0`, the pre-final difference is zero below `c`
and one at `c`. For `c < 0`, the prefix rule yields no witness.

At width 32 the final xorshift gives `Δout[j] ^ Δout[j+s3] = Δpre[j]`
for `max(0, 32 - 2*s3) <= j < 32 - s3`. With `j <= c < j+s3`, this
forces agreement for `j < c` and disagreement for `j = c`. When both
flip indicators vary, these are Pearson correlations +1 and −1.

For `18/10/16/15`, every single-bit mask leaves its lowest change at bit
17 or lower after the first xorshift, below the sum of the middle shifts
(26). Among the 496 two-bit masks, four meet the pair condition. In each,
the first xorshift cancels the lower input bit with the shifted copy of
the higher bit. The higher bit alone determines `c`.

| Input bits | XOR mask (hex) | `c` | Output pairs with +1 | Output pairs with −1 |
| --- | --- | ---: | --- | --- |
| 10, 28 | `10000400` | 2 | | (2,17) |
| 11, 29 | `20000800` | 3 | (2,17) | (3,18) |
| 12, 30 | `40001000` | 4 | (2,17), (3,18) | (4,19) |
| 13, 31 | `80002000` | 5 | (2,17), (3,18), (4,19) | (5,20) |

**Verification.** [`flip_pair`](harness/examples/flip_pair.rs) with the
`exact` argument counted all `2^31` unordered input pairs for each table
entry. For each of the ten forced pairs, both bins with the predicted
parity were populated and both bins with the opposite parity were empty.
For the leader's single-bit check (`00020000`, outputs 3 and 18), the
joint counts `(00, 01, 10, 11)` were `(543566018, 530180108, 530204444,
543533078)`. By the same final-shift identity, the two indicators
disagree exactly when pre-final bit 3 flips, which happened 49.3780% of
the time. Computing the smaller Pearson correlation requires that
multiplier-dependent probability and the two marginal flip rates. The
exact single-bit checks cover the selected recurring pairs.

### F52. An exact bit-correlation metric: every sub-0.10704 mixer has a worst pair of at least 0.397, set by the low-bit core, and only a lower final shift removes it (solid: exact over 2^32 for 6,445 specs; races are one run per seed)

2026-11-28. Code: `harness/src/bic.rs`, GPU kernel `bic_r*` in
`gpu_kernel.cu`, `mixlab bic --exact [--table T.csv]`,
`mixlab exact --bic (--list F | --stream)`, `mixlab race --max-bic-corr C
--bic-exact`, `forced::forced_pairs_two_bit`; tests in
`harness/tests/bic_exact.rs` and `harness/tests/forced_pairs.rs`. Scripts:
`analysis/bic_exact32.py` (map, report), `analysis/bic_frontier_races.py`,
`analysis/queue_lows2.sh`. `analysis/exact_pair_corr.py` (numpy scoring) is
removed; `mixlab bic --exact` replaces it.

**Metric.** For input bit i let d = f(x) ^ f(x ^ 2^i). The exact BIC table
is the Pearson correlation of the flip indicators d_j, d_k for all 32 × 496
cells, over all 2^32 inputs. Bit j of `d ^ rotr(d, t)` is d_j xor
d_{(j+t) mod 32}, so 17 words (t = 0..16) summed with the avalanche
counters give every joint count: N11 = (N_j + N_k − X_jk) / 2, in exact
integers. The t = 0 table is the avalanche table, so one pass gives both
the exact bias and every correlation. Reported: `bic_max` (largest |corr|,
the quantity F18 constrained), `bic_rms` (1000 × RMS corr, on the bias
scale), the worst cell, and `bic_exact_pairs` (cells with |corr| = 1, the
F37 forced pairs). The kernel takes 1.1 s per 32-bit spec on the RTX 5080
(about 20 exact biases), and 0.83 s per spec in a long batch.

**Checks.**
- At 6–12 bits, the counts equal direct joint-flip counts for random 1–3
  round mixers. The GPU equals the CPU at 12–20 bits and on 32-bit windows.
  The t = 0 table equals `exact_xmx` bit for bit.
- It reproduces F51's exhaustive joint counts (543566018, 530180108,
  530204444, 543533078) and corr +0.01243992885 for
  `[18 111a45bb 10 e04c12d1 16 a2869b67 15]`. It also gives the old numpy
  value 0.33337 for `[16 21f0aaad 15 735a2d97 15]` (F14).
- Every F37 forced pair comes out as corr ±1 with the predicted sign.
  The sampled BIC at 2^20 agrees with the exact value within 5.5 sd per cell.
- A race with `--bic-exact` accepts a winner only when its exact worst |corr|
  is within C (tested at 12 bits).

**References** (exact, all 2^32 inputs):

| Mixer | Exact bias | max \|corr\| | Worst cell (in → out j,k) | rms ×1000 | Exact pairs |
|---|---:|---:|---|---:|---:|
| F30 record `[16 4b0332d3 15 549a3597 15]` | 0.09873 | **0.6029** | 0 → 2,17 | 11.31 | 0 |
| F45 `[16 87c0cab5 15 62b9ad19 15]` | 0.10018 | 0.6654 | 3 → 2,17 | 20.42 | 0 |
| F21 `[16 9c013335 15 335a2d97 15]` | 0.10207 | 0.4000 | 17 → 2,17 | 10.25 | 0 |
| TheIronBorn `[16 21f0aaad 15 735a2d97 15]` | 0.10704 | 0.3334 | 17 → 2,17 | 7.57 | 0 |
| F18 `[16 6870aaad 15 f452f593 14]` | 0.13168 | 0.0832 | 2 → 4,18 | 3.17 | 0 |
| F18 `[16 d610aaad 15 4d90b597 12]` | 0.20300 | 0.0233 | 16 → 8,20 | 0.64 | 0 |
| lowbias32 | 0.17353 | 1 | 15 → 0,16 | 29.53 | 2 |
| murmur3 fmix32 | 0.26399 | 1 | 13 → 0,16 | 39.42 | 12 |
| prospector32 | 0.34968 | 1 | 14 → 2,17 | 35.82 | 7 |
| triple32 (3 rounds) | 0.02089 | 0.0011 | 28 → 5,19 | 0.032 | 0 |
| F50 record (3 rounds) | 0.01913 | 0.0062 | 15 → 0,17 | 0.101 | 0 |

The bias record is worse on correlation than the mixer it beat. F15's
sampled figures (0.33–0.43 at 2^20) understated the F30 lineage, which had
not been checked.

**The map** (`results/bic_exact32/exact_bic.csv`, `report.txt`). It covers every
`explored32.csv` spec below 0.12, every spec outside 16/15/15, and the
references: 6,445 specs.
- Bias and correlation are unrelated across the pool: Spearman(bias, max) =
  +0.000, and +0.084 among the 849 specs below 0.10704. Bias races neither
  find nor avoid correlation.
- The 849 sub-0.10704 mixers have max |corr| from 0.397 to 0.666, with a
  median of 0.603 (most share F30's core). Every one has its worst cell at
  outputs (2, 17).
- No 16/15/15 (4,037 specs) or 15/15/15 (752) spec gets below 0.3333; 123 and 147
  of them sit at about 1/3. The lowest at s2 = 15 is 0.296 (16/14/15, bias 0.20).
  Whether 1/3 is a bound at s2 = 15 was open; F53 shows it is (0.33328) at
  15/15/15, 16/15/15 and 17/15/15, but not at 16/14/15 or s1 = 16 (0.2).
- By final shift (lowest max |corr|, best bias):

  | s2 | specs | lowest max \|corr\| | median | best bias |
  |---:|---:|---:|---:|---:|
  | 16 | 162 | 0.668 | 1 | 0.11225 |
  | 15 | 6,070 | 0.296 | 0.603 | 0.09873 |
  | 14 | 49 | 0.083 | 0.128 | 0.13168 |
  | 13 | 78 | 0.036 | 0.043 | 0.15174 |
  | 12 | 65 | 0.0096 | 0.025 | 0.19542 |

**Mechanism: the final-shift pairs.** At width 32 with final shift s, output
bit k ≥ 32 − s is y_k alone, and output j = y_j ^ y_{j+s}. So for
32 − 2s ≤ j < 32 − s, Δout_j ^ Δout_{j+s} = Δy_j, and with marginals
near 1/2 the cell's corr is about 1 − 2·P(Δy_j = 1). F37's forced pairs are
the case where Δy_j is constant. Otherwise Δy_j depends only on the low
j + 1 bits of z and Δz, which makes it coarse when j is small. At 16/15/15
the lowest such pair is (2, 17), and Δy_2 depends only on m0 mod 2^18
and m1 mod 8. A test changes all higher bits of both multipliers of F30 and
the xor counts of every (i, 2, 17) cell stay identical
(`pair_2_17_is_set_by_the_low_bits_at_16_15_15`). So the worst pair is a property of the
low-bit core (F10, F16). This is why races keep a core's defect (F19), and why
`[16 4b0332d3 15 ffff3597 15]` (bias 7.03) has the record's 0.602935.
Lowering s2 moves the lowest pair to j = 32 − 2·s2 = 4, 6, 8, which
depends on more bits, and the worst |corr| drops 4–10× per step. This is
the mechanism behind F18's trade-off.

**Two-bit input masks give no usable filter in 2 rounds.** The mask
{i, i + s0} cancels the shifted copy of the higher bit (F41), leaving the
lowest change at min(n − 1, 2·s0 − 1). So a 2-round schedule has a forced pair
under some two-bit mask iff
max(min(n−1, 2·s0−1), n−2−s0) − s1 ≥ max(0, n − 2·s2). This is checked for every
2-round template at 8, 10 and 12 bits, holding for every input at 8 and 10.
At 32 bits every schedule with s0 ≥ 16 and 2·s2 > s1 has such pairs; for
16/15/15 they are (j, j+15), j = 2..16, under {15, 31}. The hard filter
therefore stays the single-bit rule (`--clean-shifts`).

**Constrained races from the map** (`results/bic_frontier_exact/`, 48
races: C ∈ {0.25, 0.15, 0.10, 0.05}, the 4 lowest-bias feasible specs (at
most 2 per template) and 2 just above C, seeds 1 and 2; shifts free with
`--clean-shifts`, 96 neighbours, patience 6). Each race took 30–120 s.
- The starts were already bias-race optima, and most did not move. The F18
  winner `[16 6870aaad 15 f452f593 14]` stays the best point at C ≥ 0.0832.
- New frontier point: **`[17 83332acd 15 af5b2d95 13]`, bias 0.14948,
  max |corr| 0.0378**. 11 of the 14 races from the 17/15/13 `…f32acd` starts
  ended there. It replaces 0.15174/0.0456 on the frontier.
- The lazy exact check works as intended. From the infeasible lowbias32-core start
  `[16 7803352d 15 49eb26cb 14]` (0.41173, max 0.156), 16 winners were
  rejected at exactly 0.156235, again a core constant. The race then
  escaped to s2 = 13 and reached `[16 7903352d 15 386ba64b 13]` = 0.18257
  (max 0.0425).
- **C = 0.30 at s2 = 15 is closed off locally.** Four races from
  TheIronBorn's `[16 21f0aaad 15 735a2d97 15]` (0.10704, max 0.3334) and
  its `535a2d97` sibling found that 4,451–4,464 of about 4,465 neighbours fail
  the sampled pre-filter (C + 0.03 = 0.33). The one survivor was worse on
  bias, so no race moved. Around the best 1/3 mixers nothing in one move
  gets under about 0.33, so getting under 1/3 at s2 = 15 would need a
  different core.

**Low-s2 campaign** (2026-11-28/29, `analysis/queue_lows2.sh`,
`results/lows2/`). Only about 130 specs at s2 = 13/14 had ever been scored,
so each of 16/15/14, 17/15/14, 16/16/14, 16/15/13 and 17/15/13 got a fresh
native core screen (`native_cores.py`: 20,000 random and arithmetic core
pairs, 2^22 screen, stage 2 top 300 × 8, exact bias for 40 finalists + 5
controls). The 45 finalists got exact BIC, then exact-BIC-constrained races
ran (shifts free, `--clean-shifts`, seeds 1 and 2) from 12 starts per
template: the 8 lowest-bias finalists and the 4 least correlated of the
better half. That is 120 races at 50–210 s each, about 5 hours.
- A first 16/15/14 pass at a fixed C = 0.10 from starts above C (0.12–0.15)
  never moved: every neighbour kept the start's worst cell, a core constant
  (see the mechanism above). So each start instead raced at C = its own
  exact worst |corr|, i.e. "lower the bias without getting more correlated".
- 1,358 moves were accepted after an exact check and 453 winners were
  rejected. All 1,378 accepted or winning specs were then scored with
  `exact --bic` (`results/lows2/exact_bic.csv`, 19 min).
- Races starting at s0 = 17 mostly migrated to s0 = 16. The two best s2 = 14
  points came from 17/15/14 starts. 16/16/14 is weak (best 0.152, mostly
  ≥ 0.18), and some of its races moved to s1 = 15, in line with F46.
- The race's own C is an upper bound. A winner's exact worst cell is often
  lower than the start's, because a move can change the low-bit core.
- **The frontier moved at every level from 0.03 to 0.14.** F18's
  `[16 6870aaad 15 f452f593 14]` and the earlier
  `[17 83332acd 15 af5b2d95 13]` are now dominated on both axes:

  | Mixer | Exact bias | max \|corr\| | Worst cell (in → out j,k) | rms ×1000 | Replaces |
  |---|---:|---:|---|---:|---|
  | `[16 750732cb 15 42d72537 14]` | 0.12931 | 0.1389 | 11 → 4,18 | 4.95 | best s2 = 14 bias (was 0.13168) |
  | **`[16 760f3553 15 26521a93 14]`** | **0.12990** | **0.0816** | 29 → 6,20 | 2.88 | F18 0.13168 / 0.0832 |
  | `[16 e3fd2ab3 15 a9322d37 13]` | 0.14657 | 0.0482 | 29 → 13,20 | 1.70 | |
  | `[16 f4032ad3 15 51b94597 13]` | 0.14680 | 0.0417 | 27 → 6,19 | 1.35 | |
  | **`[16 e3fd2ab3 15 89b22d37 13]`** | **0.14911** | **0.0348** | 26 → 13,20 | 1.64 | 0.14948 / 0.0378 |
  | `[16 2130aad3 15 2d90b635 13]` | 0.16931 | 0.0340 | 16 → 7,20 | 1.30 | |
  | `[16 c3deaab3 15 28b22cb7 13]` | 0.19416 | 0.0305 | 16 → 7,20 | 1.25 | |
  | `[16 78302aad 15 86521593 12]` | 0.19763 | 0.0132 | 1 → 8,20 | 0.58 | F18's 0.20300 / 0.0233 (map) |
  | `[16 20f0aaad 15 52debcd7 12]` | 0.21895 | 0.0096 | 16 → 9,21 | 0.52 | |

  None has an exact pair. At s2 = 13 the worst cell leaves the final-shift
  pairs (13,20 has k − j = 7). The cost of correlation is now: max 0.33 →
  0.08 for +0.023 bias over the 0.10704 mark, and 0.08 → 0.035 for a
  further +0.019. The s2 = 12 points come from the map and were not raced
  again; a 16/15/12 campaign is the obvious next step.
- No race produced a mixer below 0.10704 (the campaign was at s2 ≤ 14,
  which starts at 0.129).

### F53. Exhaustive core scan: at 16/15/15 no mixer can have max |corr| below 0.33328, and the (2,17) cell predicts the exact worst cell of 4,037 of 4,043 scored specs (solid: exact over every low-bit core; tested against exact BIC)

2026-11-29. Code: `harness/src/corescan.rs`, binary `core-scan`
(`harness/src/bin/core-scan.rs`), tests in `harness/tests/core_scan.rs`.
Script: `analysis/queue_core_scan.sh`. Results: `results/core_scan/`.

**Method.** F52 showed that at width n with final shift s2, a cell
(j, k = j + s2) with n − 2·s2 ≤ j < n − s2 has xor count X = #{inputs with
Δy_j = 1}, and that Δy_j depends only on m1 mod 2^(j+1) and m0 mod 2^L,
L = min(n, j + 1 + s1). Because w = v ^ (v >> s0) is a bijection, X can be
counted over w mod 2^L with the truncated input difference
Δw = 2^i ^ (2^i >> s0). So every odd core pair can be scored exactly. At
32 bits and 16/15/15 (cell (2, 17), L = 18) that is 2^17 m0 cores times 4 m1
cores, in 30 s on the CPU. The scan reports the implied correlation
r = 1 − 2X/2^32, the cell's Pearson correlation when both marginals are 1/2.
With marginals 1/2 + a and 1/2 + b the correlation is
(1/2 − X/2^32 − 2ab) / (2·sqrt((1/4 − a²)(1/4 − b²))), so |corr| ≥ |r| − 4·10^-6
whenever |a|, |b| ≤ 10^-3, which covers every mixer below bias 1.

**Checks.**
- The counts equal `BicCounts::xor(i, j, k)` of the exact BIC table for every
  input bit, for random 2-round mixers at 8–16 bits on nine templates and the
  first three final-shift cells of each (`xor_counts_match_exact_bic_on_small_widths`).
- At 32 bits they equal the GPU exact table of the record for all 32 input
  bits, and the implied value matches its exact corr 0.6029 to 10^-5.
- Over all 4,043 16/15/15 specs with an exact `bic_max` on file, none is
  below its core's scan value minus 4·10^-6. For 4,037 of them the exact
  worst |corr| equals the scan value to 10^-5, so the (2, 17) cell is almost
  always the worst cell.

**Result at 16/15/15** (`16_15_15_j2.txt`; the 4,942 cores below 0.40 are in
`16_15_15_j2_below040.csv`; rerun `core-scan` for the full table):
- The minimum over all 524,288 core pairs is **0.333282** (X/2^32 =
  0.333359). Every 16/15/15 mixer therefore has max |corr| ≥ 0.33328. This
  answers F52's open question: 1/3 is a floor at s2 = 15 for this template,
  up to 5·10^-5.
- 42 core pairs reach 0.333282, 62 more reach 0.333344, and 94 reach 0.333374
  (TheIronBorn's `…aaad`/7 core is among the 94, rank 118 overall). Only 1,134
  core pairs are below 0.34, and the median is 0.844.
- 182 of the 198 cores below 0.3334 have 3·m0 ≡ ±1 (mod 2^10), so m0 is
  close to ±1/3 2-adically (low 12 bits mostly `…aab`, `…6ab`, `…555`, `…955`,
  `…aad`). It is a strong tendency, not a rule: 16 of the 198 do not satisfy it.
- Only 36 of the 198 near-1/3 core pairs appear in `explored32.csv`, and the
  best bias among them is TheIronBorn's 0.10704. With the bound, the 16/15/15
  frontier from explored specs is 0.09873/0.603, 0.10207/0.400,
  0.10447/0.397 and 0.10704/0.333; nothing can lie left of 0.3333.

**Other s2 = 15 templates** (cell (2, 17), minimum over all core pairs):

| s1 \ s0 | 14 | 15 | 16 | 17 | 18 |
|---|---:|---:|---:|---:|---:|
| 13 | 1 | 1 | 1 | 1 | 1 |
| 14 | 1 | 1 | **0.19995** | 1 | 1 |
| 15 | 1 | 0.33328 | **0.33328** | 0.33328 | 1 |
| 16 | 0.33269 | 0.20001 | 0.20001 | 0.20001 | 0.20001 |
| 17 | 0.33332 | 0.20000 | 0.20000 | 0.20000 | 0.33332 |

Core pairs below 1/3: 0 on the forced templates, 16–42 at s1 = 15, 32 at
14/16/15, 1,050–2,476 at s1 = 16, 18–2,118 at s1 = 17 and 1,244 at 16/14/15. The median is
0.83–0.85 everywhere a core can avoid a forced pair. The 0.2 floors at s1 = 16
come from m0 cores `…cccd` (5·m0 ≡ 1 mod 2^16), the same pattern as 16/14/15's `…ccd`.
At s1 = 17 the 0.2 floors come from `…3333`/5 (5·m0 ≡ −1 mod 2^17) and the
0.33332 floors at s0 = 14, 18 from the `…6ab`/`…aab` pattern of 16/15/15. Over
all 25 templates the floor is about 1/q with m0 ≈ ±1/q 2-adically (q = 3, 5).
F46's 16/16/15 races stayed far behind on bias, so these floors are
feasibility bounds, not candidates.

A minimum of 1 means a forced pair (F37) under some input bit, for every core.
The floor depends on s1 (it sets which m0 bits enter), and s0 changes only
which input differences are possible.

**What it changes.**
- Getting below 1/3 at s2 = 15 needs s1 ≠ 15: 16/14/15 allows 0.19995, with
  floor cores `…ccd` (5·m0 ≡ ±1 mod 2^14, i.e. m0 ≈ 1/5). This is a
  feasibility bound only; F36's 16/14/15 races were ≥ 0.039 behind 16/15/15 on
  bias, and the best scored 16/14/15 point at max |corr| below 1/3 is
  F52's 0.20/0.296.
- At 16/15/15 the only remaining question is bias at |corr| ≈ 1/3: whether a
  mixer on one of the 162 unexplored near-1/3 cores beats 0.10704. Racing
  can now filter cores exactly and for free (the core's scan value) instead
  of with the sampled BIC pre-filter, which F52 found rejected nearly every
  neighbour of TheIronBorn's mixer.

**Races from every near-1/3 core** (2026-11-29, `analysis/near_third_cores.py`,
`analysis/queue_near_third.sh`, `results/near_third/`). Code: `mixlab race
--max-core-corr C` skips any neighbour whose core's scan value exceeds C
(`corescan::core_worst`, cached per core; test
`core_constrained_race_only_accepts_feasible_cores`).
- Starts: each of the 198 core pairs below 0.3334 got 224 random high parts
  and the high parts of the 32 best explored 16/15/15 mixers (50,688 specs).
  These were screened at 2^22, and the best 3 per core were scored exactly (595 finalists:
  best 0.10704, TheIronBorn's own mixer; next 0.13028; median 0.180).
- Races: the best exact spec of every core pair, `--fix-shifts
  --max-core-corr 0.3334`, 96 neighbours, patience 6, seeds 1 and 2. That makes 396
  races at 3–20 s each (about 70 min, partly sharing the GPU with F55). A race
  skipped a median of about 2,000 neighbours for leaving the near-1/3 cores.
  Races lowered their start by a median of 0.043.
- **No race got below 0.10704**, and none beat TheIronBorn's mixer, which
  did not move in either seed. The best new points are
  `[16 1f032aad 15 975a3597 15]` = 0.10995, a new `…d555` family
  `[16 0dc3d555 15 d75a3597 15]` = 0.11043, and `[16 cef85555 15 d75a3597 15]`
  = 0.11195. Most winners carry the `…5a3597` / `…da3597` m1 high parts of the
  F30 and TheIronBorn lineages.
- By core level, the best winners are 0.10704 (0.333374; 191 races),
  0.11465 (0.333344; 171) and 0.12201 (0.333282, the 42 floor cores; 34).
  So the cores right at the floor race worst.
- Exact BIC of all 3,256 start, accepted and winning specs: none is below its
  core's scan value (the smallest difference is −2·10^-7, inside the 4·10^-6
  margin). 2,873 equal it to 10^-5, and every sub-0.115 winner has max |corr|
  0.33337, with worst cell 17 → (2, 17) or 1 → (2, 17).
- So under this race budget, 0.10704 at 0.3334 stays the best known mixer at
  16/15/15 with max |corr| ≈ 1/3, and the bias/correlation frontier between
  0.10207/0.400 and 0.12931/0.139 is unchanged. `collect_explored32.py` now
  holds 28,901 exact specs (+3,820, nearly all from these races), and the
  count below 0.10704 stays at 849: no new sub-0.10704 mixers.

**A gate at 16/14/15** (`TEMPLATE=16/14/15 … near_third_cores.py`,
`results/near_fifth_16_14_15/`). This tested whether the ≈1/5 cores could fill the frontier gap
between 0.10704/0.333 and 0.12931/0.139, which needs a point below 0.129 with
max |corr| inside that range.
- 136 core pairs below 0.30 (`core_scan/16_14_15_j2_below030.csv`), 256 high
  parts each (34,816 specs), 2^22 screen, best 3 per core scored exactly (408
  finalists): best 0.18299, median 0.266.
- Calibration races from the best 3, two seeds, `--max-core-corr 0.30`, gave 0.1463
  at best. But that winner's exact max |corr| is **0.547**, at input 15 → outputs (5, 20):
  another final-shift pair (j = 5), which the j = 2 filter does not constrain.
  The best winner whose worst cell is still (2, 17) is
  `[16 720f932d 14 31d6f297 15]` = 0.15012 at 0.2996.
- Both are dominated by 0.12931/0.139, so no further races were run. A low
  (2, 17) floor does not make a template low-correlation: at 16/14/15 the
  pairs j = 3..16 also need their cores checked. `core-scan --j` scores
  them one cell at a time, for j ≤ 7.

### F54. 16/15/12 campaign: races move the s2 = 12 frontier to 0.16994 at max |corr| 0.0183 and 0.21526 at 0.0084; transplanted 16/15/15 cores still race best (exact bias and BIC over 2^32; races are one run per seed)

2026-11-29. Queue `analysis/queue_lows2_12.sh`, results in `results/lows2_12/`.
It is F52's low-s2 pipeline for one more template. Before this, about 65
specs at s2 = 12 had been scored, and F52's two s2 = 12 frontier points came
from the map without being raced.
- **Screen.** `native_cores.py`, seed 7: 20,000 random core pairs plus 3,122
  arithmetic and 60 transplant pairs, 2 high halves, 2^22 samples. Stage 2
  took the top 300 × 8 draws, then exact bias for 40 finalists and 5
  transplant controls. Exact BIC ran on those 45 plus the two F52 map points.
- **Races.** 12 starts, seeds 1 and 2, `--max-bic-corr` = each start's own
  exact worst |corr|, `--bic-exact --clean-shifts`, shifts free, 96
  neighbours, patience 6. The 24 races took 74 min (65–397 s each), with 261
  moves accepted after an exact BIC check and 131 rejected. All 257 accepted
  or winning specs were then scored with `exact --bic` (3.3 min).

Results:
- **The screen found nothing better than the map.** The best screen finalist
  scored 0.24536 (`[16 c29fb2d3 15 32b23597 12]`, a transplant of the
  record's `32d3/3597` core). The best new random core scored 0.25707. Both
  F52 map points (0.19763 and 0.21895) beat every finalist.
- **Races lowered bias 10–40% from screen starts but did not move the best
  map point.** `[16 78302aad 15 86521593 12]` stayed put on both seeds. Every
  race stayed at 16/15/12.
- **The best ends came from transplanted 16/15/15 cores.**
  `[16 20092ccb 15 2e90b597 12]` started from the transplant
  `[16 e70934cb 15 60973597 12]` (0.28678 → 0.16994).
  `[16 9ef72ccb 15 c96f3597 12]` started from `[16 175d354b 15 8e3b3597 12]`
  (0.28385 → 0.17352). Both moved the m0 core, so the race changed the core,
  as F52 also saw. The least correlated end, `f80cd553/9acb1ad9`, came from an
  `arith_q9` core.
- **The worst cell is the final-shift pair.** In 226 of the 303 new specs it
  is (8, 20), which is j = 32 − 2·s2, as F52's mechanism predicts. The next
  most common is (9, 21), in 15 specs. None has an exact pair.
- **New frontier points** (exact over 2^32):

  | Mixer | Exact bias | max \|corr\| | Worst cell (in → out j,k) | rms ×1000 | Replaces |
  |---|---:|---:|---|---:|---|
  | **`[16 20092ccb 15 2e90b597 12]`** | **0.16994** | **0.0183** | 2 → 8,20 | 0.69 | `[16 c3deaab3 15 28b22cb7 13]` 0.19416 / 0.0305 |
  | `[16 9ef72ccb 15 c96f3597 12]` | 0.17352 | 0.0181 | 16 → 8,20 | 0.63 | |
  | `[16 e9e0d55b 15 2af69cdb 12]` | 0.21287 | 0.0131 | 4 → 5,31 | 0.62 | (0.0001 below `78302aad`) |
  | **`[16 f80cd553 15 9acb1ad9 12]`** | **0.21526** | **0.0084** | 5 → 8,20 | 0.52 | `[16 20f0aaad 15 52debcd7 12]` 0.21895 / 0.0096 |

  Exact biases: 0.1699379214369491, 0.1735199349251461, 0.2128693653314614
  and 0.21526012278366669. `[16 78302aad 15 86521593 12]` (0.19763 / 0.0132)
  stays on the frontier. In the 0.034 to 0.018 range, max |corr| now drops by
  half for +0.0006 bias, where s2 = 13 needed +0.025.
- **No new sub-0.10704 mixers.** The best new bias is 0.16994.
  `collect_explored32.py` now lists 25,081 exact specs, 301 more than before.

**Next.** All four best ends came from 16/15/15 transplants, and the native
screen was weak. So a transplant-seeded 16/15/12 run is the cheaper way to
continue: the best 16/15/15 cores, and the F53 cores that are good at small
j, moved to s2 = 12. 17/15/12 was not run. At 17/15/13 and 17/15/14 the
starts mostly migrated to s0 = 16 (F52).

### F55. Transplant-seeded 16/15/12: `[16 30094ccb 15 2e90b597 12]` = 0.16325 at max |corr| 0.0131 replaces two frontier points, but the transplant screen finds no better starts (exact bias and BIC over 2^32; races are one run per seed)

2026-11-29. Queue `analysis/queue_xfer12.sh`, results in `results/xfer12/`.
F54's next step: seed 16/15/12 with known cores instead of random ones.
- **Stage 1** (`native_cores.py gen --xfer 15,14,13,12`, seed 11) took every
  sign-folded core pair in `explored32.csv` at 16/15/s for s ∈ {15, 14, 13,
  12}: 5,357 pairs. Each pair got 2 random high halves plus its best known
  full multipliers (draw `orig`), making 16,071 specs moved to s2 = 12.
- **Pipeline.** From there it was F54's: 2^22 screen, stage 2 (top 300 × 8
  fresh high halves), exact bias for 40 finalists, and exact BIC for those
  plus the three F54 frontier points. Then 24 exact-BIC-constrained races (C =
  each start's own worst |corr|, shifts free, `--clean-shifts`, seeds 1 and
  2) and `exact --bic` of all 120 accepted or winning specs.
- **Cost.** 39 min in all, sharing the GPU with another race queue: 126 moves
  accepted after an exact check, 68 rejected.
- **Extra check.** The 40 `orig` draws with the best stage-1 screen were also
  scored with `exact --bic`. Stage 2 replaces every pair's high halves, so
  these full specs never reach the finalists otherwise.

Results:
- **The transplant screen is no better than F54's native one.** The best
  finalist scored 0.23331 (`[16 0f02d52b 15 c2b9c959 12]`), against 0.24536
  in F54. The three F54 frontier points were the three lowest-bias starts.
  The `orig` draws took the top five screen places, but they are F54's own
  s2 = 12 specs: none of the 40 scores below 0.16994 exactly. A 16/15/15 mixer moved to s2 = 12 with its full multipliers
  does not compete.
- **Races from the F54 points moved two of them.**
  - Seed 2 took `[16 20092ccb 15 2e90b597 12]` (0.16994 / 0.0183) to
    **`[16 30094ccb 15 2e90b597 12]` = 0.16324632478768444**. Its worst cell
    is 28 → (20, 29) at **0.0131**, rms ×1000 0.66, and it has no exact pair.
    The m0 change (bits 13, 14, 28) cut the (8, 20) cell below the race's
    C = 0.0183, so another cell is now worst.
  - Seed 1 took `[16 f80cd553 15 9acb1ad9 12]` (0.21526 / 0.0084) to
    **`[16 f83cd553 15 9acb1ad9 12]` = 0.21218368689902214** at the same
    0.0084, with worst cell 5 → (8, 20).
  - `[16 78302aad 15 86521593 12]` again did not move on either seed.
- **Frontier.** `30094ccb` dominates both `20092ccb` (0.16994 / 0.0183) and
  `78302aad` (0.19763 / 0.0132). After `[16 e3fd2ab3 15 89b22d37 13]`
  (0.14911 / 0.0348) the next point is now 0.16325 / 0.0131: dividing max
  |corr| by 2.7 costs +0.014 bias. The low end is `f83cd553` (0.21218 /
  0.0084).
- **Races from transplanted starts** lowered bias by 6–26% (best end
  `[16 5bf332d3 15 1cb7a8cb 12]` 0.18975 / 0.0233), which is less than
  F54's 10–40% from native starts. No transplant-started race reached the
  frontier.
- **No new sub-0.10704 mixers.** `collect_explored32.py` lists 175 new specs
  from this run, all at 0.163 or above.

**What it means.** At 16/15/12, picking cores (random, arithmetic or
transplanted) finds starts near 0.23–0.25 at the 2^22 screen. The gains come
from races on the few points that are already good, and two of the three F54
points still moved under one more pair of seeds. More seeds on the current
frontier points are likely to pay more than a new screen.
### F56. Properties shared by good 32-bit mixers (indicative; lineage-confounded)
**Method.** `analysis/shared_props32.py` computes multiplier features (popcount,
NAF weight, bit runs, mod 8, inverse, 2-D spectral figure, pair features) for
the 2,008 exactly scored 16/15/15 mixers in `results/explored32.csv`. It also
keeps one mixer per low-16-bit core pair (206) to reduce lineage duplication,
and compares the 16 elite core pairs (bias < 0.11) against random odd
multipliers. `analysis/mod8_check.py` re-tests on independent random
populations (5,000 random 16-bit, 1,200 random 24-bit, all exact).

- **mod 8 class.** All 16 elite pairs have m0 ≡ ±3 and m1 ≡ ±1 (mod 8). The
  class is negation-invariant, consistent with F12.
  - m0 ≡ ±3 is also favoured in the random populations: ±1/±1 is worst
    (share in the best 10%: 0.04–0.05, against 0.15–0.17 for ±3/±3).
  - m1 ≡ ±1 is **not** supported. The random populations prefer ±3 for m1,
    races almost never change the class (9 of 650 accepted moves), and
    flipping bit 1 or 2 of an elite m1 (class change) costs about as much as
    flipping bits 3–6 (median 1.5–1.8× the bias at 2^26 sampled for both;
    `analysis/mod8_flip.py`, `results/mod8_flip.csv`). So it is most likely
    inherited from the 2d97/3597 lineages.
- **NAF weight.** Elite m1 NAF weight 14.4 against 11.4 for random multipliers;
  m0 13.0. In the random 16/24-bit populations a higher NAF density goes with
  lower bias (ρ −0.14 to −0.45). The published 64-bit multipliers sit
  0.5–1.8 sd above random (fmix64 23, Moremur 24/25, NASAM 26 vs mean 22.1).
  Most 64-bit references are also ±3 mod 8 (Mix13's m0 is the exception).
- **Not predictive:** popcount, spectral figure (elite low cores are, if
  anything, *worse* LCG multipliers, again matching F17), inverse features,
  and pair features (product, XOR). No single bit position is enriched among
  the elite.
- **Sparse small multiples (the useful one; see F57).** If k·m mod 2^j has a
  very sparse signed-digit form for a small odd k, then a low-weight input
  difference whose additive value is k·2^i reaches the next xorshift as a
  sparse difference. For the record's core, 3·0x21f0aaad = 0x65d20007: the low
  17 bits are 7. The exact screen "NAF density of {m0, 3·m0} mod 2^j, j ≥ 12"
  predicts the adjacent-two-bit-flip defect with Spearman −0.87 among the 28
  validation mixers with bias < 0.2. F21's m0 has 5·m0 ≡ 9 (mod 2^17), and its
  worst two-bit flip is bits (13, 15), a gap of 2, as predicted.

### F57. Candidate 64-bit metrics validated at 32 bits, plus a 64-bit pilot (indicative)
**Method.** `mixlab metrics` (`harness/src/metrics.rs`; first run as
`examples/metrics_validate.rs`, whose rows it reproduces exactly) scores any-width xmx in
noise units (ideal ≈ 1; a defect adds ms·n, so it grows with n):
- counter, bit-reversed counter and high-half counter inputs (2^24 at 32 bits);
- adjacent two-bit flips (`adj2`), additive differences x vs x+2^i (`add`), and
  plain avalanche (`sac`), all at 2^22;
- every two-bit flip {i, j} with j − i ≠ s0 (`two`, 2^18 per pair);
- BIC at 2^20.

The set is 65 exactly scored mixers, bias 0.0997–16.1, including every elite
core pair, log-spaced others and the BIC-frontier points
(`results/metric_validation/`, analysis `analysis/metric_validation.py`).

| metric | ρ vs bias, all | bias < 0.2 (n=28) | < 0.12 (n=19) |
|---|---|---|---|
| counter | 0.95 | 0.43 | 0.30 |
| bit-reversed counter | 0.93 | 0.36 | 0.41 |
| adj2 | 0.44 | 0.48 | 0.41 |
| add | 0.61 | 0.26 | 0.24 |
| sac (2^22) | 0.95 | 0.38 | −0.29 |
| BIC rms z | 0.60 | 0.07 | −0.08 |
| BIC worst corr | 0.54 | 0.03 | −0.01 |

- Across the full range everything tracks bias; among good mixers nothing
  does. These metrics see **different defects**, which is what a 64-bit
  objective needs.
- **Two-bit flips expose a large, previously unseen defect in the old record's
  lineage.** adj2 = 164 for the record, 150–230 for every `aaad`/`f0aaad`
  m0 core (record, 0.1076, 7870aaad, 5e0f5553, 61f0aaad, 6870aaad), against
  1.1–1.2 for F21 and F26. The record's worst flip is input bits {14, 15} →
  output 19 at 53% (`add` 17 vs 1.7). The cause is the sparse 3·m0 (F56).
- **Two-bit metrics agree with PractRand; BIC does not.** On the three mixers
  with PractRand runs (bit-reversed counter, 512 MB), clean tests are
  111 < 122 < 126 for record < F21 < F26. The mean two-bit metric is
  3.56 > 2.04 > 1.52, the same order; the worst-pair values are 123, 86 and 35.
  The BIC worst pair goes the other way (0.33, 0.40, 0.60). The bit-reversed
  counter metric at 2^24 does not separate them (2.6–2.8). n = 3.
- **Structural two-bit defect.** Flipping {i, i+s0} becomes a single high-bit
  difference after the first xorshift, for every constant. Some output bits
  then never or always flip (units up to 6·10^4 at 2^18). The metric excludes
  these pairs; they cannot be fixed by constants and will also exist at
  64 bits.

**64-bit pilot** (`results/metric_validation/pilot64.csv`; counters 2^22,
random 2^22, two-bit 2^20 per pair, BIC 2^20; 6.6 min for 3 mixers):

| mixer | rev counter | BIC worst corr | BIC rms z | two mean / worst | adj2, add, sac |
|---|---|---|---|---|---|
| fmix64 | 1.55 | 0.96 (not forced: one bit inside the F37 boundary, F58) | 17.8 | 1.01 / 5.4 | ≈ 1 |
| Stafford Mix13 | 0.99 | 1.00 (exact pair) | 13.4 | 1.00 / 1.6 | ≈ 1 |
| Moremur | **18.6** | 0.04 | 1.07 | 1.00 / 1.8 | ≈ 1 |

- At 64 bits, cheap structured metrics still find defects. Each reference
  fails a different one: fmix64 and Mix13 on BIC, Moremur strongly on the
  bit-reversed counter. Plain avalanche, adj2 and add are saturated at these
  sample counts.
- So a 64-bit scorecard needs several metrics. Candidates: BIC worst pair,
  bit-reversed counter, the two-bit worst pair at larger n, and the exact
  sparse-multiple screen as a free pre-filter.

**Limits.** The PractRand comparison is three mixers with one input pattern.
The two-bit metric has not been run over the whole validation set. Noise
units have sd ≈ √(2/cells) for an ideal mixer, but replicate seeds were not
run. (`mixlab metrics` adds an exact `sparse` column: the min NAF density of
{m0, 3·m0} mod 2^j, the F56 screen.)

### F58. Most of Stafford's 64-bit mixers, SplitMix64 and xxHash64's avalanche have shift-forced exact output pairs (solid: rule F37/F39, every case confirmed by BIC)

2026-11-25. `analysis/forced64_screen.sh`, `results/forced64/`
(`mixers.txt` lists sources; `screen.txt` has every forced pair and BIC at
2^18, seeds 1 and 2). Everything is computed by `mixlab forced` and
`mixlab bic`.

**Method.**
- Apply the forced-pair rule (F37, F39) to the shifts of 21 published 64-bit
  xmx mixers. The rule depends only on the shifts.
- Confirm with sampled BIC.
- At 64 bits, a 2-round template is forced iff
  max(s0 − 1, 63 − s0) ≥ s1 + max(0, 64 − 2·s2).

**Results.** 15 of 21 are forced, and in every forced mixer the BIC worst
pair is a predicted pair with corr −1.0000 on both seeds.

| mixer | shifts | forced pairs | example (input → outputs) |
|---|---|---|---|
| **Stafford Mix13 = SplitMix64** | 30/27/31 | 16 | 29 → 2, 33 |
| **xxHash `XXH64_avalanche`** | 33/29/32 | 13 | 29 → 0, 32 |
| Stafford Mix01 | 31/27/33 | 31 | 27 → 0, 33 |
| Stafford Mix03 | 31/30/33 | 7 | 30 → 0, 33 |
| Stafford Mix04 | 33/28/32 | 21 | 28 → 0, 32 |
| Stafford Mix06 | 31/27/30 | 3 | 62 → 4, 34 |
| Stafford Mix07 | 30/26/32 | 46 | 26 → 0, 32 |
| Stafford Mix08 | 30/28/31 | 10 | 60 → 2, 33 |
| Stafford Mix09 | 32/29/32 | 12 | 29 → 0, 32 |
| Stafford Mix10 | 30/32/33 | 3 | 62 → 0, 33 |
| Stafford Mix11 | 27/28/32 | 45 | 55 → 0, 32 |
| Stafford Mix12 | 29/26/33 | 51 | 26 → 0, 33 |
| Stafford Mix14 | 30/29/31 | 6 | 61 → 2, 33 |
| Kagstrom xmxmx (moremur comment) | 27/25/27 | 3 | 62 → 10, 37 |
| `XXH3_avalanche` (1 round) | 37/32 | 1,051 | 0 → 0, 32 |

The six clean ones, with their slack (how far s1 + max(0, 64 − 2·s2)
exceeds the highest reachable c = max(s0 − 1, 63 − s0)) and BIC worst
|corr|:

| mixer | shifts | slack | BIC worst \|corr\| |
|---|---|---|---|
| MurmurHash3 fmix64 | 33/33/33 | 1 | 0.96 |
| Java 17 LXM `mixLea64` (degski64 shares the shifts) | 32/32/32 | 1 | 0.93 |
| Stafford Mix02 | 33/31/31 | 1 | 0.83 |
| Stafford Mix05 | 31/29/30 | 1 | 0.25 |
| moremur | 27/33/27 | 7 | 0.04 |
| mx3 v3 (3 rounds) | 32/29/32/29 | 36 | 0.009 |

- Stafford's annealing optimised avalanche (bias) over low-entropy and
  random keys, and 12 of his 14 mixers ended up forced. Like F11 at 32
  bits, the bias objective does not see the defect and seems to pull
  toward it. SplitMix64 (Java `SplittableRandom`, xoshiro seeding and many
  libraries) and xxHash64's final avalanche inherit it.
- Slack 1 is not enough. The four mixers one bit short of the boundary
  still have strong near-exact pairs (0.25-0.96), which is consistent with
  a forced pair broken only by a rare carry. Slack 7 (moremur) and 36 (mx3)
  look clean. This is the same as F57's fmix64 0.96, which F57 put down to
  F11. fmix64 is not forced (the rule needs c ≥ 33 and c reaches only 32);
  it sits just inside the boundary.
- XXH3's avalanche is one round, and every 1-round template with
  s1 = n/2 is heavily forced. XXH3 applies it after other mixing, so this
  says nothing about XXH3 as a hash. Likewise, xxHash64 and Murmur apply
  their finalisers to an accumulated state, not to raw input.

**Prior art (2026-11-25, not exhaustive).** Nothing found that reports an
exact output-bit pair in any of these, or explains one from the shifts.
Sources checked:
- Stafford's post (avalanche only);
- Steele et al. 2014;
- Evensen's Murmur3/Variant13 and moremur posts (higher-order avalanche,
  RRC);
- Kagstrom's bit-mixer tuning notes (max BIC bias 100 for small shapes,
  unexplained; 20.5 for an xmxmx);
- Reynolds' avalanche post;
- the xxHash spec.

F57's pilot measured Mix13's BIC 1.00 without a mechanism.

**For 64-bit search.**
- Treat forced templates as excluded (`mixlab race --clean-shifts`, or
  `mixlab forced` before screening).
- Treat slack ≤ 1 as suspect. Whether a minimum slack should be a hard
  constraint needs a sweep of BIC worst |corr| against slack. A cheap next
  experiment is random multipliers at templates with slack 0-8.

### F59. 64-bit two rounds: the shift template matters most; 32/28/27-28 reaches bias 0.00064 (vs moremur 0.0130 and SplitMix64 0.00158) with no forced pair (sampled at 2^40 on the GPU; BIC at 2^20, two seeds; one funnel per batch)

2026-11-29/30. Scores are the debiased sampled bias (score = 1000·√ms) from
`mixlab sample --bits 64` and `mixlab race --bits 64`, now on the GPU
(`sampled64_r*` in `gpu_kernel.cu`, bit-identical to `bias::sampled`,
~2^32 inputs/s on the RTX 5080, about 60x the CPU). All mixers here are on
clean templates (`--clean-shifts`, F58).

**The floor.** For a near-ideal mixer the noise of the debiased ms is
sd ≈ √2/(64·n), so 2^32 inputs resolve ms only to ±5e-12 (score ≈ 0.0022) and
2^40 to ±2e-14. Moremur's ms is 1.7e-10, but everything good below is
1e-12 or less, so 2^28-2^32 screens only remove failures.

**Races** (`results/race64_2026_11_29/`, `analysis/race64.sh`). Starts:
SplitMix64's and fmix64's multipliers moved to moremur's 27/33/27 (0.0085
and 0.0106 at 2^32, already below moremur). Stage 1 (cap 2^31, verify
2^32): one accepted step each (to 0.0041 and 0.0024), then every candidate
ran to the cap and failed verification; the incumbent was within noise
of zero. Stage 2 (cap 2^34, verify 2^36, 48 neighbours): 0.0017 and 0.0020
after ~1.5 h, ~40 min per iteration, because every tied candidate goes to
the cap and to a 2^36 verification. At 2^40 the two race winners are 0.0017
and 0.0021. Racing from a fixed start is too slow at this floor.

**Transplant screen** (`analysis/transplant64.py`, `results/transplant64/`).
The 19 published 2-round multiplier pairs (`results/forced64/mixers.txt`)
on every template with s0, s2 in 23..36, s1 in 24..37 and slack ≥ 3 against
the F58 boundary: 23,617 specs. Funnel: 2^28 (keep ms < 1 floor sd: 2,144),
2^31 (206), 2^34 (top 24), 2^37 on fresh inputs, 2^40 on the finalists.
- The good region is narrow: all of the 2^34 top 24 have s0 = 31-33,
  s1 = 27-31, s2 = 27-30, and 15 of the 19 pairs have their lowest 2^31
  template there (a noisy minimum; the exceptions are within one or two
  shifts: Mix11 33/28/24, Mix14 30/30/28, fmix64 30/27/27, Mix13 31/33/31). fmix64's multipliers at 32/28/27 score
  0.00117 (ms 1.36e-12 ± 0.04e-12), 16x below fmix64 itself (0.0190 at
  33/33/33) and below SplitMix64.
- Low s2 leaves an output pair (k, k+s2) correlated. At 2^18-2^20 the
  worst BIC pair of most low-bias transplants is (6, 35), (8, 36) or
  (10, 37) at 0.07-0.49. 41 of the 206 have worst |corr| < 0.03 at 2^18, and 28
  of those 41 carry fmix64's multipliers (SplitMix64's: 8).

**Random multipliers on the best templates** (`analysis/random64.py`,
`results/random64/`). 5,000 random odd pairs on each of 32/28/27, 31/28/27,
32/28/28 and 32/27/27, through the same funnel (2^28: 3,159 kept; 2^31:
429; 2^34: 19 by bias and by BIC; 2^37 fresh; 2^40). 15% of random pairs
pass the first cut, so the template does most of the work.

| Mixer | Bias (2^40) | ms ± sd | BIC worst (2^20, 2 seeds) |
|---|---:|---|---:|
| `[32 ed28512f362b0ab5 28 7a62d6b836947145 28]` (random) | **0.00065** | 4.25e-13 ± 0.28e-13 | 0.116 (9, 37) |
| `[32 23bc9bca8db54b53 28 fe375f5ae4b95717 27]` (random, batch b) | 0.00070 | 4.91e-13 ± 0.29e-13 | 0.030 (10, 37) |
| `[32 03d8d05e3455254b 27 0790fc78594d5737 27]` (random, batch b) | 0.00075 | 5.55e-13 ± 0.30e-13 | 0.068 (10, 37) |
| `[32 d079ca1ab95674a3 28 443ca6a9ab44c749 27]` (random) | 0.00077 | 5.86e-13 ± 0.30e-13 | 0.030 (10, 37) |
| `[32 c94eec5ca1662659 27 6fb88d3dc4d5c9db 27]` (random) | 0.00082 | 6.69e-13 ± 0.32e-13 | 0.023 (10, 37) |
| `[32 0e9846af9b1a615d 30 0e9846af9b1a615d 30]` (Kagstrom's m) | 0.00092 | 8.47e-13 ± 0.34e-13 | 0.49 (4, 34) |
| `[32 1b2a6c46d72a6b4d 28 b2018e0ea490a9b1 27]` (random) | 0.00099 | 9.89e-13 ± 0.36e-13 | 0.025 |
| `[32 ff51afd7ed558ccd 28 c4ceb9fe1a85ec53 27]` (fmix64's m) | 0.00117 | 1.36e-12 ± 0.04e-12 | 0.016 (10, 37) |
| race winner `[27 ff51afd74d558ccd 33 c4ceb8de1a85ed53 27]` | 0.0017 | 3.00e-12 | 0.024 |
| SplitMix64 / Mix13 `[30 bf58476d1ce4e5b9 27 94d049bb133111eb 31]` | 0.00158 | 2.49e-12 | 1.0 (forced) |
| moremur `[27 3c79ac492ba7b653 33 1c69b3f74ac4ae35 27]` | 0.0130 | 1.68e-10 | 0.036 |
| fmix64 `[33 ff51afd7ed558ccd 33 c4ceb9fe1a85ec53 33]` | 0.0190 | 3.62e-10 | 0.96 |

Full 2^40 rows: `results/final64/`.

**Batch b** (`results/random64b/`): 15,000 more random pairs on each of
32/28/27 and 32/27/27, stricter cuts (2^28: 3,173 kept; 2^31: 401; 2^34:
16 by bias and BIC; 2^37 fresh; 2^40). Its best, `[32 23bc9bca8db54b53 28
fe375f5ae4b95717 27]`, read 3.73e-13 at 2^37 and 4.91e-13 at 2^40 (the
2^37 pick was among 16, so some winner's curse). It is 1.6 sd above the
headline `ed28...` at 2^40 with a quarter of its worst BIC pair, so the two
were rescored at 2^42 on new inputs: `ed28...` 4.15e-13 ± 0.11e-13 (score
0.000644), `23bc...` 5.21e-13 ± 0.12e-13 (0.000722). The difference is
6.6 sd, so `ed28...` is the lowest-bias mixer found and `23bc...` the best
at worst |corr| ≈ 0.03 (`results/final64/bias_p42.csv`). Two batches of 20,000 and 30,000 random
pairs gave finalists of the same size (ms 4-6e-13), which suggests the
32/28/27-28 floor for random constants is about there; a third batch is
unlikely to move it by more than the noise. The BIC noise floor at 2^20 is about
0.005, so every worst pair above is real; the clean templates still leave
weak (k, k+s2) pairs.

**Limits.** Sampled, not exact: the 2^40 values have ~5% standard error,
and the finalists were picked from thousands, but the 2^37 and 2^40 passes
use fresh inputs, so the table values are unbiased for those specs. Bias
and BIC only; none of these has been through PractRand or the F57
scorecard. The random batch is one seed per template. The searched shift
box (s in 23..37) is a guess, though no template outside s0 = 31-33,
s2 = 27-30 reached the 2^34 top 24.

### F60. Chained frontier races: s2 = 13 reaches 0.13414 at max |corr| 0.0347 and s2 = 12 reaches 0.15083 at 0.0131; the record and all 15 sub-0.10704 cores are race optima under 3 more seeds (exact bias and BIC over 2^32; races are one run per seed)

2026-11-30, about 2 h of GPU time in four rounds. Queues
`analysis/queue_races_20261130{,b,c,d}.sh`, results in
`results/races_2026_11_30{,b,c,d}/`. Every race used F18 settings
(25 iterations, 96 neighbours, patience 6). The low-|corr| races used
`--max-bic-corr C --bic-exact --clean-shifts` with C = the start's own
exact worst |corr|, shifts free. Every accepted or winning spec was then
scored with `exact --bic`.

- **Round 1 (24 min).**
  - Record pool: the best spec of each of the 15 distinct sub-0.10704 core
    pairs in `explored32.csv`, raced without constraint by `race_list.py`
    (seeds 901+, 3 per start, 45 races). 12 of the 15 starts never moved,
    the record and `9c013335` among them. The other three moved a little:
    `[16 2c013335 15 cca5d269 15]` 0.10307, `[16 e10332d3 15 84ca34d7 15]`
    0.10519 and `[16 230734cb 15 749a3597 15]` 0.10594. These are the
    session's **3 new sub-0.10704 mixers**, and none is close to the record.
  - The 9 README frontier points, seeds 3-5 (27 races). Only two moved.
    `e3fd2ab3/89b22d37` (s2 = 13, 0.14911) went to
    `[16 efbf2ab3 15 d9b22d37 13]` 0.13579 at the same worst cell, and
    `30094ccb` went to `[16 f0094ccb 15 2e90b597 12]` 0.16254.
- **Round 2 (47 min).** The starts were the best spec per low-16-bit core
  pair from every exact-BIC CSV under `results/`. That meant 15 starts at
  s2 = 13 (max |corr| ≤ 0.06, seeds 6-8), 12 at s2 = 14 (≤ 0.15) and 9 at
  s2 = 12 (≤ 0.03), each with seeds 6-7. 87 races ran and 25 of the 36
  starts moved.
- **Rounds 3-4 (29 + 12 min).** Every end that moved in the round before was
  raced again: 28 ends with seeds 9-10, then 13 ends with seeds 11-12.
  Round 3 moved 13 of the 28. Round 4 moved no frontier point.

New frontier points (exact over 2^32):

| Mixer | Exact bias | max \|corr\| | Worst cell (in → j,k) | rms ×1000 | Lineage | Replaces |
|---|---:|---:|---|---:|---|---|
| **`[16 efbf2ab3 15 69b22d37 13]`** | **0.13414** | **0.0347** | 26 → 13,20 | 1.51 | `e3fd2ab3/89b22d37` → `abff2ab3/69b22d37` (r1) → (r3) | `f4032ad3` 0.14680 / 0.0417, `e3fd2ab3` 0.14911 / 0.0348 |
| **`[16 7008cccb 15 c990b597 12]`** | **0.15083** | **0.0131** | 4 → 8,20 | 0.60 | F54 `20092ccb` → `f008cccb` (r2) → (r3) | `30094ccb` 0.16325 / 0.0131 |
| `[16 f0094ccb 15 2e90b597 12]` | 0.16254 | 0.01305 | 28 → 20,29 | 0.66 | `30094ccb` (r1) | |
| `[16 7470aaad 15 3e521593 12]` | 0.20469 | 0.0124 | 13 → 8,20 | 0.53 | `7870aaad/be521593` 0.22606 (r2) | new point |

Exact biases: 0.1341385575339098, 0.15083095985180664,
0.16254053973351873 and 0.20468805550974645.
`7008cccb` is 0.00008 above `f0094ccb` in max |corr|, so both stay on the
frontier. At s2 = 13 the frontier now runs from 0.0347 straight to s2 = 12:
dividing max |corr| by 2.6 costs +0.017 bias (it was +0.014 from a worse
s2 = 13 point). The s2 = 14 points (`750732cb`, `760f3553`) and
`f83cd553` (0.21218 / 0.0084) did not move under 4-7 seeds each.

- **Chains matter.** Both large gains needed two rounds: an end raced again
  with new seeds found moves its first race missed. `efbf2ab3/69b22d37`
  combines the m0 that one round-1 seed found with the m1 that another
  found. A start that sits still under 2-3 seeds stayed still in every
  later round.
- **Template drift.** Two 17/15/14 starts stayed at s0 = 17, and
  `[17 49fd3553 15 55b21a93 14]` reached 0.13506 at 0.0816. That is 0.005
  above `760f3553` at the same |corr|, so not a frontier point. Other
  17/15/14 starts moved to s0 = 16, as in F52.
- **No new record.** `collect_explored32.py` lists 146 specs that are new
  since the last commit (29,499 in all). Three are below 0.10704, and the
  best of them is 0.10307.

**What it means.** The record's neighbourhood is exhausted for
single-race search: 3 more seeds on each of the 15 sub-0.10704 cores moved
none of the top two. The low-|corr| frontier was not: re-racing moved ends
lowered bias by 10% at s2 = 13 and 7.6% at s2 = 12, and these gains appeared
only after a second round. A next run could race the moved ends again
until a round moves nothing, from more F52/F54 map points per template.
That would likely reach the same kind of local optima again.

### F61. A basin search beats the record: `[16 c7032ab3 15 2e35cb29 15]` = 0.09601662154314489 (exact, GPU and CPU agree); no new basin, the winner is in F43's 2ab3/34d7 family (races are one run per seed)

2026-11-30. `analysis/basin_search.py`, queues
`analysis/queue_basins_20261130.sh`, `queue_c703_followup.sh` and
`queue_c703_followup2.sh`. Results are in `results/basins_2026_11_30/`
and `results/c703_followup/`.

**Basin search (2 h).** This is F43's unseen-core sweep at 16/15/15 with a
new seed and two race arms.
- **Screen.** `native_cores.py gen --seed 13` built 100,000 random and
  1,598 arithmetic core pairs absent from `explored32.csv`, plus 30
  controls. Each had 2 high halves at 2^22 (19 min). Stage 2 took the top
  1,000 pairs × 8 draws, then exact bias for the best extension of the top
  300 plus 5 controls.
- **Races.** Every start was raced twice, seed 1, `--fix-shifts`, F18
  budget:
  - **free:** F43's arm.
  - **pinned:** `--fix-low-bits 12`, which keeps the start's low 12 bits of
    both multipliers. The aim was to stop F43's drift back to known basins.
- **Novelty.** Novelty is the bit distance of the folded low-16 core pair
  from the 65 known core pairs with a 16/15/15 mixer below 0.115. Those
  pairs were frozen before the run in `known_cores.csv`.
- **Seed 2.** A second free race from every start (seed 2) followed.

| arm | races | 1% | 10% | 50% | < 0.10704 | best winner ≥ 6 bits from a known core |
|---|---:|---:|---:|---:|---:|---:|
| free | 305 | 0.11036 | 0.12089 | 0.13902 | 1 | 0.10883 |
| free, seed 2 | 305 | 0.11154 | 0.12242 | 0.13877 | 2 | 0.11154 |
| pinned | 305 | 0.11599 | 0.13421 | 0.15442 | 2 | 0.11599 |

- **Pinning does not find better new basins.** The pinned winners are worse
  at every quantile. The best pinned winners below 0.10704 sit on known
  cores (`02fccd35/0b5a3597` 0.10512, `230734cb/749a3597` 0.10594). The best
  far-from-known winner of any arm is the free arm's
  `[16 0dc3b335 15 12e9b459 15]` at 0.10883, 6 bits from a known pair.
  Holding a random core's low bits keeps the race in a basin that is
  usually poor, which agrees with F43 and F48.
- **Most cores still drift.** 283 of 305 free races changed the low-16
  core, as in F43.

**The new best.** Free race `free_r069` started from the random,
unseen-core `[16 0f022a53 15 c2b94b29 15]` (exact 0.2255, 4 bits from a
known pair). In 19 iterations and 32 s it reached
`[16 c7032ab3 15 c2b5cb29 15]` = 0.09766, below F30's record. Its last
three moves were bit 5 of m0's core (`2ad3` → `2ab3`: 0.1210 → 0.1109),
then m1 bit 18 (0.1032), then m1 bit 20 (0.0977).
- **F45 follow-up.**
  - An iterated radius-3 climb (`family_followup/climb.sh`) went to
    `…62b5cb29` 0.09751 and then stopped.
  - The exact m1 top-byte sweep found `3cb5cb29` at **0.09608**, 5 bits
    away, which the climb's move set could not reach.
  - A second climb found `2e35cb29` at **0.09601662154314489**. A further
    climb and both top-byte sweeps found nothing better, so it is a radius-3
    optimum and best in each top byte.
  - Two copies of the cycle script ran at once by mistake. They used the
    same seeds and wrote identical results.
- **Exact checks.** 0.09601662154314489 on the GPU and on the CPU (`eval
  --exact --cpu`). Exact BIC: worst cell 13 → (2, 17) at −0.627, rms ×1000
  17.8, no exact pair. The old record's worst cell is 0.603 at rms 11.3, so
  the new best is slightly more correlated.

| | spec | exact bias | max \|corr\| |
|---|---|---:|---:|
| **new best** | `[16 c7032ab3 15 2e35cb29 15]` | **0.09601662154314489** | 0.6266 |
| race end | `[16 c7032ab3 15 c2b5cb29 15]` | 0.09765711528790133 | 0.6266 |
| F30 | `[16 4b0332d3 15 549a3597 15]` | 0.09873011186879989 | 0.6029 |

**Where it sits.** The folded core pair 2ab3/34d7 is F43's
`[16 1f00d54d 15 22b5cb29 15]` (0.10683): m0 `d54d` is the negation of
`2ab3`, and m1 shares the low 20 bits `5cb29`. F60's race from that mixer
(seeds 901-903) and F43's own race never left 0.10683. The new best's m0
high half `c703` is next to the F29/F30 record's `cb03`/`4b03`, so the
winner pairs an F30-like m0 top with an F43 core. **This is a new best in a
known family, not a new basin.** It took one lucky race from a random start
plus 3 local steps (about 45 min). That supports F43's "many short races
from diverse starts": the 2ab3/34d7 family had been raced from its own
winner with 4 seeds without getting below 0.1068.

- **Sub-0.10704 mixers: 562 new.** `collect_explored32.py` now lists
  41,482 specs, 11,983 more than at F60, mostly race incumbents and
  radius-3 neighbours. 29 specs are below F30's 0.09873, all in the c703
  family.
- **Limits.** One race per start per seed. The climb uses racing verdicts
  for the roughly 50,000 worse neighbours per step (F13 drop rate), and the
  climb and top-byte results are exact. The joint top-byte sweep (F32) and
  PractRand have not been run on the new best.

### F62. A core atlas, and cores built by its rules: race winners from rule-built starts are better than F61's random-core winners at equal budget (3× as many below 0.115, 3.6× as many far-from-known), but no new record (races are one run per seed)

2026-12-01. `analysis/core_atlas.py`, `analysis/rule_cores.py`, queues
`analysis/queue_rule_cores_20261130.sh` and
`analysis/queue_rule_cores_followup.sh`. Results are in
`results/core_atlas/` and `results/rule_cores_2026_11_30/`.

**Atlas (before this run).** A family is one sign-folded low-16 core pair
(F12) of the exactly scored 16/15/15 mixers in `explored32.csv`; basins are
single-linkage clusters at folded core distance ≤ 4.
- 6,982 families, 29 with a mixer below 0.11, in 14 basins. One basin holds
  13 of the 29, including the record (2ab3/34d7) and F30 (32d3/3597). The
  rest are mostly single families with one lineage (354b/52e7 0.10018,
  32d3/4a69 0.10053, 3335/2d97 0.10207, …).
- **Features of good cores.** The least lineage-confounded sample is the
  1,615 free race winners from random starts (F43, F61). Share of each class
  in their best decile (bias < 0.12284):
  - m0 ≡ ±3 (mod 8) 0.108, against 0.014 for ±1 (as F56).
  - m1 ≡ ±1 (mod 8) 0.171, against 0.063 for ±3. F56 found random,
    unraced mixers prefer ±3 for m1; race optima prefer ±1.
  - m0's sparsest small multiple (signed NAF of k·m0 mod 2^16, odd k ≤ 15)
    at k = 3: 0.117, k = 5: 0.090, any other k: 0 of 118.
  - m1's sparsest small multiple at k = 5, 7, 9: 0.12–0.13; k = 3: 0.073;
    k = 11: 0.052; k = 13: 0.011.
  - F53 (2, 17) cell below 0.3345 (near 1/3): 0.262, against 0.051 when the
    cell is above 0.40.
  - Spearman of bias with m0's NAF weight −0.31, with m1's −0.11.
  - Nearly every elite family's (2, 17) cell is ≈ 0.3336 or ≈ 0.397.

**Rule-built cores.** `rule_cores.py --seed 21` drew 100,000 core pairs
under these rules: m0's low 18 bits from F53's table below 0.40 with m0 ≡ ±3
(713 m0 cores, 57 near 1/3), m1 random in the matching ±1 class with
k ∈ {5, 7, 9}, and the folded pair at least 5 bits from all 29 elite
families. The rest is F61's pipeline unchanged (2 high halves at 2^22,
stage 2 top 1,000 × 8, exact top 300, then one free race per start per
seed), so F61's free arms are an equal-budget control.

| pool | races | 1% | 10% | 50% | < 0.12284 | < 0.115 | < 0.11 | < 0.115 and ≥ 5 bits from known |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| rule, seed 1 | 300 | 0.10834 | 0.11458 | 0.13095 | 82 | 34 | 10 | 13 |
| rule, seed 2 | 300 | 0.11072 | 0.11702 | 0.13178 | 62 | 18 | 1 | 5 |
| F61 random, seed 1 | 305 | 0.11036 | 0.12089 | 0.13902 | 35 | 7 | 3 | 2 |
| F61 random, seed 2 | 305 | 0.11154 | 0.12242 | 0.13877 | 35 | 10 | 3 | 3 |

- **The rules work out of sample.** They were read off F43/F61 winners and
  tested on fresh starts. Rule starts give about 2× as many best-decile
  winners and 3× as many below 0.115.
- **Near 1/3 is not better than the rest of the table.** near3 starts
  (140 races) and low40 starts (460) had the same median (0.1307, 0.1317)
  and 10% quantile (0.1164, 0.1162).
- **Cores still move.** 235 and 216 of 300 races changed the low-16 core.
  43 and 36 winners ended within 3 bits of a known good core.
- **Follow-up (F45 treatment, about 20 min).** Climbs alternated with m0/m1
  top-byte sweeps on the 2 best winners and the 3 best far-from-known ones:

| race winner | after follow-up | family | note |
|---|---|---|---|
| `[16 e1012acb 15 549635a7 15]` 0.10249 | `[16 21012acb 15 549635a7 15]` **0.10003** | 2acb/35a7 | 3rd best family; record's basin |
| `[16 550332d3 15 9129cb27 15]` 0.10509 | `[16 df0332d3 15 9129cb27 15]` 0.10250 | 32d3/34d9 | F30's m0 core |
| `[16 c7f35553 15 90a735a3 15]` 0.10843 | unchanged | 5553/35a3 | new basin; m1 ≡ ±3, k = 11 |
| `[16 e60b32d3 15 cae9cd47 15]` 0.10927 | `[16 f00b32d3 15 cae9cd47 15]` 0.10886 | 32d3/32b9 | |
| `[16 6940d2b5 15 70adcb47 15]` 0.10945 | unchanged | 2d4b/34b9 | new basin |

- **Atlas after the run.** 7,929 families, 41 below 0.11, 16 basins. The
  record's basin grew from 13 to 21 families. The far-from-known winners
  stay above 0.108, so **the rules find good cores more often but have not
  found a second basin near the record.** The two winners that improved
  most fell back into F30's/the record's basin.
- **Sub-0.10704 mixers: 265 new.** `collect_explored32.py` now lists
  52,415 specs (1,679 below 0.10704).
- **Limits.** One race per start per seed. The rules come from race winners
  that the same race harness produced, so they partly describe where races
  end, not only what is good. `native_cores.py stage2` used its default seed,
  so its 8 high-half draws are F43's and F61's; one of them (0f02/c2b9) gave
  both F43's c0 start and F61's record start.

### F63. PractRand and the F57 scorecard on the 64-bit frontier: ed28 and c94e pass four of five streams to 4 GiB; every 2-round mixer fails BRank on the bit-reversed counter at 1-2 MiB (PractRand to 4 GiB, one run per stream; scorecard at F57's pilot settings)

2026-12-01. `results/practrand64/` (PractRand 0.96, `stdin64`, five
streams), `results/scorecard64/` (`mixlab metrics --bits 64 --kctr 22
--nrand p22 --ntwo p20 --nbic p20`). The PractRand stream is the new
`mixlab feed` (`tests/feed.rs`; byte-identical to `practrand_feed.c` at 32
bits), driven by `analysis/run_practrand.py --bits 64`.

| Mixer | Bias | Ctr / Rot / Rev / Compl / Weyl: first FAIL (log2 bytes) | FAIL rows at 4 GiB | Scorecard |
|---|---:|---|---:|---|
| ed28 | 0.00065 | - / - / 20 / - / - | 19 | all ≈ 1; BIC rms z 1.40, worst 0.116 |
| 23bc | 0.00070 | 25 / 25 / 20 / 25 / - | 29 | all ≈ 1; BIC worst 0.030 |
| c94e | 0.00082 | - / - / 20 / - / - | 20 | all ≈ 1; BIC worst 0.023 |
| fmix64's m at 32/28/27 | 0.00117 | 21 / 21 / 20 / 21 / - | 33 | all ≈ 1; BIC worst 0.016 |
| Kagstrom's m at 32/30/30 | 0.00092 | - / - / 21 / - / - | 1 | all ≈ 1; BIC rms z 4.1, worst 0.49 |
| SplitMix64 | 0.00158 | 26 / 26 / 20 / 26 / - | 19 | BIC rms z 13.4, worst 1.0 (forced) |
| moremur | 0.0130 | - / 30 / 20 / - / - | 34 | rev counter 18.6 |
| fmix64 | 0.0190 | 25 / 31 / 21 / 25 / - | 11 | rev 1.55, adj2 1.12, two-bit worst 5.4, BIC 0.96 |

- **The bit-reversed counter breaks every two-round 64-bit mixer.** All
  eight fail `BRank(12)` at 1-2 MiB, and all but Kagstrom's also fail
  low-bit folded tests (`[Low1/64]`, `[Low4/64]` FPF, Gap-16, DC6, BCFN).
  Over the first 2^29 outputs only the top 29 input bits vary, and two
  rounds leave GF(2)-linear structure that the rank test finds. This
  matches Evensen's RRC results for this shape. It does not rank the new
  mixers against the published ones: SplitMix64 and moremur fail the
  same way.
- **On the other four streams the new frontier does better than the
  published mixers.** ed28 and c94e have no FAIL to 4 GiB on counter,
  rotated, complemented and Weyl. SplitMix64 fails BRank on three of those
  streams from 64 MiB, fmix64 from 32 MiB (plus Gap-16), and moremur on
  the rotated counter at 1 GiB. 23bc and fmix64's multipliers at 32/28/27
  fail BRank on the plain-counter streams (from 32 MiB and 2 MiB), so the
  BIC-lean frontier point is not the PractRand-best one.
- **The scorecard sees none of this.** At F57's settings all five
  frontier mixers are at noise (≈ 1) on counter, bit-reversed counter,
  high counter, adj2, add, sac and two-bit flips. Only BIC separates them.
  The scorecard's bit-reversed metric (avalanche of a reversed counter)
  still catches moremur (18.6) but not the rank defect.
- **Kagstrom's multipliers at 32/30/30** have the fewest FAIL rows (one
  BRank on the reversed counter) despite a 0.49 BIC pair. PractRand at
  4 GiB and BIC measure different things here.

**Limits.** One PractRand run per stream to 4 GiB. FAIL counts are
correlated rows, not independent tests. The reversed-counter result is a
floor for the whole two-round family, so comparisons rest on the other four
streams; longer runs (2^36+) are needed to order ed28 and c94e.

### F64. At 64 bits the low 32-bit core sets both the bias floor and the worst BIC pair; a core search on 32/28/27-28 (sampled bias to 2^40; BIC at 2^18-2^20)

2026-12-01. `analysis/core64.py`, `results/core64/`.

**Core controls (paired, as F16).** Seven cores (the low 32 bits of both
multipliers) keep their shifts: ed28, 23bc, c94e, d079, 2274, fmix64's m
at 32/28/27, moremur's m at 32/28/27. Seven random cores go on 32/28/27.
Every core gets the **same** 16 random high-half pairs (224 specs, bias at
2^35, BIC at 2^18).

| core | ms median (16 highs) | min | max | BIC worst \|corr\| median (min-max) |
|---|---:|---:|---:|---|
| ed28 | 9.2e-13 | < 0 | 1.0e-11 | 0.116 (0.113-0.120) |
| 23bc | 9.0e-13 | < 0 | 3.6e-12 | 0.031 (0.029-0.034) |
| c94e | 9.2e-13 | 1.6e-13 | 6.8e-12 | 0.020 (0.018-0.043) |
| d079 | 2.6e-12 | < 0 | 4.0e-11 | 0.031 (0.027-0.033) |
| 2274 | 2.4e-12 | 7.6e-13 | 1.3e-10 | 0.024 (0.021-0.035) |
| fmix64 m | 2.2e-12 | 3.9e-13 | 2.4e-11 | 0.018 (0.015-0.027) |
| moremur m | 1.7e-10 | 1.5e-10 | 6.0e-10 | 0.036 (0.034-0.040) |
| 7 random | 1.4e-11 to 2.4e-7 | 6.1e-12 to 2.35e-7 | | 0.031 to 0.480 |

(sd of ms at 2^35 is about 6e-13 near zero.)

- **Bias has a core floor.** A bad core cannot be rescued by its high
  halves: moremur's core never goes below 1.5e-10 and random3's never below
  2.35e-7. Good cores give medians around 1e-12 with any high half, 10-10^5x
  below random cores. This is a much stronger core effect than at 32 bits
  (F16, where a good core with random highs was 2-3x worse than its source).
- **The worst BIC pair is fixed by the core.** Within a core the worst
  |corr| varies by about ±0.005 over 16 high halves, about the BIC noise at
  2^18; between random cores it ranges 0.03-0.48. The cell is always a
  lowest final-shift pair (j, j + s2) with j ≥ 64 − 2·s2. By the
  `corescan.rs` argument such a cell depends only on m0 mod 2^(j+1+s1) and
  m1 mod 2^(j+1): at 32/28/27 the cell (10, 37) needs the low 39 bits of m0
  and the low 11 of m1. The 32-bit core holds all of m1's and all but 7 of
  m0's, and the data show those 7 bits barely move it.

**What predicts a good core.** Stage 1 below scored 30,000 random cores
(one random high half each, 2^28). Over all of them, Spearman ρ between
ms and the NAF weight of the 32-bit core is −0.60 for m0 and −0.41 for m1.
Plain popcount is ≈ 0, and the NAF weight of 3·m (F56's sparse multiples)
is −0.03 to −0.08. m ≡ ±3 mod 8 passes the first cut 21% of the time
against 14% for ±1 (F56 saw the same preference at 32 bits). Pass rate
(ms < 1 sd at 2^28) by NAF weight of both core halves:

| NAF(m0 core) \ NAF(m1 core) | ≤ 9 | 10-11 | 12-13 | 14-15 |
|---|---:|---:|---:|---:|
| ≤ 9 | 0% | 0% | 0% | 0% |
| 10-11 | 0% | 3% | 9% | 11% |
| 12-13 | 2% | 16% | 37% | 44% |
| 14-15 | 11% | 44% | 66% | 70% |

(A random odd 32-bit number has NAF weight about 10.7; the maximum is 16.)

**Core search** (`results/core64/search/`). Two arms on 32/28/27 and
32/28/28:
- random cores: 30,000 (20,000 / 10,000), 16-20% pass stage 1;
- designed cores: 20,000 (15,000 / 5,000) with NAF ≥ 13 in both halves and
  both ≡ ±3 mod 8, 57-61% pass.

Funnel, each pass with fresh high halves and fresh inputs: 2^28 (8,364
cores below zero), 2^30 one high (top 300; 249 designed), 2^33 three highs
plus core BIC at 2^18 (64 of 300 below 0.03), 2^34 with 16 highs for 21
cores, the best two specs of the top 10 cores at 2^37, the top five at
2^40, two at 2^42.

| Mixer | core median ms (16 highs, 2^34) | Bias at 2^40 | 2^42 | BIC worst (2^20) |
|---|---:|---:|---:|---:|
| `[32 029da1728ce6d4b3 28 c6a870c3a6ac8a33 27]` | 1.0e-12 | **0.000556** (3.09e-13 ± 0.26e-13) | **0.000570** (3.25e-13 ± 0.10e-13) | 0.021 |
| `[32 413251bf7e55a2a5 28 97bed43899454723 28]` | 1.5e-12 | 0.000589 (3.47e-13) | | 0.074 |
| `[32 a03cd8427494b58d 28 6caaec433cba5365 27]` | 1.5e-12 | 0.000619 (3.83e-13) | 0.000665 (4.42e-13 ± 0.11e-13) | 0.027 |
| `[32 632808376d49cd4d 28 fc596c1ac1753115 27]` | 5.9e-13 | 0.000726 (5.27e-13) | | 0.026 |
| `[32 f6679ae67494b58d 28 55a6c5703cba5365 27]` | 1.5e-12 | 0.000784 (6.15e-13) | | 0.026 |
| previous best ed28 (F59) | 9.2e-13 | 0.000652 (4.25e-13) | 0.000644 (4.15e-13 ± 0.11e-13) | 0.116 |

- **New best, on both axes.** `029da172...` is 6 sd below ed28 at 2^42
  with a fifth of its worst BIC pair. The 12 best cores at the 2^34 pass
  all came from the designed arm (5 of the 21 there were random).
- The core medians of the best new cores (0.6-1.5e-12) match the best
  known ones (ed28, 23bc, c94e ≈ 0.9e-12 in the controls). The gain is
  from searching many low-BIC cores and then many high halves for the
  best of them: the core fixes the BIC pair, so the high-half search can
  chase bias alone.
- PractRand to 4 GiB (`results/core64/practrand/`): all three finalists are
  clean on counter, rotated, complemented and Weyl streams and fail BRank
  on the reversed counter from 1 MiB (18, 10 and 20 FAIL rows; ed28 19).
  The F57 scorecard (`results/core64/scorecard.csv`) is at noise on every
  metric; BIC rms z 1.02, 1.03, 1.28.

**Limits.** Sampled bias; the 2^40/2^42 passes use fresh inputs but the
finalists were picked from many, and they do regress: `a03cd842...` went
from 3.83e-13 at 2^40 to 4.42e-13 at 2^42 (about 2 sd), behind ed28. Only
`029da172...` is confirmed below ed28 at 2^42. The NAF effect is a correlation on one template family. Each core
search arm is one seed. Core BIC was taken at 2^18 on one spec per core.

### F65. Polishing race winners pays more than racing more starts: `[16 bf0332d3 15 b159b597 15]` = 0.09851 (second best known, below F30), and a new basin d52d/cb47 at 0.10243 with worst-pair |corr| 0.3346; a replicate of F62's rule cores loses most of their edge (exact bias and BIC over 2^32; races are one run per seed)

2026-12-02/03, overnight. `analysis/queue_overnight_20261202.sh`,
`analysis/queue_d52d_seeds.sh`, `analysis/pick_followup.py`. Results are in
`results/rule_cores_2026_11_30/followup2/`, `results/rule_cores_2026_12_02a/`,
`results/d52d_seeds_2026_12_02/` and `results/overnight_2026_12_02_bic.csv`.
The climb step files (candidate lists and race verdicts) are packed in each
directory's `bulk_climb_steps.tar.zst`.

**A. F45 follow-up on 30 more F62 winners (3.3 h).** F62 ran the follow-up on
5 winners: alternating radius-3 climbs and m0/m1 top-byte sweeps, at most 4
cycles. This run took the 30 best distinct F62 winners not already polished,
at least 8 of them ≥ 5 bits from known cores (`pick_followup.py`).
- 20 of 30 improved. The median gain among those was about 0.004, and the
  largest was 0.0103 (0.11235 → 0.10201). 10 of the 30 ends are below 0.10704,
  against 1 of the 30 starts.
- Best ends: `[16 e63f2ab3 15 748a3657 15]` 0.10183 (from 0.11017),
  `[16 9e3f2d4b 15 549635a7 15]` 0.10201, `[16 f8832ab3 15 de35b4d7 15]`
  0.10213, `[16 1300d52d 15 3cadcb47 15]` 0.10243, and
  `[16 24ff2ab3 15 51b22d37 15]` 0.10367. All but 1300 are in the
  record's/F30's basin (2ab3, 2d4b and 2ab5 m0 cores).
- **New basin d52d/cb47.** The far-from-known F62 winner
  `[16 9500d32d 15 b0adcb47 15]` (0.10970, 6 bits from every known good core)
  polished to `[16 1300d52d 15 3cadcb47 15]` = **0.10242948788799176**
  (GPU and CPU agree).

**More seeds for d52d/cb47 (45 min, run alongside).** Unconstrained races
(`race_list.py`, F60 settings, base seed 921) went from three family members
on distinct low-16 cores, 8 seeds each. The three best distinct race ends were
then polished.

| start | 8 race ends | after polish |
|---|---|---|
| `[16 1300d52d 15 3cadcb47 15]` 0.10243 | all 8 stay at 0.10243 | unchanged |
| `[16 9500d32d 15 b0adcb47 15]` 0.10970 | 7 × `…bcadcb47` 0.10621, 1 × 0.10780 | → 1300d52d/3cadcb47 |
| `[16 0f02532d 15 c2b9cb47 15]` (F62 start, 0.15181) | 0.11388 to 0.13516 | `1b03532d/b8adcb47` → 1300d52d/3cadcb47 |

All three polish paths end at the same mixer, so 0.10243 is the floor of this
basin as far as these moves reach. Its exact BIC is the useful part: the worst
cell is (2, 17) at **−0.3346**, at F53's 1/3 floor. This is a new point on
the README's low-correlation frontier, 0.0046 below TheIronBorn's 0.10704 at
nearly the same worst pair (0.3346 against 0.3334) and 0.065 lower in |corr| than `9c013335`
(0.10207 at 0.4000). It is also the first known mixer below 0.10704 with
worst pair under F52's 0.397. In the F62 atlas sense the core is novel: the m1 core cb47
also appears in several seed-22 winners below (275f2b2b/8d2dcb47 0.10569,
47032b2b/6d4dcb47, 641f2d2d/d6d1cb47).

**B. Replicate of F62 with new seeds (2.2 h).** `rule_cores.py --seed 22`
excluded all 41 atlas families below 0.11 (F62: 29). Stage 2 used `--seed 2`,
because F62 had reused the default stage-2 high-half draws, which also gave
F43's and F61's best starts. Everything else matched F62.

| pool | exact starts best / 10% / 50% | races | 1% | 10% | 50% | < 0.115 | < 0.10704 |
|---|---|---:|---:|---:|---:|---:|---:|
| seed 22, race seed 1 | 0.176 / 0.212 / 0.265 | 300 | 0.11308 | 0.12156 | 0.13555 | 6 | 1 |
| seed 22, race seed 2 | | 300 | 0.11054 | 0.12221 | 0.13641 | 9 | 1 |
| F62 (seed 21), race seed 1 | 0.143 / 0.173 / 0.205 | 300 | 0.10834 | 0.11458 | 0.13095 | 34 | 2 |
| F61 random cores, race seed 1 | | 305 | 0.11036 | 0.12089 | 0.13902 | 7 | 1 |

- **F62's advantage mostly does not replicate.** With fresh high halves and
  12 more families excluded, rule-built starts race to winners close to
  F61's random-core control. F62's 3× count below 0.115 is at least partly
  due to its stage-2 high-half draws and its smaller exclusion list, not the
  core rules alone. This run cannot separate the two causes.
- The starts are worse too (median 0.265 against 0.205), so most of the
  difference is already there before racing.

**C. Follow-up on 20 seed-22 winners (3.7 h, cut at 07:00 after 17).** 13 of
17 improved.
- **`[16 9f032ad3 15 b759b597 15]` (0.11247) → `[16 bf0332d3 15 b159b597 15]`
  = 0.09850600728469938** in one climb (GPU and CPU agree). A second cycle
  found nothing better, so it is a radius-3 optimum and best in each top
  byte.
  - It is the second best known 2-round 32-bit mixer, after the record
    (0.09602), and below F30 (0.09873).
  - It is in F30's family: m0 has F30's core 32d3, and m1's low 16 bits
    b597 differ from F30's 3597 in bit 15.
  - Its exact worst BIC cell is (2, 17) at 0.60294, the same as F30's to
    7 digits, with rms ×1000 10.8 against F30's 11.3.
  - So it replaces F30 on the frontier at equal |corr|.
- Others: `[16 cd074d35 15 cba8ca5d 15]` 0.10224 (from 0.11308; worst cell
  0.5007 at input bit 15), `[16 0fbcd2b3 15 42ca34d7 15]` 0.10400,
  `[16 2840d553 15 be51b537 15]` 0.10462.

**Exact BIC of the notable ends** (`mixlab exact --bic`):

| Mixer | Exact bias | worst cell | rms ×1000 |
|---|---:|---|---:|
| `[16 bf0332d3 15 b159b597 15]` | 0.09851 | (2, 17) 0.6029 | 10.8 |
| `[16 e63f2ab3 15 748a3657 15]` | 0.10183 | (2, 17) 0.6664 | 9.1 |
| `[16 9e3f2d4b 15 549635a7 15]` | 0.10201 | (2, 17) 0.6461 | 11.0 |
| `[16 f8832ab3 15 de35b4d7 15]` | 0.10213 | (2, 17) 0.6664 | 9.1 |
| `[16 cd074d35 15 cba8ca5d 15]` | 0.10224 | (2, 17) 0.5007 | 15.9 |
| `[16 1300d52d 15 3cadcb47 15]` | 0.10243 | (2, 17) −0.3346 | 8.6 |
| `[16 2840d553 15 be51b537 15]` | 0.10462 | (2, 17) −0.6666 | 8.8 |

**Takeaways.**
- Both records since F61 came from short races plus this follow-up. Tonight
  the follow-up again did most of the work: 33 of 47 polishes improved, by up
  to 0.0140 (seed-22's 9f03 → bf03). A race winner's bias says little about
  where it ends after polishing: 0.09851 came from the 6th best seed-22
  winner, and 0.10243 from the 10th best F62 winner.
- So, at the current budget, polishing more race winners is the best use of
  time, ahead of running more starts. Even the best rule-built starts barely
  beat random cores once their high-half draws are fresh.

- **Sub-0.10704 mixers: 1,087 new.** `collect_explored32.py` now lists
  110,402 exact specs (2,766 below 0.10704), up from 52,415 (1,679). Most
  are scored climb neighbours.
- **Limits.** One race per start per seed, and one follow-up per winner. The
  climb uses racing verdicts for the worse neighbours (F13 drop rate). The
  replicate changes two things at once (stage-2 seed and exclusion list).
  The 07:00 cut left 3 of the 20 seed-22 picks unpolished, the seed-23
  replicate was not run, and the d52d/cb47 core has not been tried at other
  shift templates. (All three are done in F66.)

### F66. `[16 d3fcccd3 15 d159b597 15]` = 0.09714 is the second best known (new core ccd3/b597, worst pair 0.6002); the seed-23 replicate matches seed 22; d52d/cb47 is a 16/15/15-only basin (exact bias and BIC over 2^32; races are one run per seed)

2026-12-03. The three items F65 left open. Queue `analysis/queue_20261203.sh`
(F65's overnight queue without the deadline, in lanes a/b/c), logs
`results/queue_2026_12_03_{a,b,c}.log`.

**A. Rest of the seed-22 follow-up (25 min).** The 4 picks F65's cut left (one
mid-cycle) all improved, none below 0.10704: best
`[16 3500ccd3 15 94d1b2b7 15]` 0.10874 (from 0.11780). Over all 20 seed-22
picks, 17 improved.

**B. Seed-23 replicate of F62** (`rule_cores.py --seed 23`, stage-2 seed 3,
otherwise as F65 B; 1.8 h), `results/rule_cores_2026_12_02b/`.

| pool | exact starts best / 10% / 50% | races | 1% | 10% | 50% | < 0.115 | < 0.10704 |
|---|---|---:|---:|---:|---:|---:|---:|
| seed 23, race seed 1 | 0.158 / 0.186 / 0.225 | 300 | 0.11169 | 0.12104 | 0.13485 | 14 | 1 |
| seed 23, race seed 2 | | 300 | 0.11199 | 0.12168 | 0.13622 | 10 | 0 |
| seed 22, race seed 1 (F65) | 0.176 / 0.212 / 0.265 | 300 | 0.11308 | 0.12156 | 0.13555 | 6 | 1 |
| seed 22, race seed 2 (F65) | | 300 | 0.11054 | 0.12221 | 0.13641 | 9 | 1 |
| F62 (seed 21), race seed 1 | 0.143 / 0.173 / 0.205 | 300 | 0.10834 | 0.11458 | 0.13095 | 34 | 2 |

- Seed 23 lands with seed 22 and F61's random-core control, not with F62.
  This supports F65's reading that F62's 3× count below 0.115 was mostly its
  stage-2 draws and smaller exclusion list.

**C. Follow-up on the 20 best seed-23 winners (4.9 h, alongside D).** 18 of 20
improved, and 5 ends are below 0.10704 (1 start was).
- **`[16 dfbccd4b 15 5159b597 15]` (0.11213, the 10th best winner) →
  `[16 d3fcccd3 15 d159b597 15]` = 0.09714037910919636** (GPU and CPU agree,
  `eval --exact --cpu`). The first climb reached `effcccd3` 0.10008 and the
  m0 top-byte sweep 0.09714. A second cycle found nothing better, so it is a
  radius-3 optimum and best in each top byte.
  - Second best known 2-round 32-bit mixer, after the record (0.09602), ahead
    of F65's bf03 (0.09851) and F30 (0.09873). Three of its top-byte
    neighbours also beat bf03: m1 top bytes 51, 71, 91 give 0.09771,
    0.09792, 0.09845.
  - The core ccd3/b597 is new. m1's core b597 is F65's bf03 core and the
    low byte d3 of m0 matches F30's 32d3, but bits 9-15 of m0 differ
    (ccd3 ^ 32d3 = fe00).
  - Exact BIC: worst cell 0 → (2, 17) at −0.6002, rms ×1000 10.8. That is
    below bf03's and F30's 0.6029 at lower bias, so it replaces bf03 on the
    README's frontier.
- Other ends: `[16 5870b553 15 3561b457 15]` 0.10538 (0.4166),
  `[16 f23f2ab3 15 6993b5cb 15]` 0.10568 (0.6665),
  `[16 95c0b553 15 50b64ba7 15]` 0.10606 (0.4166),
  `[16 d4fc3335 15 d62e32d7 15]` 0.10622 (0.4000). None is on the frontier:
  `9c013335` (0.10207 at 0.4000) beats all of them.
- A session crash killed one climb (pick `accb_d327_080c`) mid-step. The
  polish loop went on with an empty spec and marked the pick done; it was
  reset and rerun (0.11608 → 0.11272). The queue now stops a pick when a
  climb or sweep leaves no result.

**D. d52d/cb47 at other shift templates** (`analysis/core_templates.py`,
`results/core_templates_d52d_cb47/`).
- **Screen (10 min).** The 8 best known 16/15/15 family mixers plus 8 random
  high halves of the core, on all 412 clean templates (no forced pair,
  `mixlab forced`) with s0 12-20, s1 11-19, s2 10-16: 6,592 exact scores.
  Best per template: 16/15/15 0.10243, 17/15/15 0.12444, 15/15/15 0.17197,
  16/15/13 0.17409, 15/15/13 0.20543, then 0.236 or worse. Every s1 ≠ 15
  template starts at 0.237 or worse, as in F34.
- **Races.** Best 2 specs of the 12 best templates other than 16/15/15,
  `--fix-shifts`, seeds 1 and 2 (48 races).

  | template | best winner | exact bias | max \|corr\| |
  |---|---|---:|---:|
  | 17/15/15 | `[17 5b00d52d 15 3cadcb47 15]` | 0.12187 | 0.3346 |
  | 15/15/15 | `[15 1844ccad 15 4cadcb47 15]` | 0.13275 | 0.4010 |
  | 16/16/15 | `[16 4386552d 16 c5ade947 15]` | 0.14433 | 0.3327 |
  | 15/16/15 | `[15 e809cd2d 16 28adcb47 15]` | 0.15074 | 0.2966 |
  | 18/15/13 | `[18 6002d52d 15 74a5cb67 13]` | 0.15658 | 0.0483 |
  | 16/15/13 | `[16 7102d52d 15 6cadcb47 13]` | 0.15821 | 0.0637 |

  Off 17/15/15 most races left the core (d52d → ccad, d4ad, 552d; cb47 →
  cb67). None is on the frontier: the s2 = 13 ends lose to `efbf2ab3`
  (0.13414 at 0.0347), the others to `750732cb` (0.12931 at 0.1389).
- **Follow-up at 17/15/15 (2 h).** The 4 race winners polished with
  `FIX_SHIFTS=1` (a new switch in `gen_radius2_cands.py`: no shift moves, so
  the climb cannot walk back to s0 = 16). Each improved by 0.005-0.011:
  `[17 efc0d52b 15 8cadcb47 15]` 0.11171 (0.6654),
  `[17 5de0d52b 15 8cadcb47 15]` 0.11311 (0.6654),
  `[17 ea20cd2d 15 bcadcb47 15]` 0.11592 (0.3971),
  `[17 a7a0d52d 15 58adcb47 15]` 0.11764 (0.3346). The two best left d52d for
  d52b and doubled their worst pair. The one that kept d52d keeps the
  −0.3346 floor pair at 0.11764, above 16/15/15's 0.10243.
- So d52d/cb47 is a 16/15/15 basin. Its nearest template, 17/15/15, settles
  0.009-0.015 higher after racing and polishing.

**Takeaways.**
- The polish again did the work. 0.09714 came from the 10th best seed-23
  winner, as 0.09851 (F65) came from the 6th best seed-22 winner. Both new
  second-bests are b597 m1 cores with a …d3 m0 core.
- **Sub-0.10704 mixers: 379 new.** `collect_explored32.py` now lists 155,994
  exact specs (3,145 below 0.10704), up from 110,402 (2,766). This includes
  the 6,592 template-screen scores (11,284 new specs off 16/15/15).
- **Limits.** One race per start per seed, one follow-up per winner. The
  template screen moves one core and 16 high halves; a native core search at
  17/15/15 was not run. ccd3/b597 has had one polish only: no seed races
  from family members and no core atlas entry yet.

### F67. The empty middle of the 16/15/15 constant map is empty for a reason: cores with a folded low-16 value in [0x36b0, 0x4650] race no lower than 0.129 when pinned, and free races leave the band (exact bias over 2^32; one race per start)

2026-12-03. `viz/constellation32.html` showed almost no scored mixers where
either folded core (F12) lies in GAP = [0x36b0, 0x4650]: the central box and
the two "beams" through it. Before this run explored32 held 15 cores in the box
(best 0.187). A core near 0x4000 is 2^14 plus a small offset, so its low bits
are sparse, the same weakness as near 0x0000 and 0x8000 (folded) and the dips at 0x2000
and 0x6000. This run tests whether the band is bad or just unvisited.

**Method.** `analysis/region_cores.py` draws 33,000 unseen uniformly random
odd core pairs per region (gap: both cores in GAP; vbeam: m0 in GAP, m1 in
[0x1000, 0x7000] outside it; hbeam: the reverse), 2 random high halves each,
then F61's pipeline: screen1 at 2^22, stage 2 (top 300 x 8 draws), exact top
100, races seed 1 in two arms: free (F43) and the new **pin16**
(`--fix-low-bits 16`; basin_search.py), so the core cannot leave its region.
Screens ran on the GPU (`SCREEN_GPU=1` in native_cores.py uses `mixlab sample`,
which gives the same sampled ms as screen_list; the CPU was busy). Queue
`analysis/queue_regions_20261203.sh`, 1.6 h; results
`results/region_cores_2026_12_03/{gap,vbeam,hbeam}/`.

| Region | best exact, stage 2 | pin16 races: 1% / 10% / 50% | pin16 best | free best (core moved) |
|---|---:|---:|---:|---:|
| gap | 0.2108 | 0.1498 / 0.1642 / 0.2050 | 0.14638 | 0.10661 (96/100) |
| vbeam | 0.2182 | 0.1454 / 0.1561 / 0.1945 | 0.13839 | 0.10907 (100/100) |
| hbeam | 0.2070 | 0.1326 / 0.1507 / 0.1751 | 0.12920 | 0.10761 (97/100) |

For scale, F61's random-core control (16/15/15, free races, F65's table) had
1% / 10% / 50% at 0.110 / 0.121 / 0.139.

**Follow-up** (`analysis/queue_gap_polish_20261203.sh`, 1.4 h): F45 polish of
the 6 best free gap winners, and of the 4 best pin16 gap winners with the
core held (`FIX_SHIFTS=1 FIX_LOW=16`; FIX_LOW is a new switch in
gen_radius2_cands.py: only bits >= K flip). The free winners moved by at most
0.002 (best stays `[16 76032aad 15 ac5b316d 15]` = 0.10661, core 2aad/316d,
3 bits from a known core); no pin16 winner improved beyond 0.0004
(best `[16 9240ba53 15 c45945a5 15]` = 0.14604).

**Takeaways.**
- The band is poor, not just unexplored. With both cores in the box, the
  best mixer after racing and polish is 0.146. With one core in the band
  it is 0.129 (m1 in GAP) or 0.138 (m0 in GAP). The best 16/15/15 mixer touching the band is
  still the 0.10774 already on file. All good free winners had left the band.
- m0 is more sensitive than m1: the vbeam pinned quantiles sit above hbeam's,
  consistent with the map, where the m0 column gap is wider.
- **Sub-0.10704 mixers: 5 new** (all the 2aad/316d free winner and its
  top-byte variants). `collect_explored32.py`: 170,757 exact specs
  (3,150 below 0.10704), up from 155,994 (3,145).
- **Limits.** One race seed. The pin16 races only move high bits, so a core
  is judged by the best mixer racing finds for it, not exhaustively. The beams
  were sampled against m-values in [0x1000, 0x7000] only.

### F68. Cores far from everything sampled are worse than random, but never-raced screen leftovers far from the known good cores hold new basins: ccd3/b965 (folded 332d/469b) at 0.10246, 6 bits from any known good core (exact bias over 2^32)

2026-12-04/05, overnight. The question: are there good 16/15/15 cores in parts of
core space that no campaign has sampled? A core pair is the two sign-folded low-16
cores (F12); folded odd cores have 14 free bits, so pair space is 2^28.
Distances are Hamming distances over the folded pair, as in basin_search.py's
novelty; "known good" means the 217 pairs below 0.115 in explored32.csv.

**Two ways to be "far".**
- **Far from every sample** (`analysis/distant_cores.py`). An exact Hamming
  distance transform over all 2^28 pairs from the ~725k 16/15/15 pairs in any
  stage1/stage2/screen CSV or explored32.csv. Space is nearly covered: the
  maximum distance is 4, reached by 1.1M pairs (0.4%). Greedy max-min picks
  33,000 pairs mutually 4 apart, farthest from the exact-scored pairs first.
  Set **a** = any such pairs (73% have a folded core at the map edges, below
  0x1000 or above 0x7000); set **b** = both folded cores in [0x1000, 0x7000].
- **Far from the known good cores, but screened well**
  (`analysis/mine_far_screened.py`, no new screening). Every past 16/15/15 campaign
  screened tens of thousands of pairs at 2^22 and took only its top 300 to
  stage 2, then raced only its top 100. Set **c** = the 3,000 never-exact
  pairs with the best mean stage-1 ms at distance >= 6 from every known good
  core; **c2**, **c3** and **c4** = the next tiers (`--exclude` the earlier
  sets' stage-2 pairs; c4 was mined after the first collect, so against 251
  known good cores). Set **d** (`--stage2`) = the 1,000 best never-exact
  stage-2 pairs of all campaigns (8 draws each) at distance >= 5; **d2** = the
  next 1,000.

Each set then ran F67's pipeline: stage 2 (top 300 x 8 draws), exact top 100,
races seed 1 in arms free and pin16 (`analysis/queue_distant_20261204.sh`),
F45 polish of 6 free winners (>= 4 of them at distance >= 5) and the 3 best
pin16 winners with the core held (`analysis/queue_distant_polish_20261204.sh`).
Extra seeds 2-4 for c's 8 far starts (`queue_distant_seeds_20261205.sh`), 6
race seeds from each of the polished 0.10605, 0.10471 and 0.10246 mixers
(`queue_basin{3535,32d3,ccd3}_20261205.sh`). Results
`results/distant_cores_2026_12_04/{a,b,c,c2,c3,d,d2}/`, about 7 h.

| Set | best exact, stage 2 | free races 1% / 10% / 50% | free best | pin16 1% / 10% / 50% | pin16 best |
|---|---:|---:|---:|---:|---:|
| a (far from samples) | 0.3901 | 0.1186 / 0.1336 / 0.1533 | 0.11589 | 0.2215 / 0.2583 / 0.3572 | 0.21719 |
| b (same, interior) | 0.2695 | 0.1230 / 0.1313 / 0.1445 | 0.11680 | 0.1577 / 0.1836 / 0.2341 | 0.13905 |
| c (mined, dist >= 6) | 0.1923 | 0.1147 / 0.1222 / 0.1390 | 0.11193 | 0.1197 / 0.1299 / 0.1508 | 0.11199 |
| c2 | 0.1633 | 0.1119 / 0.1215 / 0.1371 | 0.11095 | 0.1211 / 0.1323 / 0.1539 | 0.11904 |
| c3 | 0.1774 | 0.1137 / 0.1178 / 0.1372 | 0.11080 | 0.1219 / 0.1360 / 0.1547 | 0.11937 |
| c4 | 0.1885 | 0.1129 / 0.1221 / 0.1384 | 0.10879 | 0.1277 / 0.1355 / 0.1547 | 0.12696 |
| d (mined stage 2, dist >= 5) | 0.1633 | 0.1124 / 0.1207 / 0.1347 | 0.11150 | 0.1120 / 0.1253 / 0.1468 | 0.10858 |
| d2 | 0.1762 | 0.1108 / 0.1162 / 0.1357 | 0.10804 | 0.1219 / 0.1325 / 0.1523 | 0.12105 |

For scale, F61's random-core control had free 1% / 10% / 50% at
0.110 / 0.121 / 0.139. The mined sets share many race starts: their stage 2 uses
the same high halves, and the best pairs recur across tiers.

**Polish endpoints below 0.10704** (all radius-3 local optima; every extra race
seed from them returned the start unchanged):

| Mixer | Exact bias | Max \|corr\| | Folded core | Nearest known good core (dist) | From |
|---|---:|---:|---|---|---|
| `[16 07fcccd3 15 4e58b965 15]` | 0.10246 | 0.4968 | 332d/469b | 332d/34b9 (6) | c2 free, start 0.2474 |
| `[16 21073335 15 6ba8ca5d 15]` | 0.10331 | 0.5111 | 3335/35a3 | 32b5/35a7 (3) | d2 free |
| `[16 d9fd32d3 15 ed164ba7 15]` | 0.10471 | 0.6029 | 32d3/4ba7 | 32d3/4597 (5) | d free |
| `[16 57c0d54b 15 66d94697 15]` | 0.10596 | 0.6664 | 2ab5/4697 | 2aad/4e97 (3) | d free |
| `[16 55033535 15 ecd14b47 15]` | 0.10605 | 0.4156 | 3535/4b47 | 2ab5/4b47 (6) | c free |

Other basins found: aaab/4b47 recurs (pin16 0.11199 at distance 7; free polish to
`[16 a93eaaab 15 ecae4b47 15]` = 0.11017); 3553/4697 polishes to 0.11007; the
core-held d pin16 winner 32d3/4b27 polishes to 0.10835 and stays there with the
core free.

**Takeaways.**
- **Far from every sample is a poor criterion.** After 725k screens the most
  isolated pairs are only 4 flips from a sample. They race worse than random
  cores (b: 1% 0.123 vs 0.110), and the edge-heavy set a is worse still
  (pin16 50% at 0.357). Isolation in Hamming space mostly picks unusual bit
  patterns, which are weak.
- **Screened leftovers far from the known good cores are worth racing.** Sets
  c-d2 race at or slightly better than random cores at 1%. Polish turns
  several free winners into new sub-0.10704 mixers, including
  **ccd3/b965 at 0.10246, a basin 6 bits from every known good core**, and
  3535/4b47 at 0.10605 (6 bits; it shares m1 core 4b47 with 2ab5/4b47). The
  other three are 3-5 bits from known cores: extensions of known basins.
  All m0 cores are in known families (ccd3 is F66's m0; 32d3 is F30's), so
  the new part is mostly the m1 core.
- No record: the best (0.10246, |corr| 0.497) is dominated on the
  bias/|corr| frontier by 0.10207 / 0.400 and 0.10243 / 0.3346.
- **Sub-0.10704 mixers: 134 new**, all in the five families above
  (endpoints plus top-byte and climb neighbours). `collect_explored32.py`:
  223,649 exact specs (3,284 below 0.10704), up from 170,757 (3,150);
  52,892 of the new specs are from this run.
- **Replication.** Seeds 2 and 3 on the 18 far starts of c2 and d
  (`queue_distant_seeds2_20261205.sh`) found no new basin, but d's start 42
  reached 32d3/4ba7 again (seed 3: 0.10654 directly; seed 2: 0.10872).
- **Limits.** One race seed per start except the far starts of c, c2 and d. The mining
  compares screen means across campaigns with different screen seeds. Polish
  covered 6 + 3 winners per set for c-d (d2: its 0.10804 free winner only).
  For b only the best free winner was polished (0.11680 to 0.11392), and a was
  not polished: that queue was stopped to make room for c.

### F69. Four more mined tiers (c5, c6, d3, d4) race like F68's: one new basin, 334b/3657 at 0.10679, only 2 new sub-0.10704 mixers (exact bias over 2^32)

2026-12-05/06. F68's lever (never-raced screen leftovers far from the known good
cores, `analysis/mine_far_screened.py`) run on its next tiers, 257 known good cores
at mining time: **c5** (3,000 best stage-1 pairs at distance >= 6, c-c4 excluded),
**c6** (the same, c-c5 excluded), **d3** (1,000 best never-exact stage-2 pairs at
distance >= 5, d and d2 excluded), **d4** (d-d3 excluded). Same pipeline as F68
(stage 2, exact top 100, seed-1 races in arms free and pin16, polish of 6 free and
3 pin16 winners), `analysis/queue_mined_20261205.sh`, about 6 h with two pauses.

| Set | free 1% / 10% / 50% | free best | pin16 1% / 10% / 50% | pin16 best |
|---|---:|---:|---:|---:|
| c5 | 0.1183 / 0.1239 / 0.1391 | 0.10954 | 0.1265 / 0.1403 / 0.1581 | 0.12518 |
| c6 | 0.1189 / 0.1271 / 0.1422 | 0.11743 | 0.1377 / 0.1463 / 0.1667 | 0.12945 |
| d3 | 0.1140 / 0.1217 / 0.1379 | 0.11323 | 0.1260 / 0.1423 / 0.1618 | 0.12097 |
| d4 | 0.1190 / 0.1239 / 0.1404 | 0.11713 | 0.1252 / 0.1403 / 0.1591 | 0.11783 |

No race finished below 0.10704. These are no better than F68's c-d2 (free 1%
0.108-0.115) and the tiers get worse with depth: the pool is not dry (649k far screened
pairs remain) but it is thinning.

**Polish endpoints below 0.10704:** `[16 113f334b 15 29ba3657 15]` = **0.10679**
(c6 free, race winner 0.11743; folded core 334b/3657, 4 bits from the nearest known
good core 32cb/34d7), reached via `[16 e33f334b ...]` 0.1077 and a top-byte step;
its neighbour `[16 113f334b 15 49ba3657 15]` = 0.10686. The next best polish endpoints
are 0.10802 (`[16 e00b2cd3 15 acd5cb37 15]`, c5, near 2cd3/cb37) and 0.10947 (d3).
Max |corr| was not measured.

**Takeaways.**
- No record, and not on the bias/|corr| frontier (0.10679 is far above the 0.09602
  record and 0.10246 of F68).
- **Sub-0.10704 mixers: 2 new.** `collect_explored32.py`: 265,431 exact specs
  (3,286 below 0.10704), up from 223,649 (3,284).
- Returns from this lever are small: about 1 new mixer-basin per 4 sets here, against
  5 basins in F68's first 8 sets.
- Limits: one race seed per start; no extra seeds from the new basin were run.

### F70. A negation escape from F61 sets a new record: `[16 c7032ab3 15 d1ca34d7 15]` = 0.09423718413467064; the reported `[16 30fcd54d 15 d1ca34d7 15]` = 0.09600395938603984 is the first sub-0.10704 mixer within 0.0004 of the 16/15/15 correlation floor (exact bias and BIC over 2^32; races are one run per seed)

2026-12-06. `analysis/queue_30fc_20261206.sh`, results in
`results/30fc_followup/` (with a README listing every file). Started from the
reported new best `[16 30fcd54d 15 d1ca34d7 15]` = 0.09600395938603984; the
CPU and GPU counters agree on that number and on the record below.

**Where it sits.** `30fcd54d = -(cf032ab3)`, `cf032ab3 = c7032ab3 ^
0x08000000`, and `d1ca34d7 = -(2e35cb29)`. F61's record is
`[16 c7032ab3 15 2e35cb29 15]`, so the reported mixer is the double negation
of F61's multipliers with bit 27 of m0 flipped. Its folded low-16-bit core
pair is `2ab3/34d7`, F61/F43's family. It is the first mixer below 0.10704
whose worst output-bit pair is essentially at the 0.33328 floor of F53:
max |corr| 0.3336 (cell 17 -> outputs 2,17), against 0.6266 for F61.

**The sign scan found a lower bias.** All four sign combinations of F61's
multipliers, exact over 2^32 and with exact BIC:

| spec | exact bias | max \|corr\| | worst cell |
|---|---:|---:|---|
| `[16 c7032ab3 15 d1ca34d7 15]` | **0.09423718413467064** | 0.6664 | 0 -> 2,17 |
| `[16 30fcd54d 15 d1ca34d7 15]` (reported) | 0.09600395938603984 | 0.3336 | 17 -> 2,17 |
| `[16 c7032ab3 15 2e35cb29 15]` (F61) | 0.09601662154314489 | 0.6266 | 13 -> 2,17 |
| `[16 30fcd54d 15 2e35cb29 15]` | 0.10079639616537520 | 0.6664 | |

Negating m1 alone improves the bias by 0.00178 and raises the worst pair to
0.6664; negating m0 as well (with bit 27 flipped) gives most of that back to
enter the low-correlation class. The bias record also has a lower BIC rms
than F61 (9.11 vs 17.78 x1000), so it is not just a bias trade.

**Local searches (all exact).**
- Radius 1 and radius 2 over all 62 multiplier bits, with and without +-1
  shift moves: nothing below either point. The closest neighbours of the bias
  record are `[16 c7032ab3 15 c34a34d7 15]` = 0.094408 and
  `[16 c7032ab3 15 51ca34d7 15]` = 0.094854; the reported hash's closest is
  the m1 bit-31 flip `[16 30fcd54d 15 51ca34d7 15]` = 0.096494.
- Exhaustive exact sweeps of each multiplier's top byte (256), byte 16-23
  (256) and high 12 bits (4,096): the centre is best in every sweep for both
  points. The next best m0 high-12 is 0.09648 (`ef032ab3`), m1 0.09441
  (`c34a34d7`), and byte 16-23 jumps to >= 0.1027 (m0) / 0.1078 (m1). That
  sharpness is why the point behaves like a needle.
- Eight race seeds from the bias record and three from each of six neighbours
  and sign variants (`--fix-shifts`, 96 neighbours, patience 6) all returned
  the centre unchanged. The `cf032ab3/d1ca34d7` start (0.10336) raced back to
  the record, so this is a basin, not one lucky point.
- The exhaustive exact high-16-bit sweeps of m1 and m0 (all 65,536 values
  each, one multiplier at a time) both return the centre as the unique
  minimum; the runner-ups are 0.094408 (`c34a34d7`, m1) and 0.09648
  (`ef032ab3`, m0).

**All 3,285 distinct sub-0.10704 mixers in the pool before this campaign were
sign-scanned**
(13,140 specs; 176 signed low-16 core pairs; exact bias, and one exact BIC per
core class because at 16/15/15 the worst cell is set by the low bits, F52).
No sign variant beats 0.09423718413467064. With max |corr| < 0.4 the order is
the reported hash (0.09600 / 0.3336), then `[16 00fccd2d 15 9159b597 15]` =
0.09836273029283647 at 0.3971 (core cd2d/b597), then
`[16 1ffccd2d 15 d21a3597 15]` = 0.10084001359676693 at 0.3971. The
`d54d/3657` and `d54d/b4d7` cores also reach 0.3336, at 0.10193 and 0.10230.
The reported hash therefore improves the best known low-correlation bias by
0.0024 (over F65's 0.10243 at 0.3346) and dominates every earlier point at
its correlation.

**Crossing the local multiplier pools.** The 60 m0 values that reach the
lowest bias with any partner in this campaign were crossed with the 60 best
m1 values: 3,600 exact specs, and 9,936 after adding all four sign
combinations. The record is the minimum of both lists. The next 14 are the
same m0 (`c7032ab3`) paired with high-16 neighbours of `d1ca34d7`; the best
with a different m0 is still the reported hash (`30fcd54d/d1ca34d7`,
0.09600). So no other pairing of the good local halves beats it.

**Sub-0.10704 mixers: 5,060 new.** After the campaign `collect_explored32.py`
lists 428,287 exact specs (8,346 below 0.10704), up from 265,431 (3,286).
Most of the new ones are sign variants of known mixers, the exhaustive
high-16-bit sweeps, and their crosses, not new basins.

**Limits.** Races are one run per seed (8 seeds for the record). The 13,140
sign variants cover signs only, not arbitrary bit changes, and the m0 x m1
cross uses the 60 best local values per side. The exhaustive high-16-bit
sweeps are one multiplier at a time; a joint sweep of both is 2^32 specs. The
new record's max |corr| (0.6664) is at the high end of the sub-0.10704
population, so it is a bias record, not a balanced one; the reported hash
remains the balanced record.

### F71. What makes the low 16 bits good: 2-adic complexity (dense signed digits, short runs), not Hamming weight, spectra or small multiples (solid controlled measurement: 600 random cores x 16 random high-half pairs, independently replicated; the top-core signature is exact)

2026-12-07. `analysis/core_quality.py`; results in `results/core_quality/`
(`specs.txt`, `exact.csv`, `cores.csv`, `features.txt`, README). All scores are
`mixlab exact --bits 32`; Python only builds specs and computes statistics.

**Question and method.** F10/F16 showed that the low 16 bits of both
multipliers carry most of a mixer's quality, but not what property of those
bits matters. Fix the low halves `(c0, c1)` and draw the high halves at
random: the measured bias then isolates the core. Every core is scored
against the *same* 16 high-half pairs (two independent sets of 8, seeds 99
and 100), and a core's quality is the median exact bias over them. The two
half-sets rank the 600 random cores with Spearman **0.972**, so the
measurement is stable. Groups: 600 uniform random odd core pairs (the
unselected sample used for every correlation and model), the 200 best folded
cores in `explored32.csv`, 300 explored cores with best bias >= 0.12, 27
F53 near-1/3 c0 values plus 40 matched random controls (both with
`c1 = 0x34d7`), and eight illustrative c0 values.

**Good cores are a tiny, tight bit-pattern class.** Median controlled bias
(median of per-core medians):

| group | n | median | frac < 1 | frac < 0.5 |
|---|---:|---:|---:|---:|
| top 200 explored cores | 200 | **0.288** | 1.00 | 0.99 |
| explored, best bias >= 0.12 | 300 | 0.362 | 0.96 | 0.87 |
| **uniform random** | 600 | **2.135** | 0.17 | 0.01 |
| F53 near-1/3 c0, c1 = 34d7 | 27 | 0.320 | 1.00 | 1.00 |
| random c0, same mod-8 class | 40 | 0.750 | 0.68 | 0.17 |
| eight special c0, c1 = 34d7 | 8 | 0.340 | 1.00 | 1.00 |

The 200 best explored cores are not merely selected by search: their bit
patterns are almost identical. For c0, 198 have longest run 2 and two have
run 1 or 3; 192 have signed NAF weight 8 (the maximum for a 16-bit word) and
8 have 7. For c1, all 200 have run <= 3 and 198 have NAF weight 7. Among the
600 random cores only 7% have both runs <= 3, 6% have both NAF weights >= 7,
and **17 (2.8%) have both**; those 17 have median 0.57 (88% below 1), against
2.14 for the whole random set. The best random core, `54eb/529d` (median
0.31), is 7 folded bits from the nearest top-200 core and `6a6d/49a5` (0.37) is
5 bits away, so this is the pattern, not the 2ab3/34d7 lineage.

**Which features predict.** Spearman with log controlled bias on the 600
random cores (negative = higher feature, lower bias):

| feature | rho | feature | rho |
|---|---:|---|---:|
| signed NAF(c0) | **-0.616** | NAF(c1) | **-0.501** |
| longest run(c0) | **+0.571** | longest run(c1) | **+0.510** |
| transitions(c0) | -0.572 | transitions(c1) | -0.468 |
| popcount(c0) | +0.008 | popcount(c1) | +0.001 |
| mod 8 (c0) | +0.045 | mod 8 (c1) | -0.009 |
| sparsest small multiple(c0) | +0.044 | (c1) | +0.017 |
| 2-adic distance to 1/3 (c0) | -0.183 | spectral(c0) | -0.024 |
| 2-adic distance to 1/5 (c0) | -0.166 | product NAF | +0.047 |

So it is not "more 1s" (popcount is flat) and not "a better LCG multiplier"
(the spectral figure is flat). It is the *signed-digit* structure and the
run structure. Binned medians make the shape clear: run0 = 2 gives 1.03
(n = 20), 3 gives 1.20 (143), 4 gives 1.73 (198), 5+ gives 3.93 (239);
snaf0 <= 5 gives 3.93 (247), 6 gives 1.63 (217), 7 gives 1.07 (118), 8 gives
0.92 (18). c1 has the same ordering, one bin weaker.

A four-feature linear model -- longest run and NAF weight of each multiplier
-- gives 10-fold CV **R2 0.769 and Spearman 0.856** on the random cores.
Adding the mod-8 classes changes this only to 0.773 / 0.860. Taken alone, c0 =
+-3 (3 or 5) has median 1.81 against 2.61 for +-1 (1 or 7; n = 301 vs 299).
*Correction (validation, 2026-12-07):* this is mostly NAF weight seen through
the mod-8 class, not a separate effect. A c0 = +-3 (mod 8) has nonzero signed
digits at positions 0 and 2, so its NAF weight is higher (mean snaf0 6.01 vs
5.45). Once run and NAF weight are accounted for, the +-3 class differs by only
-0.019 log10 in the 4-feature model's residual (Mann-Whitney p = 0.15), and
binned by snaf0 the class medians are close (snaf0 = 7: 1.07 vs 1.09; 8: 0.95
vs 0.92). The replication below gives -0.006 (p = 0.73). So this does *not*
confirm F56 as an independent mod-8 effect on random cores. Among cores that
pass the NAF/run filter there is a post hoc hint (+-3 0.52 vs +-1 0.66, n = 64
vs 36, p = 0.02) that needs its own test. For c1 the class does not help (2.06
for +-3 against 2.23 for +-1), so F56 was right that the `m1 +-1` pattern of
the records is inherited from the 2d97/3597 lineages, not a cause.

**The near-1/3 cores are not bad for bias.** The 27 distinct low-16 c0 values
of the F53 correlation-floor cores, paired with the good c1 `0x34d7`, have
median controlled bias 0.320, against 0.750 for random c0 in the same mod-8
class. Three illustrative values with `c1 = 0x34d7`: `aaab` 0.263, `5555`
0.272, `2ab3` 0.295 (all NAF 8), then `1aab` 0.340 and `16ab` 0.353 (NAF 7),
then `3333` 0.417 and `9999` 0.477. The correlation floor is set by m0 mod
2^18 and m1 mod 8 (F52/F53), i.e. by bits the low-16 core leaves free, so
bias quality and low correlation are not in conflict at the core level. This
is why F70's bias record and low-correlation record can share the folded
core `2ab3/34d7`. *Validation note:* the 0.75 control was not matched on NAF
weight or run, and near-1/3 values like `aaab` naturally have dense signed
digits and short runs. In the replication the near-1/3 cores still beat
controls matched on NAF weight >= 7, run <= 3 and the +-3 class: 0.307 vs
0.422, p = 2e-10. So they are not merely "not bad"; they are better than the
NAF/run signature alone predicts.

**Reading.** A 16-bit multiplier with sparse signed digits (low NAF weight)
or a long constant run makes multiplication a low-complexity map: changes in
one input bit stay local, and the two xorshifts cannot spread them over the
output, so some output bits are biased. A dense NAF pattern with no long runs
forces carries to spread each flip. The first multiplier matters slightly
more than the second (its partial correlations are larger by about 0.1), which
is consistent with it setting up the word before the second multiply.

**Practical corollary.** Sampling core seeds is cheap and can be much better
than uniform: the 3% of random cores with run <= 3 and NAF weight >= 7 in both
halves have median 0.57 (best 0.31), about 3.7 times better than uniform
(replicated: 100 filtered cores, median 0.59, but only 36% below 0.5), before
any high-half tuning. F62's rule-built cores already used the mod-8 and
near-1/3 rules; adding the NAF/run filter is the natural next screen.

**Scores and limits.** The campaign adds 18,720 exact specs (all collected;
`explored32.csv` is now 447,007 specs, still 8,346 below 0.10704). No new
record: the best new spec is `[16 404bd535 15 baa1ad97 15]` = 0.13595. The
quality is a median over 16 random high pairs, not the best achievable; the
features are measured on the 16-bit residue; the top group is
lineage-confounded (all near 2ab3/34d7), which is why the random sample
carries the statistical claims. The model leaves about a quarter of the
variance unexplained, presumably in core x high-half interactions and in
low-bit structure not captured by NAF weight and run length.

**Independent replication (validation, 2026-12-07).**
`analysis/core_quality_replicate.py`, results in
`results/core_quality/replication/` (`summary.txt`). It uses the same design
with new random cores (seed 31337) and a new set of 16 high-half pairs (seeds
501/502), sharing nothing with the run above. The 9,056 exact specs cover 400
random cores, 100 random cores that pass the filter, 40 matched near-1/3
controls, and the 27 near-1/3 c0 values.
- Split-half Spearman is 0.960.
- Feature correlations repeat: snaf0 -0.57, run0 +0.57, trans0 -0.53,
  snaf1 -0.53, run1 +0.52. Popcount, spectral, small-multiple and product/xor
  features stay at |rho| < 0.1.
- **F71's 4-feature model, fitted on the 600 cores above and not refitted,
  gives R2 0.770 and Spearman 0.857 on the new cores.**
- Random cores have median 2.08; filtered cores 0.59.
- The mod-8 and near-1/3 corrections above come from this run.
- Collinearity caveat: snaf, longest run and transitions are strongly
  correlated (|rho| about 0.75 on random cores). Read them as one trait,
  2-adic/bit-pattern complexity, measured three ways, not as independent
  causes. The mechanism in "Reading" is a plausible explanation that has not
  been tested.
- No new record: the best spec is `[16 dc76aaab 15 b5de34d7 15]` = 0.16527,
  and none is below 0.10704. `explored32.csv` is now 456,063 specs.

### F72. A constructive core generator from F71's rules: c0 = sum(+-4^i), c1 = 7 signed digits topped at 2^14, about 6x better than uniform random cores (solid controlled measurement: 520 cores x 16 high pairs, same highs as the F71 replication)

2026-12-07. `analysis/core_gen.py` (generator), `analysis/core_gen_test.py`
(test); results in `results/core_gen/`. All scores are `mixlab exact --bits 32`.

**Working backwards.** F71's thresholds (NAF weight >= 7, run <= 3) describe a
class of about 3% of random words. The top-200 explored cores are more tightly
defined than that, once each core is written as its truncated 2-adic NAF:
`c = sum s_k 2^p_k mod 2^16` with signs `s_k = +-1` and non-adjacent
positions `p_k`.
- All 192 top c0 values with NAF weight 8 have the single shape `even8`,
  digits at 0, 2, ..., 14: **c0 = sum_{i<8} s_i 4^i**. That is only 256 words
  (128 up to negation), and the longest run is automatically <= 2. The
  near-1/3 values `5555`/`aaab` are its all-same-sign members.
- 193 of 200 top c1 values have 7 digits with gaps of 2 or 3 and the top
  digit at 2^14 (shape `w7:14`, so two gaps of 3; 1,920 words).

The generator builds cores directly from shape and signs, so it needs no
rejection sampling. `CoreGen(seed).pairs(n)` returns n distinct (folded)
pairs, by default `even8 x w7:14` (245,760 pairs, 122,880 up to negation).
`CoreGen.specs(pairs, highs)` turns them into `[16 m0 15 m1 15]` specs.

**Test.** I scored each shape against the same 16 high-half pairs as the F71
replication (seeds 501/502), so its groups are direct comparisons. c0 shapes
are paired with c1 = 34d7; c1 shapes with c0 = 2ab3.

| group | n | median | frac < 0.4 |
|---|---:|---:|---:|
| c0 `even8` | 60 | **0.289** | 1.00 |
| c0 `w7:14` | 40 | 0.390 | 0.60 |
| c0 `w7:13` | 40 | 0.404 | 0.47 |
| c0 `w8x` (other weight-8 shapes) | 40 | 0.427 | 0.40 |
| c0 `w7:15` | 40 | 0.604 | 0.00 |
| c1 `w7:14` | 40 | **0.290** | 0.82 |
| c1 `w8x` | 40 | 0.364 | 0.60 |
| c1 `w7:13` | 40 | 0.365 | 0.55 |
| c1 `w7:15` | 40 | 0.393 | 0.57 |
| c1 `even8` | 40 | 0.410 | 0.45 |
| **generated pairs `even8 x w7:14`** | 100 | **0.331** | 0.81 |
| F71 filter (replication `filt`) | 100 | 0.587 | |
| uniform random (replication `rand`) | 400 | 2.078 | |

- Each preferred shape beats every alternative for its own multiplier. For
  c0, `even8` vs each other shape has Mann-Whitney p < 1e-15. For c1, `w7:14`
  vs the others has p from 0.006 (`w7:13`) to 2e-7 (`even8`).
- The two multipliers want *different* shapes. c0 is best fully dense, at
  NAF weight 8. That shape is the worst for c1, which is best at weight 7
  with the top digit at 2^14. This is why F71's c1 snaf = 8 bin was not
  better than 7.
- NAF weight alone is not the rule. Shape matters within a weight: c0
  `w8x` has weight 8 but is much worse than `even8`. A digit at 2^15 is bad
  for both multipliers (c0 `w7:15` 0.60).
- Generated pairs are 6.3x better than uniform random cores and 1.8x better
  than F71's filter (p = 3e-23).
- Within `even8`, fewer sign changes between the eight digits help a little
  (Spearman +0.36; 1 change 0.273, 5 changes 0.296), in line with the
  near-1/3 result. This is not built into the generator.

Best generated pairs: `4d4d/469b` 0.236, `cb2b/5195` 0.256, `b355/351d` 0.256,
`d32b/4d63` 0.260. Many of them are far from the 2ab3/34d7 lineage, which
makes them seeds for new basins.

**Scores and limits.** 8,320 exact specs, none below 0.10704 (best
`[16 a0f42ab3 15 5a89cda5 15]` = 0.14098). Quality is a median over random
high halves, so it says how good a core is to start from, not what tuning can
reach. One fixed partner core per shape test, so shape effects could interact
with 2ab3/34d7, but the joint `gen` group confirms the combination. `explored32.csv`
is now 464,335 specs. Shifts
16/15/15 only.

### F73. Racing F72's generated cores: one new basin, 4ccb/4b97 at 0.10371, and 31 new sub-0.10704 mixers; race quality equals F68's mined sets, and race winners stay inside the generator's shapes (exact bias over 2^32; one race seed per start)

2026-12-07/08. `analysis/generated_core_set.py` (start sets),
`analysis/queue_generated_20261207.sh` (queue); results in
`results/generated_cores_2026_12_07/{g6,g4}/` and
`results/queue_generated_2026_12_07.log`. About 2.7 h in total.

**Coverage first.** The F72 generator (c0 `even8` x c1 `w7:14`) has 122,880
folded pairs. 248 of the 269 known good 16/15/15 core pairs (below 0.115 in
`explored32.csv`) are among them, so its two shapes cover 92% of known good
core space. Distance to the nearest known good core over all generator pairs:

| distance | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8+ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| pairs | 248 | 953 | 4,587 | 10,723 | 23,343 | 30,760 | 30,398 | 16,364 | 5,504 |

**Sets.**
- **g6**: 3,000 generated pairs at distance >= 6, never exactly scored. This
  matches F68's mined set c.
- **g4**: 3,000 at distance 4-5.

Each ran F68's pipeline. Screen1 at 2^22 with 2 high halves; stage 2 on the
top 300 with 8 draws; exact on the top 100; races with seed 1 in arms free
and pin16; F45 polish of 6 free winners (>= 4 of them at distance >= 5) and
the 3 best pin16 winners with the core held.

| Set | best / median exact start | free 1% / 10% / 50% | free best | pin16 1% / 10% / 50% | pin16 best |
|---|---:|---:|---:|---:|---:|
| g6 (generated, dist >= 6) | 0.1687 / 0.236 | 0.1154 / 0.1225 / 0.1385 | 0.10759 | 0.1220 / 0.1314 / 0.1474 | 0.12063 |
| g4 (generated, dist 4-5) | 0.1740 / 0.228 | 0.1113 / 0.1174 / 0.1329 | 0.11011 | 0.1113 / 0.1250 / 0.1364 | 0.11081 |
| F68 c (mined, dist >= 6) | 0.1923 / 0.255 | 0.1147 / 0.1222 / 0.1390 | 0.11193 | 0.1197 / 0.1299 / 0.1508 | 0.11199 |
| F68 d (mined stage 2, dist >= 5) | 0.1633 / 0.242 | 0.1124 / 0.1207 / 0.1347 | 0.11150 | 0.1120 / 0.1253 / 0.1468 | 0.10858 |
| F69 c5 / c6 | 0.194 / 0.274, 0.195 / 0.280 | 0.118-0.119 / 0.124-0.127 / 0.139-0.142 | 0.10954 | | |

- **Starts are better and cost no mining.** Generated starts have better
  median exact bias than the mined sets (0.228-0.236 vs 0.242-0.280). They
  need no stock of past screens, so the source does not thin with depth as
  F69's tiers did.
- **Races end in the same place.** Free-race quantiles are at the level of
  F68's c and d. g4 is the best seed-1 set so far at 1% and 50% (0.1113 /
  0.1329), but the gaps are within run-to-run variation. A better core start
  does not turn into a better race endpoint: the race's own core moves do
  most of the work (71-72% of free races moved the core).
- **The shapes are attractors.** 93 of 100 g6 free winners, and 88 of 100
  g4, still have c0 in `even8` and c1 in `w7:14` (up to negation) after the
  race moved their core. The races rarely find better cores outside the
  generator's shapes, which independently supports F72.

**New basin.** One g6 free race went from `[16 215d5335 15 47064b95 15]`
(0.2763, distance 7) to `[16 6ff4b335 15 8d164b97 15]` = 0.10759. Polish
(radius-3 climb) took it to:

- **`[16 7ff4b335 15 cd164b97 15]` = 0.10370579731476935.** Max |corr| not
  measured. Folded core 4ccb/4b97, both in the generator's shapes (c0
  `even8`, c1 `w7:14` with digits 0,3,5,7,10,12,14). Its nearest known good
  core is 4ccb/4ba7, at 2 bits, whose best was 0.10883. So this is a much
  deeper basin next to a weak known one rather than a new region. Of the
  basins reached from far starts (F68/F69), only 0.10246 and 0.10331 are
  deeper.
- Its top-byte and climb neighbours give 30 more mixers below 0.10704, from
  0.10373 (`[16 7ff4b335 15 8d164b97 15]`) up.

Other polish endpoints, all above 0.10704:
- g4 free: 2ab3/4b47 to 0.10774; d2d3/cb37 to 0.10759 (`[16 2d0bd2d3 15
  acd5cb37 15]`, which F69 had at 0.10802).
- g4 pin16: 332d/4b27 to 0.10860.
- g6: 5553/5263 0.11535 and 2d35/4a35 0.11160. These are at distance 5 and
  are the most distant endpoints.

**Takeaways.**
- No record. **Sub-0.10704 mixers: 31 new**, all in the 4ccb/4b97 family.
  `collect_explored32.py`: 489,006 exact specs (8,377 below 0.10704), up from
  464,335 (8,346).
- The generator replaces mining as a source of race starts: better starts,
  equal races, and no thinning. It does not by itself push races deeper.
  The next lever is in the race (more seeds per good generated start) or in
  core-held tuning of the best generated cores (F72's `4d4d/469b` 0.236 etc.),
  not more starts.
- Limits: one race seed per start; 6 + 3 polishes per set; no extra seeds
  from the new basin (run in F74).

### F74. Extra race seeds on F73's best generated starts: no record and the 4ccb/4b97 endpoint holds, but two more sub-0.105 cores (332d/4ba7 0.10467, 3335/4b97 0.10482) and 48 new sub-0.10704 mixers; the m1 word `?d164b?7` recurs across four m0 cores (exact bias over 2^32; races are one run per seed)

2026-12-08. `analysis/queue_generated_seeds_20261208.sh`; results in
`results/generated_cores_2026_12_07/{g6,g4}/` (races named `<arm>_s<seed>_r<k>`,
`g6/basin_4ccb/`, polish in `*/followup_seeds/`) and
`results/queue_generated_seeds_2026_12_08.log`. About 1 h, sharing the CPU
with an unrelated job.

**Method.**
- Six free race seeds from F73's polished endpoint `[16 7ff4b335 15 cd164b97 15]`.
- Seeds 2-7 (arms free and pin16) from g6 start 85, the start whose seed-1 free
  race found 4ccb/4b97.
- Seeds 2-4 (both arms) for every start whose seed-1 winner was below 0.122 at
  distance >= 4 from the known good cores: 8 g6 starts and 15 g4 starts.
- F45 polish (climb radius 3 + top-byte sweeps) of the best seed >= 2 winners
  not polished in F73: 5 in g6, 6 in g4.

**Results.**
- The endpoint is a race optimum: all six seeds return 0.10371 unchanged.
- Extra seeds beat seed 1 on 26 of 48 (start, arm) cases, but mostly by small
  amounts; the median seed >= 2 winner is worse than seed 1.
- Start 85 again leaves its 5335/4b95 core for the 4b97 family, but seeds 2, 3
  and 6 land on m0 core `3335` instead of `b335` (raw low 16 bits differ only in
  bit 15; folded they are 3335 and 4ccb). Polish gives
  `[16 dff43335 15 ad164b97 15]` = **0.10482** (seed 3), 0.10587 (seed 2) and
  0.10646 (seed 6). Folded core 3335/4b97 is 4 bits from the nearest known
  good core (3335/2d97).
- g4 start 61 seed 2 (0.10961) polishes to `[16 103f332d 15 4d164ba7 15]` =
  **0.10467**, core 332d/4ba7, 5 bits from the nearest known good core
  (332d/4d47). Its seed-1 races reached only 0.11208 (free) and 0.10808 after
  core-held polish of the pin16 winner (332d/4b27, F73).
- Other polishes: 3553/459b 0.11086, 32b3/4b47 0.10944, rest 0.114-0.118.
- **A shared m1 word.** The four best non-record cores found since F68 share m1
  `?d164b97` or `?d164ba7`: `cd164b97` (4ccb, F73), `ad164b97` (3335),
  `4d164ba7` (332d) and F68's `ed164ba7` (32d3, 0.10471). In `explored32.csv`
  87 sub-0.10704 16/15/15 mixers have m1 bits 12-27 = `d164` with low 16 bits
  4b97 or 4ba7, under four different m0 cores. The m1 word, not just its core,
  carries across m0 cores here.

**Takeaways.**
- No record. **Sub-0.10704 mixers: 48 new** (25 in 3335/4b97, 23 in 332d/4ba7).
  `collect_explored32.py`: 498,953 exact specs (8,425 below 0.10704), up from
  489,006 (8,377).
- Extra seeds on good generated starts pay roughly like F68's (one or two new
  sub-0.105 cores per ~50 seed races). Polishing a seed winner matters more
  than which seed won: both new cores came from seed winners at 0.1096 and
  0.1048 that polish took 0.005 lower.
- Next: transplant m1 `?d164b97`/`?d164ba7` onto other good m0 cores (the
  record's c7032ab3, F66's d3fcccd3) and score them exactly.
- Limits: three extra seeds per start (six for start 85); one polish per
  picked winner; max |corr| not measured.

### F75. The m1 word `?d164b97`/`?d164ba7` does not carry to other good m0 words: it beats control m1 words for 5 of 41 m0s and never beats an m0's own best; only d3fcccd3 (core 332d) takes it, at 0.10529 (exact bias over 2^32)

2026-12-08. `analysis/m1_word_transplant.py`; results in
`results/m1_word_transplant/` (sets.csv, specs.txt, exact.csv, summary.txt).
Under 2 min.

**Method.** The m0 set is the best m0 word of each of the 40 best folded m0
cores among 16/15/15 mixers in `explored32.csv`, plus the record's c7032ab3
and 30fcd54d (41 words; 2ab3 has two). Each m0 is crossed with:
- 32 test words `X d164 b97` and `X d164 ba7`, for every top nibble X;
- 8 control words: the best m1 word of each of the 8 best folded m1 cores
  outside the family (d1ca34d7, d159b597, 549635a7, 6ba8ca5d, ...).
That gives 1,640 specs, all scored exactly.

**Results.**
- The family's best m1 beats the best control for only 5 of 41 m0 words
  (4ccb, its source, then 4aad, 2b2b, 334b and 5553 at 0.117-0.132, where
  no control is good either). Apart from 4ccb it never beats the m0's own best known pair.
  Median over all crosses: family 0.1384, control 0.1315.
- It fails on the best words of its own source cores. The best known words of
  cores 3335 (7af8cccb) and 32d3 (00fccd2d) reach only 0.1271 and 0.1218 with
  the family, while F74's dff43335 and F68's d9fd32d3 reach 0.1048 and 0.1047.
  So the family pairs with particular m0 words, not with m0 cores.
- The one carry-over: d3fcccd3 (F66's m0, core 332d, own best 0.09714) gives
  8 sub-0.10704 mixers with `?d164ba7`, best `[16 d3fcccd3 15 2d164ba7 15]` =
  0.10529. Its family median (0.1103) is the lowest of all 41 m0 words. It
  shares folded core 332d with F74's 103f332d, so for that core the family
  does transfer between words.
- **Sub-0.10704 mixers: 9 new** (the 8 above plus a control cross
  `[16 54f8b2cb 15 6ba8ca5d 15]` = 0.10261). `collect_explored32.py`: 500,546
  exact specs (8,434 below 0.10704), up from 498,953 (8,425).

**Takeaway.** The `d164` recurrence in F74 is a pairing between that m1 word and
a few m0 words (4ccb, 3335 via dff43335, 332d, 32d3 via d9fd32d3), not a
general-purpose good m1. Transplanting good m1 words is not a shortcut to new
records; the record's d1ca34d7 is likewise good only with its own m0 words.
- Limits: one m0 word per core; no polish of the d3fcccd3 crosses (they are
  0.008 above that m0's own 0.09714, so a climb would most likely return to it).

### F76. Scoring every pair of F72's core class exactly: the low 16 bits have no ranking left to give; inside the class a core's quality depends mostly on the high half it is paired with, and class rank does not predict how deep a core races (solid: all 122,880 folded pairs x 4 fixed high pairs, 491,520 exact specs)

2026-12-08/09. `analysis/core_class_exhaust.py` (build, run, collect),
`analysis/core_class_analysis.py`; results in `results/core_class_exhaust/`
(`analysis.txt`, `pairs.csv.zst`, raw chunks in `chunks.tar.zst`). About 6 h.

**Why.** F72-F75 chose cores from the class by random sampling. This replaces
that with a complete ranking: every folded pair of c0 `even8` x c1 `w7:14`
(128 x 960 = 122,880), each scored exactly under the same 4 high-half pairs
(the first 4 of F72's 16, so scores compare with F71/F72). Core quality is the
median over the 4.

**Results.**
- Median quality ranges from 0.179 to about 0.45 (1% 0.221, 50% 0.312, 90%
  0.454). The best single spec is 0.12969; none is below 0.10704.
- **The ranking is mostly the high half, not the core.** Ranks under two
  different high pairs agree weakly (Spearman 0.07-0.35). Even a c1 averaged
  over all 128 c0 values ranks differently under different high pairs
  (0.05-0.41 between pairs); for c0 it is 0.07-0.59. So which c1 looks good
  depends mostly on the high 16 bits it carries. This matches F75's finding
  that full words, not cores, pair well.
- **Inside the class c0 barely matters.** In a two-way decomposition of
  log(median), c1 main effects explain 0.918, c0 main effects 0.014, and the
  c0 x c1 interaction plus noise 0.068. Every `even8` c0 is about as good as
  every other. F72's c0 sign-change effect is only 0.03 in log units here.
  c1's gap pattern matters somewhat: 3-gaps in the middle (232223, 232232)
  beat 3-gaps at the ends (222233, 332222) by about 0.3 in log units.
- **Agreement with F72.** For the 193 pairs F72 scored with 16 high pairs,
  Spearman between the two medians is +0.59.
- **The class rank finds good cores but does not say how good.** 278 of the
  299 known good core pairs (below 0.115 in `explored32.csv`) are in the class.
  26 of them are in its top 1% (2.8 expected) and 112 in its top 10% (28
  expected). Their median class rank is the top 13.7%. But among them, class
  rank and best known bias are uncorrelated (Spearman +0.04).
- **Class rank predicts races no better than the start's own score.** Over the
  275 F73/F74 races per arm: free-race winner vs class quality, Spearman
  +0.26; vs the start's single exact score, +0.25. With the core held (pin16),
  class quality gives +0.35, but the start's own score (core *with* its high
  halves) gives +0.51.
- Top pairs by median: 2ab3/49a5 0.179, 2acb/49a5 0.185, 3335/4e5b 0.186,
  2ab5/49a5, 5553/49a5. All are 2-6 bits from known good cores; the best c1
  values (4963, 49a5, 4d63, 4e5b) are in the 49xx-4exx band where most known
  good c1 cores sit.

**Takeaways.**
- **The low-16 formula is used up.** F71/F72's rules define the right class;
  inside it the low 16 bits carry little further signal. c0 is a free choice
  among the 128 `even8` words, and c1 is ranked mainly through its pairing
  with its high half. No deterministic rule over the low 16 bits will pick a
  record core, because most of the remaining variation is not in the low 16
  bits.
- **The next formula has to cover the high half of m1.** What remains is the
  32-bit m1 word (and its fit with m0, F75). A first deterministic step: fix
  one good c0/c1 and score every one of the 65,536 high halves of m1 exactly
  (about 50 min), then look for structure the way F71 did for cores.
- Limits: 4 high pairs per core (F71 used 16), so single-pair noise is large.
  The class is F72's `even8 x w7:14` only; 21 known good cores lie outside it.
  Shifts 16/15/15 only.

### F77. All 65,536 high halves of m1, scored exactly: the record's d1ca and the 4ccb basin's cd16 are the global optima for their m0 and core; bits 16-23 of m1 carry most of the variance and bits 29-31 almost none, so the top-byte polish sweeps the least useful byte (solid: 3 x 65,536 exact specs)

2026-12-09. `analysis/m1_high_scan.py`; results in `results/m1_high_scan/{rec,b4ccb,top}/`
(`analysis.txt`, `good.csv` = every spec below 0.115, `scan.csv.zst`, raw
chunks in `chunks.tar.zst`). About 2.5 h.

**Method.** Three anchors. Each fixes m0 and the low 16 bits of m1, then scores
`[16 m0 15 (h:c1) 15]` exactly for every h from 0000 to ffff:
- `rec`: m0 c7032ab3, c1 34d7 (the record, h = d1ca);
- `b4ccb`: m0 7ff4b335, c1 4b97 (F73's 0.10371, h = cd16);
- `top`: m0 c7032ab3, c1 49a5 (F76's best-ranked pair 2ab3/49a5).

| anchor | min | 0.1% | 1% | 10% | 50% | below 0.10704 |
|---|---:|---:|---:|---:|---:|---:|
| rec | **0.09424** (d1ca) | 0.0985 | 0.1070 | 0.1335 | 0.2074 | 661 |
| b4ccb | **0.10371** (cd16) | 0.1109 | 0.1232 | 0.1530 | 0.2551 | 13 |
| top | 0.12867 (31d9) | 0.1332 | 0.1404 | 0.1570 | 0.2212 | 0 |

**Results.**
- **The races already found the exact optimum of m1's high half.** For the
  record's m0 and c1, d1ca is the best of all 65,536 high halves. For the
  4ccb basin, cd16 is. Every point a race or polish could reach by moving
  m1's high half alone has been checked; nothing is better.
- **F76's best-ranked core is a dead end with this m0.** 2ab3/49a5 has the best
  median in the class (0.179), but even its best high half reaches only
  0.12867, versus 0.09424 for the record's 34d7. A good median over random
  high halves does not mean a good best case. (Its m0 high half c703 was tuned
  for 34d7, so a joint search might do better; this scan cannot tell.)
- **Which high bits matter.** Mean |change in log bias| when one bit of h
  flips falls steadily from the low end: 0.4-0.6 for m1 bits 16-24, 0.2-0.35
  for bits 25-28, 0.04-0.12 for bits 29-31. In a two-way split of log bias,
  bits 16-23 (byte 2) carry 0.58-0.69 of the variance, the top byte (bits
  24-31) 0.05-0.07, and their interaction 0.26-0.36.
  - This is why winners come in families that vary only the top nibble
    (d1ca/51ca/41ca/61ca/91ca; cd16/8d16/0d16/4d16).
  - `topbyte_sweep.py`, the second half of every F45 polish, sweeps m1 bits
    24-31: the byte with the least effect. Climbs move single bits anywhere,
    which is why polish still works, but the sweep adds little for m1.
- **The core rule holds weakly for the high half.** Signed NAF weight of h
  correlates with lower bias (Spearman -0.27 to -0.32) and its longest run
  with higher bias (+0.29 to +0.30), the same direction as F71's core rule.
  Popcount does not (-0.05 to -0.07). At |rho| about 0.3 it is a tendency,
  not a ranking.
- **Sub-0.10704 mixers: 5 new** (all 4b97). The record scan's 661 were
  already in `explored32.csv` from F70's campaign. `collect_explored32.py`:
  500,693 exact specs (8,439 below 0.10704), up from 500,546 (8,434).

**Takeaways.**
- For a fixed m0, m1's high half is a solved 16-bit problem (50 min per anchor,
  exact). For the record and the 4ccb basin it confirms the race results.
  Further gains must come from m0's high half or from moving both at once.
- A full high-half scan can replace `topbyte_sweep` in polish. Alternating
  exact scans of m1's high half and m0's high half is an exact coordinate
  descent over the 32 high bits.
- Limits: three anchors; m0 fixed in each.

### F78. All 65,536 high halves of m0, scored exactly: the record's c703 and the 4ccb basin's 7ff4 are the global optima for their m1, so both mixers are exact coordinate-wise optima over all 32 high bits; for m0 the high-bit rule flips sign (fewer NAF digits and longer runs are better) (solid: 2 x 65,536 exact specs)

2026-12-09. `analysis/m1_high_scan.py run0`; results in `results/m1_high_scan/{rec_m0,b4ccb_m0}/`
(`analysis.txt`, `good.csv` = every spec below 0.115, `scan.csv.zst`, raw
chunks in `chunks.tar.zst`). About 1 h 40 min.

**Method.** F77's scan with the roles swapped. Each anchor fixes m1 and the low
16 bits of m0, then scores `[16 (h:c0) 15 m1 15]` exactly for every h from
0000 to ffff:
- `rec_m0`: m1 d1ca34d7, c0 2ab3 (the record, h = c703);
- `b4ccb_m0`: m1 cd164b97, c0 b335 (F73's 0.10371, h = 7ff4).

| anchor | min | 0.1% | 1% | 10% | 50% | below 0.10704 |
|---|---:|---:|---:|---:|---:|---:|
| rec_m0 | **0.09424** (c703) | 0.1043 | 0.1127 | 0.1262 | 0.1470 | 155 |
| b4ccb_m0 | **0.10371** (7ff4) | 0.1106 | 0.1172 | 0.1270 | 0.1429 | 6 |

**Results.**
- **m0's high half is already optimal too.** For the record's m1 and c0, c703
  is the best of all 65,536 m0 high halves (next: ef03 0.09648, b703 0.09817).
  For the 4ccb basin, 7ff4 is (next: 8ff4 0.10519, 0ff4 0.10544). With F77 this
  makes both mixers fixed points of exact coordinate descent over the high
  halves: no move of m0's or m1's 16 high bits alone improves either. The
  alternating scan F77 proposed stops after one round.
- **Winners again share byte 2 and vary the top nibble.** The record's 13 best
  m0 high halves all end in 03 (c703, ef03, b703, 4703, 3703, d903, ...), and
  the basin's best are ?ff4. Byte 2 (m0 bits 16-23) carries 0.47-0.58 of
  log-bias variance, the top byte 0.10, and the interaction 0.32-0.43: more
  interaction than for m1 (F77: 0.26-0.36). Single-bit effects are flatter
  than for m1 (0.08-0.15 for bits 16-26 vs 0.4-0.6), and bits 30-31 again
  barely matter (0.01-0.03).
- **The NAF rule is reversed for m0's high half.** Signed NAF weight of h
  correlates with *higher* bias (Spearman +0.25 to +0.37) and its longest run
  with *lower* bias (-0.22 to -0.38), the opposite of m1 (F77: -0.27 to
  -0.32 and +0.29 to +0.30). Popcount does not matter (+-0.03). So the first
  multiply prefers a sparse high half and the second a dense one. F71's core
  rule and the generators apply one direction to both words; they should not.
- **The score distribution is narrower for m0.** Medians are 0.143-0.147
  versus 0.207-0.255 for m1's high half: a random m0 high half costs less
  than a random m1 high half, but the best one gains less too.
- **Sub-0.10704 mixers: 1 new** (`[16 4a0bb335 15 cd164b97 15]` = 0.10699). The
  record scan's 155 were already in `explored32.csv`. `collect_explored32.py`:
  500,983 exact specs (8,440 below 0.10704), up from 500,693 (8,439).

**Takeaways.**
- Over the high bits, single-word moves are exhausted for both anchors. Any
  further gain needs joint moves (both high halves at once, or high and low
  bits together) or a different core.
- Generators and polish rules for high halves should treat m0 and m1
  separately: sparse NAF and long runs for m0, dense NAF and short runs for m1.
- Limits: two anchors; one round of descent; a joint 32-bit high-half scan
  (2^32 specs) is out of reach at this speed (~6 years at 45 ms/spec).

### F79. A split high-half rule for the generator: m1's high half dense (NAF weight 6-8, runs <= 3), m0's sparse (weight 3-5, runs 6-12); on 32 held-out cores it lowers median bias by about 15% versus random high halves, mostly through the m1 half of the rule (solid for the median, weak for the best case: 6,144 exact specs)

2026-12-09. `analysis/core_gen.py` (`HIGH_RULES`, `high_words`, `CoreGen.high_pair`);
test `analysis/high_rule_test.py`, results in `results/high_rule_test/`
(`specs.csv`, `exact.csv`, `summary.txt`) and `results/high_rule_test.log`. About 5 min.

**The rule.** Read off the five exhaustive scans of F77/F78. Let the weight
be the number of NAF digits of the full 32-bit word at positions 16-31 (carries
from the core included), and the run be the longest run of equal bits in h.
- m1: weight 6-8, run <= 3. 18,528 of 65,536 high halves for c1 34d7. Top-1%
  share x1.8-2.1 in the three m1 scans; median 0.18-0.21 vs 0.21-0.26.
- m0: weight 3-5, run 6-12. 10,793 for c0 2ab3. Top-1% share x2.5-2.8 in the
  two m0 scans; median 0.137-0.139 vs 0.143-0.147.
- All five scanned global optima (d1ca, cd16, 31d9, c703, 7ff4) pass their rule.
- The generator enumerates each rule set exactly (`high_words(role, core)`).
  It does not rank inside a set: within it the scans show no further structure
  strong enough to use, so `high_pair` draws from the set.

**Held-out test.** 32 cores the scans never saw: the 16 best folded 16/15/15
cores in `explored32.csv` (not the scanned anchors) and 16 from F72's class
(CoreGen seed 79). Per core, 64 high pairs from each arm, all scored exactly:
`random` (uniform), `split` (this rule) and `same` (m1's rule for both words,
which is what applying F71's dense-NAF rule everywhere would do).

| cores | arm | median lower than random | mean log ratio, median | best-of-64 lower | mean log ratio, best | share in random's best 10% |
|---|---|---:|---:|---:|---:|---:|
| known (16) | split | 16/16 | -0.199 | 11/16 | -0.076 | 0.213 |
| known (16) | same | 16/16 | -0.153 | 8/16 | -0.019 | 0.145 |
| class (16) | split | 14/16 | -0.117 | 8/16 | -0.022 | 0.168 |
| class (16) | same | 16/16 | -0.083 | 10/16 | +0.000 | 0.129 |
| all (32) | split | 30/32 | -0.158 | 19/32 | -0.049 | 0.190 |
| all (32) | same | 32/32 | -0.118 | 18/32 | -0.009 | 0.137 |

**Results.**
- **The rule carries to new cores.** Split high halves lower the median bias
  for 30 of 32 cores (about 15%) and put 1.9x as many specs in random's best 10%.
- **Most of it is m1's half.** `same` shares split's m1 rule and gets 11% of the
  15%. The m0 direction adds the rest: split beats same on the median for 21 of
  32 cores (-0.040 mean log ratio; sign test p about 0.11). That fits F78: m0's
  high half matters less.
- **Best-of-64 gains are small** (split lower for 19/32, mean -0.05). The rule
  removes bad high halves more than it finds the best ones, so it narrows a
  search but does not replace one.
- **No new sub-0.10704 mixers** (best `[16 17032acb 15 8eb635a7 15]` = 0.11581).
  `collect_explored32.py`: 507,127 exact specs (8,440 below 0.10704), up from
  500,983.

**Takeaways.**
- Use `CoreGen.high_pair` instead of uniform high halves when starting races
  or scoring cores. F76's class medians and F72's shape test used uniform
  high halves.
- The best-of-64 result says the rule sets are still large (11k x 18k pairs per
  core). The next step is structure inside them, e.g. byte 2 of each high half,
  which carries most of the variance (F77/F78), rather than more NAF
  statistics.
- Limits: 32 cores; 64 pairs per arm; thresholds chosen in-sample on five scans
  of three cores.

### F80. Byte 2 decides a high half, and searching it first solves the high halves for a core: from a generated start, an exact byte-2-first coordinate descent reaches the race's best known spec on 6 of 6 held-out cores (beating it on one) in 9k-24k exact specs; 1,642 new sub-0.10704 mixers (solid for these 6 cores: about 133,000 exact specs)

2026-12-09. `analysis/byte2_search.py`; results in `results/byte2_search/` (`test.csv`,
`test.log`, `good.csv` = every spec below 0.115, and per descent `steps.csv` and
`scores.csv.zst`). About 2 h.

**Byte 2 in the five F77/F78 scans** (statistics on their exact scores):
- **Byte 2 (bits 16-23) decides most of a high half.** For each byte-2 value,
  its mean log bias over all 256 top bytes and its best over them rank the
  values alike: Spearman 0.86-0.95. In 3 of 5 scans the optimum's byte 2 also
  has the best mean (the others: rank 10 and 47).
- **Which byte 2 is good depends on the core.** Byte-2 effects agree between
  scans of the same word only moderately (m1: +0.20 to +0.56; m0: +0.22) and
  disagree across words (-0.03 to -0.43). Aligning byte 2 with the core
  (xor, add or subtract its high or low byte, multiply by its inverse) never
  raises the agreement, so there is no simple relational law. F79's NAF-weight
  and run features are stronger on byte 2 than on the whole high half
  (|rho| 0.28-0.60, same signs), but they leave most of the variance.
- **A byte-2-first search finds the optimum cheaply.** Stage 1 scores all 256
  byte-2 values at 8 top bytes and ranks byte 2 by its best score. Stage 2
  scans all 256 top bytes for the 4 best byte-2 values. That is about 3,000
  specs instead of 65,536. Replayed on the five scans, over 20 starting top
  bytes each:

| stage-1 top bytes | exact optimum found |
|---|---:|
| t0 + 0x25*i (bits 24-28 all vary) | **99/100** |
| t0 xor i (bits 24-26) | 96/100 |
| 8 random | 79/100 |
| t0 xor i<<5 (bits 29-31) | 50/100 |
| same-cost F79 rule sample (3,072 / 4,096 specs) | 15-26/100 |
| same-cost uniform sample | 3-9/100 |

**Coordinate descent.** `byte2_search.py descend` runs the search on m1's high half,
then on m0's, alternating until a stage does not move. Each stage rescores the
current point, so no step makes the spec worse. Check: from
`[16 c7032ab3 15 000034d7 15]`, the first stage finds the record's d1ca and
the second confirms c703.

**Held-out test.** The 6 best folded 16/15/15 cores in `explored32.csv` outside
the F77/F78 anchors. Each core is descended (a) from its best known spec (all
from races and polish) and (b) from a generated start (`CoreGen.high_pair`,
seed 80, F79's rule).

| core | best known (races) | from known | from generated start | start bias | specs scored |
|---|---:|---:|---:|---:|---:|
| ccd3/b597 | 0.09714 | 0.09714 | 0.09714 | 0.556 | 12,157 |
| cd2d/b597 | 0.09836 | 0.09836 | 0.09836 | 0.523 | 12,157 |
| 32d3/3597 | 0.09873 | 0.09873 | 0.09873 | 0.312 | 9,118 |
| ccd3/469b | 0.09974 | 0.09974 | 0.09974 | 0.194 | 15,195 |
| 2acb/35a7 | 0.10003 | **0.09974** | **0.09974** | 0.188 | 24,309 |
| cab5/ad19 | 0.10018 | 0.10018 | 0.10018 | 0.245 | 12,157 |

**Results.**
- **From scratch, the descent reaches exactly the race's best spec on all 6
  cores,** the same m0 and m1 words, starting from biases of 0.19-0.56. Each
  run takes 9k-24k exact specs (7-18 min), with no random choice after the
  start.
- **It beats the races once:** for 2acb/35a7, `[16 ee3f2acb 15 549635a7 15]` =
  0.09974 vs 0.10003, reached from both starts. The other 5 known specs are
  coordinate-wise optima over the high halves, like the record (F77/F78).
- **For these cores, a core's best mixer is a property of the core alone.** The
  high halves have one basin that the descent finds from anywhere tried, so
  "how good is this core" can be answered exactly and deterministically in
  about 10 minutes. Medians over random high halves (F72, F76) or race depth
  are not needed for that.
- **Sub-0.10704 mixers: 1,642 new**, from the descents' stage scans.
  `collect_explored32.py`: 515,238 exact specs (10,082 below 0.10704), up from
  507,127 (8,440). Specs at 0.115 or above are kept only in the
  `scores.csv.zst` files.

**Takeaways.**
- Replace races and polish for the high bits with `byte2_search.py descend`.
  Search effort then belongs entirely to choosing the core (the low 16 bits of
  each word).
- Next: descend many cores (F76's class, the top known cores) to get each one's
  exact best. That turns core ranking into a deterministic table and tests
  whether any core beats the record's 2ab3/34d7.
- Limits: 6 cores, one generated start each; one basin seen per core, but
  starts were not adversarial. The stage-1 offset rule was chosen on the five
  scans and then tested here.

### F81. Exact best mixer of 42 cores by byte-2 descent: the races left gains on 11 of the 30 best known cores (up to 0.0036; b2cb/ca5d 0.10153 -> 0.09920), but none of the top 7; the 12 best-median untried F76 cores all end worse than every known core (best 0.10767); no new record (solid: 42 cores, about 340,000 exact specs)

2026-12-10. `analysis/byte2_search.py rank`; results in `results/byte2_search/`
(`rank.csv`, `rank.log`, `good.csv` = every spec below 0.115, per-core descent
dirs). About 5 h.

**Method.** F80's exact coordinate descent over both high halves, run on two
sets of cores:
- **known:** the 30 best folded 16/15/15 cores in `explored32.csv` outside the
  F77/F78 anchors, each descended from its best known spec. The 6 from F80 are
  reused.
- **class:** the 12 F76 class pairs with the best median that have no known
  spec below 0.115, each descended from a generated start
  (`CoreGen.high_pair`, seed 81).

**Results.**
- **The races under-polished a third of the known cores.** The descent improved
  10 of the 24 newly descended known cores, and 11 of 30 counting F80's
  2acb/35a7. Gains run from 0.0004 to 0.0036:

| core | race best | descent best | spec |
|---|---:|---:|---|
| b2cb/ca5d | 0.10153 | **0.09920** | `[16 6508b2cb 15 ab68ca5d 15]` |
| 3335/4b97 | 0.10482 | 0.10126 | `[16 33ec3335 15 e31a4b97 15]` |
| cd35/34d7 | 0.10477 | 0.10142 | `[16 54fccd35 15 8aca34d7 15]` |
| 32d3/34d7 | 0.10519 | 0.10244 | `[16 9f0332d3 15 84ca34d7 15]` |
| b2d3/3597 | 0.10450 | 0.10205 | `[16 60f0b2d3 15 6d1a3597 15]` |
| d54b/35a7 | 0.10266 | 0.10121 | `[16 f8fcd54b 15 c89635a7 15]` |
| 32d3/4ba7 | 0.10471 | 0.10351 | `[16 db1f32d3 15 ed164ba7 15]` |
| 3335/b597 | 0.10288 | 0.10180 | `[16 54033335 15 ac59b597 15]` |
| cccb/ca5d | 0.10125 | 0.10040 | `[16 faf8cccb 15 6ba8ca5d 15]` |
| 3335/2d97 | 0.10125 | 0.10081 | `[16 17f73335 15 335a2d97 15]` |

- **The top of the race ranking was already exact.** The 7 best known cores
  were all coordinate-wise optima. Improvements start at race rank 8 and
  cluster lower down, where races spent less effort. Spearman between race best
  and descent best over the 30 is +0.79. The new order: ccd3/b597 0.09714,
  cd2d/b597 0.09836, 32d3/3597 0.09873, b2cb/ca5d 0.09920, 2acb/35a7 0.09974,
  ccd3/469b 0.09974. The record core 2ab3/34d7 (0.09424) and 4ccb's b335/4b97
  (0.10371, F77/F78) stay outside this table.
- **Untried F76 cores are not good.** The 12 untried class pairs with the best
  median, descended from scratch, end at 0.10767-0.12641, all worse than the
  30th known core (0.10504). The descents start anywhere from 0.14 to 1.90 and
  still get there, so the endpoint does not depend on the start. Together with
  F76 (class rank does not predict race depth), this says a good median over
  random high halves does not make a good core. The races' choice of cores was
  better than the class ranking.
- **Sub-0.10704 mixers: 1,571 new.** `collect_explored32.py`: 528,436 exact
  specs (11,653 below 0.10704), up from 515,238 (10,082).

**Takeaways.**
- Run `byte2_search.py descend` on any core a race has reached. It is cheap
  (about 10 min), and a third of good cores gain from it.
- The record core is still alone at 0.094. The next best, ccd3/b597, is 0.003
  behind. Ranking cores exactly is now possible, but this sample has no core
  near the record.
- Choosing cores, not high halves, is the open problem. F76's median does not
  pick them. The next candidate feature is each core's exact descent best
  itself, which a wider sweep (hundreds of cores at about 10 min each) could
  build into a table to learn from.
- Limits: known cores were descended only from their best known spec, so a
  better basin from another start is possible but was not seen in F80. 12
  class cores is a small sample of untried cores.

### F82. Exact best mixer of 202 cores: the races under-polished most cores below race rank 30, sometimes by 0.01, and three mid-ranked cores jump into the top 6 (3535/34d7 to 0.09539, second only to the record); no signed-digit feature ranks cores, but the c1 word matters three times as much as c0, and a c1 whose two lowest NAF digits are 3 apart is better (AUC 0.71); no new record (solid for the sweep, exploratory for the features: 202 cores, about 1.6 million exact specs)

2026-12-11. `analysis/byte2_search.py rank --na 150 --spread 40`, analysis
`analysis/core_rank_analysis.py`; results in `results/byte2_search/` (`rank.csv`,
`sweep.log`, `rank_analysis.txt`, `good.csv`, per-core descent dirs). About 20 h.

**Method.** F81's ranking, extended. Each known core is descended from its best
known spec with F80's exact byte-2-first descent: race ranks 1-150 (outside
the F77/F78 anchors) plus 40 cores spaced evenly over ranks 151-2000. Race rank
is the core's best in `explored32.csv` at the start, which for ranks 1-30
already included F80/F81's descents. F81's 12 class cores are kept. The
result is 202 cores, each labelled with its exact best mixer.

**Descent vs races.**

| race ranks | race best | improved | mean gain | max gain | descended median |
|---|---|---:|---:|---:|---:|
| 1-30 | 0.0971-0.1050 | 0/30 (already descended in F80/F81) | 0 | 0 | 0.1019 |
| 31-60 | 0.1053-0.1077 | 16/30 | 0.0018 | 0.0102 | 0.1056 |
| 61-100 | 0.1079-0.1095 | 25/40 | 0.0024 | 0.0104 | 0.1077 |
| 101-150 | 0.1096-0.1115 | 33/50 | 0.0029 | 0.0113 | 0.1081 |
| 151-2000 (40) | 0.1115-0.1292 | 39/40 | 0.0069 | 0.0226 | 0.1171 |

- Counting F81, the races left gains on 113 of 190 known cores. Below race rank
  30, most race results are not their core's best.
- **Three mid-ranked cores move into the top 6** (folded names):

| core | race rank | race best | descended best | spec |
|---|---:|---:|---:|---|
| 3535/34d7 | 34 | 0.10556 | **0.09539** | `[16 90ff3535 15 a6ca34d7 15]` |
| 4acb/3297 | 71 | 0.10822 | 0.09785 | `[16 d7034acb 15 8ada3297 15]` |
| 32cb/35a3 | 112 | 0.11011 | 0.09878 | `[16 72f8cd35 15 c7a8ca5d 15]` |

  0.09539 is the second-best 16/15/15 mixer known, behind the record's 0.09424.
  Its m1 core is the record's 34d7.
- **The race ranking still holds roughly.** Spearman between race best and
  descended best is +0.77. Of the race top 30, 21 are in the descended top
  20%; none of the 40 cores from ranks 151+ is. Deep cores improve most, but
  not enough to catch up.
- **Sub-0.10704 mixers: 2,841 new.** 94 of the 202 cores have an exact best
  below 0.10704. `collect_explored32.py`: 565,415 exact specs (14,494 below
  0.10704), up from 528,436 (11,653).

**What predicts a core's exact best** (statistics on the 202 labels; all chosen
by races, so this is conditional on race selection):
- **The c1 word matters three times as much as c0.** Among words seen at least
  twice, the c1 word explains 0.38 of the log-bias variance and the c0 word
  0.14. The best c1 words, by mean over 5-14 cores each: 35a3 0.1021, 4a69
  0.1035, 35a7 0.1036, 34d7 0.1036 (best 0.0954), 4ba7 0.1045, 3597 0.1050.
  The best c0 words: 354b 0.1040, 4d2d 0.1044, 3335 0.1056, 2ab3 0.1061.
- **Signed-digit counts do not rank cores.** NAF weight, sign changes, longest
  run, top digit position and popcount of either core all have |Spearman| <=
  0.17. Almost every core is already in F72's shapes (c0 even8: 194/202; c1
  w7:14: 191/202), so these features have little range left.
- **The c1 gap pattern does.** With c1's two lowest NAF digits 3 apart (c1 = +-1
  +-8 mod 16), the median is 0.1069 and 33 of the descended top 20% have it
  (n = 155). With them 2 apart, the median is 0.1118 and 7 of the top 20% (n =
  46): AUC 0.71. By full gap pattern, 322223 / 332222 / 323222 (medians
  0.1059-0.1064) beat 232223 / 232232 / 233222 (0.1099-0.1189). This is
  partly confounded with the recurring good c1 words, so treat it as a lead.
- **F76's class median does not predict.** Over the 184 cores inside the class
  it is slightly anti-correlated (Spearman -0.12).

**Takeaways.**
- Any race result outside the top 30 should be descended before it is trusted
  as its core's quality. The descent's first stage is now the cheap test of a
  core.
- Core choice: keep c1 in w7:14 with a gap of 3 at the bottom, favour the
  recurring good c1 words, and expect c0 to matter less. Within F72's shapes,
  counting digits gives nothing more.
- 3535/34d7 at 0.09539 and the record 2ab3/34d7 at 0.09424 share c1 34d7. A
  sweep of c0 words against c1 34d7 (and 35a3, 4a69), descended exactly, is
  the most direct shot at the record.
- Limits: labels exist only for cores races had reached. The known cores were
  descended from one start each.

### F83. Sweeping all 256 even8 c0 words against the best m1 words of three good c1 cores finds no c0 that beats the record with 34d7; 2ab3 and its negation are alone. 32cb/ca5d reaches 0.09683 (fourth best known, 0.0020 under F82's best for that core). 33 of 48 descended cores get a new best. A one-stage pre-pass ranks c0 words only loosely (Spearman +0.41 to +0.49) (solid for the descended words, exploratory for the pre-pass: 768 c0 x m1 pairs, 48 descents, about 1.25 million exact specs)

2026-12-11. `analysis/byte2_search.py c0sweep`, summary
`analysis/c0sweep_analysis.py`; results in `results/byte2_search/` (`c0sweep.log`,
`c0sweep_analysis.txt`, `good.csv`, and per m1 word `c0sweep_<m1>/` with
`sweep.csv`, `prepass/scores.csv.zst` and one descent dir per c0). About 16 h.

**Method.** F82 suggested sweeping c0 against c1 34d7, 35a3 and 4a69. For each
c1, m1 is fixed at its best known full word: `d1ca34d7` (the record's),
`c7a8ca5d` (ca5d = -35a3) and `d159b597` (b597 = -4a69, F66's). Each of the 256
even8 c0 words (both signs) is scored in a pre-pass: all 256 byte-2 values of
m0 at the 4 top bytes 0xc7 + 0x25*i (F80's stage 1 at K = 4), 1,024 exact specs
per word. The c0's pre-pass score is its best spec. The 16 best words by
pre-pass then get F80's full exact descent over both high halves, starting from
their pre-pass best. Only one sign of each c1 was swept; the m1 low half never
changes.

**Results** (best descended c0 words per c1; "known" = best 16/15/15 spec for
the folded core before this sweep):

| c1 (m1) | pre-pass rank | c0 | descended | known (folded) | spec |
|---|---:|---|---:|---:|---|
| 34d7 (`d1ca34d7`) | 0 | 2ab3 | **0.09424** | 0.09424 | record, rebuilt |
| | 1 | d54d | 0.09600 | 0.09424 | low-corr record, rebuilt |
| | 14 | cacb | 0.10104 | 0.09539 | `[16 1403cacb 15 a6ca34d7 15]` |
| | 3 | 2acb | 0.10139 | 0.10299 | `[16 93012acb 15 b1ca34d7 15]` |
| | 4 | d535 | 0.10228 | 0.10299 | `[16 c3fcd535 15 d1ca34d7 15]` |
| 35a3 (`c7a8ca5d`) | 0 | 32cb | **0.09683** | 0.09878 | `[16 230332cb 15 c7a8ca5d 15]` |
| | 1 | cd35 | 0.09878 | 0.09878 | F82's, rebuilt |
| | 2 | cccb | 0.10040 | 0.10040 | F81's, rebuilt |
| | 13 | cd4b | 0.10182 | 0.11680 | `[16 1e06cd4b 15 cba8ca5d 15]` |
| 4a69 (`d159b597`) | 6 | ccd3 | 0.09714 | 0.09714 | F66's, rebuilt |
| | 11 | cd2d | 0.09836 | 0.09836 | rebuilt |
| | 0 | 4cd3 | 0.09847 | 0.10140 | `[16 ac034cd3 15 7159b597 15]` |
| | 1 | 32d3 | 0.09851 | 0.09836 | `[16 bf0332d3 15 b159b597 15]` |
| | 14 | 4cb3 | 0.09926 | never seen | `[16 b43c4cb3 15 ac59b597 15]` |
| | 3 | 3335 | 0.09966 | 0.10180 | `[16 cff93335 15 ac59b597 15]` |

- **No new record. The record's c0 is alone with 34d7.** Only 2ab3 and its
  negation d54d end below 0.100. Every other descended c0 ends at 0.101-0.114.
  F82's 3535 (0.09539) was pre-pass rank 16 and so was not descended; its
  negation cacb ends at 0.10104.
- **`[16 230332cb 15 c7a8ca5d 15]` = 0.09682975931880677**, the fourth best
  16/15/15 mixer known (after 0.09424, 0.09539, 0.09600). It is the other sign
  of F82's 32cb/35a3 core: F82 descended only c0 = cd35 and reached 0.09878.
- **c1 4a69 has the deepest bench.** Six c0 words end below 0.100 against
  b597, against three for 34d7 and 35a3 together. 4cd3, 4cb3 and 3335 are new
  sub-0.100 cores. None comes within 0.0029 of the record.
- **Sign pairs.** A word and its negation often both rank high (2ab3/d54d and
  32cb/cd35 take pre-pass ranks 0 and 1), but their descended scores differ by
  0.0018-0.0020. The sign of c0 matters about as much as F70 found for m1.
- **33 of 48 descended cores get a new best** over every known spec for that
  exact (c0, c1) pair, and 6 of them were never seen at all.
- **The pre-pass ranks c0 loosely.** Spearman between pre-pass and descended
  scores is +0.41 (34d7), +0.49 (35a3) and +0.45 (4a69). The pre-pass found all
  4 known sub-0.100 c0 words for 4a69 within its top 12, but for 35a3 it put
  b2cb and 4d35 (F81's 0.09920 core, other m1 sign) at ranks 72 and 75. With
  m1 fixed at one word, a c0 whose best m1 high half is far from it scores badly
  (3535 wants `a6ca34d7`, not `d1ca34d7`).
- **One descent stalled:** 2ad3/34d7 never moved from its start (0.11389).
- **Sub-0.10704 mixers: 2,761 new.** `collect_explored32.py`: 589,695 exact
  specs (17,255 below 0.10704), up from 565,415 (14,494).

**Takeaways.**
- With these three c1 words, no other even8 c0 gets close to the record. Their
  best c0 words are now settled up to the pre-pass cut.
- The pre-pass is a weak filter. Before calling a c1 settled, descend deeper
  (ranks 16-47), or run the pre-pass against 2-3 m1 high halves.
- The swept m1 signs are only half the picture: cb29 (-34d7), +35a3 and +4a69
  were not tried.
- Limits: one m1 high half in the pre-pass; 16 descents per c1; one start each;
  even8 c0 words only.

### F84. F83's c0 sweep over the other sign of each c1, and 34d7 descended to pre-pass rank 47: +35a3 gives `[16 a30332cb 15 385735a3 15]` = 0.09587, third best known; which c1 sign is better depends on the core (35a3 favours +, 34d7 and b597 the F83 sign); 34d7 has no fourth good c0 through rank 47; no new record (solid for the descended words: 3 x 256 pre-pass words, 80 descents, about 1.6 million exact specs)

2026-12-12. `analysis/byte2_search.py c0sweep` as F83; results in
`results/byte2_search/` (`c0sweep2.log`, `c0sweep_analysis.txt` (all six sweeps),
`good.csv`, `c0sweep_<m1>/`). About 20 h.

**Method.** F83's pre-pass and descent, run on:
- **34d7 deeper:** pre-pass ranks 16-47 of the F83 `d1ca34d7` sweep (32 more
  descents, 48 in all).
- **The other sign of each c1,** m1 fixed at its best known full word, 256
  pre-pass words and 16 descents each: `2e35cb29` (cb29 = -34d7, F61's),
  `945735a3` (+35a3) and `2ea64a69` (+4a69 = -d159b597).

**34d7 to rank 47.** 3535 (rank 16) descends from its pre-pass start to exactly
F82's `[16 90ff3535 15 a6ca34d7 15]` = 0.09539. Ranks 17-47 give nothing below
0.100: the best are 32cb 0.10048 (rank 19), b535 0.10057 (rank 25) and b54d
0.10086 (rank 33). So with 34d7 exactly three c0 words end below 0.100: 2ab3,
3535 and d54d.

**Best descended c0 words for the new signs:**

| m1 | pre-pass rank | c0 | descended | spec |
|---|---:|---|---:|---|
| +35a3 (`945735a3`) | 1 | 32cb | **0.09587** | `[16 a30332cb 15 385735a3 15]` |
| | 3 | cd35 | 0.09816 | `[16 81fccd35 15 385735a3 15]` |
| | 5 | b2cb | 0.09834 | `[16 6508b2cb 15 549735a3 15]` |
| | 0 | cccb | 0.09906 | `[16 b5f8cccb 15 945735a3 15]` |
| cb29 (`2e35cb29`) | 0 | 2ab3 | 0.09602 | F61's, rebuilt |
| | 1 | d54d | 0.09979 | `[16 70fcd54d 15 2e35cb29 15]` |
| | 7 | 3535 | 0.10009 | `[16 8f013535 15 5935cb29 15]` |
| +4a69 (`2ea64a69`) | 1 | 3335 | 0.10105 | `[16 b3f93335 15 53a64a69 15]` |
| | 3 | ccd3 | 0.10154 | `[16 cf00ccd3 15 4ea64a69 15]` |
| | 0 | 32d3 | 0.10159 | `[16 bf0332d3 15 4ea64a69 15]` |

- **`[16 a30332cb 15 385735a3 15]` = 0.09586902436619069** is the third best
  16/15/15 mixer known, after the record (0.09424) and 3535/34d7 (0.09539), and
  just ahead of the low-correlation record (0.09600). Its m1 `385735a3` is
  exactly -`c7a8ca5d`, F83's m1 for this core. F83's best for 32cb was 0.09683.
- **Which sign of c1 is better depends on the core** (same c0 descended with
  both signs):

| c1 pair | c0 words in both | second sign better | median change | best, F83 sign / this sign |
|---|---:|---:|---:|---|
| 34d7 / cb29 | 16 | 3 | +0.0018 | 0.09424 / 0.09602 |
| ca5d / +35a3 | 7 | 4 | -0.0006 | 0.09683 / 0.09587 |
| b597 / +4a69 | 14 | 0 | +0.0030 | 0.09714 / 0.10105 |

  The sign F83 took (the one the races had found best) is right for 34d7 and
  b597 and wrong for 35a3. The 35a3 races had reached both signs, but did not
  polish +35a3.
- **The good c0 words stay the same across signs.** For cb29 the top three are
  the record's 2ab3, d54d and 3535, as for 34d7. For +35a3 the top four (32cb,
  cd35, b2cb, cccb) are the same as F83's best ca5d words, plus b2cb, which
  F83's ca5d pre-pass had put at rank 72.
- **Pre-pass vs descent Spearman:** +0.23 (cb29), +0.69 (+35a3), +0.59
  (+4a69), +0.46 (34d7 over 48). Still loose.
- **Sub-0.10704 mixers: 3,239 new** (with F85's races, which add none).
  `collect_explored32.py`: 622,770 exact specs (20,494 below 0.10704), up
  from 589,695 (17,255).

**Takeaways.**
- Six c1 words (three cores, both signs) now have their c0 words swept. The
  record's core is still alone below 0.0954. The best other cores are
  3535/34d7 (0.09539) and 32cb/+35a3 (0.09587).
- Race the other sign before calling a core settled: the sign of c1 can be
  worth 0.001-0.005 either way, and races do not polish both.
- Limits: as F83 (one m1 high half in the pre-pass, 16 descents per c1 except
  34d7, one start each, even8 c0 only).

### F85. 144 races from the 16 best descended endpoints all return their start unchanged: every exact descent endpoint below 0.0991 is also a race optimum, so races find no core move from there (solid: 16 endpoints x 9 seeds, all exact at the end)

2026-12-12/13. `analysis/endpoint_races.py`; results in
`results/endpoint_races_2026_12_12/` (per endpoint `s<seed>.{csv,log}`,
`races.csv`) and `results/endpoint_races_2026_12_12.log`. About 30 min.

**Method.** F80-F84's descents only move the high halves; races move every
bit. The 16 best descended endpoints, one per exact (c0, c1) pair (0.09424 to
0.09906), each got 9 `mixlab race --fix-shifts` runs from the endpoint: seeds
1-6 at 96 neighbours per iteration (F74's settings) and seeds 7-9 at 256. A
race neighbour flips 1-3 random bits (1 to 31) of one multiplier. Any winner on
a new core below 0.105 would have been descended.

**Results.**
- **All 144 races return their start.** Each stops after 6 iterations with no
  improvement, in about 11 s. Every candidate that reached the exact check was
  worse. No new core, so nothing to descend.
- **The descended endpoints are also race optima.** Over 9 seeds an endpoint
  sees about 8,000 neighbour draws: enough to cover all 62 single-bit flips
  many times over and most (about 90%) of the 930 two-flip moves within one
  word.
  None improves. That includes F84's 32cb/+35a3 and F82's 3535/34d7, whose
  high halves no race had seen before.

**Takeaways.**
- From the best known points, the race neighbourhood holds no better core.
  New cores have to come from farther away: races from generated or distant
  starts (F73/F74), or wider core sweeps (F83/F84), each followed by a descent.
- Limits: 1-3 bit flips within one word only; moves that change both words at
  once, or more bits, are not sampled.

### F86. Three rounds: F80's high-half search and F70's sign escape leave the record `[17 88bb3153 13 238e8679 17 7da6b66b 17]` = 0.019134 unchanged, and it is the exact optimum over each multiplier's 65,536 high halves; sign escapes move two other basins to 0.019414 and 0.019442, now second and third best (solid: 3 x 65,536 exact scans, 18 exact descents)

2026-12-13. `analysis/triple32_descent.py` modes `high` and `highscan`, queue
`analysis/queue_triple32_high.sh`; results in
`results/triple32_memetic/descent/high11/` (`exact.csv.zst`, `high_steps.csv`,
`descents.csv`, `highscan_m{0,1,2}.csv.zst`) and
`results/triple32_memetic/descent_queue11.log`. About 5.3 h at 0.053 s per
exact three-round score.

**Method.** Round eleven of F50 applies the 2-round tools of F70, F77/F78 and
F80 to three rounds, from the seven best three-round basins.
- *Sign variants.* Negate any subset of the three multipliers (7 variants per
  basin). Every variant within 2% of its start is descended.
- *Descent.* Alternate F50's bit-flip/shift descent with F80's byte-2-first
  search of each multiplier's high half (bits 16-23 at 8 top bytes, then all
  top bytes for the 4 best byte-2 values; about 3,000 exact specs per
  multiplier), until a full pass moves nothing.
- *Full scans.* All 65,536 high halves of each of the record's three
  multipliers, the others fixed.

**Results.**
- **Negating the middle multiplier always costs 10-15%; the outer two are
  near-symmetries.** Over the seven basins, negating m0, m2 or both changes
  bias by -0.6% to +4.9%, while any variant that negates m1 costs +9.9% to
  +15.2%. F12's 2-round near-symmetry holds only for the outer words here.
- **The record holds.** Its descent and its m0-negated descent (0.019380)
  move nothing. In each full scan the record's own high half is rank 0 of
  65,536, and the byte-2-first search ends there too. Runners-up: m0
  `48bb3153` 0.019499, m1 `32968679` 0.020024, m2 `3da6b66b` 0.019362. So the
  record is an exact coordinate-wise optimum over all 48 high bits, as F77/F78
  found for the 2-round record, and F80's search reaches the scan optimum in
  3 of 3 three-round scans.
- **Sign escapes improve three other basins; high-half search alone barely
  moves anything.** Without a sign change, the only gain was 0.020059 ->
  0.020035 (`c236395b` -> `d156395b`). With one:

| Basin start | Variant | End | Change |
|---|---|---|---:|
| `[18 1daac69b 10 404c9af9 15 f122bb27 15]` 0.019489 | -m2 | `[18 1daac69b 10 404c9af9 15 0edd44d9 15]` **0.0194140** | -0.39% |
| `[16 eeb332d3 13 23ce8271 17 4ae4b66b 17]` 0.019766 | -m0, -m2 | `[16 914ccd2d 13 23ce8271 17 9e9b4995 17]` **0.0194416** | -1.64% |
| `[17 5526ea5d 13 32ef5ecd 17 7a774cd3 17]` 0.020117 | -m0, -m2 | `[17 2ad915a3 13 32ef5ecd 17 8588b32d 17]` 0.0197957 | -1.60% |

  The first is the bare negation: its descent moves nothing. In the other two
  the first step after the negation flips bit 31 of the negated m0 (as in
  F14's 2-round escape), and in the second F80's search then moves m2's high
  half (`b51b` -> `9e9b`). These are now the second- and third-best basins
  found, 1.5% and 1.6% above the record (ignoring the record's own one-step
  neighbours).
- The round added 359,657 exact scores, 8,927 below `triple32`. The descent
  runs now hold 1,233,477 distinct exact scores, 25,866 below `triple32`.

**Takeaways.**
- The record's high bits are settled; any gain there needs low-bit or shift
  changes, which F50's rounds five to ten already searched around it.
- Sign escapes are cheap (7 scores) and moved two of six other basins by about
  1.6%, so they belong in the three-round ILS kick set. F50's ILS never tried
  them.
- Limits: one descent per variant; high halves only, each multiplier
  separately; 2% cut on variants.

### F87. Three rounds: ILS with sign kicks finds nothing below its four starts; a sign kick mostly lands on one of the start's few sign twins, so it cycles between known points (exact; 600 ILS iterations, one seed per start)

2026-12-13. `analysis/triple32_descent.py ils --kick signmixed`, queue
`analysis/queue_triple32_sign.sh`; results in
`results/triple32_memetic/descent/ils12_sign_*/` and
`results/triple32_memetic/descent_queue12.log` (paused once and resumed; the
resumed runs replayed from cached scores). About 3.5 h of compute.

**Method.** F86 suggested adding sign escapes to F50's ILS. The new `sign`
kick negates m0, m2 or both (never m1, which costs 10-15%), then flips 0-2
random bits; `signmixed` picks a sign kick or F50's 3-6 bit flip kick with
equal odds. Each kick is followed by F50's bit-flip/shift descent and accepted
if no worse. There were 150 iterations from each of four starts: the record
and the three basins F86 improved.

**Results.**

| Start | Best end other than start | Ends below `triple32` | Median end: sign / bits kicks |
|---|---|---:|---|
| record `[17 88bb3153 13 238e8679 17 7da6b66b 17]` 0.019134 | `[17 7744cead 13 238e8679 17 7da6b66b 17]` 0.019380 | 124 | 0.02016 / 0.02071 |
| `[18 1daac69b 10 404c9af9 15 0edd44d9 15]` 0.019414 | `[18 1daac69b 10 404c9af9 15 f122bb27 15]` 0.019489 | 120 | 0.01955 / 0.02077 |
| `[16 914ccd2d 13 23ce8271 17 9e9b4995 17]` 0.019442 | none | 112 | 0.02002 / 0.02077 |
| `[17 2ad915a3 13 32ef5ecd 17 8588b32d 17]` 0.019796 | none | 97 | 0.02012 / 0.02088 |

- **No start improved.** Every best end is the start itself, or an F86 point
  that is a sign twin of it.
- **Sign kicks cycle.** Their ends are better than bit-kick ends (median
  0.0196-0.0202 against 0.0207-0.0209), but they mostly land on a sign twin
  of the start: the most common sign-kick end of each run is a known point
  (15 to 17 times per run). For the record the commonest is
  `[17 7744cead 13 238e8679 17 82594995 17]` (both outer words negated),
  0.019914.
- The round added 146,365 exact scores. The descent runs now hold 1,379,842
  distinct exact scores, 29,228 below `triple32`.

**Takeaways.**
- Sign escapes are a one-shot move: F86 got their whole gain. In ILS they
  only revisit the same few twins.
- Around these four basins the three-round search looks exhausted under every
  move type tried so far (bit flips, arithmetic, windows, shifts, high halves,
  signs). New three-round gains would need a new basin, which F50's random
  restarts reached only at about 0.0201.
- Limits: one seed per start; kicks never negate m1.

### F88. Signed-digit moves from the 30 best endpoints: no new record and no new basin; every start that moves reaches a better known point by a sign flip (exact; 30 deterministic descents, about 303,000 distinct exact specs)

2026-12-15. `analysis/digit_moves.py batch --n 30`; results in
`results/digit_moves/` (`batch.csv`, `good.csv` = every sub-0.10704 spec,
per start `log.txt`, `result.csv`, `scores.csv.zst`, `polish_*/`). About 5 h.

**Why.** Races and high-half descents move multipliers by XOR bit flips
(F85: 1-3 flips in one word). Good multipliers are described by their signed
digits (F71/F72/F79), and the one large move that paid off, negation
(F70/F86), is a single signed-digit operation. So: search with moves that are
small in signed-digit terms, many of them far apart in bits.

**Method.** Moves on one odd word m: `m +- 2^k` (every one-digit change:
moving a NAF digit one place, flipping its sign, inserting or deleting one),
moving one NAF digit to any other position, negating the digits above k
(`2(m mod 2^k) - m`), negating the digits below k, and
complementing bits k..31 (k = 1 is -m). About 400 moves per word. Each start: best-improvement
descent over all single-word moves of both words (~810 specs), then the
cross-word pairs of the cheap moves (~10,600 specs, one move on each word at
once, which F85 never sampled), then F80's byte-2-first polish of both high
halves; any improvement restarts the loop. Starts: the 30 best descended
endpoints (one per exact core, 0.09424-0.10072).

**Results.**
- **The record holds** against all 11,419 neighbours. Its closest is
  `[16 c7032ab3 15 51ca34d7 15]` = 0.094854 (negate m1's digits above bit 29).
- **24 of 30 starts never move.** No cross-word pair move improved any start
  (33 pair stages, all empty).
- **The 6 that move all reach a known better point through a sign flip**
  (every one by `m1 cmphi1`, which is exactly m1 -> -m1, then at most one
  `+-2^k` step on m0 or a polish):

  | start | bias | end | bias |
  |---|---:|---|---:|
  | `[16 c7032ab3 15 2e35cb29 15]` (F61) | 0.09602 | record | 0.09424 |
  | `[16 230332cb 15 c7a8ca5d 15]` (F83) | 0.09683 | `[16 a30332cb 15 385735a3 15]` | 0.09587 |
  | `[16 72f8cd35 15 c7a8ca5d 15]` | 0.09878 | `[16 81fccd35 15 385735a3 15]` | 0.09816 |
  | `[16 6508b2cb 15 ab68ca5d 15]` | 0.09920 | `[16 6508b2cb 15 549735a3 15]` | 0.09834 |
  | `[16 70fcd54d 15 2e35cb29 15]` | 0.09979 | `[16 30fcd54d 15 d1ca34d7 15]` | 0.09600 |
  | `[16 8f013535 15 5935cb29 15]` | 0.10009 | `[16 90ff3535 15 a6ca34d7 15]` | 0.09539 |

  So 6 of the 30 "best endpoints" were sign twins of better ones: the endpoint
  list double counts basins, and there are about 24 distinct ones.
- 1,954 sub-0.10704 mixers not previously in `explored32` (7,841 in
  `good.csv`), all near known endpoints.

**Takeaways.**
- Around the best basins, signed-digit moves (single and paired across both
  words) find nothing beyond the sign twins that F70/F84/F86 already used.
  With F44, F77/F78, F85 and F87, the known 16/15/15 basins look exhausted
  under every local move type tried (bit flips, high halves, signs, signed
  digits, cross-word pairs).
- A cheap sign-twin check (negate / complement each word) should be run on
  every new endpoint before counting it as a basin.
- Limits: deterministic descent, radius 1 per word plus one cross-word pair of
  cheap moves; digit relocations were not paired.

### F89. Calibration where the answer is known: at 10-16 bits our pipeline finds the exact global optimum in 2-38% of runs, sign escapes are its most valuable stage, and one high-half descent reaches a core's true best only about 60% of the time (8 restarts: 95-99%); signed-digit moves do not beat race moves (solid: full exact tables, 2^30 pairs at 16 bits; one simulation seed per table)

2026-12-15. `mixlab exhaust --bits B --shifts S0/S1/S2 --table F.f32` (new:
f32 bias of every odd pair, test `exhaust2_table_matches_brute_force`);
`analysis/calib16.py` replays our search methods by table lookup (no scoring
in Python). Reports in `results/calib16/<table>/report.txt`. The tables
themselves (4 GiB each at 16 bits, ~106 min each) are local only, in
`results/exhaust16/tables/` (gitignored).

**Why.** Since F85-F88 no search has moved the 32-bit record. Either nothing
better exists or our methods cannot reach it. At 16 bits every one of the
2^30 pairs of a shift triple can be scored exactly, so the global optimum is
known and the pipeline can be measured against it.

**Tables.** The scaled 16/15/15 template at widths 10-16 (W/2, W/2-1, W/2-1:
5/4/4, 6/5/5, 7/6/6, 8/7/7), plus 8/7/9 (TheIronBorn's triple, F49). Every
global optimum matches F49's exhaust where one exists (8/7/9 `a3d3/4b2d`
7.25294, 8/7/7 `dc53/64d3` 7.56300).

**Simulated methods** (exact lookups only). *Race*: like `mixlab race
--fix-shifts` (1-3 flips in one word, p = .6/.3/.1, 96 neighbours per
iteration, best improving one accepted, patience 6, at most 25 iterations as
in F43). *High-half descent*: alternate exhaustive scans of m1's and m0's high
W/2 bits, core fixed (the F77/F78/F80 analogue). *Sign escapes*: negate m0, m1
or both, then descend (F70). *Pipeline*: race -> descent -> sign escapes ->
race and descent again. *Digit moves*: every one-digit NAF change (move a
digit one place, flip, insert, delete) plus complementing bits k..W-1, about
42 per word at 16 bits. Every single-bit flip is one of these. "Good-core"
starts take cores from the top 1% of a screen (median over 16 fixed random
high pairs) with random high halves (the F72/F73 analogue).

| width / shifts | race-move optima | within 2% of global | P(global): race | pipeline (random / good-core starts) | race-move descent | digit descent |
|---|---:|---:|---:|---:|---:|---:|
| 10, 5/4/4 | 86 | 4 | 0.046 | 0.162 / 0.377 | 0.059 | 0.045 |
| 12, 6/5/5 | 201 | 3 | 0.036 | 0.084 / 0.144 | 0.050 | 0.035 |
| 14, 7/6/6 | 863 | 2 | 0.0035 | 0.017 / 0.029 | 0.014 | 0.0043 |
| 16, 8/7/7 | 2,706 | 2 | 0.0025 | 0.017 / 0.019 | 0.016 | 0.011 |
| 16, 8/7/9 | 2,180 | 1 | 0.0095 | 0.052 / 0.066 | 0.033 | 0.030 |

(P(global) = share of 4,000 runs, or of 10^5-10^6 descents, that end exactly on
the global optimum. "Race-move optima": pairs with no better neighbour among
all 1-3 flips within one word.)

**Results.**
- **The pipeline works, but only one run in 6 to 60 finds the optimum.** At 16
  bits that is about 15-60 runs. Each stage adds hits. At 8/7/7 the hit rate
  goes race 0.3% -> +descent 0.6% -> +sign escapes 1.8%. At 8/7/9 it goes
  0.95% -> 1.6% -> 4.0% -> 5.2%. **Sign escapes roughly triple the hit rate at
  every width**, the same role they played at 32 bits (F70, F86, F88).
- **One high-half descent often misses the core's best high pair.** On the
  best 2% of cores, one descent from a random high pair reaches the core's
  exact best (min over all 2^W high pairs) on 0.57-0.62 of cores at 14-16
  bits. With 2, 4, 8 and 16 restarts that becomes 0.75-0.85, 0.89-0.95,
  0.95-0.99 and 0.99-1.00, and the worst miss shrinks from 15-19% to under 1%.
  Descending from the race endpoint instead (the 32-bit practice) is no
  better: 0.52-0.62 at 12-16 bits. So a coordinate-wise optimum (F77/F78) is
  the core's best only about 60% of the time.
- **Core screens find the right cores but do not rank them.** The global
  optimum's core is always the best core by exact core best, and its screen
  rank is in the top 0.08-1.1%. But inside the screen's top 1%, Spearman
  between screen and core best is only -0.15 to 0.39, as F76 found at 32 bits.
  At 8/7/7 the optimum's core ranks 184th and is not in the screen's top 1%.
- **Signed-digit moves do not beat race moves.** Digit descent ends on the
  global less often than race-move descent at every width (0.011 vs 0.016 at
  8/7/7). Of the race-move optima, 17-39% have an improving digit move, but
  descent from them almost never reaches the global (0.2-2%). Replacing the
  sign-escape stage with digit descent lowers the pipeline's hit rate. This
  agrees with F88's 32-bit result.
- **The top is sparse at 16 bits.** Only 1-2 race optima lie within 2% of the
  global, and the runner-up basin is 0.8-4% worse. The count of race optima
  grows about 3x per 2 bits (86 -> 2,706).
- **Width scaling is not clean.** The pipeline's hit rate falls from 10 to 14
  bits and is flat from 14 to 16. That is too little to extrapolate to 32
  bits. At 32 bits, F43's race-end 1% quantile is 19% above the record. At 16
  bits it is 2-5% above the global. The 32-bit landscape is much wider, so
  the 16-bit hit rates are an upper bound for 32 bits, not an estimate.

**Takeaways for the 32-bit search.**
- F80-F84 descended each core once, from its best known spec. By this
  calibration about 40% of those cores have a better high-half pair that one
  descent cannot reach. **Next: 4-8 random-restart high-half descents on the
  best ~30 cores, record core (2ab3/34d7) first.** This is the cheapest
  untried move with a measured payoff.
- Keep sign escapes in every pipeline. Drop digit moves as a main search (F88
  agrees).
- Single-seed claims about "the best of a core" (F77/F78/F81/F82) should be
  read as "best found from one descent".
- Limits: one simulation seed per table. The race is a lookup model of
  `mixlab race`: it accepts the best improving neighbour where the real race
  accepts the first one proven better, and it has no seen-set. The 32-bit
  byte-2-first descent moves bit windows, not whole-half scans, so its miss
  rate may differ.

### F90. Random-restart high-half descents at 32 bits: 98 of 108 descents from uniform random high halves end at their core's best known mixer, and none finds better; F89's 60% one-descent rate does not carry to 32 bits, so F80-F84's per-core bests stand (solid for these 14 cores: 108 exact descents, about 1.36 million exact specs)

2026-12-16. `analysis/byte2_search.py restarts --cores 30 --starts 8`; results in
`results/byte2_search/restarts/` (`restarts.csv` one row per descent, `restarts.log`,
`good.csv` = every spec below 0.115, per descent `steps.csv` and `scores.csv.zst`).
Stopped after 14 of 30 cores (about 17 h) to free the machine for a c1 sweep.

**Method.** F89 found that at 16 bits one high-half descent reaches a core's exact
best only about 60% of the time. Here: the best folded 16/15/15 cores in
`explored32.csv` (the record's core included), each descended with F80's
byte-2-first descent (up to 8 rounds) from 8 uniform random high-half pairs
(seed 90 + folded core). Starts are 0.15-0.39.

| core | best known | restarts ending there | other endpoints |
|---|---:|---:|---|
| 2ab3/34d7 (record) | 0.09424 | 8/8 | - |
| 3535/34d7 | 0.09539 | 8/8 | - |
| 32cb/35a3 | 0.09587 | 7/8 | 0.10235 |
| ccd3/b597 | 0.09714 | 8/8 | - |
| 4acb/3297 | 0.09785 | 6/8 | 0.10372 |
| b2cb/35a3 | 0.09834 | 8/8 | - |
| cd2d/b597 | 0.09836 | 7/8 | 0.10140 |
| 4cd3/b597 | 0.09847 | 7/8 | 0.10140 |
| 32d3/3597 | 0.09873 | 8/8 | - |
| cccb/35a3 | 0.09906 | 8/8 | - |
| 4cb3/b597 | 0.09926 | 5/8 | 0.10156, 0.10488 |
| 3335/b597 | 0.09966 | 7/8 | 0.10180 |
| 2acb/35a7 | 0.09974 | 8/8 | - |
| ccd3/469b | 0.09974 | 3/4 | 0.10653 |

**Results.**
- **One descent finds the core's best 91% of the time (98/108),** against about
  60% in F89's 16-bit tables. 7 of 14 cores reach it from all 8 starts.
- **No core improves,** so the best known mixer of each of these cores (mostly
  from F80-F84's single descents) is what random restarts also find. The record
  is reached from all 8 starts.
- **Misses are far off:** 0.003-0.007 worse than the core's best, never close.
  So a second descent that lands on the same point is strong confirmation, and
  one that lands elsewhere is obviously a miss.
- **Sub-0.10704 mixers: 3,877 new** (from the descents' stage scans).
  `collect_explored32.py`: 656,863 exact specs (26,325 below 0.10704), up from
  624,724 (22,448).

**Takeaways.**
- For good 32-bit cores the high halves are effectively solved by one descent
  (two to be safe). The 16-bit landscape has more competing high-half basins
  per core than the 32-bit one; F89's rate was pessimistic here.
- What remains is the choice of core. c0 has been swept exhaustively against six
  c1 words (F83/F84); c1, which matters three times as much (F82), has never
  been swept.
- Limits: 14 cores, all among the best known; worse cores may have more basins.
  One seed of 8 starts per core.

### F91. Sweeping all 1,920 w7:14 c1 words against the record's m0 `c7032ab3`: no c1 beats 34d7 or its negation cb29; 2ab3's next best partner is cb27 at 0.09901 (prior best for that core 0.11324), and 18 of the 20 cores reached set a new best; no new record (solid for the descended words, exploratory for the screen: 1,920 x 1,024 screen specs, 30 descents, about 2.3 million exact specs)

2026-12-19. `analysis/byte2_search.py c1sweep --m0 c7032ab3 --top 30`; results in
`results/byte2_search/c1sweep_c7032ab3/` (`sweep.csv`, `sweep.log`, `good.csv` =
every spec below 0.115, `prepass/scores.csv.zst`, per-word descent dirs). About
35 h of compute, spread over three days with two pauses.

**Method.** F83 with the roles swapped. F82 found the c1 word explains three times
as much of a core's quality as c0, but c1 had never been swept; every good c1 we
knew came from races. m0 is fixed at the record's full word `c7032ab3`.
- **Screen:** every w7:14 c1 word, both signs (1,920; closed under negation), with
  m1 = t<<24 | b<<16 | c1 over all 256 byte-2 values b and 4 top bytes
  t = 0xd1 + 0x25*i. A word's screen score is its best (1,024 exact specs).
- **Descend:** the 30 best words by screen, F80's exact descent (up to 8 rounds)
  from the screen-best spec. F90 says one descent reaches a good core's best
  about 91% of the time.

**Results** (best known for the folded c1 with c0 2ab3, from `explored32.csv`
before this sweep):

| screen rank | c1 | exact best | spec | before |
|---:|---|---:|---|---:|
| 0 | 34d7 | 0.09424 | `[16 c7032ab3 15 d1ca34d7 15]` | record |
| 1 | cb29 | 0.09602 | `[16 c7032ab3 15 2e35cb29 15]` | (same core, F61) |
| 2 | cb27 | **0.09901** | `[16 c4032ab3 15 9129cb27 15]` | 0.11324 |
| 18 | 4b25 | **0.10070** | `[16 f3032ab3 15 29c94b25 15]` | 0.11522 |
| 28 | b597 | **0.10148** | `[16 c0432ab3 15 b4a1b597 15]` | 0.10272 |
| 7 | b537 | **0.10152** | `[16 e6fd2ab3 15 cc51b537 15]` | none |
| 8 | b635 | **0.10210** | `[16 67bf2ab3 15 cc6eb635 15]` | none |
| 3 | 34d9 | 0.10253 | `[16 e8032ab3 15 6ed634d9 15]` | (same core as cb27) |
| 5 | 4b29 | 0.10264 | `[16 76032ab3 15 b1ca4b29 15]` | 0.10201 |

- **The record's c0 has no better c1.** The screen finds the record from scratch
  at rank 0, and its negation cb29 at rank 1. No other word comes within 0.0047.
- **cb27 is 2ab3's third-best c1 family** (after 34d7 and its sign twin): 0.09901,
  0.014 better than anything races found for that core. The sign matters again
  (F84): 34d9, the other sign, ends at 0.10253.
- **18 of the 20 cores reached set a new best** (the 30 words fold to 20 cores
  with c0 2ab3; only 34d7 and 4b29 do not improve). 9 of them had no prior
  spec. Every descended word ends below 0.1169.
- **The screen ranks loosely,** as in F83/F84: Spearman between screen and
  descended best over the 30 is +0.48. Rank 18 (4b25) and rank 28 (b597) descend
  to the 4th and 5th best words; ranks below 30 were not descended.
- **F82's lead holds weakly.** Words with c1 = 7 or 9 mod 16 (two lowest NAF
  digits 3 apart) have a better screen median (0.1526 vs 0.1601 over 640 and
  1,280 words) and are 14 of the screen top 30 and 44 of the top 100, against a
  third expected; the top 4 are all in this group.
- **Sub-0.10704 mixers: 866 new.** `collect_explored32.py`: 667,629 exact specs
  (27,191 below 0.10704), up from 656,863 (26,325).

**Takeaways.**
- With F83/F84 this closes the record's core in both directions: no even8 c0
  beats 2ab3 with 34d7, and no w7:14 c1 beats 34d7 with 2ab3 (to screen rank 30).
  A better 16/15/15 mixer, if one exists, needs both words to change, or a c1
  outside w7:14.
- The same sweep against the second- and third-best m0 words (3535's
  `90ff3535`, 32cb's `a30332cb`) costs about 30 h each and is the direct follow-up;
  a cheaper screen (2 top bytes) would halve it, at some risk given +0.48.
- Limits: one m0 word; the screen fixes 4 top bytes per c1, so a c1 that needs a
  very different top byte can rank low; one descent per word.

### F92. Races plus exact descents on the seven clean shift triples next to 16/15/15: none comes within 0.0109 of the record; 17/15/15 (0.10516) and 15/15/15 (0.10708) are the only competitive neighbours and both get their best from transplanted 16/15/15 cores; every triple with s1 != 15 stays above 0.120 (solid as a ranking of templates under this budget: 343 races, 21 descents, about 0.19 million descent specs; not a proof that no better mixer exists at other shifts)

2026-12-19. `analysis/shift_races.py` (jobs, then `campaign.py run`, then
`descend --per 3`, then `summary`); results in `results/shift_races/`
(`campaign/` race logs, `descents/<triple>/<core>/` steps.csv and
scores.csv.zst, `descents/good.csv` = every descent spec below 0.115,
`summary.csv`). Races took 43 min, descents 2.4 h.

**Why.** 97% of all exact 32-bit scores (about 649,000) are at 16/15/15. F34 picked
that template on 6 short races per template on 2026-11-25, before races were
exact and before F80's descent. This re-runs the comparison with today's pipeline.

**Method.** Seven templates, all clean under F37 (no shift-forced exact pair) and
with s2 >= 15: 17/15/15, 15/15/15, 17/16/15, 16/14/15, 16/16/15, 15/16/15,
16/16/16 (18/15/15 and 14/15/15 are forced). Each gets 49 `--fix-shifts` races
(campaign.py defaults) from: the template's best known spec, the 16 best folded
16/15/15 cores with the shifts swapped in, 16 CoreGen pairs (seed 92) and 16
uniform random odd pairs. Then F80's exact descent (up to 8 rounds) from each
template's 3 best race winners on distinct folded cores.

**Results** (before = best for the template in `explored32.csv` before this run):

| triple | before | race best | race median | descent best | spec |
|---|---:|---:|---:|---:|---|
| 16/15/15 | 0.09424 | | | (record) | `[16 c7032ab3 15 d1ca34d7 15]` |
| 17/15/15 | 0.11111 | **0.10516** | 0.1341 | 0.10516 | `[17 4c032ab3 15 9129cb27 15]` |
| 15/15/15 | 0.11277 | **0.10708** | 0.1410 | 0.10708 | `[15 43034cd3 15 b159b597 15]` |
| 17/16/15 | 0.13568 | 0.12881 | 0.1814 | **0.12036** | `[17 900daacb 16 0eb635a7 15]` |
| 16/14/15 | 0.14081 | 0.13298 | 0.1748 | **0.12861** | `[16 9a0272b3 14 15232517 15]` |
| 16/16/15 | 0.14024 | 0.14024 | 0.1824 | **0.13260** | `[16 c78daacb 16 ad7635a7 15]` |
| 16/16/16 | 0.15790 | 0.15028 | 0.1765 | **0.13944** | `[16 ffb9552b 16 daceb25d 16]` |
| 15/16/15 | 0.15074 | 0.14531 | 0.1808 | **0.14188** | `[15 6061ccd3 16 549735a3 15]` |

- **16/15/15 stays best by a wide margin.** The best other triple, 17/15/15, is
  0.0109 behind the record; every template got a new best, but none closes in.
- **The two near neighbours borrow 16/15/15 cores.** 17/15/15's best is the F91
  core 2ab3/cb27 (0.09901 at 16/15/15) with s0 moved to 17; its next are
  3535/34d7 (0.10718 after descent) and d2b3/34d7 (0.10918). 15/15/15's best is
  4cd3/b597. Generated and random starts never lead at these two triples, so
  good cores transfer across s0 +-1 but lose about 0.006-0.01.
- **Changing s1 or s2 costs much more** than changing s0: every s1 = 14 or 16
  template, and 16/16/16, ends above 0.120, and their race medians are 0.04
  worse than 17/15/15's.
- **Descents only help the weak templates.** At 17/15/15 and 15/15/15 the race
  winner is already a descent fixed point (0 of 3 improve the best; 3535/34d7 at
  17/15/15 does improve, 0.10916 to 0.10718). At the others descents take
  0.004-0.011 off, as F81/F82 saw for unpolished 16/15/15 cores.
- **Sub-0.10704 mixers:** 23 from the descents (all 17/15/15; races added none below it).
  `collect_explored32.py`: 672,915 exact specs (27,214 below 0.10704), up from
  667,629 (27,191).

**Takeaways.**
- F34's choice of 16/15/15 holds under exact races and descents; the other
  clean templates are not where the next record is. s1 = 15 seems essential.
- 17/15/15 is the only plausible second template; a c1 or c0 sweep there
  (F83/F91-style) would cost about 30 h for a template 0.011 behind.
- Limits: 49 races per template, 3 descents per template; the starts lean on
  16/15/15 cores, so a family native to another template could be missed.

### F93. The low-s2 frontier with today's pipeline: exact descents and one sign escape move every s2 = 12-14 point but the lowest; `[16 8d812ab3 15 138524d7 14]` = 0.12046 at max |corr| 0.1236, `[16 dcff2ab3 15 69b22d37 13]` = 0.13136 at 0.0347, `[16 2ff73335 15 c990b597 12]` = 0.14772 at 0.0127 (exact bias and BIC over 2^32; races are one run per seed)

2026-12-20/21. `analysis/frontier_races.py` (jobs, then `campaign.py run`, then
`descend`, `bic`, `summary`); results in `results/frontier_races/` (`campaign/`
race logs, `descents/<triple>/<tag>_<core>/` steps.csv and scores.csv.zst,
`bic.csv` = exact bias and BIC of every race winner, descent step and descent
spec below 0.135/0.140/0.160 at s2 = 14/13/12, 3,656 specs; `summary.txt`).
Races took 16 min, descents 7.2 h (60 descents), BIC 46 min.

**Why.** The README's low-|corr| points (s2 = 12-14) were last moved by F55/F60
on 2026-11-30, before F70's sign escape, F80's exact descent and the cores of
F82-F91. F92 saw descents take 0.004-0.011 off templates whose race winners were
never polished.

**Method.** At 16/15/14, 16/15/13 and 16/15/12, `--fix-shifts` races (campaign.py
defaults, seed 1, unconstrained bias) from the README frontier points at that s2
(2/1/4; they were also each template's best known bias), the 32 best folded
16/15/15 cores with s2 swapped in, and 8 CoreGen pairs (seed 93): 127 races.
Then F80's exact descent (up to 8 rounds) from each template's 4 best race
winners on distinct folded cores and from every frontier point, plus both sign
twins (-m0, -m1) of each endpoint. Everything descended was scored with
`mixlab exact --bic`; the frontier is the bias/max |corr| Pareto set of `bic.csv`.

**Results.** New frontier (all templates together; exact over 2^32):

| Mixer | Exact bias | max \|corr\| | Worst cell (in → j,k) | rms ×1000 | Came from | Replaces |
|---|---:|---:|---|---:|---|---|
| **`[16 8d812ab3 15 138524d7 14]`** | **0.12046** | 0.1236 | 26 → 4,18 | 4.38 | race from 16/15/15 core 28 (`c0432ab3/b4a1b597`) to `a3812ab3/f48524d7` 0.13132, then descent | `750732cb` 0.12931 / 0.1389 |
| `[16 dcff2ab3 15 d9322d37 13]` | 0.12641 | 0.0487 | 13 → 13,20 | 1.61 | descent of the F60 point `efbf2ab3/69b22d37` | `760f3553` 0.12990 / 0.0816 (s2 = 14) |
| **`[16 dcff2ab3 15 69b22d37 13]`** | **0.13136** | 0.0347 | 26 → 13,20 | 1.55 | same descent, first m0 step | `efbf2ab3` 0.13414 / 0.0347 |
| `[16 dcff2ab3 15 ad722d37 13]` | 0.13249 | 0.0252 | 16 → 7,20 | 1.21 | same descent's m1 scan | new point |
| **`[16 2ff73335 15 c990b597 12]`** | **0.14772** | 0.0127 | 4 → 8,20 | 0.59 | descent of the -m0 twin of `7008cccb/c990b597` | `7008cccb` 0.15083 / 0.0131, `f0094ccb/2e90b597` 0.16254 / 0.01305, `7470aaad` 0.20469 / 0.0124 |
| `[16 f0094ccb 15 c990b597 12]` | 0.15680 | 0.0115 | 7 → 1,20 | 0.56 | descent of F60's `f0094ccb/2e90b597` | new point |
| `[16 a408b335 15 c990b597 12]` | 0.16379 | 0.0101 | 7 → 1,20 | 0.56 | descent of the -m0 twin of `f0094ccb` | new point |
| `[16 f83cd553 15 9acb1ad9 12]` | 0.21218 | 0.0084 | 5 → 8,20 | 0.52 | unchanged (F54) | |

Exact biases: 0.12046473558461329, 0.1264121639170546, 0.13136251702629195,
0.1324899522068484, 0.14771879784186576, 0.15680322569280344,
0.16378887498722994. Also on the Pareto set but within 0.002 of a listed
point in |corr|: `[16 dcff2ab3 15 71b22d37 13]` 0.12881 / 0.0484 and
`[16 0c3f2ab3 15 8e4dd2c9 13]` 0.12949 / 0.0464 (from the -m1 twin's descent).
No spec has a shift-forced exact pair (`bic_exact_pairs` = 0 throughout).

- **Descents did the work, not races.** Races from the frontier points moved
  three of seven: `efbf2ab3` (0.13414 to 0.13109, now beaten by its own
  descent) and the two weakest s2 = 12 points (`7470aaad` 0.20469 to 0.20145,
  `f83cd553` 0.21218 to 0.20573, both at higher |corr| than the 0.0084 point,
  so neither is on the frontier); the other four were already race optima. Transplanted cores raced to 0.13132 / 0.14512 / 0.15624
  at best and generated cores never led (best 0.13407 / 0.15932 / 0.2088), as
  in F92. Descents then took 0.003-0.011 off: 0.0109 for the s2 = 14 core-28
  winner, 0.0047 (0.13109 to 0.12641) for the `efbf2ab3` race winner, and 0.0057 for `f0094ccb`.
- **The sign escape moved s2 = 12.** `7008cccb/c990b597` is a descent fixed
  point (0.15083, unchanged); its -m0 twin `8ff73335/c990b597` descends to
  0.14772 at a *lower* worst |corr| (0.0127 vs 0.0131). As at 16/15/15 (F70,
  F88), a sign flip reaches what races and high-half descents miss.
- **At s2 = 13 the bias/|corr| trade is steep inside one descent.** One
  descent from `efbf2ab3/69b22d37` gives four frontier points: m1 high halves
  alone trade 0.0252 → 0.0487 in |corr| for 0.1325 → 0.1264 in bias, all on
  core 2ab3/2d37.
- **s2 = 14 is now dominated below |corr| 0.12.** The old s2 = 14 point at
  0.0816 (`760f3553`, now 0.12939 after descent with m1 `c5b21a93`) is beaten
  by s2 = 13's 0.12641 at 0.0487. The only remaining s2 = 14 point is the new
  0.12046 at 0.1236, between s2 = 13 and the 16/15/15 floor of 0.333.
- **Sub-0.10704 mixers:** none (every s2 <= 14 mixer is above 0.120).
  `collect_explored32.py`: 677,947 exact specs (27,214 below 0.10704), up from
  672,915; the raw descent scores are committed as `.zst` and only `bic.csv`
  is collected.

**Takeaways.**
- The low-s2 frontier was under-polished, like the 16/15/15 cores below race
  rank 30 in F82. Race, descent, sign twin, descent is the pipeline that moves it.
- Limits: one race seed per start; descents only for 4 race winners per
  template plus the frontier points; only m0/m1 single sign flips; descents
  minimise bias with no |corr| cap, so the frontier below each point's |corr|
  is only what descents passed through. Each frontier start was descended twice
  (as a frontier point and as its own race winner), about 1/3 of the 7.2 h.
- Next, if wanted: a |corr|-capped descent (a `--max-bic-corr`-style filter in
  the harness) from these endpoints, and re-descending the new endpoints' sign
  twins until no twin improves.

### F94. Races and pinned descents inside the near-floor correlation classes at 16/15/15: F70's `[16 30fcd54d 15 d1ca34d7 15]` = 0.09600 at 0.3336 holds, but `[16 1f032acd 15 ce6a4697 15]` = 0.09924 at 0.3344 is a new second point and `[16 b7ff2aad 15 f3a4ce93 15]` = 0.10285 beats TheIronBorn's 0.10704 at the same max |corr|; 938 new sub-0.10704 mixers (exact bias and BIC over 2^32; races are one run per seed)

2026-12-21. `analysis/lowcorr_races.py` (jobs, then `campaign.py run`, then
`descend`, `good`, `bic`, `summary`), plus `byte2_search.M0_PIN`. Results in
`results/lowcorr_races/` (`campaign/` race logs, `descents/<m0 mod 2^18>_<m1 low16>/`
steps.csv and scores.csv.zst, `descents/good.csv` = every descent spec below
0.10704, `bic.csv` = exact BIC of 162 specs, `summary.txt`). Races took 24 min,
descents 1.7 h.

**Why.** At 16/15/15 the worst output-bit pair is set by the core class
(m0 mod 2^18, m1 mod 8; F52/F53), and no class is below 0.33328. The best
mixer near that floor, F70's `30fcd54d/d1ca34d7`, came from a sign scan; no
search had been run that stays inside the near-floor classes, and none of
F80-F91's descents could, because they move m0 bits 16-17 freely.

**Method.**
- Starts: the 100 best folded 16/15/15 cores (best bias in explored32), in all
  four sign orientations; for every core-scan class (F53's
  `16_15_15_j2_below040.csv`) with max |corr| <= 0.3345 that matches the
  oriented m0 low 16 bits and m1 low 3 bits, the core's best spec with signs
  applied and m0 bits 16-17 set to the class. 180 starts plus F70's point.
- Races: `--fix-shifts --max-core-corr 0.3345` (campaign.py defaults, seed 1).
  The filter is the harness's core-cell |corr| (`corescan::core_key`).
- Descents: F80's exact byte-2 descent with m0 bits 16-17 pinned
  (`byte2_search.M0_PIN`, so m0 mod 2^18 and m1 mod 8 never change), from the
  24 best race winners on distinct (m0 mod 2^18, m1 low 16) keys.
- Exact BIC of every race winner, descent step and descent spec below 0.0995.

**Results.** 168 of 181 races moved; the best is F70's point (4 starts from
the record's core, including its -m0 twin `38fcd54d`, all race to it). New
points on the low-|corr| frontier (exact over 2^32):

| Mixer | Exact bias | max \|corr\| | How found | Core's best known before (any \|corr\|) |
|---|---:|---:|---|---:|
| `[16 30fcd54d 15 d1ca34d7 15]` (F70) | 0.09600 | 0.33362 | unchanged | |
| **`[16 1f032acd 15 ce6a4697 15]`** | **0.09924** | 0.33435 | race from `8f0?2acd/4e6a4697` (all four bit-16-17 classes) | 0.10072 (`70fcd533/4e6a4697`) |
| `[16 0e3c2ab3 15 b4a1b597 15]` | 0.10022 | 0.33359 | pinned descent of a race winner (0.10342) | 0.10148 (`c0432ab3/b4a1b597`) |
| `[16 340c5553 15 38a735a3 15]` | 0.10262 | 0.33340 | race (known before) | |
| **`[16 b7ff2aad 15 f3a4ce93 15]`** | **0.10285** | 0.333374 | race | 0.10197 (`f7ff2aad/0c5b316d`) |
| `[16 e0fa2aab 15 71b22d37 15]` | 0.11322 | 0.33334 | descent step | |

Exact biases: 0.0992415307303246, 0.10021740507804708, 0.1026221169114693,
0.10284688803582326, 0.11321696943826923.

- **F70's point is the class optimum the search can find.** Four race starts
  in its class converge to it, and its pinned descent returns it unchanged.
- **`1f032acd/ce6a4697` replaces F65's `1300d52d/3cadcb47`** (0.10243 at
  0.33459) as the second low-|corr| point: lower bias and lower |corr|. It is
  also the best mixer known on core 2acd/4697 at *any* correlation (prior best
  0.10072), so the class filter steered a race to a point unconstrained races
  had missed.
- **TheIronBorn's `[16 21f0aaad 15 735a2d97 15]` (0.10704, max |corr|
  0.3333741) is now beaten at its own correlation**: `b7ff2aad/f3a4ce93` has
  0.3333740 and bias 0.10285, 0.0042 lower.
- Pinned descents improved 8 of 24 race winners (by up to 0.0033,
  `0300d54d/9129cb27` 0.10653 to 0.10323); the other 16 were already fixed points.
- The core-cell filter is a lower bound: 5 of the 162 BIC-scored specs have a
  worst pair above the cap (up to 0.448) from another cell, so every table
  entry above is checked by exact BIC, not by the filter.
- **Sub-0.10704 mixers: 938 new.** 73 race winners and 1,471 descent specs
  are below 0.10704. `collect_explored32.py`: 679,504 exact specs (28,152
  below 0.10704), up from 677,947 (27,214).

**Takeaways.**
- At the floor the record's core still wins; no other near-floor class comes
  within 0.003 of 0.09600.
- Searching inside a correlation class finds good mixers that free searches
  miss (2acd/4697, 2ab3/b597): the constraint changes which basins a race
  falls into, not only which ones it may keep.
- Limits: one race seed per start; descents only from the 24 best winners;
  cores below rank 100 not tried; class cap 0.3345.

## 3. Threats to validity (please check)
1. **Single runs.** The racing-versus-old comparison (F8) and the family runs
   (F9) are one seed each. The search improvements are exact values, but the
   claim that racing is *better than* the old search is n = 1.
2. **Racing statistics.**
   - The historical runs used about 10 sequential looks per candidate at z = 3 with no peeking
     correction. Many false "worse" drops of truly better neighbours are
     possible across about 1,000 candidates per run.
   - The noise law assumes the N table entries are roughly independent;
     entries are in fact correlated, as F3 shows. (F13: empirically calibrated
     anyway, sd of standardized error 1.02–1.08, with zero false drops at the
     adjusted threshold over 48 truth-labelled races.)
   - Acceptance is first-improvement, not best-improvement.
3. **Neighbourhood bias.** Only 1–3-bit multiplier flips and ±1 shifts.
   "Local optimum" claims (the record, d303) are relative to this move set
   and to a random subset of about 1,000 moves. *(2026-11-21, F20: the
   record's full radius-2 neighbourhood under single-bit flips and ±1 shifts
   is now checked exhaustively; none is better. 2026-11-26, F44: the current
   best's radius-3 neighbourhood (52,601 configs) is checked; none is better.)*
4. **Novelty of F9**: searched all hash-prospector issues and the web
   (2026-11-20; see F9); forks and private code are not covered.
5. **Bias is not overall quality.** hash-prospector issue #28 notes the
   lowest-bias function is not always best on PractRand or RRC.
   *(Partly addressed 2026-11-21 to 11-27: PractRand 0.96 is built with
   MSVC (`results/practrand32/README.md`). F21 and F26 were run on the
   bit-reversed counter, and nine two-round and three three-round mixers on
   five input streams. It bears out #28: `lowbias32` (bias 0.1735) has
   fewer `FAIL` rows at 512 MiB than the F30 record (38 against 45), and
   the three-round mixers cannot be told apart.)* Still open: Evensen's full
   RRC protocol, the F52 low-correlation frontier mixers, and the fact that
   `FAIL` counts are not a calibrated scale.
6. ~~**BIC is sampled at 2^16** with a fixed seed.~~ Resolved by F15:
   5 seeds at 2^20; the identical worst entries are structural.
7. **The F6 projection maps are ad hoc.** A better map (for example, one
   preserving the multiplier's spectral properties) is not excluded.

## 4. Questions for reviewers
- Is the noise law in F7 derived and applied correctly? Are the sequential
  z-tests in `racing.rs` sound enough, or should they use an
  always-valid / alpha-spending boundary?
- Is the novelty claim in F9 correct? Are there published 2-round 32-bit
  constants between 0.1070 and 0.1153 outside the 21f0aaad lineage?
- ~~Does the F3 derivation hold for all shift triples, including s1 ≥ s0?~~
  Answered by F37/F39: the general rule covers every shift list.
- Is F5's conclusion (no Markov-style model can predict 2-round bias)
  overstated, given that only two mixers were ablated?

## 5. Desired next steps (in priority order)

**Revised priority:** validate false-elimination rates with exact truths and
multiple seeds, rerun affected statistical comparisons, then compare
unrestricted, fixed-low-bit and larger-move searches at equal wall time.
The ideas below are experimental options, not established improvements.

1. **Test the low-bit-core hypothesis (F10).**
   - Fix the low 16 bits of both multipliers to the record's / 7870aaad's
     values and race over the high bits plus the shifts.
   - Re-run BIC with several seeds at 2^20.
   - If the core holds, fixing both low 16-bit portions leaves 2^32 multiplier
     combinations at fixed shifts. This restriction may also exclude better mixers.
2. **Continue the 7870aaad run.** It was still improving at iteration 25.
   Then try larger moves: combined shift and multiplier moves, and
   4–6-bit flips.
3. **Harden the racing statistics.**
   - Validate the new within-race Gaussian multiple-look adjustment; it is
     approximate and does not give a search-wide error guarantee.
   - Switch to best-improvement within a race.
   - Repeat the racing-versus-old comparison over about 5 seeds to turn F8's
     comparison into a solid claim.
4. ~~**Independent quality check of the new constants.** Build PractRand,
   then run RRC-style tests against the record and lowbias32.~~ Done with
   PractRand 0.96 (MSVC build, `analysis/run_practrand.py`): counter,
   rotated, reversed, complemented and Weyl streams for the leading 2- and
   3-round mixers, `results/practrand32/README.md`. Remaining: the F52
   frontier mixers (does a lower worst-pair |corr| mean fewer failures?) and
   Evensen's full RRC protocol.
5. **64-bit racing search** with fresh-sample verification at 2^32.
   - It costs hours per run, and 2-round bias is near the measurement floor
     (F2, F7), so first decide whether bias is still the right objective at
     64 bits.
   - The alternative is to target 3-round mixers on structured-input and BIC
     metrics.
6. ~~Spectral-test features~~: done as F17 (spectral seeds do not help at
   32 bits). ~~NAF-weight features~~: done as F71 -- the signed NAF weight
   and the longest run of the low-16 core predict controlled core quality
   (10-fold CV R2 0.77). F72 turned this into a constructive generator
   (`analysis/core_gen.py`, c0 = sum +-4^i, c1 shape `w7:14`). Next: seed
   races from generated cores far from 2ab3/34d7 and compare them at equal
   budget against F62's rule-built cores.

**Crossover variations to try later (noted 2026-11-21, after F21).** The 7
extra gen-1 races and generation 2 are done (F22).
1. **Finer crossover.**
   - Swap 16-bit halves: one parent's core with another's high half.
   - Uniform bit crossover over the bits where the parents differ.
   - F16 says core swaps usually score worse before racing, but racing
     rescued gen 1's 8th-ranked start.
2. **Other shift templates.**
   - So far every cross used 16/15/15. Cross families on 15/15/15,
     16/14/15 and 17/15/15.
   - Also try crossing across templates: m0 and m1 come from different
     templates, and the shifts from either parent.
3. **Pattern mining** (TheIronBorn's term).
   - Find bit patterns shared by elite mixers, such as the `?35a2d97` m1
     top nibble and m0 low bytes …3335 / …32d3.
   - Seed children that keep a pattern and randomise the rest.
4. **An automated memetic loop.**
   - A population of about 20 that spans many core pairs.
   - Each generation: cross, screen at 2^26, exact top-k, race the best few
     with shorter races (patience 3), and replace the weakest members.
   - Run it as pausable chunks through `campaign.py`'s lock, PAUSE/STOP and
     resume machinery.
5. **Radius-3 check of the new record.** About 45,000 candidates,
   roughly 7–8 h of racing. It is a check rather than a likely improvement.
6. **Several race seeds per child.** The gen-1 winner came from one seed;
   repeat its race with 2–3 seeds to measure how much is luck.

**Status 2026-11-21 (afternoon):** F21: crossover generation 1 found
`[16 9c013335 15 335a2d97 15]` = 0.10207, a new best known 2-round 32-bit
xmx and a radius-2 optimum. Next: generation 2 with the new winners as
parents, more race seeds per child, and a PractRand / issue-#12-metric check
of the new constant before announcing it anywhere.

**Status 2026-11-21:** F20 is done. The record is a radius-2 optimum, and a
crossover child raced to 0.10882. The most promising open item is
*generational crossover*: cross the campaign's family winners (including
0.10882), screen, race the best few genuine crosses, and repeat. The
pausable campaign (F18/F19 follow-up) is at 30 of 94 jobs.

**Status 2026-11-20 (evening):** BIC-constrained search (F18) and the
other-core races (F19) are done. Open next: repeat F18/F19 over more seeds,
map the bias/BIC frontier at more constraint levels, and run a top-bit/negation
sweep (F14) from the new winners.

**Status 2026-11-20:** prior-art search (F9), refs rerun (F2), BIC at 2^20
(F15), core controls (F16) and the seed-search run (F17) are done. Items
2, 3, 5 and the PractRand check (4) remain.

## 6. State of the repository
- Each findings section is committed together with the work it describes;
  `git log` is the authoritative record. Commit subjects cite the F-numbers
  above.

