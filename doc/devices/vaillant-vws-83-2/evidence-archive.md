# Vaillant geoTHERM exclusiv VWS 83/2: archived tests

Covers test rows no fact in this folder cites; indexed by `evidence.md`. Numbers are never
reused, rows never deleted (`.claude/rules/devices.md`).

| # | Date | Method | What was seen | Grade |
|---|---|---|---|---|
| T16 | 2026-11-14 | HA history | W 27 → 26 at ≈ 20:20 while outdoor fell 2.6 → 1.8 °C; the curve change 0.15 → 0.13 is dated to ≈ 20:20 only by this step (no log of the write) | OBSERVED |
| T21 | 2026-11-22 | HA history, `mc/FlowTempDesired` vs `Broadcast/Outsidetemp`, curve 0.14, `TempDesired` 22.5 | 27.5 → 29.5 at 02:11 (−2.38 → −2.62 °C), back 08:20 (−2.62 → −2.38), no hysteresis; flat 27.5 from +1.06 to −2.38 (formula 28.5 → 29.2), 29.5 from −2.62 to −4.25 (formula 29.3 → 29.6) | OBSERVED |
| T23 | 2026-11-20 | HA history of `mc/Status0a` field 4, curve 0.13, `TempDesired` 22 (2026-11-17…20) | setpoint jumps 24 ↔ 26, never 25 | OBSERVED |
| T24 | 2026-11-21 | HA history 2026-11-07…21, night and evening hours: W (`mc/Status0a` field 4) vs Kühne formula, weatherstation outdoor (±1 K) | 0.15 / 22 within −1.4 … +0.1 K; 0.13 / 22 and 0.14 / 22.5 0.8–2.1 K below, 0.13 / 22 ≈ 2 K below at 8 °C (unexplained) | OBSERVED |
| T49 | 2026-11-22 | HA history, 0.14 / `TempDesired` 22.0 | W 27 ↔ 26 at unit outdoor ≈ 1.9 °C (1.81 ↔ 2.06), up 11:10, down 16:30, no hysteresis: a 1 K step | OBSERVED |
