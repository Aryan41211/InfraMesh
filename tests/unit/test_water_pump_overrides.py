"""Tests for the explicit water pump override lifecycle."""

from __future__ import annotations

import pytest

from inframesh.adapters.water.pump_overrides import (
    PumpOverrideRegistry,
    PumpOverrideSource,
)

PUMP = "335"


def test_disruption_overrides_coupling_and_persists_until_repair():
    registry = PumpOverrideRegistry()
    registry.set_disruption(PUMP, 3600.0, event_id="event:outage")

    for step_time in (3600.0, 7200.0, 10800.0):
        state = registry.effective_state(
            PUMP,
            step_time,
            coupling_enabled=True,
            configured_enabled=True,
        )
        assert state.enabled is False
        assert state.source is PumpOverrideSource.DISRUPTION
        assert state.provenance == "scenario_event"
        assert state.precedence > 10


def test_repair_enables_for_one_step_then_coupling_resumes():
    registry = PumpOverrideRegistry()
    registry.set_disruption(PUMP, 3600.0)
    registry.set_repair(PUMP, 7200.0, macro_step_seconds=3600)

    repaired = registry.effective_state(
        PUMP,
        7200.0,
        coupling_enabled=False,
        configured_enabled=True,
    )
    assert repaired.enabled is True
    assert repaired.source is PumpOverrideSource.REPAIR
    assert repaired.expires_at_seconds == 10800.0

    after_expiry = registry.effective_state(
        PUMP,
        10800.0,
        coupling_enabled=False,
        configured_enabled=True,
    )
    assert after_expiry.enabled is False
    assert after_expiry.source is PumpOverrideSource.COUPLING
    assert after_expiry.provenance == "derived_coupling"


def test_explicit_repair_duration_is_honoured():
    registry = PumpOverrideRegistry()
    registry.set_repair(
        PUMP,
        0.0,
        macro_step_seconds=300,
        duration_seconds=900.0,
    )

    assert registry.records()[0].expires_at_seconds == 900.0
    assert (
        registry.effective_state(
            PUMP, 899.0, coupling_enabled=False, configured_enabled=False
        ).source
        is PumpOverrideSource.REPAIR
    )
    assert (
        registry.effective_state(
            PUMP, 900.0, coupling_enabled=False, configured_enabled=False
        ).source
        is PumpOverrideSource.COUPLING
    )


def test_disruption_duration_expires_back_to_coupling():
    registry = PumpOverrideRegistry()
    registry.set_disruption(PUMP, 0.0, duration_seconds=600.0)

    assert (
        registry.effective_state(
            PUMP, 600.0, coupling_enabled=True, configured_enabled=False
        ).source
        is PumpOverrideSource.COUPLING
    )


def test_repair_clears_prior_disruption_override():
    registry = PumpOverrideRegistry()
    registry.set_disruption(PUMP, 0.0)
    assert len(registry.records()) == 1

    registry.set_repair(PUMP, 3600.0, macro_step_seconds=300)
    assert len(registry.records()) == 1
    assert registry.records()[0].source is PumpOverrideSource.REPAIR


def test_checkpoint_round_trip_preserves_provenance_and_expiry():
    registry = PumpOverrideRegistry()
    registry.set_disruption(PUMP, 1200.0, event_id="event:outage")
    registry.set_repair(
        PUMP,
        2400.0,
        macro_step_seconds=300,
        event_id="event:repair",
    )
    checkpoint = registry.checkpoint()

    restored = PumpOverrideRegistry()
    restored.restore(checkpoint)

    assert restored.checkpoint() == checkpoint
    state = restored.effective_state(
        PUMP,
        2400.0,
        coupling_enabled=False,
        configured_enabled=True,
    )
    assert state.enabled is True
    assert state.provenance == "scenario_event"


def test_invalid_override_inputs_are_rejected():
    registry = PumpOverrideRegistry()

    with pytest.raises(ValueError, match="non-negative"):
        registry.set_disruption(PUMP, -1.0)
    with pytest.raises(ValueError, match="positive"):
        registry.set_repair(PUMP, 0.0, macro_step_seconds=0)
    with pytest.raises(ValueError, match="finite and not in the past"):
        registry.set_disruption(PUMP, 100.0, duration_seconds=-10.0)
