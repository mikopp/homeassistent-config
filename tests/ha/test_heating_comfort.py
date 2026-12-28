"""Comfort control (packages/heating.yaml), in-process.

`automation.heating_comfort_control` writes `ebusd/mc/OperatingMode/set` (names `on`/`off`) from
`sensor.heating_wanted_operating_mode` and nothing else; `doc/heating/design.md#HPB-1` rows 1-4
are the spec. It never writes `ebusd/mc/TempDesired/set`.

How the inputs get in (real broker; the assertions read what HA published to it):
- the read-backs (`mc/OperatingMode`, `mc/TempDesired`), `ehp/Status`
  (ebusd online) and `loxone/heating/warm_enough` go over the broker;
- the season is the REAL indicator, driven by the seeded 48h outdoor mean (as in
  test_heating.py).

The table arms the master switch LAST in each case, so the automation sees only the final inputs
and the writes of that one evaluation are asserted. A fence message published by HA itself after
the arming proves "no write" (one client publishes in order).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import pytest
from homeassistant.core import HomeAssistant

from conftest import (
    Broker,
    Clock,
    SeedValue,
    mqtt_sync,
    publish,
    seed,
    wait_subscribed,
)

_C = {"unit_of_measurement": "°C", "device_class": "temperature"}
_MEAN = "sensor.wheatherstation_outdoor_temperature_48h_mean"
_INDICATOR = "sensor.heating_cooling_indicator"
_WARM = "binary_sensor.loxone_heating_heating_loxone_warm_enough"
_MASTER = "input_boolean.heating_comfort_control_enabled"
_LATCH = "input_boolean.victron_outage_shedding_active"
_STAMP = "input_datetime.heating_mode_last_written"
_WANTED = "sensor.heating_wanted_operating_mode"
_MODE_SET = "ebusd/mc/OperatingMode/set"
_STATUS = "ebusd/ehp/Status"
_INPUT_TOPICS = (_STATUS, "ebusd/mc/OperatingMode", "ebusd/mc/TempDesired",
                 "loxone/heating/warm_enough")

# 48h mean → season (thresholds 12 / 16 / 20 from the baseline); `None` makes the indicator unknown.
_SEASON = {"neutral": 14.0, "active_heating": 8.0, "active_cooling": 22.0,
           "passive_cooling": 18.0}


def _mean(value: float | None) -> dict[str, SeedValue]:
    """Seed of the 48h mean; None seeds `unavailable` (indicator unavailable: row 1)."""
    return {_MEAN: ("unavailable", {}) if value is None else (str(value), _C)}


async def _season(hass: HomeAssistant, season: str | None) -> None:
    """Drive the real indicator to `season` (via neutral first, as its hysteresis needs)."""
    await seed(hass, _mean(14.0))
    if season is None:
        await seed(hass, _mean(None))
        return
    await seed(hass, _mean(_SEASON[season]))
    assert hass.states.get(_INDICATOR).state == season, (
        f"indicator is {hass.states.get(_INDICATOR).state}, wanted {season}")


# Helper values the season needs (production values; no baseline).
_HELPERS = {
    "input_number.heating_indicator_heating_below": 12,
    "input_number.heating_indicator_passive_cooling_above": 16,
    "input_number.heating_indicator_active_cooling_above": 20,
}


async def _helpers(hass: HomeAssistant) -> None:
    """Set the helpers the season reads."""
    for eid, value in _HELPERS.items():
        await _call(hass, "input_number", "set_value", entity_id=eid, value=value)


async def _call(hass: HomeAssistant, domain: str, action: str, **data: Any) -> None:
    await hass.services.async_call(domain, action, data, blocking=True)


async def _master(hass: HomeAssistant, on: bool) -> None:
    await _call(hass, "input_boolean", "turn_on" if on else "turn_off", entity_id=_MASTER)


async def _end_hold(hass: HomeAssistant) -> None:
    """Make the mode hold over (stamp back to 1970)."""
    await _call(hass, "input_datetime", "set_datetime", entity_id=_STAMP, timestamp=0)


async def _inputs(hass: HomeAssistant, broker: Broker, *, status: bool = True,
                  mode: str = "low", temp: str = "21.0", warm: str | None = "OFF") -> None:
    """Publish the ebusd read-backs, ebusd liveness and the Loxone flag; wait until handled."""
    if status:
        await publish(hass, broker, _STATUS, "25.2;1.5;1.2;heat;0a01")
    await publish(hass, broker, "ebusd/mc/OperatingMode", mode)
    await publish(hass, broker, "ebusd/mc/TempDesired", temp)
    if warm is not None:
        await publish(hass, broker, "loxone/heating/warm_enough", warm)
    await mqtt_sync(hass, broker)


async def _fence(hass: HomeAssistant, broker: Broker, index: int) -> list[tuple[str, str]]:
    """Every `/set` HA published since `index`, after a fence from the same MQTT client."""
    n = hass.data["fence"] = hass.data.get("fence", 0) + 1
    await hass.async_block_till_done()
    await _call(hass, "mqtt", "publish", topic="test/fence", payload=str(n))
    await hass.async_add_executor_job(broker.wait_received, "test/fence", str(n), index)
    return [(t, p) for t, p in broker.received[index:] if t.endswith("/set")]


@dataclass
class Case:
    """One control-law case: inputs, expected wanted mode, expected `/set` writes in order."""

    name: str
    season: str | None
    wanted: str
    writes: list[tuple[str, str]]
    warm: str | None = "OFF"
    mode: str = "low"
    temp: str = "21.0"
    armed: bool = True


# Read-backs are chosen so every case differs from wanted unless it is an idempotence case. The
# TempDesired read-back always differs from any plausible setpoint: it must never be written.
_CASES = [
    Case("row1_indicator_unknown_writes_nothing", None, "unavailable", [],
         mode="low", temp="30.0"),
    Case("row2_passive_cooling_off", "passive_cooling", "off",
         [(_MODE_SET, "off")], mode="on", temp="22.0", warm="ON"),
    Case("row2_active_cooling_off", "active_cooling", "off",
         [(_MODE_SET, "off")], mode="on", temp="22.0", warm="OFF"),
    Case("row3_active_heating_warm_enough_off", "active_heating", "off",
         [(_MODE_SET, "off")], warm="ON", mode="on", temp="23.5"),
    Case("row4_active_heating_not_warm_enough_on", "active_heating", "on",
         [(_MODE_SET, "on")], warm="OFF", mode="off"),
    Case("row3_neutral_warm_enough_off", "neutral", "off",
         [(_MODE_SET, "off")], warm="ON", mode="on", temp="22.0"),
    Case("row4_neutral_not_warm_enough_on", "neutral", "on",
         [(_MODE_SET, "on")], warm="OFF", mode="off"),
    Case("warm_enough_never_seen_heats", "neutral", "on",
         [(_MODE_SET, "on")], warm=None, mode="off"),
    Case("setpoint_differs_alone_writes_nothing", "neutral", "on",
         [], warm="OFF", mode="on", temp="23.5"),
    Case("idempotent_raw_enum_read_back_writes_nothing", "neutral", "on",
         [], warm="OFF", mode="1", temp="22.0"),
    Case("idempotent_off_writes_nothing", "neutral", "off",
         [], warm="ON", mode="off", temp="22.04"),
    Case("master_switch_off_writes_nothing", "neutral", "on", [], warm="OFF", mode="off",
         temp="30.0", armed=False),
]


async def test_comfort_control_table(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """Rows 1-4 of the control law, the master switch and idempotence, one HA, one assert.

    Also: not one message to `mc/TempDesired/set` in the whole run (the setpoint writer is gone).
    """
    await _helpers(ha)
    await wait_subscribed(ha, broker, *_INPUT_TOPICS)
    failures: list[str] = []
    start = len(broker.received)
    for case in _CASES:
        await _master(ha, False)
        await _end_hold(ha)
        await _season(ha, case.season)
        await _inputs(ha, broker, mode=case.mode, temp=case.temp, warm=case.warm)
        got_wanted = ha.states.get(_WANTED).state
        if got_wanted != case.wanted:
            failures.append(f"{case.name}: wanted mode {got_wanted!r}, want {case.wanted!r}")
        index = len(broker.received)
        if case.armed:
            await _master(ha, True)
        else:
            # Disarmed: poke every trigger input that moves; still nothing may be written.
            await _inputs(ha, broker, mode=case.mode, temp="30.5", warm=case.warm)
        got = await _fence(ha, broker, index)
        if got != case.writes:
            failures.append(f"{case.name}: wrote {got}, want {case.writes}")
    temp_writes = [(t, p) for t, p in broker.received[start:] if t.startswith("ebusd/mc/TempDesired")
                   and t.endswith("/set")]
    assert not temp_writes, f"mc/TempDesired was written: {temp_writes}"
    assert not failures, f"{len(failures)} comfort check(s) failed:\n" + "\n".join(failures)


async def test_warm_enough_unknown_or_unavailable_heats_never_writes_temp(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """A `warm_enough` that is unknown or unavailable is "not warm enough": wanted `on`, written."""
    await _helpers(ha)
    await wait_subscribed(ha, broker, *_INPUT_TOPICS)
    await _season(ha, "neutral")
    failures: list[str] = []
    for state in ("unknown", "unavailable"):
        await _master(ha, False)
        await _end_hold(ha)
        # A real warm-enough first (wanted off), then the entity loses its value.
        await _inputs(ha, broker, mode="off", temp="22.0", warm="OFF")
        await _inputs(ha, broker, mode="off", temp="22.0", warm="ON")
        if ha.states.get(_WANTED).state != "off":
            failures.append(f"{state}: warm enough did not give off")
        await seed(ha, {_WARM: (state, {})})
        if ha.states.get(_WANTED).state != "on":
            failures.append(f"{state}: wanted {ha.states.get(_WANTED).state!r}, want 'on'")
        index = len(broker.received)
        await _master(ha, True)
        got = await _fence(ha, broker, index)
        if got != [(_MODE_SET, "on")]:
            failures.append(f"{state}: wrote {got}, want the mode on")
    assert not failures, "\n".join(failures)


async def test_no_write_while_ebusd_offline(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """Armed and different from wanted, but ebusd is offline: nothing; back online: it writes."""
    await _helpers(ha)
    await wait_subscribed(ha, broker, *_INPUT_TOPICS)
    await _season(ha, "neutral")
    await _inputs(ha, broker, mode="off", temp="21.0", warm="OFF")  # wanted on
    # ehp/Status is not republished: online = last update < 900 s ago.
    await clock.advance(timedelta(minutes=16))
    assert ha.states.get("binary_sensor.heating_ebusd_online").state == "off"
    await _end_hold(ha)
    index = len(broker.received)
    await _master(ha, True)
    assert await _fence(ha, broker, index) == [], "wrote while ebusd was offline"
    # ebusd is back (a fresh status): the online trigger evaluates again and the writes follow.
    await _inputs(ha, broker, mode="off", temp="21.0", warm=None)
    assert await _fence(ha, broker, index) == [(_MODE_SET, "on")]


@pytest.mark.package("victron")
async def test_no_write_while_outage_latch_on(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """Outage latch on: no write although armed and different from wanted; latch off: it writes.

    The latch is the real helper of packages/victron.yaml. Only the latch changes before the final
    write, so that write also proves the latch is a trigger.
    """
    await _helpers(ha)
    await wait_subscribed(ha, broker, *_INPUT_TOPICS)
    await _season(ha, "neutral")
    await _inputs(ha, broker, mode="off", temp="21.0", warm="OFF")  # wanted on
    await _end_hold(ha)
    await _call(ha, "input_boolean", "turn_on", entity_id=_LATCH)
    index = len(broker.received)
    await _master(ha, True)
    assert await _fence(ha, broker, index) == [], "wrote on arming while the latch was on"
    # A moving read-back evaluates again: still nothing.
    await _inputs(ha, broker, mode="low", temp="21.0", warm="OFF")
    await _inputs(ha, broker, mode="off", temp="21.0", warm="OFF")
    assert await _fence(ha, broker, index) == [], "wrote on a read-back while the latch was on"
    assert (ha.states.get(_WANTED).state, ha.states.get(_LATCH).state) == ("on", "on")
    await _call(ha, "input_boolean", "turn_off", entity_id=_LATCH)
    assert await _fence(ha, broker, index) == [(_MODE_SET, "on")], "latch off did not write"


async def test_mode_hold_defers_change(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """One mode change per 30 min: a change inside the hold waits for its end.

    Neutral, not warm enough: on. Loxone says warm enough: off is wanted, but the write of `on`
    just happened, so `off` waits until the hold ends.
    """
    await _helpers(ha)
    await wait_subscribed(ha, broker, *_INPUT_TOPICS)
    await _season(ha, "neutral")
    await _inputs(ha, broker, mode="off", temp="21.0", warm="OFF")
    await _end_hold(ha)
    await clock.align()

    async def refresh() -> None:
        """ebusd keeps publishing its status (online window 900 s)."""
        await publish(ha, broker, _STATUS, "25.2;1.5;1.2;heat;0a01")
        await mqtt_sync(ha, broker)

    index = len(broker.received)
    await _master(ha, True)
    assert await _fence(ha, broker, index) == [(_MODE_SET, "on")]
    # The machine echoes the write; Loxone then reports warm enough (off wanted).
    await _inputs(ha, broker, mode="on", temp="22.0", warm="ON")
    assert ha.states.get(_WANTED).state == "off"

    index = len(broker.received)
    await clock.hold(29 * 60, refresh)
    assert await _fence(ha, broker, index) == [], "mode written inside the hold"
    await clock.hold(2 * 60, refresh)
    assert await _fence(ha, broker, index) == [(_MODE_SET, "off")], "deferred change not applied"
    # A fresh hold started: the next change waits again.
    await _inputs(ha, broker, mode="off", temp="23.0", warm="OFF")
    index = len(broker.received)
    await clock.hold(5 * 60, refresh)
    assert await _fence(ha, broker, index) == [], "second mode change inside the new hold"


async def test_loxone_silent_24h_counts_as_not_warm_enough(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """Warm enough sets `off`; 24 h without any Loxone message gives `on` (expire_after).

    Loxone re-sends the same payload every hour; an identical message must restart the expiry.
    """
    await _helpers(ha)
    await wait_subscribed(ha, broker, *_INPUT_TOPICS)
    await _call(ha, "automation", "turn_off", entity_id="automation.heating_comfort_control")
    await _season(ha, "neutral")
    online = "binary_sensor.heating_loxone_online"
    await _inputs(ha, broker, warm="ON")
    assert ha.states.get(_WANTED).state == "off"
    await clock.advance(timedelta(hours=23, minutes=58))
    assert ha.states.get(online).state == "on"
    # The same payload again (the hourly re-send): the state does not change, the expiry restarts.
    await _inputs(ha, broker, warm="ON", status=False)
    await clock.advance(timedelta(minutes=3))
    assert ha.states.get(online).state == "on", "an identical re-sent payload must keep Loxone online"
    assert ha.states.get(_WANTED).state == "off"
    # Then silence: 24 h after the last (identical) message.
    await clock.advance(timedelta(hours=23, minutes=56))
    assert ha.states.get(online).state == "on"
    await clock.advance(timedelta(minutes=3))
    assert ha.states.get(_WARM).state == "unavailable"
    assert ha.states.get(online).state == "off"
    assert ha.states.get(_WANTED).state == "on"
    # Loxone speaks again with a different payload: warm enough is honoured again.
    await _inputs(ha, broker, warm="OFF", status=False)
    await _inputs(ha, broker, warm="ON", status=False)
    assert ha.states.get(_WANTED).state == "off"


async def test_hold_ends_while_disarmed_then_arming_applies_it(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """A change deferred by the hold is not lost when the hold ends with the switch off."""
    await _helpers(ha)
    await wait_subscribed(ha, broker, *_INPUT_TOPICS)
    await _season(ha, "neutral")
    await _master(ha, False)
    await _end_hold(ha)
    await _inputs(ha, broker, mode="off", temp="22.0", warm="OFF")
    index = len(broker.received)
    await _master(ha, True)
    assert await _fence(ha, broker, index) == [(_MODE_SET, "on")]
    # The machine echoes; the operator disarms; Loxone then says warm enough.
    await _inputs(ha, broker, mode="on", temp="22.0", warm="OFF")
    await _master(ha, False)
    await _inputs(ha, broker, mode="on", temp="22.0", warm="ON")

    async def refresh() -> None:
        await publish(ha, broker, _STATUS, "25.2;1.5;1.2;heat;0a01")
        await mqtt_sync(ha, broker)

    index = len(broker.received)
    await clock.hold(32 * 60, refresh)
    assert await _fence(ha, broker, index) == [], "wrote while disarmed"
    await _master(ha, True)
    assert await _fence(ha, broker, index) == [(_MODE_SET, "off")]


async def test_stale_read_back_does_not_repeat_writes(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """ebusd never echoes: the mode is not re-sent inside the 30 min hold.

    Other triggers (switch toggles, read-back flips) fire meanwhile; each is re-evaluated against the
    unchanged read-back and must not publish again until the hold has run out.
    """
    await _helpers(ha)
    await wait_subscribed(ha, broker, *_INPUT_TOPICS)
    await _season(ha, "neutral")
    await _master(ha, False)
    await _end_hold(ha)
    await clock.align()
    # Wanted: on. Read-back stays off whatever HA writes.
    await _inputs(ha, broker, mode="off", temp="21.0", warm="OFF")

    async def refresh() -> None:
        await publish(ha, broker, _STATUS, "25.2;1.5;1.2;heat;0a01")
        await mqtt_sync(ha, broker)

    async def toggle() -> None:
        await _master(ha, False)
        await _master(ha, True)

    index = len(broker.received)
    await _master(ha, True)
    assert await _fence(ha, broker, index) == [(_MODE_SET, "on")]
    index = len(broker.received)
    await toggle()
    await _inputs(ha, broker, mode="low", temp="21.0", warm="OFF", status=False)
    await _inputs(ha, broker, mode="off", temp="21.0", warm="OFF", status=False)
    assert await _fence(ha, broker, index) == [], "re-published straight away"
    await clock.hold(20 * 60, refresh)
    await toggle()
    assert await _fence(ha, broker, index) == [], "mode re-sent inside the hold"
    await clock.hold(11 * 60, refresh)
    assert await _fence(ha, broker, index) == [(_MODE_SET, "on")], \
        "mode not re-sent when the hold ended"
