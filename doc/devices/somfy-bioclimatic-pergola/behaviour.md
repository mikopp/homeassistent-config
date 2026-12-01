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
- **SBP-24** **Rain sensor:** the roof has a wired rain sensor [INST] [T12]. On rain it closes
  the slats to flat (tilt 0) and the drives set a rain lock (originator `rain`, course SBP-13)
  [T7] [T12]. The sensor talks Somfy RTS, a one-way protocol, so the close is not reported: the
  next forced report shows the lock but the old slat position, which updates only once the lock
  enters its 900 s countdown (SBP-26) [T12]. That it reacts before a separate weather station:
  [ASSUMED].
- **SBP-27** **Slat travel:** one direction only, flat 0° (closed) → vertical 90° → 122° (32°
  past vertical, the back face then points the other way); 122°–180° is unreachable [T9].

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
