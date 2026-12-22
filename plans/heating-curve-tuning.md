# Heating — tune the heating curve and `TempDesired` for stable room temperatures

Done steps are collapsed. The full analysis (baseline, curve tables, daily observation tables
11-22…12-21, done steps 0.x–3.x, the sub-plans history / runs / decision-table / rooms) is in git:
this file and its sub-plans at commit `3036d18`; earlier detail at `4956e8a`, `91d6f1b`,
`787f8cb`, `4865daf`.

## Overview

Goal: stable room temperatures from the geoTHERM's own weather compensation alone: the heating
curve (slope), `mc/TempDesired` (parallel shift) and the outdoor offset, plus balancing of the
floor loops. The reference is the rooms (indoor Ecowitt sensors), not a setting (owner).

State (12-22): curve **0.11** / `TempDesired` **22.5** since 12-08; ground-floor loops closed ½ turn
12-14, spread accepted 12-22. Level right at outdoor −3…+4 °C. Open: check the setting at the first
mild (+7…+10) and cold (−7…−10) spells (2.8), the offset test (0.8, blocked on ebusd installer
access), the sunny-day mode switch (5.2, blocked on Loxone `warm_enough`).

Knowledge already distilled: room targets, sensors, per-room rules and how the level is judged
(house mean h, extract air, bathroom floor, qualifying days, settle time): `doc/heating/rooms.md`.
Current settings and loops: `doc/heating/notes.md` "Owner-side configuration". How W follows
curve, `TempDesired` and outdoor: device `heating-curve.md` (VWS-30). Write registers and formats:
device `registers-ehp.md` / `registers-mc-uih.md`; read back every write with `ebusctl read -f`
and log it below. HA writes nothing automatically (`TempDesired` writer removed 12-03; mode
writer disarmed).

## Design approach

- **Design IDs touched:** HPB-1 (`doc/heating/design.md`) is mode-only; no `TempDesired` writer.
  The 2.8 options below would need it back (owner approval, design change).
- **What acts: W**, the whole-degree setpoint `uih/FlowTempDesired`. A lever changes the room level
  only when it changes W for part of the outdoor range. Mean flow ≈ W (HYPOTHESIS: the integral
  balances each cycle; `CompIntegral` / `CompHysteresis` change cycle length, not level).
- **Room response (HYPOTHESIS, fit 2.6):** 1 K of W ≈ 0.65–0.8 K room; 1 K outdoor at fixed W ≈
  0.15–0.2 K room; slab lag 1–2 days. At 0.11 each W band is ≈ 6.4 K of outdoor wide, so rooms
  swing ≈ 1 K across a band: no curve holds ±0.3 K everywhere (step heights fixed, VWS-30).
- **Levers:** `TempDesired` moves the staircase on both axes (half degrees: VWS-30); the slope only
  stretches it along the outdoor axis (too warm mild and right cold: too steep); the outdoor offset
  (owner: 0) is a trim lever, see 0.8. Room-to-room differences are loops, not the curve.
- **Decision table** (a guide, owner 11-28; h over ≥ 4 qualifying days, extract air agreeing, never
  taking the bathroom below 21.7; read fine setpoint and W before, check W moved after; a step that
  leaves W unchanged is no change):

  | House result h | Change | Step |
  |---|---|---|
  | > +0.5 K | `TempDesired` down to the next value that lowers W | from x.0 −0.5; from x.5 −1.0 |
  | < −0.5 K | `TempDesired` up to the next value that raises W | from x.5 +0.5; from x.0 +1.0 |
  | +0.3 … +0.5 K | outdoor offset up (first one is the 0.8 test) | +0.5 K (1 K if rounded) |
  | −0.5 … −0.3 K | outdoor offset down | −0.5 K (or 1 K) |
  | within ±0.3 mild, < −0.3 cold | slope up (compute W per band first) | 0.01 |
  | within ±0.3 cold, > +0.3 mild | slope down | 0.01 |
  | within ±0.3, rooms out of band | no curve change: loops | — |
  | sunny-day overshoot | no change (5.2) | — |

- **Invariants:** no automatic write, no change to the control law, every register read has its
  bridge line and poll.

### Change log (owner settings; earlier rows at `3036d18`)

| When (local) | Setting | Old → new |
|---|---|---|
| 2026-12-03 ≈ 00:00 | curve; `TempDesired`; mode; `TempDesiredLow` | 0.14 → 0.10; 22.0 → 23.0; `auto` → `on`; 21.5 → 20 |
| 2026-12-08 evening | Q350 night step | 21:00–05:45 (low 100 m³/h) |
| 2026-12-08 ≈ 14:57 | curve; `TempDesired` | 0.10 → 0.11; 23.0 → 22.5 (device T67) |
| 2026-12-14 ≈ 07:10 | all ground-floor loops | closed ½ turn each |

Windows to ignore in every analysis: 11-26 20:40–20:47, 11-27 20:15–20:25, 12-02 23:34–23:40,
12-03 06:57–06:58.

## Steps

- [DONE] 0.1–0.7, 0.9, 0.12, 1.x, 2.1–2.7, 3.1 (balancing: 3.1b–d), 3.2, 3.3, 4.3, 4.5–4.10,
  5.1, 6.1. [DROPPED] 0.10, 0.11, 3.1a, 4.1, 4.2, 4.4. Results in the knowledge homes above;
  detail at `3036d18`.
- [TODO] **0.8** Outdoor offset hypotheses, tested at the first offset change the table calls
  for (or earlier if the owner wants it settled): (a) the curve uses the corrected value, (b) the
  unit keeps values finer than 1 K. If (a), +0.5 K moves every edge 0.5 K and averages ≈ −0.12 K
  flow. Side effects (accepted): frost protection, `OtShutdownLimit` and the cooling release move
  with it; re-check before the cooling season. Settles VWS-36. Procedure, mild weather away from
  3 °C and the cut-off:
  1. `read -f`: `ehp OutsideTempOffset` (expect 0), `ehp OutsideTemp`, `uih OutsideTemp`, the
     broadcast, `mc FlowTempDesired`.
  2. `ebusctl write -c ehp OutsideTempOffset 0.5`, read back `-f`: 0.5 → (b) holds; 0 or 1 →
     rounded; error → rejected.
  3. Step 1 again: raw `ehp` unchanged while broadcast/`uih` and the setpoint move → (a) holds.
     Nothing moves → no lever: write 0 back, drop the offset rows.
  Blocked (12-22): the write needs installer access in ebusd (device T70); attempt changed
  nothing. Next: the owner grants ebusd installer access (owner-side ebusd config or `auth`),
  then the procedure as above. Conditions 12-22 08:44 were ideal (raw 3.25, edge +3.4: +0.5 K
  should drop fine 26.5 → 25.0, W 26 → 25).
- [TODO] **2.8** Check the 2.7 forecast at the first spell of ≥ 3 qualifying days near +7…+10 and
  near −7…−10 (daily means of all rooms, extract air 07–20 h, h); correct the fit. The table
  assumed living − bathroom ≈ 1.1 K; after the loop step it is ≈ 0.6–0.8, so the living column
  runs ≈ 0.3–0.5 K high (HYPOTHESIS). Forecast at 0.11 / 22.5 (geoTHERM outdoor):

  | Outdoor | W | Bathroom | Living |
  |---|---|---|---|
  | +10 | 24 | 21.9 | 23.0 |
  | +6 … +9.7 | 25 | 21.9–22.5 | 23.0–23.6 (weak spot, mild) |
  | +3.4 … +6 | 25 | 21.4–21.9 | 22.5–23.0 |
  | −2.9 … +3.4 | 26 | 21.1–22.1 | 22.2–23.2 (held 12-09…21) |
  | −9.3 … −2.9 | 27 | 20.7–21.75 | 21.8–22.85 (weak spot −8.5…−9.3) |
  | −15.7 … −9.3 | 29 | 21.1–22.1 | 22.2–23.2 |

  Edge brackets ≈ ±1.4 K outdoor; fit ±25 %; daily swings average W across an edge. The bathroom
  sits at its band floor (21.6–21.7) at W 26 with afternoon sags to 21.5: watch it first at −3…−9.
  Decides the options:
  - Mild (only if +7…+10 runs warm): one HA trigger, `TempDesired` 22.0 while the 24 h mean of
    geoTHERM outdoor > +7, back to 22.5 below +6.5 (W 24 from +2.9 to +9.3, 23 above).
  - Cold (only if ≥ 3 qualifying days at −7…−10 show the bathroom below 21): the same trigger with
    bands > +7 → 22.0; −7…+6.5 → 22.5; ≈ −7…−9.5 → 23.0 (W 28 instead of 27); below ≈ −10 →
    22.5 (at 23.0 W would be 30 from −8.8). No static fix exists for the 2 K step at x 3.5 (every
    lever only moves the error).
  Both need owner approval and the HPB-1 design change (`TempDesired` writer returns).
  Depends on: weather.
- [DROPPED] **0.13** Does the stop line use W? (UNPROVEN.) Not testable or relevant at 0.11 / 22.5
  (HA statistics 12-20): in the W 25 band fine = W = 25.0, so both lines are 32; at W 26 runs end
  on the integral at VF2 ≈ 31.5, below either line. Revisit only if a setting gives fine ≠ W in
  mild weather. Two runs on 11-23 at W 25 / fine 25.5
  stopped with VF2 max 32.06 and the integral far from 0 (−125, −35): at W + 7, below fine + 7.
  Runs ending on the integral end at +4…+10, not 0. Test: a 1 s log of `ehp/FlowTemp` and
  `ehp/Integral` through one stop at W ≤ 25 (mild afternoons); confirmed → device VWS-2 / VWS-4.
- [TODO] **5.2** Sunny-day `off` via the mode writer, deferred until Loxone `warm_enough`
  publishes. The slab is charged the night before, so a cut at overshoot does little; below 3 °C
  `off` still heats to `TempDesiredLow` (20). Review the mode-writer logic against 0.11 / 22.5
  first (owner, 11-30).

Success metrics, on qualifying days near the middle of an outdoor band: h within ±0.3 K, the
bathroom in band, extract air (07–20 h) flat and consistent with the rooms, every other room in
its band; daily range per room ≤ 1 K (bedroom and kids' room 08–20 h); heating starts ≤ 8/day,
mean run ≥ 20 min.

## Knowledge homes

- Device docs `doc/devices/vaillant-vws-83-2/`: 0.8 → VWS-36.
- `doc/heating/notes.md` "Owner-side configuration": any new setting.
- `doc/heating/rooms.md`: a changed room target or judging rule (owner).
- Story (the 0.13-curve episode, the spike analysis, the curve history) →
  `doc/heating/background.md` at Close, from commits `4956e8a` and `3036d18`.

## Status

- [TODO] 2.8 (weather), 0.8 (blocked: ebusd installer access, T70), 5.2 (blocked on `warm_enough`);
  [DROPPED] 0.13 (not testable at 0.11 / 22.5)
- [DONE] everything else (Steps)
- [TODO] Close

## Close

- [TODO] Close: distil into device docs / note / rooms doc, story → background, delete this plan
  (`doc/KNOWLEDGE.md#K-6`).
