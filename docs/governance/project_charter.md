# Project Charter

## Mission

Build a reproducible research platform to model how disruptions in one urban infrastructure sector affect service availability in other sectors, and compare transparent recovery policies under common scenarios.

## Problem framing

Electricity, water and transport services interact. Examples include electricity supplying water pumps and roads influencing repair-crew travel time. Studying networks independently may omit cross-sector dependencies. InfraMesh tests when and how modelling these links changes results; it does not assume a positive result.

## Intended users

- Student/research teams studying infrastructure resilience.
- Academic reviewers evaluating transparent modelling and repeatable experiments.
- Planners researching hypothetical scenarios.

The initial product is not certified for operational emergency decisions.

## MVP scope

- Small documented synthetic urban district.
- Open geographic context (roads/buildings/selected public facilities) with OSM attribution.
- One electrical benchmark network and one water benchmark/test network, separate from real city topology.
- Road graph for route/accessibility estimation, closures and assumed repair travel times.
- Canonical asset/service/dependency model with provenance and units.
- Deterministic disruption scenarios, repair actions and service metrics.
- Independent-sector vs dependency-aware comparisons.
- Reproducible run manifest; minimal analysis UI only after model gates pass.

## Explicitly out of scope for MVP

- Operational utility GIS or SCADA ingestion; actuator/control actions.
- Claiming synthetic/benchmark networks represent Pune or another real city.
- Transient electromagnetic power simulation; live-calibrated hydraulic modelling; calibrated microscopic traffic.
- Predictive ML without a defensible dataset/baseline.
- Photorealistic 3D, microservices, Kafka, Kubernetes, streaming telemetry or multi-tenant SaaS.

## Domain fidelity

| Domain | MVP representation | Candidate engine | Does not claim |
|---|---|---|---|
| Electricity | Benchmark; steady-state/quasi-static snapshots | pandapower | No EMT/protection relay study |
| Water | Benchmark/test network; extended-period hydraulics | EPANET/WNTR | No local live calibration or water-quality assurance |
| Transport | Road graph, closures, route/accessibility estimate | NetworkX initially | No city traffic prediction |
| Facilities | Synthetic service-demand nodes | InfraMesh model | No verified real dependencies |

## Outputs and success

1. Reproducible code and scenarios.
2. Dataset/provenance/license catalogue.
3. Isolated vs coupled experiment results.
4. Sensitivity/uncertainty analysis.
5. Paper only if the results support a defensible contribution.

Success requires validated adapter contracts, deterministic event order, explainable dependencies, clear separation of real geography from synthetic/benchmark systems, and no unresolved critical license/security blocker at release.

## Ethical boundary

Use generalized or synthetic network assets. Do not publish sensitive actionable maps of real critical infrastructure or instructions to disrupt, disable or exploit facilities.
