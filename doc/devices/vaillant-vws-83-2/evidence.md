# Vaillant geoTHERM exclusiv VWS 83/2: tests on this unit

Each row is cited by a fact in this folder. Rows are split by topic; a T number is unique
across all `evidence*.md` files, a new row takes the highest number + 1 and goes into the part
of its topic. Numbers are never reused, rows never deleted (`.claude/rules/devices.md`). "Owner" = the owner ran or read it; "HA history" = the recorded
ebusd values (5 min statistics unless stated); W = the whole-degree flow setpoint.

Parts (grep `| T<n> |` across `evidence*.md` to find one row):

| File | Read when |
|---|---|
| `evidence-curve.md` | checking a fact about the flow setpoint, the heating curve, `TempDesired` or the outdoor value |
| `evidence-runs.md` | checking a fact about compressor runs, the integral, hot water, power or counters |
| `evidence-bus.md` | checking a decode, an ebusd or MQTT behaviour, or what the VR 90 sends |
| `evidence-archive.md` | a fact needs one of the older, uncited curve or setpoint observations |

Installation and panel facts (this file):

| # | Date | Method | What was seen | Grade |
|---|---|---|---|---|
| T4 | 2026-09 | settings in the same dump | FlowTempMax 35 °C; FloorProtectionLimit 44 °C; ReturnTempMax 46 °C; TimeBetweenTwoCompStartsMin 1200 s, TimeCompOffMin 300 s, TimeCompOnMin 240 s; BackupType `internalheatandwater`, BackupModeHc `no_backup`, BackupIntegral −600; CoolingStartOffsetHc2 2; EfficiencyHysteresisHc2Min 1.0; both DWM delays 6 h | OBSERVED |
| T6 | 2026-09 | owner inspected the VR 90/3 controls | no Party button | OBSERVED |
| T11 | 2026-11 | owner read menu C5 / VR 90/3 (by 2026-11-15) | Raumaufschaltung `Keine` | OBSERVED |
| T12 | 2026-11-21 | owner panel menu C2 read | "Art" = Brennerkreis (direct circuit, no mixer) while the catalog decodes the value as `mixer` (raw 1) | OBSERVED |
| T37 | 2026-09 | buffer flags in the same dump | `uih/EhpHeatBufferAvailable` off; both storage (buffer) sensors read `cutoff` | OBSERVED |
| T38 | 2026-11-22 | owner statement of the installation | heats the underfloor slab directly, no buffer tank; external flow sensor VF2 fitted; outdoor sensor on the north side without sun; VR 920 dormant (maker discontinued its service) | OBSERVED |
| T40 | 2026-11 | owner observation over past seasons and at the panel | above `OtShutdownLimit` no heating, below it no cooling; the Raumaufschaltung setting is communicated on eBUS | OBSERVED |
| T46 | 2026-11-22 | panel installer menu A2 read by the owner | Wärmepumpentyp 5, Hydraulikplan 6, Elektroplan 3 | CONFIRMED |
| T50 | 2026-11-22 | owner | the VR 90/3 and the unit's own (installer) menus read and write, but write a setting only when someone changes it there, never on their own; the VR 90/3 otherwise sends only its room temperature; settings entered there are whole numbers | OBSERVED |
