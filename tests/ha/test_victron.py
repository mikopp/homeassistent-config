"""Victron power-domain formulas and accumulators (packages/victron.yaml), in-process.

Covers the instant-power templates (one case each), the battery/grid accumulators, and on real
minute ticks the η gate, export, night, conversion loss, solar-yield counter delta and battery
residual. Last section: the periodic full charge (full detection, start, release) against a fake
GX that answers the `W/` and `R/` topics of the two ESS settings.

`test_instant_power_table`: ONE test on one fresh HA loops over the cases (stateless
formulas). Every case first publishes a reset vector and checks that the derived
sensors show it, then publishes the case's inputs and checks its expectations; all failures are
collected into one assert that names each failing case.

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

import json
import threading
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass, field
from typing import Any
from datetime import datetime, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from conftest import (
    Broker,
    Clock,
    at_least,
    check_states,
    entity_id,
    is_state,
    local_at,
    mqtt_sync,
    near,
    next_day,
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


# ── Periodic full charge ─────────────────────────────────────────────────────────────────
# The GX is faked by the test client: it records every write, applies it and answers on `N/`
# (on change and on request), as dbus-flashmq does. Runs are waited for in real time (`_Charge.settle`):
# `async_block_till_done` would hang on a `wait_template` or `delay` of the frozen clock.
_PORTAL = _GX.split("/")[1]
_STATE, _LIMIT = "BatteryLife/State", "MaxChargePower"
_CGWACS = f"{_PORTAL}/settings/0/Settings/CGwacs/"
_ACTIVE = "input_boolean.victron_full_charge_active"
_ENABLED = "input_boolean.victron_full_charge_enabled"
_LAST_FULL = "input_datetime.victron_last_full_charge"
_ATTEMPT = "input_datetime.victron_last_full_charge_attempt"
_FULL = "binary_sensor.victron_battery_full"
_BATT_I = f"{_GX}/system/0/Dc/Battery/Current"
_MAIN = "automation.victron_full_charge"
_SCRIPTS = ("script.victron_gx_setting", "script.victron_full_charge_release")
_NOTIFY = "notify.mobile_app_greywinds_iphone"


class _Gx:
    """The two ESS settings of a fake GX (no HA subscription: MQTT's subscribe cooldown does not
    elapse on a frozen clock).

    mute: settings that are never answered. deaf: settings whose writes are ignored.
    """

    def __init__(self, hass: HomeAssistant, broker: Broker, clock: Clock) -> None:
        self.hass, self.broker, self.clock = hass, broker, clock
        self.values: dict[str, float] = {_STATE: 10, _LIMIT: -1}
        self.writes: list[tuple[str, float]] = []
        self.requests = 0
        self.mute: set[str] = set()
        self.deaf: set[str] = set()
        self.on_write: Callable[[str, float], None] | None = None

    async def start(self) -> None:
        await wait_subscribed(
            self.hass, self.broker,
            *(f"N/+/settings/0/Settings/CGwacs/{s}" for s in (_STATE, _LIMIT)),
        )
        self._seen = len(self.broker.received)

    def pump(self) -> None:
        """Handle what HA published on `W/` and `R/` since the last call (test client's log)."""
        new = self.broker.received[self._seen:]
        self._seen += len(new)
        for topic, payload in new:
            kind, rest = topic.split("/", 1)
            if not (kind == "W" or (kind == "R" and "/settings/" in rest)):
                continue
            setting = rest.removeprefix(_CGWACS)
            # Nothing but these two settings of this GX is ever written (never the minimum SoC).
            assert rest.startswith(_CGWACS) and setting in (_STATE, _LIMIT), topic
            if kind == "R":
                self.requests += 1
                self.publish(setting)
                continue
            value = json.loads(payload)["value"]
            self.writes.append((setting, value))
            if self.on_write:
                self.on_write(setting, value)
            if setting not in self.deaf:
                self.values[setting] = value
                self.publish(setting)

    def publish(self, setting: str) -> None:
        """Publish the current value on `N/`, a moment later than whatever came before."""
        if setting in self.mute:
            return
        self.clock._freezer.tick(timedelta(milliseconds=1))  # noqa: SLF001
        self.broker.send(f"N/{_CGWACS}{setting}", {"value": self.values[setting]})


class _Charge:
    """Drives the full-charge feature on one HA: helpers, clock, battery voltage, fake GX."""

    def __init__(self, hass: HomeAssistant, broker: Broker, clock: Clock) -> None:
        self.hass, self.broker, self.clock = hass, broker, clock
        self.gx = _Gx(hass, broker, clock)

    async def setup(self) -> None:
        await self.gx.start()
        await wait_subscribed(self.hass, self.broker, _BATT_I,
                              *(f"{_GX}/{t}" for t, _ in _INPUTS.values()))
        await self.call("input_number.set_value", "input_number.victron_full_charge_interval",
                        value=14)
        await self.arm()

    async def call(self, action: str, target: str, **data: Any) -> None:
        domain, name = action.split(".")
        await self.hass.services.async_call(domain, name, {"entity_id": target, **data})
        await self.pause()

    async def switch(self, on: bool, entity: str = _ENABLED) -> None:
        await self.call(f"input_boolean.turn_{'on' if on else 'off'}", entity)

    async def stamp(self, entity: str, when: datetime) -> None:
        await self.call("input_datetime.set_datetime", entity, timestamp=when.timestamp())

    async def pause(self, seconds: float = 0.01) -> None:
        """Real time for socket I/O and the loop."""
        await self.hass.async_add_executor_job(threading.Event().wait, seconds)

    def running(self) -> bool:
        return bool(self.hass.states.get(_MAIN).attributes.get("current")) or any(self.hass.states.get(s).state == "on" for s in _SCRIPTS)

    async def settle(self) -> None:
        """Wait until no run is left, or the runs are stuck waiting for the clock."""
        quiet, seen = 0, -1
        for _ in range(500):
            await self.pause()
            self.gx.pump()
            traffic = len(self.broker.received)
            quiet = quiet + 1 if traffic == seen else 0
            seen = traffic
            if quiet >= (3 if not self.running() else 15):
                return
        raise AssertionError(f"not settled: {self.broker.received[-10:]}")

    async def step(self, seconds: float) -> None:
        """Move the clock and let everything that came due run."""
        self.clock._freezer.tick(timedelta(seconds=seconds))  # noqa: SLF001
        async_fire_time_changed(self.hass)
        await self.settle()
        await self.clock._settle_mqtt_ping()  # noqa: SLF001

    async def run(self, seconds: float, step: float = 10) -> None:
        """Move on in small steps, so `wait_template` timeouts and retry delays elapse."""
        for _ in range(int(seconds / step)):
            await self.step(step)

    async def idle_until(self, hour: int, minute: int = 0, *, days: int = 1) -> None:
        """`jump` with the switch off, so no 22:00 on the way starts a charge."""
        await self.switch(False)
        await self.jump(hour, minute, days=days)
        await self.switch(True)
        self.gx.writes.clear()

    async def jump(self, hour: int, minute: int = 0, second: int = 0, *, days: int = 0) -> None:
        """Move to a wall-clock time: today, or `days` later."""
        day = dt_util.now().date() + timedelta(days=days)
        when = local_at(day, hour, minute, second)
        await self.step((when - dt_util.now()).total_seconds())

    async def arm(self, *, full_days: float = 30, attempt_days: int = 10) -> None:
        """Go to 21:59:30 of a new day with a charge due (unless the arguments say not)."""
        await self.switch(False)  # the move passes earlier 22:00s
        when = local_at(next_day(), 21, 59, 30)
        await self.step((when - dt_util.now()).total_seconds())
        await self.stamp(_LAST_FULL, when - timedelta(days=full_days))
        await self.stamp(_ATTEMPT, when - timedelta(days=attempt_days))
        await self.switch(True)
        self.gx.writes.clear()
        self.notifications.clear()

    async def start(self) -> None:
        """22:00."""
        await self.step(30)

    @property
    def notifications(self) -> list[Any]:
        return self.hass.data["service_calls"][_NOTIFY]

    def titles(self) -> list[str]:
        """Titles of the Victron notifications (other packages notify too)."""
        return [t for c in self.notifications if (t := c.data["title"]).startswith("Victron")]

    def state(self, entity: str) -> str:
        return self.hass.states.get(entity).state

    def when(self, entity: str) -> float:
        return self.hass.states.get(entity).attributes["timestamp"]

    async def feed(self, volts: float, amps: float | None = 1.0) -> None:
        """One push of the GX: battery voltage and current with live load and grid."""
        if amps is not None:
            await publish(self.hass, self.broker, _BATT_I, {"value": amps})
        values = _DEFAULTS | {"batt_v": volts}
        for key in ("batt_v", "ac_l1", "ac_l2", "ac_l3", "grid_l1", "grid_l2", "grid_l3"):
            await publish(self.hass, self.broker, f"{_GX}/{_INPUTS[key][0]}", {"value": values[key]})
        await self.hass.async_add_executor_job(self.broker.flush)
        await self.settle()

    async def hold(self, volts: float, minutes: int, amps: float | None = 1.0) -> None:
        """Keep the battery at `volts` and `amps` for some minutes (load and grid expire after 120 s)."""
        for _ in range(minutes):
            await self.feed(volts, amps)
            await self.step(60)
        await self.feed(volts, amps)


@pytest.fixture
async def charge(ha: HomeAssistant, broker: Broker, clock: Clock) -> AsyncGenerator[_Charge]:
    c = _Charge(ha, broker, clock)
    await c.setup()
    yield c
    # No run may be left waiting on the frozen clock at shutdown.
    await c.call("automation.turn_off", _MAIN)
    for entity in _SCRIPTS:
        await c.call("script.turn_off", entity)


async def test_full_needs_voltage_without_a_break_not_soc(charge: _Charge) -> None:
    """D4/D6: 54.2 V for 30 min stamps the last full charge; SoC 100 % does not; a dip or a
    silent GX restarts the 30 min. Works with the switch off."""
    await charge.switch(False)
    before = charge.when(_LAST_FULL)
    await publish(charge.hass, charge.broker, f"{_GX}/system/0/Dc/Battery/Soc", {"value": 100})
    await charge.hold(54.19, 35)
    assert charge.state(_FULL) == "off"
    await charge.hold(54.2, 20)
    await charge.hold(54.1, 1)  # dip
    await charge.hold(54.2, 29)
    assert charge.state(_FULL) == "off"
    assert charge.when(_LAST_FULL) == before
    await charge.hold(54.2, 1)
    assert charge.state(_FULL) == "on"
    stamped = charge.when(_LAST_FULL)
    assert abs(stamped - dt_util.utcnow().timestamp()) < 120
    # A full battery that stays full is not stamped again.
    await charge.hold(54.3, 5)
    assert charge.when(_LAST_FULL) == stamped
    assert not charge.gx.writes


async def test_full_needs_almost_no_current(charge: _Charge) -> None:
    """D4: the full voltage in the middle of a fast charge (54.4 V at 84 A, seen 2026-12-23) is
    not full; the 30 min count from the moment the current is below 6 A, either direction."""
    await charge.switch(False)
    before = charge.when(_LAST_FULL)
    await charge.hold(54.4, 35, amps=84)
    await charge.hold(54.4, 35, amps=6)
    await charge.hold(54.4, 35, amps=-6)
    assert (charge.state(_FULL), charge.when(_LAST_FULL)) == ("off", before)
    await charge.hold(54.4, 20, amps=5.9)
    await charge.hold(54.4, 1, amps=20)  # current rises again
    await charge.hold(54.4, 29, amps=5.9)
    assert (charge.state(_FULL), charge.when(_LAST_FULL)) == ("off", before)
    await charge.hold(54.4, 1, amps=5.9)
    assert charge.state(_FULL) == "on"
    assert charge.when(_LAST_FULL) > before


async def test_full_not_confirmed_without_a_current(charge: _Charge) -> None:
    """The BMS current was never published: unknown is not taken as "no current"."""
    await charge.switch(False)
    assert charge.state("sensor.victron_battery_current") in ("unknown", "unavailable")
    await charge.hold(54.4, 31, amps=None)
    assert charge.state("sensor.victron_battery_voltage") == "54.4"
    assert charge.state(_FULL) == "off"


async def test_full_not_confirmed_by_a_silent_gx(charge: _Charge) -> None:
    """Load and grid expire while the voltage (24 h expiry) keeps its old value: no full."""
    await charge.switch(False)
    before = charge.when(_LAST_FULL)
    await charge.hold(54.6, 20)
    for _ in range(30):
        await charge.step(60)
    assert charge.state("sensor.victron_battery_voltage") == "54.6"
    assert charge.state(_FULL) == "off"
    assert charge.when(_LAST_FULL) == before


async def test_not_due_writes_nothing(charge: _Charge) -> None:
    """D1: switch off, a recent full charge, a recent attempt or a running charge: no write."""
    cases: list[tuple[str, dict[str, int]]] = [
        ("switch off", {}),
        ("full 13 days ago", {"full_days": 13}),
        ("attempt 2 days ago", {"attempt_days": 2}),
    ]
    for name, arm in cases:
        await charge.arm(**arm)
        await charge.switch(name != "switch off")
        requests = charge.gx.requests
        await charge.start()
        await charge.run(40)
        assert (charge.gx.writes, charge.state(_ACTIVE)) == ([], "off"), name
        assert charge.gx.requests == requests, name
    # Solar filled the battery last week (D6): the next night stays idle.
    await charge.arm()
    await charge.switch(False)  # the 31 min pass 22:00
    await charge.hold(54.5, 31)
    stamped = charge.when(_LAST_FULL)
    assert dt_util.utcnow().timestamp() - stamped < 120
    # 21:59:30 of the next day with the detector's own stamp (battery empty again).
    await charge.feed(52.0)
    await charge.switch(False)
    await charge.jump(21, 59, 30, days=1)
    await charge.switch(True)
    await charge.start()
    assert (charge.gx.writes, charge.when(_LAST_FULL)) == ([], stamped)
    # Full battery right now: no start, whatever the stamp says.
    await charge.arm()
    await charge.switch(False)
    await charge.jump(21, 28, days=1)
    await charge.hold(54.5, 31)  # until 21:59
    assert charge.state(_FULL) == "on"
    await charge.stamp(_LAST_FULL, dt_util.now() - timedelta(days=30))
    await charge.switch(True)
    await charge.step(90)
    assert dt_util.now().hour == 22
    assert (charge.gx.writes, charge.state(_FULL)) == ([], "on")
    # Control: the same setup, only older, does start (3 days attempt gap is enough).
    await charge.arm(full_days=15, attempt_days=3)
    await charge.start()
    assert charge.gx.writes == [(_LIMIT, 2300), (_STATE, 9)]


async def test_start_order_and_release_after_the_hold(charge: _Charge) -> None:
    """D8: limit, read-back, state 9. D5/D9: 60 min after full, state 10 first, then -1."""
    await charge.start()
    assert charge.gx.writes == [(_LIMIT, 2300), (_STATE, 9)]
    received = charge.broker.received
    limit_ok = next(i for i, (t, p) in enumerate(received)
                    if t == f"N/{_CGWACS}{_LIMIT}" and json.loads(p)["value"] == 2300)
    state_write = next(i for i, (t, _) in enumerate(received) if t == f"W/{_CGWACS}{_STATE}")
    assert limit_ok < state_write
    assert charge.state(_ACTIVE) == "on"
    assert abs(charge.when(_ATTEMPT) - dt_util.utcnow().timestamp()) < 60
    assert charge.titles() == ["Victron: full charge started"]

    await charge.hold(54.4, 30)
    assert charge.state(_FULL) == "on"
    full = charge.when(_LAST_FULL)
    await charge.hold(54.4, 58)
    assert (charge.state(_ACTIVE), len(charge.gx.writes)) == ("on", 2)
    await charge.hold(54.4, 3)
    assert charge.state(_ACTIVE) == "off"
    assert charge.gx.writes[2:] == [(_STATE, 10), (_LIMIT, -1)]
    assert charge.when(_LAST_FULL) == full
    assert charge.titles()[-1] == "Victron: full charge ended"
    assert "full reached" in charge.notifications[-1].data["message"]
    assert "54.4 V" in charge.notifications[-1].data["message"]


async def test_time_limit_releases_and_reports_not_full(charge: _Charge) -> None:
    """D7: not full by 10:00: released and reported."""
    await charge.start()
    await charge.jump(9, 59, 0, days=1)
    assert (charge.state(_ACTIVE), len(charge.gx.writes)) == ("on", 2)
    await charge.run(120, 30)
    assert charge.state(_ACTIVE) == "off"
    assert charge.gx.writes[2:] == [(_STATE, 10), (_LIMIT, -1)]
    assert charge.titles()[-1] == "Victron: battery not full in time"


@pytest.mark.parametrize("state", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
async def test_start_only_from_without_batterylife(charge: _Charge, state: int) -> None:
    """D2: states 10-12 start; anything else is refused with a notification and no write."""
    charge.gx.values[_STATE] = state
    attempt = charge.when(_ATTEMPT)
    await charge.start()
    if state >= 10:
        assert charge.gx.writes == [(_LIMIT, 2300), (_STATE, 9)]
        return
    assert (charge.gx.writes, charge.state(_ACTIVE)) == ([], "off")
    assert charge.when(_ATTEMPT) == attempt
    assert charge.titles() == ["Victron: full charge not started"]
    assert str(state) in charge.notifications[0].data["message"]


async def test_owner_limit_is_neither_overwritten_nor_reset(charge: _Charge) -> None:
    """D9: a limit that is not -1 stays through start and release."""
    charge.gx.values[_LIMIT] = 5000
    await charge.start()
    assert charge.gx.writes == [(_STATE, 9)]
    await charge.switch(False)
    await charge.run(70)
    assert charge.gx.writes == [(_STATE, 9), (_STATE, 10)]
    assert (charge.state(_ACTIVE), charge.gx.values[_LIMIT]) == ("off", 5000)


@pytest.mark.parametrize("new_state", [10, 2])
async def test_owner_changes_the_mode_mid_charge(charge: _Charge, new_state: int) -> None:
    """D9: the owner's state is left alone, only our limit is taken back."""
    await charge.start()
    charge.gx.writes.clear()
    charge.gx.values[_STATE] = new_state
    charge.gx.publish(_STATE)
    await charge.settle()
    await charge.run(120, 30)
    assert charge.gx.writes == [(_LIMIT, -1)]
    assert (charge.state(_ACTIVE), charge.gx.values[_STATE]) == ("off", new_state)


async def test_switch_off_mid_charge_releases(charge: _Charge) -> None:
    await charge.start()
    charge.gx.writes.clear()
    await charge.switch(False)
    await charge.run(90, 30)
    assert charge.gx.writes == [(_STATE, 10), (_LIMIT, -1)]
    assert charge.state(_ACTIVE) == "off"


async def test_switch_off_during_the_start_never_writes_state_9(charge: _Charge) -> None:
    def off(setting: str, value: float) -> None:
        charge.hass.states.async_set(_ENABLED, "off")

    charge.gx.on_write = off
    await charge.start()
    await charge.run(60)
    assert charge.gx.writes == [(_LIMIT, 2300), (_LIMIT, -1)]
    assert charge.state(_ACTIVE) == "off"
    assert charge.titles() == ["Victron: full charge not started"]


async def _restarted(charge: _Charge, *, state: int, started_ago: timedelta) -> None:
    """The situation after an HA restart: helpers restored, no read-back received yet."""
    charge.gx.values |= {_STATE: state, _LIMIT: 2300}
    await charge.stamp(_ATTEMPT, dt_util.now() - started_ago)
    await charge.switch(True, _ACTIVE)


async def test_restart_inside_the_window_continues(charge: _Charge) -> None:
    """D10: started 22:00, now 03:00: the charge keeps running."""
    await charge.idle_until(3)
    await _restarted(charge, state=9, started_ago=timedelta(hours=5))
    await charge.run(300, 60)
    assert (charge.gx.writes, charge.state(_ACTIVE)) == ([], "on")
    assert charge.state("sensor.victron_ess_state") == "9"  # it asked


@pytest.mark.parametrize("hours", [13, 29, 24 * 5])
async def test_restart_outside_the_window_releases(charge: _Charge, hours: int) -> None:
    """D10: HA was down past 10:00 (also past the next night): released at once."""
    await charge.idle_until(11)
    await _restarted(charge, state=9, started_ago=timedelta(hours=hours))
    await charge.run(90, 30)
    assert charge.gx.writes == [(_STATE, 10), (_LIMIT, -1)]
    assert charge.state(_ACTIVE) == "off"


async def test_restart_between_limit_and_state_cleans_the_limit(charge: _Charge) -> None:
    """Aborted start: our limit is left, state 9 was never written: only the limit is reset."""
    await charge.idle_until(22, 2, days=0)
    await _restarted(charge, state=10, started_ago=timedelta(minutes=2))
    await charge.run(180, 30)
    assert charge.gx.writes == [(_LIMIT, -1)]
    assert charge.state(_ACTIVE) == "off"


async def _snapshot(ha: HomeAssistant, broker: Broker, state: int, limit: int) -> None:
    """The two ESS settings as the start keep-alive's full publish delivers them."""
    for setting, value in ((_STATE, state), (_LIMIT, limit)):
        topic = f"N/+/settings/0/Settings/CGwacs/{setting}"
        await ha.async_add_executor_job(broker.wait_subscribed, topic)
        await publish(ha, broker, f"N/{_CGWACS}{setting}", {"value": value})
    await mqtt_sync(ha, broker)


@pytest.mark.parametrize(("state", "limit", "active"), [
    (9, 2300, "on"), (9, -1, "off"), (10, 2300, "off"), (9, 5000, "off"),
])
async def test_lost_active_flag_is_recovered_after_start(
    ha: HomeAssistant, broker: Broker, state: int, limit: int, active: str
) -> None:
    """State 9 AND our limit right after HA start is our charge; anything else is the owner's."""
    assert ha.states.get("binary_sensor.victron_ha_just_started").state == "on"
    assert ha.states.get(_ACTIVE).state == "off"
    await _snapshot(ha, broker, state, limit)
    assert ha.states.get(_ACTIVE).state == active
    assert not [t for t, _ in broker.received if t.startswith("W/")]


async def test_no_recovery_long_after_start(charge: _Charge) -> None:
    """Later the same values are an owner's manual charge: not taken over."""
    await charge.switch(False)
    charge.gx.values |= {_STATE: 9, _LIMIT: 2300}
    charge.gx.publish(_STATE)
    charge.gx.publish(_LIMIT)
    await charge.run(120, 30)
    assert charge.state("binary_sensor.victron_ha_just_started") == "off"
    assert (charge.gx.writes, charge.state(_ACTIVE)) == ([], "off")


async def test_no_answer_at_start_writes_nothing(charge: _Charge) -> None:
    """D11 and stale values: an old read-back that already shows the target is no answer."""
    charge.gx.publish(_STATE)
    charge.gx.publish(_LIMIT)
    await charge.settle()
    charge.gx.mute |= {_STATE, _LIMIT}
    await charge.start()
    await charge.run(90)
    assert (charge.gx.writes, charge.state(_ACTIVE)) == ([], "off")
    assert charge.titles() == ["Victron: full charge not started"]


async def test_unconfirmed_limit_never_reaches_state_9(charge: _Charge) -> None:
    """D8/D11: the limit write is lost: 3 tries, no state 9, flag released."""
    charge.gx.deaf.add(_LIMIT)
    await charge.start()
    await charge.run(90)
    assert charge.gx.writes == [(_LIMIT, 2300)] * 3
    assert charge.state(_ACTIVE) == "off"
    assert charge.titles() == ["Victron: full charge not started"]


async def test_unconfirmed_state_9_releases_again(charge: _Charge) -> None:
    """D11: state 9 is not confirmed: the start is undone."""
    charge.gx.deaf.add(_STATE)
    await charge.start()
    await charge.run(90)
    assert charge.gx.writes == [(_LIMIT, 2300)] + [(_STATE, 9)] * 3 + [(_LIMIT, -1)]
    assert charge.state(_ACTIVE) == "off"
    assert charge.titles() == ["Victron: full charge not started"]


async def test_failed_release_keeps_the_flag_retries_and_notifies_once(charge: _Charge) -> None:
    """D11: state 10 is not accepted: limit untouched, retried every 5 min, one notification."""
    await charge.start()
    charge.gx.writes.clear()
    charge.notifications.clear()
    charge.gx.deaf.add(_STATE)
    await charge.switch(False)
    await charge.run(60)  # first tick
    await charge.run(120)
    first = len(charge.gx.writes)
    await charge.run(900)
    assert set(charge.gx.writes) == {(_STATE, 10)}  # D8: the limit waits for the state
    assert len(charge.gx.writes) >= first + 6  # two more rounds at least
    assert charge.state(_ACTIVE) == "on"
    assert charge.titles() == ["Victron: full charge release not confirmed"]
    charge.gx.deaf.clear()
    await charge.run(360)
    assert charge.gx.writes[-2:] == [(_STATE, 10), (_LIMIT, -1)]
    assert charge.state(_ACTIVE) == "off"
    assert charge.titles()[-1] == "Victron: full charge ended"


async def test_release_with_silent_gx_is_not_confirmed(charge: _Charge) -> None:
    """Stale read-backs (state 10, limit -1) are not a confirmation of a release."""
    await charge.start()
    charge.gx.writes.clear()
    charge.gx.mute |= {_STATE, _LIMIT}
    charge.gx.values |= {_STATE: 10, _LIMIT: -1}
    await charge.switch(False)
    await charge.run(120)
    assert (charge.state(_ACTIVE), charge.gx.writes) == ("on", [])


async def test_full_close_to_the_time_limit_releases_once(charge: _Charge) -> None:
    """Full at 09:30: the hold would end 10:30, the time limit wins and reports full."""
    await charge.start()
    await charge.jump(9, 0, days=1)
    charge.gx.writes.clear()
    await charge.hold(54.4, 31)
    assert charge.state(_FULL) == "on"
    assert charge.state(_ACTIVE) == "on"
    await charge.hold(54.4, 30)
    assert charge.state(_ACTIVE) == "off"
    assert charge.gx.writes == [(_STATE, 10), (_LIMIT, -1)]
    assert charge.titles()[-1] == "Victron: full charge ended"
    assert "time limit" in charge.notifications[-1].data["message"]
