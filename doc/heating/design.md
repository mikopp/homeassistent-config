# heating: design

Current decision tables of `packages/heating.yaml`. Read on demand; the rules an agent
must know before editing are in `doc/heating/notes.md` (auto-loaded). IDs are stable:
never renumber, mark retired IDs as gone.

## HPB-1 Mode law (comfort control)

Implemented by `sensor.heating_wanted_operating_mode`, written to `mc/OperatingMode` by
`automation.heating_comfort_control` (armed by its own switch, still disarmed). HA writes no
setpoint: `mc/TempDesired` is the owner's by hand. First matching row wins (owner):

| # | Indicator | Loxone `warm_enough` | `mc/OperatingMode` |
|---|---|---|---|
| 1 | `unknown` / `unavailable` | — | unchanged |
| 2 | `passive_cooling` / `active_cooling` | — | **`off`** |
| 3 | `active_heating` / `neutral` | on (warm) | **`off`** |
| 4 | `active_heating` / `neutral` | off / `unknown` / `unavailable` / silent 24 h | **`on`** |

- The mode is only `on` or `off`, never `auto`/`low`: the unit's time program is ignored and
  Loxone owns the schedule through `warm_enough`. A lost signal heats, never stops (owner).
- Gate: while `input_boolean.victron_outage_shedding_active` (`packages/victron.yaml`) is on, nothing
  is written, so the mode writer cannot undo a shed mode; the law is evaluated again when it goes
  off. Nothing sets the latch yet (`plans/victron-outage-load-shedding.md`).
- `mc/TempDesiredLow` is not an input (the unit's frost floor): below 3 °C outdoor `off` still
  heats towards it. Rests on: (device VWS-6)
- Every mode change respects the 30 min hold (longer than the unit's minimum time between
  compressor starts); a change inside the hold applies when it ends. Rests on: (device VWS-10)
- Row 2 writes `off` in the cooling season: the heating mode is its own register, separate from
  the cooling setting, so `off` is expected not to disturb cooling (untested: Known gaps).
  Rests on: (device VWS-15)
- The row order matches `sensor.heating_control_state` (cooling → off-season → … → warm
  enough → heating).
- Spec of `tests/ha/test_heating_comfort.py` (rows 1-4 as a table).

## HPB-2 Energy modes

`sensor.heating_energy_mode` (owner-defined, first match wins):

| Condition | Mode | Counts as |
|---|---|---|
| `ehp/Comp` on, `hvac_action` = `water` | `water_heating` | hot water |
| `ehp/Comp` on | `active_heating` | heating |
| `ehp/Hc1Pump` on, `hvac_action` = `water` | `water_heating` (hot-water run-on) | hot water |
| `ehp/Hc1Pump` on, `hvac_action` = `cooling` | `cooling` | cooling: no yield, no SPF |
| `ehp/Hc1Pump` on | `passive_heating` | heating |
| otherwise | `off` | standby |

- The hot-water run-on row has not fired in the charge ends checked: hcmode leaves `water`
  before the compressor stops, and the tail runs at heating power into the heating circuit, so
  `active_heating` books it, the right bucket. Rests on: (device VWS-13)
- The geoTHERM cools passively only: the compressor never runs for cooling, so checking
  the compressor first is safe. Rests on: (device VWS-14)
- Cooling is `hvac_action` (what the machine does now), not `binary_sensor.heating_cooling_active`
  (which also fires on a mere need or request; the interlock keeps that wider OR). hcmode is
  not the compressor state, hence `ehp/Comp` first. Rests on: (device VWS-1, VWS-32)
- Yield buckets: `active_heating` and `passive_heating` share `space_heating` because
  `ehp/YieldTotal` (the only yield register) steps in whole kWh at the slowest poll, so an active
  cycle's last kWh often arrives after the switch to the passive cycle. `cooling`/`off` yield
  should stay 0; growth there shows misbooking at the other mode boundaries. Rests on: (device
  VWS-29)
- Efficiency = SPF H4 = (environmental yield + electricity) ÷ electricity: `YieldTotal` is the
  heat taken from the ground, not delivered heat, and the Shelly clamp meters the whole unit
  (compressor, brine and heating pumps, controls, standby, hot water), hence boundary H4. Space
  heating = (`space_heating` yield + active + passive electricity) ÷ that electricity; hot water
  likewise with the water bucket; combined over all modes. An estimate (±~10 %): the unit has no
  brine flow meter, and yield + electricity slightly overstates delivered heat (standby and case
  losses never reach the water). Rolling 30 days = from the 30-day sums of long-term
  statistics, never a mean of daily ratios; `unknown` below 10 kWh electricity (a whole-kWh
  yield step then moves it ≤ 2.5 %). The numerator also counts the brine pump and controls
  electricity (≈ 80 W while the compressor runs, ≈ 10 W in the passive cycle), which never reaches
  the water; the heating pump's heat does and stays (owner). That overstates the SPF by ≈ 1 %,
  inside the yield uncertainty, so it is not corrected (owner). Rests on: (device VWS-29, VWS-1)

## Known gaps

- HPB-1 row 2: that heating mode `off` leaves cooling running is untested (device VWS-15);
  settling it: `plans/heating-cycling-from-ehp.md` step 14.

## HPB-3 Rejected: PV slab boost (owner decision)

Rejected: over-charging the underfloor slab at midday from PV surplus (raised flow setpoint,
mode `on` against a warm room) so the house coasts through the evening. It was built as a
decision layer plus the mode/setpoint writer, never armed, and removed with the `TempDesired`
writer. The owner tunes `mc/TempDesired` by hand. Reasons (OBSERVED = measured in 2026 data;
ESTIMATE = calculation or climate normal):
- Nov–Jan: the battery never filled in Nov 2026 and took nearly all PV left after the house load
  (OBSERVED), so surplus goes to the battery; a boost would only save its round-trip loss, about
  20 % of the moved energy (ESTIMATE).
- The EV takes as much as the heat pump (Nov 2026: EV 309 kWh, heat pump 318 kWh, OBSERVED) and
  competes for the same surplus.
- Usable surplus with a full battery: about 8–15 shoulder-month days a year (ESTIMATE), exactly
  when an over-charged, responsive slab overheats the rooms (OBSERVED: +1–2 K flow raised rooms
  0.3–0.9 K overnight).
- Gain about 10–20 €/year (ESTIMATE) against a mode/setpoint writer over ebus.
- Hot water already runs at midday when there is enough PV (owner).
- Climatology Kremsmünster 1991–2020: Nov–Jan about 48–56 sun hours a month, 1–1.5 clear days,
  6–8 fog days (ESTIMATE, normals, not this house).
Cost accepted: no PV-driven heating shift; comfort relies on the heating curve and the hand
setpoint (`plans/heating-curve-tuning.md`). Revisit only if tariffs or storage change the value of
a shifted kWh.
