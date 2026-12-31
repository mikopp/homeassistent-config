# Somfy io bioclimatic pergola: interface

How the drives are reached and what they answer. What a drive does with a state is in
`behaviour.md` and `locks.md`. No entity ids.

## Access

- **io-homecontrol → Somfy TaHoma gateway (local API, port 8443, events fetched by polling) →
  Home Assistant Overkiz integration** [T1] [OVK]. Source checks were made at core 2026.11.1
  (pyoverkiz 2.3.2); the live system ran 2026.11.3 [T5], 2026.12.2 on 2026-12-13 with gateway
  firmware `2026.5.3-7` [T20].
  - **SBP-4** **The gateway's local API delivers the full lock state for both drives; HA exposes
    only part of it.**
    - `GET …/enduserAPI/setup/devices` and the integration's diagnostics download carry
      `io:PriorityLockLevelState` and `core:CommandLockLevelsState`, next to the originator and
      timer [T4] [T5].
    - At 2026.11.1 the integration makes entities only for the originator and the timer. Both
      are disabled by default, and the level and command lock levels get no entity [OVK].
    - The raw originator string `unknown` reaches HA as the state `unknown`, the same as "no
      value" [OVK].
  - **SBP-5** `cover.stop_cover_tilt` sends the io `stop` command, never `my` [OVK]. So a stop to
    an idle drive should not move it (io; not tested on this unit).
  - **SBP-19** **The integration sends every command as a normal execution** labelled "Home
    Assistant", with no execution mode. A command a lock blocks is logged only at DEBUG [OVK]. At
    which io priority the gateway sends it is not documented (SBP-17, `locks.md`).
  - **SBP-20** **There is no generic "execute command" service**; the only Overkiz service is
    `set_cover_position_and_tilt` [OVK]. `addLockLevel` / `removeLockLevel` (SBP-16) are
    reachable only directly on the local API (`POST …/exec/apply`, Bearer token) [SDM].
  - **SBP-21** **The gateway runs at most about 10 executions at once and rejects the next one.
    Command volume beyond that is lost, not queued.**
    - The error reads "Execution queue is full on gateway: … (soft limit: 10)". The 11th of 11
      shutter commands sent at once failed, and it passed once the first ones had finished
      (about 30 s) [FQF]. Limit and behaviour are from forum reports only (UNPROVEN).
    - The local API has no rate limit, but frequent calls overload the gateway and delay
      product control [SDM].
    - At 2.3.2 the library raises `ExecutionQueueFullError` for `EXEC_QUEUE_FULL` and does not
      retry it; it retries "Too many executions" up to 5 times within 300 s [PYO]. The integration
      turns a rejection into a failed service call [OVK]. Calls made within 0.1 s of each other
      are merged into one execution with one action per drive, so one call to both drives is one
      execution [PYO] [OVK].
    - An execution counts until the drive has finished, so a slat move holds its slot for the
      travel time [FQF] (UNPROVEN).
  - **SBP-22** **No source links command volume to a lost or desynchronized drive.**
    - The gateway talks to a two-way (2W) drive with a challenge-response per command. 2W frames
      carry no sequence number, so there is no counter that many commands could run out of step.
      Only one-way (1W) remotes use a sequence number [IOWN] (reverse-engineered, UNPROVEN).
    - Drives can still drop out for good. On TaHoma Switch firmware 2025.6.4, io devices were
      reported `available: false` permanently while commands still worked, eased by 2026.1.3-4,
      and some needed new io keys; nobody tied it to command volume [F217].
  - **SBP-23** **HA shows a drive `unavailable` for three separate reasons** [OVK]:
    - the local API poll failed: not reached (connection error or timeout, logged "Failed to
      connect" at DEBUG) or answered with an error ("Server is unavailable" for a 5xx);
    - the gateway reported itself down (gateway-down event, cleared by gateway-alive or the
      next state event);
    - the gateway reported the drive unavailable (io side, device-unavailable event).
    Only "not reached" depends on how the gateway is addressed (host name or IP). The update
    failures appear in the core log as a failed coordinator update; the two events do not
    [OVK].

  - **SBP-29** **Frost, snow, rain, secured and "my" positions are saved by manufacturer
    procedures, not by commands.**
    - `executeManufacturerProcedure(p1, *p2)` with p1 = `save_anti_frost_position`,
      `save_secured_against_snow_position`, `save_rain_protected_position`,
      `save_secured_position`, `save_my_position` or the matching `delete_*`. None of them takes
      a parameter; only `dead_man_up` / `dead_man_down` take a `duration` [T18].
    - A save stores the drive's current position, not a value: shown for `save_my_position`
      (gateway writes `current_position`) [IOWN]; the same for frost / snow is [ASSUMED]. The
      gateway's own setup flow for the sibling Pergola Box io (`5145655A05`) moves the slats
      first and then saves the frost or snow position, then the temperature threshold [IOWN].
    - No procedure or command switches frost or snow protection on or off or sets the
      threshold, and no state or readable manufacturer data reports the saved positions or the
      threshold. `sensor_based_automatism_configuration` is readable, but its decode is unknown
      [T18].
    - The same list holds procedures that break the drive's setup: `reset_actuator`,
      `invert_rotation`, `save_lower_end_limit` / `save_upper_end_limit`, `double_power_cut`,
      `enter_settings_mode` / `save_settings` [T18]. HA cannot send any of them (SBP-20); only
      the local API can.

## Registers

| ID | Register / path | Decode (type, scale, unit) | Values / range | Access | Evidence |
|---|---|---|---|---|---|
| SBP-6 | `io:PriorityLockOriginatorState` | string enum | `rain`, `user`, `wind`, `temperature`, `timer`, `localUser`, `externalGateway`, `myself`, `SAAC`, `SFC`, `LSC`, `UPS`, `security` [PYO]; raw `unknown` (not in that list) for unnamed sources; omitted when unlocked [F564] | r | [PYO] [T1] |
| SBP-7 | `core:PriorityLockTimerState` | int, s | 0 = no lock [T6]; `7680` held while a lock's cause lasts (SBP-12), then a 900 s countdown to 0 (SBP-13) | r | [T1] [T2] [T4] [T6] [T7] |
| SBP-8 | `io:PriorityLockLevelState` | string enum | `humanProtection`, `environmentProtection`, `userLevel1`, `userLevel2`, `comfortLevel1` … `comfortLevel4`; order and meaning SBP-11; `comfortLevel1` during every lock read on this unit so far (frost, rain) | r, no HA entity | [PYO] [KLF] [T1] [T4] [T18] |
| SBP-9 | `core:CommandLockLevelsState` | list | gateway-side locks set via `addLockLevel` (SBP-16); `[]` during the drive's own locks | r, no HA entity | [PYO] [T1] [T4] [T5] |
| SBP-10 | `core:SlatsOrientationState` | int, % | HA tilt = 100 − value (26 ↔ tilt 74 = slats 90°) [T1]; tilt 0 = slats flat (closed), 100 = 122° stop (SBP-27) [T11]; values outside 0–100 occur during locks (108 [T18]), see SBP-26 | r | [T1] [T5] [T11] [T18] |

- **SBP-26** **The slat position reported while locked is unreliable; trust it only after the
  lock has ended (timer 0) and a later command (a stop counts) forced a report** [T19].
  - Through the whole lock, the 900 s countdown included, the report often keeps the position
    from before the lock while the drive's protection has moved the slats [T19] [T20], or shows
    a value outside 0–100 [T18] [T19].
  - The drive's own protection moves the slats with no command sent (frost lock) [T3].

## Unusable on this unit

| ID | Register / path | Problem | Evidence |
|---|---|---|---|
