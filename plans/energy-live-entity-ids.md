# Energy: verify live entity ids

**Status:** PLAN ONLY. Each step needs explicit approval (root CLAUDE rules 2-5).
Needs an agent with the **ha-mcp** connection, used **read-only**: lookups only, no writes and no
service calls (root `CLAUDE.md` "MCP usage").

## Status
- Knowledge dedup of `packages/energy.yaml` is done. The entity map is in `doc/energy/notes.md`
  under "Entity map".
- Those MQTT sensors have **no `default_entity_id`**, so their ids cannot be derived
  (`.claude/rules/ha-yaml.md` "Entity IDs"). The dedup session had no ha-mcp, so the live ids
  are still unverified:
  - **Confirmed by use:** `sensor.technikraum_heizung_heizung_power`. It is referenced by
    `packages/heating.yaml` and `dashboards/heating-dashboard.yaml:228`.
  - **Unverified:** `sensor.technikraum_heizung_heizung_energy`. It is the `source:` of
    `heating_electricity_daily` and `heating_electricity_by_mode` (`packages/heating.yaml`,
    `source: sensor.technikraum_heizung_heizung_energy`), and the YAML comment above the first
    says "verify it after deploy".
  - **Unverified:** the pool pump ids `sensor.pool_pump_*` and `binary_sensor.pool_pump_switch`.
    The in-process tests no longer use them: they find the sensors by unique_id (#146).
  - **Unknown:** all rain water pump and Loxone (washer, tumble dryer, dishwasher) ids.
  - **To re-check:** the go-e source ids `sensor.go_echarger_homekopp_power_total` and
    `sensor.go_echarger_homekopp_total_energy_charged`. They can change on a re-pair.
  - The wallbox wrappers `sensor.wallbox_power` and `sensor.wallbox_energy` are template entities
    without a device. Confirm them too.
- **OBSERVED live (2026-11-15, read-only ha-mcp `render_template`, one reading each):**

  | Entity | Exists | Unit | `state_class` | `device_class` |
  |---|---|---|---|---|
  | `sensor.go_echarger_homekopp_power_total` | yes | W | none | power |
  | `sensor.go_echarger_homekopp_total_energy_charged` | yes | Wh | `total_increasing` | energy |
  | `sensor.kitchen_dishwasher_dishwasher_energy` | yes | kWh | `total_increasing` | energy |

  - Both go-e source ids exist under the names the repo uses. Step 2 can start from them.
  - **UNPROVEN:** that `sensor.kitchen_dishwasher_dishwasher_energy` is the entity of unique_id
    `loxone_dishwasher_energy`. Its name fits the area + device + name pattern and its unit fits
    the Loxone energy sensor, but `render_template` does not show the unique_id. Step 2's
    `ha_get_entity(unique_id=...)` settles it.
- **Test seeds are the inverse of production (OBSERVED, repo at #173):** the
  `sensor.go_echarger_homekopp_*` seeds in `tests/baseline.py` give the go-e power source
  `state_class: measurement` and the energy source **no** `state_class`. Live it is the other way
  round (table above). The test stays useful (the wrapper must work without a source
  `state_class`); the open question is whether the baseline seed and its comment should mirror
  production. Work item: step 4.
  - **UNPROVEN:** why it changed (go-e firmware or discovery update). One live reading does not
    show whether the energy source ever lacked `state_class`.
  - **UNPROVEN:** that the go-e source can declare kW / kWh. Live declares W / Wh; no source shows
    kW. The kW / kWh cases in `tests/ha/test_energy_wallbox.py` stay as coverage for a replacement
    source.

- **Steps 1-4 done (2026-12-12).** Steps 1-2 were read-only ha-mcp lookups (results below under
  each step); step 3 updated the Entity map; step 4 aligned the go-e seeds (owner chose option a:
  mirror production). Next: step 5 (owner approval needed).
- **Done after step 4 (owner-approved):** `test_energy_wallbox.py` checked only wrapper states.
  It now also checks each wrapper's `state_class` / `device_class` / unit (`_WRAPPER_ATTRS`, with
  sources seeded without `state_class`). 20x passed; mutation: removing either wrapper's
  `state_class` fails exactly that check.

## Steps
1. [DONE] Pinned `2026.11.1` (`FROM ghcr.io/home-assistant/home-assistant:2026.11.1`); live
   `2026.12.1` (`system_health__get_system_info`, HA OS 18.5). Live is one minor release ahead of
   the pin. This does not matter for the lookups: entity ids and registry data are not
   version-pinned config.
   Original step text: Read the pinned HA version (the `FROM` line of `.github/ha-versions/ha/Dockerfile`) and
   the live version (`ha_get_system_health`). Note any difference.
2. [DONE] **Method change:** the connected ha-mcp has no `ha_get_entity(unique_id=...)`, and
   `config__get_entity_settings` does not return the unique_id. Instead each YAML entity was
   matched by **platform `mqtt` (or `template`) + device name + `original_name`** (the YAML
   `name:`). One `render_template` read state/unit/class, a second read device/area/platform.
   Each YAML name is unique within its device and each pair matched exactly one live entity. No
   `_2` duplicates were found. The match is strong, but it is not a unique_id lookup.

   | unique_id | Live entity_id | State | Unit | `state_class` |
   |---|---|---|---|---|
   | `shelly_pool_pump_power` | `sensor.pool_pool_pump_pool_pump_power` | unavailable | W | measurement |
   | `shelly_pool_pump_energy` | `sensor.pool_pool_pump_pool_pump_energy` | unavailable | kWh | total_increasing |
   | `shelly_pool_pump_voltage` | `sensor.pool_pool_pump_pool_pump_voltage` | unavailable | V | measurement |
   | `shelly_pool_pump_current` | `sensor.pool_pool_pump_pool_pump_current` | unavailable | A | measurement |
   | `shelly_pool_pump_switch` | `binary_sensor.pool_pool_pump_pool_pump_switch` | unavailable | – | – |
   | `shelly_rainwater_pump_power` | `sensor.garden_rain_water_pump_rain_water_pump_power` | unavailable | W | measurement |
   | `shelly_rainwater_pump_energy` | `sensor.garden_rain_water_pump_rain_water_pump_energy` | unavailable | kWh | total_increasing |
   | `shelly_rainwater_pump_voltage` | `sensor.garden_rain_water_pump_rain_water_pump_voltage` | unavailable | V | measurement |
   | `shelly_rainwater_pump_current` | `sensor.garden_rain_water_pump_rain_water_pump_current` | unavailable | A | measurement |
   | `shelly_rainwater_pump_switch` | `binary_sensor.garden_rain_water_pump_rain_water_pump_switch` | unavailable | – | – |
   | `shelly_pro3em_heizung_power` | `sensor.technikraum_heizung_heizung_power` | 80.3 | W | measurement |
   | `shelly_pro3em_heizung_energy` | `sensor.technikraum_heizung_heizung_energy` | 4071.316 | kWh | total_increasing |
   | `loxone_washer_power` | `sensor.technikraum_washer_washer_power` | 0.0 | kW | measurement |
   | `loxone_washer_energy` | `sensor.technikraum_washer_washer_energy` | 291.244 | kWh | total_increasing |
   | `loxone_tumble_dry_power` | `sensor.technikraum_tumble_dryer_tumble_dryer_power` | 0.0 | kW | measurement |
   | `loxone_tumble_dry_energy` | `sensor.technikraum_tumble_dryer_tumble_dryer_energy` | 434.904 | kWh | total_increasing |
   | `loxone_dishwasher_power` | `sensor.kitchen_dishwasher_dishwasher_power` | 0.0 | kW | measurement |
   | `loxone_dishwasher_energy` | `sensor.kitchen_dishwasher_dishwasher_energy` | 626.271 | kWh | total_increasing |
   | `wallbox_power` (template, no device, area Carport) | `sensor.wallbox_power` | 0.0 | W | measurement |
   | `wallbox_energy` (template, no device, area Carport) | `sensor.wallbox_energy` | 4440.982 | kWh | total_increasing |
   | go-e source | `sensor.go_echarger_homekopp_power_total` | 0.0 | W | none |
   | go-e source | `sensor.go_echarger_homekopp_total_energy_charged` | 4440982.0 | Wh | total_increasing |

   Findings:
   - The Heizung energy id `sensor.technikraum_heizung_heizung_energy` is **confirmed**. The repo
     references (heating.yaml, e2e, `test_heating_rolling.py`) are correct.
   - The pool pump ids in the plan's Status (`sensor.pool_pump_*`, `binary_sensor.pool_pump_switch`)
     **do not exist** live (checked via `states[domain][object] is none`). The real ids are
     `sensor.pool_pool_pump_pool_pump_*`. A `git grep` shows **no repo reference** to the old
     form outside this plan, so step 4 has nothing to fix for them.
   - Rain water pump: the live **area is "Outdoor"**, but the id prefix is `garden_` (from
     `suggested_area: "Garden"` at creation). Ids do not follow later area changes.
   - Pool / rain water pump were `unavailable` at read time (seasonal, December). That does not
     affect the ids.
   - The go-e attributes are unchanged from the 2026-11-15 reading. The test-seed inversion
     (step 4) still holds.
   - The dishwasher energy UNPROVEN in Status is settled by the device + name match above.

   Original step text: For each `unique_id` in `packages/energy.yaml`, look up the live entity with
   `ha_get_entity(unique_id="<unique_id>")`. There are 18 MQTT ids (`shelly_pool_pump_*`,
   `shelly_rainwater_pump_*`, `shelly_pro3em_heizung_*`, `loxone_*`) plus `wallbox_power` and
   `wallbox_energy`. Also check that both go-e source entities exist and record their
   `unit_of_measurement` and `state_class`. A first reading is in the Status section; re-read
   them here so the table holds one consistent lookup. Record entity_id, state and unit in a
   table in this plan.
3. [DONE] `doc/energy/notes.md` "Entity map": all 20 ids plus the go-e sources listed with their
   live ids; "unverified" / "not verified" marks dropped; the `ha_get_entity` lookup hint replaced
   by the device + name match method; the pointer to this plan removed. No id was missing.
   Original step text: Update the "Entity map" in `doc/energy/notes.md` with the confirmed ids. Drop the
   "unverified" / "not live-verified" marks only for ids that were looked up. Mark any id that
   is not found as such.
4. [DONE] No live id differs from a repo reference (step 2), so no reference changed. The
   "verify it after deploy" comment above `heating_electricity_daily` in `packages/heating.yaml`
   now points to the Entity map instead (YAML `#` comment only). Go-e seeds, option (a), mirror
   production:
   - `tests/baseline.py`: power seed without `state_class`, energy seed `total_increasing`; the
     comment says the seeds mirror production and points to the Entity map.
   - `tests/ha/test_energy_wallbox.py`: `_power()` without `state_class` (its docstring said "as
     the discovery payload declares it", which was false); `_energy()` stays without
     `state_class`, docstring corrected (see OPEN in Status).
   - Checks: `ci-local.sh --package energy` 13 passed; wallbox test 20x passed; mutation (Wh
     divisor 1000 → 1 in the energy wrapper) failed 8 checks, then restored with `git checkout`.
   Original step text: If any live id differs from a reference in the repo, fix the reference and say so:
   - `packages/heating.yaml`: both `source: sensor.technikraum_heizung_heizung_energy`
     meters and the `statistic_id IN ('sensor.technikraum_heizung_heizung_energy')` query; remove
     the "verify it after deploy" comment once the id is confirmed
   - `tests/baseline.py` (go-e seeds)
   - `tests/ha/conftest.py` (`sensor.go_echarger_` prefix, `:364`)
   - `tests/e2e/conftest.py:163` and `tests/e2e/test_restart.py:47` (Heizung energy id)
   - `tests/ha/test_energy_wallbox.py`
   - `tests/ha/test_energy_pool_pump.py`
   - dashboards

   Independent of any id change, align the go-e seeds with the live attributes from step 2:
   - the `sensor.go_echarger_homekopp_*` seeds in `tests/baseline.py`: decide with the owner whether the seeds mirror production
     (power without `state_class`, energy with `total_increasing`) or stay as the worst case. In
     both cases the comment there must say which one it is.
   - `tests/ha/test_energy_wallbox.py`: if the baseline seed mirrors production, keep the
     `_energy()` helper without `state_class`, so the wrapper still proves it supplies
     `total_increasing` itself. Check that its docstrings still match the seeds.

   A changed reference in YAML or tests is a behaviour change. It needs CI green, not only
   `yaml_semantic_equal.py`.
5. [TODO] Verify:
   - `.github/scripts/ci-local.sh`
   - `git ls-files --eol` shows no CRLF
   - CI is green
   - deploy/migration notes are derived from `git diff origin/master...HEAD`

   Delete this plan in the PR's last commit.
6. [TODO] Close: distil the confirmed ids into `doc/energy/notes.md`, drop any story to background, update pointers, delete this plan (`doc/KNOWLEDGE.md#K-6`)
