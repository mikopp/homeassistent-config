Master: plans/heating-curve-tuning.md

# Heating curve tuning, history, change log and observations

Overview: the history the analysis of the master needs only sometimes: the owner-settings change
log (read it to cut out test windows and to know the setting of a day), the baseline of Part A, the
detail of the finished Phase 1 and 2.1-2.5 steps and the observation tables. Earlier detail is in git
(commits named in the master header).

Dependencies: none; the open steps and the binding decisions stay in the master.

## Design approach

No design change. This sub-plan holds reference material of the master, moved unchanged; the
master's Judging rules and invariants apply.

## Steps

### Change log (owner settings)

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
| 2026-12-05 (day) | Q350 week program, night step (low 100 m³/h) | 21:00–05:00 → 21:00–06:45 | Owner at the Q350 (3.3); in effect 12-06…08 |
| 2026-12-08 (evening) | Q350 week program | 21:00–06:45 → **21:00–05:45** | Owner (3.3 closed): back to 150 m³/h at 05:45, not 05:00; 150 m³/h ≈ 15.25 h/day (≥ 12 h rule) |
| 2026-12-08 ≈ 14:56 – 14:57 | `HeatingCurve`; `TempDesired` | 0.10 → 0.11 (HA last_changed 14:56:33); 23.0 → 22.5 (14:57:09) | Owner (2.7). `read -f` ≈ 15:00: 0.11, 22.5, `mc` FlowTempDesired 26.5, `uih` 26.00, `ehp` OutsideTemp 0.06 (was fine 27.0 / W 27 under 0.10/23.0 at the same outdoor); matches the staircase rule (x = 0.11 × (22.5 − 0.06) = 2.47 → n +4 → fine 26.5, W 26). The HA fine-setpoint sensor still showed 27.0 two minutes later: HA lags the bus, read the bus or wait for the poll |
| 2026-12-14 ≈ 07:10 | Floor loops, ground floor (all) | each closed **½ turn** | Owner (3.1c, all ground-floor loops, not only living). Manifold marks are coarse, most loops read ≈ 0.5 L (owner). Settle days count from 12-15 (first full day) |
| before 2026-11-21 | `CompHysteresis` | likely 6 → 7 K | Owner, during the cycling tuning |
| unchanged | everything else | — | current values: the note's "Owner-side configuration" |

### Baseline (summary of Part A, 2026-11-21)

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

### Done steps (detail moved out of the master)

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

### Step 2.5 (done, detail)

[DONE] 0.10 / 23.0 (2026-12-03 ≈ 00:00), chosen from the 0.7 map so that every step from −2 to −12
is 1 K. W by geoTHERM outdoor (fine = W, `TempDesired` x.0):

| Outdoor | Needed (≈) | 0.14 / 21.5 | 0.14 / 22.0 | 0.10 / 23.0 |
|---|---|---|---|---|
| above +9 | ≈ 24 | 24–25 | 24–25 | **24** |
| +2 … +9 | ≈ 25–25.5 | 25 | 25–26 | **25** (fine 25.5) |
| +2 … −5 | 26.5–27 | 26 (above −3.5) | 27 (above −3) | **27** |
| −5 … −12 | 27.5–28.5 | 28 | 29 (30 below −8) | **28** |
| below −12 | — | 29 | 30 | 30 |

Checks were: rooms settle into bands (judge as 1.2 after ≥ 4 qualifying days, per outdoor band).
Watch items: −10 … −12 (W 28 may be low, W 30 overheated); the 2 K W step at +2 (27 → 25); option
23.5 for the mild side (27 → 26 → 25, edges 0.5 K milder, cold side 28 from −4.5 … −11.5). Mild
band room response was never tested at 0.10/23.0. Loops unchanged (owner). Outcome 12-08: level
right, split wrong; replaced by 2.7 (master).

### Step 0.7 (done)

Result → device VWS-30 (T65, T66); the edges of the passive log (11-22…12-02) all fit it.
`Tot24h`: not the curve input (device T64); its use is open, not read by HA.

### Observations

**0.14 period, 11-22…12-02** (tables at commit `787f8cb`; HA daily means): W 26 on the flat part
(−3.5 … +1.4) let the house settle (11-27/28, every room in band, extract air 21.4–21.7) or cool
(11-29/30, upper floor −0.1…−0.3 K/day, bathroom 21.34); nights at W 28 (11-23…25) and W 29–30
(12-01/02, cold snap to −12.6) raised every room 0.3–1.6 K overnight without sun, the upper rooms
most at 22–04 h. → 2.3, 2.5.

**12-03…07, 0.10 / 23.0** (HA daily means; all qualifying: 24 h radiation 14–21 W/m², peaks
≤ 126). W 28 below geoTHERM ≈ −5 (parts of 12-03/04), else 27. Bathroom without shower hours
(humidity), bedroom and Kilian 08–20 h, extract air 07–20 h.

| Day | 12-03 Thu | 12-04 Fri | 12-05 Sat | 12-06 Sun | 12-07 Mon |
|---|---|---|---|---|---|
| Outdoor ws / geoTHERM | −6.05 / −4.89 | −3.90 / −3.06 | −2.47 / −2.07 | −3.97 / −3.21 | −3.55 / −2.83 |
| Living / VR 90 | 23.02 / 22.79 | 22.93 / 22.69 | 22.69 / 22.43 | 22.79 / 22.55 | 22.92 / 22.62 |
| Office | 22.76 | 22.75 | 22.48 | 22.34 | 22.46 |
| Bathroom | 22.17 | 22.04 | 21.88 | 21.79 | 21.70 |
| Bedroom / Kilian | 21.69 / 21.95 | 21.63 / 21.82 | 21.51 / 21.74 | 21.40 / 21.79 | 21.29 / 21.68 |
| Extract air | — | 21.82 | 21.51 | 21.72 | 21.67 |
| h (house mean − 22.11) | — | +0.29 | +0.11 | +0.11 | +0.14 |
| Compressor starts | 9 | 10 | 8 | 9 | 8 |

OBSERVED: stored heat of 12-01/02 went out until ≈ 12-05; levelled since. Runs ≈ 1 h every
2.5–3 h day and night (compressor-hour counter), hot water 05–06 and 17 h, ≈ 14.8 kWh
electricity / 48 kWh yield per day at −3.5. 12-08 to 09 h like 12-07 (bathroom 21.7–21.8).

**12-09…11, 0.11 / 22.5** (2.7, set 12-08 ≈ 14:57; HA, read 12-10 and 12-12). Settle days 1–3,
all qualifying (daytime radiation mean ≈ 38–59 W/m², 24 h 13–21, peaks 123 / 261 / 138), but
12-10/11 sit between the classes (outdoor 3–7). Same filters as above; shower hours by humidity
(12-09 06–07, 13; 12-10 06–07, 09–10, 17; 12-11 06–07, 21–22). h from 24 h means.

| Day | 12-09 Wed | 12-10 Thu | 12-11 Fri |
|---|---|---|---|
| Outdoor ws / geoTHERM | +1.35 / +1.35 | +5.05 / +4.26 | +4.04 / +3.16 |
| W (`uih`) | 26 (25 at 10–13 h) | 26 to 09 h, then 25 | 25 to 08 h, then 26 (25 around noon) |
| Living / VR 90 | 22.39 / 22.19 | 22.47 / 22.19 | 22.34 / 22.10 |
| Office | 22.03 | 21.99 | 22.11 (Fri, occupied) |
| Bathroom | 21.66 | 21.68 | 21.59 |
| Bedroom / Kilian | 21.16 / 21.41 | 21.50 / 21.59 | 21.30 / 21.58 |
| Extract air | 21.36 | 21.39 | 21.34 |
| h (house mean − 22.11) | −0.20 | −0.14 | −0.20 |
| Compressor starts | 7 | 6 | 8 |

OBSERVED: as the 2.7 forecast for 0…+3.4 at W 26 (bathroom ≈ 21.4, living ≈ 22.5): living
22.3–22.5, under 23 all three days; bathroom 21.6–21.7 (band 21.7–22.3, nights flat at 21.5);
living − bathroom 0.73–0.79 K (12-04…07: 0.78–1.16). Extract air 07–20 h ≈ 0.3 K below 12-04…07,
flat over the three days; h −0.14…−0.20, inside ±0.3 (decision table: no curve change on this
alone). The 12-09 bathroom rise 11–15 h (to 22.4 at 13 h, humidity peak 61 only at 13 h) is not
explained; left in. Probably not sun (east window): radiation 10–13 h was 79/111/96 W/m² on 12-09
but 114/135/72 on 12-10 (peak 261) with the bathroom flat at 21.8, and the rise started only at
11 h, after the morning sun on the east side. A bath or the door kept shut fits better
(hypothesis, not checked). 12-08 15 h…24 h: transition, not used.

**12-12…13, 0.11 / 22.5** (2.7 settle days 4–5, weekend; HA 24 h means, read 12-14). Both
qualifying (daytime radiation mean ≈ 45 / 32 W/m², peaks 171 / 88). Bathroom on 12-13 without the
shower hours (humidity: 10 h, 21 h; 12-12 08 h and 23 h).

| Day | 12-12 Sat | 12-13 Sun |
|---|---|---|
| Outdoor ws / geoTHERM | +2.72 / +1.78 | +3.26 / +2.57 |
| W (`uih`) | 26 (25 at 13–14 h) | 26, 25 at 10–13 h and from 19:30 (geoTHERM ≈ +5) |
| Living / VR 90 | 22.63 / 22.34 | 22.78 / 22.51 |
| Office | 22.30 | 22.28 |
| Bathroom | 21.72 | ≈ 21.8 (24 h 21.86) |
| Bedroom / Kilian (24 h) | 21.53 / 21.76 | 21.58 / 21.88 |
| Extract air 07–20 h | ≈ 21.53 | ≈ 21.56 |
| h (house mean − 22.11) | +0.01 | +0.12 |
| Compressor starts | 7 | 6 |

OBSERVED: the house rose ≈ 0.2–0.3 K over 12-11 at the same W and a slightly colder outdoor;
living peaked 23.3 (12-12 21–22 h) and 23.1 (12-13 11 h), daily range 1.1 K on 12-12; office
22.8 on 12-12 17–19 h. HYPOTHESIS: weekend occupancy plus midday sun, perhaps catch-up after the
W 25 hours of 12-10/11. 12-09…13 together: h −0.20…+0.12, bathroom 21.6–21.8, living means
22.3–22.8, every other room in band, starts ≤ 8/day → 2.7 settle check passed for the
−2.9…+3.4 band (master). From 12-13 19:30 W 25 (+3.4…+6 band); the ground-floor loop step
(change log, 12-14 ≈ 07:10) overlaps it.

**12-14…15, after the ground-floor loop step** (3.1c; settle days 0–1, HA, read 12-16 07 h).
**Confounded:** W 25 for the whole 12-13 19:30…12-15 22:30 (geoTHERM +4…+10), so these days show
the step and W 25 together. Back to W 26 from 12-15 ≈ 22:30 (cold front, geoTHERM −1.4 at 03 h on
12-16). Daytime radiation low (24 h 8 / 17 W/m², peaks 48 / 165). Bathroom without shower hours
(humidity: 12-14 06–07, 20–23; 12-15 06–07, 20–23; plus the hour after a late shower).

| Day | 12-14 Mon (step 07:10) | 12-15 Tue |
|---|---|---|
| Outdoor ws / geoTHERM | +5.46 / +4.64 | +6.71 / +5.92 |
| W (`uih`) | 25 | 25 (24 at 13 h), 26 from ≈ 22:30 |
| Living / VR 90 | 22.37 / 22.08 | 22.20 / 21.93 |
| Office | 21.91 (Mon, occupied) | 21.88 |
| Bathroom (cut / 24 h) | 21.56 / 21.65 | 21.65 / 21.71 |
| Bedroom / Kilian (24 h) | 21.36 / 21.60 | 21.41 / 21.64 |
| Extract air (24 h) | 21.26 | 21.22 |
| h (house mean − 22.11) | −0.22 | −0.28 |
| Compressor starts / hours | 7 / 4 | 7 / 4 |

OBSERVED: against the weekdays before (12-09…11, W 26, outdoor +1.4…+4.3), 12-15 has the ground
floor ≈ 0.2 K lower (living 22.34–22.47 → 22.20, VR 90 22.10–22.19 → 21.93) and the upper rooms
flat or slightly up (bathroom 21.59–21.68 → 21.65, bedroom +0.05, Kilian +0.05…+0.15, office
−0.1…−0.2), at 1 K less W and ≈ 2–3 K milder. Living − bathroom (cut) 0.73–0.79 → **0.55**; at
night (01–05 h) 1.0 (12-13) → 0.85 → 0.52 → 0.64 (12-16, W 26 again). HYPOTHESIS: the step moves heat
from the ground floor upward as intended; the fit (−1 K W, +3 K outdoor ≈ −0.15…0 K) explains the
upper rooms but not the extra ≈ 0.3–0.4 K drop on the ground floor. Steady-state flow−return during
runs ≈ 31.5 / 24.7 (≈ 7 K, as before): no visible widening; starts unchanged. Living dips 12-14 13 h
(to 21.8) and 12-15 12–13 h (to 21.4) are sharp and short (window or door, not the loops): cut them
when comparing hours. Not a settled result: one day, wrong W band, weekday only.

**12-16 Wed, first like-for-like day** (W 26 except 13–15 h and hot water; HA 00–20 h, read 12-16
20:25). Outdoor ws / geoTHERM ≈ +1.6 / +1.4, the same as 12-09 Wed (+1.35 / +1.35); daytime sun
moderate (peak 155 W/m²). Bathroom without 00 h and 06–08 h (showers).

| Room | 12-09 Wed (before) | 12-16 Wed (after) | Δ |
|---|---|---|---|
| Living / VR 90 | 22.39 / 22.19 | 22.41 / 22.13 | 0 / −0.06 |
| Office | 22.03 | 22.13 | +0.10 |
| Bathroom (cut) | 21.66 | 21.76 | +0.10 |
| Bedroom / Kilian (08–20 h) | 21.16 / 21.41 | 21.58 / 21.85 | +0.4 / +0.4 |
| Extract air 07–20 h | 21.36 (24 h) | 21.40 | ≈ 0 |
| h | −0.20 | −0.07 | +0.13 |
| Living − bathroom | 0.73 | 0.65 (night 01–05 h 0.64) | −0.08 |

OBSERVED: at matched W, outdoor and weekday the ground floor held level and the upper rooms gained
0.1–0.4 K; every room in its band, the bathroom in band on a weekday for the first time under 2.7.
The day still follows ≈ 50 h of W 25 (slab lag), which would bias it low, not high. HYPOTHESIS:
the step works as intended (heat to the upper floor); the bedroom/Kilian gain may partly be
occupancy. One day only: 3.1d judges 12-15…18.

**12-17 Thu, second like-for-like day** (W 26 all day except hot water; HA 24 h, read 12-18
17:20). Outdoor ws / geoTHERM +0.57 / +0.87, ≈ 0.8 K colder than 12-09; daytime sun low (peak 58
W/m²). Bathroom without 06–07 h and 20–23 h (showers, humidity to 73). Starts 8, compressor hours
5. Living dip 13–14 h (to 21.7, window or door) left in.

| Room | 12-09 Wed (before) | 12-17 Thu (after) | Δ |
|---|---|---|---|
| Living / VR 90 | 22.39 / 22.19 | 22.34 / 22.06 | −0.05 / −0.13 |
| Office | 22.03 | 22.12 | +0.09 |
| Bathroom (cut) | 21.66 | 21.71 (21.80 morning → 21.50 at 19 h) | +0.05 |
| Bedroom / Kilian (24 h) | 21.16 / 21.41 | 21.44 / 21.74 | +0.28 / +0.33 |
| Bedroom / Kilian (08–20 h) | — | 21.31 / 21.62 | — |
| Extract air 07–20 h | 21.36 (24 h) | 21.26 (24 h 21.22) | −0.1 |
| h | −0.20 | −0.16 | +0.04 |
| Living − bathroom | 0.73 | 0.63 | −0.10 |

OBSERVED: the 12-16 picture holds at a slightly colder outdoor: ground floor −0.05…−0.13, upper
rooms +0.05…+0.3, living − bathroom 0.63 (12-16: 0.65; before 0.73–0.79). Every room in band on
the daily mean, but the upper rooms fall through the day at W 26 (bathroom 21.8 → 21.5, bedroom
21.9 → 21.1 by 17–20 h, Kilian 22.0 → 21.4) and recover at night; 12-18 to 16 h repeats it
(bedroom 21.14, bathroom 21.6 at 16 h; office 22.5 from 10 h, Friday, occupied). Extract air
07–20 h 21.40 (12-16) → 21.26 → ≈ 21.19 (12-18 07–16 h), outdoor 1.6 → 0.6 → ≈ 0.9: about what
the fit gives for ≈ 1 K colder at fixed W (−0.15…−0.2 K), HYPOTHESIS. h −0.16 stays inside ±0.3:
no decision-table change. Leaning stays: accept the spread, no second ½ turn. 3.1d decides from
12-19 with 12-16…18 (12-15 is W 25, confounded).

**12-18…21, 3.1d evaluation and the days after** (HA daily means, bathroom hourly with the shower
hours cut by humidity; read 12-22). Settings unchanged (curve 0.11, `TempDesired` 22.5). W 26 on
12-18; W 25 for ≈ 4 h (12-19), ≈ 7 h (12-20) and ≈ 10 h (12-21) as the afternoons turned mild.
Daytime sun low (peaks 73…151 W/m²), all days qualify. h uses the area weights (master).

| Day | 12-18 Fri | 12-19 Sat | 12-20 Sun | 12-21 Mon |
|---|---|---|---|---|
| Outdoor ws / geoTHERM | +1.02 / +0.91 | +0.60 / +0.46 | +2.69 / +2.01 | +3.45 / +3.25 |
| Living / VR 90 | 22.35 / 22.08 | 22.26 / 21.99 | 22.43 / 22.16 | 22.46 / 22.22 |
| Office | 22.32 (Fri, occupied) | 22.15 | 21.98 | 22.25 (Mon, occupied) |
| Bathroom (cut) | 21.73 | 21.61 | 21.63 | 21.67 |
| Bedroom / Kilian (24 h) | 21.37 / 21.66 | 21.45 / 21.68 | 21.62 / 21.79 | 21.64 / 21.81 |
| Extract air (24 h) | 21.15 | 21.14 | 21.28 | 21.31 |
| h | −0.16 | −0.22 | −0.11 | −0.05 |
| Living − bathroom | 0.62 | 0.65 | 0.80 | 0.79 |
| Compressor starts / hours | 7 / 4 | 7 / 5 | 6 / 4 | 7 / 3 |

Cut hours (humidity peaks): 12-18 06–08, 20–23; 12-19 09–10, 21–23; 12-20 09–12 (bathroom to
22.1 after a 09 h shower), 21–23; 12-21 06–08, 21–23.

OBSERVED: the 3.1d window 12-16…18 (weekdays, W 26, outdoor +0.6…+1.6) gives living − bathroom
0.65 / 0.63 / 0.62 against 0.73–0.79 on 12-09…11, h −0.07…−0.16, every room in band on the daily
mean, starts 7–8. The weekend and Monday after go back to ≈ 0.8 with living higher (peaks 23.1,
occupancy, HYPOTHESIS) and more W 25 hours; not like for like. The bathroom sits at the band floor
(21.61–21.73) and the upper rooms still sag in the afternoon (bathroom 21.5 at 17–20 h on 12-18/19).
**3.1d decided (owner, 12-22): accept the spread, no second ½ turn.** The bathroom's place at the
band floor stays with 2.8 / the decision table.

**Step 0.5, machine outdoor value vs weatherstation** (data 11-21…12-03 at commit `787f8cb`;
closed 12-18, informative only). OBSERVED: ≈ 0 K when overcast; the geoTHERM reads up to −2.5 K
colder on clear nights and evenings after sun, up to +3.4 K warmer on bright days (12-03).
12-16/17 (low sun, peaks 155 / 58 W/m²): geoTHERM − ws −0.2…+0.3 K on the daily mean, up to
+1.1…+1.4 K at 12–14 h.
HYPOTHESIS (not tested further): the north-side sensor exaggerates both swings, so the curve runs
higher on clear nights and lower on bright cold days. Not acted on: the rooms are the reference
(owner), the outdoor offset is a tuning lever only.

**Evening rise in the sleeping rooms** (5 min data, 11-26…12-04; table at commit
`4865daf`): onset Kilian 21:00–21:50, bedroom 21:00–23:00, rise +0.4–0.8 K (bedroom to 21.9–22.1
at night); W constant, compressor starts and hot water do not line up. Explained by occupancy
(owner facts, 3.3).

## Knowledge homes

- Confirmed facts go to the geoTHERM device docs (`doc/devices/vaillant-vws-83-2/`) and `doc/heating/notes.md` at Close (as the master).

## Status

- [DONE] Reference only, nothing open here. Open work: the master.
- [TODO] Close

## Close

- [TODO] Close: with the master (`doc/KNOWLEDGE.md#K-6`): distil confirmed facts into the homes
  above, tick this sub-plan off in `plans/heating-curve-tuning.md`, then delete this file.
