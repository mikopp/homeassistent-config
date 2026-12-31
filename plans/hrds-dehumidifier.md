# HRDS dehumidifier, coordinated with the airflow package

## Overview
The HRDS+ 30 dehumidifier (with recirculation) sits in the supply duct of the ComfoAir Q350 and is
reached through the HACS integration `innova_hrds`. Goal: Home Assistant requests dehumidifying
when the house is too humid, only when it is worth it, and holds the Q350 where it helps the run.

- **New package** `packages/hrds_dehumidifier.yaml`: decides and writes the HRDS dehumidify request.
- **Airflow package**: gets an HRDS layer in its single decision, and stays the only writer of the Q350.

Not here: HRDS cooling (integration request, sun peaks, evaporator setpoint, pump-only cooling) would
be a separate plan. Also out: changing the HRDS fan band, dehumidifying in winter or outside the boost
window at home, PV priority between loads, moving the humidity settings out of the airflow package.

## Status
Checked against `master` and integration 0.10.1 on 2026-12-31. **No code yet. Owner, 2026-12-31: build before
measuring, but not now; the start needs a separate go-ahead.**

| Step | State |
|---|---|
| 1. Checks on the live system | [TODO] |
| 2. Brine flow fixed (#98) and supply air measured (owner); precondition for running | [TODO] |
| 3. Airflow: shared boost window and moisture test | [TODO] |
| 4. Airflow: HRDS layer, controller, boost | [TODO] |
| 5. Energy: battery floor | [TODO] |
| 6. HRDS package and tests | [TODO] |
| 7. Dashboard | [TODO] |
| 8. Deploy and dry run (owner) | [TODO] |
| 9. Close | [TODO] |

## Facts this rests on
Unit facts: `mikopp/homeassistant-innova-hrds`, `doc/references/UNIT_BEHAVIOUR.md` (T = its test log,
§ = its sections).

| Fact | Consequence |
|---|---|
| Every dehumidify request opens the damper and runs the fan (§9.3). Running without recirculation is not intended by the vendor; the recirculated air cools the inverter (integration #96) | A run always adds room air; never try to switch recirculation off |
| The fan runs at its band minimum, 50 %, estimated 150 m³/h (T16, T22-T28); HA cannot set its speed | The Q350 is the only airflow lever |
| The unit is rated for 300 m³/h through the coil | 150 from the Q350: preset medium |
| Compressor on 6.5-8 min after the request (T11, T18), off within 1-2 min of the end (T19) | A minimum runtime |
| In a long request the compressor stops by itself after 92-94 min and restarts about 6 min later, no alarm (T34) | Normal. Not the end of a run, not a fault |
| At the right water flow the supply air is slightly below room temperature; with cold brine or a high flow it falls to about the water temperature (§6) | See R1. No supply air temperature has been recorded on this unit |
| Brine circuit, own small pump in a branch parallel to the heat pump: with the heat pump **compressor** on, the branch lost its flow, water 46 °C, AL12, then AL03 ended the request (T38, integration #98, open) | See R2. The same case during **passive cooling** has not been measured |
| Brine circuit: no active winter dehumidifying (coil can freeze) | Never in `active_heating` |
| The unit's own room temperature limit PU13 is 10 °C on this unit, not the handbook's 22 °C, and did not veto a start without a room probe (§15, T15) | No conflict with a 22 °C house |
| Maximum draw 800 W (handbook December 2026; older text said 820 W); steady compressor output 25-27 % (T12, T18) | 500 W is a cautious starting value |

House (owner, 2026-12-31):
- Indoors about 22 °C in summer with the present cooling, 23-23.5 °C on very hot late-summer days,
  never 25 °C. The handbook's capacity (26 °C, 60 %) is therefore not reached; expect less.
- The brine circuit has ample volume: the HRDS's heat into it is no concern. This says nothing about
  the flow through the HRDS branch (R2).
- Ducts at the ceiling are insulated, those inside the walls are not; the walls are filled with rock wool.

**Thresholds at these temperatures.** The airflow package compares dew points computed at the target
temperature, not at the room temperature. Example with target 21.5 °C (check 1 records the real values):

| Humidity setting | Threshold (dew point) | Equals at 22 °C | Equals at 23.5 °C |
|---|---|---|---|
| target 50 % | 10.6 °C | 48 % | 44 % |
| max 60 % | 13.4 °C | 58 % | 53 % |

On hot days a run so starts at a lower relative humidity. That is intended: the moisture is the same.

## Decisions in force
All confirmed by the owner. Numbers are the original ones; missing numbers were dropped or merged earlier.

| # | Decision |
|---|---|
| 1, 18 | PV gate built in the HRDS package. One battery floor for all PV-surplus loads, in `packages/energy.yaml`, kept shared although the HRDS is its first consumer |
| 2 | No extra outdoor-humidity guard on the Q350's flush or boost; their dew gates suffice |
| 9 | Own stop hysteresis for the HRDS |
| 10 | At home only inside the boost window, also above max. A run inside its minimum runtime finishes it. Ignored in Away |
| 11, 26 | The HRDS is a **layer of the airflow decision**, not extra branches: while it runs the decision is `hrds_dehumidify`. The normal decision is kept as `base_state`, the only part the HRDS reads |
| 13 | Hold the Q350 at medium, with the profile that brings in the least moisture: intake dry enough → `cool`, else `warm` |
| 14 | At home, a pending drying boost goes first below max; above max the HRDS goes first and the boost is suspended |
| 15 | The package never switches the unit on or off. It acts only while the unit is on **and** its own enable switch is on. Unit switched off mid-run: clear our request, end the run |
| 16 | No run in `active_heating` |
| 17 | **Any heat pump compressor run** (hot water or heating) pauses a run at once, also inside the minimum runtime; afterwards it restarts with a fresh one, silently. Permanent, not only until #98 is solved. Signal: heat pump power above 1000 W, nothing from ebusd (extended 2026-12-31) |
| 19 | Free cooling does not stop the HRDS |
| 20 | `airflow_*` names stay; the HRDS depends on the airflow package. Only the boost window becomes a shared sensor |
| 21 | One notification at the start and one at the end of a run. The airflow package is silent during a run and for 3 min after |
| 22 | Own dashboard |
| 23 | Deploy by hand, no writes through ha-mcp |
| 24 | Away: no boost window; run above target when there is free PV **or** the ventilation flushes. Above max alone is no Away reason; a pending boost does not hold it back |
| 25 | Medium also in Away: the controller lifts Away explicitly for the run (latch) and restores it. The house still counts as Away meanwhile. Away set by hand during a run is lifted again and restored |
| 27 | The HRDS also runs with the airflow automation off; the hold still applies and the Q350 gets its previous state back |
| 28 | Steps 3-7 are built before the measurements; the automation stays off until step 2 has passed |
| 29 | Supply air too cold: throttle the brine branch **and** stop runs on a supply air sensor, which has to be fitted |
| 30 | **Precondition for running the HRDS at all: integration #98 is fixed**, so the branch keeps its flow while the heat pump's brine pump runs. Passive cooling runs almost constantly in summer, so pausing for it is no option |

Starting values: draw 500 W, minimum runtime 45 min, stop hysteresis 0.5 °C. Proposed, not yet confirmed:
supply air margin 2 °C.

## Open questions for the owner
- **Q1 Battery floor value** (percent). An owner-set helper, so only needed at deploy.
- **Q2 Supply air sensor.** Which one: a Home Assistant temperature sensor in the duct (proposed), or a
  probe on the HRDS itself (optional, NTC 10 kΩ B3435; needs an input allocated in the unit's menu).

## Design

### HRDS package (new)
Writes the integration's *Dehumidify request* and nothing else. Integration entities below are named by
their name in the integration; their ids are looked up in check 1, never derived. The new `hrds_*` ids
must not collide with ids the integration already registered.

**Helpers:** `input_boolean.hrds_automatic_enabled`; `input_number.hrds_power_demand` (W),
`hrds_off_dew_diff` (°C), `hrds_min_runtime` (min), `hrds_supply_air_margin` (°C); `timer.hrds_min_runtime`;
`input_boolean.hrds_run_open` (internal: a run between its two notifications);
`input_boolean.hrds_supply_air_lockout` (set by a cold stop, cleared by the owner).

**Sensors:**
- `sensor.hrds_pv_surplus`: `sensor.victron_pv_net_power` (signed) plus `hrds_power_demand` while
  *Compressor status* is `on`, clamped at 0 after adding. The add-back keeps a run from ending itself.
- `binary_sensor.hrds_pv_surplus_available`: surplus ≥ demand and battery floor OK, 5 min delay both ways.
- `binary_sensor.hrds_indoor_above_max`, `_above_target`: trigger-based Schmitt on
  `sensor.airflow_min_indoor_dew_5min` against `sensor.airflow_dew_point_max` / `_target`; off at
  threshold − `hrds_off_dew_diff`.
- `binary_sensor.hrds_paused_for_heat_pump` (state-based): `sensor.technikraum_heizung_heizung_power`
  above 1000 W, at once; off after 5 min below, so a compressor restart does not flap the HRDS. Passive
  cooling draws about 150 W, a compressor run 1.8 kW or more (device VWS-1). No power value counts as
  running: pausing is the safe side. No change to `heating.yaml`.
- `binary_sensor.hrds_supply_air_too_cold`: supply air sensor below indoor dew point
  (`sensor.airflow_min_indoor_dew_5min`, despite its name the house average) + `hrds_supply_air_margin`
  for 10 min. Judged only once the compressor has been on for 10 min: before that cold brine already
  flows without reheat, and that phase is looked at in step 2c.
- `binary_sensor.hrds_dehumidify_wanted` (state-based), the reasons without the pause:
  ```
  base     = airflow decision, attribute base_state        # absent or 'off': no boost, no flush
  home     = boost_window and (above_max
             or (above_target and pv_available and base != moisture_flush_boost))
  away_run = above_target and (pv_available
             or base in [moisture_flush_boost, moisture_flush_cooling])
  wanted   = unit is on and season != active_heating
             and (away_run if airflow_away_active else home)
  ```
- `binary_sensor.hrds_dehumidify_needed` (state-based): wanted, not paused, no lockout, and the supply
  air sensor has a value (no unattended run without it).
- `binary_sensor.hrds_dehumidify_active` (state-based), what the airflow decision reads: *Dehumidify
  request* **or** *Recirculation active* on, so also a run started by hand. Unknown → off.
- `sensor.hrds_state`: `off`, `unit_off`, `outside_window`, `idle`, `dehumidify_max`, `dehumidify_pv`,
  `dehumidify_away_pv`, `dehumidify_away_flush`, `min_runtime`, `paused_heat_pump`,
  `supply_air_cold` (lockout), `no_supply_air_sensor`, `blocked`.

**Automation** `hrds_dehumidify_controller` (queued; writes only on a difference to the read-back; the
read-back lags a write by up to about 30 s, T39):

| Situation | Action |
|---|---|
| Paused, request on | Request off at once, cancel the timer, silent |
| Needed, request off | Request on, start the timer; new run → start notification |
| Request refused by the integration | State `blocked`, end the run ("refused"); no retry loop |
| Not needed, not paused, timer idle | Request off, end the run |
| Wanted clears while paused | End the run |
| Supply air too cold | Request off at once, also inside the minimum runtime; set the lockout, end the run ("supply air too cold"). No automatic restart: the cause is the brine setting, so the owner throttles and clears it |
| Supply air sensor lost for 10 min during a run | Request off, end the run; no lockout |
| Unit or automation switched off | Request off, cancel the timer, end the run |
| Compressor off while the request is on (T34) | Nothing |

Ending a run sends one notification with reason and duration.

### Airflow package (surgical changes)
Architecture touched: `doc/airflow/design.md` AF-2, AF-6, AF-7.1, AF-7.2, AF-8. Its invariants hold:
one decision, consumers read only the decision, the decision never reads a device output it controls.

1. **`binary_sensor.airflow_boost_window_active`** (state-based): the workday / schedule expression now
   inline in `airflow_humidity_drying_needed`, which then reads it. Behaviour unchanged.
2. **`binary_sensor.airflow_intake_dry_enough`** (trigger-based, 0.3 °C `this.state` band, 10 min
   delays, like the flush sensor): intake dew + `airflow_min_dew_diff` below indoor dew **and** intake
   dew below the max dew point. Flush, free cooling and boost imply it.
3. **Decision macro** `custom_templates/airflow_decision.jinja`: compute today's result, keep its state
   as `base_state`. Then, if `hrds_dehumidify_active` is on and either automation is on: state
   `hrds_dehumidify`, profile by the moisture test (unknown → `warm`), ventilation `dehumidify`.
   Returns a fourth field, exposed as attribute `base_state`. HRDS inputs do **not** join the
   decision's availability: an HRDS outage must not stop the ventilation.
4. **`airflow_away_active`** (binary sensor, state-based): away function on or
   `input_boolean.airflow_away_lifted` on. Both automations' Away guards read it.
5. **Ventilation controller:**
   - runs while either automation is on; with only the HRDS one on, all existing branches are inert;
   - new block before the Away guard, on ventilation `dehumidify` and no boost running: lift Away
     (latch first), then auto off, preset medium. A manual boost is left alone (more air than medium);
   - at the end: restore Away from the latch. With the airflow automation off, restore preset, auto
     mode and profile from a snapshot taken before the first write (`scene.create`, latch
     `input_boolean.airflow_hrds_snapshot`); no snapshot (restart) → auto mode on. Airflow automation
     switched on during the run → drop the snapshot; switched off during a run → auto mode on;
   - triggers added: away function → on, both enable switches;
   - notifications skipped during a run and 3 min after it, here and in the boost automation.
6. **Boost automation:** the start trigger lists the levels a boost may start from, and the stop branch
   lists the levels that end one. **Both lists must gain `dehumidify`**, or a boost is neither stopped
   when a run starts nor started again after it.
7. **`climate.airflow_climate`**: `hrds_dehumidify` shows action `drying`. `hvac_mode` stays as it is;
   the component echoes every mode change back into a write (#154), so test this with the hold.

### Energy package
`input_number.energy_pv_min_battery_soc` and state-based `binary_sensor.energy_pv_battery_ok`
(`sensor.victron_battery_soc` ≥ floor, availability on the SoC).

### Dashboard (new, `dashboards/hrds-dashboard.yaml`, registered in `configuration.yaml`)
Unit (climate); automation state, reasons, pause and timer; what the unit does (request, compressor,
fan, recirculation, damper, valve/pump, water and evaporator temperature); can it run (*Allow
operational requests*, *Brine temperature guard*, *Setup check*, *Water circuit check*, alarms);
ventilation during a run; dew point history (indoor, target, max, intake); solar and battery; all
owner-set helpers including the Away latch; logbook.

## Steps

### 1. Checks on the live system [TODO]
Read-only through ha-mcp, or by the owner. None was done in this refresh (no ha-mcp access). Blocking
for step 6: a, c, d. Blocking for step 4: b.

- a. **Entity ids** of the integration's entities named in this plan, and that these states exist:
  *Unit status* `on`; *Compressor status* `on`; *Operating mode (season)* `summer`. Also the live ids of
  the airflow, heating and Victron entities above, and the current target, min and max humidity.
- b. **Q350 medium ≈ 150 m³/h** (`sensor.comfoconnect_pro_supply_fan_volume` at preset medium, no
  boost, not Away; also low). Pass 130-170. Otherwise medium has to be set on the Q350 itself.
- c. **Write path:** unit on, *Allow operational requests* on, *Enable dehumidify (DEU) via Modbus* on,
  brine guard not blocking, *Setup check* `ok`.
- d. **Compressor signal:** over a week, `sensor.technikraum_heizung_heizung_power` is above 1000 W in
  every compressor run (hot water, heating) and never in passive cooling; how fast it reports a start
  (in T38 the water was at 31 °C within a minute); typical length and number of runs.
- e. **HRDS draw** (not blocking): a clamp or plug reading during a run, else keep 500 W.

### 2. Brine flow fix and supply air [TODO]
Owner, at the unit. Needs the supply air sensor (Q2), fitted right after
the unit in the insulated part, before the first wall duct. Settles R1 and R2. Blocks switching the
automation on, not the build (decision 28). Results go to the integration repo (#98, #123).

- a. **Flow in the HRDS branch** at each of the three pump steps, unit compressor off: small pump alone;
  heat pump in **passive cooling** (the deciding one: compressor runs are paused anyway); heat pump
  compressor on. The unit needs 1.5-3.0 l/min. Then fix the hydraulics as #98 describes (valves 12 and 15,
  pump step, throttle; series connection if that is not enough) and measure again. Pass: at least
  1.5 l/min in passive cooling. Without a pass the automation stays off.
- b. **Dehumidify run in passive cooling, both pumps running:** water below 25 °C, evaporator settling at 5-7 °C after 10 min, no
  AL12. End the request if the water passes 25 °C.
- c. **Supply air** temperature after the unit through a whole run, also with the Q350 at its lowest
  level, next to the indoor dew point, including the 6.5-8 min before
  the compressor starts. Throttle until it stays above dew point + margin, within 1.5-3.0 l/min. A dew point sensor in the wall cavity is not needed for this.

### 3. Airflow: boost window and moisture test [TODO]
Design points 1 and 2. Depends on nothing. Gate: `ci-local.sh --package airflow_cooling` unchanged
and green, plus tests for both sensors.

### 4. Airflow: HRDS layer [TODO]
Design points 3-7. Depends on 1b, 3. Update the decision table and the notes in the same change.

### 5. Battery floor [TODO]
Depends on nothing; the value (Q1) is set at deploy.

### 6. HRDS package [TODO]
Depends on 1, 3-5, Q2. With note, symlink rule and `tests/ha/test_hrds_dehumidifier.py`.

### 7. Dashboard [TODO]
Depends on 6.

### 8. Deploy and dry run [TODO]
By hand; instructions in the PR. Restart needed (macro, helpers, dashboard). The automation stays off
until step 2 and the checks pass. Dry run: `hrds_state`, preset and profile, about 150 + 150 m³/h, both
notifications, one compressor pause, one run longer than 95 min, Away lifted and restored, supply air
against the indoor dew point. Bypass: during a run with dry intake air, does the bypass estimate follow
`warm` / `cool`? If not, decision 13 is best effort. Rollback: switch the automation off.

### 9. Close [TODO]
Close: done per doc/KNOWLEDGE.md#K-6. Knowledge homes to update:
- new `doc/hrds/notes.md` with its symlink rule, and `doc/hrds/design.md` if the K-4 threshold is met;
- `doc/airflow/notes.md` and `doc/airflow/design.md` (AF-2, AF-6, AF-7.1, AF-7.2, AF-8): HRDS layer, Away
  lift, quiet hand-back; `doc/energy/notes.md`: battery floor;
- unit facts through the `device-knowledge` skill, pointing to the integration repo, not copying it.

## Tests
In-process (`tests/ha`), the integration's entities as seeded states.

- **HRDS:** window, max, target + PV, pending boost, `active_heating`, both Away reasons, free cooling no
  gate; Schmitt bands; minimum runtime; PV add-back and floor; pause at 1000 W, 5 min
  release, no power value; cold supply air: stop, lockout, no restart, not judged before the compressor
  has run 10 min; supply air sensor missing at start and lost mid-run; compressor off with the request on changes nothing; exactly one start and
  one end notification per run, also across a pause; refused request; unit or automation off mid-run;
  *Unit on/off request* and the integration request never written.
- **Airflow:** every existing decision row unchanged with the HRDS off, and kept as `base_state` with it
  on; unknown HRDS → normal decision; both automations off → `off`; medium from every prior state; boost
  stopped at the start and started again after the run (list change in point 6); manual boost untouched;
  Away lift, restore, latch cleared by hand, Away set mid-run; snapshot, restart without snapshot, airflow
  automation switched during a run; quiet period; no write loop through the climate entity (#154).
- **Energy:** floor sensor at, above and below the floor, and unavailable.

## Risks and accepted trade-offs
- **R1 Condensation inside the walls (hypothesis, UNPROVEN).** With cold brine or a high flow the
  supply air can fall to about the brine temperature. In October the brine read 14.3-15.3 °C while
  flowing (T17); above max the indoor dew point is about 13.4 °C or more (table above), 15.3 °C at
  23.5 °C and 60 %. The margin can so be nil on the uninsulated ducts in the walls. Rock wool does not
  stop water vapour. It is hidden and slow to notice, so measure before unattended runs (step 2c) and stop on the
  sensor afterwards (decision 29). One sensor against the house average: a more humid room is covered only
  by the margin.
  Throttling the branch raises the supply air; too little flow leads to AL12.
- **R2 Branch flow with the heat pump running.** Must be fixed first (step 2a, 2b). Compressor runs are
  paused (decision 17), so passive cooling, almost constant in summer, is the state that decides.
  The fix is a precondition (decision 30). The unit protects itself
  (AL12, AL03), but AL12 more than 5 times an hour needs a manual reset.
- **R3 #153:** an input that is briefly unavailable makes the decision pass `medium` and restarts a
  boost. The HRDS reads `base_state`, so it can see the same flap; the minimum runtime absorbs it.
- Hot days: medium although the ventilation would hold low. Limited to window and run.
- Humid nights at home: no run outside the window, also above max.
- Away: with humid outdoor air and no sun no run. Coming home from the ComfoConnect app during a run,
  Away returns at its end and has to be switched off again.
- `cool` only permits the bypass; the Q350 opens it when that also suits the temperature.
- Two loads can see the same PV surplus; priority between them is a later plan.
