# Heating — tune the heating curve and `TempDesired` for stable room temperatures

Done steps are collapsed; reference material is split into sub-plans (list below). Their full analysis (baseline Part A, the curve tables, the
step 0.6 procedure, the run scans) is in git: this file at commit `4956e8a`; the 11-22 room
readings and the long 2.1 / 4.9 texts at commit `91d6f1b`; the 0.14-period observation tables
(11-23…12-02) and the 2.2 checks at commit `787f8cb`; the evening-rise onsets and the 3.3
Q350 sub-steps at commit `4865daf`.

## Overview

Goal: stable room temperatures from the geoTHERM's own weather compensation alone, that is the
heating curve (slope), `mc/TempDesired` (parallel shift) and the outdoor offset, plus hydraulic
balancing of the floor loops where rooms differ. The goal is the real room temperature measured
by the indoor Ecowitt sensors, not a particular setting (owner). Loxone's `warm_enough` is ignored
for now (its publishing does not update, a separate issue). The `TempDesired` writer is removed
(2026-12-03); the mode writer (`warm_enough`) remains, disarmed. The target is not adapted
dynamically.

Room targets (owner):

| Room | Target | Band (target ± 0.3 K) | Floor | HA sensor (Ecowitt channel) |
|---|---|---|---|---|
| Living room | 22–23 °C | 21.7–23.3 | ground floor | `sensor.wheatherstation_indoor_temperature` (base station) |
| **Bathroom** (binding room, valve open) | 22 °C | 21.7–22.3 | upper floor | `sensor.wheatherstation_temperature_5` |
| Office (valve open) | 22 °C | 21.7–22.3 | upper floor | `sensor.wheatherstation_temperature_3` |
| Bedroom | 21.5 °C | 21.2–21.8 | upper floor | `sensor.wheatherstation_temperature_1` |
| Kids' room (Kilian) | 21.5–22 °C | 21.2–22.3 | upper floor | `sensor.wheatherstation_temperature_2` |
| Whole house (extract air) | ≈ 21.6–21.7 (HYPOTHESIS) | — | all rooms | `sensor.comfoconnect_pro_extract_air_temperature` |
| Dining room (VR 90) | as living | — | ground floor | `sensor.geotherm_heating_rc_room_temp` (`mc/RcRoomTemp`, new, 4.10) |

Owner facts per room (2026-11-28 unless dated); bedroom, Kilian, living room and house geometry in the rooms sub-plan:
- **Office:** valve fully open, upper floor (colder than the ground floor: height, distance,
  balancing), north-west, no sun. **Mondays and Fridays** someone works there all day, which adds
  heat (2026-11-23): leave those days out and judge it over several days, never one.
- **Bathroom:** valve fully open, but less floor heating per m² than the rest of the house, so
  less heat at the same flow; east, morning sun too weak to matter in winter. A temperature spike
  with a humidity spike (`sensor.wheatherstation_humidity_5`) is a shower: leave those hours out.
  Showers: mornings ≈ 06:45–07:00 (owner), but also ≈ 08:30 on weekends and 21–23 h some
  evenings (12-03/04, OBSERVED): cut by humidity, not by the clock. The **binding room**: the
  curve level may not drop below what keeps it in band.
- **Extract air (ComfoAir Q350):** what the ventilation draws from all rooms, the house average
  (owner), the best single view of how the whole house swings (owner, 12-05). Its offset to the
  area-weighted room mean is **not stable** (OBSERVED): −0.40…−0.49 K on 11-27…30, −0.6…−0.8 K
  since the 12-01/02 cold snap (warm ground floor). The 21.6–21.7 target above used the old
  offset: judge by the trend and against the room sensors, not by an absolute value (HYPOTHESIS).
  The airflow step (150 → 100 m³/h at 21:00, back at 05:45 from 12-09; 05:00 before 12-06, 06:45 on 12-06…08) moves it
  ≈ ∓0.2 K: read it on **07–20 h**, inside the day regime under either timer.
  Heat recovery ≈ 0.92, supply ≈ extract − 1.2…−1.4 K, so supply does
  not distort it. The Q350 intake runs through a **ground loop** (owner): its "outdoor" reads
  5–7.6 °C while outside is −6…−1, not an outdoor reference.
- **Area weights** for the house mean (daily means): living + dining (mean of living and VR 90)
  60, bedroom 24, office 15, bathroom 15, Kilian 14. The same weights over the targets give
  **22.11**; h = house mean − 22.11.
- **VR 90 (`mc/RcRoomTemp`):** dining room, other sensor type: may be offset like the outdoor
  sensors. 22.38 on 11-28 ≈ 10 h against living 22.3–22.6.

No other YAML references the room sensors.

Outdoor: the weatherstation `sensor.wheatherstation_outdoor_temperature` and the machine's own
`sensor.geotherm_heating_outdoor_temp` (north side, no sun). Sun:
`sensor.wheatherstation_solar_radiation`. Machine: geoTHERM exclusiv **VWS 83/2**: device doc
`doc/devices/vaillant-vws-83-2/` (manuals in its README; heating curves: `heating-curve.md`).

**All settings go over ebus (owner, 2026-11-22).** Register table, formats and commands:
the runs sub-plan. Read back every write with `ebusctl read -f` and log it in the change log
(history sub-plan). HA writes nothing automatically.

**Sub-plans (read-when).** Each is a complete plan and holds material moved unchanged:
- `plans/heating-curve-tuning-history.md`: read before analysing a past period (the owner-settings
  change log: which setting ran when, which windows to cut), before comparing with the baseline, or
  for the daily tables 11-22…12-11 and the detail of done steps 1.x and 2.1-2.5. Windows to ignore in
  every analysis: 11-26 20:40-20:47, 11-27 20:15-20:25, 12-02 23:34-23:40, 12-03 06:57-06:58.
- `plans/heating-curve-tuning-runs.md`: read before writing a setting over ebus (register, format,
  command) and before reasoning about compressor runs, the integral, the stop line (4.9).
- `plans/heating-curve-tuning-decision-table.md`: read before proposing any change of
  `TempDesired`, the outdoor offset or the slope (which house result h calls for which change).
- `plans/heating-curve-tuning-rooms.md`: read when judging the bedroom, Kilian or the living room,
  or the house geometry.

## Design approach

- **Design IDs touched:** HPB-1 (`doc/heating/design.md`) is mode-only; HA has no `TempDesired`
  writer, so a hand value is never overwritten.
- **What the compressor acts on: W**, the whole-degree setpoint. How the unit computes it for any
  curve, `TempDesired` and outdoor value: device
  `heating-curve.md` (VWS-30). Mean flow ≈ W (HYPOTHESIS, runs sub-plan). A lever changes the room level only when it changes W, at
  least for part of the outdoor range. Room response (HYPOTHESIS, fit in 2.6/2.7): 1 K of W ≈
  0.65–0.8 K room; 1 K outdoor at fixed W ≈ 0.15–0.2 K room.
- **Levers:**
  - **`TempDesired`** moves the staircase along both axes; its half-degree effect on W (x.0 vs
    x.5) and on the edges: device VWS-30.
  - **Curve slope** only stretches the staircase along the outdoor axis (edges 0.7 / curve K
    apart), never the step heights (device VWS-30). Too warm mild and right cold: too steep; right
    mild and too cold cold: too flat.
  - **Outdoor offset** (owner: 0 now). A tuning lever (owner): the rooms are the reference, so
    which outdoor sensor is "right" does not matter. Two working HYPOTHESES, tested at the first
    offset change (0.8): (a) the curve uses the corrected value; (b) the controller keeps values
    finer than whole K (0.5 K assumed). If (a) holds, a positive offset makes the geoTHERM read
    warmer, lowers the flow and moves the curve's jumps along the outdoor axis by the offset;
    averaged ≈ 0.12 K flow per 0.5 K at slope 0.14, a trim finer than `TempDesired`. Side effects
    (accepted): frost protection ("below 3 °C"), the AT-Abschaltgrenze and the cooling release
    move with it. Log the offset with every change; re-check it before the cooling season.
  - **Room-to-room differences** are hydraulics or room losses: Phase 3, no lever above fixes them.
- **Judging: the whole house, no single arbiter (owner, 2026-11-28, 12-08).** The curve sets
  the **level**: the house mean (h, area weights) and the **extract air** trend (07–20 h) must
  agree. The **bathroom** (valve open, structurally low) is the floor: the level may not drop
  below what keeps it in band. The office is one room among the others (Mondays and Fridays left
  out). How the heat is **split** between rooms (a spread with rooms at both band edges) is
  Phase 3, not the curve. Judged per curve level and outdoor band (below, 2.7).
- **Judge per curve level, not only per outdoor class.** At 21.5 / 0.14 the curve has two levels
  between −7 and +2 °C (0.7): 26.5 from −3.5 to +1.4 and 28.5 below −3.5. "Days at 26.5" and
  "days after a night at 28.5" answer different questions: the first the level (`TempDesired`),
  the second the cold step (slope or offset).
- **Order:** level first (h within ±0.3), then the split (Phase 3). One change at a time, each
  followed by the settle time.
- **Qualifying days:** not sunny, that is a daytime radiation mean (sunrise to sunset, `sun.sun`)
  ≤ 120 W/m² (owner, 2026-12-03; replaces a 24 h mean < 25 W/m² that the owner never set). A
  clear December day is expected to peak at 300–500 W/m²; 11-20…12-03 the daytime mean was 8–76,
  so all of these days qualify. Cold class: daily outdoor mean < 3 °C; mild:
  > 7 °C. Comparable: same class, daily means within ±2 K. With one class only, only
  `TempDesired` or the offset may change; slope rows need both classes.
- **Settle time:** ≥ 4 full qualifying days after a change before the next evaluation.
- **Interactions:** run length is set by the integral (Observations); floor protection =
  `FlowTempMax` + `CompHysteresis` + 2 K at VF2 (device VWS-7); frost protection (`off` below
  3 °C still heats to `TempDesiredLow`, 20 °C here) (device VWS-6).
- Invariants: no automatic write, no change to the control law, every register read has its
  bridge lines and poll (note "Invariants").

## Open curve hypotheses (from the baseline)

- (a) The geoTHERM outdoor value is offset from the weatherstation (first night ≈ 1 K colder).
  Damping refuted (jumps fall in the same 5 min as the edge crossing). Step 0.5, informative only.
- (b), (f) answered: the unit follows a staircase, not the formula (device VWS-30). Still open:
  whether the outdoor offset moves the edges (0.8).

## Steps

### Phase 0 — verify and record

- [DONE] **0.1–0.4, 0.6, 0.9, 0.12** Baseline, curve 0.14, owner answers, HA additions; half
  degrees of `TempDesired` move the fine setpoint; hydraulic plan 6 (device VWS-2, -4, -7, -18);
  every hot-water charge ends with a 2–4 min heating tail (device VWS-13). [DROPPED] **0.10**
  (panels are manual inputs only, device VWS-24).
- [DONE] **0.5** Machine outdoor value vs weatherstation (informative only; closed 12-18, result in
  the history sub-plan "Observations"): ≈ 0 overcast, geoTHERM up to −2.5 K colder on clear
  nights, up to +3.4 K warmer on bright days. Not acted on (rooms are the reference).
- [DONE] **0.7** Setpoint steps mapped by ebus sweeps 12-02/03 → device VWS-30 (T65, T66).
- [TODO] **0.8** Outdoor offset hypotheses (a) and (b). Tested when the Phase 2 table first calls
  for an offset change. Settles VWS-36 (format: device `registers-ehp.md`; no report of a
  non-integer write found, manuals cover only the panel's 1 K steps). Test, in mild weather away
  from 3 °C and the cut-off:
  Procedure and baseline values for step 1: runs sub-plan, "Step 0.8 test procedure".
- [DROPPED] **0.11** `TempDesired`-only write vs compressor (device VWS-25): no planned write
  leaves W unchanged (2.7: fixed setting, the optional trigger moves W); history too short
  (states kept 14 days). Test design at commit `b7679a9`.

### Phase 1 — settle the current setting

- [DONE] **1.1** Ended early 11-22: office +0.9, gap to living 0.35–0.4 K → Phase 2.
- [DONE] **1.2** Settled days evaluated 11-28 ("Observations", settle week): office-to-living gap
  0.3–0.4 K → Phase 2 continues, no balancing yet.

### Phase 2 — tune, one change at a time

The decision table and its rules: the decision-table sub-plan. Done 2.1-2.4: history sub-plan.

- [DONE] **2.5** Flatter staircase: curve 0.10, `TempDesired` 23.0, mode `on`, `TempDesiredLow` 20
  (owner, 2026-12-03 ≈ 00:00); table and checks: history sub-plan "Step 2.5". **Evaluated 12-08**
  (12-04…07, qualifying, outdoor −2.5…−4): level right (h +0.11…+0.14, extract air 07–20 h flat at
  21.7), split wrong (living 22.8–22.9, office 22.34–22.47, bathroom 21.70 without showers,
  bedroom 08–20 h 21.29 falling). No curve change possible: W up lifts the bathroom but pushes
  living over 23, W down takes the bathroom out. Replaced by 2.7 (2026-12-08).
- [DONE] **2.6** Will 0.10 / 23.0 hold across the outdoor range (owner, 12-08)? FORECAST
  (HYPOTHESIS), steady-state fit: room = now + 0.65…0.8 × ΔW + 0.15…0.2 × Δoutdoor, anchor 12-06/07
  (W 27, geoTHERM −3.0, bathroom 21.75, living 22.85). It reproduces the baseline P1 (W 26 at +4.6:
  bathroom 22.65, fit 22.2–22.8), 11-29/30 (W 26 at −2: bathroom heading to 21.3, fit 21.2–21.4) and
  11-27/28. Slab lag 1–2 days, sun and the geoTHERM sensor's swings (step 0.5) come on top.
  Result for 0.10/23.0: living over 23 at 0…+2 and −5…−7, bathroom ≤ 21 at ≈ −12, 2 K W jump at +2.
  - Answers: (a) warmer to 0…+2: yes, overheats ≈ 0.5–1 K (W stays 27 up to +2); above +2 slightly
    cool, right around +5. (b) −10: bathroom and bedroom cool out of band by ≈ 0.2–0.7 K, ground
    floor in band; −5…−7 runs warm. → 2.7.
  - Why: 1 K of W matches ≈ 3.5–5 K outdoor, but each step holds 7 K (0.7 / 0.10), so rooms swing
    ≈ 1–1.4 K across a band; no curve holds ±0.3 K everywhere (step heights fixed, VWS-30); a
    steeper curve narrows the bands (0.14: 5 K, ≈ 0.75–1 K swing).
  - The split does not depend on this: living − bathroom 0.7–1.2 K at every W and outdoor seen
    (P1 0.68, P2 1.00, 11-27…30 0.74–0.94, 12-04…07 0.78–1.16).
  - The "check the fit at the first spells" item moved to 2.7.
- [DONE] **2.7** Fewest `TempDesired` changes: curve **0.11**, `TempDesired` **22.5** (owner,
  2026-12-08 ≈ 14:57, change log). Owner goal (12-08): stable temperature over +10 … −10 °C; slightly
  out of band in one room is fine, but living constantly above 23 is too high and bathroom below 21
  too low. Owner rejected moving the curve into HA (flat curve, HA writes `TempDesired` every
  step): wants the least `TempDesired` changes. All below HYPOTHESIS unless stated.
  - Why: a half-degree `TempDesired` makes the steps up to x 3.5 1 K each, and 0.11 puts the edges
    ≈ 6.4 K apart (edges and W per band: device VWS-30). Target level bathroom ≈ 21.5 / living ≈ 22.6 with today's split (living − bathroom
    ≈ 1.1 K). CONFIRMED (read-back 12-08 ≈ 15:00): the step at +0.06 gives fine 26.5, W 26.
  - Forecast (geoTHERM outdoor | W | bathroom | living):

    | Outdoor | W | Bathroom | Living |
    |---|---|---|---|
    | +10 | 24 | 21.9 | 23.0 |
    | +6 … +9.7 | 25 | 21.9–22.5 | 23.0–23.6 (weak spot, mild) |
    | +3.4 … +6 | 25 | 21.4–21.9 | 22.5–23.0 |
    | −2.9 … +3.4 | 26 | 21.1–22.1 | 22.2–23.2 |
    | −9.3 … −2.9 | 27 | 20.7–21.75 | 21.8–22.85 (weak spot −8.5…−9.3) |
    | −15.7 … −9.3 | 29 | 21.1–22.1 | 22.2–23.2 |

    Versus 0.10/23.0 it removes the 0…+2 overheat (most common winter range) and the 2 K jump at
    +2. The unit follows the live outdoor value, so daily swings average W across an edge (a −9 day
    runs partly at 27, partly at 29): the weak spots are smaller than the table.
  - Uncertainties: edge brackets (device VWS-30, up to ≈ ±1.4 K outdoor); fit sensitivity ±25 %; 0.11/22.5 itself not swept, but follows the rule confirmed for 0.03–0.14.
  - Settle check PASSED (12-14, days 12-09…13, outdoor +1.4…+4.3, W 26 mostly; history
    "Observations"): h −0.20…+0.12, extract air steady, bathroom 21.6–21.8 (weekdays 0.1 K under
    band, accepted), living means 22.3–22.8 (peaks 23.3), other rooms in band, starts ≤ 8/day.
    Matches the forecast row −2.9…+3.4. No setting change. Confirmed again after the loop step
    (12-16/17, h −0.07…−0.16). The forecast check at mild and cold spells moved to 2.8 (12-18).
  - Option (only if +7…+10 runs warm): one HA trigger, `TempDesired` 22.0 while the 24 h mean of
    geoTHERM outdoor > +7, back to 22.5 below +6.5 (0.11/22.0 gives W 24 from +2.9 to +9.3, 23
    above; forecast living 22.4–22.8 at +7…+10). Writes only in shoulder seasons. Needs owner
    approval and a design change (HA `TempDesired` writer returns, HPB-1; writer removed 12-03,
    step 5.1).
  - Cold weak spot (−8.5…−9.3, bathroom ≈ 20.7): the fixed 2 K step at x 3.5 (device VWS-30).
    No static fix: the slope, `TempDesired` and the outdoor offset each move every edge or every
    band's W, so the error only moves (steeper: living ≈ 23.5 at ≈ −7; TD +0.5: overheats
    0…+2). The edge is already placed about evenly between the two sides. Daily swings and slab lag make it smaller
    than the table (HYPOTHESIS).
  - Option, cold (owner, 12-08: only after 3.1 rebalancing and only if a spell of ≥ 3 qualifying
    days at −7…−10 shows the bathroom below 21): the same HA trigger as the mild option, extended
    to three bands on the 24 h mean of geoTHERM outdoor, each band edge with hysteresis:
    > +7 → 22.0 (mild option); −7…+6.5 → 22.5; ≈ −7…−9.5 → 23.0 (W 28 instead of 27 at the cold
    end of the band); below ≈ −10 → 22.5 again (at 23.0 W would be 30 from −8.8, overheating). A few
    writes per cold spell. Needs owner approval and the same HPB-1 design change as the mild option.
  - Then 3.1 balancing adds margin (smaller split).
  Depends on: 2.6.
- [TODO] **2.8** Check the 2.7 forecast table at the first spell of ≥ 3 qualifying days near
  +7…+10 and near −7…−10 (daily means of all rooms, extract air, h); correct the fit. Compare
  with the split after 3.1c (living − bathroom ≈ 0.65, not 1.1 as the table assumes): the
  table's living column runs ≈ 0.4 K high (HYPOTHESIS). Decides the mild and cold options in 2.7.
  Depends on: 2.7, weather.

Success metrics, on qualifying days near the middle of an outdoor band (2.7): h within ±0.3 K,
the bathroom in band, extract air (07–20 h) flat day to day and consistent with the room
sensors, every other room in its band (living upper bound only after Phase 3); daily min/max range per room ≤ 1 K (bedroom and Kilian
08–20 h); heating starts ≤ 8/day and mean run ≥ 20 min.

### Phase 3 — room imbalance (owner)

The upper-floor rooms run 0.5–1.0 K below the living room (Baseline). The curve shifts every room
together, the pump speed cannot be set (device VWS-23), no flow meters.

- [DONE] **3.1** Hydraulic balancing (closed 12-22: spread accepted after one ½ turn): the
  split is wrong at the right level (2.5 evaluated 12-08:
  living − bathroom 0.8–1.2 K, rooms at both band edges, at every outdoor value seen, 2.6). Owner:
  wait until 2.7 has settled. Candidates: the living-room loop(s) (3.1c) and/or the office loop, one small
  step at a time; the office then stops being a fully-open room.
  - **3.1a** [DROPPED] Room causes and the open staircase's net gain or loss: owner 12-18, not
    tested, not important (the loop step lifted the upper rooms either way). Test design and
    hypothesis at commit `9ff2d97`.
  - **3.1b** [DONE] Loop valve settings (owner 12-14): marks are coarse, most loops ≈ 0.5 L;
    ground floor closed ½ turn each (3.1c). No per-loop list (closed 12-18).
  - **3.1c** [DONE] Owner closed **all ground-floor loops** ½ turn each (12-14 ≈ 07:10, change
    log). Expected (HYPOTHESIS): living and dining fall, the upper
    rooms (bathroom first) gain a little; lower total flow widens the flow-return spread (≈ 8 K
    before), which can shorten runs: check starts and mean run length. Living at 22.3–22.8 and the
    bathroom at the band floor: if h drops below −0.3 after settling, that is a `TempDesired`
    question (decision table), not a reason to undo the step.
  - **3.1d** [DONE] After ≥ 4 full qualifying days from the loop step (12-15…18, evaluate from
    12-19), evaluate as
    1.2 (living − bathroom was 0.73–0.9 K on 12-09…13): repeat 3.1c or accept the spread.
    Early read 12-14/15 (history "Observations"): ground floor ≈ −0.2 K vs the weekdays before,
    upper rooms flat, living − bathroom 0.55, h −0.28; confounded by W 25 (mild) on both days.
    Compare like with like: weekdays at W 26 with outdoor +1…+4 (12-16…18 if the weather holds)
    against 12-09…11 (living − bathroom 0.73–0.79, h −0.14…−0.20). Decide on the split first; if
    h then sits below −0.3 at W 26, that is the decision table (`TempDesired` 23.0 may have room
    now that living runs lower, HYPOTHESIS: re-check its 0…+2 overheat with the new split).
    12-16 (first matched day, W 26, outdoor +1.4, vs 12-09): ground floor level, upper rooms
    +0.1…+0.4, living − bathroom 0.65, h −0.07, every room in band. Leaning (HYPOTHESIS): accept
    the spread rather than a second ½ turn; no `TempDesired` question at this h.
    12-17 (W 26, outdoor +0.6, vs 12-09; history "Observations"): same picture, living − bathroom
    0.63, h −0.16, every room in band on the daily mean; the upper rooms sag in the afternoon at
    W 26 (bathroom to 21.5, bedroom to 21.1 at 17–20 h). Leaning unchanged. 3.1d uses 12-16…18
    (12-15 ran at W 25).
    **Decided 12-22 (owner): accept the spread, no second ½ turn** (history "Observations",
    12-18…21): 12-16…18 living − bathroom 0.65 / 0.63 / 0.62 (before 0.73–0.79), h −0.07…−0.16,
    every room in band on the daily mean. Open, not balancing: the bathroom at the band floor
    (21.6–21.7) and the afternoon sag of the upper rooms → 2.8 / the decision table.
  Depends on: 2.7 settled (owner).
- [DONE] **3.2** After any manifold change: settle ≥ 4 qualifying days, log it, continue Phase 2.
  Settled 12-15…21 (7 days), logged in the change log; Phase 2 continues with 2.8.
  Depends on: 3.1.
- [DONE] **3.3** Night rise in bedroom and Kilian (+0.4–0.8 K from ≈ 21:00): occupancy, not the
  Q350. The night step is the unit's own week program (`switch.comfoconnect_pro_auto_mode`). Its
  end moved 05:00 → 06:45 (12-06…08): the extract-air step moved with it, the rooms' morning
  turn stayed at 07–08 h (people getting up, owner). 50 m³/h less air ≈ 20 W less cooling for
  the whole house: too small. Owner set 21:00–05:45 (12-08, change log); timer not a lever.

### Phase 4 — HA additions

- [DONE] **4.3, 4.5–4.8** Curve sensor, hand setter, fine setpoint and "Curve check", geoTHERM
  outdoor sensor, VF2 (#186, #188–#190). [DROPPED] 4.1 (owner: not needed), 4.2, 4.4.
- [DONE] **4.9** W from `uih/FlowTempDesired` (#191), stop line unavailable while W is 0 (hot
  water, #194). Whether the unit's stop line uses W: open, see the runs sub-plan "How runs start and end".
- [DONE] **4.10** `sensor.geotherm_heating_rc_room_temp` from `mc/RcRoomTemp` (VR 90 dining
  room, corrected value; passive `uw`, device T63; bridge line `topic ebusd/mc/RcRoomTemp in 0`).
  Live since 11-28, updates ≈ every 2 min.

### Phase 5 — mode writer and sunny-day exception

- [DONE] **5.1** The `TempDesired` writer is removed (2026-12-03); `TempDesired` is set by hand
  only, nothing to arm or restore.
- [TODO] **5.2** Deferred until `warm_enough` works, via the mode writer (still disarmed): switch `off` only on very sunny days; the
  slab is charged the night before, so a cut at the moment of overshoot does little. Below 3 °C
  `off` still heats to `TempDesiredLow`. Depends on: 2.2, `warm_enough` fixed.
  Mode-writer logic: review against the final curve (2.7) after tuning is done (owner,
  2026-11-30); the frost floor is 20 again and the mode `on`.

### Phase 6 — geoTHERM device knowledge

- [DONE] **6.1** Device docs `doc/devices/vaillant-vws-83-2/` (#193); facts confirmed later in
  0.7, 0.8, 2.x go straight there.

## References

Manuals (with pages per topic), the ebusd catalog and the Kühne formula (used below 0.2): the
References table of `doc/devices/vaillant-vws-83-2/README.md`.

## Knowledge homes

- geoTHERM device docs (`doc/devices/vaillant-vws-83-2/`, 6.1): every unit fact confirmed here, graded by origin,
  incl. what does not work; the curve-step and offset results of 0.7 and 0.8.
- `doc/heating/notes.md` "Owner-side configuration": the settled curve, `TempDesired`
  and offset values, the room targets and the judging indicators (house mean h, extract air, bathroom floor), the
  loop valve settings after 3.1. Unit
  facts only as anchored one-liners.
- Design doc: HPB-1 is mode-only; no further change expected (K-4.1).
- Story (the 0.13 episode, the spike analysis) → `doc/heating/background.md` at Close,
  from commit `4956e8a` of this file.

## Status

Done steps are in the step lists above; this lists the open state.
- [TODO] 0.8 (offset test at the first offset change); [DROPPED] 0.10, 0.11
- [TODO] 2.8 forecast check at the first spells near +7…+10 and −7…−10 (HYPOTHESIS); options in
  2.7: HA trigger for 22.0 above +7 / 23.0 at −7…−9.5 (owner approval, design change)
- [TODO] 5.2 deferred until `warm_enough` works; mode-writer review against 2.7 after tuning (owner)
- [DONE] 0.1–0.5, 0.6, 0.7, 0.9, 0.12, 1.x, 2.1–2.7, 3.1, 3.2, 3.3, 4.3, 4.5–4.10 (Phase 4 done), 5.1, 6.1;
  [DROPPED] 3.1a, 4.1, 4.2, 4.4
- [TODO] Close; sub-plans (history, runs, decision-table, rooms) close with it

## Close

- [TODO] Close: distil into device docs / note / design / skill, story → background, update
  pointers, delete this plan (`doc/KNOWLEDGE.md#K-6`).
