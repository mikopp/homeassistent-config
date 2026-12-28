# Victron: shed heating, hot water and car charging in a long power outage

## Overview

The Victron system carries the house through a blackout. In winter the heat pump then draws from
the battery: heating ~1.8 kW, hot water ~3.1–3.5 kW, but passive circulation only ~80 W (device
VWS-1). Goal (owner):

- **Shed** when the grid has been away for ≥ 15 min **and** the battery is below 50 %:
  no compressor run for heating (passive heating is fine), no hot-water charge, evcc mode `off`.
- **Restore** once the grid has been back for ≥ 5 min: every value HA changed goes back to what it
  was before.
- **Sun exception:** heating keeps running, or may run again, while the sun covers its compressor
  run; the same for hot water, each with its own threshold.
- All numbers are parameters (helpers). The logic belongs to `packages/victron.yaml`.

Researched against HA 2026.12.3 (`ci/versions/ha/Dockerfile`). Entity ids were not checked live
(no ha-mcp in the planning session): step 1.

## Decisions (owner)

| # | Decision |
|---|---|
| D1 | `mc/TempDesiredLow` is lowered while heating is shed and set back afterwards: below 3 °C outdoor mode `off` still heats towards it, compressor included (device VWS-6). An approved exception to the heating note's "no HA logic" rule. |
| D2 | evcc over MQTT, one loadpoint (step 3). |
| D3 | While the grid is away, heating and hot water run again only through the sun exception or the recovered battery (D5). evcc stays `off` until the grid is back. |
| D4 | Phone message on shed, on restore and when a write is not confirmed. |
| D5 | Battery recovered to ≥ 80 % (parameter) while the grid is away: heating, frost floor and hot water go back to their saved values; below the 50 % threshold they are shed again at once. Why: with a nearly full battery an island system throttles PV, so the measured surplus looks too small although the sun would suffice. |

## Architecture

Changes no `VIC-n` rule; adds one new section "Outage load shedding" (next free ID) to
`doc/victron/design.md`. Touches HPB-1 (`doc/heating/design.md`): one new gate on the mode writer.

### Grid signal
- New MQTT source `N/<portal-id>/system/0/Ac/ActiveIn/Source`: `240` = not connected (island),
  `1` = grid, `2` = generator, `3` = shore, `0` = not available (Victron `dbus_modbustcp`
  register list and Venus D-Bus wiki).
- `binary_sensor.victron_grid_outage`: `on` for `240`, `off` for `1`–`3`, anything else unknown.
  The grid watts are not used: 0 W is also normal with the grid present.
- The GX publishes on change only and does not retain, so this value can stay silent for months.
  A read request `R/<portal-id>/system/0/Ac/ActiveIn/Source` every minute makes it re-publish
  (dbus-flashmq README "Read requests"), so `expire_after: 300` means "GX not reachable".
- GX unreachable → unavailable → neither shed nor restore; the current state is held.
- `240` also appears if the Multi is told to ignore the grid. Treated as an outage: the house runs
  on battery either way.

### Helpers (no `initial:`)

| Helper | Value to set after deploy |
|---|---|
| `input_boolean.victron_outage_shedding_enabled` | arming switch; switching it off while shed restores everything |
| `input_number.victron_outage_soc_threshold` | 50 % |
| `input_number.victron_outage_soc_recovered` | 80 % (must be above the threshold) |
| `input_number.victron_outage_shed_delay` | 15 min |
| `input_number.victron_outage_restore_delay` | 5 min |
| `input_number.victron_outage_frost_floor` (D1) | 15 °C |
| `input_number.victron_outage_sun_heating_power` | 2200 W (heating draws ~1.8 kW, never above ~2 kW, device VWS-1) |
| `input_number.victron_outage_sun_hot_water_power` | 3600 W (hot water ~3.1–3.5 kW, device VWS-1) |
| `input_number.victron_outage_sun_on_delay` / `_sun_off_delay` | 10 min / 20 min |
| `input_boolean.victron_outage_shedding_active` | set by HA only: latch |
| `input_boolean.victron_outage_battery_recovered` | set by HA only: on at ≥ 80 %, off below 50 % or when the latch resets (D5) |
| `input_text.victron_outage_saved_{heating_mode,hot_water_mode,frost_floor,evcc_mode}` | set by HA only: captured value, `none` = nothing to restore |

Helpers survive an HA restart in the middle of an outage; a runtime `scene.create` snapshot would
not. The Victron package has no dashboard, so none is created.

### What is changed

| Item | Read | Write while shed | Status of the lever |
|---|---|---|---|
| Heating | `sensor.geotherm_heating_hvac_mode` (exists) | `ebusd/mc/OperatingMode/set` `off` | writes accepted (device VWS-28); `off` stops compressor runs except for frost protection (owner; device VWS-6) |
| Frost floor (D1) | new sensor on `mc/TempDesiredLow` | `ebusd/mc/TempDesiredLow/set`, parameter | writes work (owner, device T72); effect in frost: H2 |
| Hot water | new sensor on `hwc/OperatingMode` | `ebusd/hwc/OperatingMode/set` `off` | its own mode switch in the catalog (`disabled/on/off/auto`, read and write without installer level), separate from the time program (`hwc/Timer_<day>`), which stays untouched; writes accepted (device VWS-46), effect on a charge: H3 |
| evcc | new sensor on `evcc/loadpoints/1/mode` (retained) | `evcc/loadpoints/1/mode/set` `off` | evcc source `server/mqtt.go`; the captured mode is written back as received, because newer evcc versions replace `pv`/`minpv` by `smart` |

With `off` the circulation pump probably stops as well (~9 W standby), so there is less passive
heating than allowed. Accepted: the slab stays warm for hours. The two new ebusd sensors, their
polls and group entries live in `packages/heating.yaml`, which owns every ebusd register.

### Sun exception
- Power available to the heat pump = `sensor.victron_pv_net_power` (PV − house load) + the heat
  pump's own draw `sensor.technikraum_heizung_heizung_power`. Adding its draw back keeps a running
  compressor from cancelling its own permission.
- `binary_sensor.victron_outage_sun_covers_heating` / `_hot_water`: available power ≥ the
  threshold, `delay_on` 10 min, `delay_off` 20 min (parameters). So a permission lasts ≥ 20 min
  and compressor starts stay ≥ 30 min apart (unit: 20 min, device VWS-10). Price: up to 20 min
  from the battery when the sun goes. An input unavailable → not covered.
- Covered when shedding starts: the item is not switched off at all. Covered later: its saved
  value is written back while the saved copy is kept, and it is shed again when the sun goes.
- The frost floor follows heating.

### One reconcile automation
`automation.victron_outage_load_shedding`, `mode: single`, triggered every minute, on HA start and
on changes of the grid signal, SOC, sun sensors and arming switch. Each run compares wanted with actual:

1. **Start shedding:** armed, outage `on` for ≥ shed delay, SOC < threshold → set the latch.
2. **While latched and the grid is away:** per item, only with a valid read:
   - nothing saved → save the current value **first**;
   - not allowed, current value equals the saved one → write the shed value;
   - allowed, current value equals the shed one → write the saved value, keep it saved.
   - Allowed = covered by the sun or battery recovered (D5); never for evcc.
   - Any other value was set by hand: leave it.
3. **Restore:** grid back for ≥ restore delay, or disarmed → per saved item:
   - still at the shed value → write the saved value, clear it once the read-back confirms;
   - changed by hand meanwhile → leave it, clear the saved value;
   - read unavailable → keep it and retry on the next run.
   - All cleared → reset the latch.
4. After each write to ebusd request a fresh read (`/get`) and wait up to 3 min for the read-back
   (MQTT lagged about 2 min after a write, device T67). Unconfirmed: retried by a later run; one
   message after 10 min (D4).

Consequences:
- An outage returning during the 5 min or mid-restore keeps the original saved values; the shed
  values are never captured as "original".
- An HA restart restarts the 15 / 5 min count (`last_changed`), but keeps latch and saved values.
- An item already at its shed value (e.g. heating `off` in summer) gets no write.

### Interlock with the comfort control
`automation.heating_comfort_control` (disarmed today) would switch heating back on. It gets the
condition "latch off" and the latch as a trigger. Shed and restore writes stamp
`input_datetime.heating_mode_last_written`, so its 30 min hold still holds (device VWS-10).

### Rejected alternatives
- **Lower `mc/TempDesired`** (pump keeps running): the energy integral has no known clamp
  (device VWS-5), so hours at a low setpoint could delay the compressor for hours after restore.
- **Deeper `ehp/CompIntegral`:** needs ebusd installer access (device T70); does not end a run.

### Alternative under check: EVU contact (terminal 13)
The unit's own block for compressor and backup heater while the pumps stay powered (device README,
electrical plan): passive heating would continue and nothing would need saving or restoring.
- eBUS can only **read** it: `ehp/PowerCut` has no write entry in the catalog. Using it needs a
  relay on the terminal, i.e. wiring.
- What eBUS can show (owner: no opening of the unit): `PowerCut` = `yes` once proves the contact
  is wired and used by the grid operator. `no` for days proves nothing: not wired and never
  switched look the same.
- It blocks heating and hot water together, so the separate sun thresholds would be lost.
- So this plan goes ahead with the bus writes; a relay solution would be a follow-up plan.

## Hypotheses (UNPROVEN)

- H2: with `mc/TempDesiredLow` at 15 °C frost protection does not start the
  compressor on a warm slab (formula in device `heating-curve.md`: ≈ 20.6 °C flow at −10 °C).
- H3: `hwc/OperatingMode` `off` stops a running charge and prevents new ones.
- H4: the GX reports `240` in a real outage, and the read request is answered with the value.

## Steps

### Phase 1: facts (no code)
1. [TODO] Check live that all consumed entity ids exist.
2. [DONE] Bus writes: `hwc/OperatingMode` off / auto accepted (device VWS-46, T71),
   `mc/TempDesiredLow` writes work (owner, T72). Left for step 11: a running charge (H3), frost
   protection at 15 °C (H2).
3. [DONE] evcc publishes `evcc/loadpoints/1/mode` = `smart` over MQTT (seen 2026-12-28).
   `/set` works (owner, used in other automations). For step 7: evcc clears its retained topics on shutdown: an empty
   payload must read as unavailable, never as a mode to capture.
4. [TODO] EVU check over eBUS, together with `plans/heating-cycling-from-ehp.md` step 18: log
   `ebusctl read -f -c ehp PowerCut` every 5 min for about a week, including lunch time, and read
   `ehp ElectricWiringDiagram` and `uih EhpTimeOfPredictedPowerCut` once. Blocks no other step.
5. [IN_PROGRESS] `system/0/Ac/ActiveIn/Source` is published and reads `1` with the grid present
   (seen 2026-12-28). Left: `240` with the mains breaker off, answer to a read request (H4); can
   be done with step 11. The value was read on the GX's own
   broker; the bridge to HA's broker forwards listed topics only (owner), so step 10 adds both.

### Phase 2: implementation (after approval)
6. [DONE] `packages/heating.yaml`: `sensor.geotherm_hot_water_mode` (`hwc/OperatingMode`) and
   `sensor.geotherm_heating_temp_desired_low` (`mc/TempDesiredLow`), polls (`?7`), group;
   interlock in the comfort control, with tests. The latch
   `input_boolean.victron_outage_shedding_active` was already created here, in
   `packages/victron.yaml` (the interlock needs it to exist); nothing sets it yet.
7. [DONE] `packages/victron.yaml`: `sensor.victron_grid_source`, its read request,
   `binary_sensor.victron_grid_outage`, the remaining helpers, the two sun sensors and
   `sensor.victron_outage_evcc_mode`, with tests; design VIC-14. Built before step 1 (live ids)
   and H4 are settled. Nothing acts on it yet.
8. [TODO] `packages/victron.yaml`: the reconcile automation and messages. Depends on 6, 7. From step 7:
   - the saved-value helpers read `unknown` until first written: same meaning as `none`;
   - an unset number stands at its `min` (recovered 0 % is always reached): refuse to shed unless
     recovered > threshold;
   - `last_changed` of the outage sensor restarts after every GX gap, so a gap restarts the 15 / 5 min.
9. [TODO] Tests in `tests/ha/test_victron.py` and `test_heating_comfort.py`:
   - thresholds: 14 vs 15 min, SOC 50 vs 49.9, SOC falling after the 15 min, 4 vs 5 min back;
   - capture and exact restore of every item; item already `off`; value changed by hand;
   - outage returning before and during restore; SOC at 79.9 vs 80 % and falling back below
     50 % while shed, evcc still `off`;
   - restart while shed; GX, ebusd or evcc unavailable; disarm while shed; lost write;
   - sun: covered at shed start, covered later, sun lost again, clouds shorter than the delays,
     hot water not covered while heating is, own draw added back, Shelly unavailable;
   - comfort control armed: no write while latched, resumes afterwards.
   Then the full `.github/scripts/ci-local.sh`.

### Phase 3: rollout
10. [TODO] Deploy (owner). PR lists the post-deploy steps:
   - Mosquitto bridge lines, then restart Mosquitto (device VWS-41):
     - `topic ebusd/hwc/OperatingMode in 0`, `topic ebusd/hwc/OperatingMode/get out 0`,
       `topic ebusd/hwc/OperatingMode/set out 0`
     - `topic ebusd/mc/TempDesiredLow in 0`, `topic ebusd/mc/TempDesiredLow/get out 0`,
       `topic ebusd/mc/TempDesiredLow/set out 0`
     - check that `topic ebusd/mc/OperatingMode/set out 0` exists;
   - Victron bridge, seen from HA's broker (only these two exact topics, no wildcard):
     - `topic N/<portal-id>/system/0/Ac/ActiveIn/Source in 0`
     - `topic R/<portal-id>/system/0/Ac/ActiveIn/Source out 0`
     - check: `mosquitto_sub` on HA's broker shows the value within a minute of the deploy;
   - evcc: `evcc/loadpoints/1/mode` and its `/set` must reach HA's broker (directly or bridged);
   - prove each new `/set` line by writing the current value;
   - set the parameters, arm the switch last.
11. [TODO] Live check (settles H2 in a frost spell, H3 during a hot-water charge, H4): threshold temporarily above the SOC, delays at 1 min, mains breaker off;
   compare all values before and after. Put the parameters back.
12. [TODO] Close: done per `doc/KNOWLEDGE.md#K-6`.

## Knowledge homes to update

- `doc/victron/design.md` new outage section; `doc/victron/notes.md` entity map and grid signal.
- `doc/heating/design.md` HPB-1 (gate); `doc/heating/notes.md`: writer statements, the
  `TempDesiredLow` rule (D1), entity map.
- `doc/devices/vaillant-vws-83-2/`: hot-water lever and register, H2, H3 and `PowerCut` results (T rows).

## Status

- Plan approved by the owner, D1–D5 decided. Steps 2 and 3 done, 5 far enough to build on.
  Step 6 done (heating package prepared, not deployed). Step 7 done (signals and helpers,
  not deployed). Next: step 8, on the owner's go.
- [TODO] 1–5 facts
- [DONE] 6 heating package
- [DONE] 7 signals and helpers
- [TODO] 8–9 reconcile automation and tests
- [TODO] 10–11 rollout
- [TODO] 12 Close
