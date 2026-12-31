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
- **Snow hold.** If it may have snowed while a rain lock held the slats closed (we could not park
  in time), snow lying on the closed slats can block them: do not send a move against that load
  (owner: the check exists only for this). Wait for the owner to
  move them by hand; once they are seen clearly away from closed, the roof is safe and the park
  continues.
- **Thaw → power on + wake-up.** Once the temperature is above the frost threshold plus a
  hysteresis: switch the power on, wait a margin (about 1 min), send a small move (2-3° there and
  back) so the drives come online. That makes them run a full open/close cycle; wait for it to
  end. Only then is the roof functional and the normal frost exit runs.
- **No power, no commands (owner).** `switch.terrasse_shellyroof` is the only authority on
  whether the drives have power. Unless it is `on`, nothing is sent to the Somfy (it would only
  produce failed executions): no moves, no watchdog stops, no responder stops.
- **Decoupling switch (owner, 2026-12-20).** An owner switch on the pergola card decouples the
  automation from the Shelly: for a Shelly that does not report in (`unavailable` / `unknown`)
  while the roof is fine, which the power gate would otherwise block forever.

The pinned HA version is `2026.12.2` (`ci/versions/ha/Dockerfile`); every HA behaviour this plan
relies on is checked at that tag in step 3.

## Design approach (changes `PG-1`, `PG-2.1`, `PG-2.2` rule 1, `PG-2.3`, `PG-2.4`, `PG-4.6`, `PG-6.2`, `PG-6.3`, `PG-7`, `PG-9`; adds a new section)

### Power gate (binding, owner)
- **Powered** = `is_state('input_boolean.pergola_power_switch_decoupled', 'on')` **or**
  `states('switch.terrasse_shellyroof') == 'on'`. With the override off, `off`, `unavailable`,
  `unknown` all count as unpowered (fail-safe: send nothing). No other entity (phase helper,
  cover availability) decides power. The override is the owner's word, never set automatically.
- Every Somfy command path checks it:
  - `script.pergola_set_slat_angle` (the only mover; covers sun tracking, drain, park, nudge):
    new first condition next to the master switch (`PG-4.6`, `PG-6.3`);
  - both inactivity watchdogs and both lock responders (`PG-2.4`): new condition;
  - the park script's forced-report stop.
- Plus a wake gate (not about power, about the calibration cycle): the watchdogs and responders
  also stay quiet while phase = `waking`, so their stop cannot abort the cycle.
- The state machine and all sensors keep running while unpowered; `sensor.pergola_lock` will go
  `unavailable` or stale, and lock rules already hold the state then (`PG-2.2`).

### Decoupling switch (owner request 2026-12-20)
- New `input_boolean.pergola_power_switch_decoupled` (owner-confirmed name; owner-operated → group +
  card (note invariant) and dashboard (`.claude/rules/ha-yaml.md`); no `initial:`, persists).
- While on:
  - power gate passes (Powered above), whatever the Shelly reports;
  - the package sends **no** command to `switch.terrasse_shellyroof` (no park power-off, no thaw
    power-on);
  - `pergola_frost_wake` is not started by switch changes;
  - frost park still waits for unlock, moves to 90°, forces a report and verifies, then skips
    the power-off and sets phase `parked` (D14). Parking is still needed: the power-off only
    stops the roof moving on its own;
  - `parked` + any lock (the powered roof can close on rain / snow) → back to `parking`
    (restart park): wait for unlock, re-park — or `snow_hold` if snow is suspected (park step 3);
  - thaw with phase `parked` → phase `normal`, no switch command, no wake-up; frost exit runs;
  - snow flag, snow hold and its release unchanged (snow hold matters more: the roof stays powered).
- Why `parked` and not `normal`: phase `normal` in `frost` means "not parked yet", so `normal`
  would re-park every tick; `parked` keeps the frost exit gated until thaw (no movement in frost).
- Turned **off** again (reconcile, automation on the helper's `on → off`):
  - Shelly `on`: phase `parked` + still `frost` → restart park (already at 90°, so it only
    verifies and cuts power); `parked` + thawed → `normal`; `normal` → nothing (no wake-up);
  - Shelly `off` / `unavailable`: gate blocks everything again; phase stays; a later `off → on`
    runs the wake-up as usual. A Shelly reboot while decoupled ran no wake-up: owner's
    responsibility (card hint).
- Turned **on** during phase `off` (power cut by us, drives really unpowered): commands fail
  until the owner powers the roof another way. D15: allowed, owner's responsibility;
  phase → `normal` (the owner declares the roof powered; no nudge, so the drives may need a
  manual move to come online) plus a card warning while decoupled and phase was `off`.
  During `waking`: the running wake-up finishes as is.
- D16: mobile notify (D9) + card hint when the Shelly has been `unavailable` / `unknown`
  ≥ 15 min, suggesting the switch. No automatic decoupling.

### State model
- `frost` stays the one protected state in the state machine. The power handling is a **phase**,
  kept in a new `input_select.pergola_frost_power_phase` (internal helper, shown read-only on
  the card). It records script progress, never power (the switch does):
  - `normal` — not parked; roof functional;
  - `parking` — in frost, waiting for unlock / moving to 90° / verifying;
  - `parked` — at 90°, verified, still powered (only with the decoupling switch on, D14);
    any lock → `parking` again;
  - `snow_hold` — snow suspected under a rain lock; waiting for the owner to move the slats;
  - `off` — power cut by this package (only then does thaw switch it back on);
  - `waking` — power came back on; margin + nudge + calibration cycle running.
- Why a separate helper and not new states (D1, owner): every protected-state list stays
  unchanged and the state-writer invariant (`PG-2`) gets no new writer.
- **Frost exit (rule 1 exit) additionally needs phase `normal` and Powered (power gate).**

### Snow detection (owner D7; HYPOTHESIS for the proxy, no snow sensor exists)
- No sensor sees snow: the rain gauge reads 0 in snow and registers it only once it melts
  (pergola-device-lock History H2). The drive's rain sensor locks on the first drop (SBP-24, T13).
- **snow suspected** = at any time while the drive's rain lock held (`sensor.pergola_lock` =
  `rain`), the derived precipitation-type sensor read `snow` or `mixed` (D10, owner: build a
  proper snow sensor). Built in the sub-plan `plans/pergola-frost-power-off-snow-sensor.md`
  (rain plate + rain gauge + wet-bulb temperature).
  - Since 2026-12-21 (owner) a rain lock whose originators reset while a timer is still held
    reads `device`, not `rain` (PG-2.4); snow in such a lock comes through
    `binary_sensor.weather_snow_after_lock` and melt-out (D-S10, D-S9), not this path.
- **Only lasting snow holds (owner, 2026-12-21, D17).** A short fall before the roof can move
  again slides off when it moves (after unlock and power-on), so it must not hold. The hold
  counts **snow minutes since the last verified move**, across events:
  - new internal `input_number.pergola_snow_minutes`; the snow-flag automation adds 5 on each /5
    tick while the lock is `rain` with the plate wet and the snow sensor reads `snow` / `mixed`;
  - after a lock without a rain source, `binary_sensor.weather_snow_after_lock` reports that
    lock's minutes with Tw ≤ `rain_above` (sub-plan D-S10, attribute), added at the lock's end;
  - reset to 0 by a verified move away from closed (park step 6 passes, snow-hold release, owner
    clear on the card);
  - `input_number.pergola_snow_hold_minutes` (owner-tunable, 30 min): reaching it sets the latch.
    Several short falls with no move in between add up. ±5 min from the /5 tick and the late lock
    report: fine for 30 min.
- Latch: new `input_boolean.pergola_snow_suspected`, set when the snow minutes reach the hold
  minutes. Cleared only by the owner-move detection below (or the owner by hand on the card,
  D11; that also zeroes the minutes). Persists over HA restarts (both helpers).
- Park step 3 with snow minutes below the hold: no `snow_hold`, the park moves as usual.
- Also set on snow melt-out (`binary_sensor.weather_snow_melt_out`, gauge tips while the plate
  is not wet) while the slats are still closed from a lock (snow sub-plan D-S9, owner
  2026-12-21): catches a snowfall the type missed or misjudged; regardless of the minutes
  (D17b).
- A lock that turns out after the fact to have been the rain plate (roof closed at the first
  post-lock report, HA had not closed it; owner: only the plate closes the roof) adds its
  minutes in the mixed / snow band (`binary_sensor.weather_snow_after_lock`, sub-plan D-S10) to
  the snow minutes above; it holds only if the total reaches the hold minutes.
- Only matters while the roof is powered: once parked and unpowered, the rain sensor cannot close
  the slats.

### Scripts (all moves through `script.pergola_set_slat_angle`, "one cover mover" invariant)
- `script.pergola_frost_park` (`mode: single`), started by the state manager on frost entry
  (and on HA start / any tick while `frost` + phase `parking`; `parked` + lock):
  0. master switch off → do nothing, phase stays `normal`, roof stays powered (D6); re-checked
     on every tick, so turning the master switch on in frost starts the park;
  1. phase → `parking`;
  2. wait until `sensor.pergola_lock` == `none` (both timers 0; `unavailable` never counts as
     unlocked), as long as it takes (D7: no timeout, no power-off while locked). Abort (phase
     back to `normal`) if the state leaves `frost`;
  3. if `pergola_snow_suspected` is on → phase `snow_hold`, notify the owner ("move the slats by
     hand, then the park continues"), end. Nothing is moved;
  4. `set_slat_angle(90)`; wait for the travel (delay from step 2);
  5. force a fresh report (`cover.stop_cover_tilt`, both covers), wait for it;
  6. verify: lock still `none`, both covers available, `current_tilt_position` within ± 4 tilt
     units of 74 on both drives (D4, one deadband). Fails → notify once, stay powered, retry from
     2 every 10 min for as long as the frost lasts (D5, endless);
  7. decoupled → phase `parked`, end. Else `switch.turn_off`, wait until the switch reports
     `off` (`unavailable` Shelly: retry, then notify); phase → `off`.
  - Trusting the tilt: a reported position is trustworthy only after the lock has ended and a
    later command forced a report (device SBP-26). Step 5 is that forced report.
- **Snow hold release** (automation, phase = `snow_hold`): the owner moves the slats from the
  TaHoma app or a remote (this may set a `user` lock). Release when lock = `none` **and** the
  report was forced after the lock ended (watchdog or our stop) **and** both covers'
  `current_tilt_position` ≥ tilt 20 (≈ 20° slat, D12). Then clear
  `pergola_snow_suspected` and restart `pergola_frost_park` (it moves to 90° and powers off as
  usual). A stale report can show the pre-lock position (SBP-26, T19), hence the
  "forced after unlock" condition. The watchdogs keep forcing reports in `snow_hold` (power on).
  Thaw during `snow_hold` (D13): keep holding. Phase stays `snow_hold`, so the frost exit (needs
  `normal`) and the drain do not run; no move until the owner moves the slats or clears the flag
  on the card (D11). After the release in thaw: phase → `normal`, frost exit runs.
- `script.pergola_frost_wake` (`mode: single`), started whenever the switch goes to `on` from
  `off` (any cause: thaw automation, owner by hand, Shelly reboot — the switch is the authority)
  and the decoupling switch is off:
  1. phase → `waking`;
  2. wait the margin (helper `input_number.pergola_wake_margin`, start 1 min, D3, after the
     switch's `last_changed`), then until both covers
     are available (timeout → notify, stay `waking`);
  3. nudge: `set_slat_angle(93)` then `set_slat_angle(90)` (tilt 76 → 74; near 90° the drive does
     respond to small steps, device SBP-28 loses only steps near flat);
  4. wait for the calibration cycle to end (step 2 decides: fixed delay or "cover state settled
     / tilt stable for X s");
  5. phase → `normal`; if still in `frost` and below the thaw condition → the state manager parks
     again; else trigger the frost-exit evaluation (existing rule 1 exit: unlock check,
     `exit_to_normal`, drain check).
  - Frost returns during `waking`: finish the wake-up (never cut power mid-cycle), then park.
- **Thaw power-on** (state manager branch): state `frost`, phase `off`, thaw condition held →
  `switch.turn_on`. Nothing else; the wake script reacts to the switch. Decoupled: no switch
  command; phase `parked` + thaw → `normal` (decoupling section).
  Only phase `off` (power cut by us) is switched back on: a switch the owner turned off by hand
  stays off.
- Master switch (`PG-6.3`, D6): off → no park, no power-off (park step 0). Master switch turned
  off while unpowered: thaw still powers on, but the nudge (via `set_slat_angle`) cannot be sent;
  the wake script waits in `waking` until the master switch is on (derived from D6; confirm at
  implementation).

### Thresholds and hysteresis
- Today frost is hardcoded: enter < 2.5 °C, exit > 3.0 °C (`PG-6.2`). Cutting and restoring power
  costs a full calibration cycle each time, so the thaw side needs more hysteresis than 0.5 K.
- D2 (owner): `input_number.pergola_frost_threshold` (entry, 2.5 °C) and
  `input_number.pergola_frost_hysteresis` (1.0 K → thaw above 3.5 °C), plus a hold:
  above threshold + hysteresis for 30 min before power-on (`numeric_state` with `for:`,
  re-checked value-based on the /5 tick). The existing frost entry / exit read the same helpers.
  No `float` default on helper reads (`.claude/rules/ha-yaml.md`); sensor fail-safes stay
  (`float(99)` entry, `float(0)` exit).

### Command budget (owner rule ≤ 10 per 5 min, note invariant)
- Unpowered: 0 (power gate). `waking`: watchdogs / responders off; 2 nudge moves = 4.
- Park: 1 move (2) + 1 forced report (2) + watchdogs (2) = 6; retries every 10 min (D5).
- `snow_hold`: like a locked state (watchdogs 2 per tick, responders on originator change) ≤ 6.
- After wake: the frost exit's single move or drain start (2). Peak stays ≤ 10; step 5 recounts.
- Decoupled: no new command path (same paths, only un-gated); decoupled park = park without the
  switch command; switch commands drop to 0.

### Failure and restart handling
- HA restart: phase and snow flag persist. Start trigger: `parking` → restart park; `snow_hold`
  → nothing (release automation waits); `waking` → restart wake from the margin (a repeated nudge
  only repeats a cycle); `off` / `parked` → nothing. Decoupling switch persists too.
- Switch turns off while not parked (owner, Shelly fault): nothing is sent (gate); when it comes
  back on, the wake script runs.
- Shelly `unavailable` / `unknown`: counts as unpowered; scripts wait and notify; phase does not
  advance — until the owner turns the decoupling switch on (then Powered; D16 hint).

## Owner decisions
- Settled 2026-12-20:
  - D7: wait until the lock is gone (no timeout), then park; snow check + owner-move release
    (snow detection section).
  - Power authority: only `switch.terrasse_shellyroof`; nothing sent unless `on` (power gate).
  - D8 (manual Shelly on during `off`): follows from the authority rule — any off → on runs the
    wake-up.
  - D10: a proper snow sensor instead of a temperature proxy → sub-plan below.
  - Decoupling switch (owner request): override of the power gate, no switch commands while on,
    never set automatically (decoupling section).
  - D1 phase helper. D2 entry 2.5 °C, hysteresis 1.0 K, 30 min hold. D3 margin helper, start
    1 min. D4 ± 4 tilt units. D5 endless retries every 10 min. D6 master off → no park / power-off.
    D9 mobile app notify (service looked up in step 1). D11 flag clearable on the card. D12 tilt
    ≥ 20. D13 keep holding through thaw. D14 decoupled: park anyway, phase `parked`; any lock →
    wait for unlock and re-park (or snow hold). D15 allowed + card warning. D16 notify + card
    hint after 15 min.
  - Helper name `input_boolean.pergola_power_switch_decoupled` (owner).
  - D17 (2026-12-21): only lasting snow holds: snow minutes since the last verified move,
    across events, hold at 30 min (`input_number.pergola_snow_hold_minutes`). Frost unchanged.
  - D17b (2026-12-21): melt-out (D-S9) sets the latch regardless of the minutes (water melting
    out of the funnel means snow lay long enough to collect).
- Open: none.

## Sub-plans
| Order | Sub-plan | Depends on | Status |
|---|---|---|---|
| before master step 5 | `plans/pergola-frost-power-off-snow-sensor.md` (snow sensor) | its own Phase 1 | TODO |

## Steps

### Phase 1: facts it rests on (no code)
1. [TODO] Look up live (ha-mcp, read-only): `switch.terrasse_shellyroof` exists, its integration,
   that it feeds both drives (owner), its power-on restore behaviour; whether a notify service
   exists. Device fact for the Shelly: `device-knowledge` skill decides whether it gets a device
   doc or a line in the Somfy README.
2. [TODO] Power-cycle test with the owner on a dry day above 4 °C (owner consent; only the owner
   operates it, nothing via ha-mcp). Record per `device-knowledge` (T rows, new SBP fact):
   - [ASSUMED, owner statement] after power-on the drives need a move to come online, which runs a
     full open/close cycle; how long from power-on until a command is accepted (sets D3), what HA
     shows meanwhile (`unavailable`? cover state `opening`/`closing`?), how long the cycle lasts,
     where the slats end, what the lock sensors report afterwards;
   - how Overkiz shows an unpowered drive (SBP-23), so templates do not misread it;
   - travel time 0° → 90° (park delay).
   Settles the calibration-end detection (wake step 4).
2a. [TODO] Owner move during a rain-locked / closed roof (snow-hold release): does an app or remote
   move set a `user` lock, and does the position report after unlock + forced report match the
   roof (SBP-26)? Can be observed at the next rain lock above 0 °C. Settles D12 and the release
   conditions.
3. [TODO] Check at tag `2026.12.2` (source): `numeric_state` `for:` with a helper threshold
   (`above: input_number.…`), `wait_template` + `timeout` + `wait.completed`, script
   `mode: single` re-start behaviour; Shelly switch action on `unavailable` (dropped like the
   covers?).

### Phase 2: implement (after the open decisions and Phase 1)
4. [TODO] Helpers: `input_select.pergola_frost_power_phase`, `input_boolean.pergola_snow_suspected`,
   `input_number.pergola_snow_minutes` (internal), `input_number.pergola_snow_hold_minutes` (30, card),
   threshold / hysteresis helpers (D2), margin helper (D3),
   `input_boolean.pergola_power_switch_decoupled` (D14; + dashboard); group + card
   (note invariant); frost rules switched to the helpers.
5. [TODO] (needs the snow-sensor sub-plan's step 4) Power gate in `pergola_set_slat_angle`, watchdogs, responders; snow-flag automation;
   scripts `pergola_frost_park`, `pergola_frost_wake`; snow-hold release automation; state
   manager: start park on frost entry, thaw power-on, frost exit gated on phase `normal` + power,
   HA-start resume; decoupling override in the gate, park / thaw / wake trigger, reconcile on
   `on → off`, D15 / D16; command budget recount in the note invariant.
6. [TODO] Tests (`ha-test-harness` skill first; `tests/ha/test_pergola.py`, switch seeded in the
   harness):
   - no cover command of any kind while the switch is `off` / `unavailable` (all paths);
   - frost entry unlocked → park → power off; entry during a rain lock waits, then parks;
   - snow 25 min then unlock → park moves (no hold); two 20-min falls with no move between →
     hold; after-lock minutes added at the lock's end; a verified move resets; melt-out (D17b);
   - rain lock with snow sensor `snow` / `mixed` ≥ 30 min → `snow_hold`, no move; owner move with stale
     report → no release; owner move after unlock + forced report ≥ threshold → release → park;
   - position off-target → notify once, retry every 10 min, no power-off; master switch off →
     no park, stays powered; master on later in frost → park starts;
   - thaw during `snow_hold` → still no move, frost exit blocked; release → `normal` + exit;
   - thaw shorter than the hold → nothing; thaw → power on, margin, nudge, calibration wait,
     `normal`, frost exit runs (with and without hourly rain); frost again during `waking`;
   - switch turned on by hand during `off` → wake-up; switch turned off by hand outside frost →
     nothing sent, no automatic power-on;
   - decoupled + Shelly `unavailable` / `unknown` → commands flow on all paths;
   - decoupled: no `switch.*` call ever; frost park ends `parked` without power-off; `parked` +
     rain lock → `parking`, re-park after unlock; `parked` + rain lock with snow → `snow_hold`; Shelly
     `off → on` starts no wake-up; thaw → `normal` + frost exit;
   - un-decoupling: `parked` in frost → park + power-off; Shelly `on` + `normal` → no wake-up;
     Shelly `off` → gate blocks again; D15 (decoupling during `off`);
   - HA restart in each phase.
   Mutation-check, then `.github/scripts/ci-local.sh --package pergola` and the full run.

### Phase 3: knowledge
7. [TODO] Design: new section for the frost power handling and snow hold; PG-1,
   PG-2.1/2.2/2.3/2.4, PG-4.6, PG-6.2, PG-6.3, PG-7, PG-9 (snow sensor blind while unpowered). `design.md` is
   already over its warn cap (28,716 / 24,000 chars, K-1.2): split per K-1.3 (e.g. lock handling
   and frost power into `doc/pergola/locks.md`) in this step. Note: power-gate invariant (with
   the decoupling override; no switch command while decoupled), budget
   invariant, protected-state invariant (phase gates the frost exit), entity map. Device docs from
   steps 2 / 2a. Cross-link `plans/pergola-device-lock.md` (steps 3b and 4 overlap: with
   power-off, the installer's snow position matters less).
8. [TODO] Close: done per doc/KNOWLEDGE.md#K-6

## Status
2026-12-20: plan created, nothing implemented. Owner settled D7 (wait for unlock, snow check,
owner-move release) and the power authority (only the Shelly switch; nothing sent unless `on`).
D10: snow sensor sub-plan created (`plans/pergola-frost-power-off-snow-sensor.md`).
2026-12-20: owner requested the decoupling switch; designed (decoupling section), D14-D16 open.
2026-12-20: owner answered D1-D6, D9, D11-D16 (Owner decisions); design updated.
2026-12-21: owner D17: only lasting snow holds (30 min, counted across events until a verified
move); frost unchanged. D-S9 / D-S10 feed the latch. D17b: melt-out holds regardless of the minutes. Waiting for: approval of Phase 1 (steps 2 / 2a need the owner on
site). Each step needs explicit approval (root CLAUDE rules 2-5).

## Knowledge homes touched
`packages/pergola.yaml` comments, `doc/pergola/design.md` (+ split), `doc/pergola/notes.md`,
`dashboards/elements/pergola_card.yaml`, `dashboards/Pergola-management.yaml` (decoupling
switch), `doc/devices/somfy-bioclimatic-pergola/` (power-cycle
and owner-move facts, T rows), possibly a Shelly device entry, `tests/ha/test_pergola.py`.
