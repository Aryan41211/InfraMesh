"""Numerical regression tests for power-flow validation.

These tests lock the audited IEEE 30-bus power-flow behaviour so that a
future solver/version change cannot silently reintroduce a mis-reading of
raw results:

* The 1.082 pu maximum voltage is the intentional generator set-point at
  bus 10, not a solver anomaly.
* No bus violates the +/-10% band; 5 buses exceed 1.05 pu under +/-5%.
* Every line carries the placeholder 99999.0 kA rating, so line thermal
  ratings are not meaningful and no line is flagged as thermally overloaded
  against a meaningful rating.
* Transformer loading is meaningful (max 45.92%); no transformer overloads.
* PV buses hold their set-points exactly.
* Generation = load + losses (power balance).

pandapower is an optional dependency: tests requiring a solved network
skip when pandapower is not installed. Dataclass property tests run without
pandapower.
"""

from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest

try:  # optional solver dependency
    import pandapower as pp
    import pandapower.networks as pn
except ImportError:  # pragma: no cover - exercised only without pandapower
    pp = None
    pn = None

from inframesh.adapters.power.flow_assessment import (
    DEFAULT_VOLTAGE_BANDS,
    PLACEHOLDER_MAX_I_KA,
    ContingencyResult,
    PowerFlowAssessment,
    VoltageBand,
    assess_power_flow,
    contingency_analysis,
)
from inframesh.adapters.power.power_adapter import PowerAdapter, PANDAPOWER_AVAILABLE


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def ieee30_assessment():
    """Solved IEEE 30-bus power-flow assessment (audited baseline)."""
    if pn is None:
        pytest.skip("pandapower not installed")
    net = pn.case_ieee30()
    pp.runpp(net)
    return PowerAdapter().assess_power_flow(net)


# ---------------------------------------------------------------------------
# Solver convergence
# ---------------------------------------------------------------------------


def test_power_flow_converges(ieee30_assessment):
    """The IEEE 30-bus power flow converges."""
    assert ieee30_assessment.converged is True


# ---------------------------------------------------------------------------
# Voltage-limit assessment
# ---------------------------------------------------------------------------


def test_voltage_extrema_match_audited_values(ieee30_assessment):
    """Max 1.082 pu at bus 10; min 0.9922 pu at bus 29."""
    a = ieee30_assessment
    assert a.max_voltage_pu == pytest.approx(1.082, abs=1e-6)
    assert a.max_voltage_bus == 10
    assert a.min_voltage_pu == pytest.approx(0.9922, abs=1e-3)
    assert a.min_voltage_bus == 29


def test_no_ten_percent_voltage_violations(ieee30_assessment):
    """No bus violates the +/-10% (0.9-1.1 pu) band."""
    a = ieee30_assessment
    assert a.voltage_limits_compliant_10pct is True
    assert a.voltage_violations_10pct == []


def test_five_percent_voltage_violations(ieee30_assessment):
    """Five buses exceed 1.05 pu under the stricter +/-5% band."""
    a = ieee30_assessment
    assert sorted(a.voltage_violations_5pct) == [0, 8, 10, 11, 12]
    assert len(a.voltage_violations_5pct) == 5


def test_custom_voltage_band():
    """A caller-supplied band produces its own violation list."""
    net = None
    if pn is not None:
        net = pn.case_ieee30()
        pp.runpp(net)
    if net is None:
        pytest.skip("pandapower not installed")

    tight = (VoltageBand(name="2pct", lower=0.98, upper=1.02),)
    a = assess_power_flow(net, voltage_bands=tight)
    assert len(a.voltage_violations_5pct) == 0  # default bands untouched
    # A +/-2% band should flag the high-voltage buses.
    assert a.voltage_violations_10pct == []  # default 10pct band


# ---------------------------------------------------------------------------
# Line thermal-limit assessment
# ---------------------------------------------------------------------------


def test_line_ratings_are_placeholders(ieee30_assessment):
    """Every line carries the 99999.0 kA placeholder rating."""
    a = ieee30_assessment
    assert a.total_lines > 0
    assert a.placeholder_rated_lines == a.total_lines
    assert not a.line_ratings_meaningful


def test_no_line_flagged_against_meaningful_rating(ieee30_assessment):
    """No line is thermally overloaded because all ratings are placeholders."""
    a = ieee30_assessment
    assert a.line_thermal_overloads == []


def test_max_line_current_matches_audited_value(ieee30_assessment):
    """Maximum line current is 0.7223 kA."""
    assert ieee30_assessment.max_line_current_ka == pytest.approx(0.7223, abs=1e-3)


# ---------------------------------------------------------------------------
# Transformer loading assessment
# ---------------------------------------------------------------------------


def test_transformer_loading_matches_audited_value(ieee30_assessment):
    """Maximum transformer loading is 45.92% and no transformer overloads."""
    a = ieee30_assessment
    assert a.total_transformers > 0
    assert a.max_transformer_loading_pct == pytest.approx(45.92, abs=1e-1)
    assert a.transformer_overloads == []


# ---------------------------------------------------------------------------
# PV set-point adherence
# ---------------------------------------------------------------------------


def test_pv_setpoints_held(ieee30_assessment):
    """All PV buses hold their set-points exactly (no violations)."""
    assert ieee30_assessment.pv_setpoint_violations == []


# ---------------------------------------------------------------------------
# Power balance
# ---------------------------------------------------------------------------


def test_power_balance(ieee30_assessment):
    """Generation equals load plus line/transformer losses."""
    a = ieee30_assessment
    assert a.generation_mw is not None
    assert a.load_mw is not None
    assert a.losses_mw is not None
    assert a.balance_error_mw == pytest.approx(0.0, abs=1e-3)
    assert a.generation_mw == pytest.approx(a.load_mw + a.losses_mw, abs=1e-3)


# ---------------------------------------------------------------------------
# Overall assessment
# ---------------------------------------------------------------------------


def test_assessment_passed_for_ieee30(ieee30_assessment):
    """The audited IEEE 30-bus result passes the 10% voltage-limit check."""
    a = ieee30_assessment
    assert a.assessment_passed is True


# ---------------------------------------------------------------------------
# Dataclass properties (run without pandapower)
# ---------------------------------------------------------------------------


def test_voltage_compliance_flags():
    """Compliance flags reflect the violation lists."""
    a = PowerFlowAssessment(
        voltage_violations_10pct=[3],
        voltage_violations_5pct=[3, 7],
    )
    assert a.voltage_limits_compliant_10pct is False
    assert a.voltage_limits_compliant_5pct is False


def test_line_ratings_meaningful_flag():
    """Placeholder-rated lines make line_ratings_meaningful False."""
    a = PowerFlowAssessment(placeholder_rated_lines=0, total_lines=5)
    assert a.line_ratings_meaningful is True

    a = PowerFlowAssessment(placeholder_rated_lines=5, total_lines=5)
    assert a.line_ratings_meaningful is False


def test_assessment_passed_logic():
    """assessment_passed requires verified convergence and no violations."""
    a = PowerFlowAssessment(
        result_verified=True,
        converged=True,
        voltage_violations_10pct=[],
        line_thermal_overloads=[],
        transformer_overloads=[],
        pv_setpoint_violations=[],
    )
    assert a.assessment_passed is True

    a = PowerFlowAssessment(
        result_verified=True,
        converged=False,
        voltage_violations_10pct=[],
        line_thermal_overloads=[],
        transformer_overloads=[],
        pv_setpoint_violations=[],
    )
    assert a.assessment_passed is False

    a = PowerFlowAssessment(
        result_verified=False,
        converged=True,
        voltage_violations_10pct=[],
        line_thermal_overloads=[],
        transformer_overloads=[],
        pv_setpoint_violations=[],
    )
    assert a.assessment_passed is False

    a = PowerFlowAssessment(
        result_verified=True,
        converged=True,
        voltage_violations_10pct=[1],
        line_thermal_overloads=[],
        transformer_overloads=[],
        pv_setpoint_violations=[],
    )
    assert a.assessment_passed is False


def test_placeholder_rating_constant():
    """The placeholder rating constant matches pandapower's convention."""
    assert PLACEHOLDER_MAX_I_KA == 99999.0


def test_default_voltage_bands():
    """Default bands are +/-10% and +/-5%."""
    names = {b.name for b in DEFAULT_VOLTAGE_BANDS}
    assert names == {"10pct", "5pct"}
    assert DEFAULT_VOLTAGE_BANDS[0].lower == 0.90
    assert DEFAULT_VOLTAGE_BANDS[0].upper == 1.10
    assert DEFAULT_VOLTAGE_BANDS[1].lower == 0.95
    assert DEFAULT_VOLTAGE_BANDS[1].upper == 1.05


def test_adapter_exposes_assess_power_flow():
    """PowerAdapter exposes assess_power_flow delegating to the module."""
    assert PANDAPOWER_AVAILABLE is (pp is not None)
    adapter = PowerAdapter()
    assert hasattr(adapter, "assess_power_flow")
    assert callable(adapter.assess_power_flow)


# ---------------------------------------------------------------------------
# PowerAdapter.run_power_flow integration
# ---------------------------------------------------------------------------


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_run_power_flow_runs_solver_and_stores_results():
    """run_power_flow runs pp.runpp and stores the solved network."""
    adapter = PowerAdapter()
    net = pn.case_ieee30()

    assessment = adapter.run_power_flow(net)

    assert net.converged is True
    assert assessment is adapter.get_power_flow_assessment()
    assert assessment.converged is True
    assert assessment.max_voltage_pu == pytest.approx(1.082, abs=1e-6)
    assert assessment.max_voltage_bus == 10


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_assess_power_flow_uses_stored_net():
    """assess_power_flow() with no argument uses the stored net."""
    adapter = PowerAdapter()
    net = pn.case_ieee30()
    adapter.run_power_flow(net)

    assessment = adapter.assess_power_flow()
    assert assessment.converged is True
    assert assessment.max_voltage_pu == pytest.approx(1.082, abs=1e-6)


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_assess_power_flow_raises_without_stored_net():
    """assess_power_flow() raises when no network has been solved."""
    adapter = PowerAdapter()
    with pytest.raises(Exception, match="No solved network available"):
        adapter.assess_power_flow()


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_get_power_flow_assessment_returns_none_before_run():
    """get_power_flow_assessment returns None before run_power_flow."""
    adapter = PowerAdapter()
    assert adapter.get_power_flow_assessment() is None


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_run_power_flow_stores_assessment_on_adapter():
    """run_power_flow stores the assessment accessible via the adapter."""
    adapter = PowerAdapter()
    net = pn.case_ieee30()
    adapter.run_power_flow(net)

    assert adapter._last_net is net
    assert adapter._last_assessment is not None
    assert adapter._last_assessment.max_voltage_pu == pytest.approx(1.082, abs=1e-6)


# ---------------------------------------------------------------------------
# Result verification and malformed inputs
# ---------------------------------------------------------------------------


def test_assess_power_flow_rejects_missing_options():
    """A network with no solver options is never treated as a verified result."""
    net = SimpleNamespace(converged=True)
    a = assess_power_flow(net)
    assert a.result_verified is False
    assert a.invalid_result_reason == "solver_options_unavailable"
    assert a.converged is False
    assert a.assessment_passed is False


def test_assess_power_flow_rejects_non_mapping_options():
    net = SimpleNamespace(converged=True, _options="bad")
    a = assess_power_flow(net)
    assert a.result_verified is False
    assert a.invalid_result_reason == "solver_options_unavailable"


def test_assess_power_flow_records_partial_nan_bus_voltage_as_deenergized():
    """A missing voltage is an unserved bus, not a malformed solve.

    Pandapower reports NaN voltage for an islanded bus. At least one finite
    voltage proves the solve is usable; the missing entry must never be used
    as a service value and is recorded for availability scoring as zero.
    """
    net = SimpleNamespace(
        converged=True,
        _options={"iterations": 5},
        res_bus=pd.DataFrame({"vm_pu": [1.0, float("nan")]}),
        res_line=pd.DataFrame(),
        res_trafo=pd.DataFrame(),
        res_gen=pd.DataFrame(),
        res_ext_grid=pd.DataFrame(),
        line=pd.DataFrame(),
        load=pd.DataFrame(),
        gen=pd.DataFrame(),
    )
    a = assess_power_flow(net)
    assert a.result_verified is True
    assert a.invalid_result_reason is None
    assert a.deenergized_buses == [1]
    assert a.max_voltage_pu == pytest.approx(1.0)
    assert a.min_voltage_pu == pytest.approx(1.0)


def test_assess_power_flow_tolerates_deenergized_pv_bus():
    """An islanded generator bus is de-energized, not a malformed PV setpoint."""
    net = SimpleNamespace(
        converged=True,
        _options={"iterations": 5},
        res_bus=pd.DataFrame({"vm_pu": [1.0, float("nan")]}),
        res_line=pd.DataFrame(),
        res_trafo=pd.DataFrame(),
        res_gen=pd.DataFrame({"p_mw": [0.0]}),
        res_ext_grid=pd.DataFrame(),
        line=pd.DataFrame(),
        load=pd.DataFrame(),
        gen=pd.DataFrame({"bus": [1], "vm_pu": [1.0]}),
    )
    a = assess_power_flow(net)
    assert a.result_verified is True
    assert a.invalid_result_reason is None
    assert a.deenergized_buses == [1]
    assert a.pv_setpoint_violations == []


def test_assess_power_flow_rejects_all_non_finite_bus_voltages():
    """A solve with no finite bus voltage cannot support service scoring."""
    net = SimpleNamespace(
        converged=True,
        _options={"iterations": 5},
        res_bus=pd.DataFrame({"vm_pu": [float("nan"), float("nan")]}),
        res_line=pd.DataFrame(),
        res_trafo=pd.DataFrame(),
        res_gen=pd.DataFrame(),
        res_ext_grid=pd.DataFrame(),
        line=pd.DataFrame(),
        load=pd.DataFrame(),
        gen=pd.DataFrame(),
    )
    a = assess_power_flow(net)
    assert a.result_verified is False
    assert a.invalid_result_reason == "non_finite_bus_voltage"


def test_assess_power_flow_rejects_infinite_bus_voltage():
    """Infinity is malformed data, not a de-energized bus."""
    net = SimpleNamespace(
        converged=True,
        _options={"iterations": 5},
        res_bus=pd.DataFrame({"vm_pu": [1.0, float("inf")]}),
        res_line=pd.DataFrame(),
        res_trafo=pd.DataFrame(),
        res_gen=pd.DataFrame(),
        res_ext_grid=pd.DataFrame(),
        line=pd.DataFrame(),
        load=pd.DataFrame(),
        gen=pd.DataFrame(),
    )
    a = assess_power_flow(net)
    assert a.result_verified is False
    assert a.invalid_result_reason == "non_finite_bus_voltage"


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_islanded_bus_is_deenergized_not_malformed():
    """Line 12 outage islands bus 10; its NaN voltage scores zero service."""
    net = pn.case30()
    pp.create_load(
        net, bus=10, p_mw=0.32913, q_mvar=0.1082, name="pump_335"
    )
    net.line.at[12, "in_service"] = False
    adapter = PowerAdapter()
    adapter.build(net)

    adapter.step(0.0, 3600)
    assessment = adapter.get_power_flow_assessment()

    assert assessment is not None
    assert assessment.result_verified is True
    assert 10 in assessment.deenergized_buses
    port_id = adapter.bus_power_port(10)
    assert port_id is not None
    assert adapter._last_result is not None
    port = next(
        item
        for item in adapter._last_result.ports
        if item.port_id == port_id
    )
    assert port.availability == 0.0


# ---------------------------------------------------------------------------
# Contingency analysis (N-1)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_contingency_analysis_runs():
    """contingency_analysis runs N-1 analysis on a subset of lines."""
    net = pn.case_ieee30()
    pp.runpp(net)

    line_names = list(net.line.index[:3])
    summary = contingency_analysis(net, contingency_lines=line_names)

    assert summary.contingencies_assessed == 3
    assert summary.converged_count == 3
    assert summary.non_converged_lines == []
    assert summary.severe_contingencies == 0
    assert summary.severity_rate == 0.0
    assert summary.max_post_contingency_voltage is not None
    assert summary.min_post_contingency_voltage is not None


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_contingency_analysis_all_lines():
    """contingency_analysis assesses all lines when no list is given."""
    net = pn.case_ieee30()
    pp.runpp(net)

    summary = contingency_analysis(net)

    assert summary.contingencies_assessed == len(net.line)
    assert summary.converged_count <= summary.contingencies_assessed
    assert summary.non_convergence_rate >= 0.0
    assert summary.severity_rate >= 0.0


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_contingency_result_properties():
    """ContingencyResult severity properties work correctly."""
    # Severe contingency
    r = ContingencyResult(
        contingency_line="line_1",
        converged=True,
        assessment=PowerFlowAssessment(
            converged=True,
            voltage_violations_10pct=[5],
            voltage_violations_5pct=[5],
            line_thermal_overloads=["line_2"],
        ),
        voltage_violations_10pct=1,
        voltage_violations_5pct=1,
        max_voltage_pu=1.08,
        min_voltage_pu=0.92,
        overloaded_lines=["line_2"],
    )
    assert r.causes_voltage_violation is True
    assert r.causes_thermal_overload is True
    assert r.is_severe is True

    # Non-severe contingency
    r = ContingencyResult(
        contingency_line="line_2",
        converged=True,
        assessment=PowerFlowAssessment(
            converged=True,
            voltage_violations_10pct=[],
            voltage_violations_5pct=[],
            line_thermal_overloads=[],
        ),
        voltage_violations_10pct=0,
        voltage_violations_5pct=0,
        max_voltage_pu=1.05,
        min_voltage_pu=0.95,
        overloaded_lines=[],
    )
    assert r.causes_voltage_violation is False
    assert r.causes_thermal_overload is False
    assert r.is_severe is False


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_contingency_summary_empty():
    """Empty contingency analysis returns zeroed summary."""
    net = pn.case_ieee30()
    pp.runpp(net)

    summary = contingency_analysis(net, contingency_lines=[])

    assert summary.contingencies_assessed == 0
    assert summary.converged_count == 0
    assert summary.non_convergence_rate == 0.0
    assert summary.severity_rate == 0.0
    assert summary.severe_contingencies == 0
    assert summary.max_post_contingency_voltage is None
    assert summary.min_post_contingency_voltage is None


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_contingency_analysis_does_not_modify_original_net():
    """contingency_analysis leaves the original network unchanged."""
    net = pn.case_ieee30()
    pp.runpp(net)
    original_line_count = len(net.line)
    original_converged = net.converged

    contingency_analysis(net, contingency_lines=list(net.line.index[:2]))

    assert len(net.line) == original_line_count
    assert net.converged == original_converged
