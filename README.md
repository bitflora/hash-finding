# Best Hashes

## Current best two-round 32-bit hash
`[16 c7032ab3 15 d1ca34d7 15]`

`x ^= x >> 16; x *= 0xc7032ab3; x ^= x >> 15; x *= 0xd1ca34d7; x ^= x >> 15`.

Avalanche bias: **0.09423718413467064**

(FINDINGS F70. It is F61's m0 with m1 negated: `d1ca34d7 = -2e35cb29`, which
beats F61's `[16 c7032ab3 15 2e35cb29 15]` = 0.09601662154314489 by 0.00178.
The best low-correlation mixer is `[16 30fcd54d 15 d1ca34d7 15]` =
**0.09600395938603984** at max |corr| 0.3336, only 0.00034 above the
16/15/15 floor of 0.33328 (F70). By bias the runners-up are F82's
`[16 90ff3535 15 a6ca34d7 15]` = 0.09539213365447897, F84's
`[16 a30332cb 15 385735a3 15]` = 0.09586902436619069, then the low-correlation
mixer, F61, F83's `[16 230332cb 15 c7a8ca5d 15]` = 0.09682975931880677, F66's
`[16 d3fcccd3 15 d159b597 15]` = 0.09714037910919636 and F65's
`[16 bf0332d3 15 b159b597 15]` = 0.09850600728469938.)

### Low-correlation two-round 32-bit frontier

The record's worst output-bit pair has exact single-bit correlation 0.666 (F61's: 0.627),
but the bias runner-up `[16 30fcd54d 15 d1ca34d7 15]` sits at 0.3336, within
0.0004 of the 0.33328 floor (F70). At 15/15/15, 16/15/15 and 17/15/15 no mixer
can go below 0.33328: an exhaustive scan of every low-bit core shows the
(2, 17) pair never does (F53). Earlier low-correlation frontier points showed
a steep cost; the new point removes most of it:

| Mixer | Exact bias | Max \|corr\| |
|---|---:|---:|
| `[16 c7032ab3 15 d1ca34d7 15]` (record) | 0.09424 | 0.6664 |
| `[16 30fcd54d 15 d1ca34d7 15]` (low-corr record) | 0.09600 | 0.3336 |
| `[16 c7032ab3 15 2e35cb29 15]` (F61) | 0.09602 | 0.6266 |
| `[16 d3fcccd3 15 d159b597 15]` (F66) | 0.09714 | 0.6002 |
| `[16 bf0332d3 15 b159b597 15]` (F65) | 0.09851 | 0.6029 |
| `[16 4b0332d3 15 549a3597 15]` (F30) | 0.09873 | 0.6029 |
| `[16 9c013335 15 335a2d97 15]` | 0.10207 | 0.4000 |
| `[16 1f032acd 15 ce6a4697 15]` (F94) | 0.09924 | 0.3344 |
| `[16 0e3c2ab3 15 b4a1b597 15]` (F94) | 0.10022 | 0.33359 |
| `[16 b7ff2aad 15 f3a4ce93 15]` (F94) | 0.10285 | 0.33337 |
| `[16 21f0aaad 15 735a2d97 15]` (TheIronBorn) | 0.10704 | 0.33337 |
| `[16 8d812ab3 15 138524d7 14]` (F93) | 0.12046 | 0.1236 |
| `[16 dcff2ab3 15 d9322d37 13]` (F93) | 0.12641 | 0.0487 |
| `[16 dcff2ab3 15 69b22d37 13]` (F93) | 0.13136 | 0.0347 |
| `[16 dcff2ab3 15 ad722d37 13]` (F93) | 0.13249 | 0.0252 |
| `[16 2ff73335 15 c990b597 12]` (F93) | 0.14772 | 0.0127 |
| `[16 f0094ccb 15 c990b597 12]` (F93) | 0.15680 | 0.0115 |
| `[16 a408b335 15 c990b597 12]` (F93) | 0.16379 | 0.0101 |
| `[16 f83cd553 15 9acb1ad9 12]` | 0.21218 | 0.0084 |

(F94 searched inside the near-floor correlation classes: the low-corr record
holds, 1f03/ce6a replaces F65's 1300d52d (0.10243 / 0.3346), and b7ff/f3a4
beats TheIronBorn's mixer by 0.0042 at the same max |corr|.
F93 moved every s2 = 12-14 point but the last by exact descents of race
winners and, at s2 = 12, of a sign twin; the s2 = 14 point at 0.0816 is now
dominated by s2 = 13. F60 had moved them by racing the race ends again.
F65's bf03 ties F30's worst pair to 7 digits, 0.60294 for both;
F66's d3fc is below both at lower bias.)


## Current best three-round 32-bit hash
`[17 88bb3153 13 238e8679 17 7da6b66b 17]`

Avalanche bias: **0.019134091125396723**

(FINDINGS F50; [campaign results](results/triple32_memetic/README.md). F86: an exact
coordinate-wise optimum over each multiplier's 65,536 high halves. Next best basins:
`[18 1daac69b 10 404c9af9 15 0edd44d9 15]` = 0.019413959491382860 and
`[16 914ccd2d 13 23ce8271 17 9e9b4995 17]` = 0.019441614464832592.)


## Current best two-round 64-bit hash
`[32 029da1728ce6d4b3 28 c6a870c3a6ac8a33 27]`

`x ^= x >> 32; x *= 0x029da1728ce6d4b3; x ^= x >> 28; x *= 0xc6a870c3a6ac8a33; x ^= x >> 27`.

Avalanche bias: **0.000570** (sampled, 2^42 inputs: debiased mean square
3.25e-13 ± 0.10e-13; 0.000556 at 2^40; FINDINGS F64)

Its worst output-bit pair has |corr| 0.021 (BIC at 2^20), it has no
shift-forced pair (F58), and PractRand finds no FAIL to 4 GiB on the
counter, rotated, complemented and Weyl streams. Like every two-round 64-bit
mixer tested, it fails BRank on the bit-reversed counter at 1 MiB (F63).
It came from a search over low 32-bit "cores", which at 64 bits fix both
the bias floor and the worst BIC pair (F64).

At 64 bits the bias can only be sampled. Scores here use 2^40 (or 2^42)
random inputs on the GPU (`mixlab sample --bits 64 --samples p40`), a
standard error of about 5% (2.5%) of the mean square.

| Mixer | Bias (2^40) | Max \|corr\| (BIC 2^20) |
|---|---:|---:|
| `[32 029da1728ce6d4b3 28 c6a870c3a6ac8a33 27]` (best) | 0.00056 (0.00057 at 2^42) | 0.021 |
| `[32 413251bf7e55a2a5 28 97bed43899454723 28]` | 0.00059 | 0.074 |
| `[32 a03cd8427494b58d 28 6caaec433cba5365 27]` | 0.00062 (0.00067 at 2^42) | 0.027 |
| `[32 ed28512f362b0ab5 28 7a62d6b836947145 28]` (F59) | 0.00065 (0.00064 at 2^42) | 0.116 |
| `[32 23bc9bca8db54b53 28 fe375f5ae4b95717 27]` (F59) | 0.00070 (0.00072 at 2^42) | 0.030 |
| `[32 c94eec5ca1662659 27 6fb88d3dc4d5c9db 27]` (F59) | 0.00082 | 0.023 |
| `[32 ff51afd7ed558ccd 28 c4ceb9fe1a85ec53 27]` (fmix64's multipliers) | 0.00117 | 0.016 |
| SplitMix64 / Stafford Mix13 `[30 bf58476d1ce4e5b9 27 94d049bb133111eb 31]` | 0.00158 | 1.0 (forced pair) |
| moremur `[27 3c79ac492ba7b653 33 1c69b3f74ac4ae35 27]` | 0.0130 | 0.036 |
| MurmurHash3 fmix64 `[33 ff51afd7ed558ccd 33 c4ceb9fe1a85ec53 33]` | 0.0190 | 0.96 |

[PractRand results](results/practrand64/README.md).


## Current best 16-bit hash

TheIronBorn's record for 8/7/9 is undefeated and will forever be undefeated. This project searched that space exhaustively.

`[8 a3d3 7 4b2d 9]`

`x ^= x>>8; x *= a3d3; x ^= x>>7; x *= 4b2d; x ^= x>>9`

Avalance bias: **7.25294**

If there is a better mixer for 16 bits, it is outside of these triples, which were also searched exhaustively:
- 8/7/9
- 8/7/7
- 6/7/9
- 7/7/8
- 9/7/7
- 9/6/8
- 7/7/7
- 7/7/9
- 9/7/9
- 8/7/8
- 9/7/8
- 8/6/8
- 7/6/8


# Intro

This is a scratchpad for finding better integer hash functions, currently
targeting lowbias32(). At the time of this writing, well over 100 new functions
improving on the previous state of the art have been found.

See https://github.com/skeeto/hash-prospector/issues/19#issuecomment-7090221712
for discussion on the progress.


# Mixing functions for hashing and PRNGs

Searching for better constants in integer "finalizers" — the multiply-xorshift
mixers used by hash tables and random number generators — judged primarily by
avalanche bias, with additional statistical yardsticks.

- `FINDINGS.md` — numbered findings (F1, F2, …) with evidence; the main writeup
- `sources.md` — annotated bibliography
- `plan.md` — research plan and experiment log
- `harness/` — Rust evaluation and search tool (`mixlab`); see `harness/README.md`
- `results/`, `analysis/` — raw results and analysis scripts
  (`results/REVIEW_STATUS.md` tracks the status of saved experiments)
- `results/explored32/` — every exactly scored 2-round 32-bit mixer, one CSV
  per 0.01 bias band (`explored32_0.30plus.csv` holds the tail), rebuilt by
  `analysis/collect_explored32.py`; read all bands with `analysis/explored32_io.py`
- [PractRand comparison](results/practrand32/README.md) — structured-counter tests
  of the leading 32-bit mixers and published references
- `viz/` — `explorer.html`, an interactive browser for the explored 32-bit
  mixers (`explored32.json`), and `constellation32.html`, a soft map of every
  exact `[16 x 15 y 15]` low-16-bit core coloured by its best bias
  (`constellation32.json`, built by `analysis/make_constellation32.py`;
  `python analysis/collect_explored32.py --json` rebuilds both data files)

## Three-round 32-bit research

The [triple32 memetic search](results/triple32_memetic/README.md) has its own
seed list, exact leaderboard, and reproduction commands.

## Building and running

Needs a Rust toolchain. The release build uses `target-cpu=native`
(`harness/.cargo/config.toml`), so build on the machine you run it on.

```sh
cd harness
cargo build --release
cargo test --release
# exact 32-bit avalanche bias of a two-round mixer
target/release/mixlab eval --bits 32 --spec "[16 b20332d3 15 549a3597 15]" --exact
```

The shell scripts in `analysis/` run under `bash` and change to the directory
they need, so they can be started from anywhere. The Python scripts need
Python 3. `viz/explorer.html` loads its data with `fetch`, so serve `viz/`
over HTTP (for example `python -m http.server`) rather than opening the file
directly.

## Plain-language primer

### What a mixer is for
Computers constantly need to turn a predictable number (1, 2, 3, … or a
memory address, or a user ID) into something that *looks* random — to spread
items evenly across a hash table, or to make random numbers from a simple
counter. A **mixer** is a tiny recipe that scrambles a number's bits so that
similar inputs give wildly different outputs.

### The recipe
A typical mixer alternates two cheap steps:

- **Xorshift** — `x ^= x >> s`: copy the number shifted right by `s` places
  onto itself. This moves information from high bits *down* into low bits.
- **Multiply by a large odd constant** — `x *= C`: in a multiplication, each
  bit influences every bit *above* it, so information flows *up*.

Do "shift, multiply, shift, multiply, shift" and every input bit ends up
influencing every output bit. Both steps are reversible (odd multipliers have
inverses; xorshift can be undone), so the whole mixer is a **permutation** —
no two inputs ever collide. The only free choices are the shift amounts and the
multipliers. Those "magic numbers" are what this research hunts for. Example
(lowbias32, from hash-prospector):

```c
x ^= x >> 16; x *= 0x7feb352d;
x ^= x >> 15; x *= 0x846ca68b;
x ^= x >> 16;
```

### How quality is judged: avalanche
Flip one bit of the input. In an ideal mixer, every output bit then flips
exactly half the time, like a fair coin. (This is the *Strict Avalanche
Criterion*, Webster & Tavares 1985.) Build a 32×32 table: entry (i, j) is how
often flipping input bit *i* flips output bit *j*. Measure how far each entry
strays from 50%, combine those into one **bias** score — lower is better.

Even a perfectly random scrambler scores about **0.02** on 32 bits purely from
chance, so that is the floor. Measured results: MurmurHash3's finalizer ≈ 0.264,
lowbias32 ≈ 0.174, the best known 2-round ≈ 0.107, and the 3-round `triple32` ≈
0.021, which is essentially at the floor.

### Why it's hard
- **Huge search space.** About 2³¹ choices per 32-bit multiplier, 2⁶³ per
  64-bit one, times the shift choices. You can't try everything.
- **Noise at 64 bits.** At 32 bits you can test *all* 4 billion inputs exactly
  in seconds. At 64 bits you can only sample, so scores are noisy, and noise can
  make a mediocre candidate look like a winner unless you're statistically
  careful.
- **One number isn't enough.** A good bias score doesn't guarantee the output
  passes tough randomness suites (PractRand), especially on structured inputs
  like counters. Multiple yardsticks are needed.

### Why it matters
These functions run trillions of times a day inside Java (SplitMix), Zig,
Rust crates, game engines and databases. A better constant costs nothing to
adopt — same speed, better quality — which is why improvements spread fast.

### What's new about this project's angle
Prior work is almost entirely black-box search. This project uses two other
approaches:
1. Study *small* mixers, where any constant can be scored exactly, to learn
   **what makes a multiplier good**. Then use that to guide searches at 32 and
   64 bits, where the 64-bit space in particular is barely mapped.
2. Borrow tools from cryptanalysis (bit-dependency structure, carry-chain
   differentials, linear correlations) to *predict* quality instead of only
   measuring it.

## Structural parity relation in 2-round mixers

Let the shifts be `s0, s1, s2`. The XOR of output bits
`{0, s2, 2*s2, ...}` recovers bit 0 immediately before the last xorshift.
For any odd multipliers, this parity always flips under:

- input bit `s1`, **provided `s1 < s0`**;
- input bit `s0+s1`, whenever that bit is inside the word;
- more generally, the input difference obtained by applying the inverse of
  the first xorshift to `1 << s1`. This may involve multiple input bits.

An odd multiply is triangular in the input bits and preserves bit 0.
Flipping only intermediate bit `s1` flips bit `s1` of the first product,
without changing lower bits. The middle xorshift therefore flips bit 0,
which the second multiply preserves.

The earlier unconditional single-bit claim was false: for the 8-bit mixer
`[2 03 3 05 4]`, flipping input bit 3 fails to flip the parity of output bits
0 and 4 on 192 of 256 inputs. Exhaustive small-width regression tests now
cover both the corrected conditions and this counterexample.

SAC cannot detect all such parity relations. When the output parity contains
two bits and a single input flip triggers it, BIC can expose it. This is a
structural limitation, not a universal proof that two-round generators are
unsuitable or that three rounds are sufficient. Stream quality needs separate
testing.

## Reference measurements (`results/refs_corrected.txt`)

The 32-bit and 16-bit figures are exact and match the published values to 17
digits. The 64-bit figures use 2³⁰ random inputs (seed 1) and were rerun on
2026-11-20 with the corrected pooled estimator. Their column is the signed
mean square ms ± approximate SE, in units of 10⁻¹¹; the score-scale bias
cannot carry a symmetric error bar near zero. "BIC max|z|" should be about 4.5–5 for an ideal mixer; 256
means a perfectly correlated output-bit pair.

| Width | Function | Rounds | Bias (64-bit: ms ×10⁻¹¹) | BIC max\|z\| | Source |
|---|---|---|---|---|---|
| 32 | prospector32 | 2 | 0.34968 | 256 | hash-prospector |
| 32 | Murmur3 fmix32 | 2 | 0.26399 | 256 | MurmurHash3 |
| 32 | lowbias32 | 2 | 0.17353 | 256 | hash-prospector |
| 32 | TheIronBorn `[16 21f0aaad 15 d35a2d97 15]` | 2 | 0.10760 | 87 | hash-prospector #19 |
| 32 | TheIronBorn `[16 21f0aaad 15 735a2d97 15]` (previous record) | 2 | 0.10704 | 87 | hash-prospector #19 |
| 32 | **this project `[16 9c013335 15 335a2d97 15]`** (best balanced, F21) | 2 | 0.10207 | 102 | FINDINGS F21 |
| 32 | this project `[16 b20332d3 15 d21a3597 15]` (F23) | 2 | 0.10091 | 154 | FINDINGS F23 |
| 32 | this project `[16 b20332d3 15 549a3597 15]` (F25; best issue-#12) | 2 | 0.10076 | 154 | FINDINGS F25 |
| 32 | this project `[16 e00332d3 15 549a3597 15]` (F26) | 2 | 0.09967 | 154 | FINDINGS F26 |
| 32 | **this project `[16 cb0332d3 15 549a3597 15]`** (best bias, worse BIC; F29) | 2 | 0.09908 | 154 | FINDINGS F29 |
| 32 | triple32 | 3 | 0.02089 | 4.0 | hash-prospector |
| 64 | Murmur3 fmix64 | 2 | 33.5 ± 2.7 (bias 0.0183) | 247 | MurmurHash3 |
| 64 | Moremur | 2 | 19.2 ± 2.0 (bias 0.0139) | 9.2 | Evensen 2019 |
| 64 | NASAM | 2 + rotations | 0.6 ± 2.1 | 4.6 | Evensen 2020 |
| 64 | Stafford Mix13 (SplitMix64) | 2 | 2.3 ± 2.1 | 256 | Stafford 2011 |
| 64 | rrmxmx | 2 + rotations | −1.0 ± 2.2 | 57 | Evensen 2018 |
| 64 | mx3 | 3 | 0.04 ± 2.0 | 4.5 | Maiga |

Only fmix64 (z = 12.4) and Moremur (z = 9.7) are measurably biased; the
other four are consistent with zero, so sampled bias cannot rank them.
See `results/REVIEW_STATUS.md` for the status of saved experiments.
