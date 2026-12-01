# Pergola: treat the Somfy lock timer as the lock signal (frost lock)

## Overview
The installer configured a frost lock in the Somfy drives. It holds the lock timer at 7680 s
while the originator stays `unknown` (device SBP-1, SBP-2). The state machine reads only the
originator (`doc/pergola/design.md#PG-2.2` rules 2-4, `#PG-2.4`), so it treats the frost lock as
"no lock". Effects:
- rain / user_override exit while the frost lock still holds;
- sun-tracking moves get sent into a locked drive;
- nothing on the dashboard shows that the roof is locked.

Goal:
- **Timer decides whether the roof is locked; originator decides why.** A lock is active when
  either timer is > 0. The originator still names `rain` and `user`; `unknown` with a timer > 0
  is a lock from an unnamed source (today: frost).
- **Same lifecycle as rain.** The automation holds while locked. The watchdogs keep forcing state
  reports so the timer and originator stay fresh (`#PG-2.4`), and the state machine resumes when
  both timers are back to 0.

## Design approach (changes `PG-2.1`, `PG-2.2`, `PG-2.3`, `PG-2.4`, `PG-7`)
- **Lock definitions:**
  - Locked = either `sensor.dach_*_priority_lock_timer` > 0.
  - Unlocked = both timers 0 or `unknown`. Earlier read: HA showed the timer as `unknown` when no
    lock was set; check in step 1.
  - `unavailable` (the TaHoma gateway drops out regularly) is neither: hold the current state.
    Never read it as "lock cleared".
- **New derived sensor `sensor.pergola_lock`**, state-based: `none` / `rain` / `user` / `device`
  (`device` = timer > 0 with originator `unknown`). Rules and the card read it; it is not repeated
  in each condition. Group + card sync invariant (`doc/pergola/notes.md`).
- **New protected state `device_lock`** (no movement): entered when `sensor.pergola_lock` =
  `device`. Exit when unlocked (see the next bullet). Priority, highest first:
  frost (weather station) > device_lock > rain > rain_stopped > user_override.
  Owner decision (2026-12-01): a separate `device_lock` state, not folded into `frost`.
- **Every lock exit runs the same rain check (binding).** A drive that was locked did not
  follow the weather, so rain may have fallen on the slats unseen. During a frost lock the drive's
  rain sensor does not even lock (device SBP-3, installer claim). So each exit decides "drain or
  not" the same way:
  - rain exit → always `rain_stopped` + drain (unchanged);
  - frost exit, user_override exit (both already do this) and **device_lock exit** →
    `script.pergola_exit_to_normal`: hourly rain > 0 → `rain_stopped` + drain, else rules 5-9.
  The device_lock exit must not call `script.pergola_evaluate_state` directly. Its script
  description and comment ("post-frost / post-override") then name device_lock too.
  Open point: `sensor.wheatherstation_hourly_rain` only covers the last 60 min, and snow may
  only register once it melts. A long device lock with rain or snow earlier would skip the drain.
  Same gap as the frost exit today; decide in step 6 whether to use a longer rain window
  (e.g. rain since the lock started) for all three exits.
- **Exits become timer-based:** rain → rain_stopped, and user_override exit, need *unlocked*
  (both timers), not "both originators `unknown`".
- **Frost (weather station) exit** also waits for unlocked, so it does not hand over to sun
  tracking while the drive still holds its frost lock. Alternative: frost exit hands over to
  `device_lock`, which then waits.
- **Triggers:** add both timer sensors to the state manager triggers. Their changes are seen only
  after a forced report, so the /5 tick stays.
- **Watchdogs:**
  - Keep them running in `device_lock` and `frost`. They are suppressed only in the moving states,
    so no condition change is needed; the step adds a test that pins it.
  - A held timer (7680) never updates `last_updated`, so the watchdog keeps firing every 5 min.
    This is the intended "move the timer along", same as during rain.
  - The lock responders stay originator-triggered. The frost lock never changes the originator,
    so it relies on the watchdog.
- **TaHoma command budget (binding, owner rule):** the gateway must never be pushed over its
  command limit.
  - Owner statement, checked in step 0:
    - the TaHoma has a short execution queue: **supported**. About 10 executions run at once,
      and the next one is rejected and lost (device SBP-21, forum-graded).
    - overrunning it can put the gateway and a drive out of sync (some io counter / key), and the
      drive can lose its connection permanently: **no source found**. The gateway ↔ drive link
      has no frame counter (2W), and the known permanent dropouts are a gateway firmware fault
      not tied to command volume (device SBP-22, UNPROVEN). Kept as a precaution anyway.
  - Count today (one command = one drive; a call to both drives is one execution, SBP-21),
    worst 5-min tick per state, from `packages/pergola.yaml`:

    | State | Watchdog stops | Responder stops | Cover response / drain | Peak |
    |---|---|---|---|---|
    | frost, rain, user_override (locked) | 2 (every tick while a lock is held) | 2 (only when the forced report changes the originator) | 2 on the exit tick (move after exit), else 0 | **6** (≤ 5 executions) |
    | cooling, heating | 0 (suppressed) | 0-2 (rain starting) | ≤ 2 moves × 2 (state change + /5) | 4-6 |
    | rain_stopped (drain) | 0 (suppressed) | 0-2 | 2 per drain step | 2-4 |
    | no_sun_behind_house, not_enough_sun, sun_down | 2 when nothing updated | 0-2 | ≤ 2 (90°; no_sun_behind_house sends it every tick, idempotent) | 4-6 |

    Observation, out of scope (UNPROVEN): in no_sun_behind_house the 90° re-send changes no
    state, so the watchdog also fires on the same tick: a steady 4 commands per tick there.
  - **Budget (proposed, needs owner approval):**
    - at most **6 commands (5 executions) from this package in any 5-min tick**, today's peak.
      This leaves about half of the gateway's ~10 slots for the app, scenarios and other drives;
    - moves only through `script.pergola_set_slat_angle` (both drives in one call = one
      execution), as today;
    - no new automation sends on a sensor change; the two lock responders stay the only ones;
    - nothing sent while `unavailable`: HA core already drops those calls (`doc/pergola/notes.md`
      quirk), so no extra guard; templates must still not read `unavailable` as unlocked.
    After approval the first bullet becomes an invariant in `doc/pergola/notes.md` citing
    (device SBP-21).
  - So this plan adds **no new command paths**:
    - the timer triggers only re-evaluate the state machine and never send a cover command;
    - the watchdogs keep their "only if nothing updated in 5 min" guard;
    - no command is sent while the covers are `unavailable` (the gateway drops out; today such
      calls only log "Referenced entities … missing");
    - the device_lock / frost states send nothing.
  - Steps 6 and 8 count the commands per 5-min tick before and after (both covers: watchdog stops,
    responder stops, cover response, drain) and must not raise the peak.
  - device_lock adds nothing to the count: it behaves like the frost row (2 watchdog stops; no
    responder, as the originator stays `unknown`), the timer triggers send nothing, and its exit
    is the same single move or drain as the frost exit. Peak stays 6.

## Steps

### Phase 0: research the gateway limit (before any implementation)
0. [DONE] Research (read-only, done in-session, no commands sent). Result: device SBP-21
   (queue ~10, rejected not queued; library and integration handling), SBP-22 (no
   volume-desync source), SBP-23 (three causes of `unavailable`); References FQF, F217 added.
   Count and proposed budget: the TaHoma command budget bullet above, awaiting owner approval.
   Original brief:
   - Questions:
     - the TaHoma / Overkiz execution queue size and rate limits (local API and cloud; e.g.
       maximum concurrent executions, `EXEC_QUEUE_FULL` / "Too many executions" errors,
       throttling);
     - how io-homecontrol keeps gateway ↔ drive in sync (rolling code / frame counter / key) and
       whether too many or failed frames can desync it;
     - reports of a drive permanently lost after command floods, and the recovery (re-pair, key
       transfer);
     - how pyoverkiz / HA Overkiz handle a full queue (retries? backoff?).
   - Sources: pyoverkiz exceptions and client, Somfy Developer Mode docs and issues, KLF200 spec
     (io frame and key handling), iown-homecontrol, forums.
   - Output: findings graded DOC / SOURCE / FORUM, recorded per the `device-knowledge` skill
     (SBP fact + References rows), plus a safe command budget for this package.
   - Settles the TaHoma command budget constraint above.

### Phase 1: settle the unit facts it rests on
1. [TODO] Timer value without a lock: read `sensor.dach_*_priority_lock_timer` (ha-mcp, read-only)
   while no lock is set. Is it `unknown`, 0 or `unavailable`? Settles the unlocked definition
   (device SBP-7).
2. [TODO] Frost lock clears by itself: on the first day above the installer's threshold, watch
   whether both timers drop from 7680 to 0. Owner observation plus ha-mcp read. Settles SBP-2
   (UNPROVEN: `7680` = io "unlimited"; 7680 = 256 × 30 s).
3. [TODO] Frost vs rain: if it rains while the frost lock holds, record the originator, timer and
   level (diagnostics download). Settles SBP-3 (installer claim vs [REN], UNPROVEN). Also
   download diagnostics during any rain lock and any remote "user" lock: settles SBP-14 on this
   unit (forum data says `comfortLevel1` for both).
4. [TODO] Is HA blocked by the frost lock? With the owner's consent, the owner sends one tilt
   command from HA while the frost lock holds and records whether the slats move and what the
   lock states report; with DEBUG logging for `homeassistant.components.overkiz` / `pyoverkiz`
   the failure type names the blocking source. Settles SBP-18 / SBP-19 (UNPROVEN: the io level
   HA's commands are sent at). If HA's commands pass the lock, `device_lock` is the only thing stopping HA moves
   in frost.

### Phase 2: implement
5. [TODO] `sensor.pergola_lock` (state-based template) + group + card.
6. [TODO] State manager:
   - add the `device_lock` rule;
   - make the rain / user_override / frost exits timer-based;
   - add the timer triggers;
   - hold on `unavailable`;
   - add `device_lock` to every protected-state list (state manager guard, not_enough_sun entry,
     cover response).
7. [TODO] `input_select.pergola_automation_state`: add the option `device_lock`; update the
   comment's state list.
8. [TODO] Tests (`tests/ha/test_pergola.py`, seeds `_TIMER` already exist):
   - frost lock (`unknown` + 7680) → `device_lock`, no cover call;
   - timers back to 0 → `exit_to_normal`: with hourly rain > 0 → `rain_stopped` + drain started;
     with hourly rain 0 → rules 5-9 (same pair of cases as the frost and user_override exits);
   - rain exit waits for the timers;
   - user_override exit waits for the timers;
   - `unavailable` timer holds the state;
   - the watchdog still fires in `device_lock`.

   Run `.github/scripts/ci-local.sh --package pergola`, then the full run.

### Phase 3: knowledge
9. [TODO] Extract the Somfy unit facts from the pergola package knowledge into
   `doc/devices/somfy-bioclimatic-pergola/` (`device-knowledge` skill: device gate, tags,
   `doc/KNOWLEDGE.md#K-9` boundary, K-6 one-liner).
   - **Rule:** the package doc keeps the mechanism, decision and entity; the device doc gets what
     the drive does. Each moved fact gets an `SBP-n` ID and an evidence tag. A fact with no source
     beyond "it was written in the design" is tagged `[ASSUMED]`, or OBSERVED with a T row if the
     owner confirms it. The package side keeps one line citing `(device SBP-n)` and no copy.
   - **Candidates found** (2026-12-01 survey of `doc/pergola/notes.md` and `design.md`):

     | Where now | Fact | Target |
     |---|---|---|
     | `PG-2.4` | rain sensor mounted on the drive closes and locks the roof (faster than the weather station) | `behaviour.md` States |
     | `PG-2.4` | rain lock: timer very large while raining, then counts down from 900 s; originator resets to `unknown` at 0 | `behaviour.md` States (with SBP-1) |
     | `PG-2.4`, note quirk | lock / timer changes are not pushed; any command forces a state report | `behaviour.md` Control (replaces the pointer there) |
     | `PG-2.4` | a movement command while locked: drive does not move, reports its lock | `behaviour.md` Control / Does not work |
     | `PG-2.4`, note quirk | tilt reported while locked is unreliable | `interface.md` (SBP-10 area) |
     | `PG-1` | tilt scale: 0 = flat/closed, 74 = slats 90°, 100 = 122°; values > 100 are a dead zone | `interface.md` SBP-10 |
     | `PG-3.1` | drive turns one way only, flat → vertical → 122° (32° past vertical); 122.1°–180° unreachable | `behaviour.md` States |
     | `PG-4.6` comment | drive barely moves at small angles, small overshoot ("jerk") above vertical: the reason for the `corr` terms | `behaviour.md` Control (formula stays in PG-4.6) |
     | `PG-3.2` | physical slat geometry 22 cm wide (20 cm usable), 20 cm pivot spacing, 3 cm thick, max 122° | README Identity (helpers stay in PG-3.2) |
     | live system | TaHoma local API drops out (mDNS lookup fails, timeouts); covers go `unavailable` many times a day (28-30 Nov 2026) | `interface.md` Access quirk, only if it passes the gate (cause unknown: maybe an issue instead) |

     Follow-up on the last row (HYPOTHESIS): on 2026-12-01 the owner pointed the Overkiz
     integration at the gateway's IP instead of the mDNS name. If the cause was the mDNS lookup,
     the dropouts should stop. Check the covers' `unavailable` history (ha-mcp, read-only) at each
     Phase 1 step, and which of the three causes each dropout had (device SBP-23): only a failed
     poll ("Failed to connect") can be fixed by the IP; a device-unavailable event is the io side. Still dropping out → the cause is not mDNS (timeouts?), keep the
     `unavailable` hold. Gone for a long stretch → a candidate fact for `interface.md` ("reach
     the local API by IP"), graded via `record-learning`. The `unavailable` hold in step 6 stays
     either way.

   - Not device facts (stay in the package): both covers always move together, state machine,
     watchdog / responder design, slat formulas, deadband, master switch.
   - `doc/pergola/background.md` is guarded: never mined or cited.
   - Out of scope, noted for a separate plan: `doc/airflow/notes.md` "Boost/preset hardware model"
     holds ComfoAir Q350 unit facts. They belong in a ComfoAir device doc.
   - Run `.github/scripts/check_knowledge_layout.py`; grep every moved ID
     (`.claude/rules/devices.md` §Graduation).
10. [TODO] Close: per `doc/KNOWLEDGE.md#K-6`:
    - design `PG-2.1` / `2.2` / `2.3` / `2.4` / `PG-7` updated; drop the known-gap sentence in
      PG-2.4;
    - device T rows for steps 1-4 with the new tags;
    - note entity map / protected-state invariant;
    - delete this plan.

## Status
PLAN ONLY, nothing implemented. Device doc `doc/devices/somfy-bioclimatic-pergola/` holds
SBP-1 … SBP-20 (lock facts in `locks.md`, OBSERVED / DOC / forum-graded) on branch
`pergola/frost-lock`; design option decided (separate `device_lock` state). Phase 0 done
(SBP-21 … SBP-23); the command budget is proposed and awaits owner approval. Next: Phase 1
(owner observations). Each step needs explicit approval (root CLAUDE rules 2-5).
2026-12-01: Overkiz integration switched from mDNS to IP (owner); watch whether the
`unavailable` dropouts stop (step 9, last candidate row).

## Knowledge homes touched
`doc/devices/somfy-bioclimatic-pergola/` (facts, T rows), `doc/pergola/design.md` (state
machine), `doc/pergola/notes.md` (invariant, entity map), `packages/pergola.yaml` comments.
