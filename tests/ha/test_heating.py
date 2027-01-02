"""Heating package (packages/heating.yaml), in-process.

Tables 2-3b: the compressor activity and cycling formulas, the cooling interlock, the season gate
and control state (3a) and the energy modes. Section 5 needs the clock: the hot-water return mask, `heating_compressor_last_run` (a
`last_changed` span), the REAL history_stats sensors (recorder) and the daily utility meters'
midnight reset.

Tables 2-3b: ONE fresh HA each (stateless formulas). Each loops over its cases: publish
and check a reset vector, then the case's inputs (optionally followed by further steps without
a reset), collect every failure, one assert at the end that names each failing case.
Section 5: ONE fresh HA per test (delays, spans, recorder history, meter cycles), the
steps in order on a frozen clock; every check is collected, one assert at the end.

How the inputs get in (MQTT-fed entities only over the real broker):
- ebusd registers: plain `;`-separated payloads on `ebusd/<circuit>/<name>` (positional fields,
  names or raw enum numbers, as ebusd sends them), so the real value_templates parse them.
- Shelly Pro 3EM "Heizung": `em:0` / `emdata:0` JSON.
- "Unavailable" is a real `expire_after` (Clock), or a sensor that never got a message.
- Seeded (no real source in the test HA): the 48h outdoor mean (statistics over a filter,
  registry-dependent id #146) that drives the REAL heating/cooling indicator. In table 2
  also the two history_stats sensors behind the average run; section 5 has them real. The daily meters are the REAL
  `utility_meter`s: reset with their own action in table 2, by their midnight cycle in
  section 5.
- The clock is frozen (`clock` fixture) in the tests that need an expiry or a delay, so
  nothing ticks between a step and its check.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.components.recorder.common import (
    async_wait_recording_done,
)

from conftest import (
    Broker,
    Clock,
    SeedValue,
    check_states,
    entity_id,
    is_state,
    local_at,
    mqtt_sync,
    near,
    next_day,
    publish,
    seed,
    wait_subscribed,
)

_UNAV = is_state("unavailable")
_UNKNOWN = is_state("unknown")
_ON, _OFF = is_state("on"), is_state("off")


# ── Inputs: an MQTT topic, its sensor's expire_after, and the device payload ──────────────
@dataclass
class Input:
    """One MQTT-fed input: topic, expire_after of its sensor (None: no expiry), payload maker."""

    topic: str
    expire: int | None
    payload: Callable[[Any], Any]


def _em(watts: float) -> dict:
    """Shelly Pro 3EM `status/em:0` payload; the sensor reads `total_act_power` (W)."""
    third = round(watts / 3, 1)
    return {"id": 0, "a_act_power": third, "b_act_power": third, "c_act_power": third,
            "a_voltage": 231.2, "b_voltage": 230.8, "c_voltage": 231.5,
            "total_current": round(watts / 230, 3), "total_act_power": watts,
            "total_aprt_power": watts}


def _emdata(wh: float) -> dict:
    """Shelly Pro 3EM `status/emdata:0` payload; the sensor reads `total_act` (Wh → kWh)."""
    return {"id": 0, "a_total_act_energy": round(wh / 3, 2), "total_act": wh, "total_act_ret": 0.0}


def _ebus(topic: str) -> Input:
    """An ebusd register: the payload is the raw string ebusd publishes (no expire_after)."""
    return Input(f"ebusd/{topic}", None, str)


def _status(mode: str) -> str:
    """ehp/Status: temp;press;press_1;hcmode;raw. Only field 3 (mode) varies."""
    return f"25.2;1.5;1.2;{mode};0a01"


_HEAT = Input("shelly/shellypro3em-heizung/status/em:0", 120, _em)
_HEAT_ENERGY = Input("shelly/shellypro3em-heizung/status/emdata:0", 120, _emdata)
_HVAC = Input("ebusd/ehp/Status", None, _status)
# Energy-mode inputs: ehp/Comp and ehp/Hc1Pump, plain on/off registers (no expire_after).
_COMP = _ebus("ehp/Comp")
_PUMP = _ebus("ehp/Hc1Pump")
# The machine's lifetime start counters (heating / hot water); the daily meters take their delta.
_STARTS_HC = _ebus("ehp/CompStartsHc")
_STARTS_HWC = _ebus("ehp/CompStartsHwc")


# ── Cases and the generic table runner ───────────────────────────────────────────────────
@dataclass
class Step:
    """A further step of a case, applied WITHOUT a reset on top of the previous step."""

    inputs: dict[str, Any] = field(default_factory=dict)
    expect: dict[str, Callable[[str], bool]] = field(default_factory=dict)
    seeds: dict[str, SeedValue] = field(default_factory=dict)
    expire: frozenset[str] = frozenset()


@dataclass
class Case(Step):
    """One case: inputs over the table defaults, seeds, expiries, expectations, more steps."""

    name: str = ""
    then: list[Step] = field(default_factory=list)


@dataclass
class Table:
    """Everything a table needs besides its cases.

    inputs: key → Input.  outputs: key → (domain, platform, unique_id), looked up per test.
    defaults: input values of every case before its overrides.
    reset / reset_seeds / reset_expect: the reset applied and checked before each case.
    published: maps a step's input values to the values actually published (e.g. counters).
    after_reset: an extra reset action (e.g. the utility_meter reset), before the reset check.
    """

    inputs: dict[str, Input]
    outputs: dict[str, tuple[str, str, str]]
    defaults: dict[str, Any]
    reset: dict[str, Any]
    reset_expect: dict[str, Callable[[str], bool]]
    reset_seeds: dict[str, SeedValue] = field(default_factory=dict)
    published: Callable[[dict[str, Any]], dict[str, Any]] = lambda values: values
    after_reset: Callable[[HomeAssistant, dict[str, str]], Awaitable[None]] | None = None


async def _publish_all(
    hass: HomeAssistant, broker: Broker, table: Table, values: Mapping[str, Any],
    skip: frozenset[str] = frozenset(),
) -> None:
    """Publish every input of the table (except `skip`) with its device payload."""
    for key, inp in table.inputs.items():
        if key not in skip:
            await publish(hass, broker, inp.topic, inp.payload(values[key]))


async def _seed_keys(
    hass: HomeAssistant, ids: dict[str, str], seeds: Mapping[str, SeedValue]
) -> None:
    """Seed by output key (resolved to its registry id) or by a literal entity id."""
    if seeds:
        await seed(hass, {ids.get(key, key): value for key, value in seeds.items()})


async def _apply(
    hass: HomeAssistant, broker: Broker, clock: Clock | None, table: Table, ids: dict[str, str],
    values: dict[str, Any], seeds: Mapping[str, SeedValue], expire: frozenset[str],
) -> None:
    """Publish one input vector, let the `expire` inputs expire for real, sync, then seed."""
    published = table.published(values)
    await _publish_all(hass, broker, table, published)
    if expire:
        # Every input was published at the same frozen instant, so all expire_after sensors
        # expire on the move; the ones that must stay live are republished afterwards. Sync
        # first: a message delivered after the move would re-arm its expiry on the moved clock.
        assert clock is not None, "an expiry case needs the frozen clock"
        await mqtt_sync(hass, broker)
        await clock.advance(max(table.inputs[k].expire or 0 for k in expire) + 1)
        await _publish_all(hass, broker, table, published, skip=expire)
    # Sync BEFORE seeding: the messages can start refreshes of entities a case seeds (a
    # history_stats sensor recomputes when its source flips), which would overwrite the seed.
    await mqtt_sync(hass, broker)
    await _seed_keys(hass, ids, seeds)


async def _run_table(
    hass: HomeAssistant, broker: Broker, clock: Clock | None, table: Table, cases: list[Case],
    ids: dict[str, str],
) -> list[str]:
    """Run every case of a table; return one message per failed check."""
    await wait_subscribed(hass, broker, *(inp.topic for inp in table.inputs.values()))
    failures: list[str] = []
    for case in cases:
        # Reset and prove it took (a failed reset is reported; the case still runs).
        await _apply(hass, broker, clock, table, ids, dict(table.reset), table.reset_seeds,
                     frozenset())
        if table.after_reset is not None:
            await table.after_reset(hass, ids)
        failures += check_states(hass, ids, table.reset_expect, f"{case.name} (reset)")
        # The case, then each further step on top of it.
        values = dict(table.defaults) | case.inputs
        await _apply(hass, broker, clock, table, ids, values, case.seeds, case.expire)
        failures += check_states(hass, ids, case.expect, case.name)
        for n, step in enumerate(case.then, start=2):
            values |= step.inputs
            await _apply(hass, broker, clock, table, ids, values, step.seeds, step.expire)
            failures += check_states(hass, ids, step.expect, f"{case.name} step {n}")
    return failures


def _ids(hass: HomeAssistant, outputs: Mapping[str, tuple[str, str, str]]) -> dict[str, str]:
    """Registry ids of a table's outputs (repo rule: never derive an id)."""
    return {key: entity_id(hass, *spec) for key, spec in outputs.items()}


# ── 2. Compressor activity and cycling formulas ──────────────────────────────────────────
# Counters behind the two daily utility meters. They only ever grow (as on the device); a case
# gives increments (`yield_inc` kWh, `elec_inc` kWh), turned into absolute counters here.
_COUNTERS = {"yield": 60000, "elec_wh": 1_000_000.0}


def _counters(values: dict[str, Any]) -> dict[str, Any]:
    """Advance the device counters by a step's increments; publish the absolute values.

    Called once per step (`Table.published`), so a republish after an expiry sends the same
    values again instead of adding twice.
    """
    _COUNTERS["yield"] += values["yield_inc"]
    _COUNTERS["elec_wh"] += values["elec_inc"] * 1000
    return values | {"yield": _COUNTERS["yield"], "elec_wh": _COUNTERS["elec_wh"]}


async def _reset_meters(hass: HomeAssistant, ids: dict[str, str]) -> None:
    """Reset both daily meters with the real utility_meter action (as the midnight reset does)."""
    await hass.services.async_call(
        "utility_meter", "reset", {"entity_id": [ids["yield_daily"], ids["elec_daily"]]},
        blocking=True,
    )
    await hass.async_block_till_done()


_H = {"unit_of_measurement": "h"}
_COMPRESSOR_TABLE = Table(
    inputs={
        "heat": _HEAT,
        "hvac": _HVAC,
        "comp": _COMP,
        "pump": _PUMP,
        "flow_desired": _ebus("uih/FlowTempDesired"),  # whole-degree system setpoint
        "hysteresis": _ebus("ehp/CompHysteresis"),
        "yield": Input("ebusd/ehp/YieldTotal", None, lambda kwh: str(int(kwh))),
        "elec_wh": _HEAT_ENERGY,
    },
    outputs={
        "mode": ("sensor", "template", "heating_energy_mode"),
        "average": ("sensor", "template", "heating_compressor_average_run_today"),
        "runtime": ("sensor", "history_stats", "heating_compressor_runtime_today"),
        # The two daily start meters (utility_meter): seeded here, the average divides by their sum.
        "starts_hc": ("sensor", "utility_meter", "heating_compressor_starts_daily_single_tariff"),
        "starts_hwc": ("sensor", "utility_meter",
                       "hot_water_compressor_starts_daily_single_tariff"),
        "stop_temp": ("sensor", "template", "heating_compressor_stop_temp"),
        # A utility_meter without a mode select registers its one sensor under
        # `<unique_id>_single_tariff` (HA-generated suffix).
        "yield_daily": ("sensor", "utility_meter", "heating_yield_daily_single_tariff"),
        "elec_daily": ("sensor", "utility_meter", "heating_electricity_daily_single_tariff"),
        "efficiency": ("sensor", "template", "heating_efficiency_today"),
    },
    defaults={"heat": 83, "hvac": "heat", "comp": "off", "pump": "on", "flow_desired": 26,
              "hysteresis": "7.0", "yield_inc": 0, "elec_inc": 0},
    # Reset: clamp 1000 W, compressor on, mode raw 7 (an unmapped enum → the energy mode is
    # unavailable), stop 20 + 5 = 25, average 0.5 h / 1 start = 30 min, meters reset to 0.
    reset={"heat": 1000, "hvac": "7", "comp": "on", "pump": "on", "flow_desired": 20,
           "hysteresis": "5.0", "yield_inc": 0, "elec_inc": 0},
    reset_seeds={"runtime": ("0.5", _H), "starts_hc": ("1", {}), "starts_hwc": ("0", {})},
    reset_expect={"mode": _UNAV, "stop_temp": near(25),
                  "average": near(30), "yield_daily": near(0), "elec_daily": near(0)},
    published=_counters,
    after_reset=_reset_meters,
)

_MODE_ACTIVE = is_state("active_heating")
COMPRESSOR_CASES = [
    # The energy mode follows ehp/Comp, not the clamp: these cases are the compressor-vs-clamp
    # independence the removed heating-only indicator used to show.
    Case(name="mode_is_active_heating_for_a_heating_run",
         inputs={"hvac": "heat", "comp": "on", "heat": 1800}, expect={"mode": _MODE_ACTIVE}),
    # Heating -> hot-water roll-over (hcmode raw 4 = water): mode water_heating.
    Case(name="mode_is_water_heating_for_a_hot_water_run",
         inputs={"hvac": "heat", "comp": "on", "heat": 1800}, expect={"mode": _MODE_ACTIVE},
         then=[Step(inputs={"hvac": "4", "heat": 3500},
                    expect={"mode": is_state("water_heating")})]),
    # Pump only in heating mode (hcmode raw 3 = heat) is not a run.
    Case(name="mode_is_passive_when_the_compressor_is_off",
         inputs={"hvac": "3", "comp": "off", "heat": 83},
         expect={"mode": is_state("passive_heating")}),
    # A clamp dropout mid-run does not end the run: ehp/Comp still says on.
    Case(name="mode_ignores_a_clamp_dropout",
         inputs={"hvac": "heat", "comp": "on", "heat": 1800}, expect={"mode": _MODE_ACTIVE},
         then=[Step(expire=frozenset({"heat"}), expect={"mode": _MODE_ACTIVE})]),
    # 1.0 h on-time over 3 heating + 1 hot-water start = 4 starts → 15 min; no starts → 0, not a
    # division error.
    Case(name="average_run_is_runtime_over_all_compressor_starts",
         seeds={"runtime": ("1.0", _H), "starts_hc": ("3", {}), "starts_hwc": ("1", {})},
         expect={"average": near(15)},
         then=[Step(seeds={"runtime": ("0.0", _H), "starts_hc": ("0", {}),
                           "starts_hwc": ("0", {})},
                    expect={"average": near(0)})]),
    # Live 2026-10-30: setpoint 24 °C + hysteresis 7 K → forced stop at 31 °C. The base is the
    # uih setpoint (27 while mc read 27.5, owner 2026-11-22): 27 + 7 = 34, not 34.5.
    Case(name="stop_temp_is_flow_setpoint_plus_hysteresis",
         inputs={"flow_desired": 24, "hysteresis": "7.0"}, expect={"stop_temp": near(31)},
         then=[Step(inputs={"flow_desired": 27}, expect={"stop_temp": near(34)})]),
    # uih reports 0 during hot water (owner, 2026-11-22 17:01): no stop line, not 0 + 7 = 7 °C;
    # back to setpoint + hysteresis once heating resumes.
    Case(name="stop_temp_is_unavailable_while_the_setpoint_is_zero",
         inputs={"flow_desired": 0, "hysteresis": "7.0"}, expect={"stop_temp": _UNAV},
         then=[Step(inputs={"flow_desired": 26}, expect={"stop_temp": near(33)})]),
    # SPF H4: 9 kWh environmental yield + 3 kWh electricity, over 3 kWh → 4.0 (yield / elec
    # alone would be 3.0, the COP − 1 the formula had before).
    Case(name="spf_is_yield_plus_electricity_over_electricity_once_meaningful",
         inputs={"yield_inc": 9, "elec_inc": 3},
         expect={"yield_daily": near(9), "elec_daily": near(3), "efficiency": near(4.0)}),
    # Under 1 kWh electricity the ratio is too coarse: `unknown` (no value), not 0 and not
    # unavailable (owner).
    Case(name="efficiency_is_unknown_under_one_kwh_electricity",
         inputs={"yield_inc": 9, "elec_inc": 0.5},
         expect={"yield_daily": near(9), "elec_daily": near(0.5), "efficiency": _UNKNOWN}),
    # The floor's boundary: 0.99 kWh → unknown; +0.01 → exactly 1 kWh → (9 + 1) / 1 = 10.0.
    Case(name="efficiency_floor_boundary_is_one_kwh",
         inputs={"yield_inc": 9, "elec_inc": 0.99},
         expect={"elec_daily": near(0.99), "efficiency": _UNKNOWN},
         then=[Step(inputs={"yield_inc": 0, "elec_inc": 0.01},
                    expect={"elec_daily": near(1.0), "efficiency": near(10.0)})]),
    # (10 + 3) / 3 → 4.33 (rounded to 2 decimals).
    Case(name="efficiency_is_rounded_to_two_decimals",
         inputs={"yield_inc": 10, "elec_inc": 3}, expect={"efficiency": near(4.33)}),
]
# The Docker average-run and efficiency tests had two steps each: the average one is a case with
# a step; the efficiency one is two cases (its 2nd step changed only the electricity).


async def test_compressor_table(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """All compressor/cycling cases on one HA; every failing case is listed in the one assert."""
    ids = _ids(ha, _COMPRESSOR_TABLE.outputs)
    failures: list[str] = []
    topics = [inp.topic for inp in _COMPRESSOR_TABLE.inputs.values()]
    await wait_subscribed(ha, broker, *topics)
    # Startup phase (Docker `stop_temp…`, its "missing input" step): ebusd registers have no
    # expire_after, so "missing" is a register that never arrived (unknown), as after a restart
    # before the first poll. The setpoint is there, the hysteresis is not → unavailable.
    await publish(ha, broker, _COMPRESSOR_TABLE.inputs["flow_desired"].topic, "27.5;45;on;on;24")
    await mqtt_sync(ha, broker)
    failures += check_states(ha, ids, {"stop_temp": _UNAV},
                             "stop_temp_is_unavailable_while_the_hysteresis_is_missing")
    # First counter values initialise the two meters (the first reading only sets the start).
    await _publish_all(ha, broker, _COMPRESSOR_TABLE, _counters(dict(_COMPRESSOR_TABLE.reset)))
    await mqtt_sync(ha, broker)
    failures += await _run_table(ha, broker, clock, _COMPRESSOR_TABLE, COMPRESSOR_CASES, ids)
    assert not failures, f"{len(failures)} compressor check(s) failed:\n" + "\n".join(failures)


# ── 3. Cooling interlock: binary_sensor.heating_cooling_active ───────────────────────────
_COOLING_TABLE = Table(
    inputs={
        "hvac": _HVAC,
        "demand": _ebus("uih/CoolingDemand"),
        "request": _ebus("mc/CoolingRequestHc2"),
        "uih": _ebus("uih/CoolingActive"),
    },
    outputs={"cooling": ("binary_sensor", "template", "heating_cooling_active")},
    defaults={"hvac": "off", "demand": "0", "request": "off", "uih": "no"},
    # Reset: every signal on, so each case's first step ("all off → off") is a real change.
    reset={"hvac": "cooling", "demand": "1", "request": "on", "uih": "yes"},
    reset_expect={"cooling": _ON},
)
# Every case: all four signals off → off, then one signal → on. The first is the Docker test;
# the other four are new (each signal alone, and the raw enum number for cooling).
COOLING_CASES = [
    Case(name="cooling_interlock_follows_the_machine_not_the_setting", expect={"cooling": _OFF},
         then=[Step(inputs={"hvac": "cooling"}, expect={"cooling": _ON})]),
    Case(name="cooling_interlock_hvac_action_raw_number", expect={"cooling": _OFF},
         then=[Step(inputs={"hvac": "1"}, expect={"cooling": _ON})]),
    Case(name="cooling_interlock_cooling_demand", expect={"cooling": _OFF},
         then=[Step(inputs={"demand": "1"}, expect={"cooling": _ON})]),
    Case(name="cooling_interlock_cooling_request", expect={"cooling": _OFF},
         then=[Step(inputs={"request": "on"}, expect={"cooling": _ON})]),
    Case(name="cooling_interlock_uih_cooling_active", expect={"cooling": _OFF},
         then=[Step(inputs={"uih": "true"}, expect={"cooling": _ON})]),
]


# The season comes from the REAL heating_cooling_indicator (seeded 48h mean): also runs under
# `--package heating_cooling_indicator`.
@pytest.mark.package("heating_cooling_indicator")
async def test_cooling_interlock(ha: HomeAssistant, broker: Broker) -> None:
    """All interlock cases on one HA; every failing case is listed in the one assert."""
    failures = await _run_table(ha, broker, None, _COOLING_TABLE, COOLING_CASES,
                                _ids(ha, _COOLING_TABLE.outputs))
    assert not failures, f"{len(failures)} interlock check(s) failed:\n" + "\n".join(failures)


# ── 3a. Season gate and control state ────────────────────────────────────────────────────
# binary_sensor.heating_season_active and sensor.heating_control_state. The season is the REAL
# sensor.heating_cooling_indicator, driven through its seeded 48h mean (thresholds 12 / 16 / 20
# from the baseline); pinning the indicator would make its self-referencing template walk back.
# The reset goes back to neutral (14) first; a case that leaves neutral for active_cooling
# steps back down to neutral again. "ebusd offline" is a real 15 min silence of ehp/Status
# (Clock), the others are real registers: ehp/Status (hcmode), ehp/Comp, ehp/Hc1Pump and the
# Loxone warm_enough flag.
_MEAN = "sensor.wheatherstation_outdoor_temperature_48h_mean"
_TEMP = {"unit_of_measurement": "°C", "device_class": "temperature"}


def _mean(value: float | None) -> dict[str, SeedValue]:
    """Seed of the 48h mean (non-MQTT source); None seeds `unavailable` (indicator unavailable)."""
    return {_MEAN: ("unavailable", {}) if value is None else (str(value), _TEMP)}


# Same topic as _HVAC, with the 900 s liveness window of binary_sensor.heating_ebusd_online as
# its expiry: a case that lists it in `expire` leaves ebusd silent for longer than that.
_HVAC_LIVE = Input("ebusd/ehp/Status", 901, _status)
_WARM_ENOUGH = Input("loxone/heating/warm_enough", None, str)
_THRESHOLDS = {
    "input_number.heating_indicator_heating_below": 12,
    "input_number.heating_indicator_passive_cooling_above": 16,
    "input_number.heating_indicator_active_cooling_above": 20,
}
_STATE_TABLE = Table(
    inputs={"hvac": _HVAC_LIVE, "comp": _COMP, "pump": _PUMP, "warm": _WARM_ENOUGH},
    outputs={
        "season": ("binary_sensor", "template", "heating_season_active"),
        "state": ("sensor", "template", "heating_control_state"),
        "indicator": ("sensor", "template", "heating_cooling_indicator"),
    },
    defaults={"hvac": "heat", "comp": "off", "pump": "off", "warm": "OFF"},
    # Reset: ebusd live, nothing running, not warm, neutral → heating (no case starts there
    # except the plain heating one, which is a real change from the previous case's state).
    reset={"hvac": "heat", "comp": "off", "pump": "off", "warm": "OFF"},
    reset_seeds=_mean(14.0),
    reset_expect={"indicator": is_state("neutral"), "season": _ON, "state": is_state("heating")},
)
_SEASON_OFF = {"season": _OFF, "state": is_state("off_season")}
_NEUTRAL_BACK = Step(seeds=_mean(14.0), expect={"indicator": is_state("neutral"), "season": _ON})
STATE_CASES = [
    # Season: on for active_heating and neutral, off for both cooling states, unavailable with the
    # indicator (availability gate; an unavailable input is "not season" for the control state).
    Case(name="season_neutral_is_on", expect={"indicator": is_state("neutral"), "season": _ON}),
    Case(name="season_active_heating_is_on", seeds=_mean(8.0),
         expect={"indicator": is_state("active_heating"), "season": _ON}),
    Case(name="season_passive_cooling_is_off", seeds=_mean(18.0),
         expect={"indicator": is_state("passive_cooling"), "season": _OFF}),
    Case(name="season_active_cooling_is_off", seeds=_mean(18.0),
         expect={"indicator": is_state("passive_cooling"), "season": _OFF},
         then=[Step(seeds=_mean(22.0),
                    expect={"indicator": is_state("active_cooling"), "season": _OFF}),
               Step(seeds=_mean(18.0), expect={"indicator": is_state("passive_cooling")}),
               _NEUTRAL_BACK]),
    Case(name="season_unavailable_indicator_is_unavailable", seeds=_mean(None),
         expect={"indicator": _UNAV, "season": _UNAV, "state": is_state("off_season")}),
    # Control state, one row per state of the template (first match wins).
    Case(name="state_heating", expect={"state": is_state("heating")}),
    Case(name="state_warm_enough", inputs={"warm": "ON"}, expect={"state": is_state("warm_enough")}),
    Case(name="state_hot_water", inputs={"comp": "on", "pump": "on", "hvac": "water"},
         expect={"state": is_state("hot_water")}),
    Case(name="state_off_season", seeds=_mean(18.0), expect=_SEASON_OFF),
    Case(name="state_cooling", inputs={"pump": "on", "hvac": "cooling"},
         expect={"state": is_state("cooling")}),
    Case(name="state_ebusd_offline", expire=frozenset({"hvac"}),
         expect={"state": is_state("ebusd_offline")}),
    # Precedence, each against the next lower row.
    Case(name="ebusd_offline_wins_over_cooling", inputs={"pump": "on", "hvac": "cooling"},
         expire=frozenset({"hvac"}), expect={"state": is_state("ebusd_offline")}),
    Case(name="cooling_wins_over_off_season", seeds=_mean(18.0),
         inputs={"pump": "on", "hvac": "cooling"}, expect={"state": is_state("cooling")}),
    Case(name="off_season_wins_over_hot_water", seeds=_mean(18.0),
         inputs={"comp": "on", "pump": "on", "hvac": "water"}, expect=_SEASON_OFF),
    Case(name="hot_water_wins_over_warm_enough",
         inputs={"warm": "ON", "comp": "on", "pump": "on", "hvac": "water"},
         expect={"state": is_state("hot_water")}),
]


async def test_season_and_control_state(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """All season / control-state cases on one HA; every failing case is listed in the one assert."""
    # The indicator thresholds (production values; no baseline, whose actions do not run on the
    # frozen clock).
    for eid, value in _THRESHOLDS.items():
        await ha.services.async_call("input_number", "set_value",
                                     {"entity_id": eid, "value": value}, blocking=True)
    failures = await _run_table(ha, broker, clock, _STATE_TABLE, STATE_CASES,
                                _ids(ha, _STATE_TABLE.outputs))
    assert not failures, f"{len(failures)} season/control-state check(s) failed:\n" + "\n".join(failures)


# ── 3b. Energy mode: sensor.heating_energy_mode ──────────────────────────────────────────
_MODE_TABLE = Table(
    inputs={"comp": _COMP, "pump": _PUMP, "hvac": _HVAC},
    outputs={"mode": ("sensor", "template", "heating_energy_mode")},
    defaults={"comp": "off", "pump": "off", "hvac": "heat"},
    # Reset: hcmode raw 7 (unmapped → unknown) makes the mode unavailable, which no case expects.
    reset={"comp": "on", "pump": "on", "hvac": "7"},
    reset_expect={"mode": _UNAV},
)
_MODE = {m: is_state(m) for m in
         ("active_heating", "passive_heating", "water_heating", "cooling", "off")}
# One case per row of the mode table (first match wins), the row order, raw enum numbers and
# ebusd's raw on/off numbers. → doc/heating/design.md#HPB-2
MODE_CASES = [
    Case(name="compressor_heating_is_active_heating", inputs={"comp": "on", "pump": "on"},
         expect={"mode": _MODE["active_heating"]}),
    Case(name="compressor_hot_water_is_water_heating",
         inputs={"comp": "on", "pump": "on", "hvac": "water"},
         expect={"mode": _MODE["water_heating"]}),
    Case(name="compressor_hot_water_raw_enum", inputs={"comp": "on", "hvac": "4"},
         expect={"mode": _MODE["water_heating"]}),
    Case(name="pump_only_is_passive_heating", inputs={"pump": "on"},
         expect={"mode": _MODE["passive_heating"]}),
    Case(name="pump_only_in_hot_water_is_the_run_on", inputs={"pump": "on", "hvac": "water"},
         expect={"mode": _MODE["water_heating"]}),
    Case(name="pump_while_cooling_is_cooling", inputs={"pump": "on", "hvac": "cooling"},
         expect={"mode": _MODE["cooling"]}),
    Case(name="pump_while_cooling_raw_enum", inputs={"pump": "on", "hvac": "1"},
         expect={"mode": _MODE["cooling"]}),
    Case(name="nothing_running_is_off", expect={"mode": _MODE["off"]}),
    Case(name="cooling_without_pump_is_off", inputs={"hvac": "cooling"},
         expect={"mode": _MODE["off"]}),
    # Row order: the compressor wins over the cooling indicator (passive cooling never runs it).
    Case(name="compressor_wins_over_cooling", inputs={"comp": "on", "pump": "on", "hvac": "cooling"},
         expect={"mode": _MODE["active_heating"]}),
    # ebusd raw numbers for on/off; an unrecognised payload is ignored (last value kept).
    Case(name="raw_numbers_and_garbage", inputs={"comp": "1", "pump": "0"},
         expect={"mode": _MODE["active_heating"]},
         then=[Step(inputs={"comp": "n/a"}, expect={"mode": _MODE["active_heating"]}),
               Step(inputs={"comp": "0"}, expect={"mode": _MODE["off"]})]),
]


async def test_energy_mode(ha: HomeAssistant, broker: Broker) -> None:
    """All energy-mode cases on one HA; every failing case is listed in the one assert."""
    failures = await _run_table(ha, broker, None, _MODE_TABLE, MODE_CASES,
                                _ids(ha, _MODE_TABLE.outputs))
    assert not failures, f"{len(failures)} energy-mode check(s) failed:\n" + "\n".join(failures)


# Per-mode meter outputs: (sensor, utility_meter, "<meter unique_id>_<mode>"), modes in select
# order. Electricity keeps all five energy modes; yield books the active heating cycle
# (compressor) and the passive heating cycle (circulation pump only) to one `space_heating`.
_ELECTRICITY_MODES = ("active_heating", "passive_heating", "water_heating", "cooling", "off")
_YIELD_MODES = ("space_heating", "water_heating", "cooling", "off")
_HEATING_CYCLES = ("active_heating", "passive_heating")


def _yield_mode(mode: str) -> str:
    """The yield select's option for an energy mode: either heating cycle → `space_heating`."""
    return "space_heating" if mode in _HEATING_CYCLES else mode


def _no_mode(state: str) -> bool:
    """'unavailable' or 'unknown'"""  # predicate docstring = the "want" of a failure message
    return state in ("unavailable", "unknown")


def _mode_ids(hass: HomeAssistant, meter: str, modes: tuple[str, ...]) -> dict[str, str]:
    """Registry ids of one per-mode meter's sensors, keyed by mode."""
    return {m: entity_id(hass, "sensor", "utility_meter", f"{meter}_{m}") for m in modes}


async def test_energy_split_by_mode(ha: HomeAssistant, broker: Broker) -> None:
    """Electricity and yield are booked to the mode active when each increment arrives.

    Real chain: ebusd/Shelly payloads → energy mode → the automation that sets the two mode
    selects → the two per-mode `utility_meter`s → the two per-mode SPFs (and the combined one;
    SPF = (yield + electricity) / electricity). The electricity select follows the energy mode; the yield select is
    `space_heating` for the active and the passive heating cycle, else the mode.
    Steps (electricity kWh / yield kWh): passive 0.2 / 0; active 0.79 / 6; then the regression
    (owner's bug): the mode turns passive and only THEN YieldTotal adds the active cycle's last
    1 kWh (with 0.01 kWh electricity) → booked to space heating, cooling/off stay 0; hot water
    0.99 / 3; run-on 0.01 / 0; cooling 0.3 / 0; off 0.05 / 0. The floor (< 1 kWh → `unknown`)
    is crossed at exactly 1 kWh by space heating (0.99 → 1.0) and hot water (0.99 → 1.0).
    """
    yield_in = _COMPRESSOR_TABLE.inputs["yield"]
    elec = _mode_ids(ha, "heating_electricity_by_mode", _ELECTRICITY_MODES)
    heat = _mode_ids(ha, "heating_yield_by_mode", _YIELD_MODES)
    ids = {f"elec_{m}": e for m, e in elec.items()} | {f"yield_{m}": e for m, e in heat.items()}
    ids |= {"mode": entity_id(ha, "sensor", "template", "heating_energy_mode"),
            "select_elec": "select.heating_electricity_by_mode",
            "select_yield": "select.heating_yield_by_mode",
            "space": entity_id(ha, "sensor", "template", "space_heating_efficiency_today"),
            "dhw": entity_id(ha, "sensor", "template", "hot_water_efficiency_today"),
            "combined": entity_id(ha, "sensor", "template", "heating_efficiency_today")}
    failures: list[str] = []
    # Structure: the selects offer exactly the meters' modes, in order; the active and passive
    # heating cycle have no yield sensor of their own (one `space_heating` bucket).
    for select, modes in (("select_elec", _ELECTRICITY_MODES), ("select_yield", _YIELD_MODES)):
        state = ha.states.get(ids[select])
        options = state.attributes.get("options") if state else None
        if options != list(modes):
            failures.append(f"structure: {ids[select]} options = {options!r}, want {list(modes)!r}")
    registry = er.async_get(ha)
    for cycle in ("active_heating", "passive_heating"):
        if eid := registry.async_get_entity_id("sensor", "utility_meter",
                                               f"heating_yield_by_mode_{cycle}"):
            failures.append(f"structure: {eid} exists, want no yield sensor for {cycle}")
    await wait_subscribed(ha, broker, _COMP.topic, _PUMP.topic, _HVAC.topic, yield_in.topic,
                          _HEAT_ENERGY.topic)
    counters = {"wh": 1_000_000.0, "kwh": 60000}

    async def switch(where: str, comp: str, pump: str, hvac: str, mode: str) -> None:
        """Set the energy mode; check both selects followed (yield: heating cycles → space)."""
        await _send(ha, broker, (_COMP, comp), (_PUMP, pump), (_HVAC, hvac))
        yield_mode = _yield_mode(mode)
        failures.extend(check_states(ha, ids, {"mode": is_state(mode),
                                               "select_elec": is_state(mode),
                                               "select_yield": is_state(yield_mode)}, where))

    async def energy(where: str, elec_kwh: float, yield_kwh: int,
                     **want: Callable[[str], bool]) -> None:
        """Add electricity (Shelly Wh counter) and yield (YieldTotal kWh), then check `want`."""
        # Rounded: 0.79 * 1000 is 790.0000000000001 in binary floating point.
        counters["wh"] = round(counters["wh"] + elec_kwh * 1000, 3)
        counters["kwh"] += yield_kwh
        await _send(ha, broker, (_HEAT_ENERGY, counters["wh"]), (yield_in, counters["kwh"]))
        failures.extend(check_states(ha, ids, want, where))

    # First readings only initialise the meters (every mode starts at 0).
    await _send(ha, broker, (_HEAT_ENERGY, counters["wh"]), (yield_in, counters["kwh"]))
    # Passive heating cycle: 0.2 kWh electricity, no yield; every efficiency below its floor.
    await switch("passive heating", "off", "on", "heat", "passive_heating")
    await energy("passive heating", 0.2, 0, elec_passive_heating=near(0.2),
                 space=_UNKNOWN, dhw=_UNKNOWN, combined=_UNKNOWN)
    # Active heating cycle: +0.79 kWh → space-heating electricity 0.99 kWh, still below the floor.
    await switch("active heating", "on", "on", "heat", "active_heating")
    await energy("active heating", 0.79, 6, elec_active_heating=near(0.79),
                 yield_space_heating=near(6), space=_UNKNOWN, combined=_UNKNOWN)
    # Regression (owner's bug): the compressor stops, the mode turns passive, and only THEN the
    # active cycle's last kWh of YieldTotal arrives: it is space heating, not cooling/off. The
    # yield select must not move on the active → passive switch. +0.01 kWh → exactly 1 kWh.
    await switch("active → passive heating", "off", "on", "heat", "passive_heating")
    await energy("late yield after active → passive", 0.01, 1,
                 yield_space_heating=near(7), yield_cooling=near(0), yield_off=near(0),
                 yield_water_heating=near(0), elec_passive_heating=near(0.21),
                 space=near(8.0), combined=near(8.0))
    # Hot water: 0.99 kWh → below the floor; the run-on's 0.01 kWh reaches exactly 1 kWh.
    await switch("water heating", "on", "on", "water", "water_heating")
    await energy("water heating", 0.99, 3, yield_water_heating=near(3), dhw=_UNKNOWN,
                 space=near(8.0))
    await switch("hot-water run-on", "off", "on", "water", "water_heating")
    await energy("hot-water run-on", 0.01, 0, elec_water_heating=near(1.0), dhw=near(4.0))
    await switch("cooling", "off", "on", "cooling", "cooling")
    await energy("cooling", 0.3, 0, elec_cooling=near(0.3))
    await switch("off", "off", "off", "off", "off")
    await energy("off", 0.05, 0, elec_off=near(0.05))
    # An unavailable mode (hcmode raw 7 is unmapped) leaves both selects where they were. hcmode
    # goes first: compressor on under hcmode `off` would be a real active_heating in between.
    await _send(ha, broker, (_HVAC, "7"), (_COMP, "on"), (_PUMP, "on"))
    failures.extend(check_states(ha, ids, {"mode": _no_mode,
                                           "select_elec": is_state("off"),
                                           "select_yield": is_state("off")},
                                 "mode unavailable"))
    # Totals: electricity 0.79 + 0.21 + 1.0 + 0.3 + 0.05 = 2.35 kWh, yield 7 + 3 = 10 kWh.
    # SPF: space (7 + 1) / 1 = 8.0, hot water (3 + 1) / 1 = 4.0, combined 12.35 / 2.35 = 5.26.
    want = {"elec_active_heating": near(0.79), "elec_passive_heating": near(0.21),
            "elec_water_heating": near(1.0), "elec_cooling": near(0.3), "elec_off": near(0.05),
            "yield_space_heating": near(7), "yield_water_heating": near(3),
            "yield_cooling": near(0), "yield_off": near(0),
            "space": near(8.0), "dhw": near(4.0), "combined": near(5.26)}
    failures.extend(check_states(ha, ids, want, "after all modes"))
    assert not failures, f"{len(failures)} energy-split check(s) failed:\n" + "\n".join(failures)


# ── 5. Clock-dependent sensors ───────────────────────────────────────────────────────────
# Each test is ONE fresh HA (delays, `last_changed` spans, recorder history, meters).
# The clock is frozen right after start (`clock` fixture) and moved explicitly, so every delay
# and span is exact. Inputs that expire (Shelly power, 120 s) are republished during
# long waits, as the devices do (`Clock.hold`).
_RETURN = Input("ebusd/ehp/HcReturnTemp", None, lambda t: f"{t};ok")  # field 1 = sensor status


async def _send(hass: HomeAssistant, broker: Broker, *values: tuple[Input, Any]) -> None:
    """Publish each (input, value) as its device payload, then wait until HA handled them all."""
    for inp, value in values:
        await publish(hass, broker, inp.topic, inp.payload(value))
    await mqtt_sync(hass, broker)



async def test_return_temp_mask_follows_energy_mode(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """The valid return temperature is unavailable exactly while the energy mode is water_heating.

    Hot-water charging (compressor on or the pump run-on, hcmode `water`) is masked at once and
    released 5 min after the mode flips (`heating_return_temp_masked`, delay_off); heating,
    passive heating and a run without the DHW mode show the raw return. An unavailable energy mode (raw
    hcmode 7, unmapped) also masks: we cannot tell whether hot water runs. Replaces the
    `heating_dhw_active` mask (25 min delay_off, `hwc/Status` input), which was dropped.
    """
    valid = entity_id(ha, "sensor", "template", "heating_circuit_return_temp_valid")
    mode = entity_id(ha, "sensor", "template", "heating_energy_mode")
    await wait_subscribed(ha, broker, _RETURN.topic, _HVAC.topic, _COMP.topic, _PUMP.topic)
    failures: list[str] = []

    def check(where: str, want_mode: str, want_valid: Callable[[str], bool]) -> None:
        """Record a failure unless the energy mode and the valid return show the wanted states."""
        failures.extend(check_states(ha, {"mode": mode, "valid": valid},
                                     {"mode": is_state(want_mode), "valid": want_valid}, where))

    async def refresh() -> None:
        """Republish the return temperature (MQTT `expire_after`)."""
        await _send(ha, broker, (_RETURN, 26.1))

    # Pump circulating, compressor off, hcmode heat: passive heating, the return is shown. The
    # mask starts on (no energy mode at boot) and releases 5 min after the mode appears.
    await _send(ha, broker, (_RETURN, 24.9), (_HVAC, "heat"), (_COMP, "off"), (_PUMP, "on"))
    await clock.hold(5 * 60 + 1, refresh)
    await _send(ha, broker, (_RETURN, 24.9))
    check("passive heating", "passive_heating", near(24.9))
    # A heating run: shown.
    await _send(ha, broker, (_COMP, "on"))
    check("heating run", "active_heating", near(24.9))
    # Hot water with the compressor on: masked at once, whatever the return reads.
    await _send(ha, broker, (_HVAC, "water"))
    check("hot water, compressor on", "water_heating", _UNAV)
    await _send(ha, broker, (_RETURN, 48.0))
    check("return climbing during hot water", "water_heating", _UNAV)
    # Hot-water run-on (compressor off, pump on, hcmode still water): still masked.
    await _send(ha, broker, (_COMP, "off"))
    check("hot-water run-on", "water_heating", _UNAV)
    # The mode flips back to heating: still masked for the 5 min delay_off, then the current return.
    await _send(ha, broker, (_HVAC, "heat"), (_RETURN, 26.1))
    check("held right after the flip", "passive_heating", _UNAV)
    await clock.hold(4 * 60, refresh)
    check("held 4 min after the flip", "passive_heating", _UNAV)
    await clock.hold(61, refresh)
    check("released 5 min after the flip", "passive_heating", near(26.1))
    # An unmapped hcmode leaves the energy mode unavailable (an input has no value): masked.
    await _send(ha, broker, (_HVAC, "7"))
    check("unavailable energy mode", "unavailable", _UNAV)
    assert not failures, f"{len(failures)} return-mask check(s) failed:\n" + "\n".join(failures)


def _clamp(watts: float) -> tuple[tuple[Input, Any], tuple[Input, Any]]:
    """A compressor state as the two devices report it: the clamp and ehp/Comp (on above 500 W)."""
    return (_HEAT, watts), (_COMP, "on" if watts > 500 else "off")


async def _compressor_run(
    hass: HomeAssistant, broker: Broker, clock: Clock, *, mode: str, watts: float, minutes: float,
) -> None:
    """One compressor run: hcmode `mode` at `watts` on the clamp for exactly `minutes`.

    The clamp (`em:0`, expire_after 120 s) is republished every minute during the run, as the
    Shelly does; the same value does not change the state, so `last_changed` stays at the start.
    """
    async def refresh() -> None:
        """Republish the mode and the clamp (same values: no state change)."""
        await _send(hass, broker, (_HVAC, mode), *_clamp(watts))

    await clock.hold(minutes * 60, refresh)


async def test_last_run(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """`heating_compressor_last_run` measures a compressor run from its own on→off transition.

    The run is `ehp/Comp` on→off whatever the mode, so a hot-water run counts and a run that
    rolls heating → hot water → heating is one run. The frozen clock makes each span exact
    (Docker: 6.5…8.0 min for a 7 min run).
    """
    ids = {"last_run": entity_id(ha, "sensor", "template", "heating_compressor_last_run")}
    await wait_subscribed(ha, broker, _HVAC.topic, _HEAT.topic, _COMP.topic, _PUMP.topic)
    await _send(ha, broker, (_PUMP, "on"))
    failures: list[str] = []

    def check(where: str, **want: Callable[[str], bool]) -> None:
        """Record a failure for every entity (key of `ids`) not matching its predicate."""
        failures.extend(check_states(ha, ids, want, where))

    # Idle circulation (83 W, heating mode): not running; no run has ended yet.
    await _send(ha, broker, (_HVAC, "heat"), *_clamp(83))
    check("idle", last_run=is_state("unknown"))

    # 1. A 7 min heating run (1.8 kW) is reported as 7.0 min when it ends.
    await _send(ha, broker, *_clamp(1800))
    await _compressor_run(ha, broker, clock, mode="heat", watts=1800, minutes=7)
    await _send(ha, broker, *_clamp(83))
    check("7 min heating run ends", last_run=near(7.0))

    # 2. A 30 min hot-water run (3.5 kW, hcmode water) is a compressor run like any other.
    await _send(ha, broker, (_HVAC, "water"), *_clamp(3500))
    await _compressor_run(ha, broker, clock, mode="water", watts=3500, minutes=30)
    await _send(ha, broker, *_clamp(83))
    check("30 min hot-water run ends", last_run=near(30.0))

    # 3. Heating 5 min → hot water 10 min → heating 4 min with the compressor never stopping is
    #    ONE run of 19 min; the mode flips do not end it.
    await _send(ha, broker, (_HVAC, "heat"), *_clamp(1800))
    await _compressor_run(ha, broker, clock, mode="heat", watts=1800, minutes=5)
    check("heating before the flip", last_run=near(30.0))
    await _compressor_run(ha, broker, clock, mode="water", watts=3500, minutes=10)
    check("hot water after the flip", last_run=near(30.0))
    await _compressor_run(ha, broker, clock, mode="heat", watts=1800, minutes=4)
    await _send(ha, broker, *_clamp(83))
    check("rolled-over run ends", last_run=near(19.0))

    # 4. The clamp alone (a 3 min power spike with ehp/Comp off) is not a compressor run: last
    #    run keeps the 19.0 (pins the source: a trigger on the clamp power would report ~3 here).
    async def spike() -> None:
        """Republish the clamp (expire_after 120 s) like the Shelly; ehp/Comp stays off."""
        await _send(ha, broker, (_HEAT, 1800))

    await clock.hold(180, spike)
    await _send(ha, broker, (_HEAT, 83))
    check("clamp spike without ehp/Comp", last_run=near(19.0))
    assert not failures, f"{len(failures)} last-run check(s) failed:\n" + "\n".join(failures)


async def test_cycling_history_stats(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """Runtime, average run and duty cycle from the REAL history_stats (recorder) and meters.

    Runtime is the compressor's on-time (`ehp/Comp`, all modes); the average divides it by the
    daily heating + hot-water start counters, fed over the broker like the machine does. Run A
    is heating 10 min → hot water 15 min → heating 5 min with the compressor never stopping: one
    start, 30 min of runtime (the mode flips must not split it). Then a 20 min heating run and
    a 15 min hot-water run → 3 starts, 65 min, average 21.7 min; the 24 h duty cycle is the same
    65 min (compressor on-time, all modes). The recorder is `recorder_mock` (in-memory
    SQLite); every read follows `async_wait_recording_done`, so the states are committed before
    history_stats queries them. Starts at 10:00 tomorrow so all runs fall on one day
    (`today_at()`).
    """
    ids = {"runtime": entity_id(ha, "sensor", "history_stats",
                                "heating_compressor_runtime_today"),
           "duty": entity_id(ha, "sensor", "history_stats", "heating_compressor_duty_cycle_24h"),
           "average": entity_id(ha, "sensor", "template", "heating_compressor_average_run_today")}
    await clock.move_to(local_at(next_day(), 10))
    await wait_subscribed(ha, broker, _HVAC.topic, _HEAT.topic, _COMP.topic, _PUMP.topic,
                          _STARTS_HC.topic, _STARTS_HWC.topic)
    # First counter readings only set the daily meters' start.
    await _send(ha, broker, (_STARTS_HC, 13000), (_STARTS_HWC, 9000), (_PUMP, "on"))
    failures: list[str] = []

    async def check(where: str, **want: Callable[[str], bool]) -> None:
        """Commit the recorder's queue, then compare (history_stats reads from it)."""
        await async_wait_recording_done(ha)
        failures.extend(check_states(ha, ids, want, where))

    await _send(ha, broker, (_HVAC, "heat"), *_clamp(83))
    await clock.advance(60)
    await check("no run today", runtime=near(0), average=near(0))
    # Run A: one start (counted in heating mode), compressor on throughout the mode changes.
    await _send(ha, broker, (_STARTS_HC, 13001), *_clamp(1800))
    await _compressor_run(ha, broker, clock, mode="heat", watts=1800, minutes=10)
    await _compressor_run(ha, broker, clock, mode="water", watts=3500, minutes=15)
    await _compressor_run(ha, broker, clock, mode="heat", watts=1800, minutes=5)
    await _send(ha, broker, (_HVAC, "heat"), *_clamp(83))
    await clock.advance(60)
    await check("heating → hot water → heating is one 30 min run",
                runtime=near(0.5), average=near(30.0))
    await _compressor_run(ha, broker, clock, mode="heat", watts=83, minutes=5)
    # Run B (heating) and run C (hot water only), each with its own counter.
    await _send(ha, broker, (_STARTS_HC, 13002), *_clamp(1800))
    await _compressor_run(ha, broker, clock, mode="heat", watts=1800, minutes=20)
    await _compressor_run(ha, broker, clock, mode="heat", watts=83, minutes=5)
    await _send(ha, broker, (_STARTS_HWC, 9001), (_HVAC, "water"), *_clamp(3500))
    await _compressor_run(ha, broker, clock, mode="water", watts=3500, minutes=15)
    await _send(ha, broker, (_HVAC, "heat"), *_clamp(83))
    await clock.advance(60)
    await check("three starts, 65 min on-time", runtime=near(65 / 60, 0.01),
                average=near(round(65 / 3, 1), 0.05),
                duty=near(round(65 / 1440 * 100, 1), 0.05))
    assert not failures, f"{len(failures)} cycling check(s) failed:\n" + "\n".join(failures)


async def test_history_stats_read_back_from_recorder(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """After a reload the history_stats sensors get their value from the RECORDED history only.

    history_stats follows live state events and queries the recorder just once, on its first
    update (`HistoryStats.async_update`, `_has_recorder_data` False). `history_stats.reload`
    (`async_setup_reload_service`) resets the platform: new entities with an empty cache, so
    their first update is a database read. Two heating runs of 10 and 20 min and one hot-water
    run are recorded first (committed by `async_wait_recording_done`), then the platform is
    reloaded; the literal anchors (0.75 h, 0.75/24 duty) can only come from the database,
    so a source missing from the filtered test recorder (`history_sources()` in conftest.py)
    fails here, not only in the structural guards of test_recorder_filter.py.
    """
    ids = {"runtime": entity_id(ha, "sensor", "history_stats",
                                "heating_compressor_runtime_today"),
           "duty": entity_id(ha, "sensor", "history_stats", "heating_compressor_duty_cycle_24h")}
    # Same runs as test_cycling_history_stats (energy-mode driven: ehp/Comp + Hc1Pump + clamp).
    await clock.move_to(local_at(next_day(), 10))
    await wait_subscribed(ha, broker, _HVAC.topic, _HEAT.topic, _COMP.topic, _PUMP.topic)
    await _send(ha, broker, (_PUMP, "on"))
    await _send(ha, broker, (_HVAC, "heat"), *_clamp(83))
    await clock.advance(60)
    for minutes in (10, 20):
        await _send(ha, broker, *_clamp(1800))
        await _compressor_run(ha, broker, clock, mode="heat", watts=1800, minutes=minutes)
        await _send(ha, broker, *_clamp(83))
        await _compressor_run(ha, broker, clock, mode="heat", watts=83, minutes=5)
    # A hot-water run is part of the compressor runtime (ehp/Comp, any mode).
    await _send(ha, broker, (_HVAC, "water"), *_clamp(3500))
    await _compressor_run(ha, broker, clock, mode="water", watts=3500, minutes=15)
    await _send(ha, broker, *_clamp(83))
    await clock.advance(60)
    await async_wait_recording_done(ha)
    live = check_states(ha, ids, {"runtime": near(0.75)}, "before reload")
    assert not live, "precondition failed:\n" + "\n".join(live)
    # Reset the platform: the new sensors have no live history, only the database.
    await ha.services.async_call("history_stats", "reload", blocking=True)
    await ha.async_block_till_done()
    failures = check_states(
        ha, ids,
        {"runtime": near(0.75), "duty": near(round(0.75 / 24 * 100, 1), 0.05)},
        "after reload (database read)",
    )
    assert not failures, f"{len(failures)} read-back check(s) failed:\n" + "\n".join(failures)


async def test_daily_meters_reset_at_midnight(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """The daily utility meters behind the efficiency reset at local midnight (`cycle: daily`).

    New. The compressor table resets them with `utility_meter.reset`; here the real cycle does
    it: 9 kWh yield / 3 kWh electricity during the day (SPF (9 + 3) / 3 = 4.0), the clock crosses
    midnight → both meters 0, SPF `unknown` (0 kWh is below the 1 kWh floor), then the
    next increments count from 0. The per-mode meters reset the same way: with no energy-mode
    input each select stays at its first option (electricity `active_heating`, yield
    `space_heating`), which collects everything here.
    """
    ids = {"yield": entity_id(ha, "sensor", "utility_meter", "heating_yield_daily_single_tariff"),
           "elec": entity_id(ha, "sensor", "utility_meter",
                             "heating_electricity_daily_single_tariff"),
           "efficiency": entity_id(ha, "sensor", "template", "heating_efficiency_today"),
           "yield_space": _mode_ids(ha, "heating_yield_by_mode", _YIELD_MODES)["space_heating"],
           "elec_active": _mode_ids(ha, "heating_electricity_by_mode",
                                    _ELECTRICITY_MODES)["active_heating"],
           "select_yield": "select.heating_yield_by_mode"}
    yield_in = _COMPRESSOR_TABLE.inputs["yield"]
    await clock.move_to(local_at(next_day(), 22))
    await wait_subscribed(ha, broker, yield_in.topic, _HEAT_ENERGY.topic)
    failures: list[str] = []

    def check(where: str, **want: Callable[[str], bool]) -> None:
        """Record a failure for every entity (key of `ids`) not matching its predicate."""
        failures.extend(check_states(ha, ids, want, where))

    # First readings only set the meters' start; then +9 kWh heat, +3 kWh electricity.
    await _send(ha, broker, (yield_in, 60000), (_HEAT_ENERGY, 1_000_000.0))
    await _send(ha, broker, (yield_in, 60009), (_HEAT_ENERGY, 1_003_000.0))
    check("evening", **{"yield": near(9), "elec": near(3), "efficiency": near(4.0),
                        "yield_space": near(9), "elec_active": near(3),
                        "select_yield": is_state("space_heating")})
    # Cross local midnight (22:00 → 00:00:30); the Shelly counter expires (120 s), so it is
    # republished afterwards with an unchanged value.
    await clock.move_to(local_at(next_day(after=next_day()), 0, 0, 30))
    await _send(ha, broker, (_HEAT_ENERGY, 1_003_000.0))
    check("after midnight", **{"yield": near(0), "elec": near(0), "efficiency": _UNKNOWN,
                               "yield_space": near(0), "elec_active": near(0),
                               "select_yield": is_state("space_heating")})
    await _send(ha, broker, (yield_in, 60013), (_HEAT_ENERGY, 1_005_000.0))
    check("next day", **{"yield": near(4), "elec": near(2), "efficiency": near(3.0),
                         "yield_space": near(4), "elec_active": near(2)})
    assert not failures, f"{len(failures)} meter check(s) failed:\n" + "\n".join(failures)


async def test_brine_pressure_alarm(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """Brine pressure below 0.8 bar raises the alarm and one notification only after 30 min."""
    low = entity_id(ha, "binary_sensor", "template", "heating_brine_pressure_low")
    sent = ha.data["service_calls"]["notify.mobile_app_greywinds_iphone"]
    await wait_subscribed(ha, broker, "ebusd/ehp/Status")
    failures: list[str] = []

    async def pressure(bar: str) -> None:
        await publish(ha, broker, "ebusd/ehp/Status", f"24.0;1.5;{bar};heat;08")
        await mqtt_sync(ha, broker)

    async def refresh() -> None:
        """Nothing to republish: ehp/Status has no expire_after."""

    def check(where: str, want: str, messages: int) -> None:
        failures.extend(check_states(ha, {"low": low}, {"low": is_state(want)}, where))
        got = sum(1 for c in sent if c.data["title"] == "Heating: brine pressure low")
        if got != messages:
            failures.append(f"{where}: {got} notification(s), want {messages}")

    await pressure("0.80")
    await clock.hold(31 * 60, refresh)
    check("at the threshold", "off", 0)
    await pressure("0.79")
    await clock.hold(29 * 60, refresh)
    check("low for 29 min", "off", 0)
    await pressure("1.20")
    await pressure("0.50")
    await clock.hold(29 * 60, refresh)
    check("recovery restarts the 30 min", "off", 0)
    await clock.hold(61, refresh)
    check("low for 30 min", "on", 1)
    await pressure("1.67")
    check("recovered", "off", 1)
    assert not failures, "\n".join(failures)
