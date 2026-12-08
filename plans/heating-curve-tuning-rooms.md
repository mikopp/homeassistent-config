Master: plans/heating-curve-tuning.md

# Heating curve tuning, owner facts per room

Overview: owner facts about the bedroom, Kilian, the living room and the house geometry. The
office, bathroom, extract-air, area-weight and VR 90 facts stay in the master.

Dependencies: none; the open steps and the binding decisions stay in the master.

## Design approach

No design change. This sub-plan holds reference material of the master, moved unchanged; the
master's Judging rules and invariants apply.

## Steps

### Owner facts per room (2026-11-28 unless dated)

- **Bedroom, Kilian:** valves throttled a little on purpose (wanted cooler); south: the house
  automation lets the sun in but prevents overheating; both rise 0.4–0.8 K at night (judge on
  08–20 h). Occupancy (owner, 12-08): Kilian to bed ≈ 21:00 after bathroom use, people often in
  the bedroom after 22:00, everyone up 07–08 (later on weekends and holidays); no window opened
  in the morning. The bedroom sensor was moved to a neutral spot on or before 2026-11-21.
- **Living room:** large, often occupied, electronics: internal gains. It stands for the whole
  ground floor (kitchen, dining). Sun overheating on sunny days is accepted. Last year's
  balancing throttles the ground floor a bit so the upper floor gets more flow.
- **House geometry (owner, 12-05):** ground floor ≈ 75 m², living + dining one open space of
  ≈ 60 m²; upper floor ≈ 75 m²: bedroom ≈ 24, Kilian ≈ 14, office ≈ 15, bathroom ≈ 15, plus
  corridor. An open staircase in the north joins both floors and also reaches the basement
  (walls and a door there, but the stair is noticeably cooler at the bottom). Whether the open
  stair is a net heat gain for the upper floor (warm air rising from the ground floor) or a loss
  (cool air from the basement stair) is OPEN (3.1a).

## Knowledge homes

- `doc/heating/notes.md` "Owner-side configuration": room targets (as the master).

## Status

- [DONE] Reference only; open: staircase gain/loss (3.1a in the master).
- [TODO] Close

## Close

- [TODO] Close: with the master (`doc/KNOWLEDGE.md#K-6`): distil confirmed facts into the homes
  above, tick this sub-plan off in `plans/heating-curve-tuning.md`, then delete this file.
