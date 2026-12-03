---
paths:
  - "tests/ha/test_heating.py"
  - "tests/ha/test_heating_comfort.py"
  - "tests/ha/test_heating_ebusd_registers.py"
  - "tests/ha/test_heating_rolling.py"
  - "tests/e2e/test_restart.py"
---
# heating tests

Package-specific test facts for `packages/heating.yaml`; package facts:
`doc/heating/notes.md`; generic harness knowledge: the `ha-test-harness` skill.

- Files (what each covers: its module docstring): `tests/ha/test_heating.py`
  (formulas, interlock, season gate and control state, run statistics, meters), `_comfort.py` (mode law,
  `doc/heating/design.md#HPB-1` rows 1-4), `_ebusd_registers.py` (every ebusd payload,
  the live `/get` priorities), `_rolling.py` (30-day `sql` on a standalone SQLite),
  `tests/e2e/test_restart.py` (daily meter across a real restart); `warm_enough` in
  `tests/ha/test_energy_loxone.py`, the ebusd registers' missing `expire_after` in
  `tests/ha/test_energy_expire_after.py`.
- Text sensors (`hvac_action` etc.) store an empty render as `''`; the rule is in the `ha-mqtt`
  skill.
- The Shelly Pro 3EM entities get their production ids on a fresh registry; other MQTT ids may
  not (#146).
