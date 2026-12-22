# Vaillant geoTHERM exclusiv VWS 83/2: tests, flow setpoint, heating curve, `TempDesired`, outdoor value

Covers the staircase, W, `TempDesired` writes, setpoint timing, outdoor registers; indexed by `evidence.md`. Numbers are never reused, rows never deleted
(`.claude/rules/devices.md`).

| # | Date | Method | What was seen | Grade |
|---|---|---|---|---|
| T7 | 2026-10 | owner `ebusctl write` + read-back | writes to `mc/OperatingMode` and `mc/TempDesired` accepted | OBSERVED |
| T13 | 2026-11-21 | owner forced `ebusctl read -f`, evening | `mc FlowTempDesired` 26.5, `uih FlowTempDesired` 26.00; `ehp FlowTemp` (VF2) 31.94, `ehp HcFlowTemp` (T6) 32.00, `uih FlowTemp` 32.00 | OBSERVED |
| T14 | 2026-11-21 | owner reads of the outdoor registers, one evening | `Broadcast/Outsidetemp` carries the value of `ehp/OutsideTemp`; `ehp/OutsideTempOffset` 0 K; 3.75 °C vs house weatherstation 4.4 °C | OBSERVED |
| T15 | 2026-11-21 | owner `HeatingCurve` 0.14 → other value → 0.14, flow setpoint watched, evening | the flow setpoint followed each change within minutes, compressor running | OBSERVED |
| T17 | 2026-11-22 | owner write `TempDesired` 22.5 → 22.0 at 08:43:17, HA history; compressor running, outdoor −2.12 → −1.88 °C, no hot water, curve 0.14 | `mc/FlowTempDesired` 27.5 → 27.0 (08:43:32), W stayed 27; compressor stopped 08:43:18.7, integral ≈ 0, VF2 34.0 = 27 + 7 | OBSERVED |
| T18 | 2026-11-22 | owner `ebusctl write` `TempDesired` 22.0 → 22.5 → 22.0 (10:10–10:40), forced reads, HA integral rate; compressor off, no hot water | `mc` 27.5, `uih` 27.0 in every read 10:14–10:40; back at 22.0 both 27; integral −0.91/min before (VF2 26.11), −1.01/min during (VF2 26.0) = VF2 − 27, not −1.5 | CONFIRMED |
| T19 | 2026-11-22 | HA history: integral rate per minute vs VF2, ≈ 13 phases (2026-11-20…22) | rates fit VF2 − W, not the 0.5 K value: −1.71, +3.81, −3.13, +5.76/min; −0.45/min at fine 27.0 (W 27) | OBSERVED |
| T20 | 2026-11-22 | HA history of `mc/FlowTempDesired` vs `TempDesired` (11-21…22) | every value = `TempDesired` + a whole number (26.5, 27.5, 29.5 at 22.5; 27.0 at 22.0); W 27 at −2.4 … −1.9 °C before and after 08:43 | OBSERVED |
| T22 | 2026-11-22 | HA history with Shelly power on the unit | both setpoint jumps in the same 5 min window as the outdoor value crossing the edge; the 02:11 jump at 82 W (compressor off), compressor started 2–3 min later | OBSERVED |
| T25 | 2026-11-22 | HA history, 13 h of both setpoint registers | `mc/Status0a` field 4 = floor(`mc/FlowTempDesired`) at every value (27.0, 27.5, 29.5); it reads 0 during hot water | OBSERVED |
| T35 | 2026-11-22 | HA, geoTHERM outdoor vs house weatherstation, night 2026-11-21/22 | geoTHERM ≈ 1 K colder 20–06 h, ≈ 0.5 K at 08:30; minimum −4.25 vs −3.2 °C | OBSERVED |
| T36 | 2026-11-22 | owner writes of `mc/TempDesired` `22.0` and `22.5`, each read back from the bus | both values kept; `mc/FlowTempDesired` moved with each | CONFIRMED |
| T47 | 2026-11-22 | HA history of one hot-water run (17:01) | `uih/FlowTempDesired` and `mc/FlowTempDesired` both read 0 during hot water, as does `mc/Status0a` field 4 | OBSERVED |
| T48 | 2026-11-22 | owner write `mc/TempDesired` 22.0 → 21.5 (17:07, during hot water), forced reads after | `mc/FlowTempDesired` 27.0 → 26.5, `uih/FlowTempDesired` 27 → 26.00: W −1 K | OBSERVED |
| T64 | 2026-11-24 | HA 5 min statistics, 21.5 / 0.14, to 11-25; 24 h mean taken from the recorded `Outsidetemp` | setpoint 26.5 ↔ 28.5 three times as the live value crossed −3.5 (17:35 up, 08:40 down), the 24 h mean ≈ −4…−4.5 throughout | OBSERVED |
| T65 | 2026-12-02 | consented sweep: `HeatingCurve` 0.14/0.12/0.11/0.10 × `TempDesired` 17…25 (1 K), `read -f mc FlowTempDesired` 6 s after each write, outdoor −5.75; restored | 36 points, fine = `TempDesired` + n: +4 at x 2.28–2.78, +5 at 2.83–3.47, +7 at 3.57–4.17, +8 at 4.31, x = curve × (`TempDesired` − outdoor), every curve; `uih` copy 30–60 s later | CONFIRMED |
| T66 | 2026-12-03 | consented sweep 06:57: `HeatingCurve` 0.09…0.03 (0.01 steps) at `TempDesired` 23, `read -f mc FlowTempDesired` 6 s after each, outdoor −6.31; 0.10 restored | fine 27.0 at x 2.64, 2.35; 25.5 at 2.05, 1.76, 1.47; 24.5 at 1.17, 0.88 (n +4, +2.5, +1.5) | CONFIRMED |
| T67 | 2026-12-08 | owner set `HeatingCurve` 0.11, `TempDesired` 22.5 (were 0.10, 23.0) ≈ 14:57; `read -f` ≈ 15:00 | `mc FlowTempDesired` 26.5, `uih` 26.00, `ehp OutsideTemp` 0.06 (x 2.47); before at 0.10 / 23.0: fine 27.0, W 27 | CONFIRMED |
| T68 | 2026-12-03 | owner set 0.10 / 23.0 / `on` at the panel ≈ 00:00 (was 0.14 / 22.0); `read -f` 00:01 | `mc FlowTempDesired` 28.0 at outdoor −5.75 (x 2.88; was 29), `uih` 28.00 after ≈ 50 s | CONFIRMED |
| T69 | 2026-12-18 | HA, geoTHERM outdoor vs house weatherstation, hourly and daily means 2026-11-21…12-17 (sun from the weatherstation radiation) | ≈ 0 K when overcast; geoTHERM up to 2.5 K colder on clear nights and evenings after sun, up to 3.4 K warmer on bright days (12-03); low winter sun: daily mean −0.2…+0.3 K, +1.1…+1.4 K at 12–14 h | OBSERVED |
| T70 | 2026-12-22 | `ebusctl write -c ehp OutsideTempOffset 0.5` (owner-consented), ebusd at its default access level; `find -w -c ehp` | `ERR: element not found`, read-back 0.00 (unchanged); the installer-level write is not listed among the `ehp` writes | CONFIRMED |
