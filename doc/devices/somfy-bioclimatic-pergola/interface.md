# Somfy io bioclimatic pergola: interface

How the drives are reached and what they answer. What a drive does with a state is in
`behaviour.md` and `locks.md`. No entity ids.

## Access

- **io-homecontrol → Somfy TaHoma gateway (local API, port 8443, events fetched by polling) →
  Home Assistant Overkiz integration** [T1] [OVK]. Source checks were made at core 2026.11.1
  (pyoverkiz 2.3.2); the live system runs 2026.11.3 [T5].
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

## Registers

| ID | Register / path | Decode (type, scale, unit) | Values / range | Access | Evidence |
|---|---|---|---|---|---|
| SBP-6 | `io:PriorityLockOriginatorState` | string enum | `rain`, `user`, `wind`, `temperature`, `timer`, `localUser`, `externalGateway`, `myself`, `SAAC`, `SFC`, `LSC`, `UPS`, `security` [PYO]; raw `unknown` (not in that list) for unnamed sources; omitted when unlocked [F564] | r | [PYO] [T1] |
| SBP-7 | `core:PriorityLockTimerState` | int, s | 0 = no lock; counts down for finite locks (900 after rain); `7680` = unlimited (SBP-12) | r | [T1] [T2] [T4] |
| SBP-8 | `io:PriorityLockLevelState` | string enum | `humanProtection`, `environmentProtection`, `userLevel1`, `userLevel2`, `comfortLevel1` … `comfortLevel4`; order and meaning SBP-11; `comfortLevel1` during every lock read on this unit so far | r, no HA entity | [PYO] [KLF] [T1] [T4] |
| SBP-9 | `core:CommandLockLevelsState` | list | gateway-side locks set via `addLockLevel` (SBP-16); `[]` during the drive's own locks | r, no HA entity | [PYO] [T1] [T4] [T5] |
| SBP-10 | `core:SlatsOrientationState` | int, % | HA tilt = 100 − value (26 ↔ tilt 74 = slats 90°) | r | [T1] [T5] |

## Unusable on this unit

| ID | Register / path | Problem | Evidence |
|---|---|---|---|
