Master: plans/heating-curve-tuning.md

# Heating curve tuning, Phase 2 decision table

Overview: the Phase 2 guide of the master (which change at which house result h). Read it before
proposing any change of `TempDesired`, the outdoor offset or the curve slope.

Dependencies: none; the open steps and the binding decisions stay in the master.

## Design approach

No design change. This sub-plan holds reference material of the master, moved unchanged; the
master's Judging rules and invariants apply.

## Steps

### Phase 2 — tune, one change at a time

The table is a guide, not a rule (owner, 2026-11-28): read it with the indicators of "Judging"
(house mean h, extract air, bathroom floor), per curve level and outdoor band. h = the house
mean (area weights) minus 22.11 over ≥ 4 qualifying days; a row applies only when the extract
air trend points the same way, and no row may take the bathroom below 21.7 (then Phase 3).
Swinging inside the bands is fine (owner). Remember the step size: W moves in whole degrees,
≈ 0.65–0.8 K room, so a deviation smaller than about half of that is better left alone. Before each change read the
fine setpoint (`sensor.geotherm_heating_circuit_flow_temp_desired_fine`) and W
(`sensor.geotherm_heating_circuit_flow_temp_desired`). After a `TempDesired` change, check within
minutes that W moved as intended; if not, the step did nothing.

| House result (h) | Change | Step | Expected effect (HYPOTHESIS) |
|---|---|---|---|
| h > +0.5 K (both classes, or the only one) | `TempDesired` down to the next value that **lowers W** | from x.0: −0.5 K; from x.5: −1.0 K | W −1 K ≈ room −0.65…−0.8 K |
| h < −0.5 K (both classes, or the only one) | `TempDesired` up to the next value that **raises W** | from x.5: +0.5 K; from x.0: +1.0 K | W +1 K ≈ room +0.65…+0.8 K |
| +0.3 < h ≤ +0.5 K (both classes, or the only one) | outdoor offset **up** | +0.5 K via `ebusctl` (1 K if rounded, 0.8) | ≈ −0.12 K mean flow ≈ room −0.1 K |
| −0.5 ≤ h < −0.3 K (both classes, or the only one) | outdoor offset **down** | −0.5 K (or 1 K) | mirror |
| Within ±0.3 K mild, below −0.3 K cold | slope up | 0.01 | moves the step edges milder (device VWS-30): compute W per band first |
| Within ±0.3 K cold, above +0.3 K mild | slope down | 0.01 | mirror |
| h within ±0.3 K, rooms out of band or bathroom < 21.7 | no curve change: Phase 3 | — | — |
| A sunny day overshoots | no change (Phase 5) | — | — |

Rules: **coarse, then fine** (`TempDesired` moves W by a whole degree; offset and slope trim in
between; when |h| is barely above 0.5, use the offset). **A step that leaves W unchanged is not a
change** (e.g. 22.5 → 22.0); do not count its settle time. **The first offset change is also a
test** (0.8): log the fine setpoint and the geoTHERM outdoor value at each jump; if the jumps do not
move, drop the offset rows. Log every offset change in the change log and the note's "Owner-side
configuration".

## Knowledge homes

- `doc/heating/notes.md` "Owner-side configuration": settled values (as the master).

## Status

- [IN_PROGRESS] The table is applied by the master's 2.7 (curve 0.11 / `TempDesired` 22.5 since 12-08, owner); no row has been applied since 12-03.
- [TODO] Close

## Close

- [TODO] Close: with the master (`doc/KNOWLEDGE.md#K-6`): distil confirmed facts into the homes
  above, tick this sub-plan off in `plans/heating-curve-tuning.md`, then delete this file.
