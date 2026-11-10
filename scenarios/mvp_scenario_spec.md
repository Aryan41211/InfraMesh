# MVP Scenario — Power-to-Water Service Disruption

**Status:** conceptual specification only. Values/assets must be selected or validated in P0/P1. This is not a real incident model.

## Purpose

Show an explainable cross-sector service cascade: an electrical supply disruption reduces power available to a pump; backup energy (if modelled) is depleted under a declared rule; water delivery/pressure to demand nodes decreases; a road closure may delay repair crew access. Compare independent-sector and dependency-aware runs.

## Model boundary

- Power: a selected SimBench benchmark case or documented small fixture.
- Water: selected EPANET 2.2/WNTR test model with individually verified network-file license.
- Road: bounded OSM extract for geographic context and/or explicit synthetic road graph. Utility topology remains benchmark/synthetic.
- Facilities: 3–5 synthetic critical facility demand nodes (e.g. hospital, fire station, shelter).
- Crew/depot: synthetic repair resources and depots.

## Illustrative event timeline

1. Initialise system at `t0`.
2. At `tA`, an exogenous power-supply disruption affects a pump supply point.
3. Backup supplies service for configured capacity/endurance, if present.
4. When backup is insufficient, pump availability changes according to a declared power-to-pump response curve.
5. Water solver computes pressure/flow consequences.
6. A separate road closure changes estimated crew route time; it does not simulate congestion.
7. Repair work starts/completes under declared crew and duration assumptions.
8. Solvers recompute; service recovers or remains deficient to scenario horizon.

Times, demands, capacities, backup endurance, response functions and repair durations must be named parameters with units and provenance—not undocumented “realistic” constants.

## Comparisons

- **Independent baseline:** power event solved in power domain; water model is intentionally not coupled. State this modelling assumption.
- **Coupled run:** same networks/events, dependency edge enabled.
- **Sensitivity:** dependency threshold/slope/delay, backup duration/capacity, repair duration, macro-step.
- **Recovery policies (later):** FIFO vs dependency-aware repair under identical resources.

## Outputs

Power: bus voltage, line loading, pump supply and solver status.

Water: node pressure, pipe flow, tank state, demand served/deficit.

Service layer: pump availability, facility service ratios, deficit duration, T90 and cumulative deficit.

Transport: estimated travel time/distance under closure assumptions, not traffic flow.

Explainability: each causal dependency, unit mapping, provenance and assumption.

## Acceptance criteria

- Baseline/coupled use identical exogenous inputs.
- Dependency mappings and unit conversions are documented.
- Solver non-convergence is never hidden.
- Every synthetic/assumed parameter has ID and provenance.
- Dependency graph is acyclic and validated.
- Fixed inputs/seed reproduce event order and outputs within declared numerical tolerances.
- Service reduction is distinguished from physical asset damage.
- UI clearly labels benchmark/synthetic utility networks.

## Safety and publication

Do not use real utility facility locations, capacities or operational weaknesses. Do not publish instructions to disrupt real facilities. Keep geometries synthetic/generalized and frame outputs as method evaluation.
