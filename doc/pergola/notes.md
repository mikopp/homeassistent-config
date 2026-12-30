---
paths:
  - "packages/pergola.yaml"
  - "tests/ha/test_pergola.py"
  - "dashboards/Pergola-management.yaml"
  - "dashboards/elements/pergola_card.yaml"
  - "doc/pergola/design.md"
  - "doc/pergola/img/**"
---
# Pergola package notes (`packages/pergola.yaml`)

Read before touching `packages/pergola.yaml`, its tests or its dashboard. Scope: tilt control of
the two Somfy bioclimatic covers `cover.dach_links` / `cover.dach_rechts` (state machine, slat
formulas, rain/frost protection). Device: `doc/devices/somfy-bioclimatic-pergola/` (`behaviour.md`
before reasoning about locks or how the drives react; `interface.md` before reading a new Somfy
state). Design (state machine, formulas, deadband, verification table):
`doc/pergola/design.md` (`PG-1` … `PG-8`), on demand: read it only to change the architecture or check an addition against it; for one rule, follow the `→ design.md#ID` at that line.
This note holds what you must not break.

## Invariants
- **Formula sync.** A change to any slat formula or its constants (A_eff, moe, mow, LB, heating
  floor, cooling targets, geometry baselines, SAFETY / LB_BUFFER / DB use) updates, in the same
  change: `packages/pergola.yaml` (source of truth) and its comments, `_Ref` / `_PG48` in the
  tests, the formula sections of `doc/pergola/design.md` (PG-3.2, PG-4.1–4.4, PG-4.8), and the
  constants and functions in `doc/pergola/img/gen_svgs.py`; then regenerate the SVGs
  (`python3 -I doc/pergola/img/gen_svgs.py`), look at each and commit them. Side views: looking
  south, east left (owner convention).
- **Group + card sync.** Every new or removed pergola `input_*`, `sensor` or `binary_sensor` is
  added to or removed from `group.pergola_dach` (bottom of the YAML) AND
  `dashboards/elements/pergola_card.yaml` in the same change. Explicitly in neither (internal):
  `input_number.pergola_last_set_slat_angle`, `input_number.pergola_rain_recovery_step`.
- **No `device_id:` / `device:` on template entities**, and no UI device assignment: both fail
  (the YAML schema has neither key, source 2026.11.1; UI assignment OBSERVED to fail). Grouping
  is only via the group + card.
- **No template wrappers** around `input_*` helpers. Automations and templates use the
  `input_*` entity IDs directly.
- **State writers:** only those listed in `PG-2` (and on `input_select.pergola_automation_state`)
  write the state; a new writer is added to both.
- **Protected states** (frost, device_lock, rain, rain_stopped, user_override) leave only via
  their own exit rule; only the recovery script leaves `rain_stopped` (frost/device_lock/rain
  entry may abort it). Every non-rain lock exit goes through `script.pergola_exit_to_normal`.
  Lock rules read only `sensor.pergola_lock`; while it is unavailable no lock rule may match.
  Priority order: `PG-2.2`.
- **One cover mover.** `script.pergola_set_slat_angle` is the only place that converts slat
  angle → tilt and sends `cover.set_cover_tilt_position` (always both covers). Never inline the
  formula; `sensor.pergola_tilt_position` only mirrors it (`PG-4.6`).
- **Gateway command budget (owner rule).** The package sends at most 10 cover commands (one per
  drive) in any 5-minute window. A change that adds a command path counts the peak again. The
  gateway rejects executions beyond about 10 at once (device SBP-21). Worst tick per state
  (counted from the YAML, 2026-12-01):
  - locked states (frost, device_lock, rain, user_override): 2 watchdog stops (every tick while
    a lock is held) + 2 responder stops (only when the originator changes) + 2 on the exit
    tick = **6**;
  - cooling / heating 4-6; rain_stopped 2-4; no_sun_behind_house / not_enough_sun / sun_down 4-6;
  - every gateway dropout adds 2 responder stops in any state (originator `unavailable` →
    `unknown`). Seen in frost: 2 per tick (24/h), worst hour about 32 (OBSERVED, core log
    2026-11).
- Master switch only stops cover movement, never gate a sensor on it (`PG-6.3`); watchdogs fire
  59 s after the /5 tick and stay suppressed in the moving states, or their stop aborts a tick
  move (`PG-2.4`); the deadband compares tilt units (`PG-5.1`).

## Hardware / integration quirks
- Somfy: lock/timer changes are never pushed, HA sees them only after a forced state report
  (device SBP-25, mechanism `PG-2.4`).
- Somfy: tilt reported while locked is unreliable: never base a decision on it (device SBP-26).
- Somfy: a lock is active when its timer is > 0; originator `unknown` does not mean unlocked
  (frost lock) (device SBP-1).
- HA drops a service call to an `unavailable` cover and only logs "Referenced entities …
  missing" (CONFIRMED, core 2026.11.1 `helpers/service.py`), so no command reaches the gateway
  then; templates must still not read `unavailable` as a value (e.g. "unlocked").
- Weather station prefix is spelled `sensor.wheatherstation_` (sic).
- Past lock values cannot be read from statistics: the lock timers / originators and the state
  `input_select` have no `state_class`, and ha-mcp reads only statistics (CONFIRMED,
  2026-12-13). Originator changes survive only in the two lock responders' traces (last 5 runs,
  with from / to state). The weather-station sensors do have statistics (5-min rows for about 10 days).

## Entity map
Full map: `doc/pergola/design.md#PG-7`. Automation entity IDs (looked up live; neither `id:` nor
alias is a reliable source):

| Automation | Entity ID |
|---|---|
| Inactivity watchdogs | `automation.inactivity_watchdog_dach_links` / `_dach_rechts` |
| Lock responder links | `automation.update_cover_state_when_lock_originator_changes` (old name, fixed at registration) |
| Lock responder rechts | `automation.dach_rechts_update_state_when_lock_originator_changes` |
| Others | `automation.pergola_state_manager`, `_cover_response`, `_not_enough_sun_entry` / `_exit`, `_sync_heating_from_indicator` |

## Decisions in force
- `/5` time pattern instead of triggers on `sun.sun` attributes (they change every minute).
- Other decisions and their why: `PG-1` (season), `PG-2.1` / `PG-5.2` (per-state moves),
  `PG-4.3` (cooling sub-modes), `PG-6.1` (drain).

## Known biases / open issues
- Helper reads use fallback defaults (`| float(122)` …), against `.claude/rules/ha-yaml.md`:
  GitHub issue #142 (helper reads only). The sensor-read fail-safes are deliberate and stay:
  frost entry `float(99)` / exit `float(0)` (`PG-2.2`), sun_down `float(-1)`.
- Field calibration (PV factor, shading sensitivity, wall azimuth, drain angles, rain lock):
  `plans/pergola-field-calibration.md`.

## Tests (`tests/ha/test_pergola.py`)
- How the package is driven (real sun, seeded Somfy/weather, `_Ref`): module docstring.
- The cover response's 500 ms delay never comes due on the frozen clock: `_settle` reaches only
  delays ≤ `_SHORT_DELAY` (0.6 s); never raise it to 1 s (see its comment).
- A seeded `device` lock enters device_lock only after the 30 s debounce: hold ≥ 31 s before
  checking it. Seed lock changes as the drive reports them (timer 7680 → 900 → 0, `_LOCK_ENDS`).

## Related
- `packages/heating_cooling_indicator.yaml`: source of the season.
- `packages/victron.yaml`: PV source sensor.
