Master: plans/heating-curve-tuning.md

# Heating curve tuning, ebus write formats and run mechanics

Overview: reference for step 0.8 / 0.11 / 4.9 of the master: the register formats and commands for
writing the settings, and the analysis of how compressor runs start and end (`ehp/Integral`).

Dependencies: none; the open steps and the binding decisions stay in the master.

## Design approach

No design change. This sub-plan holds reference material of the master, moved unchanged; the
master's Judging rules and invariants apply.

## Steps

### How settings are written over ebus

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

### Step 0.8 test procedure (the step itself stays in the master)

1. Read `ehp OutsideTempOffset` (expect 0), `ehp OutsideTemp` (raw), `uih OutsideTemp`, the
   broadcast and `mc FlowTempDesired`.
  2. `ebusctl write -c ehp OutsideTempOffset 0.5`, read back with `-f`: 0.5 → (b) holds; 0 or 1 →
     rounded; error → rejected.
  3. Read step 1 again. Raw `ehp` unchanged while the broadcast or `uih` and the setpoint move →
     (a) holds. Nothing moves → no lever: set 0 back, drop the offset rows.
  Result → the history sub-plan, "Observations"; the step size goes into the decision table.
  Baseline for step 1 (11-23 ≈ 20:15, `read -f`): offset **0.00**; `ehp`, `uih` and broadcast
  outdoor all −4.25;ok; `mc FlowTempDesired` 28.5, `uih` 28.00, `TempDesired` 21.5, curve 0.14.
  `uih OutsideTemp` is not cached: read it with `-f`.

### How runs start and end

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
  other paths: step 0.11); which half-degree steps change W, and how far a step moves an edge:
  device VWS-30.

## Knowledge homes

- geoTHERM device docs (`doc/devices/vaillant-vws-83-2/`): VWS-2, VWS-4, VWS-5, VWS-24, VWS-25, VWS-26 get the confirmed results via `record-learning` at Close; the UNPROVEN stop-line claim stays here until a 1 s log confirms it.

## Status

- [DONE] Reference only. [TODO] stop-line test (open: "Does the stop line use W?", UNPROVEN) and the master's 0.11.
- [TODO] Close

## Close

- [TODO] Close: with the master (`doc/KNOWLEDGE.md#K-6`): distil confirmed facts into the homes
  above, tick this sub-plan off in `plans/heating-curve-tuning.md`, then delete this file.
