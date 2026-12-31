# Ecowitt WS2900 weather station: tests on this unit

Each row is cited by a fact in this folder. Numbers are never reused, rows never deleted
(`.claude/rules/devices.md`).

| # | Date | Method | What was seen | Grade |
|---|---|---|---|---|
| T1 | 2026-12-21 | HA device and entity states read via ha-mcp (read-only) | model string `WS2900_V2.02.03`; WH65 battery entity; outdoor T °C 0.1, humidity % integer, absolute pressure hPa 0.1; `last_reported` 2:58–2:59 min apart on every entity, `last_changed` only on a new value; the numbered humidity channels are indoor | OBSERVED |
| T2 | 2026-12-20 | HA history of the rain counters, rain rate and humidity over one rain event | event and daily rain +0.2 or +0.3 mm per tip, 1.8 mm in 7 tips; rain rate steps 1.2 / 1.8 / 3.0 / 4.8 mm/h, back to 0 about 10 min after the last tip; humidity flat at 98 % for 2 h | OBSERVED |
| T3 | 2026-12 | HA history of event and daily rain | over 5 days: event rain 1.8 → 2.0 mm, no reset over 23 h with almost no rain; it had reset between a 0.3 mm event and the next one three days later; daily rain resets at local midnight | OBSERVED |
| T4 | 2026-11 | hourly HA statistics of the gauge during a snowfall (owner: snow lay on the roof for days; official observations nearby: snow only) | gauge silent through the whole snowfall; the next day 0.7 mm in 3 tips over 2 h in sunshine with rising pressure and falling humidity, no precipitation possible | OBSERVED |
| T5 | 2026-12 | HA history of the gauge against the pergola drives' rain lock (heated plate) | three light-rain locks with no tip at all; on two rain events the first tip came about 30 min after the plate's lock | OBSERVED |
| T6 | 2026-12-21 | owner's account of the gauge in snow | snow that settles in the funnel is counted as it melts; after the 2026-11 snowfall the owner took the snow out of the funnel, so the 0.7 mm of T4 is not the snowfall's water | OBSERVED |
