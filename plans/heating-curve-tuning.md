# Heating — tune the heating curve and `TempDesired` for stable room temperatures

Done steps are collapsed to one line. Their full analysis (baseline Part A, the curve tables, the
step 0.6 procedure, the run scans) is in git: this file at commit `4956e8a`; the 11-22 room
readings and the long 2.1 / 4.9 texts at commit `91d6f1b`; the 0.14-period observation tables
(11-23…12-02) and the 2.2 checks at commit `787f8cb`.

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
| **Bathroom** (indicator, valve open) | 22 °C | 21.7–22.3 | upper floor | `sensor.wheatherstation_temperature_5` |
| **Office** (indicator, valve open) | 22 °C | 21.7–22.3 | upper floor | `sensor.wheatherstation_temperature_3` |
| Bedroom | 21.5 °C | 21.2–21.8 | upper floor | `sensor.wheatherstation_temperature_1` |
| Kids' room (Kilian) | 21.5–22 °C | 21.2–22.3 | upper floor | `sensor.wheatherstation_temperature_2` |
| Whole house (extract air) | ≈ 21.6–21.7 (HYPOTHESIS) | — | all rooms | `sensor.comfoconnect_pro_extract_air_temperature` |
| Dining room (VR 90) | as living | — | ground floor | `sensor.geotherm_heating_rc_room_temp` (`mc/RcRoomTemp`, new, 4.10) |

Owner facts per room (2026-11-28 unless dated):
- **Office:** valve fully open, upper floor (colder than the ground floor: height, distance,
  balancing), north-west, no sun. **Mondays and Fridays** someone works there all day, which adds
  heat (2026-11-23): leave those days out and judge it over several days, never one.
- **Bathroom:** valve fully open, but less floor heating per m² than the rest of the house, so
  less heat at the same flow; east, morning sun too weak to matter in winter. A temperature spike
  with a humidity spike (`sensor.wheatherstation_humidity_5`) is a shower: leave those hours out.
  Showers: mornings ≈ 06:45–07:00 (owner), but also ≈ 08:30 on weekends and 21–23 h some
  evenings (12-03/04, OBSERVED): cut by humidity, not by the clock. The **binding room**: the
  curve level may not drop below what keeps it in band.
- **Bedroom, Kilian:** valves throttled a little on purpose (wanted cooler); south: the house
  automation lets the sun in but prevents overheating; both rise 0.4–0.8 K at night (judge on
  08–20 h). Kilian goes to bed ≈ 21:00 (owner); the bedroom rises too although nobody sleeps
  there yet, so people are not the only cause (3.3). The bedroom sensor was moved to a neutral
  spot on or before 2026-11-21 (older bedroom data overstate it).
- **Living room:** large, often occupied, electronics: internal gains. It stands for the whole
  ground floor (kitchen, dining). Sun overheating on sunny days is accepted. Last year's
  balancing throttles the ground floor a bit so the upper floor gets more flow.
- **Extract air (ComfoAir Q350):** what the ventilation draws from all rooms, the house average
  (owner), the best single view of how the whole house swings (owner, 12-05). Its offset to the
  area-weighted room mean is **not stable** (OBSERVED): −0.40…−0.49 K on 11-27…30, −0.6…−0.8 K
  since the 12-01/02 cold snap (warm ground floor). The 21.6–21.7 target above used the old
  offset: judge by the trend and against the room sensors, not by an absolute value (HYPOTHESIS).
  The airflow step (150 → 100 m³/h ≈ 21:00, back 05:00, 06:45 from 12-06) moves it ≈ ∓0.2 K: compare only within
  one flow regime (07–20 h since the 12-05 timer change, 06–20 h before).
  Heat recovery ≈ 0.92, supply ≈ extract − 1.2…−1.4 K, so supply does
  not distort it. The Q350 intake runs through a **ground loop** (owner): its "outdoor" reads
  5–7.6 °C while outside is −6…−1, not an outdoor reference.
- **House geometry (owner, 12-05):** ground floor ≈ 75 m², living + dining one open space of
  ≈ 60 m²; upper floor ≈ 75 m²: bedroom ≈ 24, Kilian ≈ 14, office ≈ 15, bathroom ≈ 15, plus
  corridor. An open staircase in the north joins both floors and also reaches the basement
  (walls and a door there, but the stair is noticeably cooler at the bottom). Whether the open
  stair is a net heat gain for the upper floor (warm air rising from the ground floor) or a loss
  (cool air from the basement stair) is OPEN (3.1a).
- **Area weights** for a house mean: living + dining (mean of living and VR 90) 60, bedroom 24,
  office 15, bathroom 15, Kilian 14.
- **VR 90 (`mc/RcRoomTemp`):** dining room, other sensor type: may be offset like the outdoor
  sensors. 22.38 on 11-28 ≈ 10 h against living 22.3–22.6.

No other YAML references the room sensors.

Outdoor: the weatherstation `sensor.wheatherstation_outdoor_temperature` and the machine's own
`sensor.geotherm_heating_outdoor_temp` (north side, no sun). Sun:
`sensor.wheatherstation_solar_radiation`. Machine: geoTHERM exclusiv **VWS 83/2**: device doc
`doc/devices/vaillant-vws-83-2/` (manuals in its README; heating curves: `heating-curve.md`).

**All settings go over ebus (owner, 2026-11-22).** For this automation the VR 90/3 and the unit's
own menus are manual inputs only: they write a setting only when someone changes it there, and
their whole-number entry steps do not limit the bus, so 0.5 K `TempDesired` writes are fine
(device VWS-24). What counts is the ebus register format and what the controller does with it
(decodes: device `registers-*.md`):

| Setting | Register (catalog) | Bus format | How |
|---|---|---|---|
| `TempDesired` | `mc/TempDesired` (`0e3200`) | D1C, 0.5 K | `number.geotherm_heating_temp_desired` (#186) or `ebusctl write -c mc TempDesired 21.5` |
| Curve slope | `mc/HeatingCurve` (`0e3500`) | UIN ÷ 100, 0.01 | `ebusctl write -c mc HeatingCurve 0.14` (no HA setter) |
| Outdoor offset | `ehp/OutsideTempOffset` (`0ec300`, installer level) | D2C, 1/16 K | `ebusctl write -c ehp OutsideTempOffset 0.5` |

Read back every write with `ebusctl read -f` and log it in the change log. HA writes nothing
automatically.

## Design approach

- **Design IDs touched:** HPB-1 (`doc/heating/design.md`) is mode-only; HA has no `TempDesired`
  writer, so a hand value is never overwritten.
- **What the compressor acts on: the whole-degree setpoint** W = floor(`mc/FlowTempDesired`),
  passed on by `uih` (device VWS-3). Runs end at integral ≈ 0,
  so the mean flow ≈ W (HYPOTHESIS). A lever changes the room level only when it changes W, at
  least for part of the outdoor range. 1 K of W ≈ 0.6–0.7 K room (rough estimate, HYPOTHESIS).
- **Levers:**
  - **`TempDesired`** shifts the curve in parallel: from a `TempDesired` ending in .0 a −0.5 K
    step lowers W by 1 K and a +0.5 K step does nothing; from one ending in .5 it is the other way
    round (device VWS-25). Near a jump of the curve the half degree may also move the jump by
    ≈ 0.5 K outdoor (HYPOTHESIS, 0.7).
  - **Curve slope** sets the balance between cold and mild weather. Too warm mild and right cold:
    too steep; right mild and too cold cold: too flat. Step 0.01 ≈ 0.25 K flow mild, ≈ 0.45 K at
    −10 °C (Kühne formula; below 0.2 the formula is the only model, HYPOTHESIS).
  - **Outdoor offset** (owner: 0 now). A tuning lever (owner): the rooms are the reference, so
    which outdoor sensor is "right" does not matter. Two working HYPOTHESES, tested at the first
    offset change (0.8): (a) the curve uses the corrected value; (b) the controller keeps values
    finer than whole K (0.5 K assumed). If (a) holds, a positive offset makes the geoTHERM read
    warmer, lowers the flow and moves the curve's jumps along the outdoor axis by the offset;
    averaged ≈ 0.12 K flow per 0.5 K at slope 0.14, a trim finer than `TempDesired`. Side effects
    (accepted): frost protection ("below 3 °C"), the AT-Abschaltgrenze and the cooling release
    move with it. Log the offset with every change; re-check it before the cooling season.
  - **Room-to-room differences** are hydraulics or room losses: Phase 3, no lever above fixes them.
- **Judging: indicators, no hard rule (owner, 2026-11-28).** The curve has to serve the rooms
  whose valves are already fully open, since a valve cannot give them more: the **office** and
  the **bathroom** (structurally low). Rooms with headroom (bedroom, Kilian throttled; living with
  internal gains and accepted sun) are trimmed by valves (Phase 3), not by the curve. The
  **extract air** (its day-to-day trend in one flow regime, owner facts) says whether the house as a
  whole is warming or cooling; the VR 90 and living room
  stand for the ground floor. A change needs these to agree, judged per curve level (below).
- **Judge per curve level, not only per outdoor class.** At 21.5 / 0.14 the curve has two levels
  between −7 and +2 °C (0.7): 26.5 from −3.5 to +1.4 and 28.5 below −3.5. "Days at 26.5" and
  "days after a night at 28.5" answer different questions: the first the level (`TempDesired`),
  the second the cold step (slope or offset).
- **Order (owner):** office-to-living gap > 0.5 K → Phase 3 before Phase 2. One change at a time,
  each followed by the settle time.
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

## Change log (owner settings)

| When (local) | Setting | Old → new | Evidence |
|---|---|---|---|
| 2026-11-14 – 11-16 | Curve 0.15 → 0.13; `TempDesired` writer episode; mode `off` for a day (HYPOTHESIS) | — | the 0.13 episode, detail at commit `4956e8a` |
| 2026-11-20 evening (read back 22:14) | Heating curve | 0.13 → 0.14 | Owner |
| 2026-11-20 22:01:44 | `TempDesired` | 22 → 22.5 | Owner: written by HA (writer armed ≈ 3 s) |
| 2026-11-20 22:01:47 | Comfort control | on → off | Owner |
| on or before 2026-11-21 | Bedroom sensor | moved to a neutral spot | Owner |
| 2026-11-21 evening | Heating curve | 0.14 → ? → 0.14 | Owner test; the setpoint followed within minutes, compressor running |
| 2026-11-22 08:43:17 | `TempDesired` | 22.5 → 22.0 | Owner, hand setter (2.1). Fine 27.5 → 27.0, W stayed 27 |
| 2026-11-22 08:43:21 | `input_number.heating_comfort_temp` | 21.5 → 21.0 | Owner, keeps the knob 1 K below `TempDesired` (5.1) |
| 2026-11-22 10:10 – 10:40 | `TempDesired` | 22.0 → 22.5 → 22.0 | Owner, `uih` test; set back within 1 h, settle time not restarted |
| 2026-11-22 17:07:45 | `TempDesired` | 22.0 → 21.5 | Owner, hand setter (2.1), during hot water. Forced reads after it: `mc` 26.5, `uih` 26.00 (was 27.0 / 27): W −1 K |
| 2026-11-22 17:07:57 | `input_number.heating_comfort_temp` | 21.0 → 20.5 | Owner, 1 K below `TempDesired` (5.1) |
| 2026-11-26 20:40 – 20:47 | unknown (fine 26.5 → 25, W 26 → 25, outdoor flat −0.62) | set back | Owner test, setting unknown; compressor off. **Ignore this window in every analysis** |
| 2026-11-27 08:16 – 08:21 | Raumaufschaltung | Keine → Thermostat → Keine | Owner test (device T58): heating mode off ≈ 5 min, setpoint 0 |
| 2026-11-27 20:15 – 20:25 | unknown (W 26 → 29, fine unchanged 26.5) | set back | Owner test, setting unknown; compressor off. **Ignore this window in every analysis** |
| 2026-11-27 20:56 – 21:15 | VR 90 cooling mode, Raumaufschaltung | off → auto → off; Keine → Thermostat → Keine | Owner test (device T62) |
| 2026-11-30 19:01 – 19:03 | `TempDesired`; `TempDesiredLow`; mode; HK2 program | 21.5 → 22.0; 20 → 21.5; `on` → `auto`; 00–08 + 16–24 h every day | Owner at the panel (2.4). `read -f`: 22.0, 21.5, auto, `Timer_*` `00:00–08:00;16:00–-:-;Mo_Su`, `mc/Mode` daynight `day`, `mc` / `uih` W 27.0 (was 26) at −1.1 |
| 2026-12-02 23:34 – 23:40 | `HeatingCurve`, `TempDesired` | sweep 0.14 / 0.12 / 0.11 / 0.10 × 17…25, restored to 0.14 / 22.0 | Owner-consented ebus sweep (0.7, device T65), each value held seconds. **Ignore this window in every analysis** |
| 2026-12-03 ≈ 00:00 | `HeatingCurve`; `TempDesired`; mode; `TempDesiredLow` | 0.14 → 0.10; 22.0 → 23.0; `auto` → `on`; 21.5 → 20 | Owner at the panel (2.5). `read -f` 00:01: 0.10, 23.0, on, 20.0, `mc` fine 28.0 at −5.75 (was 29), `uih` 28.00 after ≈ 50 s |
| 2026-12-03 06:57 – 06:58 | `HeatingCurve` | sweep 0.09 … 0.03 at 23.0, restored to 0.10 | Owner-consented ebus sweep (device T66), each value held seconds. **Ignore this window in every analysis** |
| 2026-12-05 (day) | Q350 week program, night step (low 100 m³/h) | 21:00–05:00 → **21:00–06:45** | Owner at the Q350 (3.3); 150 m³/h now ≈ 14.25 h/day (≥ 12 h rule). Next 05:00 → 06:45 step expected 12-06 |
| before 2026-11-21 | `CompHysteresis` | likely 6 → 7 K | Owner, during the cycling tuning |
| unchanged | everything else | — | current values: the note's "Owner-side configuration" |

## Baseline (summary of Part A, 2026-11-21)

Room daily means: P1 = 0.15 / 22 (11-07…13, outdoor 4.6 °C), P2 = 0.13 / 22 (11-17…20, 8.9 °C).

| Room (target) | P1 | P2 | P1 / P2 vs living |
|---|---|---|---|
| Living (22–23) | 23.33 | 22.74 | — |
| Bathroom (22) | 22.65 | 21.74 | −0.68 / −1.00 |
| Office (22) | 22.76 | 21.93 | −0.57 / −0.81 |
| Bedroom (21.5) | 22.83 | 22.01 | −0.50 / −0.73 |
| Kilian (21.5–22) | 22.63 | 21.80 | −0.70 / −0.94 |

OBSERVED: P1 was 0.5–1.3 K above target except the living room; P2 near target but falling. The
upper-floor gap to the living room grew ≈ 0.25–0.3 K at the lower flow. Sun spikes (11-05, 11-14)
come on sunny days after a cold night: lowering the curve after a spike over-corrects
(HYPOTHESIS). The machine runs 0–2 K below the Kühne formula; explained partly by the
whole-degree W and the curve's jumps (f).

**Open curve hypotheses:**
- (a) The geoTHERM outdoor value is offset from the weatherstation (first night ≈ 1 K colder).
  Damping refuted (jumps fall in the same 5 min as the edge crossing). Step 0.5, informative only.
- (b) Below 0.2 the curve does not follow the formula: answered passively by 0.7.
- (f) The curve works in **steps** over outdoor temperature, flat in between (2 K and 1 K seen,
  no hysteresis so far; the 0.13 period's 24 ↔ 26 jumps were 2 K). Edges seen: the table in 0.7.
  Open: the other edges, the step sizes, whether the offset moves the edges.

## Steps

### Phase 0 — verify and record

- [DONE] **0.1–0.4, 0.6, 0.9, 0.12** Baseline, curve 0.14, owner answers, HA additions; half
  degrees of `TempDesired` move the fine setpoint; hydraulic plan 6 (device VWS-2, -4, -7, -18);
  every hot-water charge ends with a 2–4 min heating tail (device VWS-13). [DROPPED] **0.10**
  (panels are manual inputs only, device VWS-24).
- [TODO] **0.5** Machine outdoor value vs weatherstation (informative only; data to 12-03 at
  `787f8cb`). OBSERVED: ≈ 0 when overcast, geoTHERM up to −2.5 K colder on clear nights and
  evenings after sun, up to +3.4 K warmer on bright days (12-03). HYPOTHESIS: the north-side
  sensor exaggerates both swings, so the curve runs higher on clear nights (step and sun add
  up) and lower on bright cold days. Result → "Observations".
- [DONE] **0.7** Setpoint steps mapped 12-02 by an ebus sweep (device VWS-30, T65): fine =
  `TempDesired` + n, n by x = curve × (`TempDesired` − outdoor): +4 below 2.8, +5 from 2.8, +7
  from 3.5, +8 from 4.2, the same for 0.10–0.14. The slope only moves where the steps fall; the
  2 K step at x 3.5 exists at every slope. The edges of the passive log (11-22…12-02) all fit it.
  Mild side mapped 12-03 06:57 (device T66): +2.5 from x 1.4, +1.5 below, so all edges sit on a
  0.7 grid (1.4 / 2.1 / 2.8 / 3.5 / 4.2).
  `Tot24h`: not the curve input (device T64); its use is open, not read by HA.
- [TODO] **0.8** Outdoor offset hypotheses (a) and (b). Tested when the Phase 2 table first calls
  for an offset change. Settles VWS-36 (format: device `registers-ehp.md`; no report of a
  non-integer write found, manuals cover only the panel's 1 K steps). Test, in mild weather away
  from 3 °C and the cut-off:
  1. Read `ehp OutsideTempOffset` (expect 0), `ehp OutsideTemp` (raw), `uih OutsideTemp`, the
     broadcast and `mc FlowTempDesired`.
  2. `ebusctl write -c ehp OutsideTempOffset 0.5`, read back with `-f`: 0.5 → (b) holds; 0 or 1 →
     rounded; error → rejected.
  3. Read step 1 again. Raw `ehp` unchanged while the broadcast or `uih` and the setpoint move →
     (a) holds. Nothing moves → no lever: set 0 back, drop the offset rows.
  Result → "Observations"; the step size goes into the Phase 2 table.
  Baseline for step 1 (11-23 ≈ 20:15, `read -f`): offset **0.00**; `ehp`, `uih` and broadcast
  outdoor all −4.25;ok; `mc FlowTempDesired` 28.5, `uih` 28.00, `TempDesired` 21.5, curve 0.14.
  `uih OutsideTemp` is not cached: read it with `-f`.
- [TODO] **0.11** Does a `TempDesired`-only write start or stop the compressor (device VWS-25)? At the next 2.2 change, with the integral far from 0 and VF2 far
  from the stop line, log compressor state, integral, VF2, W and fine setpoint to the second,
  5 min before to 10 min after. No change while W stays → no other path; a start or stop within
  seconds → a direct path. Repeat once. Result → device VWS-25.

### Phase 1 — settle the current setting

- [DONE] **1.1** Ended early 11-22: office +0.9, gap to living 0.35–0.4 K → Phase 2.
- [DONE] **1.2** Settled days evaluated 11-28 ("Observations", settle week): office-to-living gap
  0.3–0.4 K → Phase 2 continues, no balancing yet.

### Phase 2 — tune, one change at a time

The table is a guide, not a rule (owner, 2026-11-28): read it with the indicators of "Judging"
(office and bathroom, extract air, VR 90 / living), per curve level. d = the office's mean daily
mean minus 22 °C over the qualifying days, Mondays and Fridays left out, at least 4 such days;
a row applies only when the bathroom and the extract air point the same way. Swinging inside the
bands is fine (owner). Remember the step size: W moves in whole degrees, ≈ 0.6–0.7 K room, so a
deviation smaller than about half of that is better left alone. Before each change read the
fine setpoint (`sensor.geotherm_heating_circuit_flow_temp_desired_fine`) and W
(`sensor.geotherm_heating_circuit_flow_temp_desired`). After a `TempDesired` change, check within
minutes that W moved as intended; if not, the step did nothing.

| Office result | Change | Step | Expected effect (HYPOTHESIS) |
|---|---|---|---|
| d > +0.5 K (both classes, or the only one) | `TempDesired` down to the next value that **lowers W** | from x.0: −0.5 K; from x.5: −1.0 K | W −1 K ≈ room −0.6…−0.7 K |
| d < −0.5 K (both classes, or the only one) | `TempDesired` up to the next value that **raises W** | from x.5: +0.5 K; from x.0: +1.0 K | W +1 K ≈ room +0.6…+0.7 K |
| +0.3 < d ≤ +0.5 K (both classes, or the only one) | outdoor offset **up** | +0.5 K via `ebusctl` (1 K if rounded, 0.8) | ≈ −0.12 K mean flow ≈ room −0.1 K |
| −0.5 ≤ d < −0.3 K (both classes, or the only one) | outdoor offset **down** | −0.5 K (or 1 K) | mirror |
| Within ±0.3 K mild, below −0.3 K cold | slope up | 0.01 | moves the step edges milder (device VWS-30): compute W per band first |
| Within ±0.3 K cold, above +0.3 K mild | slope down | 0.01 | mirror |
| d within ±0.3 K, other rooms out of band | no curve change: Phase 3 | — | — |
| A sunny day overshoots | no change (Phase 5) | — | — |

Rules: **coarse, then fine** (`TempDesired` moves W by a whole degree; offset and slope trim in
between; when |d| is barely above 0.5, use the offset). **A step that leaves W unchanged is not a
change** (e.g. 22.5 → 22.0); do not count its settle time. **The first offset change is also a
test** (0.8): log the fine setpoint and the geoTHERM outdoor value at each jump; if the jumps do not
move, drop the offset rows. Log every offset change in the change log and the note's "Owner-side
configuration".

- [DONE] **2.1** 22.5 → 22.0 left W unchanged (did nothing); office d ≈ +0.95 → **21.5** on 11-22
  17:07 (from 21.5 one +0.5 step raises W again). Expected: W −1 K, office ≈ +0.3.
- [DONE] **2.2** Settle 21.5, then evaluate as 1.2. W moved 27 → 26 (forced reads, 11-22).
  Checks: run length ≥ 20 min at the lower W (≈ 180 ÷ (VF2 − W) + ramp); daily starts. Then the table again,
  one change per evaluation, until the success metrics hold across one cold-class and one
  mild-class period. Any `CompHysteresis`/`CompIntegral` change waits until 2.2 is done.
  Depends on: 2.1.
  Checks 11-23, 11-28, 11-30 (detail at `787f8cb`): runs ≈ 30 min, 6–10 starts/day; at W 26
  every room in band 11-27/28, then the upper floor fell 0.1–0.3 K/day on colder days (bathroom
  21.34 on 11-30). Superseded by 2.4.
- [DONE] **2.3** Cold-step overshoot. OBSERVED twice: nights at W 28 (11-23…25, 21.5) and W 29–30
  (12-01/02, 22.0) raised every room 0.3–0.9 K overnight without sun, while W 26 on mild days let
  the house cool. Cause (device VWS-30): the +5 → +7 step at x 3.5, 2 K where the house needs
  about 1 K between −2 and −8. → 2.5.
- [DONE] **2.4** Day/night via `auto`, 2026-11-30 19:03 – 12-03 00:00. The windows worked (W
  27 across midnight, 26 at 08:00, 27 at 16:00; the `-:-` end is 24:00). Then the cold snap
  (−12.6) gave W 29–30 in the windows: rooms 1–1.6 K up in 30 h ("Observations"). Replaced by
  2.5; owner: one setting, no toggling between modes.
- [IN_PROGRESS] **2.5** Flatter staircase: curve **0.10**, `TempDesired` **23.0**, mode `on`,
  `TempDesiredLow` 20 (owner, 2026-12-03 ≈ 00:00, change log). Chosen from the 0.7 map so that
  every step from −2 to −12 is 1 K. W by geoTHERM outdoor (fine = W, `TempDesired` x.0):

  | Outdoor | Needed (≈) | 0.14 / 21.5 | 0.14 / 22.0 | 0.10 / 23.0 |
  |---|---|---|---|---|
  | above +9 | ≈ 24 | 24–25 | 24–25 | **24** |
  | +2 … +9 | ≈ 25–25.5 | 25 | 25–26 | **25** (fine 25.5) |
  | +2 … −5 | 26.5–27 | 26 (above −3.5) | 27 (above −3) | **27** |
  | −5 … −12 | 27.5–28.5 | 28 | 29 (30 below −8) | **28** |
  | below −12 | — | 29 | 30 | 30 |

  - Checks: within days the rooms settle into their bands (bedroom ≈ 21.5, office ≈ 22); judge
    as 1.2 after ≥ 4 qualifying days, per outdoor band, by the indicators of "Judging".
  - Watch: −10 … −12 (W 28 may be low there; W 30 overheated); the step at +2 outdoor is 2 K in
    W (27 → 25; fine 27 → 25.5, floored). If mild days (+2 … +9) run cool, `TempDesired` 23.5
    makes it 27 → 26 → 25 (1 K steps, device VWS-30) and moves every edge 0.5 K milder; the cold
    side stays 28 (−4.5 … −11.5).
  - 12-03…05 ("Observations"): stored heat still going out, not levelled; ground floor top to
    mid band, office d +0.56…+0.76 (above band), bathroom in band but drifting down. No change.
  - From 12-06 the Q350 morning step is at 06:45 (3.3b): read extract air on 07–20 h, and allow
    for ≤ 0.1 K warmer upper-floor means when comparing with 12-04/05.
  - **Evaluate after 12-07** (4 full days from 12-04; 12-03 was a transition day); office d
    needs 4 non-Mon/Fri days (12-05, 12-06, 12-08, 12-09) → after 12-09. Expected (HYPOTHESIS):
    living ≈ 22.4–22.7, office ≈ 22.2–22.4, bathroom ≈ 21.8–21.9, extract air 07–20 h
    ≈ 21.5–21.6. Then decide, bathroom first (binding room):
    - bathroom < 21.7 → level too low: next W step up is `TempDesired` 24.0 (23.5 only moves
      the edges, VWS-30);
    - office d +0.3…+0.5 with bathroom ≥ 22.0 → outdoor offset +0.5 (also test 0.8);
    - office > 22.5 with the bathroom in band → room imbalance, not the curve: 3.1 (office loop
      one step, not the ground floor). A `TempDesired` cut (W −1 ≈ −0.65 K) would take the
      bathroom out of band: not while it sits in the lower half.
  - Mild band (+2 … +9, W 25): the steps are mapped (T66, device VWS-30), the **room response**
    is untested; judge it at the first mild spell, slope rows need both classes.
  - If a band is off by a whole step: pick another pair from the 0.7 rule (W = `TempDesired` + n,
    edge at outdoor = `TempDesired` − x / curve), one change at a time.
  - Loops unchanged (owner): no valve change until 2.5 has settled.
  Depends on: 0.7, 2.3.

Success metrics, on qualifying days: office and bathroom daily mean in band, extract air (07–20 h)
flat day to day and consistent with the room sensors, every other room in its band
(living upper bound only after Phase 3); daily min/max range per room ≤ 1 K (bedroom and Kilian
08–20 h); heating starts ≤ 8/day and mean run ≥ 20 min.

### Phase 3 — room imbalance (owner)

The upper-floor rooms run 0.5–1.0 K below the living room (Baseline). The curve shifts every room
together, the pump speed cannot be set (device VWS-23), no flow meters.

- [TODO] **3.1** Hydraulic balancing, when 1.2 shows an office-to-living gap > 0.5 K, or the
  office stays above band with the bathroom in band after 2.5 has settled (then the office loop
  one small step first; it stops being a fully-open indicator). Throttling the ground floor is
  not indicated while living sits inside 22–23 (12-05).
  - **3.1a** Rule out room causes: doors, furniture or rugs over the loops, the bathroom's towel
    radiator or ventilation. Open staircase (owner facts): net gain or loss for the upper floor
    is OPEN. HYPOTHESIS: warm air from the 60 m² ground floor feeds the upper floor, the cool
    basement stair takes some back; then throttling the ground floor also cools the upper floor.
    Possible test (owner's choice): a spare Ecowitt channel at the top of the stair (and one at
    the basement landing), compared with the corridor and living, and with the basement door
    closed vs open for a few days each.
  - **3.1b** Record every loop's valve setting (turns or marks).
  - **3.1c** Throttle the living-room loop(s) one small step (owner's choice). This lowers the
    total flow and widens the flow-return spread (≈ 8 K now), which can shorten runs: check them.
  - **3.1d** After the settle time, evaluate as 1.2: repeat 3.1c or accept the spread.
  Depends on: 1.2.
- [TODO] **3.2** After any manifold change: settle ≥ 4 qualifying days, log it, continue Phase 2.
  Depends on: 3.1.
- [TODO] **3.3** Night rise in bedroom and Kilian (+0.4–0.8 K from ≈ 21:00, bedroom above band at
  night). HYPOTHESIS: the Q350 night step 150 → 100 m³/h (≈ 21:00 – 05:00) removes cooling supply
  air ("Observations"). Allowed lever (owner, 12-05): the Q350 day/night timer, keeping ≥ 12 h at
  150 m³/h during active hours and no high flow at night (air quality); now ≈ 16 h at 150.
  - [DONE] **3.3a** The step is the Q350's own week program (`switch.comfoconnect_pro_auto_mode`
    on, `select.comfoconnect_pro_ventilation_preset` → medium at 05:00; owner changed it there).
  - [IN_PROGRESS] **3.3b** Owner moved the morning end to 06:45 on 12-05, start kept at 21:00
    (change log); this came before 2.5 settled, by owner choice. Test of the morning side: if the
    sleeping rooms and the extract air keep their night level until ≈ 06:45 instead of turning
    down at ≈ 05:00, the airflow link is supported. Expected (HYPOTHESIS): the upper floor runs
    slightly warmer in the early morning, daily means + ≤ 0.1 K. The evening start (rise at
    21:00) is still untested: moving it later (≈ 22:30) would settle that.
  - **3.3c** If confirmed, choose a timer that serves the goal (e.g. step later or in stages);
    log it in the change log. Not during a 2.5 / 3.1 settle period.
  Depends on: 2.5 settled (one change at a time).

### Phase 4 — HA additions

- [DONE] **4.3, 4.5–4.8** Curve sensor, hand setter, fine setpoint and "Curve check", geoTHERM
  outdoor sensor, VF2 (#186, #188–#190). [DROPPED] 4.2, 4.4.
- [TODO] **4.1** Optional: room deviation sensors (temperature − target, long-term statistics)
  and a "Room deviation" card. Depends on: owner approval.
- [DONE] **4.9** W from `uih/FlowTempDesired` (#191), stop line unavailable while W is 0 (hot
  water, #194). Whether the unit's stop line uses W: open, see "How runs start and end".
- [DONE] **4.10** `sensor.geotherm_heating_rc_room_temp` from `mc/RcRoomTemp` (VR 90 dining
  room, corrected value; passive `uw`, device T63; bridge line `topic ebusd/mc/RcRoomTemp in 0`).
  Live since 11-28, updates ≈ every 2 min.

### Phase 5 — mode writer and sunny-day exception

- [DONE] **5.1** The `TempDesired` writer is removed (2026-12-03); `TempDesired` is set by hand
  only, nothing to arm or restore.
- [TODO] **5.2** Deferred until `warm_enough` works, via the mode writer (still disarmed): switch `off` only on very sunny days; the
  slab is charged the night before, so a cut at the moment of overshoot does little. Below 3 °C
  `off` still heats to `TempDesiredLow`. Depends on: 2.2, `warm_enough` fixed.
  Mode-writer logic: review against the final curve (2.5) after tuning is done (owner,
  2026-11-30); the frost floor is 20 again and the mode `on`.

### Phase 6 — geoTHERM device knowledge

- [DONE] **6.1** Device docs `doc/devices/vaillant-vws-83-2/` (#193); facts confirmed later in
  0.7, 0.8, 2.x go straight there.

## Observations

**0.14 period, 11-22…12-02** (tables at commit `787f8cb`; HA daily means): W 26 on the flat part
(−3.5 … +1.4) let the house settle (11-27/28, every room in band, extract air 21.4–21.7) or cool
(11-29/30, upper floor −0.1…−0.3 K/day, bathroom 21.34); nights at W 28 (11-23…25) and W 29–30
(12-01/02, cold snap to −12.6) raised every room 0.3–1.6 K overnight without sun, the upper rooms
most at 22–04 h. → 2.3, 2.5.

**12-03…05, 0.10 / 23.0** (12-03 Thu transition day, 12-04 Fri, 12-05 Sat to 10 h; HA hourly
means, subagent analysis 12-05). All qualify: 24 h radiation 11–21 W/m², peaks 71–126; only a
+0.2 K noon bump on 12-04. W 28 below geoTHERM ≈ −5 (to 09 h on 12-03, to 08 h on 12-04, 19–24 h
on 12-03), else 27; **12-05 is the first full day at W 27** (geoTHERM −1.1…−2.6). Starts 9, 10,
4 (to 10 h); hot water 05–06 h and 17 h.

| Room (band) | 12-03 | 12-04 | 12-05 to 10 h |
|---|---|---|---|
| Outdoor ws / geoTHERM (daily) | −6.05 / −4.89 | −3.90 / −3.06 | ≈ −2 / −1.5 |
| Living (22–23) / VR 90 | 23.02 / 22.79 | 22.93 / 22.69 | 22.66 / 22.42 |
| Office (21.7–22.3) | 22.76 (d +0.76) | 22.75 (Fri, excluded) | 22.56 (d +0.56) |
| Bathroom, showers cut (21.7–22.3) | 22.17 | 22.04 | ≈ 21.90 |
| Bedroom 08–20 h (21.2–21.8) | 21.69 | 21.63 | 21.72 |
| Kilian 08–20 h (21.2–22.3) | 21.95 | 21.82 | 21.83 |
| Extract air 06–20 h / 22–04 h | 21.84 / 21.61 | 21.79 / 21.41 | 21.64 (06–10 h) |
| Extract − area-weighted room mean | −0.72 | −0.69 | −0.75 |

OBSERVED: not levelled yet. Since W 27 (12-04 08:00) the ground floor falls ≈ 0.3–0.4 K/day, the
upper floor ≈ 0.1–0.2, extract air ≈ 0.2 (stored heat of 12-01/02 going out). Ground floor never
below 22.5 in any hour, top of its band 12-03/04, mid-band 12-05. Office above band, falling.
Bathroom in band, drifting down ≈ 0.13 K/day into the lower half. Living-to-office gap
0.10–0.26 K (was 0.56 on 11-28/29). The owner's reading (ground floor a bit above, office at or
slightly above, bathroom at level) holds for now except that the office is ≈ 0.3 K above
"slightly", and none of it is steady yet.

**Evening rise in the sleeping rooms** (5 min data, 11-26…12-04; onset = start of the night rise):

| Night | 11-26 | 11-27 | 11-28 | 11-29 | 11-30 | 12-01 | 12-02 | 12-03 | 12-04 |
|---|---|---|---|---|---|---|---|---|---|
| Kilian | 21:05 | 21:35 | 21:50 | 21:50 | 21:00 | 21:15 | 21:30 | 21:40 | 21:50 |
| Bedroom | 22:30 | 21:30 | 22:30 | 21:35 | 21:00 | 22:00 | 21:15 | 23:00 | 21:35 |
| Q350 to 100 m³/h | ≈ 22:00 | 21:00 | 21:00 | 21:15 | 21:15 | 21:00 | 21:10 | 21:00 | 21:10 |

OBSERVED: rise +0.4–0.8 K (bedroom to 21.9–22.1 at night, above its band); W constant at every
onset; compressor starts and hot water do not line up; both rooms dip ≈ 0.1 K at 20:40–21:30
before the rise (12-03/04); extract air drops ≈ 0.2 K at the airflow step. HYPOTHESIS: less supply
air (≈ 20.2 °C, 1.3–1.7 K below the rooms) cools the supply rooms less, plus closed doors and, in
Kilian, a sleeping child. → 3.3.

**How runs start and end** (`ehp/Integral`, 5 min statistics; `CompIntegral` −180,
`CompHysteresis` 7 K):
- Runs start just past `CompIntegral` and end on whichever comes first: the integral back at
  ≈ 0, or the flow at W + `CompHysteresis` (device VWS-2, VWS-4), although the manual limits the
  hysteresis to plans 1 and 3 and this unit runs plan 6 (device VWS-4).
- The integral counts VF2 − W (device VWS-3); not reset, not clamped, held during hot water
  (device VWS-5). After hot water the compressor once ran on into heating at −113 (11-22), not on
  11-17 or 11-20 (cause open).
- Step 0.6: the compressor stopped 1 s after the 08:43 write, with the integral ≈ 0 and VF2 at the
  stop line: whether the write triggered it is unknown.
- **Does the stop line use W?** UNPROVEN. Evidence 2026-11-23 (5 min max, OBSERVED twice): at
  W 25 / fine 25.5 two runs stopped with VF2 max **32.06** and the integral far from 0 (10:50 at
  −125, 13:15 at −35), at W + 7 = 32 and below fine + 7 = 32.5. A 1 s log of one such stop would
  make it CONFIRMED (then → device VWS-2/VWS-4 via `record-learning`).
- Runs that end on the integral end at **+4…+10**, not at 0 (VF2 then 32.4–32.7, below W + 7).

Consequences (HYPOTHESIS):
- **Mean flow ≈ W** (the integral balances to zero each cycle), so W sets the room level;
  stop-line stops leave the mean a little below W. `CompIntegral` and `CompHysteresis` change cycle
  length and ripple, not the level.
- **Run** ≈ 180 °min ÷ (VF2 − W) plus the ramp (≈ 35 min at 27, ≈ 50 min at 29); **pause** ≈ 180 ÷
  (W − VF2 while off). A lower W gives shorter runs and less headroom to the stop line.
- Run-length lever: `CompIntegral`. `CompHysteresis` matters only where the flow reaches the stop
  line first (W ≤ 24–25, mild).
- **`TempDesired` acts on the compressor only through W** (the integral uses W: device VWS-3;
  other paths: step 0.11); on the flat parts a
  0.5 K step from .5 to .0 never changes W (device VWS-26); near an edge it may move the edge by
  ≈ 0.5 K outdoor (0.7).

## References

Manuals (with pages per topic), the ebusd catalog and the Kühne formula (used below 0.2): the
References table of `doc/devices/vaillant-vws-83-2/README.md`.

## Knowledge homes

- geoTHERM device docs (`doc/devices/vaillant-vws-83-2/`, 6.1): every unit fact confirmed here, graded by origin,
  incl. what does not work; the curve-step and offset results of 0.7 and 0.8.
- `doc/heating/notes.md` "Owner-side configuration": the settled curve, `TempDesired`
  and offset values, the room targets and the judging indicators (office and bathroom, extract air), the
  loop valve settings after 3.1. Unit
  facts only as anchored one-liners.
- Design doc: HPB-1 is mode-only; no further change expected (K-4.1).
- Story (the 0.13 episode, the spike analysis) → `doc/heating/background.md` at Close,
  from commit `4956e8a` of this file.

## Status

- [DONE] 0.1–0.4, 0.6, 0.7 (steps mapped, device VWS-30), 0.9, 0.12; [DROPPED] 0.10; [TODO] 0.5
  (informative), 0.8 (offset test at the first offset change), 0.11 (`TempDesired` write vs
  compressor)
- [DONE] 1.1, 1.2 (11-28: gap 0.3–0.4 K, Phase 2)
- [DONE] 2.1, 2.2, 2.3 (2 K step at x 3.5), 2.4 (replaced); [IN_PROGRESS] 2.5 curve 0.10 /
  `TempDesired` 23.0 / mode `on` since 2026-12-03 ≈ 00:00: settle, judge per outdoor band (mild side
  mapped, T66; option 23.5 if +2 … +9 runs cool); loops unchanged until then; 12-03…05 not
  levelled yet, evaluate after 12-07 (office after 12-09)
- [TODO] 3.1–3.2 balancing (staircase gain/loss open); [IN_PROGRESS] 3.3 Q350 night step:
  3.3a done (unit week program), 3.3b morning end moved to 06:45 on 12-05 (owner)
- [DONE] 4.3, 4.5–4.10; [DROPPED] 4.2, 4.4; [TODO] 4.1 optional
- [DONE] 5.1; [TODO] 5.2 deferred; mode-writer review against 2.5 after tuning (owner)
- [DONE] 6.1 geoTHERM device docs (#193)
- [TODO] Close

## Close

- [TODO] Close: distil into device docs / note / design / skill, story → background, update
  pointers, delete this plan (`doc/KNOWLEDGE.md#K-6`).
