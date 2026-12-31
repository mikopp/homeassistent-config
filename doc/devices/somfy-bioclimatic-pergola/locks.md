# Somfy io bioclimatic pergola: priority locks

Covers the io priority locks of the drives (what a lock reports, how to tell locks apart, level
and timer encoding, what can set, clear or override a lock); indexed by `behaviour.md`. How the
states are read: `interface.md`.

## Reading a lock

- **SBP-1** **A priority lock is active exactly when the lock timer is > 0. The originator only
  names the source when the gateway knows it.**
  - Whenever the originator shows a source (`rain`, `user`), the timer is > 0 [T2].
  - The reverse does not hold. Locks with originator `unknown` and a running or held timer
    happen on this unit [T1] [T4] [T5], and on other Somfy io drives as a frost "hardware lock"
    [F315].
  - So: `unknown` + timer > 0 = locked by a source the gateway cannot name. `unknown` + timer 0
    or no value = no lock (OBSERVED). With no lock this unit reports timer `0` [T6].
  - When no lock is set, the gateway may leave the originator out entirely [F564].
- **SBP-2** **Frost lock on this unit:**
  - originator `unknown`;
  - timer `7680` (unlimited, SBP-12), held and not counting down;
  - level `comfortLevel1`;
  - command lock levels `[]`;
  - both drives identical [T1] [T2] [T5].

  Whether it clears by itself above the frost threshold: `## Open questions`.
- **SBP-13** **Every lock on this unit runs the same course: timer `7680`, held while the cause
  lasts → 900 s countdown once the cause ends → 0, lock lifted** [T7]. Seen for rain, user and
  frost locks. The drive is still locked during the countdown.
  - The 870 s on 2026-11-29 (originator `unknown`, level `comfortLevel1`) was the countdown of
    a lock that had ended about 30 s before. Its start was never seen, because the sensors
    refresh only after a forced report [T4] [T7]. Its source is unknown.
- **SBP-14** **The level does not identify the lock source.** Recorded lock snapshots:

  | Originator | Timer (s) | Level | Drive | Evidence |
  |---|---|---|---|---|
  | `unknown` (frost lock) | 7680 held | `comfortLevel1` | this unit, both drives | [T1] [T5] |
  | `unknown` | 870, counting | `comfortLevel1` | this unit, both drives | [T4] |
  | `rain` | 240, counting | `comfortLevel1` | this unit, both drives | [T18] |
  | `rain` | 840, counting | `comfortLevel1` | this unit, both drives | [T20] |
  | `rain` | 420 | `comfortLevel1` | Velux io skylight with rain sensor | [F109] |
  | `user` | 7680 | `comfortLevel1` | Somfy Sunilus io screen | [F259] |
  | `user` | 7650 | `comfortLevel1` | io roller shutter | [F564] |
  | `wind` | 870 | `comfortLevel1` | io horizontal awning | [F319] |
  | `wind` | 5370 → 630 | `userLevel1` → `comfortLevel1` | io horizontal awning, one log (cloud API) | [F504] |
  | `unknown` (frost) | 30 | `userLevel1` | io drive, "hardware lock around 0 °C" | [F315] |

  - `comfortLevel1` appears for rain, user, wind and frost locks alike, so the originator, not
    the level, tells rain from user from wind [F109] [F259] [F564] [F319].
  - A user lock on *this* unit has not been read yet: `## Open questions`.
  - In the one wind log, the level changed as the timer ran down. That would make the level
    track the phase of the lock rather than its source. One log only, UNPROVEN [F504].

## Level and timer encoding

- **SBP-11** **io priority levels**, highest first. The Overkiz names map to the io priority
  levels PL0-PL7 [PYO] [KLF]:

  | Overkiz name | io | Meaning per the io spec [KLF] |
  |---|---|---|
  | `humanProtection` | PL0 | most secure; disables all levels 0-7 |
  | `environmentProtection` | PL1 | local sensors protecting goods (wind sensor on an awning, rain sensor on a roof window) |
  | `userLevel1` | PL2 | privileged controllers that lock others out |
  | `userLevel2` | PL3 | default level of ordinary controllers (remotes) |
  | `comfortLevel1` | PL4 | "TBD, don't use" |
  | `comfortLevel2` | PL5 | stand-alone automatic controls (sun sensors) |
  | `comfortLevel3` | PL6 | "TBD, don't use" |
  | `comfortLevel4` | PL7 | "TBD, don't use"; the TaHoma gateway sends its own scenarios at this level [IOWN] |

  - An io lock disables individual levels for other controllers. It is not simply "this level
    and everything below" [KLF].
  - What a *reported* level means for blocking is not settled by any source. It could mean
    "only PL4 is locked" or "PL4 and lower are locked". So the drives' `comfortLevel1` contradicts
    the spec's sensor level (PL1) for a sensor lock and cannot be read literally (SBP-14).
- **SBP-12** **Lock time encoding:**
  - seconds = raw × 30 + 30; raw 254 = 7650 s is the longest finite lock; raw 255 = unlimited
    [KLF] [KLFAPI];
  - the gateway reports raw 255 as `7680` (= 255 × 30 + 30), which is held while the lock is
    active [T1] [T2] [T7], and also seen elsewhere [F259]. That the gateway decodes it this way
    is inferred, not documented;
  - the 900 s countdown that ends every lock (SBP-13) is raw 29.

## Setting, clearing and overriding locks

- **SBP-15** **The drive's own locks (frost, rain, wind, user / A-M switch) cannot be removed
  through the Overkiz API. They can only be bypassed with a high-priority execution, and that is
  Cloud-API only.**
  - Overkiz Cloud has `/exec/apply/highPriority` "to force a blocked device" [PYO].
  - The Local API has only `/exec/apply` and rejects an execution mode; Somfy declined to add one
    [SDM] [PYO].
  - Bypassing frost, snow or wind protection is what the maker calls a safety function the user
    is responsible for overriding [REN].
- **SBP-16** **`addLockLevel(p1 level, *p2 duration s)`, `removeLockLevel(p1)` and
  `resetLockLevels()` are gateway-side command locks, reported in `core:CommandLockLevelsState`.**
  - The signature comes from Overkiz reference data [PYO]. The meaning of the integer `p1` is
    undocumented. Without `p2` the lock does not expire [PYO].
  - Overkiz defines the same commands on zigbee devices, which have no io lock level, so they
    act in the gateway, not in the drive [ASSUMED].
  - The list stays `[]` during the drive's own locks [T1] [T4] [T5], so these commands cannot
    clear a frost, rain or user lock [ASSUMED]. Never tested on this unit.
- **SBP-17** **A remote's A/M switch set to Manual** turns off the rain sensor [SOM]. On other
  Somfy io setups it also blocks normal TaHoma / HA executions with failure `PRIORITY_LOCK__USER`,
  while a high-priority execution passes [F142094].
- **SBP-18** **A blocked execution fails with a failure type that names the blocking source**:
  `PRIORITY_LOCK__RAIN`, `__USER`, `__LOCAL_USER`, `__WIND`, `__TIMER`, `__SAAC`, `__SECURITY`,
  … `__UNKNOWN_ERROR` [PYO]. Which one this unit returns during the frost lock: `## Open
  questions`.

## Frost protection

- **SBP-3** **Frost and snow protection (installer configuration, threshold 4 °C [INST]):**
  - When the frost threshold is crossed with the slats closed, the drives move the slats to the
    frost position (installer: "70 %", slats at 90°) [INST]; on a dry night below zero they did
    [T15].
  - It blocks only the TaHoma app's automatic moves (scenarios, sensor rules) and the wired rain
    sensor; manual commands from the app are sent at a different level and pass [INST]. On this
    unit the app moved the slats during the frost lock [T8]. A maker of pergolas on Somfy io
    drives says the opposite (frost position cannot be overruled by remote) [REN] (other
    product); this unit wins.
  - Whether a local API command (HA) passes is not known: `## Open questions`.
  - The installer says the frost lock outranks the rain lock, so the rain sensor does not lock
    the roof while it holds [INST]. This unit does not do that: with rain or snow at 0 to −2 °C,
    below the threshold, the slats closed [T16].
  - Trap: the 4 °C is not the station's air temperature. At station 1.1–3.7 °C the drives set
    no frost lock (timer 0) and did not move closed slats to the frost position; rain there
    gave a plain rain lock (originator `rain`, lifted by itself) [T17]. Frost locks and the
    frost position have been seen only below 0 °C [T15] [T16].
  - Seen: after the cold night of 2026-12-01 the slats reported the 90° position at 03:20 with
    no command from HA [T3].
  - Frost and snow have separate positions on this unit, saved with separate procedures
    (SBP-29, `interface.md`) [T1] [T18]. Nothing the gateway reports shows what is configured:
    on/off per function, positions and threshold are set and read in Somfy Set&Go io
    (installer app) [LVC]. On the sibling Louver Control, frost uses the controller box's own
    temperature sensor and snow combines it with the rain sensor; threshold 0–8 °C (default
    5 °C); positions in % *closed* (default frost position "90 % closed", about 10° open) [LVC].
    Trap: the installer's "70 %" for 90° slats may be on that scale; give values to the
    technician on their scale. Trap: "frost"
    is the dry case only. On sibling Somfy pergola controllers, snow is the rain sensor and the
    temperature combined [SOMF p.25] and has its own snow position; priority frost > snow > wind,
    rain position closed [STB]. Why this unit closed in T16 (snow off, or snow position closed):
    `## Open questions`.

## Open questions

All tracked in `plans/pergola-device-lock.md`:
- the frost lock clears by itself (timer 7680 → 900 → 0, SBP-13);
- the level a user lock reports on this unit (SBP-14);
- whether HA's local API commands are blocked by the frost lock, and with which failure type
  (SBP-18);
- why rain or snow during the frost lock (below 0 °C) closes the slats (snow protection off, or
  snow position closed) and which lock it reports (SBP-3, T16); above 0 °C it is a plain rain
  lock [T17];
- what set the 2026-11-29 lock (SBP-13);
- the configured frost / snow on/off, positions and threshold (Set&Go readout by the
  installer, SBP-3).
