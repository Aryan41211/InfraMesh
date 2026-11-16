"""Tests for power adapter checkpoint/restore (W-5).

Verifies that the power adapter captures and restores the mutable
simulation state (line in_service statuses, service availability)
required for deterministic checkpoint/replay.
"""

from __future__ import annotations

import pandapower as pp

from inframesh.adapters.power import PowerAdapter


def _build_power_adapter() -> PowerAdapter:
    """Build a power adapter backed by IEEE 30-bus."""
    net = pp.networks.case30()
    adapter = PowerAdapter()
    adapter.build(net)
    adapter.validate()
    return adapter


def test_checkpoint_restore_preserves_line_service() -> None:
    """Checkpoint/restore preserves line in_service statuses."""
    adapter = _build_power_adapter()
    adapter.step(0.0, 3600)

    checkpoint = adapter.checkpoint()

    # Modify line state (simulate a disruption).
    net = adapter._last_net
    assert net is not None
    net.line.at[12, "in_service"] = False

    # Restore from checkpoint.
    adapter.restore_from_checkpoint(checkpoint)

    assert bool(net.line.at[12, "in_service"]) is True


def test_checkpoint_restore_preserves_service_availability() -> None:
    """Checkpoint/restore preserves service availability."""
    adapter = _build_power_adapter()
    adapter.step(0.0, 3600)

    checkpoint = adapter.checkpoint()
    sa_before = checkpoint["service_availability"]

    # Mutate service availability directly.
    adapter._service_availability = 0.5

    adapter.restore_from_checkpoint(checkpoint)

    assert adapter._service_availability == sa_before


def test_checkpoint_restore_rejects_unknown_line() -> None:
    """Restore fails safely on unknown line index."""
    adapter = _build_power_adapter()
    adapter.step(0.0, 3600)

    checkpoint = adapter.checkpoint()
    checkpoint["line_in_service"]["99999"] = True

    try:
        adapter.restore_from_checkpoint(checkpoint)
    except ValueError as exc:
        assert "unknown line index" in str(exc)
    else:
        raise AssertionError("Expected ValueError for unknown line index")


def test_checkpoint_missing_required_fields() -> None:
    """Restore fails safely on missing required fields."""
    adapter = _build_power_adapter()
    adapter.step(0.0, 3600)

    checkpoint = adapter.checkpoint()
    del checkpoint["simulation_time"]

    try:
        adapter.restore_from_checkpoint(checkpoint)
    except ValueError as exc:
        assert "simulation_time" in str(exc)
    else:
        raise AssertionError("Expected ValueError for missing field")


def test_checkpoint_contains_required_keys() -> None:
    """Checkpoint contains all required keys."""
    adapter = _build_power_adapter()
    adapter.step(0.0, 3600)

    checkpoint = adapter.checkpoint()
    required = {"simulation_time", "timestep", "line_in_service", "service_availability", "supports_stepping"}
    assert required.issubset(set(checkpoint.keys())), (
        f"Missing keys: {required - set(checkpoint.keys())}"
    )


def test_replay_equivalence() -> None:
    """Checkpoint/restore->replay produces equivalent service availability."""
    adapter_a = _build_power_adapter()
    adapter_b = _build_power_adapter()

    # Run adapter A through two steps.
    adapter_a.step(0.0, 3600)
    checkpoint = adapter_a.checkpoint()
    adapter_a.step(3600.0, 3600)
    service_a = adapter_a.service_availability()

    # Run adapter B to the checkpoint point, restore, then continue.
    adapter_b.step(0.0, 3600)
    adapter_b.restore_from_checkpoint(checkpoint)
    adapter_b.step(3600.0, 3600)
    service_b = adapter_b.service_availability()

    assert service_a == service_b, (
        f"Service availability mismatch after replay: {service_a} vs {service_b}"
    )
