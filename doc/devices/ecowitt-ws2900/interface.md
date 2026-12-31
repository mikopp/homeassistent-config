# Ecowitt WS2900 weather station: interface

How this unit reaches HA and which field is which; what the fields mean physically is in
`behaviour.md`. No entity ids (the package notes map entity → field). Generic integration
behaviour is cited by the `ECO` References row.

## Access

- **Local push** (console Wi-Fi → HA Ecowitt integration webhook, `aioecowitt`) [T1] [ECO]:
  - **EWS-7** **Cadence on this setup: one push about every 3 min**, and each push refreshes every
    field (HA `last_reported`), new values or not [T1]. The array's 16 s transmit [WSM p.25] does
    not reach HA faster than the push.
  - **EWS-8** **A field goes `unavailable` 11 min after the last push** (integration timeout, not
    the unit) [ECO]. A silent station is therefore visible as unavailability; no own staleness
    check is needed.

## Registers

| ID | Register / path | Decode (type, scale, unit) | Values / range | Access | Evidence |
|---|---|---|---|---|---|
| EWS-9 | outdoor temperature | float, 0.1, °C | −40…60 °C | r | [T1] [WSM p.35] |
| EWS-10 | outdoor humidity (the WH65 channel; the numbered humidity channels are indoor sensors) | integer, % | 10–99 % (EWS-6) | r | [T1] [WSM p.35] |
| EWS-11 | absolute pressure (measured, station altitude); relative pressure is reduced to sea level and is the wrong input for any physics at the station | float, 0.1, hPa | 700–1100 hPa | r | [T1] [WSM p.22] [WSM p.35] |
| EWS-12 | rain rate | float, mm/h | last 10 min × 6 (EWS-2) | r | [T2] [WSM p.25] |
| EWS-13 | event rain, daily rain | float, 0.1, mm, rising counters | reset rules EWS-3 | r | [T2] [T3] [WSM p.25] |
| EWS-14 | hourly rain | float, mm, rolling last 60 min | no HA `state_class` (no statistics) | r | [T1] |

## Unusable on this unit

None found.
