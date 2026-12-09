# Lean proofs: shift-forced bit dependence

Machine-checked proofs of the "Shift-forced structure" section of `paper/mixers.tex`
(Lean 4.36.0 + Mathlib v4.36.0).

```
lake exe cache get   # prebuilt Mathlib
lake build
```

| Paper | Lean (`BitDependence/ShiftForced.lean`) |
|---|---|
| Lemma `lem:mult` (odd multiplication preserves the lowest difference) | `lowestBit_mul` |
| Lemma `lem:xs` (a middle xorshift lowers it by its shift) | `lowestBit_xs` |
| Eq. `eq:final` (inverting the last xorshift near the top) | `getLsbD_eq_xor_of_xs` |
| Iterated Eq. `eq:final` (`y_j = o_j ⊕ o_{j+s} ⊕ …`) | `getLsbD_eq_xorSpaced` |
| Forced parities, any input mask (`sec:parity`) | `forced_parity`, `forced_parity_mask` |
| Theorem `thm:forced` (shift-forced output pairs) | `shift_forced_pairs` |
| Corollary `cor:clean` | `clean32_iff` (any width: `clean_iff`), `predicts_canonical_pair` |
| Templates with no forced parity: `s0 ≤ s1`, `s0 + s1 ≥ n` | `parityFree_iff` |

`BitDependence/Examples.lean` checks the paper's concrete cases for every input and
every choice of odd multipliers: the 0⊕15⊕30 parity of template 16/15/15, the
(0, 16) pair of `lowbias32` and `fmix32`, and `triple32`'s two-bit mask {14, 31}
(bits 4⊕18 never flip, 5⊕19 always flip), plus single-bit cleanness of `triple32`'s
schedule.

Not formalised: the Pearson ±1 remark (immediate once the flip indicators always agree
or always disagree), the completeness evidence, the template counts, and the
linear-layer/autocorrelation remark.

`shift_forced_pairs` drops the paper's side condition `c < j + s_k`, which only
excludes pairs where one flip indicator is constant.
