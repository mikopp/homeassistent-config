---
paths:
  - "packages/weather.yaml"
  - "tests/ha/test_weather.py"
  - "doc/weather/design.md"
---
# Weather package notes (`packages/weather.yaml`)

Read before touching `packages/weather.yaml` or `tests/ha/test_weather.py`. Scope: derived
precipitation type for the pergola's snow hold: wet bulb, rain plate (read from the pergola's
lock), melt-out, the closed-roof rule. Design (evidence table, plate states, tracker phases,
formula, threshold rationale, gaps): `doc/weather/design.md` (`WX-1` … `WX-11`), on demand: read
it to change a rule or the architecture; for one rule follow the `→ design.md#ID` at that line.
Device: `doc/devices/ecowitt-ws2900/` — read `behaviour.md` before changing tip, reset or
rain-rate logic; `interface.md` before adding a station input. Plate facts:
`doc/devices/somfy-bioclimatic-pergola/` (`locks.md` before changing the plate states).
The UI card is in `dashboards/Pergola-management.yaml` ("Snow sensor"; the package has no
dashboard of its own); the threshold helpers stay off the card.

## Invariants
- **Read-only towards the pergola.** Nothing here writes a pergola entity; the pergola reads the
  outputs (→ design.md#WX-1).
- **One decision for the type.** Enum, attributes and code render from the same block variables
  of one trigger-based block; never compute the class a second time elsewhere (→ design.md#WX-2).
- **The evidence table's priority order is total**; a new row keeps it so (→ design.md#WX-3).
- **Thresholds are owner-tunable helpers without fallbacks**: no `| float(x)` on them, no
  `initial:`. After deploy an unset helper sits at its min until the owner sets it (Owner values).
- **Plate wet needs a held timer** (> 900), never the lock value alone (→ design.md#WX-4).
- **Plate unknown clears `not_wet_since`** (the grace starts again) and keeps a held lock held in
  the tracker; at a tip it is no melt-out decision (→ design.md#WX-5).
- **Trigger-based binary sensors read `unknown` until their first trigger**; consumers and tests
  test `== 'on'` / `!= 'on'`, never `== 'off'`.
- **Every station read is availability-guarded**; Tw and the type go `unavailable` with their
  inputs, no own staleness check (device EWS-8).
- **A tip is a numeric rise from a numeric old state** of event or daily rain; a fall is a reset,
  from `unavailable` it is none (device EWS-1, EWS-3). One tip raises both counters in one push:
  melt-out dedupes within 60 s.

## Hardware / integration quirks
- Station prefix is `sensor.wheatherstation_` (sic).
- Outdoor humidity is `sensor.wheatherstation_humidity`; `_humidity_1…5` are indoor rooms
  (device EWS-10). Tw uses absolute, never relative pressure (device EWS-11).
- Humidity comes in whole percent and stays at 98–99 % in rain, never 100 (device EWS-6).
- Rain rate is the last 10 min × 6: one tip stays visible about 10 min (device EWS-2).
- The gauge is blind to snow and drizzle; snow shows up later as melt-out tips (device EWS-4).
- Tw error is dominated by the temperature spec, about ±1 K (device EWS-5, → design.md#WX-6).
- The plate is seen only after a forced report, up to 5 min late, and not at all while the roof
  is unpowered (device SBP-25). The tilt is stale while a lock holds (device SBP-26).
- `sensor.pergola_lock` reads `device` when the originators reset while a timer is held > 900,
  so a rain lock whose originator drops to `unknown` turns the plate ambiguous
  (→ doc/pergola/design.md#PG-2.4).
- The station pushes about every 3 min (device EWS-7); the tracker samples Tw only on its own
  triggers (minute tick, plate, tilt, command), so a sub-minute dip is not kept as lowest Tw
  (design property, → design.md#WX-9).

## Entity map

| Entity | Role |
|---|---|
| `input_number.weather_snow_below_wet_bulb` / `_rain_above_wet_bulb` | phase thresholds (°C) |
| `input_number.weather_melt_out_grace` (min) / `_melt_out_hold` (h) | melt-out timing; the hold also times snow-after-lock |
| `input_select.weather_observed_precipitation` | owner's log (calibration only), reset 3 h after its last change |
| `sensor.weather_wet_bulb_temperature` | Tw (°C, statistics) |
| `sensor.weather_rain_plate` | enum `wet` / `ambiguous` / `dry`; `unknown` (user or unknown lock), `unavailable` (a lock input) |
| `sensor.weather_rain_plate_code` | 0 dry, 1 wet, 2 ambiguous, 3 dry ≤ 1 h after a confirmed plate lock |
| `sensor.weather_plate_lock` | tracker: phase `idle` / `held` / `ended` / `plate` / `not_plate` / `no_evidence`; attributes `not_wet_since`, `lock_start`, `lock_end`, `lowest_wet_bulb`, `originators`, `snow_minutes`, `last_set_angle` |
| `binary_sensor.weather_snow_melt_out` | melt-out; attributes `tips`, `last_tip`, `not_wet_since`, `last_lock_end` |
| `binary_sensor.weather_snow_after_lock` | plate lock with Tw ≤ rain_above; the lock's attributes incl. `snow_minutes` |
| `sensor.weather_precipitation_type` | enum `none` / `rain` / `mixed` / `snow`; attributes `wet_bulb`, `phase`, `plate`, `gauge_rate`, `hourly_rain`, `degraded`, `reason` |
| `sensor.weather_precipitation_code`, `sensor.weather_observed_precipitation_code` | numeric mirrors on one scale (→ design.md#WX-8) |
| automation id `weather_observed_precipitation_reset` (entity id: look it up live) | logger reset |

Inputs: `sensor.wheatherstation_outdoor_temperature` (device EWS-9), `_humidity` (EWS-10),
`_absolute_pressure` (EWS-11), `_rain_rate` (EWS-12), `_event_rain` / `_daily_rain` (EWS-13),
`_hourly_rain` (EWS-14, attribute only); pergola: `sensor.pergola_lock`,
`sensor.dach_{links,rechts}_priority_lock_timer` / `_originator`, `cover.dach_{links,rechts}`
(`current_tilt_position`), `input_number.pergola_last_set_slat_angle`. New ids come from
`default_entity_id`; confirm them live after deploy (`.claude/rules/ha-yaml.md`).

## Owner values (recommended, all UNPROVEN until field events)
- `snow_below` 0.5 °C, `rain_above` 1.4 °C, `melt_out_grace` 30 min, `melt_out_hold` 2 h
  restarted per dry-plate tip (owner decision; why: → design.md#WX-7). If false snow holds stay
  frequent, lower `rain_above` to 1.2 first. The same values are the test baseline
  (`tests/baseline.py`).
- Verdict window of the closed-roof rule: 30 min after the lock end (in the YAML).

## Decisions in force
- Wet bulb over air temperature; psychrometric solve, Stull only as a test oracle
  (→ design.md#WX-9).
- Mixed counts as snow for the consumer; no hysteresis, the consumer latches (→ design.md#WX-7).
- Contract for the consumer (not wired yet, frost power-off plan): melt-out and snow-after-lock
  mean "snow fell earlier"; the closed-roof rule is the backstop for unnamed snow locks
  (→ design.md#WX-5).
- Lock memory lives in the tracker's own attributes, read back across triggers (ha-templates
  skill).

## Known biases / open issues
- Thresholds, melt-out timing, plate behaviour on dry snow: UNPROVEN (→ design.md#WX-10).
- Cold drizzle in the band reads `mixed` and can set a false snow hold (accepted, fail-safe).

## Tests (`tests/ha/test_weather.py`)
- How the package is driven: module docstring. Key facts: every automation is off (the logger
  test turns the reset back on); RH 100 → Tw = T exactly, so the tables set Tw by setting T; the
  plate comes from the REAL `sensor.pergola_lock` driven through seeded lock timers and
  originators; thresholds from the shared baseline.
- Entity ids are looked up by unique_id (`_UIDS`), never derived.
- Expected Tw from `_tw_ref` (independent Python port, ≤ 0.05 K) and Stull (≤ 0.8 K).
- Binary sensors: assert `!= "on"` for "not on" (they start `unknown`).

## Related
- `packages/pergola.yaml` (`doc/pergola/notes.md`): the lock it reads and the snow-hold consumer.
