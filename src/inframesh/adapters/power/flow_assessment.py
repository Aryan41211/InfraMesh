"""Power-flow validation and assessment results.

Provides a structured, numerically-grounded assessment of a solved
pandapower network:

* Voltage-limit compliance per bus against configurable bands (default
  +/-10% and +/-5% of nominal).
* Line thermal loading vs the line's actual current rating. Lines whose
  ``max_i_ka`` is the pandapower placeholder ``99999.0`` kA are counted
  separately and never flagged as thermal overloads, because a placeholder
  rating cannot support a meaningful thermal-limit assessment.
* Transformer loading vs rating.
* PV generator set-point adherence (each PV bus must hold its ``vm_pu``
  set-point).
* Power balance (generation vs load plus losses).
* De-energized buses. A missing bus voltage with at least one finite voltage
  is a topology state (for example, a bus islanded by a line outage), not a
  malformed solve. Such buses are recorded for zero-availability scoring and
  never contribute a numeric voltage to resilience metrics. Infinity,
  non-numeric values or an all-missing voltage table reject the result.

All voltages are in per-unit (pu) relative to each bus nominal voltage;
line currents are in kA; transformer loading is in percent of rating.
The assessment is deliberately conservative: a placeholder rating is
treated as "unknown", not as "infinitely capable".
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Any, Optional


# Pandapower uses 99999.0 kA as a placeholder current rating on lines that
# have no meaningful thermal limit defined. Any rating at or above this
# value is treated as unknown/unusable for thermal-limit assessment.
PLACEHOLDER_MAX_I_KA = 99999.0


def _finite(value: Any) -> Optional[float]:
    """Convert a solver value to a finite float, or None if unusable."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _is_missing(value: Any) -> bool:
    """Return True for a missing voltage (``None`` or NaN)."""
    if value is None:
        return True
    try:
        return math.isnan(float(value))
    except (TypeError, ValueError):
        return False


def _finite_sum(values: Any) -> Optional[float]:
    """Sum a series, rejecting the whole result if any term is non-finite."""
    total = 0.0
    for value in values:
        number = _finite(value)
        if number is None:
            return None
        total += number
    return total


@dataclass(frozen=True)
class VoltageBand:
    """A voltage compliance band expressed as a fraction of nominal."""

    name: str
    lower: float  # e.g. 0.90 for the lower bound of a +/-10% band
    upper: float  # e.g. 1.10 for the upper bound of a +/-10% band


DEFAULT_VOLTAGE_BANDS: tuple[VoltageBand, ...] = (
    VoltageBand(name="10pct", lower=0.90, upper=1.10),
    VoltageBand(name="5pct", lower=0.95, upper=1.05),
)


@dataclass
class PowerFlowAssessment:
    """Structured assessment of a solved pandapower power flow.

    Attributes:
        converged: whether the power flow solver converged.
        iterations: number of solver iterations, if reported.
        error_message: solver error message, if the run failed.
        max_voltage_pu / min_voltage_pu: extreme bus voltages in pu.
        max_voltage_bus / min_voltage_bus: bus index at each extreme.
        voltage_violations_10pct / voltage_violations_5pct: bus indices
            outside the +/-10% / +/-5% bands.
        max_line_current_ka / max_line_current_line: largest line current
            and the line carrying it.
        line_thermal_overloads: line names whose current exceeds a
            meaningful (non-placeholder) rating.
        placeholder_rated_lines: number of lines carrying the 99999.0 kA
            placeholder rating (ratings treated as unknown).
        total_lines: total number of lines assessed.
        max_transformer_loading_pct / max_transformer_loading_name:
            largest transformer loading in percent and the transformer.
        transformer_overloads: transformer names above 100% loading.
        total_transformers: total number of transformers assessed.
        pv_setpoint_violations: PV bus indices not holding their set-point.
        generation_mw / load_mw / losses_mw: total generation, load and
            line losses in MW.
        balance_error_mw: generation - load - losses. Diagnostic only: it
            is never used to accept or reject a solver result or to claim
            physical validation.
        result_verified: True only when the solver reported convergence
            through a well-formed result object. Missing voltages for
            de-energized buses do not invalidate an otherwise finite solve.
            Service scoring must be gated on this flag, not on ``converged``
            or ``assessment_passed`` alone.
        invalid_result_reason: machine-readable reason a result was rejected.
        deenergized_buses: buses with a missing solved voltage while at least
            one other bus has a finite voltage. These buses score zero
            availability; their missing value is never used numerically.
        step_duration_seconds: wall-clock solver duration recorded for the
            step that produced this assessment.
    """

    converged: bool = False
    iterations: Optional[int] = None
    error_message: Optional[str] = None
    result_verified: bool = False
    invalid_result_reason: Optional[str] = None
    step_duration_seconds: Optional[float] = None
    deenergized_buses: list[int] = field(default_factory=list)

    max_voltage_pu: Optional[float] = None
    min_voltage_pu: Optional[float] = None
    max_voltage_bus: Optional[int] = None
    min_voltage_bus: Optional[int] = None
    voltage_violations_10pct: list[int] = field(default_factory=list)
    voltage_violations_5pct: list[int] = field(default_factory=list)

    max_line_current_ka: Optional[float] = None
    max_line_current_line: Optional[str] = None
    line_thermal_overloads: list[str] = field(default_factory=list)
    placeholder_rated_lines: int = 0
    total_lines: int = 0

    max_transformer_loading_pct: Optional[float] = None
    max_transformer_loading_name: Optional[str] = None
    transformer_overloads: list[str] = field(default_factory=list)
    total_transformers: int = 0

    pv_setpoint_violations: list[int] = field(default_factory=list)

    generation_mw: Optional[float] = None
    load_mw: Optional[float] = None
    losses_mw: Optional[float] = None
    balance_error_mw: Optional[float] = None

    # ------------------------------------------------------------------
    # Derived compliance flags
    # ------------------------------------------------------------------
    @property
    def voltage_limits_compliant_10pct(self) -> bool:
        """True if no bus is outside the +/-10% band."""
        return len(self.voltage_violations_10pct) == 0

    @property
    def voltage_limits_compliant_5pct(self) -> bool:
        """True if no bus is outside the +/-5% band."""
        return len(self.voltage_violations_5pct) == 0

    @property
    def line_ratings_meaningful(self) -> bool:
        """True if no line carries the placeholder current rating."""
        return self.placeholder_rated_lines == 0

    @property
    def assessment_passed(self) -> bool:
        """Solver-result compliance only, not physical validation.

        A pass means the converged solution has no 10% voltage violations,
        no thermal or transformer overloads against meaningful ratings,
        and all PV set-points held. It does not prove the network model is
        physically correct, and the MW balance diagnostic is deliberately
        excluded.
        """
        return (
            self.result_verified
            and self.converged
            and self.voltage_limits_compliant_10pct
            and not self.line_thermal_overloads
            and not self.transformer_overloads
            and not self.pv_setpoint_violations
        )


def assess_power_flow(
    net: object,
    voltage_bands: tuple[VoltageBand, ...] = DEFAULT_VOLTAGE_BANDS,
) -> PowerFlowAssessment:
    """Assess a solved pandapower network.

    Args:
        net: A pandapower network that has been solved with
            ``pp.runpp(net)`` (``net.converged`` must be True for a
            meaningful assessment).
        voltage_bands: voltage compliance bands to check.

    Returns:
        A :class:`PowerFlowAssessment` with voltage, thermal, transformer,
        PV set-point and power-balance findings.
    """
    assessment = PowerFlowAssessment()

    # ``net.converged`` defaults to True on an unsolved pandapower network,
    # so it is not evidence of a solve by itself. A real ``pp.runpp`` run
    # populates ``_options``; a missing or non-mapping value means no
    # trustworthy solver result exists and must never be treated as a pass.
    options = getattr(net, "_options", None)
    if options is None or not hasattr(options, "get"):
        assessment.error_message = (
            "invalid power-flow result: solver options unavailable "
            "(_options is None)"
        )
        assessment.invalid_result_reason = "solver_options_unavailable"
        return assessment

    converged = bool(getattr(net, "converged", False))
    assessment.converged = converged
    iterations = _finite(options.get("iterations"))
    if iterations is not None and iterations >= 0.0:
        assessment.iterations = int(iterations)

    if not converged:
        assessment.error_message = "power flow did not converge"
        assessment.invalid_result_reason = "non_convergence"
        return assessment

    assessment.result_verified = True

    res_bus = getattr(net, "res_bus", None)
    res_line = getattr(net, "res_line", None)
    res_trafo = getattr(net, "res_trafo", None)
    res_gen = getattr(net, "res_gen", None)
    res_ext_grid = getattr(net, "res_ext_grid", None)

    # --- Voltage assessment -------------------------------------------
    # A converged solve must expose a usable bus-voltage table. Missing
    # voltages for individual buses are meaningful (de-energized/islanded),
    # but an absent table or a result with no finite voltage is not.
    if (
        res_bus is None
        or len(res_bus) == 0
        or "vm_pu" not in getattr(res_bus, "columns", [])
    ):
        assessment.result_verified = False
        assessment.invalid_result_reason = "bus_voltage_results_unavailable"
        assessment.error_message = (
            "invalid power-flow result: bus voltage results unavailable"
        )
        return assessment

    vm = res_bus["vm_pu"]
    finite_pairs = [
        (bus, number)
        for bus, value in vm.items()
        if (number := _finite(value)) is not None
    ]
    missing_buses = [
        int(bus) for bus, value in vm.items() if _is_missing(value)
    ]
    malformed_buses = [
        int(bus)
        for bus, value in vm.items()
        if not _is_missing(value) and _finite(value) is None
    ]
    if malformed_buses or not finite_pairs:
        assessment.result_verified = False
        assessment.invalid_result_reason = "non_finite_bus_voltage"
        assessment.error_message = (
            "invalid power-flow result: non-finite or missing bus voltage"
        )
        return assessment

    # At least one finite voltage exists, so missing entries are topology
    # states rather than evidence of a malformed solve. They are scored as
    # zero availability by the adapter and never used as numeric voltages.
    assessment.deenergized_buses = sorted(missing_buses)
    assessment.max_voltage_pu = max(value for _, value in finite_pairs)
    assessment.min_voltage_pu = min(value for _, value in finite_pairs)
    assessment.max_voltage_bus = int(
        max(finite_pairs, key=lambda pair: pair[1])[0]
    )
    assessment.min_voltage_bus = int(
        min(finite_pairs, key=lambda pair: pair[1])[0]
    )

    for band in voltage_bands:
        violations = sorted(
            int(bus) for bus, value in finite_pairs
            if value < band.lower or value > band.upper
        )
        if band.name == "10pct":
            assessment.voltage_violations_10pct = violations
        elif band.name == "5pct":
            assessment.voltage_violations_5pct = violations

    # --- Line thermal assessment --------------------------------------
    if res_line is not None and len(res_line) > 0:
        assessment.total_lines = int(len(res_line))
        line_net = getattr(net, "line", None)
        finite_current = (
            res_line["i_ka"].map(_finite)
            if "i_ka" in res_line.columns
            else None
        )
        if finite_current is not None and finite_current.notna().any():
            usable = res_line["i_ka"].where(finite_current.notna())
            assessment.max_line_current_ka = float(usable.max())
            assessment.max_line_current_line = str(usable.idxmax())

        if line_net is not None and "max_i_ka" in line_net.columns:
            ratings = line_net["max_i_ka"]
            finite_rating = ratings.map(_finite)
            assessment.placeholder_rated_lines = int(
                (finite_rating >= PLACEHOLDER_MAX_I_KA).sum()
            )
            # Only lines with a meaningful (non-placeholder, finite)
            # rating and a finite solved current can be assessed for
            # thermal overload. Unknown values are not "safe".
            meaningful = (
                finite_rating.notna()
                & (finite_rating < PLACEHOLDER_MAX_I_KA)
            )
            if finite_current is not None:
                overloaded = (
                    finite_current.notna()
                    & meaningful
                    & (finite_current > finite_rating)
                )
                assessment.line_thermal_overloads = sorted(
                    str(name) for name in overloaded.index[overloaded]
                )

    # --- Transformer assessment ---------------------------------------
    if res_trafo is not None and len(res_trafo) > 0:
        assessment.total_transformers = int(len(res_trafo))
        if "loading_percent" in res_trafo.columns:
            loading = res_trafo["loading_percent"]
            finite_loading = loading.map(_finite)
            if finite_loading.notna().any():
                usable = loading.where(finite_loading.notna())
                assessment.max_transformer_loading_pct = float(usable.max())
                assessment.max_transformer_loading_name = str(usable.idxmax())
            overloaded = finite_loading > 100.0
            assessment.transformer_overloads = sorted(
                str(name) for name in overloaded.index[overloaded]
            )

    # --- PV set-point adherence ---------------------------------------
    # Only PV (voltage-controlling) generators are checked. The solved
    # generator table is aligned with the generator network table by index,
    # and the bus number is taken from the network table so the actual bus
    # voltage is looked up correctly in res_bus.
    gen_net = getattr(net, "gen", None)
    if (
        res_bus is not None
        and "vm_pu" in res_bus.columns
        and gen_net is not None
        and len(gen_net) > 0
        and "bus" in gen_net.columns
        and "vm_pu" in gen_net.columns
    ):
        vm = res_bus["vm_pu"]
        for _, gen_row in gen_net.iterrows():
            bus_idx = _finite(gen_row["bus"])
            setpoint = _finite(gen_row["vm_pu"])
            raw_actual = vm.get(bus_idx) if bus_idx is not None else None
            # A NaN voltage means the generator bus is islanded/de-energized.
            # It was already recorded in ``deenergized_buses`` and scored as
            # zero availability; it is not a malformed PV set-point.
            if _is_missing(raw_actual):
                continue
            actual = _finite(raw_actual)
            if setpoint is None or actual is None:
                assessment.result_verified = False
                assessment.invalid_result_reason = "non_finite_pv_setpoint"
                assessment.error_message = (
                    "invalid power-flow result: non-finite PV set-point or "
                    "solved voltage"
                )
                return assessment
            bus_index = int(bus_idx)
            # A PV bus must hold its set-point exactly (within solver
            # tolerance). A deviation indicates the set-point was not
            # enforced.
            if abs(actual - setpoint) > 1e-4:
                assessment.pv_setpoint_violations.append(bus_index)

    # --- Power balance (diagnostic only) ------------------------------
    # Any non-finite term makes the whole result unusable. These values are
    # never allowed to enter resilience metrics as NaN/inf. The balance is
    # reported for transparency, not used to accept a result or to claim
    # physical validation.
    gen_p = (
        _finite_sum(res_gen["p_mw"])
        if res_gen is not None and "p_mw" in res_gen.columns
        else 0.0
    )
    ext_p = (
        _finite_sum(res_ext_grid["p_mw"])
        if res_ext_grid is not None and "p_mw" in res_ext_grid.columns
        else 0.0
    )
    load_net = getattr(net, "load", None)
    load_p = (
        _finite_sum(load_net["p_mw"])
        if load_net is not None and "p_mw" in load_net.columns
        else 0.0
    )
    line_losses = (
        _finite_sum(res_line["pl_mw"])
        if res_line is not None and "pl_mw" in res_line.columns
        else 0.0
    )
    trafo_losses = (
        _finite_sum(res_trafo["pl_mw"])
        if res_trafo is not None and "pl_mw" in res_trafo.columns
        else 0.0
    )

    if any(
        value is None
        for value in (gen_p, ext_p, load_p, line_losses, trafo_losses)
    ):
        assessment.result_verified = False
        assessment.invalid_result_reason = "non_finite_power_balance"
        assessment.error_message = (
            "invalid power-flow result: non-finite generation, load or losses"
        )
        return assessment

    assessment.generation_mw = gen_p + ext_p
    assessment.load_mw = load_p
    assessment.losses_mw = line_losses + trafo_losses
    assessment.balance_error_mw = (
        assessment.generation_mw
        - assessment.load_mw
        - assessment.losses_mw
    )

    return assessment


# ---------------------------------------------------------------------------
# Contingency analysis (N-1)
# ---------------------------------------------------------------------------


@dataclass
class ContingencyResult:
    """Result of a single N-1 contingency assessment.

    Attributes:
        contingency_line: name of the line that was removed.
        converged: whether the power flow converged with the line out.
        assessment: full :class:`PowerFlowAssessment` for the contingency.
        voltage_violations_10pct: bus count outside +/-10% band.
        voltage_violations_5pct: bus count outside +/-5% band.
        max_voltage_pu: maximum bus voltage in pu.
        min_voltage_pu: minimum bus voltage in pu.
        overloaded_lines: lines above their meaningful (non-placeholder)
            rating.
    """

    contingency_line: str
    converged: bool
    assessment: PowerFlowAssessment
    voltage_violations_10pct: int
    voltage_violations_5pct: int
    max_voltage_pu: Optional[float]
    min_voltage_pu: Optional[float]
    overloaded_lines: list[str]

    @property
    def causes_voltage_violation(self) -> bool:
        """True if any bus violates the +/-10% band."""
        return self.voltage_violations_10pct > 0

    @property
    def causes_thermal_overload(self) -> bool:
        """True if any line is thermally overloaded."""
        return len(self.overloaded_lines) > 0

    @property
    def is_severe(self) -> bool:
        """True if the contingency causes voltage or thermal violations."""
        return self.causes_voltage_violation or self.causes_thermal_overload


@dataclass
class ContingencySummary:
    """Aggregate result of an N-1 contingency analysis.

    Attributes:
        contingencies_assessed: number of contingencies assessed.
        converged_count: number that converged.
        non_converged_lines: lines whose outage caused non-convergence.
        severe_contingencies: lines whose outage causes violations.
        severe_contingency_lines: names of severe contingency lines.
        max_post_contingency_voltage: highest post-contingency voltage.
        min_post_contingency_voltage: lowest post-contingency voltage.
        results: per-contingency results.
    """

    contingencies_assessed: int
    converged_count: int
    non_converged_lines: list[str]
    severe_contingencies: int
    severe_contingency_lines: list[str]
    max_post_contingency_voltage: Optional[float]
    min_post_contingency_voltage: Optional[float]
    results: list[ContingencyResult]

    @property
    def non_convergence_rate(self) -> float:
        """Fraction of contingencies that did not converge."""
        if self.contingencies_assessed == 0:
            return 0.0
        return (self.contingencies_assessed - self.converged_count) / (
            self.contingencies_assessed
        )

    @property
    def severity_rate(self) -> float:
        """Fraction of contingencies that cause violations."""
        if self.contingencies_assessed == 0:
            return 0.0
        return self.severe_contingencies / self.contingencies_assessed


def contingency_analysis(
    net: object,
    contingency_lines: Optional[list[str]] = None,
    voltage_bands: tuple[VoltageBand, ...] = DEFAULT_VOLTAGE_BANDS,
) -> ContingencySummary:
    """Run N-1 contingency analysis on a solved pandapower network.

    For each contingency line, temporarily removes the line from the
    network, re-runs the power flow, and assesses the result. The
    original network is not modified.

    Args:
        net: A pandapower network that has been solved with
            ``pp.runpp(net)``.
        contingency_lines: list of line names to test as contingencies.
            If None, all lines in the network are tested.
        voltage_bands: voltage compliance bands for the assessment.

    Returns:
        A :class:`ContingencySummary` with per-contingency results and
        aggregate statistics.
    """
    import pandapower as pp  # type: ignore

    line_net = getattr(net, "line", None)
    if line_net is None or len(line_net) == 0:
        return ContingencySummary(
            contingencies_assessed=0,
            converged_count=0,
            non_converged_lines=[],
            severe_contingencies=0,
            severe_contingency_lines=[],
            max_post_contingency_voltage=None,
            min_post_contingency_voltage=None,
            results=[],
        )

    if contingency_lines is None:
        contingency_lines = list(line_net.index)

    results: list[ContingencyResult] = []
    converged_count = 0
    non_converged_lines: list[str] = []
    severe_contingency_lines: list[str] = []
    max_voltage: Optional[float] = None
    min_voltage: Optional[float] = None

    for line_name in contingency_lines:
        # Resolve the line name to the index type (int or str).
        resolved_line = line_name
        if resolved_line not in line_net.index:
            try:
                resolved_line = int(line_name)
            except (ValueError, TypeError):
                pass
            if resolved_line not in line_net.index:
                try:
                    resolved_line = str(line_name)
                except (ValueError, TypeError):
                    pass
        if resolved_line not in line_net.index:
            continue

        # Work on a copy so the original network is not modified.
        net_copy = copy.deepcopy(net)

        # Remove the contingency line.
        net_copy.line.drop(resolved_line, inplace=True)

        try:
            pp.runpp(net_copy)
            converged = bool(net_copy.converged)
        except Exception:
            converged = False

        if converged:
            converged_count += 1
            assessment = assess_power_flow(net_copy, voltage_bands=voltage_bands)
        else:
            assessment = PowerFlowAssessment(converged=False)

        result = ContingencyResult(
            contingency_line=str(line_name),
            converged=converged,
            assessment=assessment,
            voltage_violations_10pct=len(assessment.voltage_violations_10pct),
            voltage_violations_5pct=len(assessment.voltage_violations_5pct),
            max_voltage_pu=assessment.max_voltage_pu,
            min_voltage_pu=assessment.min_voltage_pu,
            overloaded_lines=assessment.line_thermal_overloads,
        )
        results.append(result)

        if converged:
            if result.is_severe:
                severe_contingency_lines.append(str(line_name))
            if assessment.max_voltage_pu is not None:
                if max_voltage is None or assessment.max_voltage_pu > max_voltage:
                    max_voltage = assessment.max_voltage_pu
            if assessment.min_voltage_pu is not None:
                if min_voltage is None or assessment.min_voltage_pu < min_voltage:
                    min_voltage = assessment.min_voltage_pu
        else:
            non_converged_lines.append(str(line_name))

    return ContingencySummary(
        contingencies_assessed=len(results),
        converged_count=converged_count,
        non_converged_lines=non_converged_lines,
        severe_contingencies=len(severe_contingency_lines),
        severe_contingency_lines=sorted(severe_contingency_lines),
        max_post_contingency_voltage=max_voltage,
        min_post_contingency_voltage=min_voltage,
        results=results,
    )
