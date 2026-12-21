# Ecowitt WS2900 weather station (console + WH65 outdoor array): device reference

Only the unit, independent of HA. Format and evidence tags: `.claude/rules/devices.md`.

## Identity

| Item | Value |
|---|---|
| Prefix | EWS |
| Maker, model | Ecowitt WS2900 console, firmware `V2.02.03` (HA device model string `WS2900_V2.02.03`) [T1]; manual of the WS2900C-PRO kit [WSM] |
| Outdoor array | WH65 (thermo-hygro sensor, tipping-bucket rain gauge, wind, light/UV in one unit) [T1] [WSM p.35] [WSM p.72] |
| Interface | the console pushes to HA's Ecowitt integration (local push); `interface.md` [T1] |
| Installed | outdoors near the pergola; barometer inside the console (indoor data) [WSM p.35] |

## References

| ID | Kind | Document (title, doc no., edition or version, language) | Covers | Where |
|---|---|---|---|---|
| WSM | manual | "Professional Weather Station WS2900C-PRO Operation Manual", no doc no. or edition printed, EN (74 pages, text layer; printed page numbers) | rain rate / event / day definitions p.25; transmit interval 16 s p.25; absolute vs relative pressure p.22; specifications (range, accuracy, resolution) p.35; tipping bucket and false tips from a swaying pole p.72 | https://cdn.shopify.com/s/files/1/0474/0890/6404/files/WH2900C-PRO_user_manual.pdf (PDF, 3.6 MB) |
| ECO | software | Home Assistant Ecowitt integration, core `2026.12.2` (`aioecowitt` 2026.6.0), EN (source) | entities go `unavailable` 11 min after the last push (`UNAVAILABLE_TIMEOUT = 11 * 60`): `ecowitt/entity.py`; which fields become entities: `ecowitt/sensor.py` | https://github.com/home-assistant/core/tree/2026.12.2/homeassistant/components/ecowitt |

## Files

| File | Answers |
|---|---|
| `behaviour.md` | what the rain gauge and the thermo-hygro sensor report and when; accuracy |
| `interface.md` | how HA receives the values (push cadence, timeout), which field is which |
| `evidence.md` | every observation on this unit (T rows) |

## Used by

- `weather`: `doc/weather/notes.md` (wet bulb, gauge tips, melt-out)
- `pergola`: `doc/pergola/notes.md` (rain rate in the rain rule, outdoor temperature for frost)
