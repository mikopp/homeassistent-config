# Pergola: exact slat shade limits (moe, mow, lower bound)

## Overview
The cooling shade limits in `packages/pergola.yaml` treat the slat thickness wrongly:
- `sensor.pergola_max_open_east_morning_cooling_angle` (moe): the smallest back-face angle that
  still fully shades.
- `sensor.pergola_max_open_west_cooling_angle` (mow): the largest front-face angle that still
  fully shades.
- `sensor.pergola_cooling_lower_bound` (LB): the lower bound derived from them.

With zero thickness (t = 0) they reduce to the correct formulas. Checked two independent ways
(exact projection and brute-force ray casting through a row of slats), agreeing to 0.1° with
slats 22 × 3 cm on 20 cm pivots (device README Identity):

| | Now (`PG-3.2`, `PG-4.2`) | Exact |
|---|---|---|
| ratio | `R = √(d²+t²) / w` = 0.919 | `d / √(w²+t²)` = 0.901 |
| thickness offset | `PHI = atan(t/d)` = 8.5° | `β = atan(t/w)` = 7.8° |
| moe | `A + PHI + asin(R·sin A)` | `A − β + asin(d/√(w²+t²)·sin A)` |
| mow | `A + PHI − asin(R·sin A)` | `A + β − asin(d/√(w²+t²)·sin A)` |

Why exact: seen from the sun, a slat's shadow is `w·|sin(θ−A)| + t·|cos(θ−A)|` and the pivot
spacing is `d·sin A`; full shade iff shadow ≥ spacing. Thickness narrows the shade zone equally
on both sides of "parallel to the rays", so its offset is −β on moe and +β on mow. The current
formulas put t in a triangle with d instead of with w, and treat thickness as a rotation of the
whole zone (+PHI on both).

Effects (all errors are on the safe side, so the roof has always fully shaded; owner: it works):
- moe is 16–18° too high. The morning flip from back-face to front-face blocking happens at
  A_eff 57° instead of 68°, so from 57° to 68° the slats go almost flat when 100–122° would
  still shade and ventilate.
- The optimized morning target is more closed than needed.
- mow is within 2° and on the safe side wherever it is used. mow(90) = 31.7° disagrees with the
  package's own zenith gap angle (33.5°, `sensor.pergola_min_heating_slat_angle`); the exact mow
  matches it.
- LB is 15° now; exact ≈ 19°. `round()` can round past mow by up to 0.5°; `floor` would always
  be safe (no effect at baseline).

Before / after at the `PG-4.8` points (baseline geometry, DB 5°):

| A_eff | moe | mow | standard slat | optimized slat |
|---|---|---|---|---|
| 43.0 | 90.4 → 73.1 | 12.7 → 12.9 | 122 → 122 | 95.4 → 90.0 |
| 57.0 | 116.0 → 98.3 | 15.1 → 15.7 | 122 → 122 | 121.0 → 103.3 |
| 62.2 | 125.1 → 107.3 | 16.3 → 17.1 | 15 → 122 | 11.3 → 112.3 |
| 68.0 | 135.0 → 116.9 | 18.1 → 19.1 | 15 → 122 | 13.1 → 121.9 |
| 74.1 | 144.8 → 126.4 | 20.5 → 21.8 | 15 → 19 | 15.5 → 16.8 |
| 90.0 | 165.3 → 146.5 | 31.7 → 33.5 | 15 → 19 | 26.7 → 28.5 |
| 105.4 | 176.3 → 157.9 | 51.5 → 52.9 | 15.4 → 19 | 46.5 → 47.9 |

## Design approach (changes `PG-3.2`, `PG-4.2`, `PG-4.3`, `PG-4.8`)
- Replace R and PHI by `D_RATIO = d / √(w²+t²)` and `BETA = atan(t/w)` in moe, mow and the LB
  loop, computed inline from the three geometry helpers as today (no hardcoded constants).
- Keep the safety margins (5° flip guard, DB above moe, 5° below mow) unchanged: they are
  motor-accuracy margins, not geometry corrections.
- Invariants kept: one cover mover (`PG-4.6`), no new command path (command budget in
  `doc/pergola/notes.md`), deadband in tilt units (`PG-5.1`). Only target angles change; the
  number of moves per tick does not.
- Rests on: slat geometry (device README Identity, T11), one-way travel to 122° (device SBP-27).
- Assumption (UNPROVEN): slats behave as plain rectangles. A curved profile or edge lips would
  shift the real limits a little; step 6 checks it in the field.

## Steps

### Phase 1: decide (owner)
1. [TODO] Approve the exact formulas and the resulting moves (table above), in particular: in
   the morning window A_eff 57°–68° the roof stays open (100–122°) instead of nearly flat.
2. [TODO] LB rounding: `floor` (always inside the shade zone) or keep `round`.

### Phase 2: implement (after approval)
3. [TODO] Tests first (`tests/ha/test_pergola.py`, `ha-test-harness` skill):
   - `_Ref.moe` / `mow` / `lower_bound` to the exact formulas; new `_PG48` values;
   - independent anchors that do not reuse the formulas: t = 0 reduction, mow(90) = the zenith
     gap angle, and a pure-Python ray-cast check of full shade at moe and mow for a few A_eff;
   - they fail against the current YAML.
4. [TODO] YAML: moe, mow and LB sensors in `packages/pergola.yaml`; update their comments and
   the geometry-helper comment (R / PHI).
5. [TODO] Run `.github/scripts/ci-local.sh --package pergola`, then the full run; mutation-check
   the sign of β in moe and mow.

### Phase 3: field check
6. [TODO] On a sunny cooling morning with A_eff between 57° and 68°, the owner checks that the
   terrace stays fully shaded at the new back-face angle (standard and optimized). Settles the
   rectangle assumption.

### Phase 4: close
7. [TODO] Close: per `doc/KNOWLEDGE.md#K-6`:
   - design `PG-3.2` (constants), `PG-4.2` (formulas), `PG-4.3` (flip at 68°, LB ≈ 19°,
     morning dead-zone range), `PG-4.8` (table);
   - the derivation story → `doc/pergola/background.md`;
   - delete this plan.

## Status
Plan only, awaiting owner approval of step 1. Each step needs explicit approval (root CLAUDE
rules 2-5). Independent of `plans/pergola-heating-floor.md`.

## Knowledge homes touched
`doc/pergola/design.md` (`PG-3.2`, `PG-4.2`, `PG-4.3`, `PG-4.8`), `packages/pergola.yaml`
comments, `doc/pergola/background.md` (story at Close).
