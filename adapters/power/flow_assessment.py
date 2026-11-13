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

All voltages are in per-unit (pu) relative to each bus nominal voltage;
line currents are in kA; transformer loading is in percent of rating.
The assessment is deliberately conservative: a placeholder rating is
treated as "unknown", not as "infinitely capable".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


# Pandapower uses 99999.0 kA as a placeholder current rating on lines that
# have no meaningful thermal limit defined. Any rating at or above this
# value is treated as unknown/unusable for thermal-limit assessment.
PLACEHOLDER_MAX_I_KA = 99999.0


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
        balance_error_mw: generation - load - losses (should be ~0).
    """

    converged: bool = False
    iterations: Optional[int] = None
    error_message: Optional[str] = None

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
        """Overall pass: converged, no 10% voltage violations, no thermal
        or transformer overloads against meaningful ratings, and all PV
        set-points held."""
        return (
            self.converged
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

    try:
        converged = bool(getattr(net, "converged", False))
        assessment.converged = converged
        assessment.iterations = getattr(net, "_options", {}).get(
            "iterations", None
        )
    except Exception as exc:  # pragma: no cover - defensive
        assessment.error_message = f"could not read convergence: {exc}"
        return assessment

    if not converged:
        assessment.error_message = "power flow did not converge"
        return assessment

    res_bus = getattr(net, "res_bus", None)
    res_line = getattr(net, "res_line", None)
    res_trafo = getattr(net, "res_trafo", None)
    res_gen = getattr(net, "res_gen", None)
    res_ext_grid = getattr(net, "res_ext_grid", None)

    # --- Voltage assessment -------------------------------------------
    if res_bus is not None and len(res_bus) > 0 and "vm_pu" in res_bus.columns:
        vm = res_bus["vm_pu"]
        assessment.max_voltage_pu = float(vm.max())
        assessment.min_voltage_pu = float(vm.min())
        if len(vm) > 0:
            assessment.max_voltage_bus = int(vm.idxmax())
            assessment.min_voltage_bus = int(vm.idxmin())

        for band in voltage_bands:
            violations = sorted(
                int(bus) for bus, v in vm.items()
                if v < band.lower or v > band.upper
            )
            if band.name == "10pct":
                assessment.voltage_violations_10pct = violations
            elif band.name == "5pct":
                assessment.voltage_violations_5pct = violations

    # --- Line thermal assessment --------------------------------------
    if res_line is not None and len(res_line) > 0:
        assessment.total_lines = int(len(res_line))
        line_net = getattr(net, "line", None)
        if "i_ka" in res_line.columns and len(res_line) > 0:
            i_ka = res_line["i_ka"]
            assessment.max_line_current_ka = float(i_ka.max())
            if len(i_ka) > 0:
                assessment.max_line_current_line = str(i_ka.idxmax())

        if line_net is not None and "max_i_ka" in line_net.columns:
            ratings = line_net["max_i_ka"]
            assessment.placeholder_rated_lines = int(
                (ratings >= PLACEHOLDER_MAX_I_KA).sum()
            )
            # Only lines with a meaningful (non-placeholder) rating can be
            # assessed for thermal overload.
            meaningful = ratings < PLACEHOLDER_MAX_I_KA
            if "i_ka" in res_line.columns:
                overloaded = (
                    (res_line["i_ka"] > ratings) & meaningful
                )
                assessment.line_thermal_overloads = sorted(
                    str(name) for name in overloaded.index[overloaded]
                )

    # --- Transformer assessment ---------------------------------------
    if res_trafo is not None and len(res_trafo) > 0:
        assessment.total_transformers = int(len(res_trafo))
        if "loading_percent" in res_trafo.columns:
            loading = res_trafo["loading_percent"]
            assessment.max_transformer_loading_pct = float(loading.max())
            if len(loading) > 0:
                assessment.max_transformer_loading_name = str(
                    loading.idxmax()
                )
            overloaded = loading > 100.0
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
            bus_idx = int(gen_row["bus"])
            setpoint = float(gen_row["vm_pu"])
            if bus_idx in vm.index:
                actual = float(vm.loc[bus_idx])
                # A PV bus must hold its set-point exactly (within solver
                # tolerance). A deviation indicates the set-point was not
                # enforced.
                if abs(actual - setpoint) > 1e-4:
                    assessment.pv_setpoint_violations.append(bus_idx)

    # --- Power balance ------------------------------------------------
    if res_bus is not None and res_gen is not None and res_ext_grid is not None:
        try:
            gen_p = float(res_gen["p_mw"].sum()) if "p_mw" in res_gen.columns else 0.0
            ext_p = float(res_ext_grid["p_mw"].sum()) if "p_mw" in res_ext_grid.columns else 0.0
            assessment.generation_mw = gen_p + ext_p
        except Exception:  # pragma: no cover - defensive
            pass

    if res_bus is not None:
        try:
            load_net = getattr(net, "load", None)
            if load_net is not None and "p_mw" in load_net.columns:
                assessment.load_mw = float(load_net["p_mw"].sum())
        except Exception:  # pragma: no cover - defensive
            pass

    if res_line is not None and "pl_mw" in res_line.columns:
        try:
            line_losses = float(res_line["pl_mw"].sum())
        except Exception:  # pragma: no cover - defensive
            line_losses = 0.0
    else:
        line_losses = 0.0

    if res_trafo is not None and "pl_mw" in res_trafo.columns:
        try:
            line_losses += float(res_trafo["pl_mw"].sum())
        except Exception:  # pragma: no cover - defensive
            pass

    assessment.losses_mw = line_losses

    if (
        assessment.generation_mw is not None
        and assessment.load_mw is not None
    ):
        assessment.balance_error_mw = (
            assessment.generation_mw
            - assessment.load_mw
            - assessment.losses_mw
        )

    return assessment
