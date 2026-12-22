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
  follow the weather, so rain may have fallen on the slats unseen. Rain or snow below the
  frost threshold can close the slats during frost (device SBP-3, T16). So each exit decides
  "drain or not" the same way:
  - rain exit → always `rain_stopped` + drain (unchanged);
  - frost exit, user_override exit (both already do this) and **device_lock exit** →
    `script.pergola_exit_to_normal`: hourly rain > 0 → `rain_stopped` + drain, else rules 5-9.
  The device_lock exit must not call `script.pergola_evaluate_state` directly. Its script
  description and comment ("post-frost / post-override") then name device_lock too.
  Decided (owner, 2026-12-01): keep the 60-min window for all exits; the gap below is accepted.
  Was open: `sensor.wheatherstation_hourly_rain` only covers the last 60 min, and snow may
  only register once it melts. A long device lock with rain or snow earlier would skip the drain.
  Same gap as the frost exit today; decide in step 6 whether to use a longer rain window
  (e.g. rain since the lock started) for all three exits. Data for the owner's decision
  (History H2): the gap happened once in the window. On 11-27, 0.7 mm fell during frost; the
  frost exit came 18.7 h later and skipped the drain. Snow cannot be seen in the gauge.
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
  - Count per state and the dropout extra: `doc/pergola/notes.md` invariant "Gateway command
    budget" (peak 6). Observation, out of scope (UNPROVEN): in no_sun_behind_house the 90°
    re-send changes no state, so the watchdog also fires on the same tick (4 per tick).
  - **Budget (owner approved 2026-12-01):**
    - at most **10 commands from this package in any 5-min window** (owner); today's peak is 6
      and this plan must not raise it. Now an invariant in `doc/pergola/notes.md`;
    - moves only through `script.pergola_set_slat_angle` (both drives in one call = one
      execution), as today;
    - no new automation sends on a sensor change; the two lock responders stay the only ones;
    - nothing sent while `unavailable`: HA core already drops those calls (`doc/pergola/notes.md`
      quirk), so no extra guard; templates must still not read `unavailable` as unlocked.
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
    Exception seen in history (H3): after every gateway dropout the originator goes
    `unavailable` → `unknown`, which fires both responders. That is 2 real stops per dropout, in
    every state, frost and device_lock included.
  - **Observed baseline (History H3):** in the note (24/h in frost, worst hour about 32).
    The implementation must not raise these numbers.

## History (read 2026-12-01, ha-mcp read-only)
Sources and limits. The lock timers, the originators and `input_select.pergola_automation_state`
have no `state_class`, so they have no statistics. ha-mcp has no state-history or logbook tool,
and `render_template` has no history function. The core log does not record their state changes
(no Overkiz DEBUG logging). So **past timer and originator values cannot be read**: only the
current state, `last_changed` / `last_updated` / `last_reported`, and automation
`last_triggered`. What can be read:
- the core log, from 2026-11-09 23:32. 11-10 … 11-13 is flooded with `ha_comfoconnectpro`
  DEBUG lines, and the tool scans only about 20 min per call there, so that range was skipped;
  11-14 → 12-01 22:10 was scanned in full;
- statistics for the weather-station sensors, from 2026-04. Five-minute rows go back to about
  11-21.

- **H1 Lock timeline (drives).**
  - 11-29 09:53 snapshot (T4): timer 870, so the lock was set at about 09:52:30. Weather at
    09:50-09:55: −3.2 °C, gusts ≤ 7.2 km/h, no rain (none since 11-27 16:16), sun 57-62 W/m².
    If T4's time is UTC (10:53 local): −2.8 °C, gusts ≤ 7.2 km/h. Nothing in the core log
    09:30-10:10, no dropout. Station data rules out wind and rain. Source unknown (UNPROVEN: the
    owner's app, or a frost routine in the drive).
  - Timers at 7680 from 12-01 02:40 (`last_changed`, T3; 03:40 local if T3 noted UTC). They held
    until the IP-switch reload at 20:32:28 and still read 7680 at 22:10 (originator `unknown`).
    Station air temperature at the onset: −3.5 … −4.5 °C. But the station was as cold before
    with no 7680: −4.0 °C on 11-29 07:00, −3.7 °C on 11-30 08:00. So **the installer's
    threshold is not a plain station-temperature crossing and cannot be derived** (UNPROVEN:
    the drive's own sensor, or time spent below freezing). The timer value before 02:40 cannot
    be recovered.
  - It never cleared: no thaw yet. The air has stayed ≤ −2 °C since, −11.7 °C at 22:00.
  - Weather-station frost *state*: from about 11-24 15:00 to 11-28 11:00:36
    (`script.pergola_exit_to_normal`), then frost again from 11:23:58 and still held.
- **H2 Rain.**
  - Rain events 11-14 … 12-01: 11-16, 11-17 (10.2 mm), 11-18, 11-19, 11-20, 11-21 (4.3 mm,
    02:20-07:15), 11-27 (0.7 mm, 14:00-16:16, at 0.2-1.3 °C). Nothing since.
    Owner 2026-12-21: it snowed 11-25…27 and snow lay on the roof until the weekend; the 11-27
    "rain" was most likely snow melting out of the gauge (snow sub-plan backtest).
  - The lock timer's reaction to these events, and drive lock vs station timing: **not
    readable** (sources above).
  - 11-21: the post-rain drain started at 16:50:41, 9.6 h after the station's rain stopped (HA
    restarted at 12:29). Cause not determinable (UNPROVEN: the originator held `rain` for a long
    time).
  - 11-27: the rain fell during the frost state. Frost exit 11-28 11:00 came 18.7 h after the
    rain ended, hourly rain read 0, so `exit_to_normal` ran rules 5-9 and **skipped the drain**
    (the drain's `last_triggered` is still 11-21). This is the gap described in the design's
    rain-check bullet, seen once.
  - Frost exits inferred from temperatures crossing above 3.0 °C: 11-22, 11-23, 11-24, 11-28.
    Only 11-28 had rain during the frost, and that rain ended > 60 min before the exit.
  - Snow: the rain gauge read 0 through every sub-zero spell (11-22 … 11-26, 11-28 … 12-01). No
    sensor shows whether snow fell.
- **H3 Gateway dropouts and commands.** Each dropout logs "Error fetching device events data:
  Failed to connect" plus the responders' "Referenced entities cover.dach_* … missing" in the
  same millisecond.

  | Window | Dropouts | Cause in the log |
  |---|---|---|
  | 11-14 → 11-26 | 8, all on 11-15 14:14-16:16. The covers were unavailable at almost every /5 tick 14:30-16:10, so about 2 h. It ended in a "Session is closed" burst at 16:19 | connection timeout |
  | 11-27 06:33 → 11-30 05:16 | 73 (23 / 25 / 21 / 4 per day) | 72 × mDNS lookup failed, 1 × timeout (the last) |
  | 11-30 05:16 → 12-01 22:10 | 0; one blip at 12-01 20:32:28 with no connect error = the reload for the IP switch (entry now the gateway's IP) | none |

  - Recovery is not logged: the coordinator logs only the first failure. Bound: through frost
    the watchdog never hit an `unavailable` cover on a tick, so each dropout from 11-27 on
    **lasted < 10 min**.
  - **The dropouts stopped 39 h before the IP switch**, so that switch cannot have caused the
    stop.
  - No queue-full / "too many executions" errors. The failed `exec/apply` calls (11-15, 11-27
    23:50) were connection errors.
  - Watchdogs: `last_triggered` was 21:50 and 22:10, both drives. In a steady lock they fire on
    every tick, because the forced report repeats the same state: `last_reported` refreshes
    (21:10:00 stop → 21:10:27 report) but `last_updated` does not, and the guard reads
    `last_updated`.
  - Cover response and state manager run every tick but send nothing in frost.
    `script.pergola_set_slat_angle` last ran 11-28 11:22, and `input_boolean.pergola_automatic_enabled`
    is `off`, so no moves are sent.

## Steps

### Phase 0: research the gateway limit (before any implementation)
0. [DONE] Research (read-only, done in-session, no commands sent). Result: device SBP-21
   (queue ~10, rejected not queued; library and integration handling), SBP-22 (no
   volume-desync source), SBP-23 (three causes of `unavailable`); References FQF, F217 added.
   Count and budget (owner approved: ≤ 10 commands per 5 min): the TaHoma command budget bullet above.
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
1. [DONE] Timer value without a lock: `0` (owner, device T6; SBP-1 / SBP-7 updated). The
   sensor also takes `unknown` as no lock. Original: read `sensor.dach_*_priority_lock_timer` (ha-mcp, read-only)
   while no lock is set. Is it `unknown`, 0 or `unavailable`? Settles the unlocked definition
   (device SBP-7). History: not settleable. Past timer and originator values are not stored
   (H, sources), and the drives have been locked the whole time since 11-29. Read it live after
   the thaw.
2. [TODO] Frost lock clears by itself: on the first day above the installer's threshold, watch
   whether both timers drop from 7680 to 900, count down and reach 0 (every lock on this unit
   ends that way, owner: device SBP-13, T7). Owner observation plus ha-mcp read. Settles SBP-2
   (UNPROVEN: `7680` = io "unlimited"; 7680 = 256 × 30 s). History (H1): 7680 held since
   12-01 02:40, never cleared, no thaw yet. The threshold is not a station-temperature crossing.
   When it clears, also record the station temperature.
3. [IN_PROGRESS] Frost vs rain (manual part settled: the TaHoma app moves the slats during the frost
   lock, device T8). Owner result: dry frost → frost position (T15); rain or snow at 0 to −2 °C,
   below the 4 °C threshold → slats closed (T16), against the installer's "frost outranks rain"
   (SBP-3). Left: what the drive reports then, settled by step 3a. Rain lock level read: `comfortLevel1` (T18); a remote "user" lock
   still to download (SBP-14). History (H2): no rain since 11-27, nothing
   during the 7680 lock. Past rain and user locks cannot be read (no timer or originator
   history), so the drive vs station rain timing needs a live rain event.
3a. [TODO] Cold rain = Somfy "snow" case (HYPOTHESIS, UNPROVEN; device SBP-3 open question).
   Sibling Somfy controllers treat rain sensor + temperature below the threshold as *snow*, with
   its own position (SOMF p.25, STB), separate from the dry frost case; this unit has both
   procedures (T1). So T16 means either (a) snow protection is off and the rain lock wins, or
   (b) snow is on with its position set to closed. Check in a session with ha-mcp (read-only):
   - find spells with `sensor.wheatherstation_outdoor_temperature` < 4 °C and rain
     (`sensor.wheatherstation_rain_rate` > 0, or either lock originator `rain`);
   - read both `sensor.dach_*_priority_lock_originator` / `_timer`, the covers' tilt and
     `input_select.pergola_automation_state` (refresh only on a forced report, device SBP-25);
   - (a) if originator `rain` with the 900 s countdown after the rain; (b) if originator
     `unknown` with the timer held at 7680 while the slats report closed; anything else: record
     it, the hypothesis is wrong.
   Settles the SBP-3 open question; feeds the owner's request to the installer (snow on,
   snow position ≈ 90°).
   **Checked 2026-12-13, recorded as device T17 (SBP-3, SBP-24):** above 0 °C cold rain gives a
   plain `rain` lock, and there is no frost lock or frost move at station 1.1-3.7 °C. Still open:
   (a) vs (b) needs rain or snow while the timer holds 7680 (frost lock, so far only below
   0 °C). How to read it: lock values have no statistics, and ha-mcp reads only statistics. The
   originator changes are in the two lock responders' traces (last 5 runs, from / to state).
   HYPOTHESIS (not checked): two lock *ends* (12-12 20:46:41, 22:28:37) came between ticks with no
   HA command. Is the lock end pushed, against SBP-25?
3b. [TODO] Snow position = frost position (owner's goal). Nothing the gateway reports shows the
   frost / snow settings, and the local API cannot switch snow on and has no read-back (device
   SBP-29, SBP-3). Planned route: the installer / technician in Set&Go io, both drives:
   1. read out frost and snow on/off, positions and threshold. This settles 3a (a) vs (b)
      directly and fills the SBP-3 open question;
   2. switch snow on, set the snow position to the frost position on Set&Go's scale (% closed,
      SBP-3 trap), leave frost unchanged; check the threshold against T17.
   Not via the local API (no on/off, no read-back, destructive procedures next to it, SBP-29).
   Effect on HA, expected (UNPROVEN until seen): a snow lock may show as `unknown` + 7680 →
   device_lock instead of rain; exit without drain if the gauge saw no rain (PG-9 gap).
4. [TODO] Is HA blocked by the frost lock? Still unknown: app commands go at a different level
   than local API calls (technician, SBP-3). No consent given yet. With the owner's consent, the owner sends one tilt
   command from HA while the frost lock holds and records whether the slats move and what the
   lock states report; with DEBUG logging for `homeassistant.components.overkiz` / `pyoverkiz`
   the failure type names the blocking source. Settles SBP-18 / SBP-19 (UNPROVEN: the io level
   HA's commands are sent at). If HA's commands pass the lock, `device_lock` is the only thing stopping HA moves
   in frost. History (H3): HA has sent no move since 11-28 11:22 (frost state, master switch
   `off`), so the logs show nothing about it. The watchdog stops do get a report back
   (`last_reported` about 27 s later), so stop commands reach the drives while the lock holds.

### Phase 2: implement
5. [DONE] `sensor.pergola_lock` (state-based template) + group + card; test
   `test_lock_sensor` (15 cases, mutation-checked, 20× stable).
6. [DONE] State manager (as built; owner, 2026-12-01: keep every existing scenario as it was):
   - lock = named originator OR timer > 0 (owner): the original originator rule is a subset,
     the timer adds the frost lock; `sensor.pergola_lock` keeps a rain / user source until the
     lock lifts (originator and timer arrive as two state changes);
   - device_lock is entered only after `device` held 30 s (timer can arrive just before the
     originator at a rain / user start; without it a user lock during the drain broke it);
   - one trigger on `sensor.pergola_lock` (plus `to: device` for 30 s) instead of the timer
     triggers: the lock rules read the sensor, so they re-run on its change;
   - frost exit: unlocked → exit_to_normal; still locked → hand over to the lock's state;
   - tests: original rain / user scenario unchanged and green; new `lock_start_timer_first`
     (timer-first starts keep the old flows), lock-course check; mutation-checked, 20× stable.
   Planned as:
   - add the `device_lock` rule;
   - make the rain / user_override / frost exits timer-based;
   - add the timer triggers;
   - hold on `unavailable`;
   - add `device_lock` to every protected-state list (state manager guard, not_enough_sun entry,
     cover response).
7. [DONE] `input_select.pergola_automation_state`: add the option `device_lock`; update the
   comment's state list.
8. [DONE] Tests: scenarios `device_lock` (debounce, no move, watchdog stop per drive at the
   10-min tick, dropout and one-drive hold, countdown), `device_lock_unavailable_exit`,
   `device_lock_exit_drains`, `frost_handover` (incl. unavailable hold and 30 s re-trigger);
   rain / user exits waiting for the timers are in `lock_start_timer_first` and the original
   scenario. 9 mutations caught (1 equivalent: cover-response list entry), 20× stable.
   Planned as:
   - frost lock (`unknown` + 7680) → `device_lock`, no cover call;
   - timers back to 0 → `exit_to_normal`: with hourly rain > 0 → `rain_stopped` + drain started;
     with hourly rain 0 → rules 5-9 (same pair of cases as the frost and user_override exits);
   - rain exit waits for the timers;
   - user_override exit waits for the timers;
   - `unavailable` timer holds the state;
   - the watchdog still fires in `device_lock`.

   Run `.github/scripts/ci-local.sh --package pergola`, then the full run.

### Phase 3: knowledge
9. [DONE] Moved: SBP-24 (wired rain sensor, rain lock), SBP-25 (not
   pushed; a command forces a report), SBP-26 (tilt while locked), SBP-27 (one-way travel to
   122°), SBP-28 (non-linear response), SBP-10 scale end points, slat geometry (README
   Identity). Design PG-1 / PG-2.4 / PG-3.1 / PG-4.6 and the note quirks now cite them; PG-3.2
   keeps the helper baselines. Skipped: the dropout row (fails the gate until the IP switch is
   judged, see below). Owner confirmed (T9-T12): SBP-27, SBP-28, SBP-10
   scale, slat 22 × 3 cm with 20 cm axis spacing, SBP-24 (rain sensor wired to the motor closes to tilt
   0; seen only after a forced report, position stale until the lock has ended and a report is forced, SBP-26; T14, T19). Faster than the station: T13 (heated
   capacitive plate vs volume gauge).
   Dropout follow-up (HYPOTHESIS):
     On 2026-12-01 the owner pointed the Overkiz
     integration at the gateway's IP instead of the mDNS name. If the cause was the mDNS lookup,
     the dropouts should stop. Check the covers' `unavailable` history (ha-mcp, read-only) at each
     Phase 1 step, and which of the three causes each dropout had (device SBP-23): only a failed
     poll ("Failed to connect") can be fixed by the IP; a device-unavailable event is the io side. Still dropping out → the cause is not mDNS (timeouts?), keep the
     `unavailable` hold. Gone for a long stretch → a candidate fact for `interface.md` ("reach
     the local API by IP"), graded via `record-learning`. The `unavailable` hold in step 6 stays
     either way. History (H3): 73 dropouts 11-27 → 11-30 (72 mDNS, 1 timeout), each < 10 min,
     then none from 11-30 05:16. That is 39 h *before* the IP switch, so the quiet stretch
     cannot be credited to the IP. Judge the IP switch only on dropouts after 12-01 20:32.

   - Out of scope, noted for a separate plan: `doc/airflow/notes.md` "Boost/preset hardware model"
     holds ComfoAir Q350 unit facts. They belong in a ComfoAir device doc.
10. [PARTLY_DONE] Close: done: design PG-1 / PG-2.1 / 2.2 / 2.3 / 2.4 / PG-4.7 / PG-6 / PG-7
    updated, the PG-2.4 known-gap sentence dropped, rules 5-9 + shared exit split off to the new
    PG-2.5 (PG-2.2 was over the section cap), PG-9 Known gaps added (60-min rain window,
    HA vs frost lock); note invariant and quirks. Left: T rows for steps 2-4, then delete
    this plan.
    Original: per `doc/KNOWLEDGE.md#K-6`:
    - design `PG-2.1` / `2.2` / `2.3` / `2.4` / `PG-7` updated; drop the known-gap sentence in
      PG-2.4;
    - device T rows for steps 1-4 with the new tags;
    - note entity map / protected-state invariant;
    - delete this plan.

## Status
Phase 0 done (device SBP-21 … SBP-23; command budget ≤ 10 per 5 min, invariant in the note).
Phase 1: history read (other agent, section History) settled nothing; owner answers settled
step 1 (timer 0 = no lock, T6), the lock course 7680 → 900 → 0 (SBP-13, T7) and manual app moves
during frost (T8). Step 2 waits for a live thaw; step 3 has the owner's cold-rain result (T15,
T16), step 3a checks the snow hypothesis in HA history (session with ha-mcp); step 4 waits for
owner consent.
Rain window: keep 60 min (owner). Phase 2: steps 5-7 done (lock = named originator OR timer > 0;
device_lock with 30 s debounce) and step 8 (tests) done. Phase 2 complete: deployable. Phase 3:
step 9 done (slat facts confirmed by the owner, T9-T12); Close done except the
T rows for steps 2-4 and the plan deletion. Open: steps 2-4 (live thaw, rain during frost, HA
tilt test with consent); then delete this plan.
Each step needs explicit approval (root CLAUDE rules 2-5).
2026-12-01: Overkiz integration switched from mDNS to IP (owner); judge only on dropouts after
20:32 (History H3).
2026-12-13: step 3a checked against traces and weather: three cold-rain locks at 1.1-3.6 °C were
all originator `rain` and lifted by themselves. (a) vs (b) is still open, because the drive was
not in its frost lock (timer 0 at 1-2 °C); it needs rain while the timer holds 7680. The 7680
frost lock is gone (timer 0 on 12-13); when it cleared is not readable. Step 2: watch for the next
one. Recorded as device T17 (SBP-3, SBP-24). setup dump (12-03) recorded as T18 / SBP-29;
new step 3b: snow = frost position via the technician in Set&Go. Also: the device_lock code is not deployed live
(no `sensor.pergola_lock`, no `device_lock` option).

## Knowledge homes touched
`doc/devices/somfy-bioclimatic-pergola/` (facts, T rows), `doc/pergola/design.md` (state
machine), `doc/pergola/notes.md` (invariant, entity map), `packages/pergola.yaml` comments.
