"""Unit tests for timer utilities."""

from unittest.mock import patch

import pytest

from core.timer import StepTimer, Timer


def test_step_timer_initial_state() -> None:
    """A fresh StepTimer has no start timestamp."""
    timer = StepTimer()
    assert timer._start is None


def test_step_timer_start_sets_timer() -> None:
    """start() records a monotonic timestamp."""
    timer = StepTimer()
    with patch("core.timer.perf_counter", return_value=100.0):
        timer.start()
    assert timer._start == 100.0


def test_step_timer_stop_without_start() -> None:
    """stop() without start() returns zero elapsed time."""
    timer = StepTimer()
    assert timer.stop() == 0.0


def test_step_timer_stop_returns_elapsed() -> None:
    """stop() returns the delta between start and stop."""
    timer = StepTimer()
    with patch("core.timer.perf_counter", side_effect=[10.0, 12.5]):
        timer.start()
        elapsed = timer.stop()
    assert elapsed == pytest.approx(2.5)


def test_timer_initialization() -> None:
    """Timer captures start time immediately on construction."""
    with patch("core.timer.perf_counter", return_value=50.0):
        timer = Timer()
    assert timer._start == 50.0


def test_timer_reset() -> None:
    """reset() replaces the start timestamp for a new measurement window."""
    with patch("core.timer.perf_counter", side_effect=[1.0, 99.0]):
        timer = Timer()
        timer.reset()
    assert timer._start == 99.0


def test_elapsed_property() -> None:
    """elapsed reflects time since construction or last reset."""
    with patch("core.timer.perf_counter", side_effect=[0.0, 3.0]):
        timer = Timer()
        assert timer.elapsed == pytest.approx(3.0)


def test_elapsed_str() -> None:
    """elapsed_str formats seconds with two decimal places."""
    with patch("core.timer.perf_counter", side_effect=[0.0, 1.234]):
        timer = Timer()
        assert timer.elapsed_str == "1.23s"


def test_elapsed_str_rounding() -> None:
    """elapsed_str rounds down to two decimals via formatting."""
    with patch("core.timer.perf_counter", side_effect=[0.0, 9.999]):
        timer = Timer()
        assert timer.elapsed_str == "10.00s"
