# Heating — run statistics from the ehp: open checks

## Overview

Run statistics now come from the ehp's own counters and `ehp/Comp`. Energy and efficiency are
split by `sensor.heating_energy_mode`. All of this is implemented and deployed. Where it lives:
- The mode table and design: design HPB-2.
- Entities and owner decisions: `doc/heating/notes.md` "Energy modes".
- The unit's run behaviour: device VWS-11…13.
- `ehp/Comp` lag against the supply draw: device `interface.md`.
- The return temperature during a hot-water charge: device VWS-12.
The story is in git history (#161-#168, this plan's earlier text).

Left: the cooling check behind the mode table, and one owner cleanup.

Knowledge homes this plan will update:
- Device `behaviour.md`, `cooling.md` and `evidence.md` (VWS-15, VWS-16).
- Design HPB-2 table and Known gaps; notes "Energy modes" (the 30-day line, after step 15).

## Hypotheses

- UNPROVEN: `hvac_action` reads `cooling` (`ehp/Status` hcmode `1`) while the unit cools. It has
  never been seen; the package has only run in the heating season. Fallback signal:
  `uih/CoolingActive`. Settled by step 14.

## Steps

14. [TODO] First cooling period (not before cooling season):
    - Confirm `hvac_action` reads `cooling`. If not, switch the HPB-2 cooling row to
      `uih/CoolingActive` (owner).
    - Log the outdoor temperature, `mc/OtShutdownLimit` and `CoolingStartOffsetHc2` at the first
      cooling start and stop. This settles the release (device VWS-16 [ASSUMED]).
    - Note whether a `TempDesired` change moves the release.
    - Confirm cooling keeps running with heating mode `off` (device VWS-15, design HPB-1 Known
      gaps).
15. [TODO] Owner: delete `sensor.heating_yield_by_mode_active_heating` and `_passive_heating`
    (unavailable) from the UI and from statistics. Not before 30 days after #164 reached the
    system: the 30-day yield sum reads them. Check the `days` attribute of
    `space_heating_yield_30d` first (8.9 on 2026-11-21, so the earliest is about 2026-12-12).
    Then drop the "Rolling 30 days" pre-merge clause from notes "Energy modes".
18. [TODO] Unit questions behind the heating mode (device VWS-17, VWS-6; from HA history and
    reads, no setting changes):
    - The next `off` spell below `mc/OtShutdownLimit` (like 2026-10-16 at about 13 °C): note the
      outdoor value, mode and time program (VWS-17).
    - Does `ehp/Hc1Pump` read on while hcmode is `off`? Recorded Shelly power showed about 83 W
      in `heat` (idle) and about 9 W in `off`, which does not obviously match a pump running while
      `off`; `Hc1Pump` is read now, so this can be checked.
    - Frost protection with mode `off` below 3 °C (VWS-6): does heating follow the room
      temperature, and does it come on once after `uih/FrostOverRideTime` (3 h) or repeat every
      3 h (owner reading, UNPROVEN)?
    - Electrical plan 3 EVU block. Hypothesis (owner, unconfirmed): the block contact is wired;
      the panel shows "Sperrzeit" at some times around lunch. Test: `ebusctl read -f PowerCut`
      (device `registers-ehp.md`) during such a spell and outside it, or poll it for a few days;
      note the menu 1 status text at the same time ("Sperrzeit" there may be compressor timing,
      not EVU). `1` at lunch: wired, times from the device; `0` during a panel Sperrzeit:
      compressor timing. Outside a spell `PowerCut` answers forced reads, `no` on 2026-11-23
      20:20 (device T53); the lunch-time reading is still open. Does a block explain the `off`
      spells?
    - Result (all four): device `protections.md` (T rows).

## Status

- [DONE] Steps 1-12 and 16: implemented, deployed, checked live 2026-11-21.
- [DONE] 17: the hot-water end is settled from statistics (device VWS-13); no valve test needed.
- [TODO] 14 (cooling season)
- [TODO] 15 (owner, earliest about 2026-12-12)
- [TODO] 18 (unit questions on `off`, `Hc1Pump`, frost delay, EVU block)
- [TODO] 13 Close: after 14, 15 and 18, or once the owner agrees to close without the cooling
  check. In that case, note the cooling row as UNPROVEN in design HPB-2.

## Close
13. [TODO] Close: results to device doc, design HPB-2 and notes; story → background; update
    the pointers (design Known gaps, device `behaviour.md` Open questions); delete this plan
    (`doc/KNOWLEDGE.md#K-6`).
