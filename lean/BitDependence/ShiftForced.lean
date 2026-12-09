import Mathlib

/-!
# Shift-forced structure in xmx mixers

Machine-checked versions of the results in Section "Shift-forced structure"
(`sec:structure`, `sec:parity`) of `paper/mixers.tex`.

Words are `BitVec n`; bit 0 is the least significant (`getLsbD 0`).
A difference between two words is their XOR, so "`a` and `b` first differ at
bit `t`" is `LowestBit (a ^^^ b) t`.

* `lowestBit_mul`            — Lemma `lem:mult` (odd multiplication preserves the lowest difference)
* `lowestBit_xs`             — Lemma `lem:xs` (a middle xorshift lowers it by its shift)
* `getLsbD_eq_xor_of_xs`     — Eq. `eq:final` (inverting the last xorshift near the top)
* `getLsbD_eq_xorSpaced`     — iterated Eq. `eq:final` (`y_j = o_j ⊕ o_{j+s} ⊕ o_{j+2s} ⊕ …`)
* `forced_parity`            — forced output parities (Section `sec:parity`), for any input mask
* `shift_forced_pairs`       — Theorem `thm:forced` (single-bit input flips)
* `clean_iff`, `clean32_iff` — Corollary `cor:clean`
* `parityFree_iff`           — the "no forced parity of any weight" template characterisation
-/

namespace BitDependence

variable {n : Nat}

/-! ## Basic operations -/

/-- The xorshift step `x ↦ x ⊕ (x >> s)`. -/
def xs (s : Nat) (x : BitVec n) : BitVec n := x ^^^ (x >>> s)

theorem getLsbD_xs (s : Nat) (x : BitVec n) (j : Nat) :
    (xs s x).getLsbD j = (x.getLsbD j ^^ x.getLsbD (s + j)) := by
  simp [xs, BitVec.getLsbD_xor, BitVec.getLsbD_ushiftRight]

/-- The xorshift is linear over XOR. -/
theorem xs_xor (s : Nat) (x y : BitVec n) : xs s (x ^^^ y) = xs s x ^^^ xs s y := by
  apply BitVec.eq_of_getLsbD_eq
  intro j _
  simp only [getLsbD_xs, BitVec.getLsbD_xor]
  cases x.getLsbD j <;> cases y.getLsbD j <;> cases x.getLsbD (s + j) <;>
    cases y.getLsbD (s + j) <;> rfl

/-- Flipping the mask `d` before a xorshift flips `xs s d` after it. -/
theorem xs_flip (s : Nat) (x d : BitVec n) : xs s x ^^^ xs s (x ^^^ d) = xs s d := by
  rw [xs_xor, ← BitVec.xor_assoc, BitVec.xor_self, BitVec.zero_xor]

/-! ## Lowest differences -/

/-- `t` is the lowest set bit of `d`. For `d = a ^^^ b` this says that `a` and `b`
agree on bits `0, …, t-1` and differ at bit `t`. -/
def LowestBit (d : BitVec n) (t : Nat) : Prop :=
  (∀ j < t, d.getLsbD j = false) ∧ d.getLsbD t = true

theorem LowestBit.lt {d : BitVec n} {t : Nat} (h : LowestBit d t) : t < n := by
  by_contra h'
  have := BitVec.getLsbD_of_ge d t (by omega)
  rw [h.2] at this
  exact Bool.noConfusion this

/-- Agreement on bits below `t` is congruence modulo `2^t`. -/
theorem lowZero_iff_mod {a b : BitVec n} {t : Nat} :
    (∀ j < t, (a ^^^ b).getLsbD j = false) ↔ a.toNat % 2 ^ t = b.toNat % 2 ^ t := by
  constructor
  · intro h
    apply Nat.eq_of_testBit_eq
    intro i
    simp only [Nat.testBit_mod_two_pow]
    by_cases hi : i < t
    · have := h i hi
      rw [BitVec.getLsbD_xor] at this
      have hab : a.getLsbD i = b.getLsbD i := by
        revert this; cases a.getLsbD i <;> cases b.getLsbD i <;> simp
      simp [hi, BitVec.testBit_toNat, hab]
    · simp [hi]
  · intro h j hj
    have := congrArg (fun v => v.testBit j) h
    simp only [Nat.testBit_mod_two_pow, hj, decide_true, Bool.true_and,
      BitVec.testBit_toNat] at this
    rw [BitVec.getLsbD_xor, this, Bool.xor_self]

/-- Multiplication by an odd constant is a bijection modulo every `2^t`, `t ≤ n`. -/
theorem mul_mod_iff {m a b : BitVec n} (hm : m.toNat % 2 = 1) {t : Nat} (ht : t ≤ n) :
    (m * a).toNat % 2 ^ t = (m * b).toNat % 2 ^ t ↔ a.toNat % 2 ^ t = b.toNat % 2 ^ t := by
  have hd : 2 ^ t ∣ 2 ^ n := Nat.pow_dvd_pow 2 ht
  simp only [BitVec.toNat_mul, Nat.mod_mod_of_dvd _ hd]
  have hc : Nat.Coprime (2 ^ t) m.toNat :=
    Nat.Coprime.pow_left _ (Nat.coprime_two_left.mpr (Nat.odd_iff.mpr hm))
  exact ⟨fun h => Nat.ModEq.cancel_left_of_coprime hc h, fun h => Nat.ModEq.mul_left _ h⟩

/-- **Lemma `lem:mult`.** If `a` and `b` first differ at bit `t` and `m` is odd,
then `m a` and `m b` first differ at bit `t`. -/
theorem lowestBit_mul {m a b : BitVec n} (hm : m.toNat % 2 = 1) {t : Nat}
    (h : LowestBit (a ^^^ b) t) : LowestBit (m * a ^^^ m * b) t := by
  have htn := h.lt
  have hlow : ∀ j < t, (m * a ^^^ m * b).getLsbD j = false :=
    lowZero_iff_mod.mpr ((mul_mod_iff hm htn.le).mpr (lowZero_iff_mod.mp h.1))
  refine ⟨hlow, ?_⟩
  by_contra hne
  have hne : (m * a ^^^ m * b).getLsbD t = false := by simpa using hne
  have h1 : ∀ j < t + 1, (m * a ^^^ m * b).getLsbD j = false := by
    intro j hj
    rcases Nat.lt_or_eq_of_le (Nat.le_of_lt_succ hj) with hj | rfl
    · exact hlow j hj
    · exact hne
  have h2 := lowZero_iff_mod.mpr
    ((mul_mod_iff hm (by omega)).mp (lowZero_iff_mod.mp h1)) t (Nat.lt_succ_self t)
  simp [h.2] at h2

/-- **Lemma `lem:xs`.** If the difference `d` has lowest bit `c` and `1 ≤ s ≤ c`,
then after a xorshift by `s` the lowest bit of the difference is `c - s`. -/
theorem lowestBit_xs {d : BitVec n} {c s : Nat} (h : LowestBit d c) (hs1 : 1 ≤ s)
    (hsc : s ≤ c) : LowestBit (xs s d) (c - s) := by
  refine ⟨fun j hj => ?_, ?_⟩
  · rw [getLsbD_xs, h.1 j (by omega), h.1 (s + j) (by omega)]; rfl
  · rw [getLsbD_xs, h.1 (c - s) (by omega), show s + (c - s) = c by omega, h.2]; rfl

/-! ## Inverting the final xorshift -/

/-- The top `s` bits pass through a xorshift by `s` unchanged. -/
theorem getLsbD_xs_of_ge (s : Nat) (y : BitVec n) {k : Nat} (hk : n ≤ s + k) :
    (xs s y).getLsbD k = y.getLsbD k := by
  rw [getLsbD_xs, BitVec.getLsbD_of_ge y (s + k) hk, Bool.xor_false]

/-- **Eq. `eq:final`.** If `o = y ⊕ (y >> s)`, then `y_j = o_j ⊕ o_{j+s}` for
`n - 2s ≤ j` (and trivially above `n - s` too). -/
theorem getLsbD_eq_xor_of_xs (s : Nat) (y : BitVec n) {j : Nat} (hj : n ≤ j + 2 * s) :
    y.getLsbD j = ((xs s y).getLsbD j ^^ (xs s y).getLsbD (j + s)) := by
  rw [getLsbD_xs_of_ge s y (k := j + s) (by omega), getLsbD_xs, Nat.add_comm s j,
    Bool.xor_assoc, Bool.xor_self, Bool.xor_false]

/-- `xorSpaced d j s T = d_j ⊕ d_{j+s} ⊕ … ⊕ d_{j+(T-1)s}`. -/
def xorSpaced (d : BitVec n) (j s : Nat) : Nat → Bool
  | 0 => false
  | T + 1 => d.getLsbD j ^^ xorSpaced d (j + s) s T

theorem xorSpaced_two (d : BitVec n) (j s : Nat) :
    xorSpaced d j s 2 = (d.getLsbD j ^^ d.getLsbD (j + s)) := by
  simp [xorSpaced]

theorem xorSpaced_xor (a b : BitVec n) (s : Nat) :
    ∀ (T j : Nat), xorSpaced (a ^^^ b) j s T = (xorSpaced a j s T ^^ xorSpaced b j s T)
  | 0, _ => rfl
  | T + 1, j => by
    simp only [xorSpaced, BitVec.getLsbD_xor, xorSpaced_xor a b s T (j + s)]
    cases a.getLsbD j <;> cases b.getLsbD j <;> cases xorSpaced a (j + s) s T <;>
      cases xorSpaced b (j + s) s T <;> rfl

/-- **Iterated Eq. `eq:final`.** Before a final xorshift by `s`, each bit is the XOR
of the output bits `j, j+s, j+2s, …` (all of them that lie in the word). -/
theorem getLsbD_eq_xorSpaced (y : BitVec n) (s : Nat) :
    ∀ (T j : Nat), n ≤ j + T * s → y.getLsbD j = xorSpaced (xs s y) j s T
  | 0, j, h => by
    simp only [xorSpaced]
    exact BitVec.getLsbD_of_ge y j (by simpa using h)
  | T + 1, j, h => by
    have h' : n ≤ j + s + T * s := by rw [Nat.succ_mul] at h; omega
    rw [xorSpaced, getLsbD_xs, ← getLsbD_eq_xorSpaced y s T (j + s) h', Nat.add_comm s j,
      Bool.xor_assoc, Bool.xor_self, Bool.xor_false]

/-! ## Mixers -/

/-- Middle rounds: each pair `(m, s)` multiplies by `m`, then xorshifts by `s`. -/
def rounds : List (BitVec n × Nat) → BitVec n → BitVec n
  | [], x => x
  | p :: r, x => rounds r (xs p.2 (p.1 * x))

/-- Sum `s_1 + ⋯ + s_{k-1}` of the middle shifts. -/
def shiftSum (l : List (BitVec n × Nat)) : Nat := (l.map Prod.snd).sum

theorem shiftSum_nil : shiftSum ([] : List (BitVec n × Nat)) = 0 := rfl

theorem shiftSum_cons (p : BitVec n × Nat) (r : List (BitVec n × Nat)) :
    shiftSum (p :: r) = p.2 + shiftSum r := by
  simp [shiftSum]

/-- Every middle multiplier is odd and every middle shift is at least 1. -/
def Valid (l : List (BitVec n × Nat)) : Prop := ∀ p ∈ l, p.1.toNat % 2 = 1 ∧ 1 ≤ p.2

/-- The `k`-round xmx mixer `[s₀ m₀ s₁ … m_{k-1} s_k]`:
`xs s₀`, then the middle rounds `(m₀, s₁), …, (m_{k-2}, s_{k-1})`, then `m_{k-1}`
(`mLast`) and the final xorshift `s_k` (`sLast`). -/
def mixer (s0 : Nat) (mid : List (BitVec n × Nat)) (mLast : BitVec n) (sLast : Nat)
    (x : BitVec n) : BitVec n :=
  xs sLast (mLast * rounds mid (xs s0 x))

/-- Through the middle rounds the lowest difference drops by exactly the sum of the
middle shifts, as long as it stays nonnegative. -/
theorem lowestBit_rounds : ∀ (l : List (BitVec n × Nat)) {a b : BitVec n} {t : Nat},
    Valid l → LowestBit (a ^^^ b) t → shiftSum l ≤ t →
    LowestBit (rounds l a ^^^ rounds l b) (t - shiftSum l)
  | [], a, b, t, _, h, _ => by simpa [rounds, shiftSum_nil] using h
  | p :: r, a, b, t, hv, h, hS => by
    have hp := hv p List.mem_cons_self
    have hr : Valid r := fun q hq => hv q (List.mem_cons_of_mem _ hq)
    rw [shiftSum_cons] at hS ⊢
    have h2 := lowestBit_xs (lowestBit_mul hp.1 h) hp.2 (by omega)
    rw [xs_xor] at h2
    have := lowestBit_rounds r hr h2 (by omega)
    rw [Nat.sub_sub] at this
    exact this

/-! ## Forced parities and the shift-forced pair theorem -/

/-- **Forced parities** (Section `sec:parity`), for an arbitrary pair of inputs.
Suppose that after the first xorshift the two inputs first differ at bit `a`, and
`c = a - (s₁ + ⋯ + s_{k-1}) ≥ 0`. Let `D = F x ⊕ F x'` be the output difference.
Then for every `j ≤ c`, the XOR of `D` over bits `j, j + s_k, j + 2 s_k, …` (up to
the top of the word) is `1` if `j = c` and `0` if `j < c` — for every choice of odd
multipliers. -/
theorem forced_parity {s0 : Nat} {mid : List (BitVec n × Nat)} {mLast : BitVec n}
    {sLast : Nat} (hmid : Valid mid) (hm : mLast.toNat % 2 = 1)
    {x x' : BitVec n} {a : Nat} (ha : LowestBit (xs s0 x ^^^ xs s0 x') a)
    (hS : shiftSum mid ≤ a) {j T : Nat} (hj : j ≤ a - shiftSum mid)
    (hT : n ≤ j + T * sLast) :
    xorSpaced (mixer s0 mid mLast sLast x ^^^ mixer s0 mid mLast sLast x') j sLast T
      = decide (j = a - shiftSum mid) := by
  have h1 := lowestBit_mul hm (lowestBit_rounds mid hmid ha hS)
  unfold mixer
  rw [← xs_xor, ← getLsbD_eq_xorSpaced _ _ T j hT]
  rcases Nat.lt_or_eq_of_le hj with hlt | heq
  · simp [h1.1 j hlt, Nat.ne_of_lt hlt]
  · subst heq; simp [h1.2]

/-- The same, for an input mask `d`: the lowest bit `a` is that of `d ⊕ (d >> s₀)`
(the paper's `a = ctz(d ⊕ (d >> s₀))`). -/
theorem forced_parity_mask {s0 : Nat} {mid : List (BitVec n × Nat)} {mLast : BitVec n}
    {sLast : Nat} (hmid : Valid mid) (hm : mLast.toNat % 2 = 1)
    {d : BitVec n} {a : Nat} (ha : LowestBit (xs s0 d) a)
    (hS : shiftSum mid ≤ a) {j T : Nat} (hj : j ≤ a - shiftSum mid)
    (hT : n ≤ j + T * sLast) (x : BitVec n) :
    xorSpaced (mixer s0 mid mLast sLast x ^^^ mixer s0 mid mLast sLast (x ^^^ d)) j sLast T
      = decide (j = a - shiftSum mid) :=
  forced_parity hmid hm (by rwa [xs_flip]) hS hj hT

/-- The lowest difference after the first xorshift when input bit `i` is flipped:
`i - s₀` if `i ≥ s₀`, else `i`. -/
def firstLow (s0 i : Nat) : Nat := if s0 ≤ i then i - s0 else i

theorem firstLow_of_lt {s0 i : Nat} (h : i < s0) : firstLow s0 i = i := by
  simp [firstLow]; omega

theorem firstLow_of_le {s0 i : Nat} (h : s0 ≤ i) : firstLow s0 i = i - s0 := by
  simp [firstLow, h]

theorem lowestBit_xs_twoPow {s0 i : Nat} (hs0 : 1 ≤ s0) (hi : i < n) :
    LowestBit (xs s0 (BitVec.twoPow n i)) (firstLow s0 i) := by
  have bit : ∀ k, (BitVec.twoPow n i).getLsbD k = decide (i = k) := by
    intro k; simp [BitVec.getLsbD_twoPow, hi]
  unfold firstLow
  split_ifs with h
  · refine ⟨fun j hj => ?_, ?_⟩
    · rw [getLsbD_xs, bit, bit]
      simp only [decide_eq_false (show ¬ i = j by omega),
        decide_eq_false (show ¬ i = s0 + j by omega)]
      rfl
    · rw [getLsbD_xs, bit, bit]
      simp only [decide_eq_false (show ¬ i = i - s0 by omega),
        decide_eq_true (show i = s0 + (i - s0) by omega)]
      rfl
  · refine ⟨fun j hj => ?_, ?_⟩
    · rw [getLsbD_xs, bit, bit]
      simp only [decide_eq_false (show ¬ i = j by omega),
        decide_eq_false (show ¬ i = s0 + j by omega)]
      rfl
    · rw [getLsbD_xs, bit, bit]
      simp only [decide_eq_false (show ¬ i = s0 + i by omega)]
      rfl

/-- **Theorem `thm:forced`** (shift-forced output pairs). Flip input bit `i` and let
`c = firstLow s₀ i - (s₁ + ⋯ + s_{k-1}) ≥ 0`. For every `j` with
`n - 2 s_k ≤ j < n - s_k` and `j ≤ c`, and for every input `x` and every choice of
odd multipliers, the flips of output bits `j` and `j + s_k` disagree if `j = c` and
agree if `j < c`.

(The paper also asks `c < j + s_k`; that only excludes pairs in which one of the two
flip indicators is constant, where the relation holds trivially and no correlation
is defined. The statement here holds without it.) -/
theorem shift_forced_pairs {s0 : Nat} {mid : List (BitVec n × Nat)} {mLast : BitVec n}
    {sLast : Nat} (hs0 : 1 ≤ s0) (hmid : Valid mid) (hm : mLast.toNat % 2 = 1)
    {i : Nat} (hi : i < n) (hc : shiftSum mid ≤ firstLow s0 i)
    {j : Nat} (hjlo : n - 2 * sLast ≤ j) (hjhi : j < n - sLast)
    (hj : j ≤ firstLow s0 i - shiftSum mid) (x : BitVec n) :
    ((mixer s0 mid mLast sLast x ^^^ mixer s0 mid mLast sLast (x ^^^ BitVec.twoPow n i)).getLsbD j
      ^^ (mixer s0 mid mLast sLast x ^^^
          mixer s0 mid mLast sLast (x ^^^ BitVec.twoPow n i)).getLsbD (j + sLast))
      = decide (j = firstLow s0 i - shiftSum mid) := by
  rw [← xorSpaced_two]
  exact forced_parity_mask hmid hm (lowestBit_xs_twoPow hs0 hi) hc hj (by omega) x

/-! ## Corollary `cor:clean`: which two-round templates are clean -/

/-- Theorem `thm:forced` predicts a forced output pair for some single-bit input flip
in the two-round template `s₀/s₁/s₂` at width `n`. -/
def PredictsPair (n s0 s1 s2 : Nat) : Prop :=
  ∃ i j, i < n ∧ s1 ≤ firstLow s0 i ∧ n - 2 * s2 ≤ j ∧ j < n - s2 ∧
    j ≤ firstLow s0 i - s1 ∧ firstLow s0 i - s1 < j + s2

/-- **Corollary `cor:clean`, any width.** With `1 ≤ s₀ ≤ n` and `1 ≤ s₂ ≤ n/2`, the
template is clean iff `s₀ + s₁ ≥ 2 s₂` and `s₀ - s₁ ≤ n - 2 s₂`. -/
theorem clean_iff {n s0 s1 s2 : Nat} (hs0 : 1 ≤ s0) (hs0n : s0 ≤ n) (hs2 : 1 ≤ s2)
    (hs2n : 2 * s2 ≤ n) :
    ¬ PredictsPair n s0 s1 s2 ↔ 2 * s2 ≤ s0 + s1 ∧ s0 + 2 * s2 ≤ n + s1 := by
  constructor
  · intro h
    by_contra hc
    apply h
    -- the reachable lowest difference `a = n - 2 s₂ + s₁` gives the pair `j = c = n - 2 s₂`
    by_cases h1 : n - 2 * s2 + s1 < s0
    · refine ⟨n - 2 * s2 + s1, n - 2 * s2, by omega, ?_⟩
      rw [firstLow_of_lt (by omega)]; omega
    · refine ⟨n - 2 * s2 + s1 + s0, n - 2 * s2, by omega, ?_⟩
      rw [firstLow_of_le (by omega)]; omega
  · rintro ⟨h1, h2⟩ ⟨i, j, hi, hs, hjlo, hjhi, hj, hjc⟩
    unfold firstLow at *
    split_ifs at * <;> omega

/-- In a template that is not clean, the predicted pairs include `(n - 2 s₂, n - s₂)`. -/
theorem predicts_canonical_pair {n s0 s1 s2 : Nat} (hs0 : 1 ≤ s0) (hs0n : s0 ≤ n)
    (hs2 : 1 ≤ s2) (hs2n : 2 * s2 ≤ n) (h : PredictsPair n s0 s1 s2) :
    ∃ i, i < n ∧ s1 ≤ firstLow s0 i ∧ firstLow s0 i - s1 = n - 2 * s2 := by
  have hc : ¬ (2 * s2 ≤ s0 + s1 ∧ s0 + 2 * s2 ≤ n + s1) :=
    fun hc => (clean_iff hs0 hs0n hs2 hs2n).mpr hc h
  by_cases h1 : n - 2 * s2 + s1 < s0
  · refine ⟨n - 2 * s2 + s1, by omega, ?_⟩
    rw [firstLow_of_lt (by omega)]; omega
  · refine ⟨n - 2 * s2 + s1 + s0, by omega, ?_⟩
    rw [firstLow_of_le (by omega)]; omega

/-- **Corollary `cor:clean`** as stated in the paper (`n = 32`, `8 ≤ s₂ ≤ 16`). -/
theorem clean32_iff {s0 s1 s2 : Nat} (hs0 : 1 ≤ s0) (hs0n : s0 ≤ 32) (hs2 : 8 ≤ s2)
    (hs2n : s2 ≤ 16) :
    ¬ PredictsPair 32 s0 s1 s2 ↔ 2 * s2 ≤ s0 + s1 ∧ s0 + 2 * s2 ≤ 32 + s1 :=
  clean_iff hs0 hs0n (by omega) (by omega)

/-- **No forced parity of any weight.** The rule of `forced_parity` forces a parity
for some single-bit flip in a two-round template exactly when some `c ≥ 0` is
reachable. That fails iff `s₀ ≤ s₁` and `s₀ + s₁ ≥ n` (any `s₂`). -/
theorem parityFree_iff {n s0 s1 : Nat} (hs0n : s0 ≤ n) :
    (¬ ∃ i, i < n ∧ s1 ≤ firstLow s0 i) ↔ s0 ≤ s1 ∧ n ≤ s0 + s1 := by
  constructor
  · intro h
    by_contra hc
    apply h
    by_cases h1 : s1 < s0
    · exact ⟨s1, by omega, by rw [firstLow_of_lt (by omega)]⟩
    · exact ⟨s1 + s0, by omega, by rw [firstLow_of_le (by omega)]; omega⟩
  · rintro ⟨h1, h2⟩ ⟨i, hi, hs⟩
    unfold firstLow at hs
    split_ifs at hs <;> omega

end BitDependence
