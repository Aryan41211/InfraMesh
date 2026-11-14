# Electricity-to-Water Pump Coupling

## Purpose

This document describes the electricity-to-water cascade coupling in
InfraMesh: how an electrical supply port drives the operating state of a
water pump, and how the coordinator evaluates that coupling at each macro
boundary.

The coupling models a single pathway: **power bus → pump → water network**.
It is deliberately conservative: partial electrical supply is never
converted into proportional hydraulic flow. A pump is either on (rated
capacity available) or off (insufficient capacity).

## Scope

* One coupled pump: WNTR Net3 pump 335 (River Source).
* One supplying port: IEEE 30-bus bus index 10 (name `11`, 135 kV)
  `power_available` port.
* Pump 10 (Lake source) is forced out of service for the experiment and all
  Net3 pump time controls are removed, isolating the electricity → pump 335
  → network pathway.

This is a research testbed fixture using IEEE 30-bus and WNTR Net3. It is
not a model of any real city's infrastructure.

## Coupling contract

The coupling is defined by `coupling.PumpPowerCoupling` and the typed
contracts in `coupling.contracts`:

| Contract | Role |
|---|---|
| `PumpRating` | Hydraulic design point and efficiency chain; derives rated electrical demand. |
| `PumpPowerDecision` | Typed decision recorded at one macro boundary (enabled, reason, available/rated power). |
| `CouplingPortPair` | Canonical supplier/consumer port pair. |
| `PumpResponseModel` | Rule mapping supplier availability to pump state (ON_OFF_CAPACITY). |

### Pump rating (pump 335)

The rating is derived from WNTR pump curve 2 (pump 335 design point):

| Parameter | Value | Source |
|---|---|---|
| Rated hydraulic power | 227.1 kW | WNTR curve 2, Q=0.8832627496 m³/s, H=26.2128 m |
| Design flow | 0.8832627496 m³/s | WNTR curve 2 |
| Design head | 26.2128 m | WNTR curve 2 |
| Pump efficiency | 0.75 | Assumption (Net3 `[ENERGY]` Global Efficiency = 75) |
| Motor efficiency | 0.92 | Assumption |
| Power factor | 0.95 | Assumption |
| Rated electrical demand | 329.13 kW | 227.1 / (0.75 × 0.92) |
| Rated reactive demand | ≈0.1082 Mvar | implied by PF=0.95 |

Efficiencies, motor efficiency and power factor are modelling assumptions
without direct measurement evidence; they are labelled `assumed` /
`derived` and recorded with provenance. No pump ratings are invented.

### ON/OFF capacity rule

The only implemented response model is `ON_OFF_CAPACITY`:

```
available_kw = rated_kw * supplier_availability
enabled = available_kw + tolerance_kw >= rated_kw
```

* `enabled = True` only when available electrical power meets or exceeds the
  rated demand (within a 1e-9 kW numerical tolerance).
* Below that threshold the pump is switched off.
* Partial power is **never** converted into proportional hydraulic flow — a
  bus voltage or availability fraction is not a pump speed command, and no
  variable-frequency drive or affinity-law calibration is documented.

The power adapter reports binary bus availability (1.0 if solved voltage is
non-NaN and within ±10%, else 0.0). A voltage sag is not interpreted as
partial supply, so the pump is either fully fed or switched off.

### Structural parameter inactivity under ON/OFF rule

Under the ON/OFF capacity rule with binary power availability, certain
efficiency parameters are **structurally inactive**: they change the rated
electrical demand value but do not change the ON/OFF decision:

* At availability = 1.0: `available_kw = rated_kw`, so `enabled = True`
  regardless of efficiency. Changing pump efficiency, motor efficiency, or
  power factor changes `rated_kw` but `available_kw` still equals
  `rated_kw`, so the pump remains on.
* At availability = 0.0: `available_kw = 0`, so `enabled = False`
  regardless of efficiency.

This means pump efficiency (0.75), motor efficiency (0.92), and power
factor (0.95) have zero measured sensitivity to water resilience under
this coupling model. This is a model-structure limitation, not evidence
that these parameters are physically irrelevant. A different coupling
rule (e.g., variable-frequency drive with affinity-law calibration) would
make them active.

## Coordinator integration

`simulation.SimulationCoordinator`:

* Registers couplings via `register_pump_coupling(coupling)`; duplicate
  coupling IDs are rejected.
* Orders adapters topologically by the coupling graph (supplier before
  consumer); cycles fail the run (ADR-006).
* Steps only adapters with `supports_stepping=True` (real solver builds);
  synthetic builds and mock adapters remain call-counted but are not
  advanced.
* At each macro boundary: steps the supplier, evaluates the coupling from
  the supplier's freshly refreshed port availability, passes the typed
  `PumpPowerDecision` to the consumer adapter as an operating condition,
  then steps the consumer.
* Records every decision in `coordinator.coupling_evaluations` and
  summarizes them in the run manifest
  (`coupling_evaluations` count, `coupling_definitions` provenance
  records).
* Samples domain service availability after each macro step in
  `coordinator.service_history` (labelled at `t + macro_step`).
* The terminal boundary (`t >= horizon`) counts the adapter call but does
  not step solvers or record service history.

## Water stepping

The water adapter steps from a deep-copied WNTR template per macro step
(`duration = macro_step`, `pattern_start = t`, `report_start = 0`), carrying
tank levels and pump `initial_status`. This reproduces one-shot behaviour
and enables post-repair recovery (a reuse-and-extend-duration scheme was
rejected because it fails to recover after dry-out).

The water demand model is PDD (`minimum_pressure=0`, `required_pressure=20 m`,
`pressure_exponent=0.5`). System service is the solver's delivered demand
divided by the demand required at the end of the step — a solver output,
not a synthetic pressure model.

## Experiment

The default experiment (`experiments.power_water`):

* 1 h macro step, 48 h horizon
* power outage at t = 6 h (line 12 removed, islanding bus 10)
* repair at t = 30 h (line 12 restored)
* pump 335 coupled to bus 10 power port

Measured results (48 h default, solver-backed):

| Mode | Water mean service | Water resilience | Notes |
|---|---|---|---|
| Isolated (pump always on) | 1.0 | 1.0 | Water unaffected by power outage |
| Coupled (power → pump 335) | 0.6656 | 0.6656 | Cascade via pump 335 |

Coupled water service curve: 1.0 until hour 10, 0.999 at hour 11,
0.983 / 0.982 / 0.983 at hours 12–14, 0.0 hours 15–30, recovery to 1.0
from hour 31. Mean service ≈ 0.666, matching the manually measured WNTR
baseline.

Power mean service is 0.9833 in both modes (bus 10 islanded 6–30 h of 48 h).

Cumulative water deficit increase (coupled − isolated):
57,788.7454 service-seconds. Water resilience loss: 0.3344.

## Provenance

* IEEE 30-bus: pandapower benchmark network (`pp.networks.case30()`), version 3.5.6.
* WNTR Net3: bundled `Net3.inp` at runtime (not copied into the repo), WNTR 1.5.0.
* Pump 335 curve: WNTR curve 2 (HEAD curve), read at runtime.
* Efficiency chain, motor efficiency and power factor: explicit assumptions,
  labelled `derived`/`assumed`, recorded on the `PumpRating`.

## Files

* `coupling/contracts.py` — `PumpRating`, `PumpPowerDecision`, `CouplingPortPair`, `PumpResponseModel`.
* `coupling/pump_power.py` — `PumpPowerCoupling.evaluate()` and provenance record.
* `simulation/coordinator.py` — coupling registration, ordered stepping, service history, manifest fields.
* `adapters/power/power_adapter.py` — bus power port, binary availability, line outage/repair.
* `adapters/water/water_adapter.py` — PDD one-step stepping, pump initial_status, service refresh.
* `experiments/power_water/` — config, fixtures, runner, CLI for the experiment.
* `tests/test_pump_coupling.py` — coupling unit tests.
* `tests/test_coordinator.py` — coupling and service history coordinator tests.
* `tests/test_power_water_integration.py` — solver-backed integration tests.
