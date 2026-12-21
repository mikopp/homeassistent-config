# Ecowitt WS2900 weather station: behaviour

Only the unit, never HA. Fields are named here, mapped in `interface.md`. Every statement carries
an evidence tag (`.claude/rules/devices.md`).

## States and sequences

### Rain gauge (WH65 tipping bucket)
- **EWS-1** **Tip size about 0.25 mm; the counters show it rounded:** tipping bucket [WSM p.72],
  display resolution 0.1 mm below 1000 mm [WSM p.35]; the tip size is not stated [WSM]. On this
  unit every tip raises the event and daily counters by 0.2 or 0.3 mm, 7 tips = 1.8 mm [T2]. So a
  tip is any rise of a counter, never a fixed step.
- **EWS-2** **Rain rate = rainfall of the last 10 min × 6** [WSM p.25]: one tip shows as 1.2 or
  1.8 mm/h for about 10 min and the rate returns to 0 about 10 min after the last tip [T2].
- **EWS-3** **Counter resets:** the event counter starts with rain and resets to 0 once the last
  24 h hold less than 1 mm and the last hour none [WSM p.25]; consistent here: no reset over 23 h
  dry after 1.8 mm, a reset after a 0.3 mm event [T3]. The daily counter covers the calendar day
  [WSM p.25] and resets at local midnight [T3]. A fall of a counter is a reset, never rain.
- **EWS-4** **Unheated, blind to snow and drizzle:** no heater is named [WSM p.35]. Snow is not
  counted while it falls; it is counted when it melts out of the funnel, here a day later, in
  sunshine, as a few tips [T4]. Light rain that wets a heated rain plate can leave the gauge at 0,
  and the first tip of a rain event can come about 30 min after such a plate reacts [T5].
- A swaying pole can make the bucket tip without rain [WSM p.72].

### Thermo-hygro sensor and barometer
- **EWS-5** **Accuracy (maker):** outdoor temperature ±1 °C, resolution 0.1 °C; outdoor humidity
  10–99 %, ±5 %; rain ±10 %; pressure ±3 hPa, resolution 0.1 hPa, measured in the console
  [WSM p.35]. The outdoor array transmits every 16 s [WSM p.25] [WSM p.35].
- **EWS-6** **Humidity near saturation:** the maker's range ends at 99 % [WSM p.35]; this unit
  reported a flat 98 % for 2 h in rain, in whole percent [T1] [T2]. Do not expect 100 %.

## Control

The station has no lever that a package uses; it only reports.

## Does not work

None tested.

## Open questions

- Whether the gauge counts every snowfall at melt-out or loses most of it (one event: a little
  water from a large snowfall, T4): `plans/pergola-frost-power-off-snow-sensor.md` ("Melt-out").
