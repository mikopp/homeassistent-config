# Heating — remove the PV slab boost and the `TempDesired` writer, rename the package

## Overview

The PV slab boost is dropped (owner, 2026-12-03). An analysis of 2026 data and the Kremsmünster
climate normals found:
- November to January have no real surplus: the battery never filled in November 2026 and took
  nearly all PV left after the house load.
- October and March/April have about 8–15 days a year with usable surplus. An over-charged slab
  overheats the rooms quickly, and those shoulder months are when it would happen most.
- The EV competes for the same surplus.
- Estimated gain: ≈ 10–20 €/year.

Hot water already runs at midday when there is enough PV (owner).

Owner decisions (2026-12-03):
- Remove the slab boost: config, functionality, dashboard, and the settings, inputs and
  automations only it needs.
- Remove the `TempDesired` writing of the comfort control. Keep the Loxone `warm_enough` mode
  writer (`on`/`off`), still disarmed. The hand setter `number.geotherm_heating_temp_desired`
  stays.
- Keep all heating tracking: tuning, efficiency, operation.
- Rename package, docs and tests in this change.
- Close `plans/ebusd-pv-heating-optimization.md` and update the plans that refer to it. Heating
  curve tuning continues.

## Design approach

- **New name `heating`:**
  - `packages/heating.yaml`
  - `doc/heating/` (notes, design, tests, background)
  - `tests/ha/test_heating*.py`
  - rule symlinks `.claude/rules/packages/heating.md` and `heating_tests.md`
  - Entity ids and `unique_id`s do not change: they do not depend on the package name, so history
    and statistics carry over. Automation ids stay as well.
- **Design IDs keep the `HPB-` prefix** (K-4: IDs are stable, never renumbered). HPB-1 is
  rewritten as the mode-only law: no slab column, no `TempDesired` column, no row 3.
- **Removed (YAML, tests, dashboard):**
  - helpers: `input_boolean.heating_pv_boost_enabled`, `input_number.heating_boost_offset`,
    `heating_pv_surplus_threshold`, `heating_pv_deficit_threshold`,
    `heating_pv_min_battery_soc`, `heating_return_temp_max`, `schedule.heating_pv_window`
  - decision: `sensor.heating_pv_surplus`, `binary_sensor.heating_slab_mode_wanted`,
    `automation.heating_slab_charge_decision_changed`
  - setpoint writer: `sensor.heating_target_temp`, `input_number.heating_comfort_temp`,
    `input_datetime.heating_temp_desired_last_written`, and the setpoint branch and triggers of
    `automation.heating_comfort_control`
  - state: `slab_charging` in `sensor.heating_control_state`
- **Kept:**
  - every ebusd register sensor, its poll and its bridge line: no register is dropped, so there
    is no bridge change
  - the hand setter
  - run statistics, energy modes, meters, SPF, the 30-day `sql`
  - `sensor.heating_circuit_return_temp_valid` and its mask (on the dashboard)
  - season, cooling, ebusd and Loxone liveness
  - `binary_sensor.loxone_heating_heating_loxone_warm_enough`,
    `sensor.heating_wanted_operating_mode` (without the slab row), `automation.heating_comfort_control`
    (mode only), `input_boolean.heating_comfort_control_enabled`,
    `input_datetime.heating_mode_last_written`
  - `sensor.victron_pv_net_power` and `_pv_surplus_power`: owned by `victron.yaml`. Only the
    "used by heating" pointers change.
- **Invariants:** no new write path; the only remaining automatic write is `mc/OperatingMode`,
  disarmed. The `mc/TempDesired/set` bridge line stays for the hand setter.
- **Deploy (owner, after `git pull`):** restart HA. Removed template sensors with a `unique_id`
  stay in the entity registry as orphans: delete them under Settings → Entities. Optionally
  delete the long-term statistics of `sensor.heating_pv_surplus` and `sensor.heating_target_temp`.

## Steps

### Phase 1 — YAML and dashboard

- [DONE] **1.1** `git mv` the package to `packages/heating.yaml`. Remove the entities listed above
  and trim the comments that explain them (YAML comment rules: `.claude/rules/comments.md`).
- [DONE] **1.2** `automation.heating_comfort_control`, mode only:
  - drop the target trigger, the setpoint comparison and publish, and the 5-min guard
  - keep the 30 min hold, the arming switch and the ebusd gate
- [DONE] **1.3** `sensor.heating_wanted_operating_mode`: drop the slab row.
  `sensor.heating_control_state`: drop `slab_charging`.
- [DONE] **1.4** `dashboards/heating-dashboard.yaml`:
  - remove the "Slab Boost", "Surplus and Decision" and "PV Surplus Inputs" cards and the settings
    rows of the removed helpers
  - in "Comfort Control", keep the mode rows and drop the setpoint rows
  - remove the removed entities from history lists and logbooks
- [DONE] **1.5** `victron.yaml` comment and `pergola.yaml` pointer: package path only.
  Depends on: 1.1.

### Phase 2 — tests

- [DONE] **2.1** `git mv` the four test files to `test_heating.py`, `test_heating_comfort.py`,
  `test_heating_ebusd_registers.py` and `test_heating_rolling.py`. Delete the surplus, slab and
  target tests. Rewrite the comfort table test to the new HPB-1 rows.
- [DONE] **2.2** `tests/baseline.py`, `tests/ha/conftest.py`, `tests/e2e/test_restart.py` and the
  energy tests that name the package or file: drop removed entities, repoint paths.
- [DONE] **2.3** Full `.github/scripts/ci-local.sh` (plus `--e2e` if Docker is available). The
  template test must not reference a removed entity anywhere.
  Depends on: 1.x.

### Phase 3 — knowledge

- [DONE] **3.1** `git mv doc/heating_pv_boost doc/heating`, recreate the two rule symlinks, and
  update `paths:` in the note and tests note.
- [DONE] **3.2** Note:
  - drop the boost and setpoint-writer invariants ("Two switches", comfort knob), the entity rows
    and the stale `slab_charge_decision` issue
  - keep the hand-setter line; the quirk lines that justify only the boost (surplus, Raumaufschaltung
    for a boost) become plain unit lines or go
- [DONE] **3.3** Design:
  - HPB-1 becomes the mode-only table
  - add **HPB-3 "Rejected: PV slab boost"** with the reasons above (K-4.1: a decision with
    trade-offs that outlives the plan)
  - Known gaps: drop the `TempDesired`-only line (no writer left; 0.11 in the curve plan stays a
    device question)
- [DONE] **3.4** Repoint every `heating_pv_boost` / plan pointer: README, skills (`ha-energy-metering`,
  `ha-mqtt`, `ha-test-harness` fixtures), device README and `behaviour.md`, energy, victron and
  heating_cooling_indicator notes, victron design. Guarded `background.md` files keep their
  history text.
- [DONE] **3.5** Run the knowledge-layout check, check sizes (K-1.2) and `git ls-files --eol`.
  Depends on: 3.1–3.4.

### Phase 4 — plans

- [DONE] **4.1** Close `plans/ebusd-pv-heating-optimization.md` per K-6:
  - move its story (10-30 → 11-14 law, transport options, observations 1–8, the 2026-12-03
    analysis) to `doc/heating/background.md`
  - move step 15 (b)–(e) (unit questions on `off`, `Hc1Pump`, frost delay, EVU block) to
    `plans/heating-cycling-from-ehp.md` as a new step; drop 15 (a) (boost) and 8 / 8c
    (calibration, SOC helper)
  - step 11's open point "does ebusd echo a written value": keep it in the note's open issues for
    the mode writer
  - delete the plan
- [DONE] **4.2** Update the plans that refer to it or to the old paths:
  - `heating-curve-tuning.md`: Overview and 5.1, setpoint writer removed; 5.2 still possible via
    the mode writer; HPB-1 line; homes `doc/heating/`
  - path pointers only: `heating-baseline-and-phase2-prerequisites.md`,
    `heating-cycling-from-ehp.md`, `heating-spf-correction.md`, `energy-live-entity-ids.md`,
    `mqtt-default-entity-id.md`, `knowledge-dedup-jinja-comments.md` (its 3 `heating_pv_boost.yaml`
    comment items: drop the ones removed here)
- [DONE] **4.3** PR #205 updated with the post-deploy steps (Design approach "Deploy").

## Status

- [DONE] Phase 1 YAML and dashboard
- [DONE] Phase 2 tests (full ci-local --all green; --e2e not run: no Docker here, CI runs it)
- [DONE] Phase 3 knowledge
- [DONE] Phase 4 plans, PR #205
- [TODO] Close

## Knowledge homes

- `doc/heating/notes.md`, `design.md` (HPB-1 rewritten, HPB-3 new), `tests.md`, `background.md`
  (boost story).
- Pointers in skills, device docs, other package notes, README.
- K-4.1 gate: the architecture changes (no boost, mode-only writer), so the design doc is updated
  in Phase 3, not at Close.

## Close

- [TODO] Close: check that nothing names `heating_pv_boost` outside guarded background, then
  delete this plan (`doc/KNOWLEDGE.md#K-6`).
