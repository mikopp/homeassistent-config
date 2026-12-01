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

## Control

- A movement or stop command makes the drive report its current slat and lock state. Lock and
  timer changes are not pushed by themselves. The gateway reads the lock on startup, after each
  command, and hourly while a lock is active [IOWN]. The current home of the "not pushed"
  observation is `doc/pergola/design.md#PG-2.4`; it moves here in `plans/pergola-device-lock.md`
  step 9.
- A drive lock cannot be removed through the Overkiz API, only bypassed from the cloud
  (SBP-15, `locks.md`).

## Does not work

- Nothing tested yet.

## Open questions

- See `locks.md` `## Open questions` (all in `plans/pergola-device-lock.md`).
