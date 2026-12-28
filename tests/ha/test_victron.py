"""Victron power-domain formulas and accumulators (packages/victron.yaml), in-process.

Covers the instant-power templates (one case each), the battery/grid accumulators, and on real
minute ticks the η gate, export, night, conversion loss, solar-yield counter delta and battery
residual.

`test_instant_power_table`: ONE test on one fresh HA loops over the cases (stateless
formulas). Every case first publishes a reset vector and checks that the derived
sensors show it, then publishes the case's inputs and checks its expectations; all failures are
collected into one assert that names each failing case.

The outage signals (last section): grid source and read request, evcc mode, helpers on first start,
sun sensors with the real Shelly input of packages/energy.yaml.

The accumulator tests (section "Accumulators driven by real minute ticks"): ONE fresh HA each
real ticks on the frozen clock, nothing seeded.

How the inputs get in:
- Every Victron MQTT sensor is driven over the real broker with Venus OS payloads
  (`{"value": x}`), so the real value_templates, rounding and `expire_after` run.
- "Unavailable" is what production sees: the MQTT sensor's `expire_after` elapsed (Clock), or
  the sensor never received a message (expire_after sensors start unavailable, see
  `test_instant_power_table`'s startup phase).
- In the instant-power table the two η accumulators (`victron_multiplus_ac_out_energy` /
  `_dc_in_energy`) are seeded to set η per case; their self-reference (`this.state`) makes the
  seed what the next tick builds on. The clock is frozen for the whole table (`clock`
  fixture), so no minute tick can change them mid-case; it moves only for an expiry case.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from datetime import timedelta
import logging

import pytest
from homeassistant.core import HomeAssistant, State
from pytest_homeassistant.common import mock_restore_cache_with_extra_data

from conftest import (
    Broker,
    Clock,
    MqttWarnings,
    at_least,
    check_states,
    entity_id,
    is_state,
    mqtt_sync,
    near,
    publish,
    seed,
    wait_state,
    wait_subscribed,
)

_GX = "N/c0619ab4c19e"

# Victron MQTT inputs: key → (topic under the GX prefix, expire_after in s from victron.yaml).
_INPUTS = {
    "grid_l1": ("system/0/Ac/Grid/L1/Power", 120),
    "grid_l2": ("system/0/Ac/Grid/L2/Power", 120),
    "grid_l3": ("system/0/Ac/Grid/L3/Power", 120),
    "ac_l1": ("system/0/Ac/Consumption/L1/Power", 120),
    "ac_l2": ("system/0/Ac/Consumption/L2/Power", 120),
    "ac_l3": ("system/0/Ac/Consumption/L3/Power", 120),
    "dc_pv": ("system/0/Dc/Pv/Power", 120),
    "ac_pv": ("pvinverter/20/Ac/Power", 120),
    "vebus_i": ("system/0/Dc/Vebus/Current", 600),
    "batt_v": ("system/0/Dc/Battery/Voltage", 86400),
}

# Defaults of every case, as the Docker `_seed()` set them: all power 0 W, 50 V, 0 A, and the η
# accumulators at the conftest baseline 0.0 kWh (η 100 % bootstrap).
_DEFAULTS = {k: 0.0 for k in _INPUTS} | {"batt_v": 50.0}
_ETA_DEFAULT = (0.0, 0.0)

# Reset vector, applied before every case. Every derived value it produces differs from every
# case's expectation of that sensor, except where an output is pinned by physics (export is 0
# whenever the grid imports): there, another output of the same case proves the re-render.
#   ac_net = 37 - 13 - 3 = 21;  solar = 100 × 0.70 = 70;  pv_net = 70 + 3 - 37 = 36;
#   battery = 21 - 70 = -49;    dc = 51 × -1 = -51;       loss = max(-(21 - 51), 0) = 30
_RESET = {"grid_l1": 13.0, "grid_l2": 0.0, "grid_l3": 0.0, "ac_l1": 37.0, "ac_l2": 0.0,
          "ac_l3": 0.0, "dc_pv": 100.0, "ac_pv": 3.0, "vebus_i": -1.0, "batt_v": 51.0}
_ETA_RESET = (7.0, 10.0)  # η 70 %, a value no case expects
_RESET_EXPECT = {
    "grid_total": near(13), "grid_import": near(13), "grid_export": near(0),
    "load_total": near(37), "ac_net": near(21), "dc_power": near(-51), "eta": near(70),
    "solar": near(70), "pv_net": near(36), "pv_surplus": near(36), "battery": near(-49),
    "loss": near(30),
}

# Checked sensors: key → (domain, platform, unique_id); ids are looked up in the registry.
_OUTPUTS = {
    "grid_total": ("sensor", "template", "victron_grid_total_power"),
    "grid_import": ("sensor", "template", "victron_grid_power_import"),
    "grid_export": ("sensor", "template", "victron_grid_power_export"),
    "load_total": ("sensor", "template", "victron_ac_load_total_power"),
    "ac_net": ("sensor", "template", "victron_multiplus_ac_net_power"),
    "dc_power": ("sensor", "template", "victron_multiplus_dc_power"),
    "eta": ("sensor", "template", "victron_multiplus_conversion_efficiency"),
    "solar": ("sensor", "template", "victron_solar_yield"),
    "pv_net": ("sensor", "template", "victron_pv_net_power"),
    "pv_surplus": ("sensor", "template", "victron_pv_surplus_power"),
    "battery": ("sensor", "template", "victron_battery_ac_power"),
    "loss": ("sensor", "template", "victron_multiplus_conversion_loss_power"),
    "ac_out_energy": ("sensor", "template", "victron_multiplus_ac_out_energy"),
    "dc_in_energy": ("sensor", "template", "victron_multiplus_dc_in_energy"),
    # The AC PV inverter's own MQTT sensor (the identity case reads it, as the Docker test did).
    "ac_inverter": ("sensor", "mqtt", "victron_ac_inverter_power"),
}

_KWH = {"unit_of_measurement": "kWh", "device_class": "energy", "state_class": "total_increasing"}


def _vebus_current(watts: float, volts: float = 50.0) -> float:
    """Multi DC current for a wanted Multi DC power at the case voltage (Docker `_seed` rule)."""
    return watts / volts


@dataclass
class Case:
    """One instant-power case.

    inputs: overrides of _DEFAULTS (W, A, V); `vebus_dc` is a convenience for a Multi DC power
      in W at 50 V (converted to `vebus_i`, as the Docker `_seed(vebus_dc=…)`).
    eta: (ac_out, dc_in) kWh seeded into the η accumulators.
    expire: input keys whose MQTT sensor must be expired (unavailable) for this case.
    raw: extra raw payloads published after the inputs (key, payload), e.g. an empty message.
    expect: output key → predicate.
    """

    name: str
    inputs: dict[str, float] = field(default_factory=dict)
    expect: dict[str, Callable[[str], bool]] = field(default_factory=dict)
    eta: tuple[float, float] = _ETA_DEFAULT
    expire: frozenset[str] = frozenset()
    raw: list[tuple[str, str]] = field(default_factory=list)


_PHASES = frozenset({"ac_l1", "ac_l2", "ac_l3"})
_PV = frozenset({"dc_pv", "ac_pv"})
_UNAV = is_state("unavailable")

# One case per former Docker test (same names, same values); the one two-step test
# (`pv_net_treats_unavailable_pv_as_zero_but_load_outage_as_unavailable`) is two cases.
CASES = [
    Case("grid_import_half_wave", {"grid_l1": 200, "grid_l2": 200, "grid_l3": 100},
         {"grid_total": near(500), "grid_import": near(500), "grid_export": near(0)}),
    Case("grid_export_half_wave", {"grid_l1": -300, "grid_l2": -200, "grid_l3": -200},
         {"grid_total": near(-700), "grid_export": near(700), "grid_import": near(0)}),
    Case("ac_load_total", {"ac_l1": 500, "ac_l2": 400, "ac_l3": 300},
         {"load_total": near(1200)}),
    # Night: battery_ac = ac_net - solar = (102 - 10) - 0 = +92 W (discharging).
    Case("battery_ac_power_night", {"grid_l1": 10, "ac_l1": 102}, {"battery": near(92)}),
    Case("battery_ac_power_solar_charging", {"dc_pv": 1200, "ac_l1": 600},
         {"battery": near(-600)}),
    Case("battery_ac_power_grid_exporting", {"dc_pv": 800, "grid_l1": -200, "ac_l1": 600},
         {"battery": near(0)}),
    # MPPT 4000 W DC at η 90 % → 3600 W AC; + AC PV 1000 - load 2500 = 2100.
    Case("pv_net_and_surplus_are_ac_referenced",
         {"dc_pv": 4000, "ac_pv": 1000, "ac_l1": 2500},
         {"pv_net": near(2100), "pv_surplus": near(2100)}, eta=(9.0, 10.0)),
    Case("pv_surplus_clamps_at_zero_but_net_stays_signed", {"dc_pv": 500, "ac_l1": 1200},
         {"pv_net": near(-700), "pv_surplus": near(0)}),
    # Inverter asleep (expired) → PV 0 W, net = -load.
    Case("pv_net_treats_unavailable_pv_as_zero", {"ac_l1": 500},
         {"pv_net": near(-500), "pv_surplus": near(0)}, expire=frozenset({"ac_pv"})),
    # GX outage (load phases expired too) → unavailable, not a false number.
    Case("pv_net_load_outage_is_unavailable", {"ac_l1": 500},
         {"pv_net": _UNAV, "pv_surplus": _UNAV}, expire=frozenset({"ac_pv"}) | _PHASES),
    # Regression: the chain must survive expired PV at night (load 351, grid 12 → 339).
    Case("battery_power_chain_survives_expired_pv_at_night", {"grid_l1": 12, "ac_l1": 351},
         {"ac_net": near(339), "solar": near(0), "battery": near(339), "loss": at_least(0)},
         expire=_PV),
    Case("battery_power_chain_still_unavailable_on_gx_outage", {"grid_l1": 12, "ac_l1": 351},
         {"ac_net": _UNAV, "battery": _UNAV}, expire=_PV | _PHASES),
    Case("night_solar_off_battery_discharge",
         {"grid_l1": 400, "grid_l2": 350, "grid_l3": 250, "vebus_dc": -600},
         {"grid_import": near(1000), "grid_export": near(0)}),
    Case("multiplus_ac_net_inverting", {"ac_l1": 1000, "grid_l1": 200, "ac_pv": 100},
         {"ac_net": near(700)}),
    Case("multiplus_ac_net_charging", {"ac_l1": 200, "grid_l1": 1000}, {"ac_net": near(-800)}),
    Case("inverter_efficiency_bootstrap", {}, {"eta": near(100)}, eta=(0.0, 0.0)),
    Case("inverter_efficiency_below_threshold_still_bootstraps", {}, {"eta": near(100)},
         eta=(0.8, 0.9)),
    Case("inverter_efficiency_accumulated", {}, {"eta": near(90)}, eta=(9.0, 10.0)),
    Case("inverter_efficiency_clamped_low", {}, {"eta": near(50)}, eta=(1.0, 10.0)),
    Case("inverter_efficiency_clamped_high", {}, {"eta": near(100)}, eta=(12.0, 10.0)),
    Case("solar_yield_ac_watts_bootstrap", {"dc_pv": 1000}, {"solar": near(1000)},
         eta=(0.0, 0.0)),
    Case("solar_yield_ac_watts_discounted_by_eta", {"dc_pv": 1000}, {"solar": near(900)},
         eta=(9.0, 10.0)),
    # η reaches battery_ac_power too: 600 - 1200 × 0.9 = -480.
    Case("battery_ac_power_with_eta", {"dc_pv": 1200, "ac_l1": 600}, {"battery": near(-480)},
         eta=(9.0, 10.0)),
    # Identity solar_ac + ac_pv + grid + batt_ac == ac_load: 1800 + 500 - 300 - 800 = 1200.
    Case("power_domain_identity_holds_with_eta",
         {"dc_pv": 2000, "ac_pv": 500, "grid_l1": -300, "ac_l1": 1000, "ac_l2": 200},
         {"load_total": near(1200), "grid_total": near(-300), "ac_inverter": near(500),
          "solar": near(1800), "battery": near(-800)}, eta=(9.0, 10.0)),
    Case("conversion_loss_inverting", {"ac_l1": 950, "vebus_dc": -1000}, {"loss": near(50)}),
    Case("conversion_loss_charging", {"grid_l1": 1000, "vebus_dc": 950}, {"loss": near(50)}),
    Case("conversion_loss_clamped_to_zero", {}, {"loss": near(0)}),
    # Real snapshot 2026-10-17: 52.5 V × -8.1 A = -425 W.
    Case("multiplus_dc_power_inverting_is_negative", {"batt_v": 52.5, "vebus_i": -8.1},
         {"dc_power": near(-425)}),
    Case("multiplus_dc_power_charging_is_positive", {"batt_v": 52.5, "vebus_i": 20},
         {"dc_power": near(1050)}),
    # An expired current (expire_after 600 s) reads 0 W, not unavailable.
    Case("multiplus_dc_power_expired_current_reads_zero", {"batt_v": 52.5, "vebus_i": -8.1},
         {"dc_power": near(0)}, expire=frozenset({"vebus_i"})),
    # Real snapshot: load 351, grid 12 → ac_net 339; 52.5 V × -8.1 A = -425 → loss 86 W.
    Case("conversion_loss_realistic_from_true_dc",
         {"ac_l1": 351, "grid_l1": 12, "batt_v": 52.5, "vebus_i": -8.1}, {"loss": near(86)}),
    # New (value_template guard `value_json is defined`): a service that disappears sends an
    # empty payload, and a null value may arrive; both keep the last value, without a template
    # error (the log guard would fail the test on one).
    Case("empty_or_null_payload_keeps_last_value", {"grid_l1": 300},
         {"grid_total": near(300), "grid_import": near(300)},
         raw=[("grid_l1", ""), ("grid_l1", '{"value": null}')]),
]
# `multiplus_dc_power_unavailable_without_voltage` is the startup phase of the test below.


async def _publish_inputs(
    hass: HomeAssistant, broker: Broker, values: dict[str, float], skip: frozenset[str] = frozenset()
) -> None:
    """Publish a Venus OS payload for every input not in `skip`."""
    for key, (topic, _) in _INPUTS.items():
        if key not in skip:
            await publish(hass, broker, f"{_GX}/{topic}", {"value": values[key]})


async def _seed_eta(hass: HomeAssistant, ids: dict[str, str], eta: tuple[float, float]) -> None:
    """Seed the two η accumulators (no real path without minute ticks, see the docstring)."""
    await seed(hass, {ids["ac_out_energy"]: (str(eta[0]), _KWH),
                      ids["dc_in_energy"]: (str(eta[1]), _KWH)})


def _case_values(case: Case) -> dict[str, float]:
    """The full input vector of a case: defaults, the case's overrides, vebus_dc converted."""
    values = dict(_DEFAULTS)
    for key, value in case.inputs.items():
        if key == "vebus_dc":
            values["vebus_i"] = _vebus_current(value)
        else:
            values[key] = float(value)
    return values


async def test_instant_power_table(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """All instant-power cases on one HA; every failing case is listed in the one assert."""
    ids = {key: entity_id(ha, *spec) for key, spec in _OUTPUTS.items()}
    await wait_subscribed(ha, broker, *(f"{_GX}/{t}" for t, _ in _INPUTS.values()))
    failures: list[str] = []

    # Startup phase (Docker `multiplus_dc_power_unavailable_without_voltage`): the battery
    # voltage has never been published, so its expire_after sensor is still unavailable, as
    # after a restart before the GX sends it. Every other input is published (current -8.1 A),
    # so ac_net is available and the loss is unavailable BECAUSE of the DC side.
    await _publish_inputs(ha, broker, _DEFAULTS | {"vebus_i": -8.1}, skip=frozenset({"batt_v"}))
    await mqtt_sync(ha, broker)
    failures += check_states(
        ha, ids, {"dc_power": _UNAV, "loss": _UNAV, "ac_net": near(0)},
        "multiplus_dc_power_unavailable_without_voltage",
    )

    for case in CASES:
        # Reset: every input and the η accumulators to the reset vector, then prove the
        # derived sensors re-rendered from it. A failed reset is reported and the case runs.
        await _publish_inputs(ha, broker, _RESET)
        await _seed_eta(ha, ids, _ETA_RESET)
        await mqtt_sync(ha, broker)
        failures += check_states(ha, ids, _RESET_EXPECT, f"{case.name} (reset)")

        # The case's inputs: every input published (defaults + overrides), η seeded.
        values = _case_values(case)
        await _publish_inputs(ha, broker, values)
        if case.expire:
            # Let the named sensors expire for real: move past the longest expire_after among
            # them (every input expires, since all were published at the same frozen instant),
            # then republish the inputs that must stay live. The move also fires the minute
            # ticks, so the η accumulators are seeded after it. Sync first: a message that
            # arrives after the move would re-arm its expiry on the moved clock.
            await mqtt_sync(ha, broker)
            await clock.advance(max(_INPUTS[k][1] for k in case.expire) + 1)
            await _publish_inputs(ha, broker, values, skip=case.expire)
        for key, payload in case.raw:
            await publish(ha, broker, f"{_GX}/{_INPUTS[key][0]}", payload)
        await _seed_eta(ha, ids, case.eta)
        await mqtt_sync(ha, broker)
        failures += check_states(ha, ids, case.expect, case.name)
    assert not failures, f"{len(failures)} Victron check(s) failed:\n" + "\n".join(failures)


# ── Accumulators: real broker + moved clock ───────────────────────────────────────────────
# Battery discharge (time_pattern) and grid import (platform: integration) energy.
_TOPICS = {
    "grid_l1": "system/0/Ac/Grid/L1/Power",
    "grid_l2": "system/0/Ac/Grid/L2/Power",
    "grid_l3": "system/0/Ac/Grid/L3/Power",
    "ac_l1": "system/0/Ac/Consumption/L1/Power",
    "ac_l2": "system/0/Ac/Consumption/L2/Power",
    "ac_l3": "system/0/Ac/Consumption/L3/Power",
    "dc_pv": "system/0/Dc/Pv/Power",
    "ac_pv": "pvinverter/20/Ac/Power",
    "vebus_i": "system/0/Dc/Vebus/Current",
    "batt_v": "system/0/Dc/Battery/Voltage",
}


async def _publish_gx(ha: HomeAssistant, broker: Broker, **values: float) -> None:
    """Publish Venus OS payloads ({"value": x}) for every power topic (defaults 0, 50 V)."""
    vals = {k: 0.0 for k in _TOPICS} | {"batt_v": 50.0} | values
    for key, topic in _TOPICS.items():
        await ha.async_add_executor_job(broker.wait_subscribed, f"{_GX}/{topic}")
        await ha.async_add_executor_job(broker.publish, f"{_GX}/{topic}", {"value": vals[key]})


async def test_battery_discharge_energy_accumulates(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """Port: 1200 W battery discharge × one time_pattern minute = 0.02 kWh (fed over MQTT)."""
    await _publish_gx(ha, broker, ac_l1=1200)
    await wait_state(ha, "sensor.victron_battery_ac_power", lambda s: s not in ("unknown", "unavailable") and float(s) == 1200)
    # Trigger-based accumulator: `unknown` until its first time_pattern tick (this.state → 0).
    # A real minute boundary during HA start (before the freeze) may already have ticked it.
    st = ha.states.get("sensor.victron_battery_energy_out").state
    before = 0.0 if st == "unknown" else float(st)
    await clock.advance(timedelta(minutes=1))
    out = float(ha.states.get("sensor.victron_battery_energy_out").state)
    assert abs((out - before) - 0.02) < 0.001
    assert float(ha.states.get("sensor.victron_battery_energy_in").state) == 0.0


async def test_grid_import_energy_accumulates(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """0→3000→1000 W import; the 3000→1000 step is EXACTLY 60 s (frozen clock) → exact kWh.

    Stronger than the Docker port (3000→3001 W, tolerance 2 Wh, which `method: left` also
    passed). The 0→3000 step spans HA start → freeze (real time, load dependent), so its area is
    computed from HA's own timestamps rather than assumed zero; the displayed total rounds to
    1 Wh (`round: 3`), hence the 0.6 Wh tolerance.
    """
    src = "sensor.victron_grid_power_import"
    prev = ha.states.get(src)
    assert prev.state == "0"
    await _publish_gx(ha, broker, grid_l1=3000)
    await wait_state(ha, src, "3000.0")
    first_s = ha.states.get(src).last_updated_timestamp - prev.last_reported_timestamp
    await clock.advance(timedelta(minutes=1))
    await _publish_gx(ha, broker, grid_l1=1000)
    await wait_state(ha, src, "1000.0")
    expected = ((0 + 3000) / 2 * first_s + (3000 + 1000) / 2 * 60) / 3_600_000
    total = float(ha.states.get("sensor.victron_grid_energy_import").state)
    assert abs(total - expected) < 0.0006, (total, expected, first_s)
    # No export flow: the export source stays at 0, so the integration never gets a changed
    # source state and its total stays `unknown` (measured; the Docker test had a number only
    # because earlier tests had already moved it). Any positive total or `unavailable` still
    # fails here; that the export sensor itself integrates is test_grid_export_energy_accumulates.
    assert ha.states.get("sensor.victron_grid_energy_export").state in ("0.0", "0.000", "unknown")


async def test_victron_keepalive_published(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """Automations really publish: empty keep-alive on HA start, suppress-republish every 30 s."""
    topic = f"R/{_GX[2:]}/keepalive"
    await ha.async_add_executor_job(broker.wait_received, topic, "")
    mark = len(broker.received)
    await clock.advance(30)
    await ha.async_add_executor_job(
        broker.wait_received, topic, '{"keepalive-options":["suppress-republish"]}', mark
    )


# ── Accumulators driven by real minute ticks ─────────────────────────────────────────────
# η, export, night, conversion-loss, solar-yield counter-delta and battery residual.
# ONE fresh HA per test (the accumulators' `this.state` and the
# `integration` totals cannot be reset), no seeded accumulator or baseline: every value is what
# the real trigger block (`time_pattern: minutes: "/1"`) built from the published inputs.
#
# A tick: publish every input (the GX pushes continuously; power expires after 120 s), sync,
# advance 60 s on the frozen clock, aligned to half past a minute (`Clock.align`). That crosses
# exactly one minute boundary, so the block renders exactly once. The expected value of an accumulator is computed from its state read
# right before the tick with the template's own arithmetic (`round(x + w / 60000, 3)`), so the
# check is exact. The Docker suite allowed one tick per test ("the harness's time_pattern
# trigger only reliably re-fires on the FIRST clock advance"); in-process any number of ticks
# chain, which is what makes the skipped `captures_baseline_on_first_tick` deterministic.
_COUNTERS = {  # lifetime counters (kWh), expire_after 7 days
    "mppt_total": "solarcharger/279/Yield/System",
    "acpv_total": "pvinverter/20/Ac/Energy/Forward",
}
_WEEK = 604800  # the counters' expire_after
_ACC = {key: ("sensor", "template", uid) for key, uid in {
    "ac_out_energy": "victron_multiplus_ac_out_energy",
    "dc_in_energy": "victron_multiplus_dc_in_energy",
    "batt_in": "victron_battery_energy_in",
    "batt_out": "victron_battery_energy_out",
    "loss_energy": "victron_multiplus_conversion_loss_energy",
    "solar_total": "victron_solar_yield_total_kwh",
    "mppt_baseline": "victron_solar_yield_dc_baseline_kwh",
    "acpv_baseline": "victron_ac_pv_energy_baseline_kwh",
}.items()} | {
    "ac_net": ("sensor", "template", "victron_multiplus_ac_net_power"),
    "dc_power": ("sensor", "template", "victron_multiplus_dc_power"),
    "loss": ("sensor", "template", "victron_multiplus_conversion_loss_power"),
    "eta": ("sensor", "template", "victron_multiplus_conversion_efficiency"),
    "grid_import_power": ("sensor", "template", "victron_grid_power_import"),
    "grid_export_power": ("sensor", "template", "victron_grid_power_export"),
    "grid_import": ("sensor", "integration", "victron_grid_energy_import"),
    "grid_export": ("sensor", "integration", "victron_grid_energy_export"),
    "mppt_counter": ("sensor", "mqtt", "victron_solar_yield_dc_total_kwh"),
}


class _Ticker:
    """Publishes a Victron input vector, ticks the minute block and checks accumulator deltas."""

    def __init__(self, hass: HomeAssistant, broker: Broker, clock: Clock) -> None:
        self.hass, self.broker, self.clock = hass, broker, clock
        self.ids = {key: entity_id(hass, *spec) for key, spec in _ACC.items()}
        self.failures: list[str] = []

    async def start(self) -> None:
        """Align the clock to half past a minute (`Clock.align`: one tick per 60 s move), then
        wait until HA subscribed to every topic a test publishes."""
        await self.clock.align()
        topics = [t for t, _ in _INPUTS.values()] + list(_COUNTERS.values())
        await wait_subscribed(self.hass, self.broker, *(f"{_GX}/{t}" for t in topics))

    async def publish(
        self, *, skip: frozenset[str] = frozenset(), counters: dict[str, float] | None = None,
        **values: float,
    ) -> None:
        """Publish every power input (defaults 0 W / 0 A / 50 V; `vebus_dc` = Multi DC power in
        W at 50 V) except `skip`, and the given lifetime counters; then sync."""
        vals = dict(_DEFAULTS)
        for key, value in values.items():
            if key == "vebus_dc":
                vals["vebus_i"] = _vebus_current(value)
            else:
                vals[key] = float(value)
        await _publish_inputs(self.hass, self.broker, vals, skip)
        for key, value in (counters or {}).items():
            await publish(self.hass, self.broker, f"{_GX}/{_COUNTERS[key]}", {"value": value})
        await mqtt_sync(self.hass, self.broker)

    def value(self, key: str) -> float:
        """An accumulator's current value; a trigger sensor that never ticked counts as 0."""
        state = self.hass.states.get(self.ids[key]).state
        return 0.0 if state in ("unknown", "unavailable") else float(state)

    async def tick(self, **publish_kwargs: Any) -> dict[str, float]:
        """Publish (`publish` arguments), read every accumulator, advance one minute.

        Returns the values read BEFORE the tick, for the expectations of `check`.
        """
        await self.publish(**publish_kwargs)
        before = {k: self.value(k) for k in _ACC if self._numeric_or_unknown(k)}
        await self.clock.advance(60)
        return before

    def _numeric_or_unknown(self, key: str) -> bool:
        state = self.hass.states.get(self.ids[key]).state
        return state in ("unknown", "unavailable") or _is_float(state)

    def check(self, where: str, expect: dict[str, Callable[[str], bool]]) -> None:
        """Collect a failure for every entity (key of _ACC) not matching its predicate."""
        self.failures += check_states(self.hass, self.ids, expect, where)

    def done(self) -> None:
        """One assert listing every failed check."""
        assert not self.failures, (
            f"{len(self.failures)} accumulator check(s) failed:\n" + "\n".join(self.failures)
        )


def _is_float(state: str) -> bool:
    """True when the state parses as a number."""
    try:
        float(state)
    except ValueError:
        return False
    return True


def _plus(before: float, watts: float) -> Callable[[str], bool]:
    """Predicate: one tick of `watts` added with the template's arithmetic and rounding."""
    return near(round(before + watts / 60000, 3))


async def test_eta_accumulators_keep_pace_when_ac_pv_expired(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """AC PV asleep: ac_out must integrate alongside dc_in, or η drifts down every night.

    Docker case: load 351, grid 12 → ac_net 339 W (ac_out +339/60000); Multi DC −345 W
    (dc_in +345/60000). Both PV sensors never got a message (expire_after: unavailable), as a
    sleeping inverter. Two ticks in a row, each checked.
    """
    t = _Ticker(ha, broker, clock)
    await t.start()
    night = {"grid_l1": 12, "ac_l1": 351, "vebus_dc": -345, "skip": _PV}
    await t.publish(**night)
    t.check("inputs", {"ac_net": near(339), "dc_power": near(-345)})
    for n in (1, 2):
        before = await t.tick(**night)
        t.check(f"tick {n}", {"ac_out_energy": _plus(before["ac_out_energy"], 339),
                              "dc_in_energy": _plus(before["dc_in_energy"], 345)})
    t.done()


async def test_eta_accumulators_gate_on_both_signs(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """Both η accumulators need ac_net > 0 AND dc < 0; a mismatched tick adds to NEITHER.

    Docker: three ticks, only the total after the third was checked. Here each tick is
    checked on its own: (1) ac_net +600 / dc +660 adds nothing, (2) ac_net −600 / dc −660 adds
    nothing, (3) ac_net +600 / dc −660 adds 0.010 / 0.011.
    """
    t = _Ticker(ha, broker, clock)
    await t.start()
    steps = [
        ("charging current while AC inverts", {"ac_l1": 600, "vebus_dc": 660}, (600, 660), False),
        ("inverting current while AC charges", {"grid_l1": 600, "vebus_dc": -660}, (-600, -660),
         False),
        ("both inverting (control)", {"ac_l1": 600, "vebus_dc": -660}, (600, -660), True),
    ]
    for where, inputs, (ac_net, dc), adds in steps:
        await t.publish(**inputs)
        t.check(f"{where}: inputs", {"ac_net": near(ac_net), "dc_power": near(dc)})
        before = await t.tick(**inputs)
        t.check(where, {
            "ac_out_energy": _plus(before["ac_out_energy"], 600 if adds else 0),
            "dc_in_energy": _plus(before["dc_in_energy"], 660 if adds else 0),
        })
    t.done()


async def test_grid_export_energy_accumulates(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """1800 → 1000 W export; the second step is EXACTLY 60 s (frozen clock) → exact kWh.

    Replaces the Docker test (1800 → 1801 W, a relative delta from a session-long total with
    a 2 Wh tolerance). Same construction as `test_grid_import_energy_accumulates`: the first
    step (0 → 1800 W) spans HA start → the publish, so its area comes from HA's timestamps;
    the total rounds to 1 Wh (`round: 3`). The import total does not move.
    """
    t = _Ticker(ha, broker, clock)
    await t.start()
    src = t.ids["grid_export_power"]
    prev = ha.states.get(src)
    import_before = ha.states.get(t.ids["grid_import"]).state
    await t.publish(grid_l1=-1800)
    t.check("1800 W export", {"grid_export_power": near(1800)})
    first_s = ha.states.get(src).last_updated_timestamp - prev.last_reported_timestamp
    await clock.advance(60)
    await t.publish(grid_l1=-1000)
    expected = (float(prev.state) + 1800) / 2 * first_s / 3_600_000 + (1800 + 1000) / 2 * 60 / 3_600_000
    t.check("after 60 s at 1800 W, now 1000 W", {"grid_export": near(expected, 0.0006),
                                                  "grid_import": is_state(import_before)})
    t.done()


async def test_night_no_grid_energy_accumulates(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """Night: no grid flow, 1500 W load from the battery → grid totals stay, batt_out grows.

    Docker: batt_out "> 0" and the grid totals equal to a session baseline. Here exact: the
    residual falls back to the power domain (no lifetime counters: never published), so
    batt_out += 1500/60000 = 0.025 and batt_in += 0 per tick; a zero-power `integration` step
    has zero area.
    """
    t = _Ticker(ha, broker, clock)
    await t.start()
    night = {"ac_l1": 1500, "skip": _PV}
    await t.publish(**night)
    t.check("inputs", {"grid_import_power": near(0), "grid_export_power": near(0)})
    grid = {k: ha.states.get(t.ids[k]).state for k in ("grid_import", "grid_export")}
    for n in (1, 2):
        before = await t.tick(**night)
        t.check(f"tick {n}", {"batt_out": _plus(before["batt_out"], 1500),
                              "batt_in": _plus(before["batt_in"], 0),
                              "grid_import": is_state(grid["grid_import"]),
                              "grid_export": is_state(grid["grid_export"])})
    t.done()


async def test_conversion_loss_energy_accumulates(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """600 W loss (load 600 W, Multi DC −1200 W) adds 0.010 kWh per tick (two ticks)."""
    t = _Ticker(ha, broker, clock)
    await t.start()
    inputs = {"ac_l1": 600, "vebus_dc": -1200}
    await t.publish(**inputs)
    t.check("inputs", {"loss": near(600)})
    for n in (1, 2):
        before = await t.tick(**inputs)
        t.check(f"tick {n}", {"loss_energy": _plus(before["loss_energy"], 600)})
    t.done()


async def test_solar_yield_ac_total_counter_delta(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """The AC solar total follows the MPPT lifetime counter through its baseline, tick by tick.

    Replaces the four Docker counter-delta tests, which each seeded the "already baselined"
    precondition and allowed one tick; `captures_baseline_on_first_tick` was skipped as a
    harness ordering flake. Here it is the first step of one chain on real ticks:
      1. no baseline yet: the tick holds the total and captures the baseline (100.0);
      2. +0.5 kWh: added 1:1 (η 100 % bootstrap), baseline 100.5;
      3. counter reset to 10.0: delta clamped to 0, baseline re-anchors to 10.0;
      4. counter expires (expire_after 7 days): total and baseline hold;
      5. new: the counter returns at 12.0: the next tick takes the whole gap (+2.0).
    """
    t = _Ticker(ha, broker, clock)
    await t.start()
    start = t.value("solar_total")
    t.check("start: no baseline", {"mppt_baseline": is_state("unknown")})
    await t.tick(counters={"mppt_total": 100.0})
    t.check("1. first tick captures the baseline", {"solar_total": near(start),
                                                    "mppt_baseline": near(100.0)})
    await t.tick(counters={"mppt_total": 100.5})
    t.check("2. delta applied", {"solar_total": near(round(start + 0.5, 3)),
                                 "mppt_baseline": near(100.5)})
    await t.tick(counters={"mppt_total": 10.0})
    t.check("3. counter reset clamped", {"solar_total": near(round(start + 0.5, 3)),
                                         "mppt_baseline": near(10.0)})
    # 4. Let the counter expire for real, then one more tick with it unavailable. (The tick
    #    inside the long move may run before or after the expiry; both give the same result,
    #    since the counter still equals the baseline.)
    await clock.advance(_WEEK + 1)
    await t.tick()
    t.check("4. counter unavailable holds", {"mppt_counter": _UNAV,
                                             "solar_total": near(round(start + 0.5, 3)),
                                             "mppt_baseline": near(10.0)})
    await t.tick(counters={"mppt_total": 12.0})
    t.check("5. next tick takes the whole gap", {"solar_total": near(round(start + 2.5, 3)),
                                                 "mppt_baseline": near(12.0)})
    t.done()


async def test_battery_energy_residual(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """Battery accumulators: power-domain bootstrap, then the energy-domain counter delta.

    Replaces the Docker `…_bootstrap_before_baseline` and `…_uses_counter_delta_once_baselined`
    (the second seeded both baselines). Chain on real ticks, all power 0 W:
      1. both counters arrive (50.0 / 20.0), no baseline yet: the power fallback adds nothing,
         the tick captures both baselines;
      2. MPPT +1.0, AC PV +0.2 kWh, no load or grid: the whole 1.2 kWh charged the battery
         (batt_in += 1.0 × η 1.0 + 0.2), batt_out += 0.
    """
    t = _Ticker(ha, broker, clock)
    await t.start()
    before = await t.tick(skip=_PV, counters={"mppt_total": 50.0, "acpv_total": 20.0})
    t.check("1. bootstrap tick", {"batt_in": _plus(before["batt_in"], 0),
                                  "batt_out": _plus(before["batt_out"], 0),
                                  "mppt_baseline": near(50.0), "acpv_baseline": near(20.0)})
    before = await t.tick(skip=_PV, counters={"mppt_total": 51.0, "acpv_total": 20.2})
    t.check("2. counter delta", {"batt_in": near(round(before["batt_in"] + 1.2, 3)),
                                 "batt_out": near(before["batt_out"]),
                                 "mppt_baseline": near(51.0), "acpv_baseline": near(20.2),
                                 "eta": near(100)})
    t.done()


# ── Outage load shedding: signals and helpers ────────────────────────────────────────────
# Grid source, read request, sun sensors, evcc mode and the first-start state of the helpers.
_SOURCE = "system/0/Ac/ActiveIn/Source"
_EVCC = "evcc/loadpoints/1/mode"
_SHELLY = "shelly/shellypro3em-heizung/status/em:0"  # packages/energy.yaml, "Heizung Power"
_UNKNOWN = is_state("unknown")
_ON, _OFF = is_state("on"), is_state("off")


def _outage_ids(hass: HomeAssistant) -> dict[str, str]:
    """Entity ids of the outage signals, looked up by unique_id."""
    return {
        "source": entity_id(hass, "sensor", "mqtt", "victron_grid_source"),
        "outage": entity_id(hass, "binary_sensor", "template", "victron_grid_outage"),
        "evcc": entity_id(hass, "sensor", "mqtt", "victron_outage_evcc_mode"),
        "pv_net": entity_id(hass, "sensor", "template", "victron_pv_net_power"),
        "heating": entity_id(hass, "binary_sensor", "template", "victron_outage_sun_covers_heating"),
        "hot_water": entity_id(
            hass, "binary_sensor", "template", "victron_outage_sun_covers_hot_water"),
    }


async def test_outage_entity_ids_are_pinned(ha: HomeAssistant) -> None:
    """A fresh registry gives the ids other steps read (`default_entity_id`, VIC-12)."""
    ids = _outage_ids(ha)
    assert {k: ids[k] for k in ("source", "outage", "evcc", "heating", "hot_water")} == {
        "source": "sensor.victron_grid_source",
        "outage": "binary_sensor.victron_grid_outage",
        "evcc": "sensor.victron_outage_evcc_mode",
        "heating": "binary_sensor.victron_outage_sun_covers_heating",
        "hot_water": "binary_sensor.victron_outage_sun_covers_hot_water",
    }


async def test_grid_source_decode(ha: HomeAssistant, broker: Broker) -> None:
    """Every source code; a value that is no known code is neither an outage nor grid back.

    Before each case the source is set to an opposite known code, so a kept old value shows.
    """
    ids = _outage_ids(ha)
    topic = f"{_GX}/{_SOURCE}"
    await wait_subscribed(ha, broker, topic)
    failures = check_states(ha, ids, {"source": _UNAV, "outage": _UNAV}, "never received")
    warnings = MqttWarnings()
    logger = logging.getLogger("homeassistant.components.mqtt")
    logger.addHandler(warnings)
    try:
        for payload, source, outage in [
            ({"value": 240}, is_state("240"), _ON),
            ({"value": 1}, is_state("1"), _OFF),
            ({"value": 2}, is_state("2"), _OFF),
            ({"value": 3}, is_state("3"), _OFF),
            ({"value": 240.0}, is_state("240"), _ON),
            ({"value": 0}, is_state("0"), _UNKNOWN),
            ({"value": 7}, is_state("7"), _UNKNOWN),
            ({"value": None}, _UNKNOWN, _UNAV),
            ({"value": []}, _UNKNOWN, _UNAV),
            ("", _UNKNOWN, _UNAV),
            ("garbage", _UNKNOWN, _UNAV),
        ]:
            for before, state in ((240, _ON), (1, _OFF)):
                where = warnings.step = f"{payload!r} after {before}"
                await publish(ha, broker, topic, {"value": before})
                await mqtt_sync(ha, broker)
                failures += check_states(ha, ids, {"outage": state}, f"{where} (reset)")
                await publish(ha, broker, topic, payload)
                await mqtt_sync(ha, broker)
                failures += check_states(ha, ids, {"source": source, "outage": outage}, where)
    finally:
        logger.removeHandler(warnings)
    assert not failures + warnings.hits, "\n".join(failures + warnings.hits)


async def test_grid_source_expires_unless_answered(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """Silent GX: unavailable after 300 s, not before; an answer with the same value re-arms it."""
    ids = _outage_ids(ha)
    topic = f"{_GX}/{_SOURCE}"
    await wait_subscribed(ha, broker, topic)

    async def answer() -> None:
        await publish(ha, broker, topic, {"value": 240})
        await mqtt_sync(ha, broker)

    failures: list[str] = []
    await clock.hold(600, answer)
    failures += check_states(ha, ids, {"source": is_state("240"), "outage": _ON}, "answered 10 min")
    await answer()
    await clock.advance(298)
    failures += check_states(ha, ids, {"outage": _ON}, "298 s silent")
    await clock.advance(3)
    failures += check_states(ha, ids, {"source": _UNAV, "outage": _UNAV}, "301 s silent")
    await answer()
    failures += check_states(ha, ids, {"outage": _ON}, "GX back")
    assert not failures, "\n".join(failures)


async def test_grid_source_read_request_every_minute(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """One empty read request per minute, and it asks for the topic the sensor reads."""
    await clock.align()
    topic = f"R/{_GX[2:]}/{_SOURCE}"
    for _ in range(3):
        await mqtt_sync(ha, broker)
        mark = len(broker.received)
        await clock.advance(60)
        await ha.async_add_executor_job(broker.wait_received, topic, "", mark)
        await mqtt_sync(ha, broker)
        assert [m for m in broker.received[mark:] if m[0] == topic] == [(topic, "")]


async def test_evcc_mode(ha: HomeAssistant, broker: Broker) -> None:
    """The mode passes as received; an empty payload (evcc shut down) is unavailable."""
    ids = _outage_ids(ha)
    await wait_subscribed(ha, broker, _EVCC)
    failures = check_states(ha, ids, {"evcc": _UNAV}, "never received")
    seen: list[str] = []
    ha.bus.async_listen(
        "state_changed",
        lambda e: seen.append(e.data["new_state"].state)
        if e.data["entity_id"] == ids["evcc"] and e.data["new_state"] else None,
    )
    modes = ("off", "pv", "minpv", "now", "smart", "somethingnew")
    for mode in modes:
        await publish(ha, broker, _EVCC, mode)
        await mqtt_sync(ha, broker)
        failures += check_states(ha, ids, {"evcc": is_state(mode)}, mode)
        await publish(ha, broker, _EVCC, "")
        await mqtt_sync(ha, broker)
        failures += check_states(ha, ids, {"evcc": _UNAV}, f"cleared after {mode}")
    # Nothing else in between either: no empty state a consumer could capture as a mode.
    assert set(seen) == {*modes, "unavailable"}, seen
    assert not failures, "\n".join(failures)


async def test_outage_helpers_on_first_start(ha: HomeAssistant) -> None:
    """No `initial:`: numbers start at their minimum, switches off, saved values `unknown`."""
    expected = {
        "input_boolean.victron_outage_shedding_enabled": "off",
        "input_boolean.victron_outage_shedding_active": "off",
        "input_boolean.victron_outage_battery_recovered": "off",
        "input_number.victron_outage_soc_threshold": "0.0",
        "input_number.victron_outage_soc_recovered": "0.0",
        "input_number.victron_outage_shed_delay": "1.0",
        "input_number.victron_outage_restore_delay": "1.0",
        "input_number.victron_outage_frost_floor": "10.0",
        "input_number.victron_outage_sun_heating_power": "1000.0",
        "input_number.victron_outage_sun_hot_water_power": "1000.0",
        "input_number.victron_outage_sun_on_delay": "1.0",
        "input_number.victron_outage_sun_off_delay": "1.0",
        "input_text.victron_outage_saved_heating_mode": "unknown",
        "input_text.victron_outage_saved_hot_water_mode": "unknown",
        "input_text.victron_outage_saved_frost_floor": "unknown",
        "input_text.victron_outage_saved_evcc_mode": "unknown",
    }
    found = {
        s.entity_id: s.state
        for s in ha.states.async_all(("input_boolean", "input_number", "input_text"))
        if s.entity_id.split(".")[1].startswith("victron_outage_")
    }
    assert found == expected


class _Sun:
    """Drives the sun sensors: PV and load over the Victron topics, the draw over the Shelly's."""

    def __init__(self, hass: HomeAssistant, broker: Broker, clock: Clock) -> None:
        self.hass, self.broker, self.clock = hass, broker, clock
        self.ids = _outage_ids(hass)
        self.failures: list[str] = []
        self.pv = self.load = 0.0
        self.draw: float | None = 0.0

    async def start(self) -> None:
        """Set the owner's values, subscribe, and get both sensors to a real `off`."""
        for key, value in {"sun_heating_power": 2200, "sun_hot_water_power": 3600,
                           "sun_on_delay": 10, "sun_off_delay": 20}.items():
            await self.hass.services.async_call(
                "input_number", "set_value",
                {"entity_id": f"input_number.victron_outage_{key}", "value": value}, blocking=True)
        await wait_subscribed(
            self.hass, self.broker, _SHELLY, *(f"{_GX}/{t}" for t, _ in _INPUTS.values()))
        await self.clock.align()
        await self.hold(21 * 60)
        self.check("start", _OFF, _OFF)

    async def send(self) -> None:
        """Publish the current inputs, as the devices do continuously (draw None: Shelly silent)."""
        await _publish_inputs(
            self.hass, self.broker, _DEFAULTS | {"dc_pv": self.pv, "ac_l1": self.load})
        if self.draw is not None:
            await publish(self.hass, self.broker, _SHELLY, {"total_act_power": self.draw})
        await mqtt_sync(self.hass, self.broker)

    async def hold(self, seconds: float, **inputs: float | None) -> None:
        """Set inputs (pv, load, draw in W) and keep them for `seconds`."""
        for key, value in inputs.items():
            setattr(self, key, value)
        await self.clock.hold(seconds, self.send)

    def check(self, where: str, heating: Any, hot_water: Any) -> None:
        """Collect a failure for each sensor that does not match."""
        self.failures += check_states(
            self.hass, self.ids, {"heating": heating, "hot_water": hot_water}, where)

    def done(self) -> None:
        """One assert listing every failed check."""
        assert not self.failures, "\n".join(self.failures)


@pytest.mark.package("energy")
async def test_sun_thresholds_and_delays(ha: HomeAssistant, broker: Broker, clock: Clock) -> None:
    """Threshold edges per sensor, 10 min on, 20 min off, and interruptions shorter than both."""
    sun = _Sun(ha, broker, clock)
    await sun.start()
    # 1 W short of heating for longer than the on delay.
    await sun.hold(15 * 60, pv=2699, load=500)
    sun.check("2199 W", _OFF, _OFF)
    # Exactly the heating threshold: on after 10 min, not at 9:50. Hot water stays off.
    await sun.hold(590, pv=2700)
    sun.check("2200 W for 9:50", _OFF, _OFF)
    await sun.hold(15)
    sun.check("2200 W for 10:05", _ON, _OFF)
    # Hot water: 1 W short, then exactly its threshold.
    await sun.hold(15 * 60, pv=4099)
    sun.check("3599 W", _ON, _OFF)
    await sun.hold(605, pv=4100)
    sun.check("3600 W for 10:05", _ON, _ON)
    # A cloud shorter than the off delay changes nothing and does not count towards the next.
    await sun.hold(19 * 60, pv=0)
    sun.check("19 min cloud", _ON, _ON)
    await sun.hold(60, pv=4100)
    await sun.hold(19 * 60 + 50, pv=0)
    sun.check("19:50 of the second cloud", _ON, _ON)
    await sun.hold(15)
    sun.check("20:05 of the second cloud", _OFF, _OFF)
    # A gap in the sun restarts the on delay.
    await sun.hold(9 * 60, pv=4100)
    await sun.hold(60, pv=0)
    await sun.hold(9 * 60, pv=4100)
    sun.check("9 min after a gap", _OFF, _OFF)
    await sun.hold(65)
    sun.check("10:05 after a gap", _ON, _ON)
    sun.done()


@pytest.mark.package("energy")
async def test_sun_adds_own_draw_and_follows_helpers(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """A running heat pump keeps its permission; without its draw added back it would lose it."""
    sun = _Sun(ha, broker, clock)
    await sun.start()
    # 2300 W left; then the compressor takes 1800 W: net 500 W + draw 1800 W, still 2300 W.
    await sun.hold(605, pv=2800, load=500)
    sun.check("before the run", _ON, _OFF)
    await sun.hold(25 * 60, load=2300, draw=1800)
    sun.failures += check_states(ha, sun.ids, {"pv_net": near(500)}, "during the run")
    sun.check("25 min into the run", _ON, _OFF)
    # A parameter change is evaluated: hot water covered from 2300 W after a 2 min delay.
    for key, value in (("sun_on_delay", 2), ("sun_hot_water_power", 2300)):
        await ha.services.async_call(
            "input_number", "set_value",
            {"entity_id": f"input_number.victron_outage_{key}", "value": value}, blocking=True)
    await sun.hold(115)
    sun.check("1:55 after the change", _ON, _OFF)
    await sun.hold(10)
    sun.check("2:05 after the change", _ON, _ON)
    sun.done()


@pytest.mark.package("energy")
async def test_sun_missing_input_is_not_covered(
    ha: HomeAssistant, broker: Broker, clock: Clock
) -> None:
    """Shelly or GX expired: off at once, no 20 min grace; back: the full on delay again."""
    sun = _Sun(ha, broker, clock)
    await sun.start()
    await sun.hold(605, pv=5000)
    sun.check("covered", _ON, _ON)
    # Shelly silent: its sensor expires 120 s after its last message.
    await sun.hold(125, draw=None)
    sun.check("Shelly expired", _OFF, _OFF)
    await sun.hold(9 * 60, draw=0)
    sun.check("Shelly back for 9 min", _OFF, _OFF)
    # It expires again while the on delay runs: the pending permission is dropped.
    await sun.hold(125, draw=None)
    await sun.hold(9 * 60, draw=0)
    sun.check("Shelly back again for 9 min", _OFF, _OFF)
    await sun.hold(65)
    sun.check("Shelly back for 10:05", _ON, _ON)
    # GX silent: PV net is unavailable, the Shelly keeps sending.
    for _ in range(3):
        await publish(ha, broker, _SHELLY, {"total_act_power": 0})
        await mqtt_sync(ha, broker)
        await clock.advance(50)
    sun.failures += check_states(ha, sun.ids, {"pv_net": _UNAV}, "GX silent")
    sun.check("GX expired", _OFF, _OFF)
    sun.done()


@pytest.fixture
def restored_sun_permission(recorder_mock: Any, hass: HomeAssistant) -> None:
    """The state before a restart: heating covered. Request it BEFORE `ha`, which boots HA.

    Both sensors' inputs stay silent. `recorder_mock` first: its database fixture must be set up before `hass`.
    """
    # The extra data a template binary sensor stores; without it HA restores nothing.
    mock_restore_cache_with_extra_data(hass, [
        (State("binary_sensor.victron_outage_sun_covers_heating", "on"), {"auto_off_time": None}),
    ])


async def test_restored_sun_permission_drops_without_inputs(
    restored_sun_permission: None, ha: HomeAssistant
) -> None:
    """Restart with GX and Shelly silent: the restored `on` is dropped, not held for 20 min.

    No `clock`: freezing fires every boot-time timer, which would end a wrong 20 min grace too.
    """
    ids = _outage_ids(ha)
    assert ha.states.get(ids["pv_net"]).state == "unavailable"
    assert ha.states.get(ids["heating"]).state == "off"
