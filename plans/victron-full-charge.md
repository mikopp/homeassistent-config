# Victron: periodic full charge of the battery

## Overview
In winter the battery can go weeks without a full charge. The BMS counts current, so its SoC
drifts, and the cells are not balanced. Goal: when the battery has had no real full charge for
some days, Home Assistant charges it from the grid during the night at about 2 kW (DC, into the battery) until it is
full, then returns ESS to normal. In summer the sun fills the battery and the automation stays idle.

BatteryLife is not used (owner: it collides with evcc).

### What prompted it (2026-12-22, owner screenshots)
| Time | ESS | Battery | Shown SoC |
|---|---|---|---|
| 21:53 | without BatteryLife, min SoC 40 % | 49.5 V, 0 A, did not discharge | 55 % |
| 22:51 | "Keep batteries charged" | 52.7 V at +100 A | 58 % |
| 23:00 | back to without BatteryLife | 52.0 V at -11.7 A, discharging | 63 % |

- The battery was nearly empty and the shown SoC wrong (VRM charts, night of 2026-12-22/23): the charge
  took 18.7 kWh AC (about 16 kWh DC at 87 %; about 280 Ah estimated from the current chart) while
  the shown SoC rose by only 44 points, about 7 kWh. It read 99 % from about 00:20, still at
  nearly 100 A.
- HYPOTHESIS: a low-voltage cut-off held the discharge until the voltage recovered. Alternative, not
  excluded: the mode change cleared a stuck state.
- Drift (VRM, 30 days): the resting SoC rose from 31 % (11-30) to 55 % (12-22), about 1.1 points a day,
  nearly linear, while the voltage stayed below 50 V at rest. About 20-25 points of error were
  already there on 11-29. No full charge in the chart: 11-24 peaked at 86 % and 53.3 V.
- HYPOTHESIS: the BMS does not count the small standby drain but counts the short recharges.
- Battery: custom-built LFP pack, sold as 48 V / 16 kWh with EVE LF280K cells, 280 Ah (owner's order, 2023).
  The Cerbo's name "LG resu battery" is only how the CAN converter identifies itself.
- 16 cells in series: inferred, not read. 53.2 V at 0 A and 94 % is 3.33 V per cell, typical for LFP that
  full; 15 cells would be too high, 17 too low.

| | Per cell | Pack (16 cells) |
|---|---|---|
| Cell maximum (EVE listings) | 3.65 V | 58.4 V |
| BMS charge voltage limit (read) | 3.53 V | 56.5 V |
| Peak of the charge 2026-12-22/23 | 3.41 V | 54.5 V |
| "Full" threshold (D4) | 3.39 V | 54.2 V |
| Nominal | 3.20 V | 51.2 V |
| Lowest in the 30-day chart | 3.01 V | 48.1 V |
| Cell minimum (EVE listings) | 2.50 V | 40.0 V |

- HYPOTHESIS, second cause of the wrong SoC: the BMS counts with about 310 Ah, the cells are rated 280 Ah
  (14.3 kWh). At a real 280 Ah it would show about 37 % at a true 30 %. Not to be changed before the
  capacity is measured.

## Design approach

### Control path
Topics below `W/<portal-id>/settings/0/Settings/CGwacs/`, payload `{"value": x}`, never retained;
read back on the same path under `N/`, on demand with an empty payload to `R/`.

| Setting | Charging | Normal | Note |
|---|---|---|---|
| `MaxChargePower` | `2300` (D3) | `-1` (no limit) | `-1` read live 2026-12-22 |
| `BatteryLife/State` | `9` keep charged | `10` without BatteryLife | 10-12 are all "without BatteryLife" |

- State meanings: dbus-systemcalc-py `delegates/batterylife.py`, read on `master`, not at the
  installed Venus OS version.
- `[ASSUMED]` `MaxChargePower` also limits the grid charge in state 9. Settled by step 4.
- evcc: its Victron template writes only the minimum SoC (`MinimumSocLimit`), so this path does not
  touch the same setting. The minimum SoC is never written here.

### Decisions
- **D1 Due:** last full charge older than `input_number.victron_full_charge_interval` (7
  days, owner 2026-12-23, was 14; about 8 points of drift at the rate above), and the last attempt is at least 3 days old, so a battery that never gets full is not
  charged from the grid every night.
- **D2 Start 22:00** (owner), only if the enable switch is on and the state reads 10, 11 or 12.
  Any other state means BatteryLife or an owner setting is active: do not start, notify.
- **D3 Charge power 2 kW DC, measured at the battery** (owner), not the grid draw. `MaxChargePower`
  is taken as the AC side `[ASSUMED]`, so it is set higher: 2300 W. Basis: 6.05 kW AC gave 5.26 kW DC
  on 2026-12-22 (87 %, one snapshot at high power; the loss at 2 kW may differ). Step 4 tunes the
  value; it is a fixed number, no control loop. 16 kWh / 2 kW = 8 h from empty, plus the slower end
  of the charge. The minimum SoC normally leaves 30 % (owner; the Cerbo read 40 % on 2026-12-22), so
  about 6 h, if the shown SoC is right.
- **D4 "Full" is judged by voltage and current, not SoC:** battery voltage at least 54.2 V and current
  below 6 A (either direction) for 30 min without a break, with the GX alive (VIC-10 signals). Basis:
  the charge of 2026-12-22/23, one charge only. It peaked at 54.5 V, so the first proposal of 55.2 V
  would never have triggered; it stood at 54.4 V with near 0 A from about 03:20 to 06:30. Voltage
  alone is not enough: 54.4 V was also reached around 01:00 at over 80 A.
- **D5 Balancing:** after "full", hold for 60 more minutes, then release.
- **D6 Any full charge counts:** the "full" detection always runs, so a solar full charge also
  stamps the last-full time and postpones the next night charge.
- **D7 Time limit 10:00** (owner; 12 h window): release even if not full, and notify with voltage and SoC.
- **D8 Order:** start = limit first, confirmed by read-back, then state 9, so it never charges at full
  power. Release = state 10 first, then the limit back to -1.
- **D9 Only undo our own changes:** release writes state 10 only if it still reads 9, and -1 only if
  the limit still reads our value (D3). If the limit is not -1 at the start, leave the owner's value alone.
- **D10 Survives a restart:** the running charge is an `input_boolean`, not a long script. On HA start:
  inside the window continue, otherwise release.
- **D11 Every write is confirmed by read-back** (retry, then notify). A failed start releases again;
  a failed release keeps the flag on, repeats every 5 min and notifies once.

- **D12 No interlock with the car** (owner): evcc keeps the total grid draw at or below 10 kW, so it
  reduces the car's power when the battery charges at the same time.

### Alternatives rejected
- BatteryLife: collides with evcc (owner).
- Limiting the DC current (`/Settings/SystemSetup/MaxChargeCurrent`, about 38 A): exact on the DC
  side, but it also limits the solar chargers, so a missed release would throttle the PV by day.
  Fallback if the D3 limit does not hold in step 4.
- Raising the minimum SoC to 100 %: the same setting evcc writes.
- Weekly charge schedule on the Cerbo: works without HA, but charges whether needed or not and
  judges by the drifting SoC. Possible fallback if HA proves unreliable.

### Known risks
- HA offline during a charge: the battery stays in "keep charged" and does not discharge until HA is
  back. It costs grid energy; charging itself stays under Victron and BMS control.
- The GX charge voltage read 59.0 V (`vebus/276/Hub/ChargeVoltage`), 3.69 V per cell at 16 cells;
  the cell maximum is 3.65 V (58.4 V). Regular forced charges make this matter more. Step 2 checks it;
  this plan does not change it. The BMS itself asks for at most 56.5 V (3.53 V per cell at 16 cells), and
  the battery never got above 54.5 V in the charge of 2026-12-22/23.
- If the BMS cuts the charge off early (one cell high), the voltage may never hold for 30 min. The
  time limit then ends the charge and the notification reports it.

### New entities (`packages/victron.yaml`)
| Entity | Purpose |
|---|---|
| `input_boolean.victron_full_charge_enabled` | owner's on/off switch |
| `input_boolean.victron_full_charge_active` | a charge is running (internal) |
| `input_number.victron_full_charge_interval` | days between full charges |
| `input_datetime.victron_last_full_charge` | last real full charge |
| `input_datetime.victron_last_full_charge_attempt` | last start |
| `sensor.victron_ess_state`, `sensor.victron_max_charge_power` | MQTT read-back, with `default_entity_id` (VIC-12) and `expire_after` |
| `binary_sensor.victron_battery_full` | D4, `delay_on` 30 min |
| `sensor.victron_battery_current` | BMS current, input of D4 |

- Both settings can stay unchanged for weeks and the GX publishes on change only, so their sensors
  expire. Before each use, request them through `R/` and wait for the answer.
- No `initial:` on helpers. The package has no dashboard, so none is created; helpers are set in the UI.

### Automations
1. **Start** (22:00): D1, D2, then D8.
2. **Full** (`victron_battery_full` turns on): stamp the last-full time.
3. **Release**: 60 min after full while active, at the time limit, or on HA start outside the window.
4. **Notify**: started, finished (duration, voltage, SoC), not full in time, write not confirmed.

### Design doc
Additive: power and energy accounting (VIC-5, VIC-6) stay unchanged. It is the package's first
control path and first state machine, so Close adds a new design section (next free ID).

## Steps

### Phase 1: facts (no code)
1. [DONE] Manual full charge of 2026-12-22/23 evaluated from the owner's VRM charts (values read off
   the charts, so approximate). Result: D4 and the overview.
2. [TODO] Owner reads, changes nothing.
   - Done 2026-12-23 (Cerbo, battery parameters): charge voltage limit 56.5 V, charge 150 A, discharge
     250 A. Converter display: 291 Ah at 94 %, so about 310 Ah full.
   - Cell type from the owner's order, see the overview.
   - Open: highest / lowest cell voltage near the end of a charge, and the number of cells (Daly app); the charge voltage in force,
     `system/0/Dc/Battery/ChargeVoltage` under `N/`, and whether DVCC has a charge voltage limit set.
     Settles the 16-cell hypothesis, the 59.0 V and why the charge levelled off at 54.4 V.
3. [DONE] Owner decisions 2026-12-22: 14 days (D1; 7 days since 2026-12-23), end 10:00 (D7), no car interlock (D12).
4. [TODO] Manual test by the owner, before any code: publish `MaxChargePower` 2300, then state 9; watch
   for 5 min that the battery (DC) charges at about 2 kW, and note the AC and DC power; then state 10 and `MaxChargePower` -1. Settles the
   `[ASSUMED]` limit in state 9, its AC side and the D3 value, and that writes reach the GX through the HA broker.
   If the limit does not hold: stop and revise D3 / D8.

### Phase 2: implement (after approval; depends on Phase 1)
5. [DONE] Verified at the pinned HA version (source of the installed package):
   - `input_datetime` never set reads today 00:00 (`input_datetime/entity.py`), not `unknown`: on
     first deploy last full and last attempt look recent.
   - `delay_on` is not persisted: after a restart or template reload it starts again; a restored
     `on` stays `on` (`template/binary_sensor.py`, `template/entity.py`).
   - An entity with `availability:` does not cancel a running `delay_on` when it becomes unavailable
     (`template/template_entity.py`), so `victron_battery_full` has none.
   - MQTT sensors write no state for an unchanged value unless `force_update` (`mqtt/entity.py`).
6. [DONE] Tests first (`tests/ha/test_victron.py`, `ha-test-harness` skill): due / not due; start order;
   refused start in states 1-9; limit not -1; full by voltage and not by SoC 100 %; a voltage dip
   restarts the 30 min; release after the hold; time limit; owner changes the mode mid-charge;
   restart inside and outside the window; missing read-back; solar full charge postpones.
7. [DONE] Helpers, MQTT sensors and `victron_battery_full`.
8. [DONE] The automations. Depends on 6 and 7.
9. [DONE] Full `.github/scripts/ci-local.sh`.

### Phase 3: deploy and confirm
10. [TODO] Owner: `git pull`, restart HA, check the interval (7 days), set the last-full time to the manual
    charge, then turn the switch on.
11. [TODO] Confirm on the first real night charge: about 2 kW DC, full detected, back in state 10, limit
    -1, battery discharges afterwards. Until then nothing here counts as a learning.
12. [TODO] Close: done per doc/KNOWLEDGE.md#K-6

## Knowledge homes to update at Close
- `doc/victron/design.md`: new section (control path, state machine, D1-D12 as far as in force).
- `doc/victron/notes.md`: entity map, read-back behaviour, confirmed battery facts.
- Through the `record-learning` skill, only if confirmed: SoC drift and low-voltage hold.

## Out of scope
- Alert "voltage too low for the shown SoC" (would have caught 2026-12-22); a separate small change.
- Changing the charge voltage or the BMS / converter settings.

## Status
Phase 2 (steps 5-9) is implemented in `packages/victron.yaml`, tested in `tests/ha/test_victron.py`.
Not deployed, nothing confirmed on the real system. The owner chose to code
before Phase 1: steps 2 and 4 are open and 2300 W (release script variables) is still `[ASSUMED]`.
2026-12-23: D4 changed to 54.2 V and below 6 A for 30 min, interval to 7 days (owner). The switch is off until the owner turns it on.

As built, beyond the design above:
- The GX settings are read and written by `script.victron_gx_setting`, the release by
  `script.victron_full_charge_release`; the portal id is taken from the package's device.
- The 3-day attempt gap counts calendar days.
- A release also follows when the ESS state leaves 9 during a charge (owner change, aborted start).
- Recover: state 9 with our limit within 5 min of HA start turns the active flag on again (a crash
  can lose it, HA saves helper states only now and then).
- The hold counts from the latest full stamp, so a voltage dip and a new "full" extend it; the
  10:00 limit still ends the charge.

Open doubts (hypotheses, untested on the system):
- The D4 numbers come from one fast charge read off a chart; the end of a 2 kW charge may look different.
- By day, changing solar power or load can push the current past 6 A and restart the 30 min, so a
  solar full charge may be missed. The cost is one unneeded night charge.
- A nearly empty battery may need longer than the window to 10:00 (8 h plus the slower end).
- `+` for the portal id in the two read-back topics assumes one GX on the broker.
- An owner limit of exactly 2300 W at the start counts as ours and is reset at release.
- Not covered: active flag lost by a crash AND the GX silent in the first 5 min after start, or
  lost during a charge that kept an owner's limit; the battery then stays in state 9.
- A vanished BMS service while the GX lives keeps the last voltage and current for up to 24 h.

Before step 10: the interval helper starts at its minimum, the wanted 7 days. A never-set last
attempt reads today's date, so no start in the first 3 days unless it is set back.

Next: steps 2 and 4 (owner), then 10-12.
