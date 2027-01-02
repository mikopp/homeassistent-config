# Vaillant geoTHERM exclusiv VWS 83/2: tests, compressor runs, integral, hot water, power, counters

Covers run starts and stops, the integral, hot-water handover, Shelly power, start and energy counters; indexed by `evidence.md`. Numbers are never reused, rows never deleted
(`.claude/rules/devices.md`).

| # | Date | Method | What was seen | Grade |
|---|---|---|---|---|
| T8 | 2026-10-30 | owner forced `ebusctl read` of counters and tuning registers | all answer; lifetime `CompHoursHc` 13277 h, `CompStartsHc` 13385 | CONFIRMED |
| T9 | 2026-11 | owner `ebusctl read` (by 2026-11-12) | `CompStartsHwc` 9419; `HwcLaggingTime` 3 min | OBSERVED |
| T10 | 2026-11 | owner at the unit, outdoor below 3 °C, mode `off` (by 2026-11-15) | floor pump runs, compressor starts | OBSERVED |
| T26 | 2026-11-22 | HA history of `ehp/Integral`, VF2/T6, W, 2026-11-17…22; `CompIntegral` −180, `CompHysteresis` 7 K | 9 of 9 runs ended at integral ≈ 0 (−8 … +8), outdoor −8 … +8 °C; at W 26 the stop was 0.5–1.3 K below the stop line, cold runs 1.5–3 K below, at W 24 (11-20) on it; starts at −183 … −186, 1–3 min after crossing −180 | OBSERVED |
| T27 | 2026-11-22 | same data | integral keeps summing after a stop (+12 after 08:43), reached +88 (11-17, compressor off), holds during hot water (−113, −75, −86); hot water ran on into heating at −113 on 11-22, not on 11-17 or 11-20 | OBSERVED |
| T28 | 2026-11-22 | HA history, scan of stops 2026-11-12…22 plus 11-06 | 4 stops at flow = W + 7 with integral negative, all `TempDesired` 22: 11-06 ≈ −125 (W 26, T6 33.1–33.3); 11-14 20:23 −104 (W 27 → 26, T6 33.31); 11-18 23:07 −56 (W 24, T6 31.31); 11-19 22:10 ≈ −40 (W 24, T6 31.12, borderline) | OBSERVED |
| T29 | 2026-11-14 | HA history: `ehp/Comp`, hcmode, start counters | one compressor run 05:30–06:52 with hot water 05:50–06:30 inside it; one start, in `CompStartsHc` | OBSERVED |
| T30 | 2026-11-21 | HA statistics 2026-11-18…20: daily start counters vs Shelly runs > 500 W | 11-20: 7 runs = 5 heating + 2 hot-water starts; a hot-water run rolling into heating (17:00) = one start; daily heating 3/4/5, hot water 2/2/2 | OBSERVED |
| T31 | 2026-11-21 | Shelly power, hcmode, `ehp/Comp` on 2026-11-20 | hot-water end 05:50–06:16: ~~~3.1 kW straight to ~81 W idle~~ (5 min power mean; disproved by T52); 17:00 run: `water` → `heat` at 17:24:32, ~1.8 kW for ~2.5 min until `ehp/Comp` off ≈ 17:28 | OBSERVED |
| T32 | 2026-11-14 | HA statistics of `ehp/HcReturnTemp` around 7 hot-water runs (2026-11-04…14) | 7 of 7: 51–56 °C only while hot water ran, back to 24.7–26 °C within the bucket it ended, residual ≤ 28.25 °C; `ehp/Status` flow field alike | OBSERVED |
| T33 | 2026-11 | Shelly Pro 3EM on the unit's supply (2026-10…11) | idle circulation ~81–83 W, standby ~9 W, heating ~1.8 kW (never above ~2 kW; start peaks 2.0–2.6 kW as hourly maxima), hot water ~3.1–3.5 kW; hcmode stays `heat` at idle draw between runs | OBSERVED |
| T34 | 2026-10-17 | HA history of hcmode vs outdoor (2026-10-16/17) | 10-17 `off` 13:52–17:00 at outdoor ≥ 15 °C (OtShutdownLimit 15); 10-16 14:43–16:11 `off` at ≈ 13 °C unexplained | OBSERVED |
| T39 | 2026-11-20 | HA 5 min statistics (±1 min): `ehp/Comp` vs the Shelly clamp (> 500 W), one heating run, one hot-water end | 18:05 run: clamp on ≈ 18:09, `ehp/Comp` on ≈ 18:11; clamp off ≈ 18:50:50, `ehp/Comp` off ≈ 18:51:50; hot-water end ≈ 17:27 also +1 min | OBSERVED |
| T52 | 2026-11-22 | HA 5 min statistics, per-mode electricity meters, VF2, integral, return, 2026-11-15…22 | every evening hot-water end (8 of 8): `active_heating` 0.064–0.117 kWh (≈ 2–3.7 min at ~1.9 kW) after the charge, `water_heating` 0 from the next bucket; 11-22 17:30: VF2 24.9 → 36.8 °C, integral −104 → −73, return 25.4 °C | OBSERVED |
| T54 | 2026-11-26 | HA history of the Shelly "Heizung" power (2026-08…09 and 11-26) | ≈ 10 W no pump; ≈ 80 W heating-circuit pump only (passive heating); ≈ 150 W summer passive cooling (brine + heating pump); hot-water charges as spikes; recurring ~50 W plateaus of unknown cause | OBSERVED |
| T55 | 2026-12-03 | owner read the panel's Energieertragsdisplay total (top right, kWh) and `ehp/YieldTotal` at the same moment | equal | CONFIRMED |
| T72 | 2027-01-02 | owner observation of the brine pressure with the brine pump running and standing | pressure drops while the pump runs | OBSERVED |
