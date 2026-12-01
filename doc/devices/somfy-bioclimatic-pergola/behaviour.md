# Somfy io bioclimatic pergola: behaviour

What the drives do, independent of HA. Lock and slat states as delivered: `interface.md`.

## Parts

- `locks.md`: read before reasoning about a lock (rain, user, frost, unnamed), the lock level
  or timer, or anything that would set, clear or override a lock (SBP-1 … SBP-3, SBP-11 …
  SBP-18).

## States

- **Locks:** a lock is active when its timer is > 0. The originator names rain or user, and
  shows `unknown` for frost and other unnamed sources (SBP-1, `locks.md`).
- **Frost protection:** installer-configured; it moves closed slats to 90° and holds an unlimited
  lock (SBP-2, SBP-3, `locks.md`).
- **SBP-24** **Rain sensor:** the roof has a rain sensor wired to the drives [INST]. Rain makes
  the drives set a rain lock (originator `rain`, course SBP-13) [T7] and close the slats
  [ASSUMED]; this reacts before a separate weather station does [ASSUMED].
- **SBP-27** **Slat travel:** one direction only, flat 0° (closed) → vertical 90° → 122° (32°
  past vertical, the back face then points the other way); 122°–180° is unreachable [ASSUMED].

## Control

- **SBP-25** **Lock and timer changes are not pushed. A movement or stop command makes the drive
  report its current slat and lock state** [T7]. The gateway reads the lock on startup, after
  each command, and hourly while a lock is active [IOWN].
- Whether a move is refused while locked depends on the lock and the sender: TaHoma app moves
  pass the frost lock [T8]; for local API commands it is unknown (SBP-3, SBP-18, `locks.md`).
- **SBP-28** **The slat response is not linear:** the drive barely moves for small angle steps
  near flat (below about 20°) and overshoots slightly above vertical [ASSUMED].
- A drive lock cannot be removed through the Overkiz API, only bypassed from the cloud
  (SBP-15, `locks.md`).

## Does not work

- Nothing tested yet.

## Open questions

- See `locks.md` `## Open questions` (all in `plans/pergola-device-lock.md`).
- SBP-24, SBP-27, SBP-28 (and the SBP-10 scale end points): owner confirmation as T rows
  (`plans/pergola-device-lock.md` step 9).
