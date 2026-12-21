"""Weather package (packages/weather.yaml): wet bulb, rain plate, precipitation type, melt-out,
closed-roof rule and the observation logger, in-process.

How the tests drive the package (everything through real triggers):
- The weather station has no integration in the test HA: temperature, humidity, pressure, rain
  rate and the two rain counters are seeded with the attributes the live sensors carry. With
  RH 100 % the wet bulb equals the air temperature exactly, so the classification tables set
  Tw by setting T (the wet-bulb test proves Tw = T at RH 100 first).
- The plate is read from the REAL `sensor.pergola_lock` (packages/pergola.yaml), driven through
  its seeded Somfy inputs (the two lock originators and timers), as production does. The one
  exception is the 11-27 case (a held lock that turns from `rain` into `device`): the real lock
  sensor keeps `rain` while a timer runs after the originator drops to `unknown`, and the live
  originators know no other value, so that test pins `sensor.pergola_lock` to `device` (its
  inputs hold that state: no originator named, a timer running).
- Every automation is off (the pergola state machine waits on delays that never come due on the
  frozen clock); the logger test turns the weather reset automation back on.
- The thresholds are the shared baseline's recommended values (D-S8): snow ≤ 0.5 °C, rain ≥
  1.4 °C, grace 30 min, hold 2 h.
- Expected wet-bulb values come from `_tw_ref`, an independent Python port of the psychrometric
  equation (plan "Wet bulb"; solved to 1e-12 K, not the template's 25 steps), literal anchors,
  and Stull (2011) as a coarse oracle.
- The trigger-based binary sensors read `unknown` until their first trigger; "not on" is asserted
  as `!= "on"`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from conftest import Clock, apply_baseline, entity_id, seed

# ── Entities ──────────────────────────────────────────────────────────────────
_T_ID = "sensor.wheatherstation_outdoor_temperature"
_RH_ID = "sensor.wheatherstation_humidity"
_P_ID = "sensor.wheatherstation_absolute_pressure"
_RATE_ID = "sensor.wheatherstation_rain_rate"
_EVENT_ID = "sensor.wheatherstation_event_rain"
_DAILY_ID = "sensor.wheatherstation_daily_rain"
_ORIGIN = ("sensor.dach_links_priority_lock_originator", "sensor.dach_rechts_priority_lock_originator")
_TIMER = ("sensor.dach_links_priority_lock_timer", "sensor.dach_rechts_priority_lock_timer")
_COVERS = ("cover.dach_links", "cover.dach_rechts")
_LAST_SET = "input_number.pergola_last_set_slat_angle"
_OBSERVED = "input_select.weather_observed_precipitation"

# Attributes as the live station sensors carry them (plan "Live facts for Phase 2").
_A_T = {"unit_of_measurement": "°C", "device_class": "temperature", "state_class": "measurement"}
_A_RH = {"unit_of_measurement": "%", "device_class": "humidity", "state_class": "measurement"}
_A_P = {"unit_of_measurement": "hPa", "device_class": "pressure", "state_class": "measurement"}
_A_RATE = {"unit_of_measurement": "mm/h", "device_class": "precipitation_intensity",
           "state_class": "measurement"}
_A_RAIN = {"unit_of_measurement": "mm", "device_class": "precipitation",
           "state_class": "total_increasing"}
_A_COVER = {"device_class": "awning", "closed_tilt_positions": [0]}

# Template entities by unique_id (platform `template`); ids are looked up, never derived.
_UIDS = {
    "tw": ("sensor", "weather_wet_bulb_temperature"),
    "plate": ("sensor", "weather_rain_plate"),
    "plate_code": ("sensor", "weather_rain_plate_code"),
    "observed_code": ("sensor", "weather_observed_precipitation_code"),
    "tracker": ("sensor", "weather_plate_lock"),
    "melt": ("binary_sensor", "weather_snow_melt_out"),
    "after_lock": ("binary_sensor", "weather_snow_after_lock"),
    "type": ("sensor", "weather_precipitation_type"),
    "code": ("sensor", "weather_precipitation_code"),
    "lock": ("sensor", "pergola_lock"),
}

# A tip shows as rain_rate 1.2 for about 10 min (live facts).
_TIP_RATE = 1.2
# Code scale of sensor.weather_precipitation_code (D-S7).
_CODE = {"none": "0", "rain": "2", "mixed": "3", "snow": "4"}


# ── Independent references ─────────────────────────────────────────────────────
def _es(t: float) -> float:
    """Magnus saturation vapour pressure over water (hPa), plan "Wet bulb"."""
    return 6.112 * math.exp(17.62 * t / (243.12 + t))


def _tw_ref(t: float, rh: float, p: float) -> float:
    """Psychrometric wet bulb: e_s(Tw) − γ·p·(T − Tw) = RH/100·e_s(T), γ = 6.62e-4, by bisection."""
    lo, hi = t - 40.0, t
    for _ in range(100):
        mid = (lo + hi) / 2
        if _es(mid) - 6.62e-4 * p * (t - mid) - rh / 100 * _es(t) > 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def _stull(t: float, rh: float) -> float:
    """Stull (2011) empirical wet bulb at sea-level pressure (coarse oracle, D-S3)."""
    return (t * math.atan(0.151977 * math.sqrt(rh + 8.313659)) + math.atan(t + rh)
            - math.atan(rh - 1.676331) + 0.00391838 * rh ** 1.5 * math.atan(0.023101 * rh)
            - 4.686035)


def test_wet_bulb_reference_anchors() -> None:
    """The Python port reproduces the independent anchors (another port, plan step 4)."""
    anchors = [((4.0, 97, 972), 3.80), ((4.0, 100, 972), 4.0), ((0.5, 95, 975), 0.21),
               ((-5.0, 60, 960), -6.80), ((10.0, 50, 1000), 5.56)]
    misses = [f"{args}: {_tw_ref(*args):.3f}, want {want}" for args, want in anchors
              if abs(_tw_ref(*args) - want) > 0.01]
    assert not misses, "\n".join(misses)


# ── Harness ───────────────────────────────────────────────────────────────────
class _Wx:
    """The repo HA prepared for the weather package, on the frozen clock."""

    def __init__(self, hass: HomeAssistant, clock: Clock) -> None:
        self.hass = hass
        self.clock = clock
        self.ids = {k: entity_id(hass, d, "template", u) for k, (d, u) in _UIDS.items()}

    # Reading
    def state(self, key: str) -> str | None:
        s = self.hass.states.get(self.ids.get(key, key))
        return s.state if s else None

    def attr(self, key: str, name: str) -> Any:
        s = self.hass.states.get(self.ids.get(key, key))
        return s.attributes.get(name) if s else None

    # Inputs
    async def air(self, t: float, rh: float = 100, p: float = 972) -> None:
        """Seed the station's temperature, humidity and pressure."""
        await seed(self.hass, {_T_ID: (str(t), _A_T), _RH_ID: (str(rh), _A_RH), _P_ID: (str(p), _A_P)})

    async def rate(self, value: float | str) -> None:
        """Seed the gauge's rain rate (mm/h)."""
        await seed(self.hass, {_RATE_ID: (str(value), _A_RATE)})

    async def tip(self, mm: float = 0.3) -> None:
        """One gauge tip as the console pushes it: event_rain and daily_rain rise, the rate shows."""
        new = {}
        for eid in (_EVENT_ID, _DAILY_ID):
            new[eid] = (f"{float(self.state(eid)) + mm:.1f}", _A_RAIN)
        new[_RATE_ID] = (str(_TIP_RATE), _A_RATE)
        await seed(self.hass, new)

    async def lock(self, origin: str, timer: str | int, *,
                   rechts: tuple[str, str | int] | None = None) -> None:
        """Seed both drives' lock originator and timer (rechts separately if given)."""
        origin_r, timer_r = rechts if rechts else (origin, timer)
        await seed(self.hass, {_ORIGIN[0]: origin, _ORIGIN[1]: origin_r,
                               _TIMER[0]: str(timer), _TIMER[1]: str(timer_r)})

    async def no_lock(self) -> None:
        """No lock, as production shows it (originators `unknown`, timers 0)."""
        await self.lock("unknown", 0)

    async def tilt(self, value: int, covers: tuple[str, ...] = _COVERS) -> None:
        """A cover tilt report (current_tilt_position)."""
        await seed(self.hass, {c: ("open", {**_A_COVER, "current_tilt_position": value})
                               for c in covers})

    async def number(self, eid: str, value: float) -> None:
        """Set an input_number through its real action."""
        await self.hass.services.async_call(
            "input_number", "set_value", {"entity_id": eid, "value": value}, blocking=True)
        await self.hass.async_block_till_done()

    async def advance(self, minutes: float) -> None:
        await self.clock.advance(timedelta(minutes=minutes))


@pytest.fixture
async def weather_ha(ha: HomeAssistant) -> HomeAssistant:
    """The repo HA with the shared baseline, still on the real clock; every automation off.

    The lock inputs are set to production's "no lock" (originators `unknown`), the covers to a
    tilt of 50 with their live attributes, HA's last set angle to 40° (not 0: the closed-roof
    rule needs HA not to have closed the roof itself), the gauge silent.
    """
    await apply_baseline(ha)
    await ha.services.async_call("automation", "turn_off", {"entity_id": "all"}, blocking=True)
    await seed(ha, {_ORIGIN[0]: "unknown", _ORIGIN[1]: "unknown", _TIMER[0]: "0", _TIMER[1]: "0",
                    **{c: ("open", {**_A_COVER, "current_tilt_position": 50}) for c in _COVERS},
                    _RATE_ID: ("0.0", _A_RATE)})
    await ha.services.async_call(
        "input_number", "set_value", {"entity_id": _LAST_SET, "value": 40}, blocking=True)
    await ha.async_block_till_done()
    return ha


@pytest.fixture
async def wx(weather_ha: HomeAssistant, freezer: FrozenDateTimeFactory) -> _Wx:
    """`weather_ha` on the frozen clock (`freezer` after it), every boot-time timer fired."""
    clock = Clock(weather_ha, freezer)
    await clock.advance(0)
    return _Wx(weather_ha, clock)


def _miss(where: str, what: str, got: Any, want: Any) -> str:
    return f"{where}: {what} = {got!r}, want {want!r}"


# ── Wet bulb ──────────────────────────────────────────────────────────────────
_GRID_T = (-10.0, -7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5, 10.0)
_GRID_RH = (50, 60, 70, 80, 90, 95, 100)
_GRID_P = (950.0, 975.0, 1000.0)


async def test_wet_bulb_matches_the_psychrometric_reference(wx: _Wx) -> None:
    """Tw over T −10…+10, RH 50–100, p 950–1000: ≤ 0.05 K from the Python port, ≤ 0.8 K from
    Stull, = T at RH 100, strictly falling as RH falls; plus the literal anchors."""
    failures: list[str] = []
    for p in _GRID_P:
        for t in _GRID_T:
            previous = None
            for rh in sorted(_GRID_RH, reverse=True):
                await wx.air(t, rh, p)
                where = f"T {t} RH {rh} p {p}"
                got = wx.state("tw")
                try:
                    tw = float(got)
                except (TypeError, ValueError):
                    failures.append(_miss(where, "Tw", got, "a number"))
                    continue
                if abs(tw - _tw_ref(t, rh, p)) > 0.05:
                    failures.append(_miss(where, "Tw", tw, round(_tw_ref(t, rh, p), 3)))
                if abs(tw - _stull(t, rh)) > 0.8:
                    failures.append(_miss(where, "Tw vs Stull", tw, round(_stull(t, rh), 2)))
                if rh == 100 and tw != t:
                    failures.append(_miss(where, "Tw at RH 100", tw, t))
                if previous is not None and not tw < previous:
                    failures.append(f"{where}: Tw {tw} not below {previous} at higher RH")
                previous = tw
    for (t, rh, p), want in [((4.0, 97, 972), 3.80), ((0.5, 95, 975), 0.21),
                             ((-5.0, 60, 960), -6.80), ((10.0, 50, 1000), 5.56)]:
        await wx.air(t, rh, p)
        if abs(float(wx.state("tw")) - want) > 0.01:
            failures.append(_miss(f"anchor {t}/{rh}/{p}", "Tw", wx.state("tw"), want))
    assert not failures, "\n".join(failures)


async def test_unavailable_inputs_make_the_outputs_unavailable(wx: _Wx) -> None:
    """T, RH or p unavailable → Tw, type and code unavailable; rain rate unavailable → type and
    code unavailable (Tw unaffected); each comes back when the input does."""
    await wx.air(3.0)
    await wx.rate(0.0)
    failures: list[str] = []
    for eid, attrs in ((_T_ID, _A_T), (_RH_ID, _A_RH), (_P_ID, _A_P), (_RATE_ID, _A_RATE)):
        good = wx.hass.states.get(eid).state
        await seed(wx.hass, {eid: ("unavailable", attrs)})
        want_tw = "3.0" if eid == _RATE_ID else "unavailable"
        for key, want in (("tw", want_tw), ("type", "unavailable"), ("code", "unavailable")):
            if wx.state(key) != want:
                failures.append(_miss(f"{eid} unavailable", key, wx.state(key), want))
        await seed(wx.hass, {eid: (good, attrs)})
        for key, want in (("tw", "3.0"), ("type", "none"), ("code", "0")):
            if wx.state(key) != want:
                failures.append(_miss(f"{eid} back", key, wx.state(key), want))
    assert not failures, "\n".join(failures)


# ── Rain plate ────────────────────────────────────────────────────────────────
@dataclass
class PlateCase:
    """Lock inputs (links originator/timer, rechts if different) → plate, plate code, lock."""

    name: str
    origin: str
    timer: str
    plate: str
    code: str
    lock: str
    rechts: tuple[str, str] | None = None


PLATES = [
    PlateCase("rain_held_is_wet", "rain", "7680", "wet", "1", "rain"),
    PlateCase("rain_countdown_is_dry", "rain", "900", "dry", "0", "rain"),
    PlateCase("rain_late_countdown_is_dry", "rain", "120", "dry", "0", "rain"),
    PlateCase("device_held_is_ambiguous", "unknown", "7680", "ambiguous", "2", "device"),
    PlateCase("device_countdown_is_dry", "unknown", "900", "dry", "0", "device"),
    PlateCase("user_lock_is_unknown", "user", "7680", "unknown", "unknown", "user"),
    # One timer `unknown` counts as 0: the other one decides.
    PlateCase("one_timer_unknown_other_held_is_wet", "rain", "unknown", "wet", "1", "rain",
              rechts=("rain", "7680")),
    PlateCase("one_timer_unknown_other_zero_is_dry", "rain", "unknown", "dry", "0", "rain",
              rechts=("rain", "0")),
    PlateCase("timer_unavailable_is_unavailable", "rain", "unavailable", "unavailable",
              "unavailable", "unavailable", rechts=("rain", "7680")),
    PlateCase("originator_unavailable_is_unavailable", "unavailable", "7680", "unavailable",
              "unavailable", "unavailable", rechts=("rain", "7680")),
]


async def test_rain_plate_states(wx: _Wx) -> None:
    """Each lock input set → plate state and code; an unknown/unavailable plate makes the type
    `degraded` (plate `unknown`), a known one does not. Reset to "no lock" (checked) per case."""
    await wx.air(3.0)
    failures: list[str] = []
    for case in PLATES:
        await wx.no_lock()
        if wx.state("plate") != "dry" or wx.state("lock") != "none":
            failures.append(_miss(f"{case.name} (reset)", "plate/lock",
                                  (wx.state("plate"), wx.state("lock")), ("dry", "none")))
        await wx.lock(case.origin, case.timer, rechts=case.rechts)
        degraded = case.plate in ("unknown", "unavailable")
        got = {"lock": wx.state("lock"), "plate": wx.state("plate"),
               "plate_code": wx.state("plate_code"),
               "type plate": wx.attr("type", "plate"), "degraded": wx.attr("type", "degraded")}
        want = {"lock": case.lock, "plate": case.plate, "plate_code": case.code,
                "type plate": "unknown" if degraded else case.plate, "degraded": degraded}
        failures += [_miss(case.name, k, got[k], want[k]) for k in want if got[k] != want[k]]
    assert not failures, "\n".join(failures)


# ── Evidence table ────────────────────────────────────────────────────────────
@dataclass
class Row:
    """One evidence-table situation → precipitation type.

    plate: wet / dry / ambiguous / unknown; `grace`: the plate has been not wet for ≥ grace.
    tw: the wet bulb (set as T at RH 100). rate: the gauge's rain rate.
    """

    name: str
    plate: str
    rate: float
    tw: float
    type: str
    grace: bool = False
    reason: str | None = None


ROWS = [
    # Plate wet: the phase by Tw, gauge or not; the class boundaries.
    Row("wet_silent_rain", "wet", 0, 3.0, "rain"),
    Row("wet_counting_rain", "wet", _TIP_RATE, 3.0, "rain"),
    Row("wet_silent_band_mixed", "wet", 0, 1.0, "mixed"),
    Row("wet_counting_band_mixed", "wet", _TIP_RATE, 1.0, "mixed"),
    Row("wet_silent_snow", "wet", 0, -2.0, "snow"),
    Row("wet_counting_snow", "wet", _TIP_RATE, -2.0, "snow"),
    Row("boundary_tw_at_snow_below_is_snow", "wet", 0, 0.5, "snow"),
    Row("boundary_tw_just_above_snow_below_is_mixed", "wet", 0, 0.6, "mixed"),
    Row("boundary_tw_just_below_rain_above_is_mixed", "wet", 0, 1.3, "mixed"),
    Row("boundary_tw_at_rain_above_is_rain", "wet", 0, 1.4, "rain"),
    # Plate dry.
    Row("dry_silent_none", "dry", 0, -2.0, "none", reason="plate dry, gauge silent"),
    Row("dry_counting_inside_grace_counts_as_rain", "dry", _TIP_RATE, 3.0, "rain",
        reason="gauge counting, plate dry for less than the grace"),
    Row("dry_counting_inside_grace_snow_phase", "dry", _TIP_RATE, -2.0, "snow"),
    Row("dry_for_grace_tips_is_melt_out", "dry", _TIP_RATE, 3.0, "none", grace=True,
        reason="melt-out: gauge counting, plate not wet for the grace"),
    # Plate ambiguous (device lock held).
    Row("ambiguous_silent_none", "ambiguous", 0, -2.0, "none",
        reason="plate ambiguous (device lock held)"),
    Row("ambiguous_counting_inside_grace_none", "ambiguous", _TIP_RATE, -2.0, "none",
        reason="plate ambiguous (device lock held)"),
    Row("ambiguous_for_grace_tips_is_melt_out", "ambiguous", _TIP_RATE, 3.0, "none", grace=True,
        reason="melt-out: gauge counting, plate not wet for the grace"),
    # Plate unknown (user lock): gauge + Tw only, degraded.
    Row("unknown_counting_rain", "unknown", _TIP_RATE, 3.0, "rain"),
    Row("unknown_counting_band_mixed", "unknown", _TIP_RATE, 1.0, "mixed"),
    Row("unknown_counting_snow", "unknown", _TIP_RATE, -2.0, "snow"),
    Row("unknown_silent_none", "unknown", 0, -2.0, "none", reason="plate unknown, gauge silent"),
    Row("unknown_for_grace_counting_is_not_melt_out", "unknown", _TIP_RATE, 3.0, "rain",
        grace=True, reason="plate unknown, gauge counting"),
]


def _phase(tw: float) -> str:
    """The phase by Tw at the recommended thresholds (0.5 / 1.4), for the `phase` attribute."""
    return "snow" if tw <= 0.5 else "rain" if tw >= 1.4 else "mixed"


async def _set_plate(wx: _Wx, plate: str, grace: bool) -> None:
    """Bring the plate into `plate`: from a wet plate (clears not_wet_since) via "no lock", so
    the not-wet time starts now; `grace` then lets 31 min pass (gauge silent meanwhile)."""
    await wx.rate(0.0)
    await wx.no_lock()
    await wx.lock("rain", 7680)
    if plate == "wet":
        return
    await wx.no_lock()
    if plate == "ambiguous":
        await wx.lock("unknown", 7680)
    elif plate == "unknown":
        await wx.lock("user", 7680)
    if grace:
        await wx.advance(31)


async def test_evidence_table(wx: _Wx) -> None:
    """Every row of the evidence table (D-S6) and the class boundaries: type, code mirror,
    phase, plate, degraded and reason attributes."""
    failures: list[str] = []
    for row in ROWS:
        await _set_plate(wx, row.plate, row.grace)
        if wx.state("plate") != row.plate:
            failures.append(_miss(f"{row.name} (setup)", "plate", wx.state("plate"), row.plate))
            continue
        await wx.air(row.tw)
        await wx.rate(row.rate)
        got = {"type": wx.state("type"), "code": wx.state("code"),
               "phase": wx.attr("type", "phase"), "plate": wx.attr("type", "plate"),
               "degraded": wx.attr("type", "degraded"), "wet_bulb": wx.attr("type", "wet_bulb")}
        want = {"type": row.type, "code": _CODE[row.type], "phase": _phase(row.tw),
                "plate": row.plate, "degraded": row.plate == "unknown", "wet_bulb": row.tw}
        if row.reason is not None:
            got["reason"], want["reason"] = wx.attr("type", "reason"), row.reason
        failures += [_miss(row.name, k, got[k], want[k]) for k in want if got[k] != want[k]]
    assert not failures, "\n".join(failures)


# ── Closed-roof rule ──────────────────────────────────────────────────────────
async def test_plate_lock_with_rain_originator_sets_snow_after_lock(wx: _Wx) -> None:
    """A rain lock at Tw 0 that closed the roof: held (snow minutes counted, a gateway dropout
    keeps it held), ended at the countdown, `plate` at the first tilt-0 report → snow after
    lock on with the lock's attributes; plate code 3 for 1 h; snow after lock off after the
    hold."""
    await wx.air(0.0)
    await wx.lock("rain", 7680)
    failures: list[str] = []
    start = wx.attr("tracker", "lock_start")
    if wx.state("tracker") != "held" or start is None:
        failures.append(_miss("lock", "tracker/lock_start", (wx.state("tracker"), start),
                              ("held", "a time")))
    # Snow minutes: one per minute tick while held with Tw ≤ rain_above.
    await wx.clock.align()
    base = wx.attr("tracker", "snow_minutes")
    for _ in range(3):
        await wx.advance(1)
    if wx.attr("tracker", "snow_minutes") != base + 3:
        failures.append(_miss("3 min held", "snow_minutes",
                              wx.attr("tracker", "snow_minutes"), base + 3))
    # Gateway dropout inside the lock: plate unavailable, the lock stays held.
    await seed(wx.hass, {_TIMER[0]: "unavailable"})
    if wx.state("tracker") != "held":
        failures.append(_miss("dropout", "tracker", wx.state("tracker"), "held"))
    await seed(wx.hass, {_TIMER[0]: "7680"})
    # Lock ends (countdown): the stale tilt 50 says nothing yet → ended.
    await wx.lock("rain", 900)
    end = wx.attr("tracker", "lock_end")
    for what, got, want in (("tracker", wx.state("tracker"), "ended"),
                            ("lock_start kept", wx.attr("tracker", "lock_start"), start),
                            ("last_set_angle", wx.attr("tracker", "last_set_angle"), 40.0),
                            ("plate_code", wx.state("plate_code"), "0"),
                            ("after_lock", wx.state("after_lock") == "on", False)):
        if got != want:
            failures.append(_miss("lock end", what, got, want))
    # The first trustworthy report after the lock: one cover at tilt 0.
    await wx.tilt(0, covers=_COVERS[:1])
    for what, got, want in (("tracker", wx.state("tracker"), "plate"),
                            ("after_lock", wx.state("after_lock"), "on"),
                            ("lowest_wet_bulb", wx.attr("after_lock", "lowest_wet_bulb"), 0.0),
                            ("originators", wx.attr("after_lock", "originators"), ["rain"]),
                            ("lock_end", wx.attr("after_lock", "lock_end"), end),
                            ("snow_minutes", wx.attr("after_lock", "snow_minutes"),
                             wx.attr("tracker", "snow_minutes")),
                            ("plate_code", wx.state("plate_code"), "3")):
        if got != want:
            failures.append(_miss("tilt 0", what, got, want))
    # Plate code 3 for 1 h after the lock end, then 0.
    await wx.advance(58)
    if wx.state("plate_code") != "3":
        failures.append(_miss("58 min after", "plate_code", wx.state("plate_code"), "3"))
    await wx.advance(3)
    if wx.state("plate_code") != "0":
        failures.append(_miss("61 min after", "plate_code", wx.state("plate_code"), "0"))
    # Snow after lock holds for melt_out_hold (2 h) from its trigger.
    await wx.advance(56)
    if wx.state("after_lock") != "on":
        failures.append(_miss("117 min after", "after_lock", wx.state("after_lock"), "on"))
    await wx.advance(4)
    if wx.state("after_lock") != "off":
        failures.append(_miss("121 min after", "after_lock", wx.state("after_lock"), "off"))
    assert not failures, "\n".join(failures)


async def test_plate_lock_with_unknown_originator_throughout(wx: _Wx) -> None:
    """A device lock (originator `unknown` all along) that closed the roof is a plate lock too;
    the lowest Tw sampled during the lock (1.2, between 3.0 readings) decides snow after lock."""
    await wx.air(3.0)
    await wx.lock("unknown", 7680)
    failures: list[str] = []
    if (wx.state("lock"), wx.state("plate"), wx.state("tracker")) != ("device", "ambiguous", "held"):
        failures.append(_miss("lock", "lock/plate/tracker",
                              (wx.state("lock"), wx.state("plate"), wx.state("tracker")),
                              ("device", "ambiguous", "held")))
    # The tracker samples Tw on its triggers (minute tick, plate, tilt, command), not on Tw
    # changes: hold the dip across one tick.
    await wx.air(1.2)
    await wx.advance(1)
    await wx.air(3.0)
    await wx.advance(1)
    await wx.lock("unknown", 900)
    await wx.tilt(0)
    for what, got, want in (("tracker", wx.state("tracker"), "plate"),
                            ("lowest_wet_bulb", wx.attr("tracker", "lowest_wet_bulb"), 1.2),
                            ("after_lock", wx.state("after_lock"), "on"),
                            ("originators", wx.attr("after_lock", "originators"), ["unknown"])):
        if got != want:
            failures.append(_miss("tilt 0", what, got, want))
    assert not failures, "\n".join(failures)


async def test_plate_lock_above_rain_above_is_no_snow(wx: _Wx) -> None:
    """A plate lock whose lowest Tw stayed above rain_above (1.5 > 1.4): verdict `plate`, snow
    after lock not on."""
    await wx.air(1.5)
    await wx.lock("rain", 7680)
    await wx.lock("rain", 900)
    await wx.tilt(0)
    got = (wx.state("tracker"), wx.attr("tracker", "lowest_wet_bulb"), wx.state("after_lock"))
    assert got[:2] == ("plate", 1.5) and got[2] != "on", got


async def test_frost_lock_verdicts(wx: _Wx) -> None:
    """Locks that did not close the roof, one after another on one HA: tilt 74 → still `ended`
    at 29 min, `not_plate` at 31; no report (pre-lock tilt) → `not_plate` after 30 min; HA's own
    move after the lock → `not_plate` at once; HA's last set 0° → `no_evidence` (a later tilt 0
    changes nothing). Snow after lock never turns on (Tw 0 throughout)."""
    await wx.air(0.0)
    failures: list[str] = []

    async def lock_and_end() -> None:
        await wx.lock("unknown", 7680)
        await wx.lock("unknown", 900)

    # Tilt 74 (the drive's frost position): no verdict until the window closes.
    await lock_and_end()
    await wx.tilt(74)
    await wx.advance(29)
    if wx.state("tracker") != "ended":
        failures.append(_miss("tilt 74, 29 min", "tracker", wx.state("tracker"), "ended"))
    await wx.advance(2)
    if wx.state("tracker") != "not_plate":
        failures.append(_miss("tilt 74, 31 min", "tracker", wx.state("tracker"), "not_plate"))
    # The pre-lock tilt (no change reported).
    await wx.tilt(50)
    await wx.no_lock()
    await lock_and_end()
    if wx.state("tracker") != "ended":
        failures.append(_miss("pre-lock tilt", "tracker", wx.state("tracker"), "ended"))
    await wx.advance(31)
    if wx.state("tracker") != "not_plate":
        failures.append(_miss("pre-lock tilt, 31 min", "tracker", wx.state("tracker"), "not_plate"))
    # HA moves the slats after the lock: later tilts are HA's.
    await wx.no_lock()
    await lock_and_end()
    await wx.number(_LAST_SET, 60)
    if wx.state("tracker") != "not_plate":
        failures.append(_miss("HA command", "tracker", wx.state("tracker"), "not_plate"))
    # HA had set 0° itself: a closed roof proves nothing.
    await wx.number(_LAST_SET, 0)
    await wx.no_lock()
    await lock_and_end()
    if wx.state("tracker") != "no_evidence":
        failures.append(_miss("last set 0", "tracker", wx.state("tracker"), "no_evidence"))
    await wx.tilt(0)
    if wx.state("tracker") != "no_evidence":
        failures.append(_miss("last set 0, tilt 0", "tracker", wx.state("tracker"), "no_evidence"))
    if wx.state("after_lock") == "on":
        failures.append(_miss("all", "after_lock", "on", "not on"))
    assert not failures, "\n".join(failures)


# ── Melt-out ──────────────────────────────────────────────────────────────────
async def _rain_lock_then_dry(wx: _Wx, minutes: float) -> None:
    """A rain lock that ended `minutes` ago (plate dry since then), gauge silent, Tw 3."""
    await wx.air(3.0)
    await wx.rate(0.0)
    await wx.lock("rain", 7680)
    await wx.no_lock()
    await wx.advance(minutes)


async def test_melt_out_on_after_grace_and_off_after_hold(wx: _Wx) -> None:
    """Plate dry for 31 min, one tip (event_rain and daily_rain in one push): melt-out on, one
    tip counted, type `none`; still on at 1 h 59 min, off at 2 h 01 min."""
    await _rain_lock_then_dry(wx, 31)
    lock_end = wx.attr("tracker", "lock_end")
    await wx.tip()
    failures: list[str] = []
    for what, got, want in (("melt", wx.state("melt"), "on"),
                            ("tips", wx.attr("melt", "tips"), 1),
                            ("last_lock_end", wx.attr("melt", "last_lock_end"), lock_end),
                            ("type", wx.state("type"), "none"),
                            ("code", wx.state("code"), "0")):
        if got != want:
            failures.append(_miss("tip", what, got, want))
    await wx.rate(0.0)
    await wx.advance(119)
    if wx.state("melt") != "on":
        failures.append(_miss("1 h 59 min", "melt", wx.state("melt"), "on"))
    await wx.advance(2)
    if wx.state("melt") != "off":
        failures.append(_miss("2 h 01 min", "melt", wx.state("melt"), "off"))
    assert not failures, "\n".join(failures)


async def test_melt_out_hold_restarts_on_a_second_tip(wx: _Wx) -> None:
    """A counter rise 30 s after a tip is the same tip (60 s dedupe, not counted); a second
    dry-plate tip 1 h after the first restarts the 2 h hold and is counted."""
    await _rain_lock_then_dry(wx, 31)
    await wx.tip()
    await wx.rate(0.0)
    failures: list[str] = []
    await wx.advance(0.5)
    await seed(wx.hass, {_DAILY_ID: (f"{float(wx.state(_DAILY_ID)) + 0.3:.1f}", _A_RAIN)})
    if wx.attr("melt", "tips") != 1:
        failures.append(_miss("rise 30 s later", "tips", wx.attr("melt", "tips"), 1))
    await wx.advance(59.5)
    await wx.tip()
    await wx.rate(0.0)
    if wx.attr("melt", "tips") != 2:
        failures.append(_miss("second tip", "tips", wx.attr("melt", "tips"), 2))
    await wx.advance(90)  # 2 h 30 min after the first tip
    if wx.state("melt") != "on":
        failures.append(_miss("2 h 30 min after the first", "melt", wx.state("melt"), "on"))
    await wx.advance(31)  # 2 h 01 min after the second
    if wx.state("melt") != "off":
        failures.append(_miss("2 h 01 min after the second", "melt", wx.state("melt"), "off"))
    assert not failures, "\n".join(failures)


async def test_melt_out_under_a_held_device_lock(wx: _Wx) -> None:
    """Plate dry, then a device lock held: not wet for 31 min → a tip is melt-out, type none."""
    await _rain_lock_then_dry(wx, 0)
    await wx.lock("unknown", 7680)
    await wx.advance(31)
    await wx.tip()
    got = (wx.state("plate"), wx.state("melt"), wx.state("type"))
    assert got == ("ambiguous", "on", "none"), got


async def test_melt_out_after_a_rain_lock_turns_device(wx: _Wx) -> None:
    """The 11-27 case: a held rain lock turns into a held device lock; the not-wet time starts
    at that change (not before, not cleared by it), and a tip 31 min later is melt-out.

    The real lock sensor keeps `rain` when the originator drops to `unknown` while a timer
    runs (checked first); `device` is then pinned (see the module docstring)."""
    await wx.air(3.0)
    await wx.lock("rain", 7680)
    failures: list[str] = []
    if wx.attr("tracker", "not_wet_since") is not None:
        failures.append(_miss("wet", "not_wet_since", wx.attr("tracker", "not_wet_since"), None))
    await wx.lock("unknown", 7680)
    if wx.state("lock") != "rain":
        failures.append(_miss("originator unknown", "lock", wx.state("lock"), "rain"))
    await seed(wx.hass, {wx.ids["lock"]: "device"})
    switched = dt_util.utcnow()
    since = wx.attr("tracker", "not_wet_since")
    if wx.state("plate") != "ambiguous" or since is None or dt_util.parse_datetime(since) != switched:
        failures.append(_miss("device", "plate/not_wet_since", (wx.state("plate"), since),
                              ("ambiguous", switched.isoformat())))
    await wx.advance(29)
    await wx.tip()
    if wx.state("melt") == "on":
        failures.append(_miss("29 min", "melt", "on", "not on"))
    await wx.rate(0.0)
    await wx.advance(2)
    await wx.tip()
    if (wx.state("lock"), wx.state("melt"), wx.state("type")) != ("device", "on", "none"):
        failures.append(_miss("31 min", "lock/melt/type",
                              (wx.state("lock"), wx.state("melt"), wx.state("type")),
                              ("device", "on", "none")))
    assert not failures, "\n".join(failures)


async def test_tips_inside_the_grace_count_as_rain(wx: _Wx) -> None:
    """A tip in the countdown (5 min after the rain lock's end) and one 20 min after the lock
    lifted: melt-out stays off, the type is the phase (rain). With the gauge still counting,
    the minute tick turns the type to `none` once the grace has passed."""
    await wx.air(3.0)
    await wx.lock("rain", 7680)
    await wx.lock("rain", 900)
    await wx.advance(5)
    await wx.tip()
    failures: list[str] = []
    for what, got, want in (("plate", wx.state("plate"), "dry"), ("melt on", wx.state("melt") == "on", False),
                            ("type", wx.state("type"), "rain"), ("code", wx.state("code"), "2")):
        if got != want:
            failures.append(_miss("countdown tip", what, got, want))
    await wx.rate(0.0)
    await wx.no_lock()
    await wx.advance(15)  # 20 min after the end of the held lock
    await wx.tip()
    for what, got, want in (("melt on", wx.state("melt") == "on", False),
                            ("type", wx.state("type"), "rain")):
        if got != want:
            failures.append(_miss("tip 20 min after", what, got, want))
    await wx.advance(11)  # 31 min: grace passed, rate still 1.2
    if wx.state("type") != "none":
        failures.append(_miss("31 min, gauge counting", "type", wx.state("type"), "none"))
    assert not failures, "\n".join(failures)


async def test_counter_resets_and_unavailable_are_no_tips(wx: _Wx) -> None:
    """Plate dry for long: daily_rain's midnight reset (a fall) and a rise from `unavailable`
    are no tips; melt-out stays off."""
    await seed(wx.hass, {_DAILY_ID: ("1.5", _A_RAIN)})  # the day's rain, before the dry spell
    await _rain_lock_then_dry(wx, 60)
    await seed(wx.hass, {_DAILY_ID: ("0.0", _A_RAIN)})
    await seed(wx.hass, {_EVENT_ID: ("unavailable", _A_RAIN)})
    await seed(wx.hass, {_EVENT_ID: ("2.3", _A_RAIN)})
    assert wx.state("melt") != "on", wx.state("melt")


async def test_counter_rise_after_grace_is_a_tip(wx: _Wx) -> None:
    """Control for the reset test: a rise of daily_rain alone (dry for long) is a tip."""
    await _rain_lock_then_dry(wx, 60)
    await seed(wx.hass, {_DAILY_ID: ("0.3", _A_RAIN)})
    assert wx.state("melt") == "on", wx.state("melt")


async def test_plate_unknown_is_no_melt_out_decision(wx: _Wx) -> None:
    """A tip with the plate unknown (user lock) or unavailable (gateway dropout) after a long
    dry spell: no melt-out; the type follows the gauge and Tw, degraded."""
    await _rain_lock_then_dry(wx, 60)
    await wx.lock("user", 7680)
    await wx.tip()
    failures: list[str] = []
    for what, got, want in (("melt on", wx.state("melt") == "on", False),
                            ("type", wx.state("type"), "rain"),
                            ("degraded", wx.attr("type", "degraded"), True)):
        if got != want:
            failures.append(_miss("user lock", what, got, want))
    await wx.rate(0.0)
    await wx.no_lock()
    await wx.advance(60)
    await seed(wx.hass, {_TIMER[0]: "unavailable"})
    await wx.tip()
    if wx.state("melt") == "on":
        failures.append(_miss("plate unavailable", "melt", "on", "not on"))
    assert not failures, "\n".join(failures)


# ── Observation logger and code mirror ────────────────────────────────────────
_OBSERVED_CODES = {"nothing": "0", "drizzle": "1", "rain": "2", "sleet": "3", "snow": "4",
                   "not logged": "unknown"}


async def _select(hass: HomeAssistant, option: str) -> None:
    await hass.services.async_call(
        "input_select", "select_option", {"entity_id": _OBSERVED, "option": option}, blocking=True)
    await hass.async_block_till_done()


async def test_observed_code_mirrors_the_log(wx: _Wx) -> None:
    """Each logged option → its code on the type's scale; `not logged` → unknown."""
    failures: list[str] = []
    for option, want in _OBSERVED_CODES.items():
        await _select(wx.hass, option)
        if wx.state("observed_code") != want:
            failures.append(_miss(option, "observed_code", wx.state("observed_code"), want))
    assert not failures, "\n".join(failures)


async def test_logger_resets_after_three_hours(wx: _Wx) -> None:
    """The reset automation sets the log back to `not logged` 3 h after the last change (a
    change restarts it); with the `for:` timer lost (automation re-enabled after the change,
    as after a restart) the hourly check resets it within 3 h + 1 h."""
    reset = entity_id(wx.hass, "automation", "automation", "weather_observed_precipitation_reset")
    await wx.hass.services.async_call("automation", "turn_on", {"entity_id": reset}, blocking=True)
    failures: list[str] = []
    await _select(wx.hass, "snow")
    await wx.advance(60)
    await _select(wx.hass, "sleet")  # restarts the 3 h
    await wx.advance(179)
    if wx.hass.states.get(_OBSERVED).state != "sleet":
        failures.append(_miss("2 h 59 min", "log", wx.hass.states.get(_OBSERVED).state, "sleet"))
    await wx.advance(2)
    if wx.hass.states.get(_OBSERVED).state != "not logged":
        failures.append(_miss("3 h 01 min", "log", wx.hass.states.get(_OBSERVED).state, "not logged"))
    # Backstop: the change happens while the automation is off (no for: timer armed).
    await wx.hass.services.async_call("automation", "turn_off", {"entity_id": reset}, blocking=True)
    await _select(wx.hass, "rain")
    await wx.hass.services.async_call("automation", "turn_on", {"entity_id": reset}, blocking=True)
    await wx.hass.async_block_till_done()
    for _ in range(5):  # 2 h 30 min in 30-min steps: no hourly check may reset it yet
        await wx.advance(30)
    if wx.hass.states.get(_OBSERVED).state != "rain":
        failures.append(_miss("backstop 2 h 30 min", "log", wx.hass.states.get(_OBSERVED).state, "rain"))
    for _ in range(4):  # up to 4 h 30 min
        await wx.advance(30)
    if wx.hass.states.get(_OBSERVED).state != "not logged":
        failures.append(_miss("backstop 4 h 30 min", "log", wx.hass.states.get(_OBSERVED).state,
                              "not logged"))
    assert not failures, "\n".join(failures)
