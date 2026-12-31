# Weather (snow sensor): design

Current design of `packages/weather.yaml`. Where this doc and the YAML disagree, the YAML wins:
fix this doc. Section IDs (`WX-1` …) are stable; never renumber, mark retired IDs as gone.
Entity map, thresholds in force, invariants and test facts: `doc/weather/notes.md`.

## WX-1 Purpose and boundaries

Tell whether snow may lie on the closed pergola slats, from sensors that cannot see snow: the
drives' heated rain plate (seen only as the pergola's lock), the station's unheated rain gauge,
and the station's temperature, humidity and pressure.

- Publishes a precipitation type, a wet-bulb temperature, two after-the-fact snow flags (melt-out,
  snow after a lock) and numeric mirrors with statistics. Consumer: the pergola's snow hold (the
  frost power-off feature); it decides, this package only classifies.
- Reads the pergola's derived lock, the two lock timers and originators, the covers' tilt and the
  last slat angle HA sent; writes nothing of the pergola. No pergola entity lives here.
- Out of scope: freezing rain (needs a warm layer aloft, invisible from the ground), forecasts,
  and any movement of the roof.

## WX-2 Components and data flow

```
station T, RH, p ──► wet bulb ──────────────┐
pergola lock + timers ──► rain plate ──┬──► precipitation type (+ code)
                                       ├──► plate-lock tracker ──► snow after lock
station counters ─────────────────────────► melt-out
station rain rate ─────────────────────────┘ (into the type)
```

- **Wet bulb** (state-based): the phase predictor (WX-6).
- **Rain plate** (state-based): wet / ambiguous / dry / unknown from the lock (WX-4).
- **Plate-lock tracker** (trigger-based, memory in attributes): when the plate stopped being wet,
  each lock's start, end, lowest wet bulb, originators and snow minutes, and the closed-roof
  verdict (WX-5).
- **Melt-out** and **snow after lock** (trigger-based binary sensors with a restartable hold).
- **Precipitation type** (trigger-based): one decision per trigger, rendered once into block
  variables, so the enum, its attributes and its numeric code can never disagree.
- **Observation logger** (owner's select + 3 h self-reset): calibration only, nothing reads it
  except its numeric mirror.

## WX-3 Evidence table (decision table in force)

Plate = something falls now (drizzle too); gauge = liquid water reached the funnel; wet bulb =
which phase it most likely has. "Mixed" is sleet in the European sense (rain and snow together);
ice pellets fall in the same band.

| Plate | Gauge | Wet bulb | Type | Reads as |
|---|---|---|---|---|
| wet | any | ≥ rain_above | rain | rain or drizzle |
| wet | any | band | mixed | drizzle or snow (not separable now), sleet, rain with wet snow |
| wet | any | ≤ snow_below | snow | snow (a counting gauge = wet snow melting in the funnel) |
| dry < grace | counting | by band | by band | the tail of real rain |
| not wet ≥ grace | counting | any | none + melt-out | snow melting out of the funnel ("false rain") |
| ambiguous | silent, or counting < grace | any | none | frost lock, or snow during frost: resolved at the lock's end (WX-5) |
| dry | silent | any | none | nothing falls |
| unknown | counting | by band | by band, degraded | gauge and wet bulb only; melt-out not separable |
| unknown | silent | any | none, degraded | snow and drizzle invisible |

Priority (first match): plate wet → melt-out → ambiguous → dry with gauge → dry → unknown with
gauge → unknown. Phase: snow is tested before rain, so swapped thresholds fail towards snow.

- No gauge-silence rule: rain wets the plate well before the first tip (device EWS-4).
- No temperature condition on melt-out: the plate is heated, so anything falling wets it; plate
  not wet + gauge tipping = water not from the sky.
- Drizzle vs snow are separable only by the wet bulb while they fall, and only outside the band;
  afterwards snow melts out of the funnel, drizzle never does.
- Rests on: (device SBP-13), (device SBP-24), (device SBP-25), (device EWS-2), (device EWS-4).

## WX-4 Plate state from the lock

- **wet** = the pergola lock says rain **and** a timer is held above the 900 s countdown. The lock
  alone is not enough: it stays rain through the countdown, when the plate is already dry.
- **ambiguous** = an unnamed (device) lock held: a frost lock and snow during frost look the same
  while it holds. Not counted as falling.
- **dry** = no lock, or any lock in its countdown.
- **unknown** = a user lock (it hides a rain source), an unknown lock value; **unavailable** when a
  lock input is. Consumers treat both as unknown (degraded).
- A rain lock whose originators reset while the timer is held becomes a device lock in the
  pergola (→ doc/pergola/design.md#PG-2.4), so the plate turns ambiguous there and melt-out stays
  possible under the still-closed roof.
- Rests on: (device SBP-1), (device SBP-13), (device SBP-25).

## WX-5 Which lock was the plate: the closed-roof rule

The drive closes the roof (tilt 0) only for its rain plate; a frost lock moves the slats to 90°
or not at all (owner decision, consistent with the device doc). The tilt is stale while a lock
holds, so the verdict waits for the first report after the lock has ended.

Tracker phases: `idle` → `held` (plate wet or ambiguous; unknown keeps a held lock held, gateway
dropouts) → `ended` (verdict window open) → one of:
- `plate`: a cover reports tilt ≤ 5 while HA's last sent angle was not 0°;
- `no_evidence`: HA had itself sent 0° before the lock (the rain path covers that case);
- `not_plate`: HA sends a new angle (later tilts are HA's) or the window times out.

A lock that resumes inside the window continues the same lock. A `plate` verdict with the lowest
wet bulb during the lock ≤ rain_above sets snow-after-lock. The pergola's frost park waits for
the unlock before its snow check, so the flag arrives in time.
Rests on: (device SBP-24), (device SBP-26).

## WX-6 Wet bulb

- Psychrometric equation solved for Tw: `e_s(Tw) − γ·p·(T − Tw) = RH/100 · e_s(T)`, Magnus over
  water at all temperatures (station RH is defined over water; the threshold studies use it),
  γ = 6.62e-4 K⁻¹ (inside WMO's Assmann range), p = station (absolute) pressure.
- Bisection on [T − 30, T], 25 steps (≈ 1e-6 K): the left side rises with Tw, so one root.
- Identities a change must keep: Tw = T at RH 100; Tw falls with RH; a Python port of the same
  equation agrees to 0.05 K; Stull (2011) is a coarse oracle only (0.15–0.6 K colder near 0 °C
  and below sea-level pressure).
- Error budget: the temperature spec (±1 °C) dominates, about ±1 K of Tw; RH ±5 % adds about
  ±0.3 K near saturation (device EWS-5).

## WX-7 Thresholds: why these values

- Two owner-tunable thresholds split the wet bulb into snow / mixed / rain; mixed counts as snow
  for the consumer (owner decision). No hysteresis: the consumer latches, so flapping can only
  set it early (safe side).
- snow_below at the literature's 50 % snow point over land (Tw ≈ 0.5–1.0 °C; Jennings 2018,
  Sims & Liu 2015; mixed phase common at Tw 0–2 °C).
- rain_above just below the wet bulb of locally observed light-rain locks, with an RH margin.
  The wet bulb cannot separate light rain from a light non-accumulating mix at the same value; the
  snow hold guards against snow lying on the slats, so missing a mix that melts on contact is the
  accepted cost (owner decision). If false holds stay frequent, lower rain_above before raising
  snow_below.
- Melt-out grace: longer than the plate's report delay plus the funnel's last drip after real
  rain, and long enough that late drizzle tips (one per 50–150 min at the gauge's tip size) are
  not called melt-out. Hold: restarted per dry-plate tip, so a slow melt keeps it on.
- Values and their grade: note "Owner values".

## WX-8 Interfaces

- Type: enum none / rain / mixed / snow; unavailable while the wet bulb or the rain rate is. The
  consumer reads only the type and the two flags.
- Numeric mirrors (statistics, for backtests beyond the recorder): one scale, 0 nothing,
  1 drizzle (owner log only), 2 rain, 3 mixed / sleet, 4 snow; plate code 0 dry, 1 wet,
  2 ambiguous, 3 dry within 1 h after a lock confirmed as the plate.
- Snow-after-lock carries the lock's snow minutes (held minutes with Tw ≤ rain_above) for the
  consumer's snow-minutes count.

## WX-9 Decisions and trade-offs

- Wet bulb, not air temperature: falling snow cools itself by evaporation and can reach the
  ground at air +3–4 °C in dry air while Tw stays near 0 °C. Psychrometric solve chosen over the
  Stull fit (pressure-aware, no RH range limit; owner decision).
- Fail-safe direction: an unresolvable case (drizzle or snow in the band, unknown plate) is
  classed so that the roof does not move; a false snow only means "don't move".
- No humidity gate: snow near 0 °C is often near saturation, the same as fog and frost on the
  plate.
- Thresholds have no fallback: an unset helper is a visible configuration error, not a silent
  default.
- Lock memory in the tracker's own attributes rather than sibling sensors: one entity holds the
  whole lock, restored after a restart. Rests on the trigger-entity read-back (ha-templates skill).
- Lowest wet bulb and snow minutes are sampled on the tracker's triggers (minute tick, plate,
  tilt, command): a dip shorter than a minute is not kept; harmless at the station's push
  cadence (device EWS-7).

## WX-10 Known gaps and accepted risks

All UNPROVEN until a field event agrees with the owner's log or account:
`plans/pergola-frost-power-off-snow-sensor.md`.
- Thresholds and melt-out timing are from literature, one local snowfall and engineering
  judgement.
- That the heated plate wets on dry snow at low temperature (it may not).
- That a snow lock under frost reports an unnamed lock and closes the roof (the closed-roof rule
  is the backstop for it).
- The tracker's verdict window may close before a report arrives after a long gateway dropout
  (then `not_plate`: a missed snow flag).

## WX-11 Extension points

- A new input to the type: add it to the type's triggers and one row to WX-3; keep the priority
  order total and the unknown rows degraded.
- A new consumer reads the type, the two flags or the codes, never the tracker's attributes
  directly (they are its memory, not a contract), except the snow minutes on snow-after-lock.
- A new class needs a new code on the shared scale and a matching logger option.
