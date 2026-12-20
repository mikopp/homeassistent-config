# Pergola: exact slat shade limits (moe, mow, lower bound)

## Overview
The cooling shade limits in `packages/pergola.yaml` treat the slat thickness wrongly:
- `sensor.pergola_max_open_east_morning_cooling_angle` (moe): the smallest back-face angle that
  still fully shades.
- `sensor.pergola_max_open_west_cooling_angle` (mow): the largest front-face angle that still
  fully shades.
- `sensor.pergola_cooling_lower_bound` (LB): the standard-cooling floor derived from them.

With zero thickness (t = 0) they reduce to the correct formulas. Checked by exact projection and
by an independent brute-force 2D ray cast through a row of rectangular slats (agree to < 0.01°),
slats 22 × 3 cm on 20 cm pivots (device README Identity). No physical model makes the current
formulas exact.

| | Now (`PG-3.2`, `PG-4.2`) | Exact |
|---|---|---|
| ratio | `R = √(d²+t²) / w` = 0.919 | `D_RATIO = d / √(w²+t²)` = 0.901 |
| thickness offset | `PHI = atan(t/d)` = 8.5° | `BETA = atan(t/w)` = 7.8° |
| moe | `A + PHI + asin(R·sin A)` | `A − β + asin(D_RATIO·sin A)` |
| mow | `A + PHI − asin(R·sin A)` | `A + β − asin(D_RATIO·sin A)` |
| LB | `round(mow(a_flip))` | `floor(mow(a_flip) − 2)` |

Why exact: in the plane perpendicular to the pivot axis, a slat's shadow seen from the sun is
`w·|sin(θ−A)| + t·|cos(θ−A)|`, the pivot spacing projects to `d·sin A`. All slats are identical
translates, so full shade iff shadow ≥ spacing (necessary and sufficient; only neighbours matter;
where the pivot sits on the slat does not matter). Thickness widens each shadow, so it narrows
the light-gap zone around "slat parallel to the rays" (θ = A) equally on both sides and widens
the shade zone: offset −β on moe, +β on mow. The current formulas put t in a triangle with d
instead of with w, and shift the whole zone by +PHI on both sides.

Effects (current errors are all on the safe side where used; owner: it works):
- moe is 16.5–18.9° too high (A_eff 10–90°). The morning flip from back-face to front-face
  blocking happens at A_eff 57.6° instead of 68.1° (integer `a_flip` 57 → 68), so from 57.6° to
  68.1° the slats go almost flat when 100–122° would still shade and ventilate.
- The optimized morning target is more closed than needed.
- mow is 0.6° below to 1.8° above exact; above (unsafe) only for A_eff < 37° and > 142°, where
  it is not used.
- LB: today 15°, sitting 0.86° inside the shade limit only by accident of the wrong formulas.
  The exact formula without a buffer gives 19°, only 0.18° inside the limit at the real flip.
  Fix: exact formula, 2° buffer, `floor` (never rounds past the limit) → 17°, 2.18° inside.

Before / after at the `PG-4.8` points (baseline geometry, DB 5°, LB 15 → 17):

| A_eff | moe | mow | standard slat | optimized slat |
|---|---|---|---|---|
| 43.0 | 90.4 → 73.1 | 12.7 → 12.9 | 122 → 122 | 95.4 → 90.0 |
| 57.0 | 116.0 → 98.3 | 15.1 → 15.7 | 122 → 122 | 121.0 → 103.3 |
| 62.2 | 125.1 → 107.3 | 16.3 → 17.1 | 15 → 122 | 11.3 → 112.3 |
| 68.0 | 135.0 → 116.9 | 18.1 → 19.1 | 15 → 122 | 13.1 → 121.9 |
| 74.1 | 144.8 → 126.4 | 20.5 → 21.8 | 15 → 17 | 15.5 → 16.8 |
| 90.0 | 165.3 → 146.5 | 31.7 → 33.5 | 15 → 17 | 26.7 → 28.5 |
| 105.4 | 176.3 → 157.9 | 51.5 → 52.9 | 15.4 → 17 | 46.5 → 47.9 |

## Design approach (changes `PG-3.2`, `PG-4.2`, `PG-4.3`, `PG-4.8`)
- Replace R and PHI by `D_RATIO` and `BETA` in moe, mow and the LB loop, computed inline from the
  three geometry helpers as today (no hardcoded constants).
- LB formula fix: `floor(mow(a_flip) − LB_BUFFER)` with `LB_BUFFER = 2` (motor-accuracy margin;
  mow rises with A_eff, so LB stays at least 2° inside the limit for every A_eff past the flip).
- Keep the other margins unchanged (5° flip guard, DB above moe, 5° below mow).
- Invariants kept: one cover mover (`PG-4.6`), no new command path (command budget in
  `doc/pergola/notes.md`), deadband in tilt units (`PG-5.1`). Only target angles change; the
  number of moves per tick does not.
- Rests on: slat geometry as input helpers (device README Identity, T11), one-way travel to
  122° (device SBP-27).
- Slat profile (owner measured, device SBP-30): east end hook open down (leg 2.7–2.8 cm) resting
  on the neighbour's U floor, west end U open up (leg 3.2–3.3 cm). The slat's shadow is that of
  its outline: moe uses the solid top-east / bottom-west corners (exact or slightly conservative
  with t = 3); mow, LB and mow − 5 use the leg tips, i.e. t_eff = vertical leg overlap in the
  closed joint ≈ 2.5–2.9 cm (computed: hull and thin-wall ray cast). LB 17
  fully shades for t_eff ≥ 2.3 (margin +0.6° to +2°), mow − 5 for t_eff ≥ 1.4: t = 3 stays.
  If the field check (step 6) shows light slits, lower the thickness helper.
- Out of scope: the asin/acos domain error if the pivot-spacing helper exceeds √(w²+t²) (same
  today, also in the heating floor; unrealistic values).

## Steps

### Phase 1: decide (owner)
1. [DONE] Approve the exact formulas and the resulting moves (table above), in particular: in
   the morning window A_eff 57.6°–68.1° the roof stays open (100–122°) instead of nearly flat.
   Decided (owner): no slat measurement, geometry stays input helpers.
2. [DONE] LB: exact formula, 2° buffer, `floor` (owner: 5° too much, 2° fine).

### Phase 2: implement (after approval)
3. [DONE] Tests first (`tests/ha/test_pergola.py`, `ha-test-harness` skill):
   - `_Ref.moe` / `mow` / `lower_bound` to the exact formulas (LB with buffer and floor); new
     `_PG48` values;
   - independent anchor: a pure-Python ray cast through a row of rectangular slats confirming
     full shade at moe and mow (and just past them a gap) for several A_eff, and full shade at LB
     for A_eff from the flip to 90°;
   - consistency anchors: t = 0 reduction; mow(90) = the zenith gap angle
     (`sensor.pergola_min_heating_slat_angle`; same physics, not independent: catches a wrong β
     sign only);
   - they fail against the current YAML.
4. [DONE] YAML: moe, mow and LB sensors in `packages/pergola.yaml`; update their
   comments and the geometry-helper comment (R / PHI).
5. [DONE] Run `.github/scripts/ci-local.sh --package pergola`, then the full run; mutation-check
   the sign of β in moe and mow and the LB buffer. All caught; full run green. floor → round is not
   caught (baseline 17.13 gives 17 either way); no extra test (owner decision).

### Phase 3: field check
6. [TODO] On sunny cooling days the owner checks the worst points for thin light slits on the
   floor, noting A_eff and the actual tilt when one appears:
   - A_eff 66–68°: standard at 122°, optimized at moe + DB;
   - A_eff 68–71°, standard just after the flip, slat at LB 17°;
   - optimized flip range (A_eff 68–90°) at mow − 5.
   Slits → lower the thickness helper (leg overlap smaller than estimated). Most likely spot:
   A_eff 68–71° at LB 17°.

### Phase 4: close
7. [TODO] Close: per `doc/KNOWLEDGE.md#K-6`:
   - design `PG-3.2` and `PG-4.2` done with the diagrams (`doc/pergola/img/*.svg`); still
     `PG-4.3` (flip at 68°, LB 17° with 2° buffer, morning dead-zone range), `PG-4.8` (table);
   - the derivation story → `doc/pergola/background.md`;
   - delete this plan.

## Status
Formulas re-derived and ray-cast verified by an independent review. Steps 1–2 approved
(owner). Steps 3–5 done: tests, YAML, mutation checks, full local CI green. Next: step 6
(field check after deploy). Each step needs explicit approval (root CLAUDE rules 2-5).
Independent of `plans/pergola-heating-floor.md`.

## Knowledge homes touched
`doc/pergola/design.md` (`PG-3.2`, `PG-4.2`, `PG-4.3`, `PG-4.8`), `packages/pergola.yaml`
comments, `doc/pergola/background.md` (story at Close).
