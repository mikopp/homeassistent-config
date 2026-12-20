Master: plans/pergola-frost-power-off.md

# Snow sensor: rain plate + rain gauge + wet-bulb temperature

## Overview
The master plan needs to know whether snow may lie on the closed slats (snow hold, D10). No
sensor here sees snow. Build a derived precipitation-type sensor from what exists:
- **Drive rain plate** (pergola rain lock): heated capacitive plate, reacts on the first drop
  and, being heated, also on snow that melts on it (melting: HYPOTHESIS). Seen through
  `sensor.pergola_lock` = `rain` (timer 7680 while it is wet, then the 900 s countdown; device
  SBP-13, SBP-24, T13). Only refreshed by a forced report (SBP-25), so up to 5 min late, and
  **gone while the roof is unpowered** (master power gate).
- **Station rain gauge** (volume / drip, `sensor.wheatherstation_rain_rate`,
  `sensor.wheatherstation_hourly_rain`): unheated, needs a minimum amount, reads 0 in snow and
  counts snow only once it melts (pergola-device-lock History H2, T13).
- **Station air temperature and humidity**, plus `sensor.wheatherstation_absolute_pressure`:
  give the **wet-bulb temperature** Tw, the usual best single predictor of rain vs snow
  (HYPOTHESIS until step 2 cites sources).

The owner supplied a third-party analysis (Google AI Mode answer, pasted 2026-12-20; "read but
don't trust"). Graded UNVERIFIED, no sources given. Its claims and our reading:

| Claim (AI answer) | Our reading | Check |
|---|---|---|
| Plate on + gauge 0 for 10–15 min = snow (snow sits frozen in the unheated funnel) | Holds only while the funnel is ≤ 0 °C; at air +1–2 °C wet snow melts in it and registers late. Light drizzle also gives plate on + gauge 0 (T13), so it only corroborates | step 2, step 3 |
| Plate on + gauge > 0 = cold rain | Also wet snow / sleet melting in the funnel; needs Tw | step 2 |
| Plate off + gauge > 0 after a storm = snow melting out of the funnel; ignore the gauge when the plate is off | Plausible; our "plate off" = lock gone or in its 900 s countdown, seen ≤ 5 min late (SBP-13, SBP-25). Use as a post-hoc attribute only | step 3 |
| Stull (2011) wet bulb, "accurate within ~0.3 °C" | Stull's paper gives the error range about −1 … +0.65 K (0.3 is closer to a mean); validity RH 5–99 %, T −20 … 50 °C. Check the number in the paper | step 2 |
| Tw ≤ 0.5 °C snow, 0.5–1.5 °C mix, > 1.5 °C rain | Plausible order of magnitude, no source; make them helpers, take values from the literature | step 2 |
| Plate on, Tw ≤ 0.5 °C, gauge > 0 = freezing rain | Wrong: freezing rain needs a warm layer aloft and supercooled drops; the ground sensors cannot see that. Classify as `mixed` (fail-safe for the snow hold) | — |
| Snow can fall at air +3–4 °C in dry air (Tw well below T) | Physically sound (evaporative cooling); the reason to use Tw, not T | step 2 |
| Plate false-triggers on fog / freezing fog / melting frost; require RH < 98 % or plate on ≥ 3 min | An RH < 98 % gate would also suppress real snow (often near saturation at 0 °C): not used. The drive's lock already debounces; a false "snow" only means "don't move" (safe side) | step 3 |
| Tipping gauge needs about 0.2 mm per tip | Ours is a drip / volume gauge; its minimum is unknown | step 1 |

## Design approach
### Outputs
- `sensor.precipitation_type` (enum, name D-S2): `none` / `rain` / `mixed` / `snow`;
  `unavailable` when temperature or humidity is unavailable. Attributes: `wet_bulb`, which
  inputs saw precipitation (plate / gauge), and why the class was chosen.
- `sensor.wet_bulb_temperature` (°C, `state_class: measurement`, so it has statistics for later
  calibration).
- The master's latch `input_boolean.pergola_snow_suspected` is set when, during a rain lock, the
  sensor is `snow` or `mixed` (fail-safe: mixed counts, D-S5).

### Wet bulb (choose in step 2, D-S3)
- Option A, Stull (2011) closed form from T and RH, no pressure. Stated validity RH 5–99 %,
  T −20…50 °C, error about −1…+0.65 K, worst at low RH / low T (to verify in step 2).
- Option B, psychrometric: solve `e_s(Tw) − γ·p·(T − Tw) = RH/100 · e_s(T)` for Tw (Magnus for
  `e_s`, over ice below 0 °C, psychrometer constant γ, station pressure) by a fixed-count
  bisection in Jinja (`namespace` loop). Exact up to the Magnus fit; uses the pressure we have.
- Recommendation: B, with A as a test oracle (both must agree within ~0.5 K in the test grid).
- Sensitivity: near 0 °C and saturation, 5 % RH error moves Tw by roughly 0.5 K (to compute in
  step 2); the station's RH accuracy near 100 % decides how much margin the thresholds need.

### Classification (HYPOTHESIS; thresholds from step 2, helpers so the owner can tune them)
- precipitation = plate wet (lock `rain`, timer held 7680) OR gauge rate > 0.
- No precipitation → `none`.
- Tw ≤ `snow_below` (candidate 0.5 °C) → `snow`; Tw ≥ `rain_above` (candidate 1.5–2 °C) →
  `rain`; between → `mixed`.
- Gauge corroboration:
  - plate wet, gauge 0 for ≥ X min, Tw < `rain_above` → snow more likely (an unheated gauge does
    not count snow); but light drizzle also misses the gauge (T13), so this only tips `mixed`
    toward `snow`, never decides alone;
  - gauge > 0 with Tw ≤ `snow_below` → `mixed` (wet snow / sleet melting in the funnel; not
    "freezing rain", see the claim table).
  - The corroboration window (candidate 10–15 min, AI answer) is a helper.
- Plate missing (roof unpowered, lock `unavailable`): gauge + Tw only; snow then cannot be seen
  until it melts, so the sensor reports `none` with a "degraded" attribute. Acceptable: the snow
  hold matters only while powered (master).
- Post-hoc snow: gauge counts after the plate went dry while temperature rises → melted snow.
  Not used for control; an attribute / record for calibration only.

### Where it lives (D-S1)
- A precipitation-type sensor is not pergola-specific. Recommendation: new package
  `packages/weather.yaml` with note + symlink rule (`doc/KNOWLEDGE.md#K-6`); the pergola package
  only reads its output. Alternative: inside `packages/pergola.yaml` (no new package, but the
  plate input already comes from there).
- Weather-station facts (gauge type, heated plate vs gauge) that end up as device facts go
  through the `device-knowledge` skill (weather station: no device doc yet).

### Calibration aid (D-S4)
- Optional `input_select` / buttons on the card for the owner to log what they see ("snow",
  "rain", "sleet") so later rows compare the sensor with reality. Without it, calibration needs
  the owner's notes per event.

## Owner decisions
- D-S1 package: new `weather` package (recommend) or inside pergola.
- D-S2 entity names.
- D-S3 wet-bulb method: B psychrometric (recommend) or A Stull.
- D-S4 observation logger on the card: yes / no.
- D-S5 `mixed` counts as snow for the snow hold (recommend yes, fail-safe).

## Steps
### Phase 1: facts
1. [TODO] Look up live (ha-mcp, read-only): the outdoor humidity entity (only
   `sensor.wheatherstation_humidity_5` appears in the repo; which channel is outdoors?), units
   and update rate of temperature, humidity, pressure (absolute vs relative), rain rate; the
   station's model, sensor accuracies and the gauge's minimum registering amount (owner). Never derive IDs (`.claude/rules/ha-yaml.md`).
2. [TODO] Research, sources graded and version-pinned where they are software: wet-bulb formulas
   (Stull 2011, psychrometric equation with pressure, Magnus over water / ice) and their errors
   near 0 °C; rain/snow partitioning by wet bulb and humidity (e.g. Jennings et al. 2018, Ding et
   al. 2014, Sims & Liu 2015: to read, none verified yet); behaviour of heated plate sensors in
   snow; unheated tipping / drip gauges in snow. Check every row of the claim table above.
   Output: thresholds with sources, D-S3 recommendation confirmed or changed.
3. [TODO] Backtest on history (ha-mcp statistics, read-only; 5-min rows ~10 days, so only recent
   events): recompute Tw for the rain locks of 2026-12-12/13 (T17) and any newer cold event, and
   compare with the owner's observations. Lock values have no statistics: event times come from
   the lock responders' traces (note quirk).

### Phase 2: implement (after D-S1…D-S5 and Phase 1)
4. [TODO] Helpers `snow_below` / `rain_above` (and corroboration minutes) with recommended values
   in comments; `sensor.wet_bulb_temperature` (availability guard on T / RH / p);
   `sensor.precipitation_type`; group + card; package note (+ symlink rule) if D-S1 = new package.
5. [TODO] Tests (`ha-test-harness` skill first): Tw against a reference grid (Stull and a
   psychrometric table, T −10…+10 °C, RH 50–100 %); each class boundary; plate-only, gauge-only,
   both; plate `unavailable` (degraded); any input `unavailable` → `unavailable`. Mutation-check;
   targeted run, then the full `.github/scripts/ci-local.sh`.
6. [TODO] Wire into the master: the snow-flag automation reads `sensor.precipitation_type`
   (master step 5). Done in the master's implementation, listed here for order.

### Phase 3: knowledge
7. [TODO] Design / note for the snow sensor (new package's `doc/weather/notes.md` and, if worth it
   per K-4.1, a design section); weather-station facts per `device-knowledge`; confirmed
   thresholds only via `record-learning` after field events agree.
8. [TODO] Close: done per doc/KNOWLEDGE.md#K-6, then tick this sub-plan off in the master.

## Status
2026-12-20: sub-plan created on the owner's D10 answer; nothing implemented. Waiting for
D-S1…D-S5 and approval of Phase 1. Owner's pasted AI analysis added as an unverified source
(claim table in the Overview); step 2 checks each claim. Each step needs explicit approval (root CLAUDE rules 2-5).

## Knowledge homes touched
New `packages/weather.yaml` + `doc/weather/notes.md` + rule symlink (if D-S1), pergola card /
group only if inside pergola, `tests/ha/`, weather-station device facts, `plans/` (master link).
