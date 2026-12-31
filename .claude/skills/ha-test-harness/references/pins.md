# Pins and guards (`tests/ha/test_versions.py`)

Part of the `ha-test-harness` skill; grades as there (CONFIRMED unless marked).

- `pytest-homeassistant` (home-assistant/core `packages/pytest-homeassistant`) is versioned like HA and pins it exactly:
  its version must be on the Dockerfile `FROM` tag's release line YYYY.M (owner's decision: the patch may differ), and the `requirements_test.txt` pin line must equal
  the installed version. The integration requirements the package does not install (`holidays`, `cronsim`, `sqlparse`,
  `aiohasupervisor`) are not in `requirements_test.txt`: `.github/scripts/ha_integration_requirements.py` prints HA's
  manifest pins and CI / `ci-local.sh` install them; the guard checks the installed versions against the manifests.
  Both installs run under the installed HA's `package_constraints.txt` (`pip -c`, path from the script's
  `--constraints-path`); never drop it: unpinned transitive deps otherwise float (habluetooth 10.0.1 removed a function
  that pytest-homeassistant's autouse `mock_bluetooth_adapters` patches, so every test errored in setup; HA pins 7.2.1).
  Never install `pytest-homeassistant-custom-component` next to it (overlapping fixtures; the guard fails). The package
  brings no `pytest-timeout`/`pytest-cov`; `requirements_test.txt` pins `pytest-timeout` and `pytest-repeat` itself.
  pytest needs `addopts = -p no:respx` (tests/ha/pytest.ini), else it aborts at start with "httpx was already imported".
- `ha-python.txt` must equal the minor HA requires (not the 3.15 of the YAML tooling; Dependabot must not bump it).
- The first `mosquitto` on PATH must be the version the pinned HA Mosquitto app ships (FAILS, never skips; the
  message names the fix). Bump: Dependabot raises the `FROM` line, you add the `# mosquitto-in-app:` mapping line.
  Install: `.github/scripts/install-mosquitto.sh` (copies the binary out of the app image).
- Bump the package and the Dockerfile together, in one PR (Dependabot: multi-ecosystem group `home-assistant`, see the
  comment in `.github/dependabot.yml`). A bump to a new YYYY.M can break the config: run e2e on it (`check_config`, config
  flows of the e2e bootstrap, log hygiene), not only `tests/ha`.
- Keep Dependabot-bumped files out of `.github/` (except workflows for `github-actions`): OBSERVED, a docker update of
  `.github/ha-versions/ha/Dockerfile` got `400 "The request contains invalid or unauthorized changes"` from Dependabot on
  every run with an update for six weeks, grouped and ungrouped, with no other Dependabot PR open; the same update from
  `ci/versions/ha` opened its PR on the first run. No GitHub doc states the restriction.
