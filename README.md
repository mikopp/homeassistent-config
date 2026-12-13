# Home Assistant Configuration

My personal [Home Assistant](https://www.home-assistant.io/) configuration for a house in Linz, Austria.

The setup uses a modular **packages** pattern — each feature lives in its own YAML file under `packages/`, keeping concerns separated and testable. A CI pipeline runs on every push to validate the configuration, lint YAML, and run the tests in-process and against the real HA image in Docker.

---

## Packages

### `packages/pergola.yaml` — Bioclimatic Pergola
Fully automated control of a Somfy-driven bioclimatic pergola roof (two synchronized covers).

- **State machine**: transitions through `frost`, `rain`, `rain_stopped`, `user_override`, and multiple sun-tracking states
- **Sun tracking**: calculates optimal slat angle from solar azimuth/elevation geometry; separate angles for heating vs. cooling season
- **Rain recovery**: timed drain sequence (8° → 15° progressive opening) before resuming normal operation
- **Inputs**: on/off toggle, heating/cooling mode selector, PV conversion factor, geometric parameters (east/west orientation offsets)
- **Template sensors**: effective sun angle, computed slat angle, tilt position, MaxOpenEast/West bounds, lower position limits

### `packages/airflow_cooling.yaml` — Ventilation & Humidity Control
Automation for a ComfoConnect ERV (energy-recovery ventilator) via the [comfoconnect](https://github.com/michaelarnauts/aiocomfoconnect) custom component.

- **Free cooling**: detects when outdoor air is dry and cool enough to bypass heat recovery and flush the house
- **Humidity flushing**: boost mode triggered by high indoor humidity, schedule-gated (workday vs. weekend)
- **Profile selection**: `warm` (moisture retention) → `comfort` → `cool` (bypass fully open), driven by dew-point thresholds
- **Sensors**: derived dew point, filter status, boost countdown

### `packages/heating_cooling_indicator.yaml` — Seasonal Indicator
A simple template sensor that classifies the current season based on a 48-hour mean of outdoor temperature.

- States: `active_heating` → `neutral` → `passive_cooling` → `active_cooling`
- Hysteresis thresholds prevent oscillation at boundaries
- Used by other packages (pergola, airflow) to select appropriate behaviour profiles

### `packages/victron.yaml` — Victron Energy System
MQTT-based monitoring of a Victron solar/battery/grid installation (MPPT charger + AC-coupled PV inverter + MultiPlus 3-phase).

- **Sensors**: battery SOC, voltage and current; per-phase grid power (L1/L2/L3); PV generation; system losses
- **Energy accumulation**: trigger-based kWh integration sensors for solar, grid import/export, and load
- **Utility meters**: monthly billing meters aligned to the Austrian tariff reset date (1st of month)
- **Status**: charger/inverter mode detection, system state

### `packages/heating.yaml` — Vaillant geoTHERM via ebusd

Tracks the heat pump over ebusd and keeps the numbers for tuning it by hand. The only thing HA
writes automatically is the heating mode, and that stays off until the owner arms it.

- **Division of responsibility**: Loxone owns human comfort and publishes one boolean (*is the
  house warm enough?*); the Vaillant owns the machine (weather compensation, frost protection,
  compressor protection; room influence is off); the owner sets `mc/TempDesired` by hand with
  `number.geotherm_heating_temp_desired`
- **Registers**: every ebusd register the package reads (flow, return, outdoor, integral,
  hysteresis, pump, compressor, counters) as a sensor, polled through a registration automation
- **Run statistics and SPF**: starts per day, average and last run length, 24 h duty cycle, energy
  modes with per-mode electricity and yield meters, daily and rolling 30-day SPF (see
  `doc/heating/notes.md`)
- **Interlocks**: season (heating, neutral, cooling), the hot-water return-temperature mask, ebusd
  and Loxone liveness
- **Mode law**: when armed, HA writes `mc/OperatingMode` only, `on` or `off` (the Vaillant's time
  program is unused): `off` when Loxone says warm enough or in cooling season, `on` otherwise;
  nothing on an unknown season, at most one change per 30 min. Below 3 °C outdoor the Vaillant's
  frost protection still heats in `off`
- **Transport**: `ebusd/*` reaches HA through a Mosquitto bridge that is an explicit per-topic
  allowlist — every new register needs its bridge lines added on the broker host after deploy

*Decision and open questions: `doc/heating/design.md` (HPB-3 records why a PV slab boost was
rejected); `doc/devices/vaillant-vws-83-2/interface.md` for the verified ebusd register decodes.*

### `packages/energy.yaml` — Metered Devices for the Energy Dashboard
MQTT sensors for every individually metered appliance, plus the wallbox abstraction layer.

- **Shelly Plus Plug S**: pool pump and rainwater pump — power, energy, voltage, current, relay state
- **Shelly Pro 3EM**: heating circuit — total active power and cumulative consumption
- **Loxone appliances**: washer, tumble dryer, dishwasher — no `expire_after`, because Loxone publishes only on change and would otherwise go unavailable while idle
- **Wallbox**: `sensor.wallbox_power` / `sensor.wallbox_energy` — deliberately source-independent template wrappers

**Wallbox indirection rule.** The Energy Dashboard references `sensor.wallbox_*` and never the
charger's own entities. The wrappers currently read the go-e Charger's MQTT auto-discovery entities
(previously evcc, which republished too slowly to track a live session); swapping the source again is
a one-line change to the wrapper templates — no entity rename, no lost history, no dashboard edit.
The wrappers also normalise units from the source's own `unit_of_measurement` and supply the
`state_class: total_increasing` that go-e's discovery payload omits.

---

## Dashboards

Custom [Lovelace](https://www.home-assistant.io/dashboards/) dashboards in YAML mode, loaded via `configuration.yaml`.

| File | URL | Purpose |
|------|-----|---------|
| `dashboards/Pergola-management.yaml` | `/pergola-management` | Full pergola control panel: cover positions, sun angles, mode selector, state history |
| `dashboards/airflow-dashboard.yaml` | `/airflow-monitoring` | Ventilation monitoring: ERV profile, humidity sensors, dew point, boost controls |
| `dashboards/heating-dashboard.yaml` | `/heating-pv-boost` | Heat pump status, run statistics, energy modes and SPF, comfort control and its settings |

Dashboard element fragments live in `dashboards/elements/` and are included via `!include`.

---

## Blueprints

| Path | Purpose |
|------|---------|
| `blueprints/automation/mine/loxone_inputs.yaml` | Bridges pergola cover and door-lock state to a Loxone Miniserver via REST |
| `blueprints/automation/homeassistant/` | Standard HA-provided blueprints (motion light, zone departure notification) |
| `blueprints/script/homeassistant/` | Standard HA-provided script blueprints (confirmable notification) |

---

## CI / GitHub Actions

### `tests.yaml` — in-process tests (`tests/ha`)
Runs on pull requests and on pushes to `master`. Home Assistant core runs inside pytest (pytest-homeassistant) with this repo's real packages loaded, and a real mosquitto per test for the MQTT inputs.

1. Skips the test steps on a pull request that touches none of the paths in `.github/test-paths` (the job still reports green)
2. Sets up the Python Home Assistant requires (`ci/versions/ha-python.txt`) and installs `requirements_test.txt` (pip cache keyed on that file)
3. Installs the pinned mosquitto (`.github/scripts/install-mosquitto.sh`): the broker of the official Home Assistant Mosquitto app, version pinned in `ci/versions/mosquitto/Dockerfile` (bumped by Dependabot)
4. Installs the custom components of `tests/custom_components.yaml` (`.github/scripts/install_custom_components.py`)
5. Runs `pytest tests/ha`; `tests/ha/test_versions.py` fails when the Home Assistant, Python or mosquitto versions drift apart

### `e2e.yaml` — real Home Assistant in Docker (`tests/e2e`)
Same triggers and change detection, plus a nightly run against the Home Assistant beta image (informational). Boots this repo's real `configuration.yaml` in the pinned image (`ci/versions/ha/Dockerfile`) against the host mosquitto: full boot of every package, `check_config`, totals surviving a real restart, and a log free of errors and deprecations. Logs of a failed run are uploaded as an artifact.

**Run the checks locally:** `.github/scripts/ci-local.sh` (needs `brew install yamllint python@3.15 python@3.14 mosquitto`; builds `.venv` and `.venv-test` itself) runs the YAML checks and the in-process suite; `--e2e` adds the Docker layer. While developing, `--package <name>` or `-- <pytest test id / args>` runs only the matching `tests/ha` tests (`--yaml`: only the YAML checks); the full run without arguments is the pre-push check. Like GitHub CI, it runs `tests/ha` only when the branch changes a path in `.github/test-paths`; a docs/rules/plans-only change runs the YAML and knowledge checks alone (`--all` forces the tests; usage: header of the script).

### `yaml-lint.yml` — YAML style and lint
Runs on every push and on manual dispatch; checks only, it never commits.

1. **check-yaml-style**: runs `.github/scripts/fix_yaml_style.py` and fails when it changed anything (trailing whitespace, CRLF, missing final newline); run the script locally and commit the result
2. **lint-yaml**: `yamllint` with the rules in `.yamllint.yaml`
3. **lint-resolved**: resolves the `!include` directives of `configuration.yaml` and `dashboards/*.yaml` (`.github/scripts/resolve_ha_yaml.py`) and lints the flat output, which catches issues that only appear after expansion

### `knowledge-layout.yml` — knowledge layout
Runs `.github/scripts/check_knowledge_layout.py` (stdlib only; also part of `ci-local.sh`). It checks the agent knowledge described in `doc/KNOWLEDGE.md`, where every file is one of four kinds: *always* (root `CLAUDE.md`, skill descriptions), *rule* (`.claude/rules/**`, including the symlinked package notes; loads when a matching file is touched), *skill* (`.claude/skills/<topic>/SKILL.md`; loads when invoked) or *reference* (design docs, device docs, package reference docs, skill `references/`, plans; read on demand through a read-when pointer).

- **Errors:** plan Status and Close steps and sub-plan `Master:` links; package note symlinks; design-doc IDs and references to them; device-doc format and `(device <ID>)` anchors; size caps per kind (K-1.2); skill and rule frontmatter; reference indexes (every skill, device or package reference file is named by its index; device `access-*`/`registers-*` parts by `interface.md`, and each device part names its index in its opening lines); local or secret values (private IPs, LAN hosts, MACs, serials, tokens, coordinates …) in any tracked text file, printed masked (`.claude/rules/no-sensitive-data.md`).
- **Warnings:** warn-level size caps, history markers in design docs, mentions of background or sources in agent knowledge.

The full list is in the script's docstring.

---

## Secrets

Credentials and local IP addresses are stored in `secrets.yaml` (excluded from the repository via `.gitignore`). The file `fakesecrets.yaml` contains placeholder entries used by CI in place of the real secrets file.

Copy `fakesecrets.yaml` to `secrets.yaml` and fill in your actual values before running Home Assistant locally.

The repository is public: no IP, host name, serial, token or coordinates go into any file, commit message or PR body (`.claude/rules/no-sensitive-data.md`). Enable the local hooks once per clone, so a leak is refused before it is committed: `git config core.hooksPath .githooks` (`pre-commit` scans the staged files, `commit-msg` the message).

---

## Tests

The `tests/` directory contains a `pytest` suite:

| File | Coverage |
|------|----------|
| `ha/test_templates.py` | In-process layer (`tests/ha`, no Docker): renders every state and runtime template extracted from YAML; asserts no rendering errors |
| `ha/test_pergola.py` | In-process: automation scenarios for the pergola state machine (rain detection, frost lock, sun tracking transitions) |
| `ha/test_airflow_cooling.py` | In-process: airflow decision table, bypass estimation and dew-point threshold sensors (one looping test per table); on a frozen clock the real indicators (delays, hysteresis), controller and drying-boost automations on real triggers, drying schedules, climate hvac_action, reload recovery |
| `ha/test_heating_cooling_indicator.py` | In-process: indicator thresholds, order clamp and 1 °C hysteresis |
| `ha/test_energy_wallbox.py` | In-process: wallbox wrapper sensors, unit normalisation (W/kW, Wh/kWh) and availability propagation |
| `ha/test_victron.py` | In-process, real MQTT broker: Victron instant-power formulas (Venus OS payloads, expiry); on real minute ticks the energy accumulators (η, conversion loss, counter-delta baselines, battery residual) and the grid import/export integration; keep-alive publish |
| `ha/test_heating.py` | In-process, real MQTT broker: compressor and cycling formulas, cooling interlock (ebusd and Shelly payloads); on a frozen clock the hot-water return mask, last compressor run, history_stats and daily meter reset |
| `ha/test_energy_pool_pump.py` | In-process, real MQTT broker: pool pump Shelly payloads through the real value_templates |
