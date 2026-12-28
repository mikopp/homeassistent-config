# Victron: shed heating, hot water and car charging in a long power outage

## Overview

The Victron system carries the house through a blackout. In winter the heat pump then draws from
the battery: heating ~1.8 kW, hot water ~3.1–3.5 kW, but passive circulation only ~80 W (device
VWS-1). Goal (owner):

- **Shed** when the grid has been away for ≥ 15 min **and** the battery is below 50 %:
  no compressor run for heating (passive heating is fine), no hot-water charge, evcc mode `off`.
- **Restore** once the grid has been back for ≥ 5 min: every value HA changed goes back to what it
  was before.
- All numbers are parameters (helpers). The logic belongs to `packages/victron.yaml`.

Researched against HA 2026.12.3 (`ci/versions/ha/Dockerfile`). Entity ids were not checked live
(no ha-mcp in the planning session): step 1.

## Open decisions (owner)

| # | Question | Recommendation |
|---|---|---|
| D1 | Below 3 °C outdoor, heating mode `off` still heats towards `TempDesiredLow` (20 °C here) after the 3 h frost delay, compressor included (device VWS-6). Lower that value too while shedding? It needs an exception to the heating note's rule "`mc/TempDesiredLow` gets no HA logic". | Yes: lower to a parameter (15 °C) and restore it. Without it the compressor can return in exactly the cold outages this is for. |
| D2 | How does evcc reach HA: does it publish to HA's MQTT broker, or is a HACS integration with a mode `select` installed? How many loadpoints? | MQTT (`evcc/loadpoints/1/mode`, `/set`), one loadpoint. |
| D3 | Battery back above 50 % (sun) while the grid is still away: stay shed? | Yes, as you wrote it: only the returning grid restores. Avoids toggling around 50 %. |
| D4 | Phone message on shed, on restore and when a write is not confirmed? | Yes, same notify target as the ebusd alert. |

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
| `input_number.victron_outage_shed_delay` | 15 min |
| `input_number.victron_outage_restore_delay` | 5 min |
| `input_number.victron_outage_frost_floor` (D1) | 15 °C |
| `input_boolean.victron_outage_shedding_active` | set by HA only: latch |
| `input_text.victron_outage_saved_{heating_mode,hot_water_mode,frost_floor,evcc_mode}` | set by HA only: captured value, `none` = nothing to restore |

Helpers survive an HA restart in the middle of an outage; a runtime `scene.create` snapshot would
not. The Victron package has no dashboard, so none is created.

### What is changed

| Item | Read | Write while shed | Status of the lever |
|---|---|---|---|
| Heating | `sensor.geotherm_heating_hvac_mode` (exists) | `ebusd/mc/OperatingMode/set` `off` | writes accepted (device VWS-28); that `off` ends a running compressor run: hypothesis H1 |
| Frost floor (D1) | new sensor on `mc/TempDesiredLow` | `ebusd/mc/TempDesiredLow/set`, parameter | read works; write in the catalog without installer level, untested here: H2 |
| Hot water | new sensor on `hwc/OperatingMode` | `ebusd/hwc/OperatingMode/set` `off` | in the catalog (`disabled/on/off/auto`, read and write without installer level), never tried here: H3 |
| evcc | mode topic or `select` (D2) | mode `off` | evcc source `server/mqtt.go` has a `mode` setter per loadpoint |

With `off` the circulation pump probably stops as well (~9 W standby), so there is less passive
heating than allowed. Accepted: the slab stays warm for hours. The two new ebusd sensors, their
polls and group entries live in `packages/heating.yaml`, which owns every ebusd register.

### One reconcile automation
`automation.victron_outage_load_shedding`, `mode: single`, triggered every minute, on HA start and
on changes of the grid signal, SOC and arming switch. Each run compares wanted with actual:

1. **Start shedding:** armed, outage `on` for ≥ shed delay, SOC < threshold → set the latch.
2. **While latched and the grid is away:** per item, only with a valid read:
   - nothing saved → save the current value **first**;
   - current value still equals the saved one and differs from the shed value → write the shed value.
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
- **EVU contact (terminal 13) on a relay:** the unit's own block for compressor and backup heater
  while the pumps stay powered (device README, electrical plan), with nothing to save or restore.
  Technically the cleanest, but it is wiring work and it is open whether the contact is already
  used (`plans/heating-cycling-from-ehp.md` step 18). Worth a look if H1 or H3 fails.

## Hypotheses (UNPROVEN)

- H1: heating mode `off` stops a running compressor run (after the 4 min minimum run).
- H2: `mc/TempDesiredLow` accepts a bus write, and at 15 °C frost protection does not start the
  compressor on a warm slab (formula in device `heating-curve.md`: ≈ 20.6 °C flow at −10 °C).
- H3: `hwc/OperatingMode` accepts `off`, stops a running charge and prevents new ones.
- H4: the GX reports `240` in a real outage, and the read request is answered with the value.

## Steps

### Phase 1: facts (no code)
1. [TODO] Owner answers D1–D4. Look up the evcc entity or topic and check that all consumed
   entity ids exist live.
2. [TODO] Unit tests on the heat pump, each with the owner's consent and the original value
   written back. Depends on D1. Record as T rows (`device-knowledge` skill):
   - `ebusctl read -f -c hwc OperatingMode`, write `off`, read, restore; once during a charge (H3);
   - heating `off` during a compressor run, watch `ehp/Comp` (H1);
   - `mc/TempDesiredLow` write and read-back (H2, write part).
3. [TODO] Listen to `system/0/Ac/ActiveIn/Source`: normal value, answer to a read request, and
   if the owner agrees a short test with the mains breaker off (H4).

### Phase 2: implementation (after approval)
4. [TODO] `packages/heating.yaml`: sensors for `hwc/OperatingMode` and `mc/TempDesiredLow`, poll
   registrations, group; interlock in the comfort control. Update `_POLLS` in
   `tests/ha/test_heating_ebusd_registers.py`. Depends on 2.
5. [TODO] `packages/victron.yaml`: grid source, read request, `binary_sensor.victron_grid_outage`,
   helpers, evcc mode (with `default_entity_id`, VIC-12). Depends on 1, 3.
6. [TODO] `packages/victron.yaml`: the reconcile automation and messages. Depends on 4, 5.
7. [TODO] Tests in `tests/ha/test_victron.py` and `test_heating_comfort.py`:
   - thresholds: 14 vs 15 min, SOC 50 vs 49.9, SOC falling after the 15 min, 4 vs 5 min back;
   - capture and exact restore of every item; item already `off`; value changed by hand;
   - outage returning before and during restore; SOC recovering while shed;
   - restart while shed; GX, ebusd or evcc unavailable; disarm while shed; lost write;
   - comfort control armed: no write while latched, resumes afterwards.
   Then the full `.github/scripts/ci-local.sh`.

### Phase 3: rollout
8. [TODO] Deploy (owner). PR lists the post-deploy steps:
   - Mosquitto bridge lines, then restart Mosquitto (device VWS-41):
     - `topic ebusd/hwc/OperatingMode in 0`, `topic ebusd/hwc/OperatingMode/get out 0`,
       `topic ebusd/hwc/OperatingMode/set out 0`
     - `topic ebusd/mc/TempDesiredLow in 0`, `topic ebusd/mc/TempDesiredLow/get out 0`,
       `topic ebusd/mc/TempDesiredLow/set out 0`
     - check that `topic ebusd/mc/OperatingMode/set out 0` exists;
   - prove each new `/set` line by writing the current value;
   - set the four parameters, arm the switch last.
9. [TODO] Live check: threshold temporarily above the SOC, delays at 1 min, mains breaker off;
   compare all values before and after. Put the parameters back.
10. [TODO] Close: done per `doc/KNOWLEDGE.md#K-6`.

## Knowledge homes to update

- `doc/victron/design.md` new outage section; `doc/victron/notes.md` entity map and grid signal.
- `doc/heating/design.md` HPB-1 (gate); `doc/heating/notes.md`: writer statements, the
  `TempDesiredLow` rule (D1), entity map.
- `doc/devices/vaillant-vws-83-2/`: hot-water lever and register, H1–H3 results (T rows).

## Status

- Planned, waiting for the owner's approval and D1–D4. Nothing implemented.
- [TODO] 1–3 facts
- [TODO] 4–7 implementation and tests
- [TODO] 8–9 rollout
- [TODO] 10 Close
