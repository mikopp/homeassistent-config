# Vaillant geoTHERM exclusiv VWS 83/2: heating curves

Covers the weather curve of this unit (diagram, table, formula, how closely the unit follows it);
indexed by `README.md` in this folder. Format and tags: `.claude/rules/devices.md`. Levers
(`mc/HeatingCurve`, `mc/TempDesired`, outdoor offset): `behaviour.md` `## Control`.

![Heating curves, geoTHERM exclusiv VWS operating manual p. 21](heating-curve.png)

Diagram: BA p.21 (menu "HK2 Parameter"), the manual for VWS 63/2, 83/2 and 103/2; the owner's
printed copy shows the same diagram [BA p.21].

## How to read it

- Flow setpoint (Vorlauftemperatur) over outdoor temperature (Außentemperatur), one line per curve
  value, at room setpoint 20 °C; every curve starts at 20 °C flow at 20 °C outdoor [BA p.21].
- The room setpoint (`mc/TempDesired`) shifts the curve in parallel along the 45° axis (the
  15 / 20 / 22 scale at the origin) [BA p.18]: flow(T, RS) = flow₂₀(T − (RS − 20)) + (RS − 20),
  so +1 K setpoint raises the flow by 1 K plus the curve's slope at that point [BA p.18].
- Floor heating: curves < 0.4 [BA p.21]. Vaillant gives no formula [BA p.21].

## Formula

flow = RS + 2.55 · (curve · (RS − T_out))^0.78 (RS = room setpoint, all °C; the bracket counts as
0 when T_out ≥ RS) [KF]. Reverse-engineered for the current Vaillant sensoCOMFORT curves, written
there as T_flow − T_set = a·[curve × (T_set − T_out)]^b; it includes the 45° shift by
construction [KF]. Our comparison of the formula [KF] with the 83/2 diagram [BA p.21] (8 outdoor
points per curve): within ±0.7 K for 0.2, 0.4, 0.6, 0.8, 1.0 and 1.5; the line read as 1.2
deviates up to −1.7 K, label not re-checked. Not in any Vaillant document: the low columns below
rest on it [ASSUMED].

## Table (flow setpoint °C at room setpoint 20 °C)

Diagram columns read from the 83/2 diagram's vector paths in the PDF, not by eye (±0.2 K); check:
curve 1.5 at −15 °C gives 75.6, the manual's dash-dot example reads ≈ 76 [BA p.21]. Columns marked
¹ are the formula [KF]: the diagram has no curve below 0.2 [BA p.21].

| Outdoor | 0.13 ¹ | 0.14 ¹ | 0.15 ¹ | 0.2 | 0.4 | 0.6 | 0.8 | 1.0 | 1.2 | 1.5 |
|---|---|---|---|---|---|---|---|---|---|---|
| +20 °C | 20.0 | 20.0 | 20.0 | 20.0 | 20.0 | 20.0 | 20.0 | 20.0 | 20.0 | 20.0 |
| +15 °C | 21.8 | 21.9 | 22.0 | 22.5 | 24.3 | 25.6 | 27.6 | 29.2 | 30.7 | 32.3 |
| +10 °C | 23.1 | 23.3 | 23.5 | 24.5 | 27.6 | 30.0 | 33.3 | 35.9 | 38.7 | 41.2 |
| +5 °C | 24.3 | 24.5 | 24.8 | 26.3 | 30.4 | 33.8 | 38.3 | 41.7 | 45.6 | 49.0 |
| 0 °C | 25.4 | 25.7 | 26.0 | 28.0 | 33.0 | 37.4 | 42.8 | 46.8 | 51.9 | 56.1 |
| −5 °C | 26.4 | 26.8 | 27.1 | 29.5 | 35.5 | 40.9 | 47.0 | 51.7 | 57.7 | 62.9 |
| −10 °C | 27.4 | 27.8 | 28.2 | 31.0 | 37.7 | 44.1 | 51.1 | 56.3 | 63.3 | 69.4 |
| −15 °C | 28.3 | 28.8 | 29.3 | 32.2 | 39.9 | 47.2 | 55.0 | 60.8 | 68.6 | 75.6 |
| −20 °C | 29.2 | 29.8 | 30.3 | 33.2 | 41.9 | 50.0 | 58.9 | 65.4 | 73.9 | 81.8 |

¹ Formula, not manufacturer values [KF]. Do not interpolate between 0.1 and 0.2 instead: the /3
manual draws a 0.1 curve [IA3 p.66]; compared with the formula [KF] it lies 2–2.5 K above, while
its 0.2–1.0 curves match the 83/2 diagram [BA p.21], so interpolating from it would overstate
0.13–0.15 by ≈ 1.5 K (our comparison).

The flow setpoint is capped by `FlowTempMax` whatever the curve (`protections.md` VWS-8).

## How closely this unit follows it

- **VWS-30** The setpoint is a staircase, not the smooth curve: fine setpoint = `TempDesired` + n,
  n set by x = curve × (`TempDesired` − outdoor) alone:

  | x | below 1.4 (seen to 0.88) | 1.4–2.1 | 2.1–2.8 | 2.8–3.5 | 3.5–4.2 | from 4.2 (seen to 4.31) |
  |---|---|---|---|---|---|---|
  | n | +1.5 | +2.5 | +4 | +5 | +7 | +8 |

  The same for every curve tested (0.03–0.14) [T65] [T66]; the edges were bracketed at
  1.17–1.47, 2.05–2.35, 2.78–2.83, 3.47–3.57 and 4.17–4.31, all consistent with multiples of 0.7
  (the exact values are our reading). So the slope only stretches the staircase along the outdoor
  axis (edge at outdoor = `TempDesired` − edge x / curve) and never changes the step heights;
  `TempDesired` moves it along both axes. Trap: below x 2.1 the fine setpoint is `TempDesired` +
  x.5, so W (its floor) steps 2 K at x 2.1 with a whole-degree `TempDesired` (27 → 25 at 23.0) but
  1 K with a half-degree one (27 → 26 at 23.5). No hysteresis; the live outdoor value counts
  [T64]. A write moves `mc/FlowTempDesired` within 3 s, the `uih/FlowTempDesired` copy 30–60 s
  later [T65].
- Against the formula [KF] the staircase lies 0–1.6 K below it inside a band and ≈ 0.2 K above
  just past the 3.5 and 4.2 edges (our comparison with [T65]). W, the whole degree the
  integral uses, is the floor of the fine setpoint (`mc/Status0a` field 4 and
  `uih/FlowTempDesired` alike) [T25].
- Every fine setpoint seen 2026-11-21…22 is `TempDesired` + a whole number [T20]: all at x ≥ 2.1
  (VWS-30).
