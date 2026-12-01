# Somfy io bioclimatic pergola: tests on this unit

Each row is cited by a fact in this folder. Numbers are never reused, rows never deleted
(`.claude/rules/devices.md`).

| # | Date | Method | What was seen | Grade |
|---|---|---|---|---|
| T1 | 2026-12-01 | Overkiz device diagnostics (raw TaHoma states) downloaded by the owner during the installer's frost lock | originator `unknown`, timer 7680, level `comfortLevel1`, command lock levels `[]`, `SlatsOrientationState` 26 while HA showed tilt 74; firmware `5145655A11`, controllable `io:SimpleBioclimaticPergolaIOComponent` | OBSERVED |
| T2 | 2026-12 | owner watching the HA lock sensors over rain, user and frost locks | timer > 0 whenever the originator shows a source; during the frost lock the timer stays at 7680 without counting down while the originator stays `unknown` | OBSERVED |
| T3 | 2026-12-01 | HA entity states and core log read via ha-mcp (read-only) | originators `unknown` on both drives since 2026-11-30 17:20, timers 7680 since 2026-12-01 02:40; both covers reported a new tilt at 03:20, no HA move command in the log | OBSERVED |
| T4 | 2026-11-29 | gateway local API `GET …/setup/devices`, saved by the owner (09:53) | both drives: originator `unknown`, timer 870, level `comfortLevel1`, command lock levels `[]`; slats 26 (rechts, io node `10044991`) / 24 (links, io node `7064385`); both firmware `5145655A11` | OBSERVED |
| T5 | 2026-12-01 | Overkiz diagnostics download (local API, HA 2026.11.3), 18:40 | both drives: originator `unknown`, timer 7680, level `comfortLevel1`, command lock levels `[]`; slats 26 / 24 | OBSERVED |
