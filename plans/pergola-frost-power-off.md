# Pergola: park the roof and cut its power in frost, wake it up on thaw

## Overview
The drives' own frost protection moves the slats to 90° only below its own threshold, and the
snow function (rain + temperature) is off (owner). So rain or snow near 0 °C makes the wired rain
sensor close the slats (device SBP-24, T16), and they stay closed after the lock lifts (T17).
We do not want closed slats in frost (snow load, slats freezing shut).

Goal (owner, 2026-12-20):
- **Frost → park + power off.** When `input_select.pergola_automation_state` goes to `frost`:
  wait until the roof is in no lock, move the slats to the rest position 90° (tilt 74), confirm
  that both drives are unlocked and at 90°, then switch off `switch.terrasse_shellyroof`. An
  unpowered drive cannot act on its rain sensor, so the slats stay at 90°.
- **Thaw → power on + wake-up.** Once the temperature is above the frost threshold plus a
  hysteresis: switch the power on, wait a margin (about 1 min), send a small move (2-3° there and
  back) so the drives come online. That makes them run a full open/close cycle; wait for it to
  end. Only then is the roof functional and the normal frost exit runs.

The pinned HA version is `2026.12.2` (`ci/versions/ha/Dockerfile`); every HA behaviour this plan
relies on is checked at that tag in step 3.

## Design approach (changes `PG-1`, `PG-2.1`, `PG-2.2` rule 1, `PG-2.3`, `PG-2.4`, `PG-6.2`, `PG-7`, `PG-9`; adds a new section)

### State model
- `frost` stays the one protected state in the state machine. The power handling is a **phase
  inside frost**, kept in a new `input_select.pergola_frost_power_phase` (internal helper, shown
  on the card read-only):
  - `powered` — normal; power on, roof functional (the only phase outside frost);
  - `parking` — in frost, waiting for unlock / moving to 90° / verifying;
  - `off` — power cut by this package;
  - `waking` — power back on, margin + nudge + calibration cycle running.
- Why a separate helper and not new states: every protected-state list (state manager guard,
  `not_enough_sun` entry, cover response, watchdogs) stays unchanged, and the state-writer
  invariant (`PG-2`) gets no new writer. Alternative: new states `frost_off` / `frost_waking`
  (touches every state list). Owner decision D1.
- **Frost exit (rule 1 exit) additionally needs phase `powered`.** The wake-up script sets
  `powered` at its end and then re-runs the state manager's evaluation (or calls the frost-exit
  path itself), so the existing exit (unlock check, `exit_to_normal`, drain check) runs unchanged
  after the roof is functional again.

### Scripts (all moves through `script.pergola_set_slat_angle`, "one cover mover" invariant)
- `script.pergola_frost_park` (`mode: single`), started by the state manager on frost entry
  (and on HA start / any tick while `frost` + phase `parking`):
  1. phase → `parking`;
  2. `wait_template`: `sensor.pergola_lock` == `none` (both timers 0; `unavailable` never counts
     as unlocked). Abort (no power-off, phase back to `powered`) if the state leaves `frost`;
  3. `set_slat_angle(90)`; wait for the travel (fixed delay, value from step 2);
  4. force a fresh report (`cover.stop_cover_tilt`, both covers), wait for it;
  5. verify: lock still `none`, both covers available, `current_tilt_position` within ± tolerance
     of tilt 74 on both drives (tolerance D4). Fails → retry from 2, at most N times (D5), then
     stay powered and notify;
  6. `switch.turn_off` `switch.terrasse_shellyroof`, wait until the switch reports `off`
     (`unavailable` Shelly: retry, then notify); phase → `off`.
  - Trusting the tilt: a reported position is trustworthy only after the lock has ended and a
    later command forced a report (device SBP-26). Step 4 is that forced report, sent after the
    lock ended and after our own move.
- `script.pergola_frost_wake` (`mode: single`), started when state = `frost`, phase = `off` and
  the thaw condition holds:
  1. phase → `waking`; `switch.turn_on`, wait until `on`;
  2. wait the margin (helper or fixed, about 1 min, D3), then until both covers are available
     (timeout → notify, stay `waking`);
  3. nudge: `set_slat_angle(93)` then `set_slat_angle(90)` (tilt 76 → 74; near 90° the drive does
     respond to small steps, device SBP-28 says only steps near flat are lost);
  4. wait for the calibration cycle to end (detection: step 2 decides between a fixed delay and
     "cover state back to `open` / tilt stable for X s");
  5. phase → `powered`; trigger the frost-exit evaluation (the roof is then locked or unlocked as
     reported; the existing rule 1 exit handles both).
  - Frost returns during `waking` (temperature below the entry threshold again): finish the
    wake-up (never cut power mid-cycle), then the state manager starts `pergola_frost_park` again.
- Master switch (`PG-6.3`): `set_slat_angle` exits when it is off, so park verification fails
  and the roof stays powered (fail-safe: never cut power at an unknown position). Wake-up with
  the master switch off cannot nudge: D6.

### Thresholds and hysteresis
- Today frost is hardcoded: enter < 2.5 °C, exit > 3.0 °C (`PG-6.2`). Cutting and restoring power
  costs a full calibration cycle each time, so the thaw side needs more hysteresis than 0.5 K.
- Proposal (D2): two helpers, `input_number.pergola_frost_threshold` (entry, recommended 2.5 °C)
  and `input_number.pergola_frost_hysteresis` (recommended 1.5 K → wake above 4.0 °C), plus a time
  hold: the temperature must stay above threshold + hysteresis for 30 min before waking
  (`numeric_state` with `for:`, re-checked value-based on the /5 tick). The existing frost
  entry / exit rules read the same helpers, so station frost and power handling never disagree.
  No `float` default on helper reads (`.claude/rules/ha-yaml.md`); sensor fail-safes stay
  (`float(99)` entry, `float(0)` exit).

### The drive's own frost lock (open question, D7)
- Below 0 °C the drives can hold their frost lock (`device`, timer 7680) for the whole cold
  spell (device SBP-2, SBP-13); step 2 of the park script would then wait forever.
- Normally the station enters `frost` at 2.5 °C, before the drive's frost lock (seen only below
  0 °C, SBP-3, T17), so the park runs in that window. The case that remains: frost entered while
  a rain lock is held, and the temperature drops below 0 °C before it lifts.
- Options for the owner: (a) keep waiting, roof stays powered (today's behaviour, no harm added);
  (b) with lock = `device` for > X h, power off anyway, because the drive's frost lock itself
  moves the slats to 90° (T15) — but the position cannot be verified while locked (SBP-26);
  (c) send the park move into the lock — needs `plans/pergola-device-lock.md` step 4 (does the
  frost lock block HA? SBP-18, unknown). Recommendation: (a) plus a notification.

### Watchdogs, responders, command budget (owner rule ≤ 10 per 5 min, note invariant)
- Phase `off`: the drives are unpowered. Whether Overkiz marks them `unavailable` (and so HA drops
  the watchdog stops, note quirk) or keeps them available and sends failing executions is not
  known (SBP-23 lists three causes; step 2 observes it). Both watchdogs and both lock responders
  get a condition "phase not in `off`, `waking`" so nothing is sent at unpowered or calibrating
  drives.
- Count per 5 min, worst case:
  - park: 1 move (2) + 1 forced report (2) + retries (2 + 2 each) + watchdogs (2) → ≤ 8 with one
    retry inside the same window; retries spaced ≥ 5 min (D5) keep it there;
  - wake: 2 nudge moves (4), watchdogs suppressed → 4; then the frost exit's single move or drain
    start (2) → 6;
  - `off`: 0.
  Peak stays ≤ 10; step 5 recounts from the YAML.

### Failure and restart handling
- HA restart: the phase helper persists. Start trigger: `parking` → restart the park script;
  `waking` → restart the wake script from the power-on step (power-on is idempotent; a repeated
  nudge only repeats a cycle); `off` → nothing.
- Owner switches the Shelly on by hand while phase `off`: treat it as "wake now"? D8
  (recommendation: run the wake-up script so the phase never lies about the power).
- Shelly `unavailable`: no power command reaches it; the scripts wait and notify, the phase does
  not advance.
- Notifications: which notify service (D9).

## Owner decisions (before Phase 2)
- D1 phase helper vs new states (recommend: phase helper).
- D2 thresholds: helpers with entry 2.5 °C, hysteresis 1.5 K, 30 min hold (recommend), or other values.
- D3 wake margin: 1 min fixed, or a helper.
- D4 position tolerance for "at 90°" (recommend ± 4 tilt units = one deadband).
- D5 park retries: count and spacing (recommend 3, every 10 min).
- D6 master switch off: skip park and power-off entirely (recommend), or power handling ignores it.
- D7 drive frost lock while waiting to park: (a) / (b) / (c) above.
- D8 manual Shelly on during `off`.
- D9 notification target.

## Steps

### Phase 1: facts it rests on (no code)
1. [TODO] Look up live (ha-mcp, read-only): `switch.terrasse_shellyroof` exists, its integration,
   that it feeds both drives (owner), its restore-on-power behaviour; whether a notify service
   exists. Device fact for the Shelly: `device-knowledge` skill decides whether it gets a device
   doc or a line in the Somfy README.
2. [TODO] Power-cycle test with the owner on a dry day above 4 °C (owner consent; this changes
   state, so only the owner operates it, nothing via ha-mcp). Record per `device-knowledge`
   (T rows, new SBP fact):
   - [ASSUMED, owner statement] after power-on the drives need a move to come online, which runs a
     full open/close cycle; how long from power-on until a command is accepted (sets D3), what HA
     shows meanwhile (`unavailable`? cover state `opening`/`closing`?), how long the cycle lasts,
     where the slats end, what the lock sensors report afterwards;
   - how Overkiz shows an unpowered drive and how long until it does (SBP-23);
   - travel time 0° → 90° (park delay).
   Settles the calibration-end detection (wake step 4) and the watchdog question.
3. [TODO] Check at tag `2026.12.2` (source): `numeric_state` `for:` with a template / helper
   threshold (`above: input_number.…`), `wait_template` + `timeout` + `continue_on_timeout` and
   `wait.completed`, script `mode: single` re-start behaviour; Shelly switch action on
   `unavailable` (dropped like the covers?).

### Phase 2: implement (after D1-D9 and Phase 1)
4. [TODO] Helpers: `input_select.pergola_frost_power_phase`, threshold / hysteresis helpers (D2),
   margin helper if D3; group + card (note invariant); frost rules switched to the helpers.
5. [TODO] Scripts `pergola_frost_park`, `pergola_frost_wake`; state manager: start park on frost
   entry, wake trigger (thaw with hold), frost exit gated on phase `powered`, HA-start resume;
   watchdog + responder conditions; command budget recount in the note invariant.
6. [TODO] Tests (`ha-test-harness` skill first; `tests/ha/test_pergola.py`, switch seeded in the
   harness): frost entry unlocked → park → power off; entry during a rain lock waits; position
   off-target → retry, no power-off; master switch off → stays powered; thaw below hold time →
   nothing; thaw → power on, margin, nudge, calibration wait, `powered`, frost exit runs (with and
   without hourly rain); frost again during `waking`; HA restart in each phase; Shelly
   `unavailable`; no cover command in `off`. Mutation-check, then
   `.github/scripts/ci-local.sh --package pergola` and the full run.

### Phase 3: knowledge
7. [TODO] Design: new section for the frost power handling; PG-1, PG-2.1/2.2/2.3/2.4, PG-6.2,
   PG-7, PG-9 (D7 gap). `design.md` is already over its warn cap (28,716 / 24,000 chars,
   K-1.2): split per K-1.3 (e.g. lock handling and frost power into `doc/pergola/locks.md`) in
   this step. Note: budget invariant, protected-state invariant (phase gates the frost exit),
   entity map. Device docs from step 2. Cross-link `plans/pergola-device-lock.md` (steps 3b and 4
   overlap: with power-off, the installer's snow position matters less).
8. [TODO] Close: done per doc/KNOWLEDGE.md#K-6

## Status
2026-12-20: plan created, nothing implemented. Waiting for the owner: decisions D1-D9 and
approval of Phase 1 (step 2 needs the owner on site). Each step needs explicit approval (root
CLAUDE rules 2-5).

## Knowledge homes touched
`packages/pergola.yaml` comments, `doc/pergola/design.md` (+ split), `doc/pergola/notes.md`,
`dashboards/elements/pergola_card.yaml`, `doc/devices/somfy-bioclimatic-pergola/` (power-cycle
fact, T rows), possibly a Shelly device entry, `tests/ha/test_pergola.py`.
