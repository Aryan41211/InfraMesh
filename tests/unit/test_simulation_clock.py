"""Tests for the coordinator-owned deterministic time representation."""

from __future__ import annotations

import time

import pytest

from inframesh.simulation.clock import (
    SimulationClock,
    hours_to_seconds,
    microseconds_to_seconds,
    seconds_to_microseconds,
)


def test_clock_initial_time_step_index_and_horizon() -> None:
    clock = SimulationClock.from_config(macro_step_seconds=300, horizon_seconds=900)

    assert clock.current_time_seconds == 0.0
    assert clock.start_time_seconds == 0.0
    assert clock.end_time_seconds == 900.0
    assert clock.macro_step_seconds == 300.0
    assert clock.current_step_index == 0

    advanced = clock.advance_to_seconds(600.0)
    assert advanced.current_time_seconds == 600.0
    assert advanced.current_step_index == 2
    assert not advanced.is_horizon_microseconds(advanced.current_time_us)

    horizon = clock.advance_to_seconds(900.0)
    assert horizon.is_horizon_microseconds(horizon.current_time_us)
    assert horizon.current_step_index == 3


def test_clock_rejects_invalid_timestep_and_negative_time() -> None:
    with pytest.raises(ValueError, match="macro_step_seconds must be positive"):
        SimulationClock.from_config(macro_step_seconds=0, horizon_seconds=600)

    clock = SimulationClock.from_config(macro_step_seconds=300, horizon_seconds=600)
    with pytest.raises(ValueError, match="non-negative"):
        clock.validate_timestamp(-0.1)
    with pytest.raises(ValueError, match="outside simulation horizon"):
        clock.validate_timestamp(600.001)
    with pytest.raises(ValueError, match="outside simulation horizon"):
        clock.advance_to_seconds(601.0)


def test_seconds_rounding_is_explicit_and_stable() -> None:
    assert seconds_to_microseconds(0.0000004) == 0
    assert seconds_to_microseconds(0.0000005) == 1
    assert seconds_to_microseconds(0.0000006) == 1
    assert seconds_to_microseconds("1.0000004") == 1_000_000
    assert microseconds_to_seconds(1_000_001) == 1.000001


def test_floating_point_boundary_does_not_make_event_early() -> None:
    clock = SimulationClock.from_config(macro_step_seconds=300, horizon_seconds=600)
    due = clock.validate_timestamp(0.1 + 0.2, field="delay")
    current = clock.validate_timestamp(0.3, field="event_time")

    assert due == 300_000
    assert current == 300_000
    assert due <= current


def test_hours_to_seconds_conversion_boundary_is_explicit() -> None:
    assert hours_to_seconds(0.0) == 0.0
    assert hours_to_seconds(1.5) == 5400.0
    assert hours_to_seconds("6") == 21600.0
    with pytest.raises(ValueError, match="non-negative"):
        hours_to_seconds(-1.0)


def test_clock_checkpoint_round_trip_and_reset() -> None:
    clock = SimulationClock.from_config(macro_step_seconds=300, horizon_seconds=900)
    advanced = clock.advance_to_seconds(600.0)
    checkpoint = advanced.checkpoint()

    restored = SimulationClock.from_checkpoint(checkpoint)
    assert restored == advanced
    assert restored.reset() == clock


def test_wall_clock_duration_does_not_advance_simulation_time() -> None:
    clock = SimulationClock.from_config(macro_step_seconds=300, horizon_seconds=900)
    before = clock.checkpoint()

    time.sleep(0.01)

    assert clock.checkpoint() == before
