"""ebusd register ingest (packages/heating.yaml), in-process: #159.

Every MQTT entity fed from an `ebusd/...` register gets real payloads over the real broker and
its resulting state is asserted, so a broken `value_template` fails a test. The FIRST payload of
every topic is the exact string seen on the live broker (MQTT Explorer, 2026-11-12, geoTHERM
EHP00 SW 0383); the following ones are variants derived from the templates and from
the register parts indexed by doc/devices/vaillant-vws-83-2/interface.md (every enum in both
forms, case, whitespace, unmapped values, short or empty payloads, garbage numbers).

One looping test on ONE fresh HA (stateless templates): per topic the payloads are published in
order WITHOUT a reset, so "ignored payload keeps the last value" is checked against the value the
previous step produced. Failures are collected; one assert names every failing step.

`ehp/Integral` is the `mqtt_sync` channel of the harness (tests/ha/conftest.py), so it has its own
test below, and the outgoing side (the `/get` poll priorities HA registers) has the last one. The `loxone/...` topics are not here (no live payloads supplied yet).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import Callable

from homeassistant.core import HomeAssistant

from conftest import (
    Broker,
    MqttWarnings,
    _real_monotonic,
    wait_state,
    check_states,
    entity_id,
    is_state,
    mqtt_sync,
    near,
    publish,
    wait_subscribed,
)

# unique_id → domain of every entity this table reads (ids are looked up, never derived: #146).
_ENTITIES = {
    "heating_hvac_action": "sensor",
    "heating_circuit_flow_temp": "sensor",
    "heating_circuit_return_temp": "sensor",
    "heating_flow_temp_vf2": "sensor",
    "heating_brine_inlet_temp": "sensor",
    "heating_brine_outlet_temp": "sensor",
    "heating_brine_pressure": "sensor",
    "heating_temp_desired": "sensor",
    "heating_hvac_mode": "sensor",
    "heating_circuit_flow_temp_desired": "sensor",
    "heating_outdoor_temp": "sensor",
    "heating_rc_room_temp": "sensor",
    "heating_circuit_flow_temp_desired_fine": "sensor",
    "heating_compressor_start_integral": "sensor",
    "heating_compressor_hysteresis": "sensor",
    "heating_curve": "sensor",
    "heating_temp_desired_set": "number",
    "heating_compressor_starts": "sensor",
    "hot_water_compressor_starts": "sensor",
    "heating_compressor_hours": "sensor",
    "heating_yield_total": "sensor",
    "heating_ebusd_scan_status": "sensor",
    "heating_cooling_demand": "binary_sensor",
    "heating_cooling_request": "binary_sensor",
    "heating_cooling_active_uih": "binary_sensor",
    "heating_hwc_active": "binary_sensor",
    "heating_compressor_running": "binary_sensor",
    "heating_circuit_pump": "binary_sensor",
    "heating_compressor_demand": "binary_sensor",
    "heating_ebusd_running": "binary_sensor",
}

_Check = Callable[[str], bool]


@dataclass
class Msg:
    """One published payload and the state every entity of that topic must show afterwards."""

    payload: str
    expect: dict[str, _Check]
    why: str = ""


@dataclass
class Topic:
    """An ebusd topic with its ordered payloads (no reset in between)."""

    topic: str
    msgs: list[Msg] = field(default_factory=list)


_ON, _OFF = is_state("on"), is_state("off")
_ACTION, _FLOW = "heating_hvac_action", "heating_circuit_flow_temp"
_PRESS = "heating_brine_pressure"


def _status(flow: str, mode: str, tail: str = "00") -> str:
    """ehp/Status: temp;press;press_1;hcmode;raw hex (device VWS-32)."""
    return f"{flow};1.540;1.513;{mode};{tail}"


def _mode_msgs(topic_key: str, values: dict[str, str], unmapped: str) -> list[Msg]:
    """One message per (payload → state) pair of a single-entity enum register."""
    msgs = [Msg(raw, {topic_key: is_state(state)}) for raw, state in values.items()]
    return msgs + [Msg(unmapped, {topic_key: is_state("unknown")}, "unmapped enum → unknown")]


def _onoff_msgs(key: str, *, guarded: bool) -> list[Msg]:
    """Cases of a plain on/off register: names, raw numbers, case/space, garbage.

    guarded=True: the template renders '' for an unrecognised payload (last value kept).
    guarded=False: anything not recognised as "on" is OFF (the binary_sensors without a guard).
    """
    garbage = _ON if guarded else _OFF
    return [
        Msg("on", {key: _ON}),
        Msg("off", {key: _OFF}),
        Msg("1", {key: _ON}, "raw number"),
        Msg("0", {key: _OFF}, "raw number"),
        Msg(" YES ", {key: _ON}, "case and whitespace"),
        Msg("no", {key: _OFF}),
        Msg("true", {key: _ON}),
        Msg("false", {key: _OFF}),
        Msg("on", {key: _ON}),
        Msg("n/a", {key: garbage},
            "garbage keeps the last value" if guarded else "garbage is OFF"),
    ]


def _counter_msgs(key: str, first: str, second: str) -> list[Msg]:
    """Cases of an integer counter register: live value, a bump, garbage, empty (ignored)."""
    return [
        Msg(first, {key: near(float(first))}, "live value"),
        Msg(second, {key: near(float(second))}),
        Msg("n/a", {key: near(float(second))}, "garbage ignored"),
        Msg("", {key: near(float(second))}, "empty ignored"),
        Msg(f"{second}.0", {key: near(float(second))}, "float form of the same integer"),
    ]


TOPICS = [
    # ── ehp/Status → hvac_action (field 3), circuit flow temp (field 0), brine pressure (field 2) ──
    Topic("ebusd/ehp/Status", [
        Msg("23.88;1.540;1.513;heat;08",
            {_ACTION: is_state("heat"), _FLOW: near(23.88), _PRESS: near(1.513)},
            "live payload"),
        Msg(_status("25.19", "off"), {_ACTION: is_state("off"), _FLOW: near(25.19)}),
        Msg(_status("26.0", "cooling", "0a"), {_ACTION: is_state("cooling"), _FLOW: near(26.0)}),
        Msg(_status("26.5", "cool"), {_ACTION: is_state("cooling"), _FLOW: near(26.5)},
            "older config generation name"),
        Msg(_status("27.0", "water"), {_ACTION: is_state("water"), _FLOW: near(27.0)}),
        Msg(_status("28.0", "heat"), {_ACTION: is_state("heat"), _FLOW: near(28.0)}),
        # The same enum as raw numbers: 0=off 1=cooling 3=heat 4=water.
        Msg(_status("29.0", "0"), {_ACTION: is_state("off"), _FLOW: near(29.0)}, "raw 0"),
        Msg(_status("30.0", "1"), {_ACTION: is_state("cooling"), _FLOW: near(30.0)}, "raw 1"),
        Msg(_status("31.0", "3"), {_ACTION: is_state("heat"), _FLOW: near(31.0)}, "raw 3"),
        Msg(_status("32.0", "4"), {_ACTION: is_state("water"), _FLOW: near(32.0)}, "raw 4"),
        Msg(_status("33.0", " HEAT "), {_ACTION: is_state("heat"), _FLOW: near(33.0)},
            "case and whitespace"),
        Msg(_status("34.0", "2"), {_ACTION: is_state("unknown"), _FLOW: near(34.0)},
            "2 is not in the hcmode enum"),
        Msg(_status("35.0", "defrost"), {_ACTION: is_state("unknown"), _FLOW: near(35.0)}),
        # A flow temp that is not a number keeps the last flow; the mode is still decoded.
        Msg(_status("-", "off"), {_ACTION: is_state("off"), _FLOW: near(35.0)},
            "ebusd '-' for no value"),
        Msg(_status("n/a", "water"), {_ACTION: is_state("water"), _FLOW: near(35.0)}),
        # A payload without field 3 (short or empty) is not a mode: hvac_action is unknown, the
        # flow temp (field 0) is still read, and an empty payload leaves it as it was.
        Msg("36.5;1.5", {_FLOW: near(36.5), _ACTION: is_state("unknown")},
            "too few fields for the mode"),
        Msg(_status("37.0", "heat"), {_ACTION: is_state("heat"), _FLOW: near(37.0)}),
        Msg("", {_FLOW: near(37.0), _ACTION: is_state("unknown")}, "empty payload"),
        # Brine pressure is field 2, not the heating-circuit pressure in field 1.
        Msg("37.0;1.512;1.673;heat;08", {_PRESS: near(1.673)}),
        Msg("37.0;1.512;-;heat;08", {_PRESS: near(1.673)}, "ebusd '-' ignored"),
        Msg("37.0;1.512;n/a;heat;08", {_PRESS: near(1.673)}, "garbage ignored"),
        Msg("37.0;1.512;;heat;08", {_PRESS: near(1.673)}, "empty field ignored"),
        Msg("37.0;1.512", {_PRESS: near(1.673)}, "too few fields"),
        Msg("", {_PRESS: near(1.673)}, "empty payload keeps the pressure"),
        Msg("37.0;1.512;0.890;heat;08", {_PRESS: near(0.89)}),
    ]),
    # ── ehp/HcReturnTemp: temp;sensor-status, only "ok" readings are used ─────────────────────
    # ehp/FlowTemp (VF2): same fields and rule; live payload from the owner's `ebusctl find`
    # (2026-11-21), not the 2026-11-12 capture.
    Topic("ebusd/ehp/FlowTemp", [
        Msg("31.94;ok", {"heating_flow_temp_vf2": near(31.94)}, "live payload"),
        Msg("28.5;OK", {"heating_flow_temp_vf2": near(28.5)}, "status is case-insensitive"),
        Msg("-50.0;cutoff", {"heating_flow_temp_vf2": near(28.5)}, "open-circuit probe"),
        Msg("29.0", {"heating_flow_temp_vf2": near(28.5)}, "no status field → ignored"),
        Msg("", {"heating_flow_temp_vf2": near(28.5)}, "empty ignored"),
    ]),
    Topic("ebusd/ehp/HcReturnTemp", [
        Msg("24.12;ok", {"heating_circuit_return_temp": near(24.12)}, "live payload"),
        Msg("25.5;OK", {"heating_circuit_return_temp": near(25.5)}, "status is case-insensitive"),
        Msg("99.0;circuit", {"heating_circuit_return_temp": near(25.5)}, "short-circuit probe"),
        Msg("-50.0;cutoff", {"heating_circuit_return_temp": near(25.5)}, "open-circuit probe"),
        Msg("26.0;ok", {"heating_circuit_return_temp": near(26.0)}),
        Msg("26.0", {"heating_circuit_return_temp": near(26.0)}, "no status field → ignored"),
        Msg("", {"heating_circuit_return_temp": near(26.0)}, "empty ignored"),
    ]),
    # ── Brine: temp;sensor-status, only "ok" readings are used; below 0 °C is a normal value ──
    Topic("ebusd/ehp/SourceTempInput", [
        Msg("4.31;ok", {"heating_brine_inlet_temp": near(4.31)}, "live payload"),
        Msg("3.5;OK", {"heating_brine_inlet_temp": near(3.5)}, "status is case-insensitive"),
        Msg("-50.0;cutoff", {"heating_brine_inlet_temp": near(3.5)}, "open-circuit probe"),
        Msg("9.0", {"heating_brine_inlet_temp": near(3.5)}, "no status field → ignored"),
        Msg("", {"heating_brine_inlet_temp": near(3.5)}, "empty ignored"),
    ]),
    Topic("ebusd/ehp/SourceTempOutput", [
        Msg("1.25;ok", {"heating_brine_outlet_temp": near(1.25)}, "live payload"),
        Msg("-1.5;OK", {"heating_brine_outlet_temp": near(-1.5)}, "status is case-insensitive"),
        Msg("-50.0;cutoff", {"heating_brine_outlet_temp": near(-1.5)}, "open-circuit probe"),
        Msg("9.0", {"heating_brine_outlet_temp": near(-1.5)}, "no status field → ignored"),
        Msg("", {"heating_brine_outlet_temp": near(-1.5)}, "empty ignored"),
    ]),
    # ── mc/TempDesired: plain °C, one decimal ─────────────────────────────────────────────────
    Topic("ebusd/mc/TempDesired", [
        # The hand setter number shows the same read-back.
        Msg("22.0", {"heating_temp_desired": near(22.0), "heating_temp_desired_set": near(22.0)},
            "live payload"),
        Msg("24.5", {"heating_temp_desired": near(24.5), "heating_temp_desired_set": near(24.5)}),
        Msg("-", {"heating_temp_desired": near(24.5), "heating_temp_desired_set": near(24.5)},
            "ebusd '-' ignored"),
        Msg("", {"heating_temp_desired": near(24.5), "heating_temp_desired_set": near(24.5)},
            "empty ignored"),
    ]),
    # ── mc/OperatingMode → hvac_mode (the configured SETTING): 0..5 as name or number ────────
    Topic("ebusd/mc/OperatingMode", _mode_msgs(
        "heating_hvac_mode",
        {"on": "on",  # live payload
         "auto": "auto", "low": "low", "off": "off", "eco": "eco", "disabled": "disabled",
         "0": "disabled", "1": "on", "2": "off", "3": "auto", "4": "eco", "5": "low",
         " AUTO ": "auto", "Off": "off"},
        "6") + [
        Msg("", {"heating_hvac_mode": is_state("unknown")}, "empty payload is not a mode"),
        Msg("auto", {"heating_hvac_mode": is_state("auto")}),
    ]),
    # uih/FlowTempDesired: D2C in the catalog; the whole-degree floor of mc/FlowTempDesired
    # (owner forced reads 2026-11-22: 27.0 while mc read 27.5). A fraction is kept, not floored.
    Topic("ebusd/uih/FlowTempDesired", [
        Msg("27.0", {"heating_circuit_flow_temp_desired": near(27.0)}, "live payload"),
        Msg("26.00", {"heating_circuit_flow_temp_desired": near(26.0)}),
        Msg("28.5", {"heating_circuit_flow_temp_desired": near(28.5)}, "fraction kept"),
        Msg("n/a", {"heating_circuit_flow_temp_desired": near(28.5)}, "garbage ignored"),
        Msg("", {"heating_circuit_flow_temp_desired": near(28.5)}, "empty ignored"),
    ]),
    # mc/FlowTempDesired: D1C (0.5 K) in the catalog. Live value from the owner's forced read
    # (`ebusctl read -f`, 2026-11-21), not the 2026-11-12 capture.
    Topic("ebusd/mc/FlowTempDesired", [
        Msg("26.5", {"heating_circuit_flow_temp_desired_fine": near(26.5)}, "live payload"),
        Msg("29.0", {"heating_circuit_flow_temp_desired_fine": near(29.0)}),
        Msg("n/a", {"heating_circuit_flow_temp_desired_fine": near(29.0)}, "garbage ignored"),
        Msg("", {"heating_circuit_flow_temp_desired_fine": near(29.0)}, "empty ignored"),
    ]),
    # Broadcast/Outsidetemp: D2B (1/256 K) in the catalog, ebusd sends 3 decimals. Live payload
    # from the owner's MQTT view, 2026-11-21 (not the 2026-11-12 capture).
    Topic("ebusd/Broadcast/Outsidetemp", [
        Msg("3.750", {"heating_outdoor_temp": near(3.75)}, "live payload"),
        Msg("-2.496", {"heating_outdoor_temp": near(-2.5)}, "below zero, rounded to 2 decimals"),
        Msg("n/a", {"heating_outdoor_temp": near(-2.5)}, "garbage ignored"),
        Msg("", {"heating_outdoor_temp": near(-2.5)}, "empty ignored"),
    ]),
    # mc/RcRoomTemp: passive VR 90 → mc write. Live value from the owner's cached read
    # (`ebusctl read -c mc RcRoomTemp`, 2026-11-28).
    Topic("ebusd/mc/RcRoomTemp", [
        Msg("22.38", {"heating_rc_room_temp": near(22.38)}, "live payload"),
        Msg("21.875", {"heating_rc_room_temp": near(21.88)}, "rounded to 2 decimals"),
        Msg("n/a", {"heating_rc_room_temp": near(21.88)}, "garbage ignored"),
        Msg("", {"heating_rc_room_temp": near(21.88)}, "empty ignored"),
    ]),
    # ── Installer tuning registers (single numbers) ───────────────────────────────────────────
    Topic("ebusd/ehp/CompIntegral", [
        Msg("-180", {"heating_compressor_start_integral": near(-180)}, "live payload"),
        Msg("-150", {"heating_compressor_start_integral": near(-150)}),
        Msg("-150.4", {"heating_compressor_start_integral": near(-150)}, "rounded to integer"),
        Msg("n/a", {"heating_compressor_start_integral": near(-150)}, "garbage ignored"),
        Msg("", {"heating_compressor_start_integral": near(-150)}, "empty ignored"),
    ]),
    Topic("ebusd/ehp/CompHysteresis", [
        Msg("7.00", {"heating_compressor_hysteresis": near(7.0)}, "live payload"),
        Msg("9.5", {"heating_compressor_hysteresis": near(9.5)}),
        Msg("n/a", {"heating_compressor_hysteresis": near(9.5)}, "garbage ignored"),
        Msg("", {"heating_compressor_hysteresis": near(9.5)}, "empty ignored"),
    ]),
    # mc/HeatingCurve: UIN/100 in the catalog, so ebusd sends the slope as a decimal.
    Topic("ebusd/mc/HeatingCurve", [
        Msg("0.14", {"heating_curve": near(0.14)}, "owner read-back 2026-11-20"),
        Msg("0.15", {"heating_curve": near(0.15)}),
        Msg("0.134", {"heating_curve": near(0.13)}, "rounded to 2 decimals"),
        Msg("n/a", {"heating_curve": near(0.13)}, "garbage ignored"),
        Msg("", {"heating_curve": near(0.13)}, "empty ignored"),
    ]),
    # ── Lifetime counters ─────────────────────────────────────────────────────────────────────
    Topic("ebusd/ehp/CompStartsHc",
          _counter_msgs("heating_compressor_starts", "13501", "13502")),
    Topic("ebusd/ehp/CompStartsHwc",
          _counter_msgs("hot_water_compressor_starts", "9420", "9421")),
    Topic("ebusd/ehp/CompHoursHc",
          _counter_msgs("heating_compressor_hours", "13316", "13317")),
    Topic("ebusd/ehp/YieldTotal",
          _counter_msgs("heating_yield_total", "127975", "127980")),
    # ── ebusd's own status topics (retained, `in` only on the bridge) ─────────────────────────
    Topic("ebusd/global/scan", [
        Msg("OK", {"heating_ebusd_scan_status": is_state("OK")}),
        Msg("running", {"heating_ebusd_scan_status": is_state("running")}),
        Msg("finished", {"heating_ebusd_scan_status": is_state("finished")}),
        Msg("scan finished", {"heating_ebusd_scan_status": is_state("scan finished")},
            "no template: the payload is the state"),
    ]),
    Topic("ebusd/global/running", _onoff_msgs("heating_ebusd_running", guarded=False) + [
        Msg("true", {"heating_ebusd_running": _ON}, "ebusd online (retained)"),
        Msg("false", {"heating_ebusd_running": _OFF}, "last will on disconnect"),
    ]),
    # ── Cooling signals: the live values are off / 0 / no; names and numbers both arrive ──────
    Topic("ebusd/uih/CoolingDemand",
          [Msg("off", {"heating_cooling_demand": _OFF}, "live payload")]
          + _onoff_msgs("heating_cooling_demand", guarded=False)),
    Topic("ebusd/mc/CoolingRequestHc2",
          [Msg("no", {"heating_cooling_request": _OFF}, "live payload")]
          + _onoff_msgs("heating_cooling_request", guarded=False)),
    Topic("ebusd/uih/CoolingActive",
          [Msg("off", {"heating_cooling_active_uih": _OFF}, "live payload")]
          + _onoff_msgs("heating_cooling_active_uih", guarded=False)),
    # ── hwc/Status: desired;onoff;actual;desired → field 1 ────────────────────────────────────
    Topic("ebusd/hwc/Status", [
        Msg("0;off;23.88;0", {"heating_hwc_active": _OFF}, "live payload"),
        Msg("50;on;31.5;50", {"heating_hwc_active": _ON}),
        Msg("50;1;31.5;50", {"heating_hwc_active": _ON}, "raw number"),
        Msg("50;0;31.5;50", {"heating_hwc_active": _OFF}, "raw number"),
        Msg("50;yes;31.5;50", {"heating_hwc_active": _ON}),
        Msg("50;n/a;31.5;50", {"heating_hwc_active": _OFF}, "unrecognised → OFF"),
        Msg("50;on;31.5;50", {"heating_hwc_active": _ON}),
        Msg("50", {"heating_hwc_active": _ON}, "too few fields: ignored, last value kept"),
    ]),
    # ── Compressor and pump: guarded on/off, an unrecognised payload keeps the last value ─────
    Topic("ebusd/ehp/Comp",
          [Msg("off", {"heating_compressor_running": _OFF}, "live payload")]
          + _onoff_msgs("heating_compressor_running", guarded=True)),
    Topic("ebusd/ehp/Hc1Pump",
          [Msg("on", {"heating_circuit_pump": _ON}, "live payload")]
          + _onoff_msgs("heating_circuit_pump", guarded=True)),
    Topic("ebusd/ehp/CompDemand",
          [Msg("no", {"heating_compressor_demand": _OFF}, "live payload")]
          + _onoff_msgs("heating_compressor_demand", guarded=False)),
]


async def test_ebusd_registers(ha: HomeAssistant, broker: Broker) -> None:
    """Every ebusd payload of the table, one HA; every failing step is named in the one assert."""
    ids = {uid: entity_id(ha, domain, "mqtt", uid) for uid, domain in _ENTITIES.items()}
    await wait_subscribed(ha, broker, *(t.topic for t in TOPICS))
    failures: list[str] = []
    # A template that raises on a payload keeps the last state, so the state check alone cannot
    # see a missing empty/garbage guard; the warning the mqtt integration logs for it does.
    warnings = MqttWarnings()
    logging.getLogger("homeassistant.components.mqtt").addHandler(warnings)
    try:
        for topic in TOPICS:
            for n, msg in enumerate(topic.msgs, start=1):
                where = f"{topic.topic} #{n} {msg.payload!r}"
                where += f" ({msg.why})" if msg.why else ""
                warnings.step = where
                await publish(ha, broker, topic.topic, msg.payload)
                await mqtt_sync(ha, broker)
                failures += check_states(ha, ids, msg.expect, where)
    finally:
        logging.getLogger("homeassistant.components.mqtt").removeHandler(warnings)
    failures += [f"mqtt warning at {hit}" for hit in warnings.hits]
    assert not failures, f"{len(failures)} ebusd register check(s) failed:\n" + "\n".join(failures)


async def test_ebusd_integral(ha: HomeAssistant, broker: Broker) -> None:
    """ehp/Integral (live: 66): the sensor behind `mqtt_sync`, so it is checked without it.

    Order is the sync: an ignored payload is followed by a `TempDesired` message that DOES change
    its sensor, and once that shows, the earlier Integral message was handled too.
    """
    integral = entity_id(ha, "sensor", "mqtt", "heating_energy_integral")
    marker = entity_id(ha, "sensor", "mqtt", "heating_temp_desired")
    await wait_subscribed(ha, broker, "ebusd/ehp/Integral", "ebusd/mc/TempDesired")
    failures: list[str] = []
    # (payload, state of the Integral sensor afterwards): live value, negative, rounding, ignored.
    steps = [("66", 66), ("-600", -600), ("-12.6", -13), ("n/a", -13), ("", -13), ("0", 0)]
    for n, (payload, want) in enumerate(steps, start=1):
        await publish(ha, broker, "ebusd/ehp/Integral", payload)
        await publish(ha, broker, "ebusd/mc/TempDesired", f"{20 + n}.0")
        await wait_state(ha, marker, near(20.0 + n))
        state = ha.states.get(integral)
        got = state.state if state else None
        if got is None or not near(want)(got):
            failures.append(f"Integral #{n} {payload!r}: {integral} = {got!r}, want {want}")
    assert not failures, "\n".join(failures)


# Poll priorities as they sit on the live broker (MQTT Explorer, 2026-11-12): `?N` on
# `<register>/get` reads now AND polls at priority N. A literal, not read from the YAML, so a
# typo in a topic or priority there fails. Backup/BackupIntegral are gone from the YAML (#161).
# Broadcast/Outsidetemp and mc/RcRoomTemp are absent on purpose: a broadcast or passive message
# cannot be polled.
_POLLS = {
    "ebusd/ehp/Status/get": "?3", "ebusd/ehp/HcReturnTemp/get": "?3",
    "ebusd/ehp/FlowTemp/get": "?3",
    "ebusd/hwc/Status/get": "?3", "ebusd/ehp/Comp/get": "?3", "ebusd/ehp/Hc1Pump/get": "?3",
    "ebusd/mc/CoolingRequestHc2/get": "?5", "ebusd/uih/CoolingDemand/get": "?5",
    "ebusd/uih/CoolingActive/get": "?5", "ebusd/ehp/Integral/get": "?5",
    "ebusd/ehp/CompDemand/get": "?5", "ebusd/uih/FlowTempDesired/get": "?5",
    "ebusd/mc/FlowTempDesired/get": "?5",
    "ebusd/ehp/SourceTempInput/get": "?5", "ebusd/ehp/SourceTempOutput/get": "?5",
    "ebusd/mc/TempDesired/get": "?7", "ebusd/mc/OperatingMode/get": "?7",
    "ebusd/ehp/CompIntegral/get": "?9", "ebusd/ehp/CompHysteresis/get": "?9",
    "ebusd/mc/HeatingCurve/get": "?9",
    "ebusd/ehp/CompStartsHc/get": "?9", "ebusd/ehp/CompStartsHwc/get": "?9",
    "ebusd/ehp/CompHoursHc/get": "?9", "ebusd/ehp/YieldTotal/get": "?9",
}


async def test_ebusd_poll_registration(ha: HomeAssistant, broker: Broker) -> None:
    """automation.heating_ebusd_poll_registration sends every `/get` priority, once per trigger.

    The triggers (scan → finished / OK, ebusd running → on) each send exactly `_POLLS`; while the
    scan reads `running` nothing is sent (a catalog mid-discovery is unreliable).
    → doc/heating/notes.md (Invariants); doc/devices/vaillant-vws-83-2/interface.md (Polling)
    """
    await wait_subscribed(ha, broker, "ebusd/global/scan", "ebusd/global/running")
    count = 0

    def polls(mark: int) -> list[tuple[str, str]]:
        """The `/get` messages seen on the broker since `mark`."""
        return [m for m in broker.received[mark:]
                if m[0].startswith("ebusd/") and m[0].endswith("/get")]

    def wait_polls(mark: int, n: int, timeout: float = 10) -> None:
        """Real-time wait until `n` polls arrived since `mark` (the automation publishes them one
        after another, so a round trip through HA is not enough)."""
        deadline = _real_monotonic() + timeout
        while len(polls(mark)) < n:
            if _real_monotonic() > deadline:
                raise AssertionError(f"{len(polls(mark))} of {n} polls arrived since {mark}")
            threading.Event().wait(0.01)

    async def polls_after(mark: int, n: int) -> list[tuple[str, str]]:
        """The `/get` messages HA sent since `mark`: wait for `n`, then for a sentinel behind them."""
        nonlocal count
        count += 1
        if n:
            await ha.async_add_executor_job(wait_polls, mark, n)
        await mqtt_sync(ha, broker)
        await publish(ha, broker, f"test/sentinel/{count}", "x")
        await ha.async_add_executor_job(broker.wait_received, f"test/sentinel/{count}", "x", mark)
        return polls(mark)

    # HA's own start trigger runs the automation once at boot: let that run finish first.
    await polls_after(0, len(_POLLS))

    # (what is published, whether the automation must answer with the full list)
    steps = [
        (("ebusd/global/scan", "running"), False),
        (("ebusd/global/running", "false"), False),
        (("ebusd/global/running", "true"), False),    # gated: scan is still running
        (("ebusd/global/scan", "finished"), True),
        (("ebusd/global/scan", "running"), False),
        (("ebusd/global/scan", "OK"), True),
        (("ebusd/global/running", "false"), False),   # off is not a trigger
        (("ebusd/global/running", "true"), True),     # ebusd restarted: priorities are lost
    ]
    failures: list[str] = []
    for (topic, payload), expect_all in steps:
        mark = len(broker.received)
        await publish(ha, broker, topic, payload)
        sent = await polls_after(mark, len(_POLLS) if expect_all else 0)
        want = sorted(_POLLS.items()) if expect_all else []
        if sorted(sent) != want:
            missing = sorted(set(want) - set(sent))
            extra = sorted(set(sent) - set(want))
            failures.append(f"{topic}={payload}: sent {len(sent)} of {len(want)}"
                            f"{f', missing {missing}' if missing else ''}"
                            f"{f', unexpected {extra}' if extra else ''}"
                            f"{', duplicates' if len(sent) != len(set(sent)) else ''}")
    assert not failures, "\n".join(failures)


async def test_temp_desired_hand_setter(ha: HomeAssistant, broker: Broker) -> None:
    """number.geotherm_heating_temp_desired publishes to `mc/TempDesired/set` only when set.

    A read-back change must not echo a `/set` (that would be a second automatic writer); a value
    set by hand goes out as the one-decimal payload the comfort control also writes.
    → doc/heating/notes.md "Invariants"
    """
    number = entity_id(ha, "number", "mqtt", "heating_temp_desired_set")
    await wait_subscribed(ha, broker, "ebusd/mc/TempDesired")
    mark = len(broker.received)
    await publish(ha, broker, "ebusd/mc/TempDesired", "22.0")
    await wait_state(ha, number, near(22.0))
    await mqtt_sync(ha, broker)
    sets = [m for m in broker.received[mark:] if m[0] == "ebusd/mc/TempDesired/set"]
    assert not sets, f"read-back echoed a write: {sets}"
    for value, payload in ((22.5, "22.5"), (21, "21.0")):
        mark = len(broker.received)
        await ha.services.async_call(
            "number", "set_value", {"entity_id": number, "value": value}, blocking=True)
        await ha.async_add_executor_job(
            broker.wait_received, "ebusd/mc/TempDesired/set", payload, mark)
