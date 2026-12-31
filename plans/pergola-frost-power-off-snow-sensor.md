Master: plans/pergola-frost-power-off.md

# Snow sensor: rain plate + rain gauge + wet-bulb temperature

## Overview
The master plan needs to know whether snow may lie on the closed slats (snow hold, D10). No
sensor here sees snow. Build a derived precipitation-type sensor from what exists:
- **Drive rain plate** (pergola rain lock): heated capacitive plate, reacts on the first drop,
  drizzle included, and, being heated, also on snow that melts on it (melting: HYPOTHESIS).
  Wet = a drive's lock timer held at 7680 with source `rain`; dry again = the 900 s countdown
  (device SBP-13, SBP-24, T13). Only refreshed by a forced report (SBP-25), so up to 5 min late,
  and **gone while the roof is unpowered** (master power gate).
- **Station rain gauge** (tipping bucket expected, about 0.25 mm per tip): unheated, misses
  drizzle (T13), reads 0 in snow and counts snow only once it melts in the funnel, possibly
  hours later (pergola-device-lock History H2).
- **Station air temperature, humidity and pressure**: give the **wet-bulb temperature** Tw, the
  usual best single predictor of rain vs snow (HYPOTHESIS until step 2 cites sources).

Why Tw and not air temperature: falling snow cools itself by evaporation, so in dry air it can
reach the ground at air +3–4 °C while Tw stays near 0 °C (physics; step 2).

## Station facts (step 1, ha-mcp read-only, 2026-12-21)
- Integration: HA core `ecowitt` (`local_push`, `aioecowitt==2026.6.0` at 2026.12.2), one device
  "Wheatherstation", model `WS2900_V2.02.03` (console + firmware); outdoor array **WH65**
  (`binary_sensor.wheatherstation_wh65_battery`). Pinned HA 2026.12.2 = live 2026.12.2.
- **Availability (CONFIRMED, source 2026.12.2 `components/ecowitt/entity.py`):** each entity goes
  `unavailable` 11 min (`UNAVAILABLE_TIMEOUT = 11 * 60`) after the last push, so a dead station
  is caught by a plain availability guard; no own staleness check.
- Cadence OBSERVED 2026-12-21: a push every ~3 min (2:58–2:59 between `last_reported`), and every
  push refreshes all entities; `last_changed` moves only when a value changes. Enough: the plate
  is up to 5 min late anyway, so a 1 min upload buys nothing.
- Inputs:

| Role | Entity | Unit / resolution seen | Statistics |
|---|---|---|---|
| air temperature | `sensor.wheatherstation_outdoor_temperature` | °C, 0.1 | mean |
| outdoor humidity | `sensor.wheatherstation_humidity` (WH65; `_humidity_1…5` are indoor rooms) | %, integer; flat at 98 for 2 h on 12-20 (cap near saturation: HYPOTHESIS) | mean |
| station pressure | `sensor.wheatherstation_absolute_pressure` (`_relative_pressure` is sea-level reduced, not for Tw) | hPa, 0.1; 962–984 in Dec | mean |
| gauge, now | `sensor.wheatherstation_rain_rate` | mm/h; steps 1.2 / 1.8 / 3.0 / 4.8; back to 0 about 10 min after the last tip (12-20) | mean |
| gauge, tips | `sensor.wheatherstation_event_rain`, `_daily_rain` | mm, +0.2 / +0.3 per tip (12-20: 1.8 mm in 7 tips, ≈ 0.25 mm/tip) | sum (5-min change = tips, for backtests) |
| gauge, last hour | `sensor.wheatherstation_hourly_rain` | mm, rolling 60 min | none; recorder history 14 days (HA history panel, not ha-mcp) |
| sanity only | `sensor.wheatherstation_dewpoint` (station-computed) | °C | mean |


### Live facts for Phase 2 (ha-mcp, 2026-12-21; the implementer has no ha-mcp)
- Attributes as live (copy into test fixtures):
  - `outdoor_temperature`: `°C`, `device_class: temperature`, `state_class: measurement`;
  - `humidity`: `%`, `humidity`, `measurement`, integer;
  - `absolute_pressure`: `hPa`, `pressure`, `measurement`;
  - `rain_rate`: `mm/h`, `precipitation_intensity`, `measurement`, e.g. `0.0`;
  - `event_rain`, `daily_rain`: `mm`, `precipitation`, `total_increasing`, e.g. `2.0`;
  - `hourly_rain`: `mm`, `precipitation`, **no** `state_class`.
- Pergola side (also in `packages/pergola.yaml` and `tests/ha/test_pergola.py`):
  - `sensor.dach_{links,rechts}_priority_lock_timer`: `s`, no `state_class`, integer strings
    (`0`, `7680`) or `unknown`;
  - `_priority_lock_originator`: `unknown` / `rain` / `user`;
  - `cover.dach_{links,rechts}`: `device_class: awning`, `current_tilt_position`,
    `closed_tilt_positions: [0]`;
  - `input_number.pergola_last_set_slat_angle`: 0–150°, step 0.5. The cover reports its own
    corrected tilt (last set 15° read tilt 17), so test the "tilt ≤ 5" rule on
    `current_tilt_position`, not on a converted angle.
- **Tips:**
  - `event_rain` did not reset over 23 h dry (12-20 19:00 1.8 mm → 12-21 18:40 2.0 mm);
  - it had reset between 12-17 (0.3 mm) and 12-20 (the console starts a new event after a dry
    spell, about 24 h, HYPOTHESIS);
  - `daily_rain` resets at local midnight;
  - so a tip = a numeric rise from a numeric old state. A fall is a reset. `unavailable` →
    value is no tip (the 11-min timeout above).
  - One tip shows as `rain_rate` 1.2 for about 10 min.
- Entity ids are free: the only live ids containing `weather` are `weather.home`,
  `weather.forecast_home` and `sensor.weatherstation_outdoor_temperature_48h_forecast_mean`
  (another package). Nothing named `weather_*` in `sensor`, `binary_sensor` or `input_*`.
- Live check of the design, 12-21 evening (fits): rain lock (originator `rain`) 18:10, the first
  tip 18:40 (as on 12-20: plate first, gauge 30 min later), lock `none` 19:17. T 3.8–4.1 °C, RH 97 %,
  p 972 hPa → Tw ≈ 3.7 → `rain`.
- Not ha-mcp (the implementer does these with `gh api` at tag 2026.12.2): `auto_off` restart,
  template re-render on attribute changes. After deploy, look up the new entity ids live
  (`.claude/rules/ha-yaml.md`); the owner or a session with ha-mcp does that.

## Design approach
### What the inputs can tell apart (D-S6 proposal; answers "snow, rain or sleet?")
The plate says *something is falling now* (drizzle too), the gauge says *liquid water reached the
funnel*, Tw says *what phase it most likely has*. "Sleet" here is the European sense (Schneeregen,
rain and snow together) = `mixed`; ice pellets fall in the same Tw band and land there too.

| Plate | Gauge | Tw | Class | Reads as |
|---|---|---|---|---|
| wet | any | ≥ `rain_above` | `rain` | rain or drizzle |
| wet | silent | band | `mixed` | drizzle **or** snow: cannot be told apart now (fail-safe) |
| wet | counting | band | `mixed` | sleet, or rain with wet snow |
| wet | any | ≤ `snow_below` | `snow` | snow (gauge counting = wet snow melting in the funnel) |
| dry | silent | any | `none` | nothing falling |
| not wet (≥ grace) | tips | any | `none` + **melt-out** | "false rain": snow melting out of the funnel |
| ambiguous (`device` held) | silent | any | `none`, phase in attributes | frost lock or snow during frost; resolved at lock end by the closed-roof rule |
| ambiguous (`device` held) | tips (≥ grace since wet) | any | `none` + **melt-out** | as "not wet" above (the 11-27 case) |
| unknown (roof unpowered, gateway out, `user` lock) | counting | ≥ `rain_above` | `rain`, `degraded` | gauge + Tw only; melt-out cannot be told from rain |
| unknown | counting | band | `mixed`, `degraded` | gauge + Tw only; sleet, wet snow, or melt-out |
| unknown | counting | ≤ `snow_below` | `snow`, `degraded` | gauge + Tw only; wet snow melting in the funnel, or melt-out |
| unknown | silent | any | `none`, `degraded` | snow or drizzle invisible (gauge blind to both) |

- **Drizzle vs snow** (owner question): only Tw separates them while it falls. Above
  `rain_above` drizzle is `rain`; in the band it is `mixed`, which counts as snow (D-S5), so cold
  drizzle can set a false snow hold. Afterwards they differ: snow melts out of the funnel later
  (melt-out), drizzle never does.
- The plate is heated, so whatever falls (snow melting on it too) wets it, at any air
  temperature (HYPOTHESIS to check in step 2: dry snow at low T). Hence the melt-out rule needs no
  temperature condition: plate dry + gauge tipping = water not from the sky.
- No gauge-silence rule: 12-20 rain wet the plate 30 min before the first tip.

### Outputs
- `sensor.weather_wet_bulb_temperature` (°C, `device_class: temperature`, `state_class:
  measurement`, so it has statistics for calibration).
- `sensor.weather_precipitation_type` (`device_class: enum`, D-S2): `none` / `rain` / `mixed` /
  `snow`; `unavailable` when Tw or the gauge is unavailable. Attributes: `wet_bulb`, `plate`
  (`wet` / `dry` / `unknown`), `gauge_rate`, `hourly_rain`, `degraded`, `reason`.
- `binary_sensor.weather_snow_melt_out`: on when the gauge tips while the plate has been dry for
  ≥ grace (below); off after `melt_out_hold` without such a tip. Attributes: tips counted, when
  the lock ended.
- `binary_sensor.weather_snow_after_lock` (D-S10): on when a lock turns out to have been the
  plate (closed-roof rule) and Tw was ≤ `rain_above` during it; attributes: lowest Tw, lock
  start / end, originators seen, `snow_minutes` (held-lock minutes with Tw ≤ `rain_above`, for
  the master's snow-minutes count, master D17).
- `sensor.weather_precipitation_code` and `sensor.weather_observed_precipitation_code`
  (`state_class: measurement`, D-S7 settled): one scale, 0 nothing, 1 drizzle (owner only),
  2 rain, 3 mixed / sleet, 4 snow; the observed one is `unknown` while nothing is logged. The enum
  has no statistics and ha-mcp reads only statistics, so these are what a later backtest sees.
- Master latch `input_boolean.pergola_snow_suspected`: set when, during a rain lock, the type is
  `snow` or `mixed` (D-S5), master step 5. **D-S9 (owner yes, 2026-12-21):** also set on
  melt-out while the slats are still closed from a lock (a missed or misjudged snowfall); not
  when the roof was unpowered and parked open. Same for `weather_snow_after_lock` (D-S10).

### Wet bulb (D-S3 owner: psychrometric)
- Solve `e_s(Tw) − γ·p·(T − Tw) = RH/100 · e_s(T)` for Tw by bisection in the state template
  (`namespace` loop, 25 steps on `[T − 30, T]`: 30 K / 2²⁵ ≈ 1e-6 K).
  - `e_s(t) = 6.112 · exp(17.62·t / (243.12 + t))` hPa, Magnus **over water at all
    temperatures** (WMO-No. 8; step 2).
  - `γ = 6.62e-4 K⁻¹` (inside WMO's Assmann range; step 2), `p` = absolute pressure.
  - Trap (seen while drafting in `render_template`): never name a variable `e`; it shadows
    Euler's `e` used by `e ** x`, and Tw comes out wrong without an error.
- Drafted live (render_template, read-only): Tw = T exactly at RH 100; Stull (2011) reads
  0.2–0.6 K **lower** near 0 °C, so it is a coarse oracle only (tolerance 0.8 K).
- Sensitivity (same draft): at 2 °C near saturation, RH 95 → 90 % moves Tw 0.31 K. With RH
  ±5 % (WH65 spec) that is about ±0.3 K; the T spec ±1 °C weighs more (step 2).

### Plate state (read from the pergola, not moved)
- `unknown` (treated as missing, `degraded`): `sensor.pergola_lock` or either
  `sensor.dach_*_priority_lock_timer` `unavailable`, or the lock is `user` (a rain source is
  then hidden behind it).
- `wet`: `sensor.pergola_lock` = `rain` **and** a timer > 900 (held 7680; SBP-13).
  `sensor.pergola_lock` alone is not enough: it stays `rain` through the 900 s countdown, when the
  plate is already dry. Timer `unknown` counts as 0 (as in `sensor.pergola_lock`).
- `ambiguous`: `device` with a timer > 900: a frost lock (dry, T15) and snow during frost
  (possibly reported without `rain`, backtest 11-29) look the same **while the lock holds**. Not
  counted as falling; resolved at the lock's end (next section).
- `dry`: `none`, `rain` in its countdown, or `device` in its countdown.

### Which lock was the plate: the closed-roof rule (owner 2026-12-21)
- Owner: the drive closes the roof (tilt 0) **only** for its rain plate; a frost lock moves the
  slats to 90° or not at all (consistent with SBP-24, T15, T16). So a lock that closed the roof
  was the plate, whatever its originator (`rain`, or `unknown` if it switched to frost).
- Seeing it: the tilt reported during a lock is stale (SBP-24, SBP-26, T19, T20) and the Shelly
  has no power metering, so the closing move is invisible while the lock holds. The position is
  trustworthy once the lock has ended and a command forced a report: the lock responder's stop
  at the originator change, at the latest the next watchdog stop (≤ 5 min).
- Rule, evaluated at that first post-lock report: tilt ≈ 0 (≤ 5) **and** HA had not set it
  (`input_number.pergola_last_set_slat_angle` ≠ 0°: the angle `script.pergola_set_slat_angle`
  last sent, 0° = flat) → the lock
  was a **plate lock**. 90° or the pre-lock angle → frost lock. HA's own close (last set 0) →
  no evidence either way; the `rain` path covers that case.
- Snow from it: a plate lock during which Tw was ever ≤ `rain_above` (the trigger-based sensor
  keeps the lowest Tw since the lock started, an attribute) → **snow suspected after the fact**
  (`binary_sensor.weather_snow_after_lock`, same hold as melt-out). The master's frost park
  waits for the unlock before its snow check (D7), so this arrives in time for it.
- Owner 2026-12-21: on the weekend a move was tried but the slats did not move under the snow
  load; the owner cleared the roof, then moved it to about tilt 70 (time not remembered). So
  snow load does block the slats (the reason for the snow hold).
- Backtest 11-25…29: the lock that ended ~09:52 on 11-29 (originator `unknown`) with the roof
  closed for days would be a plate lock with Tw −2.1…−0.1 → snow, independent of SBP-3.
  Melt-out on 11-27 would have flagged it two days earlier (D-S9).

### Classification (HYPOTHESIS; thresholds from step 2, helpers so the owner can tune them)
- Falling = plate `wet`, or gauge rate > 0 while the plate is not `dry`-for-grace (a gauge that
  counts with the plate dry is melt-out, not rain: "false rain", owner 2026-12-21). None → `none`.
- Phase by Tw as in the table. No hysteresis: the latch only sets, so flapping can only set it
  early (safe side).
- Fog / freezing fog / melting frost can wet the plate; no humidity gate (real snow near 0 °C is
  often near saturation); a false `snow` only means "don't move". Freezing rain needs a warm
  layer aloft and cannot be seen from the ground: no class.

### Melt-out ("false rain", owner 2026-12-21; HYPOTHESIS until a field event)
- Trigger: a tip (`sensor.wheatherstation_event_rain` or `_daily_rain` rises; a midnight reset is
  no tip) while the plate has not been `wet` for ≥ `melt_out_grace` (30 min, step 2: the forced
  report's ≤ 5 min delay and the funnel's last drip after real rain). Not wet = `dry` or
  `ambiguous` (D-S10: on 11-27 the roof was still closed, possibly under a held `device` lock).
  The time since the plate was last `wet` is kept by the trigger-based sensor itself (an
  attribute), so it survives a lock that changes `rain` → `device`. Plate `unknown` at the tip →
  no decision (roof unpowered or gateway dropout: cannot tell rain from melt-out).
- Seen once (backtest 11-27): 3 tips over 2 h in sunshine, ~1 day after the snowfall.
- Effect: type stays `none` (not counted as rain), `binary_sensor.weather_snow_melt_out` on.
  It means snow fell earlier; for the slats see D-S9.
- Hold: off after `melt_out_hold` (2 h, step 2) without a further dry-plate tip.
- Implementation: trigger-based template binary sensor (tip trigger + `auto_off`); whether
  `auto_off` restarts on each new trigger at 2026.12.2 is checked in step 4 (`ha-templates`
  skill, source at the tag).

### Thresholds: what the history says (step 3 data)
Tw from 5-min station statistics; "What fell" from official observations at nearby stations
(METAR / SYNOP and national 10-min station data, 10–25 km away; the type is observed only at the
farthest, 25 km (owner), so inferred for here, and a mix near Tw 0.5–2 varies over that distance; research 2026-12-21, sources kept outside the repo: they locate the house).

| Event (local time) | T / RH / p | Gauge | Tw | What fell | Class at 0.5 / 1.4 |
|---|---|---|---|---|---|
| 12-12 evening, 3 rain locks (T17) | 3.1–3.6 °C / 75–81 % / 983 | 0 | 1.7–1.9 | light rain showers, no gauge > 0.2 mm (medium) | `rain` ✓ |
| 12-13 09:35–09:45 | 1.1 °C / 92–93 % / 980 | 1.8 mm/h | 0.7 | light snow → rain-snow mix → drizzle (high) | `mixed` ✓ |
| 12-13 11:15–12:00 (T20 close 11:18) | 2.5–2.8 °C / 88–91 % / 977 | 0 until 12:00 | 1.9–2.05 | rain-snow mix, later light rain (high) | `rain` ✗ |
| 12-20 18:40 lock, first tip 19:10 | 4.0 °C / 94 % / 964 | 1.8 mm | 3.6 | rain (owner + official) | `rain` ✓ |

- Tw cannot separate 12-12 (rain, 1.7–1.9) from 12-13 late morning (mix, 1.9–2.05): any
  `rain_above` that catches the mix (≥ 2.1) turns the 12-12 rain into a false snow hold.
- What the snow hold guards against is snow **lying** on the slats. At air 2.5–2.8 °C and Tw ≈ 2
  a light mix melts on contact (HYPOTHESIS, physics; no accumulation reported). So 1.4 misses only
  non-accumulating mix → keep the recommendation (D-S8).

### Backtest: snow 2026-11-25…29 (owner: snow lay on the closed roof until the weekend)
Hourly statistics only; the plate side (lock values, traces) is not readable any more.
- Official observations: snow only, 11-26 ~06:30 → 11-27 ~06:00 (moderate 09:50–17:20), no rain
  or mix; 13–21 mm water, 24 cm new snow (nearest manual station), still 13–16 cm on 11-28…12-02.
  Station here: T −1…+0.2 °C, RH 89–97 %, pressure down to 975 hPa, 11-26 overcast; gauge
  silent throughout, and only 0.7 mm melt-out later (the owner had taken the snow out of the
  funnel; the gauge does count snow as it melts, owner 2026-12-21).
- **Tw −1.0…−0.1 °C** during the snowfall (hourly means; −0.95 in the worst max-T / min-RH pairing) → `snow` with any
  `snow_below` ≥ 0. The classification would have worked.
- **Melt-out:** 11-27 14:00–16:16, 0.7 mm in 3 tips, sunny, T +0.2…1.3 °C, RH falling, pressure
  rising fast: no precipitation possible (device-lock History H2's "rain" was melt-out) → D-S9.
- **Plate side:** on 11-29 09:53 a lock was in its countdown with originator `unknown` (T4), so
  the snow lock may never have shown `rain` (SBP-3 (a)/(b), HYPOTHESIS) → D-S10 backstop. The
  gateway dropped out ~23×/day 11-27 → 11-30 (mDNS, fixed 12-01): plate often `unavailable`.

### Where it lives (D-S1, settled: weather package)
- New package `packages/weather.yaml`, note `doc/weather/notes.md` + symlink rule
  (`doc/KNOWLEDGE.md#K-6`). It reads the plate through `sensor.pergola_lock` and the two
  `sensor.dach_*_priority_lock_timer`; the pergola package reads its output. No pergola entity
  moves into it.
- Weather-station facts (above) that are device facts go through the `device-knowledge` skill
  (no device doc yet).

### Calibration aid (D-S4 owner: yes; D-S7: optional, the exception)
- Nothing depends on it: the sensors work with it never touched.
- `input_select.weather_observed_precipitation`: `not logged` / `nothing` / `drizzle` / `rain` /
  `sleet` / `snow`, on the pergola card (`dashboards/Pergola-management.yaml`; the weather
  package has no dashboard and gets none).
- One click per event at most: an automation resets it to `not logged` 3 h after the last change
  (candidate), so the owner never has to set it back.

## Owner decisions
- Settled 2026-12-20: D-S1 new `weather` package; D-S2 `weather_` prefix; D-S3 psychrometric
  (Stull as test oracle); D-S4 observation logger on the pergola card; D-S5 `mixed` counts as
  snow.
- Settled 2026-12-21: D-S7 numeric code mirrors, logger optional (never required for the sensor
  to work); D-S9 melt-out sets the master latch; D-S11
  `sensor.weather_rain_plate_code` (0 dry, 1 wet, 2 ambiguous, 3 plate lock confirmed after the
  fact; `state_class: measurement`) so lock history outlives the recorder's 14 days and the 5
  traces; D-S10 the `device`-lock backstop (ambiguous plate, melt-out under it, closed-roof
  rule at the lock's end; the `rain` path unchanged); 12-20 was rain; 11-25…27 was snow that lay on
  the closed roof until the weekend.
- Settled 2026-12-21 (later): D-S6 the evidence table (incl. melt-out, no gauge-silence rule,
  the unknown-plate rows per Tw band); D-S8 `snow_below` 0.5 °C, `rain_above` 1.4 °C,
  `melt_out_grace` 30 min, `melt_out_hold` 2 h restarted per dry-plate tip.
- Open: none.

## Steps
### Phase 1: facts
1. [DONE] Live lookup (ha-mcp, read-only): entities, units, resolution, cadence, model, the
   Ecowitt availability timeout (source). Result: "Station facts".
2. [DONE] Research (2026-12-21; the report stays out of the repo, owner). Results, graded:
   - WMO-No. 8 Annex 4.B (official, read): Assmann γ = 6.53e-4·(1 + 0.000944·Tw) K⁻¹; 6.62e-4
     is inside the quoted 6.50–6.78e-4 (≤ 0.01 K of Tw): keep. WMO Magnus over water, error
     −0.29…+0.37 % in −20…+20 °C (< 0.02 K). Over water is right (station RH is defined over
     water; the threshold studies used it; ice vs water ≤ 0.2 K).
   - Stull 2011 (peer-reviewed): 1013.25 hPa fit, RH 5–99 %, T −20…50 °C, −1…+0.65 K; at
     950 hPa 0.15–0.5 K colder than the bisection: confirms the oracle tolerance.
   - 50 % snow over land at Tw ≈ 0.5–1.0 °C (Jennings 2018 T₅₀ 0.7 °C at RH 90–100 % ≈ Tw 0.5;
     Sims & Liu 2015 ≈ 1.0, lower under an inversion: Tw 0 °C → 86 % snow normally, 45 % with
     an inversion); mixed phase common at Tw 0…2 °C. Not verified: Jennings' Tw coefficients
     (supplement), Ding 2014 equations (from memory: sleet −0.2…2.3 °C at RH 95 %).
   - WH65 (maker manual, WS2900C-PRO): T ±1 °C, RH 10–99 % ±5 %, rain ±10 %, 16 s; no heater
     named; tip size not stated. RH cap 99 % costs < 0.1 K. **T ±1 °C dominates the Tw error
     (≈ ±1 K)**: a one-off check against a reference thermometer is worth it (owner, optional).
   - Heated plate: Somfy Ondeis datasheet (maker) senses rain and snow, self-regulating heater
     dries the surface (< 4 W); no dry time found; that the pergola has this exact part is not
     confirmed. Drizzle vs snow: not separable by T / RH (both at RH 95–100 %).
   - Recommended (D-S8): **`snow_below` 0.5 °C** (literature 50 % point; 0.6 K above the warmest
     local snow, −0.1); **`rain_above` 1.4 °C** (0.3 K RH margin below the 1.7–1.9 drizzle locks;
     snow chance above it ≈ 10–20 % or less, estimate). If false holds stay frequent, lower
     `rain_above` to 1.2 rather than raising `snow_below`.
   - Melt-out (engineering judgement, no published figures): **`melt_out_grace` 30 min** (at
     0.25 mm/tip drizzle tips only every 50–150 min, so 15 min would call late real-rain tips
     melt-out); **`melt_out_hold` 2 h, restarted by each dry-plate tip** (≥ 3 h if it cannot be).
3. [DONE] Backtest (2026-12-21): table + November section, official observations for all four
   windows. Next event: 5-min statistics (Tw, tips from `event_rain` / `daily_rain`), lock times
   from the responders' traces soon after (last 5 runs), then the D-S11 plate code.

### Phase 2: implement (each step needs approval)
4. [DONE 2026-12-21, uncommitted] `packages/weather.yaml` (comments per `.claude/rules/comments.md`):
   - `input_number`: `weather_snow_below_wet_bulb`, `weather_rain_above_wet_bulb` (°C, −2…4,
     step 0.1), `weather_melt_out_grace` (min), `weather_melt_out_hold` (h); `mode: box`, no
     `initial:`, recommended values from step 2 in the comment. Post-deploy: the owner sets all
     once (an unset input_number sits at its min).
   - `input_select.weather_observed_precipitation` (options above, no `initial:`) + its 3 h
     reset automation.
   - `template:` entities, each with `default_entity_id`:
     - `weather_wet_bulb_temperature`: availability = T, RH, p numeric; state = bisection;
     - `binary_sensor.weather_snow_melt_out` (trigger-based, Melt-out section);
     - `weather_precipitation_type`: availability = Tw sensor and rain rate numeric; plate state
       and class as in Design, reads the melt-out sensor;
     - `weather_precipitation_code`, `weather_observed_precipitation_code` (D-S7),
       `weather_rain_plate_code` (D-S11).
   - Look up each new entity's ID live after deploy (`.claude/rules/ha-yaml.md`); `ha-templates`
     skill for re-render on the pergola timers and for `auto_off`.
   Inputs, fixtures, tip semantics: "Live facts for Phase 2". Dep: D-S6, step 2.
5. [DONE 2026-12-21, uncommitted] Pergola card: the observation `input_select`, the type sensor (with `wet_bulb`) and the
   melt-out sensor in `dashboards/Pergola-management.yaml` (D-S4). Dep: step 4.
6. [DONE 2026-12-21, uncommitted] Tests `tests/ha/test_weather.py` (`ha-test-harness` skill first; check whether
   `.github/test-paths` and the `--package` mapping need the new package):
   - Tw: a Python reference of the same equation (catches a Jinja slip, ≤ 0.05 K) over
     T −10…+10 °C, RH 50–100 %, p 950–1000 hPa; Stull within 0.8 K; RH 100 → Tw = T; Tw falls
     with RH;
   - every row of the evidence table; each class boundary (Tw = `snow_below`, = `rain_above`);
   - plate: `rain` + 7680 → wet; `rain` + ≤ 900 → dry; `device` + 7680 → ambiguous; `device` +
     ≤ 900 → dry; `user` → unknown; one timer `unknown`; unavailable → `degraded`;
   - closed-roof rule: lock ends, first report tilt 0 with last set ≠ 0° → plate lock (also with
     originator `unknown` throughout); tilt 74 or pre-lock → frost; last set 0° → no evidence;
     plate lock with lowest Tw ≤ `rain_above` → `weather_snow_after_lock` on, above → off;
   - melt-out: tip with plate not wet ≥ grace → on, type `none`, also under a held `device`
     lock and after `rain` → `device` (the 11-27 case); tip inside the grace or the
     countdown → off, counted as rain; midnight reset of `daily_rain` → no tip; plate unknown →
     no decision; off after the hold (frozen clock);
   - logger: reset after 3 h; code mirrors; T, RH, p or gauge `unavailable` → `unavailable`.
   - Mutation check; targeted run (`--package weather`), then the full
     `.github/scripts/ci-local.sh`. Dep: step 4.
7. [TODO] Wire into the master: the snow-flag automation reads `sensor.weather_precipitation_type`
   (and the melt-out sensor if D-S9) (master step 5). Done in the master's implementation, listed
   here for order.

### Phase 3: knowledge
8. [DONE 2026-12-21] Note `doc/weather/notes.md` (entity map, plate semantics, melt-out, the `e` trap if
   confirmed by then, thresholds as owner-tunable); `doc/weather/design.md` only if K-4.1 asks;
   weather-station device facts per `device-knowledge`; confirmed thresholds only via
   `record-learning` after field events agree with the owner's log or account.
9. [TODO] Close: done per doc/KNOWLEDGE.md#K-6, then tick this sub-plan off in the master.

## Status
2026-12-20: sub-plan created on the owner's D10 answer. D-S1…D-S5 settled.
2026-12-21: Phase 1 done. Step 1: live facts (ha-mcp read-only, Ecowitt source at 2026.12.2),
wet bulb drafted in `render_template`. Owner review folded in: melt-out ("false rain"), drizzle
vs snow, closed-roof rule for `device` locks; D-S7, D-S9, D-S10, D-S11 settled. Step 2: research
→ D-S8 recommendation 0.5 / 1.4 °C, grace 30 min, hold 2 h. Step 3: November snow (owner +
official: 24 cm) would have been `snow`, melt-out on 11-27 found; December events checked
against official observations (one non-accumulating mix at Tw ≈ 2 classed `rain`). Activity log
for November not readable (no logbook tool, recorder 14 days). Nothing implemented.
D-S6, D-S8 settled; open decisions: none.
Live facts for Phase 2 collected (attributes, tip semantics, free ids, 12-21 rain lock).
Next: approval for Phase 2 step 4. Each step needs explicit approval
(root CLAUDE rules 2-5).
2026-12-21 (later): owner approved Phase 2. Step 4 built: `packages/weather.yaml`, stub note
`doc/weather/notes.md` + rule symlink (K-6 layout check), weather inputs in `tests/baseline.py`.
Extra entities beyond the plan: `sensor.weather_rain_plate` (enum) and the trigger-based tracker
`sensor.weather_plate_lock` (lock phase idle/held/ended/plate/not_plate/no_evidence; lowest Tw,
snow minutes, not-wet-since). Choices: lock ends at the 900 s countdown; verdict window closes on
a new HA angle or 30 min after the end; plate unknown resets the grace; no threshold fallbacks;
enum `options:` not declarable at 2026.12.2. Source at 2026.12.2 (wheel; `gh api` to core was
403): trigger binary_sensor `auto_off` restarts on every rendered trigger, per-entity
`conditions:` skip the render; state-based templates re-render on attribute-only changes.
HYPOTHESIS (one repro, for `record-learning` after step 6 confirms): `this.attributes`
read-back across triggers works at 2026.12.2 (ha-templates skill says UNPROVEN).
Step 5 done: "Snow sensor" entities card (logger, type + `wet_bulb` row, Tw sensor, melt-out,
snow-after-lock) between "Dach Rechts" and "Pergola Automations"; threshold helpers left off (the
card has no tunables area). Its comment points to this plan: repoint to the note in step 8.
Step 6 done: `tests/ha/test_weather.py`, 19 tests (Tw grid 189 points vs Python port ≤ 0.05 K
and Stull ≤ 0.8 K, plate table, 22 evidence rows incl. boundaries, closed-roof rule, melt-out,
logger, unavailable inputs); 26 mutations, all caught but one that cannot change the outcome;
full `ci-local.sh` green except the sandbox-only mosquitto version test. No package bug found.
Was open (owner, D-S10), settled below: `sensor.pergola_lock` keeps `rain` when the originator drops to `unknown`
mid-lock (its `this.state` rule), so the plate stays `wet` and melt-out cannot fire under a held
lock that began as a rain lock (the 11-27 case); the test pins the lock to `device` for it.
Note for step 8: the tracker samples Tw only on its triggers (1-min tick etc.), so a dip shorter
than a minute is not kept as lowest Tw (harmless at a ~3 min station cadence, unconfirmed).
Open point settled (owner 2026-12-21): `sensor.pergola_lock` keeps `rain` / `user` only through
the countdown (timer ≤ 900); originators reset while a timer is held → `device` (unnamed lock,
SBP-1/2). Every known lock course unchanged (existing tests untouched); added lock-course cases
in `test_pergola.py`; the 11-27 weather test now uses the real lock sensor (no pin). Mutation
(drop the held check) fails both. Design PG-2.4 updated.
Step 8 done (owner approved Phase 3): `doc/weather/notes.md` (entity map, invariants, quirks,
owner values UNPROVEN), `doc/weather/design.md` (WX-1…WX-11, K-4 asks: decision table, tracker
state machine, bisection), device doc `doc/devices/ecowitt-ws2900/` (EWS; maker manual settles
the event-counter reset: < 1 mm in 24 h and no rain in the last hour; rain rate = last 10 min × 6).
YAML, dashboard and test comments repointed from this plan to the note / design. `ha-templates`
skill: `this.attributes` read-back, `auto_off` restart, attribute-only re-render, the `e` trap,
all CONFIRMED (source 2026.12.2 + tests / repro). Thresholds, melt-out, plate on dry snow stay
hypotheses (WX-10).
Step 9 held: master step 7 (snow-flag wiring) is not implemented yet. Before deleting this plan,
WX-10's known gaps need a home (the gauge-catch question is settled: owner, device EWS-4) (issue or
follow-up plan).

## Knowledge homes touched
New `packages/weather.yaml` + `doc/weather/notes.md` + rule symlink, `tests/ha/`,
`dashboards/Pergola-management.yaml`, weather-station device facts, `plans/` (master link).
