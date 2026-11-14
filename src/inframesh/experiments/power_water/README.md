# Power→Water Cascade Experiment

Reproducible electricity-to-water cascade failure and recovery experiment
using the real InfraMesh coordinator, pandapower (IEEE 30-bus) and WNTR
(Net3).

## What it does

Runs the same scenario in two modes and compares them:

* **Isolated** — power and water step independently. Pump 335 stays on
  regardless of power availability, so water service is unaffected by the
  power outage.
* **Coupled** — the electricity→water pump coupling is registered. When bus
  10 is islanded (line 12 removed), the coupling switches pump 335 off and
  water service drops; when the line is restored, the pump is re-enabled and
  water recovers.

Service curves and resilience metrics are computed from solver-produced
availability. No synthetic service calculations are substituted for solver
results.

## Scenario (default)

| Parameter | Value |
|---|---|
| Macro step | 1 h |
| Horizon | 48 h |
| Power outage | t = 6 h (line 12 removed, bus 10 islanded) |
| Repair | t = 30 h (line 12 restored) |
| Coupled pump | Net3 pump 335 (River Source) |
| Supplying port | IEEE 30-bus bus index 10 (`11`, 135 kV) `power_available` |
| Pump rated load | 329.13 kW (≈0.1082 Mvar) |
| Pump 10 (Lake source) | Forced out of service |
| Net3 pump time controls | Removed (coordinator owns pump state) |

## Measured results (48 h default)

| Mode | Water mean service | Water resilience |
|---|---|---|
| Isolated | 1.0 | 1.0 |
| Coupled | 0.6656 | 0.6656 |

Coupled water service curve: 1.0 until hour 10, 0.999 at hour 11,
0.983 / 0.982 / 0.983 at hours 12–14, 0.0 hours 15–30, recovery to 1.0
from hour 31. Mean service ≈ 0.666.

Power mean service: 0.9833 in both modes.

Cumulative water deficit increase (coupled − isolated):
57,788.7454 service-seconds. Water resilience loss: 0.3344.

## Usage

```powershell
# Default 48 h experiment, writes artefacts to outputs/power_water/
python -m experiments.power_water.cli

# Custom horizon / outage / repair
python -m experiments.power_water.cli --horizon-hours 24 --outage-hour 6 --repair-hour 18

# Isolated mode only
python -m experiments.power_water.cli --no-coupled

python -m experiments.power_water.cli --help
```

Artefacts (gitignored, never committed):
* `outputs/power_water/experiment_report.json`
* `outputs/power_water/isolated_water_service_curve.json`
* `outputs/power_water/coupled_water_service_curve.json`

## Provenance

* IEEE 30-bus: pandapower benchmark (`pp.networks.case30()`), pandapower 3.5.6.
* WNTR Net3: bundled `Net3.inp` loaded at runtime (not copied into the repo),
  WNTR 1.5.0.
* Pump 335 curve: WNTR curve 2, read at runtime.
* Efficiency chain / motor efficiency / power factor: explicit assumptions,
  labelled `derived` / `assumed`, recorded on the `PumpRating`.

This is a research testbed fixture using benchmark networks; it is not a
model of any real city's infrastructure.

## Related

* `architecture/electricity_water_coupling.md` — coupling design and contract.
* `coupling/pump_power.py` — `PumpPowerCoupling` response model.
* `simulation/coordinator.py` — coupling registration, ordered stepping,
  service history, run manifest.
