# Literature Review — InfraMesh Foundations

## Infrastructure interdependency framing

Rinaldi, Peerenboom and Kelly (2001) provide a foundational framework for identifying and analysing critical-infrastructure interdependencies. Use it to classify how services connect; do not reduce all relationships to generic graph edges. For InfraMesh, each edge must specify what service transfers and how degradation affects a consumer.

Ouyang (2014) reviews network, agent-based, system-dynamics, economic and other modelling/simulation approaches. Method selection depends on research question, data and system complexity. The paper also highlights data availability and validation challenges. Do not paraphrase it as mandating one universal co-simulation architecture.

## Cascading failure theory

Buldyrev et al. (2010) and Parshani et al. (2010) study cascades and coupling effects in interdependent abstract networks. These motivate controlled coupling experiments but are not direct physical validation of hydraulic or electrical models.

## Resilience framing

Bruneau et al. (2003) develop a quantitative community seismic-resilience framework and discuss robustness, rapidity, resourcefulness and redundancy. InfraMesh may operationalize resilience as service over time, but must define service function, baseline, horizon and recovery threshold. Report domain/critical-facility measures, uncertainty and distributional effects; do not rely on one opaque aggregate.

## Urban digital twin architecture

Lehtola et al. (2022) review city digital twin technologies from the perspective of city needs, appropriate backend/frontend choices and lifecycle updates. This supports a research-question-first design rather than technology-first architecture.

Jeddoub et al. (online 2024; issue 2025) review data integration through data-model, database and frontend levels and discuss OGC standards such as CityGML/CityJSON, SensorThings API and OGC API Features. This supports a coherent canonical schema and lineage strategy, not a requirement to implement every standard in MVP.

The Wenzhou underground infrastructure paper studies digital-twin enablement for underground infrastructure operations and maintenance. It is adjacent asset/lifecycle work; compare its actual methods before claiming a gap.

## Domain solver foundations

- pandapower supports electric power system modelling/analysis. MVP role is steady-state/quasi-static power flow and related analysis, not EMT or relay-protection simulation.
- SimBench offers benchmark power networks/profiles; its cases are German benchmark models, not Pune's observed grid.
- EPANET supports extended-period hydraulic and water-quality simulation in pressurized water distribution systems. WNTR offers Python tooling compatible with EPANET and resilience analysis. Model fidelity depends on input data and calibration.
- SUMO supports microscopic/mesoscopic traffic simulation; defer until traffic demand, network and validation data are credible.

## Existing systems and novelty caution

CityDigitalTwin (UIHI Lab) already describes a city-scale framework combining flood forecasting, transport and critical infrastructure. InfraMesh cannot claim novelty merely by displaying several networks on a map. Candidate contributions to investigate include:

- typed service-port/unit-aware dependencies across selected engineering solvers;
- reproducible comparison of isolated-domain and dependency-aware recovery under fixed repair constraints;
- sensitivity/uncertainty for thresholds and backup endurance;
- tested co-simulation adapter contract and benchmark protocol.

These are hypotheses, not established novelty.

## Research gap hypothesis

A possible gap is the lack of transparent, reproducible coupling and recovery-comparison protocols across domain solvers for the exact scenario classes InfraMesh targets. This requires systematic search and comparison, not assertion from a handful of papers.

## Design implications

1. Use typed service dependencies.
2. Keep physical solvers authoritative for their variables.
3. Use one explicit coordinator for time/events.
4. Distinguish benchmark/synthetic inputs from observed city data.
5. Compare with CityDigitalTwin and other close systems.
6. Pair service-over-time metrics with sector-specific metrics.
7. Treat data access and validation as first-class risks.
