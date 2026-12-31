# Heating — room targets and how the room level is judged

Owner room targets, the sensors per room and the owner's rules for judging whether the curve
setting is right; indexed by `doc/heating/notes.md`. Facts are owner statements unless graded.

## Room targets and sensors

| Room | Target (band ± 0.3 K) | Floor, area | HA sensor |
|---|---|---|---|
| Living + dining (open space) | 22–23 °C | ground, ≈ 60 m² | `sensor.wheatherstation_indoor_temperature` (base station); dining: `sensor.geotherm_heating_rc_room_temp` (VR 90) |
| Bathroom (binding room) | 22 °C | upper, ≈ 15 m² | `sensor.wheatherstation_temperature_5` (humidity `_humidity_5`) |
| Office | 22 °C | upper, ≈ 15 m² | `sensor.wheatherstation_temperature_3` |
| Bedroom | 21.5 °C | upper, ≈ 24 m² | `sensor.wheatherstation_temperature_1` |
| Kids' room | 21.5–22 °C | upper, ≈ 14 m² | `sensor.wheatherstation_temperature_2` |
| Whole house | trend only | all | `sensor.comfoconnect_pro_extract_air_temperature` (ComfoAir Q350 extract air) |

## Per room

- **Bathroom:** valve fully open, less floor heating per m² than the rest of the house, so it runs
  lowest: the curve level may not drop below what keeps it in band. A temperature spike with a
  humidity spike is a shower (mornings, weekend late mornings, some evenings): cut those hours by
  humidity, not by the clock.
- **Office:** valve fully open, north-west, no sun. Occupied all day on Mondays and Fridays (adds
  heat): leave those days out.
- **Bedroom, kids' room:** valves throttled a little on purpose; south, sun managed by the house
  automation. Both rise 0.4–0.8 K from ≈ 21:00 (occupancy): judge them on 08–20 h.
- **Living room:** often occupied, electronics; stands for the whole ground floor. Sun
  overheating on sunny days is accepted.
- **Extract air:** the house average and the best single view of how the whole house swings. Its
  offset to the room mean shifts with the split between floors (−0.4…−0.8 K seen, OBSERVED): read
  the trend, not the value, and only 07–20 h (the Q350 night step 21:00–05:45 moves it ≈ 0.2 K).
  The Q350 intake runs through a ground loop: its "outdoor" value is no outdoor reference.
- **House:** an open staircase in the north joins both floors and the basement.

## Judging the level

- **House mean h** = daily means weighted living + dining (mean of both sensors) 60, bedroom 24,
  office 15, bathroom 15, kids' room 14, minus **22.11** (the same weights over the targets).
  Level right: h within ±0.3 K, the extract air trend agreeing, the bathroom in band.
- **Whole house, no single arbiter:** the curve sets the level; a spread with rooms at both band
  edges is the floor-loop split, not the curve.
- **Qualifying days:** daytime radiation mean (sunrise to sunset) ≤ 120 W/m²
  (`sensor.wheatherstation_solar_radiation`). Cold class: daily outdoor mean < 3 °C; mild: > 7 °C.
- **One change at a time**, then ≥ 4 full qualifying days before the next evaluation.
- Owner limits: slightly out of band in one room is fine; living constantly above 23 °C or the
  bathroom below 21 °C is not. Fewest `TempDesired` changes; the curve stays in the unit, not in HA.
