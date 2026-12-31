# Pergola: purpose and value of the heating floor

## Overview
In heating (`sun_automatik_heating`, `doc/pergola/design.md#PG-4.4`) the slats follow the sun
parallel to its rays (slat = A_eff), but never below `sensor.pergola_min_heating_slat_angle`
(33.5° at baseline). So the floor only acts when A_eff < 33.5°: low sun across the slats.

The floor is needed (owner): with low sun, parallel slats lie almost flat, so the roof is nearly
closed. The roof is about 3 m above the ground; together with the slat thickness this blocks the
sun if the slats go parallel too early.

What is wrong is the written reason and where the value comes from, not the floor itself:
- `PG-4.4` says "below it adjacent slats still overlap, so no direct sun gets through". 33.5° is
  the angle where a gap first opens **looking straight up** (`w·cosθ + t·sinθ = d`). That is
  correct for sun from directly overhead, and it is when the sky becomes visible from below. It
  says nothing about low sun.
- For low sun the floor turns the slats across the beam. Example, A_eff 20°: at the floor
  (33.5°) each slat is 13.5° across the rays; its shadow (8.0 cm) is longer than the gap the sun
  sees (6.8 cm), so no direct sun passes the slat layer. Parallel (20°) the shadow is only the
  3 cm thickness, so 56 % passes.

  | A_eff | Sun through the slat layer, parallel | at the floor 33.5° |
  |---|---|---|
  | 15° | 42 % | 0 % |
  | 20° | 56 % | 0 % |
  | 25° | 65 % | 26 % |
  | 30° | 70 % | 57 % |
  | ≥ 33.5° | same (the floor does not act) | |

- So below 33.5° the floor trades direct sun through the roof for an open roof (sky light,
  view). That fits the owner's reason if the low direct sun would not reach the terrace or the
  house anyway. HYPOTHESIS: with the roof about 3 m high, a ray at low A_eff that passes the
  slats lands far to the side (3 m / tan A_eff across the slat direction: 8 m at 20°, 5 m at
  30°), and such low sun comes in under the roof from the open side anyway. Step 2 checks it.

## Design approach (changes `PG-4.4`; possibly `PG-7` if a helper is added)
- Decide the floor's objective first (step 1); the value follows from it:
  - (a) keep 33.5° (sky visible straight up) and only correct the reason in `PG-4.4`;
  - (b) a floor where light through the roof stops reaching the terrace / house (from the roof
    dimensions), possibly as a helper set by the owner;
  - (c) another rule the owner names.
- Invariants kept: one cover mover (`PG-4.6`), no new command path (command budget in
  `doc/pergola/notes.md`). A changed floor changes only the target angle below it.
- Rests on: slat geometry (device README Identity, T11).

## Steps

### Phase 1: decide (owner)
1. [TODO] Owner states what the floor must achieve (open sky / view, sun on the terrace, sun
   into the house, or a mix) and picks (a), (b) or (c).
2. [TODO] Only for (b): the owner gives the roof's height (about 3 m), its depth from the house
   wall and length along it, and where the windows are. Then compute, for the heating-season sun
   path, where light that passes the slats lands for each A_eff, and the A_eff below which it
   misses the terrace / house. Settles the hypothesis above.

### Phase 2: implement (only if the value or rule changes)
3. [TODO] Tests first (`tests/ha/test_pergola.py`): `_Ref.min_heat` / `_Ref.slat("heat", …)`,
   the heating column of `_PG48`, the "floor" formula case; then the YAML of
   `sensor.pergola_min_heating_slat_angle` (and a helper + group + card if (b) adds one,
   `doc/pergola/notes.md` group/card invariant).
4. [TODO] `.github/scripts/ci-local.sh --package pergola`, then the full run.

### Phase 3: close
5. [TODO] Close: per `doc/KNOWLEDGE.md#K-6`:
   - `PG-4.4`: the floor's real purpose (owner decision) and, if changed, its formula; the
     sensor comment in `packages/pergola.yaml` to match;
   - delete this plan.

## Status
Plan only, awaiting the owner's answer to step 1. Each step needs explicit approval (root
CLAUDE rules 2-5). Independent of `plans/pergola-slat-shade-geometry.md`; only the shared
`_PG48` test table is touched by both (merge order does not matter).

## Knowledge homes touched
`doc/pergola/design.md` (`PG-4.4`), `packages/pergola.yaml` comments.
