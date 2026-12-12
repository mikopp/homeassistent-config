# Plan: Dependabot can bump the pinned Home Assistant version

## Status
- [x] Analysis (owner approved the proposal)
- [x] Close stale Dependabot PR #166 (owner approved)
- [x] Step 1 derive integration requirements from the installed HA [DONE]
- [x] Step 2 wire the script into tests.yaml and ci-local.sh [DONE]
- [x] Step 3 dependabot.yml and comments [DONE] (grouped pip entry limited to
  `patterns: [pytest-homeassistant]`; plugin PRs UNVERIFIED)
- [x] Step 4 full local CI [DONE] (ci-local.sh --all: "All local checks passed."; e2e skipped,
  needs Docker)
- [ ] Step 5 verify the first real Dependabot HA PR [TODO]
- [ ] Step 6 Close [TODO]

## Overview
The repo pins HA 2026.11.1 (`.github/ha-versions/ha/Dockerfile`). Live runs 2026.12.1, and the
newest release is 2026.12.2. Dependabot has not proposed an HA bump since 2026.11.1:

- **Dependabot logs (weekly since 2026-11-17).** The pip job reports "Detected existing pull
  request for the dependency group 'home-assistant'" and skips the group. The docker job finds
  `2026.12.1` and tries to open a group PR, but GitHub answers `400 "The request contains invalid
  or unauthorized changes"` (`dependency_file_not_supported`).
- **Why #166 was wrong.** The open group PR #166 bumped only `sqlparse` 0.6.0→0.6.1 and
  `aiohasupervisor` 0.8.1→0.10.0, both to the newest PyPI versions. `test_versions.py` failed it
  correctly: HA 2026.11.1's `sql` integration pins `sqlparse==0.6.0`.
- **Why a real HA bump would also fail.** Dependabot cannot know that the hand-pinned integration
  requirements (`holidays`, `cronsim`, `sqlparse`, `aiohasupervisor`) must equal the pins in HA's
  manifests. Even a correct image + `pytest-homeassistant` bump would fail until someone edits them
  by hand.

HYPOTHESIS (unconfirmed): one multi-ecosystem group can have only one open PR, so the open #166
caused the docker job's 400. Step 5 checks this.

## Design
- **One source of truth.** HA itself decides the integration requirements: `requirements_test.txt`
  pins only `pytest-homeassistant` (HA comes with it) and the pytest plugins. A stdlib script reads
  the installed HA's `components/<integration>/manifest.json` and prints the `pkg==ver` pins, and
  they are installed right after `requirements_test.txt`.
- **Dependabot moves two things.** A bump changes only the image tag and `pytest-homeassistant`,
  which the multi-ecosystem group already handles together.
- **Still guarded.** `tests/ha/test_versions.py` keeps checking image == pytest-homeassistant ==
  installed HA and integration packages == manifest pins.
- **Deliberately manual.**
  - `ha-python.txt`: HA changes its Python minor about once a year; `test_versions.py` fails with
    a clear message when it does.
  - Matching the live instance: Dependabot proposes the newest release; the owner times the merge
    and the host update.
- **Rejected alternative.** A bot that pushes corrected pins onto Dependabot branches. It needs a
  write token with `pull_request_target`, GITHUB_TOKEN pushes do not retrigger CI, and Dependabot
  stops rebasing a PR someone else has changed.

## Step 1 – Integration requirements from the installed HA [DONE]
- New `.github/scripts/ha_integration_requirements.py` (stdlib only, run with the test venv's
  Python, so the installed `homeassistant` is the one that counts).
  - The (integration, package) list lives in one place, and `test_versions.py` imports or reads it
    from there. Today's pairs: workday/holidays, utility_meter/cronsim, sql/sqlparse,
    hassio/aiohasupervisor (aiohasupervisor: mqtt's config flow imports it).
  - Find the components folder without importing integrations (as `test_versions.manifest_pin`
    does). Print one `pkg==ver` per line. Exit non-zero, naming the integration, when a manifest
    no longer pins the package.
- Remove the four integration pins and their comment block from `requirements_test.txt`. Rewrite
  the header so it says where those pins come from now.
- `tests/ha/test_versions.py`: use the shared list and update the module docstring and failure
  messages (they must no longer say "set X in requirements_test.txt").
- Add the script to `.github/test-paths`.
- Comments per `.claude/rules/comments.md`.

## Step 2 – Wire it into the installs [DONE]
Depends on Step 1.
- `.github/workflows/tests.yaml`: after "Install test requirements", add a step that runs the
  script and pip-installs its output (`pip install -r <(python …)` or a temp file). The pip cache
  key stays on `requirements_test.txt`: the derived pins change only when pytest-homeassistant
  does.
- `.github/scripts/ci-local.sh` `setup_tests_ha`: the same, for both the pip and the uv branch.
  Use its own `install_once` stamp keyed on the script's output, so a stale venv reinstalls.
- Check whether e2e (`tests/e2e/requirements.txt`, `e2e.yaml`) installs any of the four packages;
  if it does, apply the same approach.

## Step 3 – dependabot.yml [DONE]
Depends on Step 1.
- Drop the `holidays`/`cronsim` ignores (the packages are no longer in the file).
- Keep `pytest-timeout`/`pytest-repeat` out of the `home-assistant` group, so a plugin bump never
  holds the HA PR. Suggested: a second pip entry for `/` that cannot share a directory with the
  grouped one; if Dependabot does not allow two pip entries for `/`, use `allow:`/`ignore:` so the
  grouped entry covers only `pytest-homeassistant`. Move the plugins to their own requirements
  file only if no config option works. Check the Dependabot docs and state the source in a comment.
- Update the comments: what the group bumps, what follows by itself (integration pins), what stays
  manual (`ha-python.txt`, the mosquitto map line). Drop the "UNVERIFIED" note only after Step 5.

## Step 4 – Full local CI [DONE]
- `.github/scripts/ci-local.sh --all` passes (mandatory full run, not targeted).
- `git ls-files --eol`: no CRLF.
- Do not bump the HA version on this branch: Dependabot's PR after the merge is the real test.

## Step 5 – First real Dependabot HA PR [TODO]
After the merge, trigger a version update (Insights → Dependency graph → Dependabot → Check for
updates) or wait for the weekly run.
- Expected: one PR that touches `.github/ha-versions/ha/Dockerfile` and `requirements_test.txt`
  (`pytest-homeassistant`), with all checks green.
- If the docker job still gets the 400 with no other group PR open, the hypothesis above is wrong:
  record the evidence here, then fall back to separate PRs (docker and pip ungrouped) and let
  `test_versions.py` keep them from merging alone, or find the real cause in the job log.
- If the PR is red because HA changed its Python minor: bump `ha-python.txt` on that PR by hand
  (expected and documented).

## Step 6 – Close [TODO]
- Close: per `doc/KNOWLEDGE.md#K-6`.
- Knowledge homes:
  - `ha-test-harness` skill (pins section): where the integration pins come from now.
  - `.github/dependabot.yml` comments.
  - A CONFIRMED Dependabot group-PR behaviour (Step 5) via `record-learning`.
- Delete this plan.
