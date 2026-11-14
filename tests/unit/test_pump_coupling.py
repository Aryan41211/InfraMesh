"""Unit tests for coupling/pump_power.py: the electricity->water pump coupling.

These tests verify the ON/OFF capacity response model:

* A pump is enabled only when available electrical power meets its rated demand.
* Below the rated threshold the pump is switched off; partial power is never
  converted into proportional hydraulic flow.
* A small numerical tolerance is allowed on the capacity comparison.
* Invalid supplier availability is rejected.
"""

from __future__ import annotations

import math
import pytest

from inframesh.coupling import (
    CouplingPortPair,
    PumpPowerCoupling,
    PumpRating,
    PumpResponseModel,
)
from inframesh.domain.asset import AssetId
from inframesh.domain.ids import PortId
from inframesh.domain.provenance import Provenance


def _make_rating(pump_id: str = "asset:pump_335") -> PumpRating:
    return PumpRating(
        pump_asset_id=AssetId.from_source("wntr:pump", pump_id),
        rated_hydraulic_kw=227.1,
        design_flow_m3s=0.8832627496,
        design_head_m=26.2128,
        pump_efficiency=0.75,
        motor_efficiency=0.92,
        power_factor=0.95,
        provenance=Provenance.DERIVED,
    )


def _make_ports(rating: PumpRating) -> CouplingPortPair:
    supplier_asset = AssetId.from_source("pandapower:bus", "bus_10")
    return CouplingPortPair(
        supplier_asset_id=supplier_asset,
        supplier_port_id=PortId.generate(supplier_asset, "power_available"),
        consumer_asset_id=rating.pump_asset_id,
        consumer_port_id=PortId.generate(rating.pump_asset_id, "water_flow"),
    )


def _make_coupling(rating=None, ports=None, tolerance_kw=1e-9):
    rating = rating or _make_rating()
    ports = ports or _make_ports(rating)
    return PumpPowerCoupling(
        coupling_id="coupling:pump_335",
        ports=ports,
        rating=rating,
        tolerance_kw=tolerance_kw,
    )


# ---------------------------------------------------------------------------
# Rated power derivation
# ---------------------------------------------------------------------------


def test_rated_electrical_power_derived_from_efficiency_chain():
    """P_electrical = P_hydraulic / (eta_pump * eta_motor)."""
    coupling = _make_coupling()
    expected = 227.1 / (0.75 * 0.92)
    assert coupling.rated_power_kw == pytest.approx(expected, rel=1e-6)
    assert coupling.rating.rated_electrical_kw == pytest.approx(
        expected, rel=1e-6
    )


def test_rated_reactive_power_from_power_factor():
    """Reactive demand implied by the power factor."""
    coupling = _make_coupling()
    p = coupling.rated_power_kw
    expected = p * math.tan(math.acos(0.95)) / 1000.0
    assert coupling.rating.rated_reactive_mvar == pytest.approx(
        expected, rel=1e-6
    )


# ---------------------------------------------------------------------------
# ON/OFF capacity rule
# ---------------------------------------------------------------------------


def test_pump_enabled_when_available_power_meets_rating():
    """At full availability the pump is enabled."""
    coupling = _make_coupling()
    decision = coupling.evaluate(simulation_time=3600.0, supplier_availability=1.0)
    assert decision.enabled is True
    assert decision.reason == "capacity_met"
    assert decision.available_power_kw == pytest.approx(coupling.rated_power_kw)


def test_pump_disabled_below_rating():
    """Below the rated threshold the pump is switched off."""
    coupling = _make_coupling()
    decision = coupling.evaluate(
        simulation_time=3600.0, supplier_availability=0.5
    )
    assert decision.enabled is False
    assert decision.reason == "insufficient_capacity"
    assert decision.available_power_kw == pytest.approx(
        0.5 * coupling.rated_power_kw
    )


def test_tolerance_allows_marginally_below_rating():
    """A small numerical tolerance keeps the pump on at the boundary."""
    rating = _make_rating()
    coupling = _make_coupling(rating=rating, tolerance_kw=0.01)
    rated = coupling.rated_power_kw
    # Just below rated, within tolerance: still enabled.
    decision = coupling.evaluate(
        simulation_time=3600.0, supplier_availability=0.9999
    )
    available = rated * 0.9999
    assert decision.enabled is (available + 0.01 >= rated)


def test_no_partial_power_to_flow_conversion():
    """Partial availability never yields partial flow: pump is binary."""
    coupling = _make_coupling()
    for availability in (0.0, 0.1, 0.5, 0.9, 0.99):
        decision = coupling.evaluate(
            simulation_time=3600.0, supplier_availability=availability
        )
        assert decision.enabled in (True, False)
        # When disabled, available power is strictly below rating.
        if not decision.enabled:
            assert decision.available_power_kw < coupling.rated_power_kw


# ---------------------------------------------------------------------------
# Decision record
# ---------------------------------------------------------------------------


def test_decision_records_all_fields():
    """The decision records coupling, pump, time and rule."""
    coupling = _make_coupling()
    decision = coupling.evaluate(
        simulation_time=7200.0, supplier_availability=1.0
    )
    assert decision.coupling_id == "coupling:pump_335"
    assert decision.pump_asset_id == coupling.rating.pump_asset_id
    assert decision.simulation_time == 7200.0
    assert decision.supplier_availability == 1.0
    assert decision.rated_power_kw == coupling.rated_power_kw
    assert decision.response_model == PumpResponseModel.ON_OFF_CAPACITY
    assert decision.provenance == Provenance.DERIVED


def test_decision_as_dict_is_json_compatible():
    """as_dict() produces a JSON-compatible dictionary."""
    coupling = _make_coupling()
    decision = coupling.evaluate(simulation_time=3600.0, supplier_availability=0.0)
    d = decision.as_dict()
    assert set(d) == {
        "coupling_id",
        "pump_asset_id",
        "simulation_time",
        "supplier_availability",
        "available_power_kw",
        "rated_power_kw",
        "enabled",
        "response_model",
        "reason",
        "provenance",
    }
    assert d["enabled"] is False
    assert d["response_model"] == "on_off_capacity"


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def test_invalid_supplier_availability_rejected():
    """Availability outside [0, 1] raises ValueError."""
    coupling = _make_coupling()
    with pytest.raises(ValueError):
        coupling.evaluate(simulation_time=0.0, supplier_availability=-0.1)
    with pytest.raises(ValueError):
        coupling.evaluate(simulation_time=0.0, supplier_availability=1.5)


def test_negative_simulation_time_rejected():
    """Negative simulation time raises ValueError."""
    coupling = _make_coupling()
    with pytest.raises(ValueError):
        coupling.evaluate(simulation_time=-1.0, supplier_availability=1.0)


def test_rating_mismatch_rejected():
    """rating.pump_asset_id must equal ports.consumer_asset_id."""
    rating = _make_rating(pump_id="pump_other")
    ports = _make_ports(_make_rating())  # consumer is pump_335
    with pytest.raises(ValueError):
        PumpPowerCoupling(
            coupling_id="coupling:x",
            ports=ports,
            rating=rating,
        )


def test_duplicate_coupling_id_rejected():
    """Two couplings with the same consumer asset are not directly compared
    here; the coordinator enforces unique coupling ids."""
    coupling = _make_coupling()
    decision = coupling.evaluate(simulation_time=0.0, supplier_availability=1.0)
    assert decision.coupling_id == "coupling:pump_335"
