# Somfy io bioclimatic pergola (two slat roofs): device reference

Only the unit, independent of HA. Format and evidence tags: `.claude/rules/devices.md`.

## Identity

| Item | Value |
|---|---|
| Prefix | SBP |
| Maker, model | Somfy io-homecontrol pergola slat drive, controllable `io:SimpleBioclimaticPergolaIOComponent`, widget `BioclimaticPergola` [T1] |
| Units | two drives: "Dach rechts" io node `10044991`, "Dach links" io node `7064385`; both report the same lock values [T4] [T5] |
| Firmware / controller | `5145655A11` on both drives [T4] |
| Interface | io-homecontrol via the Somfy TaHoma gateway, local API; `interface.md` [T1] |
| Installed | terrace roof; frost protection configured in the drives by the installer (Nov 2026) [INST] |

## References

| ID | Kind | Document (title, doc no., edition or version, language) | Covers | Where |
|---|---|---|---|---|
| OVK | software | Home Assistant Overkiz integration, core `2026.11.1`, EN (source) | which device states become entities: `overkiz/sensor.py`; cover commands: `overkiz/cover.py`; services: `services.yaml`; execution without mode: `executor.py` | https://github.com/home-assistant/core/tree/2026.11.1/homeassistant/components/overkiz |
| PYO | software | pyoverkiz `2.3.2` (library pinned by OVK), EN (source and bundled Overkiz reference data) | lock level names and `ExecutionMode`: `enums/command.py`; originator values and state names: `enums/state.py`; failure types: `enums/general.py`; `addLockLevel` signature: `docs/data/somfy_europe.json`; cloud `/exec/apply/highPriority`: `docs/api/index.html` | https://github.com/iMicknl/python-overkiz-api/tree/v2.3.2 |
| KLF | manual | Velux KLF 200 API technical specification, ver. 3.18, EN (io-homecontrol gateway API; Somfy publishes no io spec) | priority levels PL0-PL7 and their meaning: Table 165; lock time encoding (raw·30+30 s, 255 = unlimited): Table 170; "Disable priority (Lock for other)" | https://github.com/Julius2342/pyvlx/blob/master/spec/technical%20specification%20for%20klf%20200%20api-ver3-18.pdf (PDF, text layer) |
| KLFAPI | software | klf-200-api (TypeScript library), `GW_COMMAND.ts` | lock time decode, 255 = Infinity | https://github.com/MiSchroe/klf-200-api/blob/master/src/KLF200-API/GW_COMMAND.ts |
| SDM | software | Somfy TaHoma Developer Mode (local API) `openapi.yaml`, EN | local endpoints: `/setup/devices`, `/exec/apply` (no high-priority mode) | https://github.com/Somfy-Developer/Somfy-TaHoma-Developer-Mode/blob/master/docs/openapi.yaml |
| SOM | manual | Somfy "Control unit pergola tilt io" instructions, EN (sibling product) | A/M switch on Manual deactivates the rain sensor | https://service.somfy.com/downloads/no_v5/controlunitpergolatiltio_uk_01.pdf (PDF) |
| REN | vendor | Renson "FAQs io control outdoor", 2024 update, EN (pergola maker using Somfy io drives; other product) | frost/snow position cannot be overruled by remote | https://dam.renson.net/m/49d9dbaed2166acd/original/FAQs-io-control-outdoor-2024-update-EN.pdf (PDF) |
| IOWN | forum | Velocet/iown-homecontrol (reverse-engineered io-homecontrol and decompiled Overkiz gateway Lua, firmware version unknown) | gateway lock refresh (startup, on command, hourly while locked); gateway scenarios at PL7 | https://github.com/Velocet/iown-homecontrol |
| F109 | forum | Somfy-TaHoma-Developer-Mode issue #109, comment 37 | rain lock snapshot: `rain` / 420 / `comfortLevel1` | https://github.com/Somfy-Developer/Somfy-TaHoma-Developer-Mode/issues/109 |
| F259 | forum | AdyRock/com.somfy.tahoma issue #259 | user lock snapshot: `user` / 7680 / `comfortLevel1` | https://github.com/AdyRock/com.somfy.tahoma/issues/259 |
| F315 | forum | iMicknl/ha-tahoma issue #315 | frost hardware lock: `unknown` / 30 / `userLevel1` | https://github.com/iMicknl/ha-tahoma/issues/315 |
| F319 | forum | iMicknl/ha-tahoma issue #319 | wind lock snapshot: `wind` / 870 / `comfortLevel1` | https://github.com/iMicknl/ha-tahoma/issues/319 |
| F504 | forum | dubocr/homebridge-tahoma issue #504 | wind lock log: `userLevel1` at 5370 s → `comfortLevel1` at 630 s | https://github.com/dubocr/homebridge-tahoma/issues/504 |
| F564 | forum | iMicknl/ha-tahoma issue #564, comments 8 and 13 | user lock `user` / 7650 / `comfortLevel1`; originator omitted when unlocked | https://github.com/iMicknl/ha-tahoma/issues/564 |
| F142094 | forum | home-assistant/core issue #142094 | A/M Manual blocks HA executions (`PRIORITY_LOCK__USER`), high-priority passes | https://github.com/home-assistant/core/issues/142094 |
| INST | vendor | installer's oral statement to the owner, 2026-12, DE | frost protection behaviour (`behaviour.md` SBP-3) | none (oral) |

## Files

| File | Answers |
|---|---|
| `behaviour.md` | states summary, what steers the drives; indexes `locks.md` |
| `locks.md` | priority locks: reading them, level / timer encoding, setting / clearing / overriding, frost protection |
| `interface.md` | how the unit is reached (TaHoma local API, Overkiz); lock and slat states; what HA does not expose |
| `evidence.md` | every observation on this unit (T rows) |

## Used by

- `pergola`: `doc/pergola/notes.md` (state machine reads the lock sensors, drives the slats)
