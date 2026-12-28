---
paths:
  - "packages/heating.yaml"
  - "tests/ha/test_heating.py"
  - "tests/ha/test_heating_comfort.py"
  - "tests/ha/test_heating_ebusd_registers.py"
  - "tests/ha/test_heating_rolling.py"
  - "tests/e2e/test_restart.py"
  - "dashboards/heating-dashboard.yaml"
  - "doc/heating/design.md"
---
# heating.yaml — Vaillant geoTHERM via ebusd

Current facts for `packages/heating.yaml` (ebusd registers, run statistics, energy modes, SPF;
the only automatic writer is the mode-only comfort control, off until armed; HA never writes
`mc/TempDesired` by itself).
**Design** (on demand): `doc/heating/design.md`: HPB-1 mode law (read it before
changing `sensor.heating_wanted_operating_mode` or `automation.heating_comfort_control`), HPB-2
energy-mode table, HPB-3 rejected PV slab boost.
Device: `doc/devices/vaillant-vws-83-2/` (geoTHERM exclusiv VWS 83/2, `VWS-*` IDs) — read
`behaviour.md` before changing a write to the unit or reasoning about how it reacts (its parts
`runs.md`, `protections.md`, `cooling.md` per topic); `interface.md` before adding a register, a
poll, a write or a bridge line (catalog source, polling, wiring; register parts
`registers-ehp.md`, `registers-mc-uih.md`); `heating-curve.md` before reasoning about the flow
setpoint.
Rooms: `doc/heating/rooms.md` — read before judging room temperatures or proposing a change of
the curve, `TempDesired` or the outdoor offset (targets, sensors, house mean h).

## Invariants

- **Every ebusd register HA reads, polls or writes needs its Mosquitto bridge lines** (`in`,
  `/get out`, `/set out`; broadcasts and passive writes such as `mc/RcRoomTemp` `in` only, never a `?N` poll) (device VWS-41, VWS-40): add
  them on the HA broker host, restart Mosquitto, list the exact lines in the PR's post-deploy
  steps, and prove a new `/set` line with an idempotent write of the CURRENT value only.
  `mc/TempDesired/set` takes the one-decimal payload the hand setter sends (`22.0`, `22.5`)
  (device VWS-25). Keep the bridge narrow: never widen it to `ebusd/#`.
- **Every register HA reads gets a `?N` in `automation.heating_ebusd_poll_registration`** (and in
  the `_POLLS` literal of `tests/ha/test_heating_ebusd_registers.py`), or it is never
  polled; the automation re-asserts every priority because an ebusd restart drops them (device
  VWS-42).
- **Do NOT enable `--mqttjson`.** The Loxone integration consumes the same topics as plain
  values. Parse multi-field messages positionally (device VWS-45) and document the field list
  inline at every such sensor.
- **Every enum read maps both forms** (decoded name or raw number) through one table; unmapped →
  `unknown`. Writes send names; never echo a normalised read back on a write (device VWS-44).
- **Never register a poll priority while `ebusd/global/scan` reads `running`**: gate on
  `scan != 'running'`, never on an allowlist of resting values (device VWS-43).
- **`mc/TempDesired` is set by hand:** the owner uses `number.geotherm_heating_temp_desired`; HA has
  no automatic `TempDesired` writer and the setter writes only on a change by hand, never on a
  read-back. Armed, the mode writer overwrites a `mc/OperatingMode` set at the wall once the
  30 min hold allows (the hold's end re-triggers).
- **`mc/TempDesiredLow` is read only** (`sensor.geotherm_heating_temp_desired_low`): HA neither
  writes it nor derives anything from it. It is the machine's frost floor (device VWS-6), set by
  hand. Deriving comfort from it would force it to comfort level and make `off` ineffective below
  3 °C. One exception is approved (owner) but not implemented: lowering it while an outage sheds
  heating (`plans/victron-outage-load-shedding.md` D1).
- **No hysteresis or toggle faster than 20 min** (device VWS-10).

## Hardware and integration quirks

### What the package does about unit facts

- Never use `700`-circuit registers (`Hc1RoomCircuitMode`, `Z1DayTemp`): no VRC 700 here (device
  VWS-38). HA is the only automatic bus writer of `mc/OperatingMode` (when armed): the VR 90 and
  the unit's menus write only on a manual change, and a written value stays (device VWS-24).
- Ignore catalog entries gated `[id_sw>=…]` above 383; do not plan on pump speed, it has no
  software path (device VWS-23).
- Read compressor state from `ehp/Comp`, never from hcmode, which stays `heat` between runs;
  pump state from `ehp/Hc1Pump`, as the owner's Loxone logic does (which also uses
  `ehp/ActualEnvironmentPower` > 1; HA does not) (device VWS-1).
- Use the Shelly clamp `sensor.technikraum_heizung_heizung_power` (Pro 3EM) as the only electrical
  measurement (per-mode electricity, SPF): no power or modulation register (device VWS-29).
- Read `ehp/HcReturnTemp` as the slab's charge state: no buffer, the slab is the only store
  (device VWS-19); mask it while hot water runs (device VWS-12).
- Keep `BackupModeHc` = `no_backup` while `CompIntegral` is deepened: the backup starts at
  BackupIntegral + CompIntegral (device VWS-20). Never used in this house (owner), so HA reads no
  backup register and has no backup gate.
- Treat `mc/FlowTempMax` and floor protection as limits, not tuning targets: FlowTempMax caps the
  setpoint (device VWS-8); a higher `CompHysteresis` also raises the error-72 limit
  (device VWS-7); `ehp/ReturnTempMax` blocks the compressor (device VWS-9).
- Plot the controller's flow from VF2 (`ehp/FlowTemp`); `ehp/Status` field 0 is the internal T6
  (device VWS-18). `sensor.heating_compressor_stop_temp` uses W (`uih/FlowTempDesired`) +
  hysteresis because the integral counts VF2 − W (device VWS-3); whether the unit's stop line
  uses W or the fine setpoint is UNPROVEN (device VWS-4).
- Interlock on the cooling activity signals (`uih/CoolingDemand`, `mc/CoolingRequestHc2`,
  `uih/CoolingActive`), **never on the setting** `mc/CoolingOperatingModeHc2`: it reads `On` all
  summer and would disable heating permanently if not maintained seasonally. `mc/OperatingMode`
  is heating only, cooling has its own setting; that `off` leaves cooling running is untested
  (device VWS-15); the outdoor cooling release, and whether `mc/TempDesired` moves it, is
  UNPROVEN (device VWS-16).
- Expect heating to stop above `mc/OtShutdownLimit` (device VWS-17); the owner changes it
  seasonally.
- Expect `off` to heat below 3 °C outdoor: frost protection heats towards `TempDesiredLow`; the
  dashboard then shows mode `off`, hcmode `heat`, `Hc1Pump` on, energy mode
  `passive_heating`/`active_heating`: correct, not a bug. HA cannot stop it; only a lower
  `TempDesiredLow` limits it (owner: accepted) (device VWS-6).
- Keep Raumaufschaltung `Keine` (device VWS-21): Loxone's `warm_enough` is the only comfort
  input for the mode writer; `Thermostat` would block heating.
  `mc/RoomTempOffset` is no lever (device VWS-22).
- Read `Broadcast/Outsidetemp` as the unit's outdoor value; `ehp/OutsideTemp` is not read
  separately (device VWS-31).

## Owner-side configuration

- Loxone does **not** write `mc/OperatingMode`; it publishes `loxone/heating/warm_enough`
  **retained**, on change and re-sent **every hour** (owner). Loxone does not control room valves.
- **Loops: ground floor throttled** so the upper floor gets more flow: from last year's balancing,
  plus every ground-floor loop closed another ½ turn on 2026-12-14 (manifold marks coarse, most
  loops ≈ 0.5 L). Remaining living − bathroom spread ≈ 0.6–0.8 K accepted (owner, 2026-12-22); no
  flow meters.
- `mc/OperatingMode` = **`on`**, set by hand until the mode writer is armed; `mc/TempDesiredLow` 20 °C
  (frost floor, device VWS-6). Both read back 2026-12-03.
- Frost delay: `uih/FrostOverRideTime` 3 h (set at the unit, read back 2026-11-23; HA does not
  read it). The owner's reading "it then kicks in only every 3 h while `off`" is UNPROVEN:
  documented as a delay only (device VWS-6). Whether the room temperature is ignored then is
  UNPROVEN (likely, with Raumaufschaltung `Keine`). Both: `plans/heating-cycling-from-ehp.md`
  step 18.
- Outdoor calibration `ehp/OutsideTempOffset` 0 K (owner, 2026-11-21), not used as a tuning lever
  (owner, 2026-12-22; a write needs ebusd installer access, device T70); `mc/OtShutdownLimit`
  15 °C at last read.
- Heating curve **0.11**, `TempDesired` **22.5** since 2026-12-08 (owner, read back, device T67),
  read by `sensor.geotherm_heating_curve`; why this pair: device VWS-30 (the setpoint steps). Room
  level right with it at outdoor −3…+4 °C (h −0.2…+0.1, OBSERVED 2026-12-09…21). The mode writer is off (owner) and Loxone
  `warm_enough` is ignored for now. Tuning: `plans/heating-curve-tuning.md`. `ehp/CompIntegral` −180 °min and `ehp/CompHysteresis` 7 K at last read:
  check `sensor.geotherm_heating_compressor_{start_integral,hysteresis}` before relying on them.

## Entity map (key entities)

| Entity | Source |
|---|---|
| `sensor.geotherm_heating_hvac_action` | `ehp/Status` field 3 (what the generator does now) |
| `sensor.geotherm_heating_hvac_mode` | `mc/OperatingMode` (configured setting) |
| `sensor.geotherm_heating_temp_desired_low` | `mc/TempDesiredLow`, setback setpoint = frost floor (read only) |
| `sensor.geotherm_hot_water_mode` | `hwc/OperatingMode` (configured hot-water setting, read only) |
| `sensor.geotherm_heating_circuit_flow_temp` | `ehp/Status` field 0; liveness reference (`force_update`) |
| `sensor.geotherm_heating_flow_temp_vf2` | `ehp/FlowTemp`, VF2: the controller's flow input |
| `sensor.geotherm_heating_circuit_return_temp` | `ehp/HcReturnTemp`, slab saturation signal |
| `sensor.geotherm_heating_curve` | `mc/HeatingCurve` (slope) |
| `sensor.geotherm_heating_outdoor_temp` | `Broadcast/Outsidetemp`, the geoTHERM's own outdoor sensor; differs from the weatherstation with sky and sun (device VWS-31) |
| `sensor.geotherm_heating_rc_room_temp` | `mc/RcRoomTemp`, the VR 90's dining-room temperature (corrected value, passive: never polled) (device VWS-40) |
| `sensor.geotherm_heating_circuit_flow_temp_desired_fine` | `mc/FlowTempDesired`, the curve output (0.5 K steps) |
| `sensor.geotherm_heating_circuit_flow_temp_desired` | `uih/FlowTempDesired`, its whole-degree floor W, 0 in hot water: what the integral and `sensor.heating_compressor_stop_temp` use (device VWS-33) |
| `number.geotherm_heating_temp_desired` | hand setter: read `mc/TempDesired`, write `mc/TempDesired/set` |
| `binary_sensor.geotherm_heating_compressor_running` | `ehp/Comp` |
| `binary_sensor.geotherm_heating_circuit_pump` | `ehp/Hc1Pump` |
| `sensor.geotherm_heating_energy_integral` | `ehp/Integral` (device VWS-34) |
| `sensor.geotherm_heating_compressor_start_integral`, `sensor.geotherm_heating_compressor_hysteresis` | `ehp/CompIntegral`, `ehp/CompHysteresis` (settings, no long-term statistics) |
| `sensor.heating_energy_mode` | the energy mode (see "Energy modes"); `active_heating` = compressor running for heating |
| `sensor.heating_circuit_return_temp_valid` | `ehp/HcReturnTemp`, masked during hot water and 5 min after (a package margin: the unit's return shows no tail, device VWS-12) |
| `sensor.heating_compressor_starts_daily` | daily delta of `ehp/CompStartsHc` (heating only) |
| `sensor.hot_water_compressor_starts_daily` | daily delta of `ehp/CompStartsHwc` (hot water only) |
| `select.heating_electricity_by_mode`, `sensor.heating_electricity_by_mode_<mode>` | Shelly energy per mode, daily (per-mode meter, five modes) |
| `select.heating_yield_by_mode`, `sensor.heating_yield_by_mode_<mode>` | `YieldTotal` (environmental yield, not delivered heat) per mode, daily (per-mode meter: `space_heating`, `water_heating`, `cooling`, `off`) |
| `sensor.space_heating_efficiency_today`, `sensor.hot_water_efficiency_today` | per-mode SPF H4 (design HPB-2) |
| `sensor.{heating,space_heating,hot_water}_efficiency_30d` | rolling 30-day SPF H4 (see "Energy modes") |
| `sensor.{heating,space_heating,hot_water}_{yield,electricity}_30d` | `sql:` 30-day kWh sums from long-term statistics |
| `sensor.heating_wanted_operating_mode` | wanted mode: `on` / `off` / `none` (unknown season: write nothing); reads no actual register |
| `automation.heating_comfort_control` | the only automatic writer: `ebusd/mc/OperatingMode/set` only |
| `input_boolean.heating_comfort_control_enabled` | master switch of the mode writer (no `initial:`; off = no write at all) |
| `input_boolean.victron_outage_shedding_active` | outage latch, defined in `packages/victron.yaml`; on = the mode writer writes nothing (nothing sets it yet) |
| `input_datetime.heating_mode_last_written` | when HA last wrote the mode: start of the 30 min hold |
| `sensor.ebusd_heating_ebusd_scan_status`, `binary_sensor.ebusd_heating_ebusd_running` | `ebusd/global/scan`, `/running` |

## Decisions in force

- **Mode law (`automation.heating_comfort_control`):** HA writes only `on` or `off`,
  never `auto`/`low` (the geoTHERM time program is ignored; Loxone owns the schedule). Heating
  season (`active_heating`, `neutral`): Loxone warm enough → `off`, otherwise → `on`; unknown,
  unavailable or a 24 h silent Loxone heats. Cooling season → `off` (cooling unaffected). Unknown
  season indicator → no write. Outage latch on → no write, re-evaluated when it goes off.
  At most one mode change per 30 min. Full table: design HPB-1. Below 3 °C outdoor `off` still
  heats to `TempDesiredLow` (device VWS-6).
- **Hold = `input_datetime.heating_mode_last_written`**, never the mode sensor's `last_changed`
  (that restarts the hold on every HA restart); a hand change at the wall does not touch it. A
  fresh helper (no `initial:`) reads today 00:00 local (CONFIRMED, `input_datetime/entity.py` at
  2026.11.1): on a fresh helper the first mode write is held only before 00:30.
- **Compressor cycling: no `CompHysteresis` change for now** (owner, 2026-11-21). Targets: < 8–10
  heating starts a day, runs ≥ 20–30 min. Met in mild weather at hysteresis 7 K and start integral
  −180 °min (2026-11-14…20: ≈ 5 heating + 2 hot-water starts a day, daily mean run 22–30 min;
  baseline before: 9–11 heating starts). OBSERVED, confounded: the heating curve and `TempDesired`
  changed in the same window, and so did `CompHysteresis` (likely 6 → 7 K; dated in the
  `plans/heating-curve-tuning.md` change log). Lifetime average heating run ≈ 60 min (13277 h ÷ 13385 starts, owner
  read), so short runs are a mild-weather effect.
- **Tuning levers, in order** (if runs shorten again; one change at a time, ≥ 3 nights of similar
  weather each): (1) the heating-circuit pump speed would be the main lever but has no software
  path on SW 0383 (device VWS-23); (2) a deeper `CompIntegral` (only with `BackupModeHc` =
  `no_backup`): longer runs and pauses; (3) `CompHysteresis`, only where flow reaches the stop line
  first. Basis: runs start at `CompIntegral` and end at integral ≈ 0 or on the stop line,
  whichever comes first (device VWS-2, VWS-3, VWS-4, VWS-5).
- **Cold weather:** `CompHysteresis` is one fixed value, no weather dependency described
  (device VWS-37);
  setpoint + hysteresis can exceed `FlowTempMax` (e.g. 28 + 9 = 37 °C) while floor protection sits
  at FlowTempMax + hysteresis + 2 K (46 °C at 9 K). Rule: raise the hysteresis only moderately (8–9 K) and on the first cold days
  step it back 1 K if run-end flow temperatures approach 35 °C;
  `sensor.heating_compressor_stop_temp` plots that stop point on the "Why runs end" graph.
- **Counting compressor cycling** (owner): starts = `sensor.heating_compressor_starts_daily` +
  `sensor.hot_water_compressor_starts_daily`; runtime, 24 h duty cycle and last run read `ehp/Comp`
  in every mode; average run = runtime ÷ both starts; `sensor.heating_efficiency_today` includes
  hot water. A baseline = 3 consecutive full days of comparable weather, each day's mean outdoor
  temperature noted. Mode flips count only changes between real modes, never into/out of
  `unavailable`/`unknown` (restarts). The settings sensors have no long-term statistics: log
  `CompHysteresis`/`CompIntegral` changes (date, time, old, new) and read every number within the
  recorder's raw history (`purge_keep_days`, `configuration.yaml`).

## Energy modes

`sensor.heating_energy_mode` is owner-defined, first match wins: table in design HPB-2 (tested as
a case table in `test_energy_mode`).

- `active_heating` is NOT a run: a run rolling heating → hot water → heating gives two
  `active_heating` segments but one machine start, counted in heating (device VWS-11). Run
  statistics therefore read `ehp/Comp`, starts the machine counters.
- The electricity meter keeps all five modes (Shelly Wh about every 60 s keeps the passive
  cycle's circulation-pump draw visible); the yield meter has one `space_heating` bucket (owner).
  Misbooking at active → hot water, hot water → passive and → off is accepted (owner).
- Every "efficiency" entity is the SPF H4 = (yield + electricity) ÷ electricity (design HPB-2;
  ids keep the `efficiency` name, owner). The combined `sensor.heating_efficiency_today` (includes
  hot water) stays next to the per-mode ones (owner); all daily SPFs render `unknown`, not 0,
  below 1 kWh electricity (owner).
- **Rolling 30 days** (owner): `space_heating_yield_30d` also sums the pre-merge statistics
  `sensor.heating_yield_by_mode_active_heating`/`_passive_heating`. Do not delete them from
  long-term statistics until 30 days after #164 is deployed, or the window shrinks.

## Known biases / open issues

- Keep the dual name/number parsing of enums (incl. raw `1` → `cooling`): the catalog generation
  is the current one (device VWS-32), but some enums arrive as numbers (device VWS-44).
- Unknown: whether ebusd echoes a value written to `mc/OperatingMode/set` on the read topic
  (UNPROVEN). The wanted-mode sensor reads no register, so the writer's hold uses
  `input_datetime.heating_mode_last_written`; check the echo when the writer is first armed.

## Tests

Package-specific test facts: `doc/heating/tests.md` (loads with the test files).

## Related

- `doc/heating/design.md` (mode law, energy modes, rejected PV boost); the unit:
  `doc/devices/vaillant-vws-83-2/`.
- `plans/heating-baseline-and-phase2-prerequisites.md` (raw-history retention),
  `plans/heating-curve-tuning.md` (tuning), `plans/heating-cycling-from-ehp.md` (unit questions).
