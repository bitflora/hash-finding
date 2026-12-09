import BitDependence.ShiftForced

/-!
# Concrete instances from the paper

Each statement holds for every input `x`; where multipliers are left as variables it
holds for every choice of odd multipliers at that shift schedule.
-/

namespace BitDependence

/-- Output difference of `F` when the input mask `d` is flipped at input `x`. -/
def flipDiff {n : Nat} (F : BitVec n → BitVec n) (x d : BitVec n) : BitVec n :=
  F x ^^^ F (x ^^^ d)

theorem valid_single {n : Nat} {m : BitVec n} {s : Nat} (hm : m.toNat % 2 = 1) (hs : 1 ≤ s) :
    Valid [(m, s)] := by
  intro p hp
  simp only [List.mem_singleton] at hp
  subst hp
  exact ⟨hm, hs⟩

/-! ## Template 16/15/15: a weight-three parity (Section `sec:parity`) -/

/-- For template `16/15/15`, flipping input bit 15 or 31 always flips the XOR of
output bits 0, 15 and 30, for every input and every pair of odd multipliers. -/
theorem parity_16_15_15 (m0 m1 : BitVec 32) (hm0 : m0.toNat % 2 = 1)
    (hm1 : m1.toNat % 2 = 1) (x : BitVec 32) {i : Nat} (hi : i = 15 ∨ i = 31) :
    let D := flipDiff (mixer 16 [(m0, 15)] m1 15) x (BitVec.twoPow 32 i)
    (D.getLsbD 0 ^^ D.getLsbD 15 ^^ D.getLsbD 30) = true := by
  have hi' : i < 32 := by omega
  have hlow : firstLow 16 i = 15 := by
    unfold firstLow; rcases hi with rfl | rfl <;> decide
  have := forced_parity_mask (s0 := 16) (mid := [(m0, 15)]) (mLast := m1) (sLast := 15)
    (valid_single hm0 (by norm_num)) hm1
    (lowestBit_xs_twoPow (by norm_num) hi') (by simp [shiftSum, hlow]) (j := 0) (T := 3)
    (by simp [shiftSum, hlow]) (by norm_num) x
  rw [hlow] at this
  simpa [flipDiff, xorSpaced, shiftSum, Bool.xor_assoc] using this

/-! ## `lowbias32` and `fmix32`: a pair whose flips always disagree -/

/-- `lowbias32` = `[16 7feb352d 15 846ca68b 16]`. -/
def lowbias32 : BitVec 32 → BitVec 32 :=
  mixer 16 [(0x7feb352d#32, 15)] 0x846ca68b#32 16

/-- MurmurHash3 `fmix32` = `[16 85ebca6b 13 c2b2ae35 16]`. -/
def fmix32 : BitVec 32 → BitVec 32 :=
  mixer 16 [(0x85ebca6b#32, 13)] 0xc2b2ae35#32 16

/-- At `s₂ = 16` with `s₀ = 16 > s₁`, input bit `s₁` or `s₀ + s₁` forces output
bits 0 and 16 to flip in disagreement, whatever the (odd) multipliers. -/
theorem pair_0_16 (m0 m1 : BitVec 32) (hm0 : m0.toNat % 2 = 1) (hm1 : m1.toNat % 2 = 1)
    {s1 : Nat} (hs1 : 1 ≤ s1) (hs1' : s1 < 16) {i : Nat} (hi : i = s1 ∨ i = 16 + s1)
    (x : BitVec 32) :
    let D := flipDiff (mixer 16 [(m0, s1)] m1 16) x (BitVec.twoPow 32 i)
    (D.getLsbD 0 ^^ D.getLsbD 16) = true := by
  have hlow : firstLow 16 i = s1 := by
    rcases hi with rfl | rfl
    · exact firstLow_of_lt (by omega)
    · rw [firstLow_of_le (by omega)]; omega
  have := shift_forced_pairs (s0 := 16) (mid := [(m0, s1)]) (mLast := m1) (sLast := 16)
    (by norm_num) (valid_single hm0 hs1) hm1 (i := i) (by omega)
    (by simp [shiftSum, hlow]) (j := 0) (by norm_num) (by norm_num) (by simp) x
  simpa [flipDiff, shiftSum, hlow] using this

theorem lowbias32_pair (x : BitVec 32) {i : Nat} (hi : i = 15 ∨ i = 31) :
    let D := flipDiff lowbias32 x (BitVec.twoPow 32 i)
    (D.getLsbD 0 ^^ D.getLsbD 16) = true :=
  pair_0_16 _ _ (by decide) (by decide) (by decide) (by decide) hi x

theorem fmix32_pair (x : BitVec 32) {i : Nat} (hi : i = 13 ∨ i = 29) :
    let D := flipDiff fmix32 x (BitVec.twoPow 32 i)
    (D.getLsbD 0 ^^ D.getLsbD 16) = true :=
  pair_0_16 _ _ (by decide) (by decide) (by decide) (by decide) hi x

/-! ## `triple32`: clean for single bits, forced for a two-bit mask -/

/-- `triple32` = `[17 ed5ad4bb 11 ac4c1b51 15 31848bab 14]`. -/
def triple32 : BitVec 32 → BitVec 32 :=
  mixer 17 [(0xed5ad4bb#32, 11), (0xac4c1b51#32, 15)] 0x31848bab#32 14

/-- The rule forces nothing for single-bit flips in `triple32`'s schedule: it would
need a lowest difference of at least `s₁ + s₂ = 26`, and at most 16 is reachable. -/
theorem triple32_single_bit_clean : ∀ i < 32, firstLow 17 i < 11 + 15 := by
  decide

theorem triple32_mask_lowest : LowestBit (xs 17 (0x80004000#32)) 31 := by
  unfold LowestBit; decide

/-- In `triple32`'s schedule (any odd multipliers), flipping input bits 14 and 31
together never changes the XOR of output bits 4 and 18 … -/
theorem triple32_mask_pair_4_18 (m0 m1 m2 : BitVec 32) (hm0 : m0.toNat % 2 = 1)
    (hm1 : m1.toNat % 2 = 1) (hm2 : m2.toNat % 2 = 1) (x : BitVec 32) :
    let D := flipDiff (mixer 17 [(m0, 11), (m1, 15)] m2 14) x 0x80004000#32
    (D.getLsbD 4 ^^ D.getLsbD 18) = false := by
  have hv : Valid [(m0, 11), (m1, 15)] := by
    intro p hp
    simp only [List.mem_cons, List.not_mem_nil, or_false] at hp
    rcases hp with rfl | rfl
    · exact ⟨hm0, by norm_num⟩
    · exact ⟨hm1, by norm_num⟩
  have := forced_parity_mask (s0 := 17) (mid := [(m0, 11), (m1, 15)]) (mLast := m2)
    (sLast := 14) hv hm2 triple32_mask_lowest (by simp [shiftSum]) (j := 4) (T := 2)
    (by simp [shiftSum]) (by norm_num) x
  simpa [flipDiff, xorSpaced, shiftSum] using this

/-- … and always changes the XOR of output bits 5 and 19. -/
theorem triple32_mask_pair_5_19 (m0 m1 m2 : BitVec 32) (hm0 : m0.toNat % 2 = 1)
    (hm1 : m1.toNat % 2 = 1) (hm2 : m2.toNat % 2 = 1) (x : BitVec 32) :
    let D := flipDiff (mixer 17 [(m0, 11), (m1, 15)] m2 14) x 0x80004000#32
    (D.getLsbD 5 ^^ D.getLsbD 19) = true := by
  have hv : Valid [(m0, 11), (m1, 15)] := by
    intro p hp
    simp only [List.mem_cons, List.not_mem_nil, or_false] at hp
    rcases hp with rfl | rfl
    · exact ⟨hm0, by norm_num⟩
    · exact ⟨hm1, by norm_num⟩
  have := forced_parity_mask (s0 := 17) (mid := [(m0, 11), (m1, 15)]) (mLast := m2)
    (sLast := 14) hv hm2 triple32_mask_lowest (by simp [shiftSum]) (j := 5) (T := 2)
    (by simp [shiftSum]) (by norm_num) x
  simpa [flipDiff, xorSpaced, shiftSum] using this

theorem triple32_pairs (x : BitVec 32) :
    let D := flipDiff triple32 x 0x80004000#32
    (D.getLsbD 4 ^^ D.getLsbD 18) = false ∧ (D.getLsbD 5 ^^ D.getLsbD 19) = true :=
  ⟨triple32_mask_pair_4_18 _ _ _ (by decide) (by decide) (by decide) x,
   triple32_mask_pair_5_19 _ _ _ (by decide) (by decide) (by decide) x⟩

end BitDependence
