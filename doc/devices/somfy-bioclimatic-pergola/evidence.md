# Somfy io bioclimatic pergola: tests on this unit

Each row is cited by a fact in this folder. Numbers are never reused, rows never deleted
(`.claude/rules/devices.md`).

| # | Date | Method | What was seen | Grade |
|---|---|---|---|---|
| T1 | 2026-12-01 | Overkiz device diagnostics (raw TaHoma states) downloaded by the owner during the installer's frost lock | originator `unknown`, timer 7680, level `comfortLevel1`, command lock levels `[]`, `SlatsOrientationState` 26 while HA showed tilt 74; firmware `5145655A11`, controllable `io:SimpleBioclimaticPergolaIOComponent` | OBSERVED |
| T2 | 2026-12 | owner watching the HA lock sensors over rain, user and frost locks | timer > 0 whenever the originator shows a source; during the frost lock the timer stays at 7680 without counting down while the originator stays `unknown` | OBSERVED |
| T3 | 2026-12-01 | HA entity states and core log read via ha-mcp (read-only) | originators `unknown` on both drives since 2026-11-30 17:20, timers 7680 since 2026-12-01 02:40; both covers reported a new tilt at 03:20, no HA move command in the log | OBSERVED |
| T4 | 2026-11-29 | gateway local API `GET …/setup/devices`, saved by the owner (09:53) | both drives: originator `unknown`, timer 870, level `comfortLevel1`, command lock levels `[]`; slats 26 (rechts) / 24 (links); both firmware `5145655A11` | OBSERVED |
| T5 | 2026-12-01 | Overkiz diagnostics download (local API, HA 2026.11.3), 18:40 | both drives: originator `unknown`, timer 7680, level `comfortLevel1`, command lock levels `[]`; slats 26 / 24 | OBSERVED |
| T6 | 2026-11 | owner watching the HA lock timer sensors on days with no lock | timer `0` on both drives | OBSERVED |
| T7 | 2026-12 | owner watching the HA lock sensors over every lock seen on this unit (rain, user, frost); values refresh only after a forced report (stop command) | every lock: the timer jumps to `7680` and holds while the cause lasts; when the cause ends it drops to 900 and counts down; the lock lifts at 0 | OBSERVED |
| T8 | 2026-12 | owner moving the slats from the Somfy TaHoma app while the frost lock held (timer 7680) | the slats moved | OBSERVED |
| T9 | 2026-12 | owner, from operating the drives (physical stops; the automation was built on it) | slats turn one way only, flat → vertical → 122°; nothing past 122° | CONFIRMED |
| T10 | 2026-12 | owner listening to the drives while they move | barely moves for small steps near flat; slight overshoot above vertical | OBSERVED |
| T11 | 2026-12 | owner, slat dimensions and tilt scale of the installed roof | slats 22 × 3 cm, pivot axes 20 cm apart (overlap); tilt 0 = flat, 100 = 122° | OBSERVED |
| T12 | 2026-12 | owner watching HA over rain events (lock sensors refreshed by the watchdog stop) | wired rain sensor (Somfy RTS, one-way) closes the slats to tilt 0; the forced report shows the rain lock but the old position, which updates only when the timer drops to the 900 s countdown | OBSERVED |
| T13 | 2026-12 | owner, rain sensor hardware and its reaction compared with the weather station's gauge | heated capacitive sensor plate, reacts on the first drop; the station's volume-based gauge registers only after a minimum amount of rain, so the drive's rain lock comes first | OBSERVED |
| T14 | 2026-12 | owner, rain sensor wiring | the rain sensor is wired directly to the motor, no RTS or other radio link; contradicts T12's "Somfy RTS"; its close and lock are seen only after a command (stop included) forces a report | OBSERVED |
| T15 | 2026-12 | owner watching the roof on a dry night below 0 °C (installer frost threshold 4 °C) | the slats opened to the frost position | OBSERVED |
| T16 | 2026-12 | owner watching the roof in rain and snow at 0 to −2 °C (below the 4 °C threshold) | the slats closed; contradicts the installer's "frost outranks rain" | OBSERVED |
| T17 | 2026-12-13 | HA traces of the originator changes + lock timer states (ha-mcp, read-only), station 5-min statistics; owner watching | 3 rain locks at station 1.1–3.6 °C: originator `rain`, both drives, each lifted by itself; 2 with no gauge rain. After one lifted the slats stayed closed all night (1.6–3.7 °C), no frost move; timer 0 at 1.5–2 °C | OBSERVED |
| T18 | 2026-12-03 | gateway local API device list (`setup/devices`), saved by the owner, during a rain lock; pergola drives only, PIN and io node ids masked: `references/setup-devices-2026-12-03.json` | both drives: originator `rain`, timer 240, level `comfortLevel1`, command lock levels `[]`; slats 108 (rechts) / 25 (links); Memorized1Orientation 50; procedures and readable data as in SBP-29 | OBSERVED |
| T19 | 2026-12 | owner watching the reported slat position against the roof over many locks | during a lock, the 900 s countdown included, the report often keeps the position from before the lock, sometimes out of range (e.g. 108); it matches the roof only after the lock has ended and a later command forced a report; contradicts T12 ("updates at the countdown") | OBSERVED |
| T20 | 2026-12-13 | Overkiz diagnostics download (local API, HA 2026.12.2), about 11:25, rain lock in its countdown | both drives: `rain`, timer 840, `comfortLevel1`, command lock levels `[]`; slats 31 / 30 = the pre-lock position (HA tilt 69 / 70 from 10:22) while the roof had closed at 11:18; gateway firmware `2026.5.3-7`; procedures and readable data unchanged from T18 | OBSERVED |
