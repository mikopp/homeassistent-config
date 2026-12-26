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
  lock (SBP-2, SBP-3, `locks.md`). Rain or snow below the frost threshold still closes the slats
  (SBP-3).
- **SBP-24** **Rain sensor:** wired directly to the motor, no radio link [INST] [T14]. On rain
  it closes the slats to flat (tilt 0) and the drives set a rain lock (originator `rain`, course
  SBP-13) [T7] [T12]. Nothing of this is reported until a command (a stop counts) forces a report
  (SBP-25) [T14]; that report shows the lock but not the closed slats: the position is trustworthy only after
  the lock has ended and a later command forced a report (SBP-26) [T19]. It is a heated capacitive plate that reacts on the
  first drop, so it locks before a volume-based rain gauge (which needs a minimum amount of rain
  to register) reports anything, or for light rain while the gauge reports none at all [T13] [T17].
  When the lock lifts, the slats stay closed: the drive does not reopen them [T17].
- **SBP-27** **Slat travel:** one direction only, flat 0° (closed) → vertical 90° → 122° (32°
  past vertical, the back face then points the other way); 122°–180° is unreachable [T9].
- **SBP-30** **Slat profile and opening direction:** the slat ends interlock. East end: a hook
  open downward (leg 2.7–2.8 cm) that rests on the floor of the neighbour's U when closed; west
  end: a U open upward (leg 3.2–3.3 cm) with a rubber seal in it pointing up, partly uncovered on
  top as a rain channel. Opening raises the east edge; the top face turns to look west [T21].

## Control

- **SBP-25** **Lock and timer changes are not pushed. A movement or stop command makes the drive
  report its current slat and lock state** [T7]. The gateway reads the lock on startup, after
  each command, and hourly while a lock is active [IOWN].
- Whether a move is refused while locked depends on the lock and the sender: TaHoma app moves
  pass the frost lock [T8]; for local API commands it is unknown (SBP-3, SBP-18, `locks.md`).
- **SBP-28** **The slat response is not linear:** the drive barely moves for small angle steps
  near flat (below about 20°) and overshoots slightly above vertical [T10].
- A drive lock cannot be removed through the Overkiz API, only bypassed from the cloud
  (SBP-15, `locks.md`).

## Does not work

- Nothing tested yet.

## Open questions

- See `locks.md` `## Open questions` (all in `plans/pergola-device-lock.md`).
