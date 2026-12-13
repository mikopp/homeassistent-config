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
| Slats | 22 cm wide, 3 cm thick, 20 cm pivot (axis) spacing, so neighbouring slats overlap when closed; max angle 122° (SBP-27) [T11] |

## References

| ID | Kind | Document (title, doc no., edition or version, language) | Covers | Where |
|---|---|---|---|---|
| OVK | software | Home Assistant Overkiz integration, core `2026.11.1`, EN (source) | which device states become entities: `overkiz/sensor.py`; cover commands: `overkiz/cover.py`; services: `services.yaml`; execution without mode, rejection → failed call: `executor.py`; action queue on: `__init__.py`; unavailable causes: `entity.py` `available`, `coordinator.py` update errors and gateway / device events | https://github.com/home-assistant/core/tree/2026.11.1/homeassistant/components/overkiz |
| PYO | software | pyoverkiz `2.3.2` (library pinned by OVK), EN (source and bundled Overkiz reference data) | lock level names and `ExecutionMode`: `enums/command.py`; originator values and state names: `enums/state.py`; failure types: `enums/general.py`; `addLockLevel` signature: `docs/data/somfy_europe.json`; cloud `/exec/apply/highPriority`: `docs/api/index.html`; error code → exception: `response_handler.py`; retries: `client.py` (`retry_on_*`); merging calls into one execution (0.1 s, 20 actions): `action_queue.py` | https://github.com/iMicknl/python-overkiz-api/tree/v2.3.2 |
| KLF | manual | Velux KLF 200 API technical specification, ver. 3.18, EN (io-homecontrol gateway API; Somfy publishes no io spec) | priority levels PL0-PL7 and their meaning: Table 165; lock time encoding (raw·30+30 s, 255 = unlimited): Table 170; "Disable priority (Lock for other)" | https://github.com/Julius2342/pyvlx/blob/master/spec/technical%20specification%20for%20klf%20200%20api-ver3-18.pdf (PDF, text layer) |
| KLFAPI | software | klf-200-api (TypeScript library), `GW_COMMAND.ts` | lock time decode, 255 = Infinity | https://github.com/MiSchroe/klf-200-api/blob/master/src/KLF200-API/GW_COMMAND.ts |
| SDM | software | Somfy TaHoma Developer Mode (local API) `openapi.yaml` and `README.md`, commit `3eae7a5` (2026-04), EN | local endpoints: `/setup/devices`, `/exec/apply` (no high-priority mode); README "Rate limits": none, overload delays control | https://github.com/Somfy-Developer/Somfy-TaHoma-Developer-Mode/blob/master/docs/openapi.yaml |
| SOM | manual | Somfy "Control unit pergola tilt io" instructions, EN (sibling product) | A/M switch on Manual deactivates the rain sensor | https://service.somfy.com/downloads/no_v5/controlunitpergolatiltio_uk_01.pdf (PDF) |
| SOMF | manual | Somfy "Control Unit Pergola Tilt io" instructions, 2017-2018, FR/DE/EN/… (sibling product) | EN p.25: LED states, "Snow: the rain and temperature information is combined"; p.30: rain closes fully, ice / snow → set position | https://service.somfy.com/downloads/fr_v5/v1-notice_control_unit_pergola_tilt_io-.pdf (PDF, > 10 MB) |
| STB | vendor | STOBAG "Parametervorgaben Louver Control", Art.-Nr. 266219, 2024-10, DE/FR/IT/EN/NL (Somfy Pergola io Louver Control; sibling product) | priority frost > snow > wind; separate frost and snow (temp. + rain sensor) positions, 90° each; trigger 5 °C; rain position 0° | https://document-store.stobag.com/STOBAG_ANL-STE_266219_Parametervorgaben-Louver-Control.pdf (PDF) |
| LVC | manual | Somfy "Pergola io Louver Control" instructions, multilingual, EN pp. 9–10 (sibling product; whether it is this unit's control box is unknown) | frost / rain / snow functions: sensors used, on/off, positions 0–100 % closed, threshold 0–8 °C (default 5 °C), set with Set&Go io | https://manualslib.mx/manual/896950/Somfy-Pergola-Io-Louver-Control.html?page=9 |
| REN | vendor | Renson "FAQs io control outdoor", 2024 update, EN (pergola maker using Somfy io drives; other product) | frost/snow position cannot be overruled by remote | https://dam.renson.net/m/49d9dbaed2166acd/original/FAQs-io-control-outdoor-2024-update-EN.pdf (PDF) |
| IOWN | forum | Velocet/iown-homecontrol (reverse-engineered io-homecontrol and decompiled Overkiz gateway Lua, firmware version unknown) | gateway lock refresh (startup, on command, hourly while locked); gateway scenarios at PL7; 1W vs 2W authentication (sequence number only in 1W): `docs/linklayer.md` "Authentication"; `save_my_position` writes `current_position`: `docs/parameter/IoHomecontrold/Utils/io-somfy-devices-settings-utils.lua`; Pergola Box io setup flow (frost / snow position, threshold): `docs/parameter/IoHomecontrold/profiles/5145655A05.xml` | https://github.com/Velocet/iown-homecontrol |
| F109 | forum | Somfy-TaHoma-Developer-Mode issue #109, comment 37 | rain lock snapshot: `rain` / 420 / `comfortLevel1` | https://github.com/Somfy-Developer/Somfy-TaHoma-Developer-Mode/issues/109 |
| F259 | forum | AdyRock/com.somfy.tahoma issue #259 | user lock snapshot: `user` / 7680 / `comfortLevel1` | https://github.com/AdyRock/com.somfy.tahoma/issues/259 |
| F315 | forum | iMicknl/ha-tahoma issue #315 | frost hardware lock: `unknown` / 30 / `userLevel1` | https://github.com/iMicknl/ha-tahoma/issues/315 |
| F319 | forum | iMicknl/ha-tahoma issue #319 | wind lock snapshot: `wind` / 870 / `comfortLevel1` | https://github.com/iMicknl/ha-tahoma/issues/319 |
| F504 | forum | dubocr/homebridge-tahoma issue #504 | wind lock log: `userLevel1` at 5370 s → `comfortLevel1` at 630 s | https://github.com/dubocr/homebridge-tahoma/issues/504 |
| F564 | forum | iMicknl/ha-tahoma issue #564, comments 8 and 13 | user lock `user` / 7650 / `comfortLevel1`; originator omitted when unlocked | https://github.com/iMicknl/ha-tahoma/issues/564 |
| FQF | forum | forum.somfy.fr question 3392537 (2024-08) and HA community "Overkiz API and Somfy API" page 82, post 1637 (2021-10) | "Execution queue is full on gateway … (soft limit: 10)"; 11th parallel command fails, passes after about 30 s | https://forum.somfy.fr/questions/3392537-overkiz-execution-queue-is-full-gateway-xxx-yyy-zzz-soft-limit-10/answers/8804042, https://community.home-assistant.io/t/overkiz-api-and-somfy-api/61448?page=82 |
| F217 | forum | Somfy-TaHoma-Developer-Mode issue #217 (TaHoma Switch, firmware 2025.6.4-4 → 2026.1.3-4) | io devices stuck `available: false`; new io keys as a temporary fix | https://github.com/Somfy-Developer/Somfy-TaHoma-Developer-Mode/issues/217 |
| F142094 | forum | home-assistant/core issue #142094 | A/M Manual blocks HA executions (`PRIORITY_LOCK__USER`), high-priority passes | https://github.com/home-assistant/core/issues/142094 |
| INST | vendor | installer's / technician's oral statements to the owner, 2026-12, DE | frost protection behaviour and its 4 °C threshold, what the frost lock blocks (`locks.md` SBP-3); the wired rain sensor (SBP-24) | none (oral) |

## Files

| File | Answers |
|---|---|
| `behaviour.md` | states summary, what steers the drives; indexes `locks.md` |
| `locks.md` | priority locks: reading them, level / timer encoding, setting / clearing / overriding, frost protection |
| `interface.md` | how the unit is reached (TaHoma local API, Overkiz); lock and slat states; what HA does not expose |
| `evidence.md` | every observation on this unit (T rows) |

## Used by

- `pergola`: `doc/pergola/notes.md` (state machine reads the lock sensors, drives the slats)
