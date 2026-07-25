"""Unit tests for main.py orchestration entry point."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

import main


@pytest.fixture
def batch_info(batch_folder: Path, batch_name: str, batch_prefix: str) -> dict:
    """Batch metadata dict returned by BatchManager.get_batch_info."""
    return {
        "batch_name": batch_name,
        "batch_folder": batch_folder,
        "batch_prefix": batch_prefix,
        "original_data_folder": batch_folder / "Original_Data",
        "dirty_folder": batch_folder / "imputed",
        "export_summary_path": batch_folder / f"export_summary_{batch_prefix}.csv",
        "audit_report_path": batch_folder / f"export_audit_report_{batch_prefix}.csv",
        "p21_report_folder": batch_folder / "P21 Report",
        "latest_p21_report": batch_folder / "P21 Report" / f"P21_{batch_prefix}_RUN2.xlsx",
        "mode_a_report_path": batch_folder / "TD_Validation_Report" / f"TD_Validation_Report_{batch_prefix}.xlsx",
    }


def test_main_invalid_mode() -> None:
    """Invalid mode logs error and returns without processing batches."""
    with patch.object(main, "error") as mock_error, patch.object(main, "BatchManager"):
        main.main(mode="invalid")
    mock_error.assert_called()
    assert "Invalid --mode" in mock_error.call_args[0][0]


def test_main_mode_a_success(batch_info: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mode A invokes ValidationService.run and counts success."""
    mock_batch_mgr = MagicMock()
    mock_batch_mgr.get_batches.return_value = [batch_info["batch_folder"]]
    mock_batch_mgr.get_batch_info.return_value = batch_info
    mock_batch_mgr.get_host_generator_key.return_value = "HOST-A"

    mock_validation = MagicMock()
    mock_td_validation = MagicMock()
    mock_td_report = MagicMock()
    mock_monitor = MagicMock()

    monkeypatch.setattr(main, "BatchManager", lambda **k: mock_batch_mgr)
    monkeypatch.setattr(main, "ValidationService", lambda: mock_validation)
    monkeypatch.setattr(main, "TDValidationService", lambda: mock_td_validation)
    monkeypatch.setattr(main, "TDReportService", lambda: mock_td_report)
    monkeypatch.setattr(main.PerformanceMonitor, "__call__", lambda **k: mock_monitor)
    monkeypatch.setattr(main, "pd", pd)

    with patch.object(main, "success"), patch.object(main, "info"):
        main.main(mode="A", host_generator_key="HOST-A")

    mock_validation.run.assert_called_once()
    mock_td_validation.validate.assert_not_called()


def test_main_mode_b_success(batch_info: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mode B validates rules and generates TD summary report."""
    mock_batch_mgr = MagicMock()
    mock_batch_mgr.get_batches.return_value = [batch_info["batch_folder"]]
    mock_batch_mgr.get_batch_info.return_value = batch_info
    mock_batch_mgr.get_mode_b_report_path.return_value = batch_info["batch_folder"] / "summary.xlsx"

    report_df = pd.DataFrame({"Final Status": ["PASS"]})
    mock_td_validation = MagicMock()
    mock_td_validation.validate.return_value = report_df
    mock_td_report = MagicMock()
    mock_monitor = MagicMock()

    monkeypatch.setattr(main, "BatchManager", lambda **k: mock_batch_mgr)
    monkeypatch.setattr(main, "ValidationService", MagicMock)
    monkeypatch.setattr(main, "TDValidationService", lambda: mock_td_validation)
    monkeypatch.setattr(main, "TDReportService", lambda: mock_td_report)
    monkeypatch.setattr(main.PerformanceMonitor, "__call__", lambda **k: mock_monitor)

    with patch.object(main, "success"), patch.object(main, "info"):
        main.main(mode="B", host_generator_key="HOST-A")

    mock_td_validation.validate.assert_called_once()
    mock_td_report.generate_report.assert_called_once()


def test_main_both_modes_partial_failure(batch_info: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    """When one mode fails in 'both', a warning is emitted but run continues."""
    mock_batch_mgr = MagicMock()
    mock_batch_mgr.get_batches.return_value = [batch_info["batch_folder"]]
    mock_batch_mgr.get_batch_info.return_value = batch_info
    mock_batch_mgr.get_mode_b_report_path.return_value = Path("out.xlsx")

    mock_validation = MagicMock()
    mock_validation.run.side_effect = RuntimeError("mode a failed")
    mock_td_validation = MagicMock()
    mock_td_validation.validate.return_value = pd.DataFrame({"Final Status": ["PASS"]})
    mock_monitor = MagicMock()

    monkeypatch.setattr(main, "BatchManager", lambda **k: mock_batch_mgr)
    monkeypatch.setattr(main, "ValidationService", lambda: mock_validation)
    monkeypatch.setattr(main, "TDValidationService", lambda: mock_td_validation)
    monkeypatch.setattr(main, "TDReportService", MagicMock)
    monkeypatch.setattr(main.PerformanceMonitor, "__call__", lambda **k: mock_monitor)

    with patch.object(main, "warning") as mock_warn, patch.object(main, "error"), patch.object(main, "info"):
        main.main(mode="both", host_generator_key="HOST-A")

    mock_warn.assert_called()
    assert "partially succeeded" in mock_warn.call_args[0][0]


def test_main_batch_failure_continue(
    batch_info: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CONTINUE_ON_BATCH_FAILURE=True allows subsequent batches after failure."""
    mock_batch_mgr = MagicMock()
    mock_batch_mgr.get_batches.return_value = [batch_info["batch_folder"], batch_info["batch_folder"]]
    mock_batch_mgr.get_batch_info.side_effect = RuntimeError("batch setup failed")
    mock_monitor = MagicMock()

    monkeypatch.setattr(main, "CONTINUE_ON_BATCH_FAILURE", True)
    monkeypatch.setattr(main, "BatchManager", lambda **k: mock_batch_mgr)
    monkeypatch.setattr(main, "ValidationService", MagicMock)
    monkeypatch.setattr(main, "TDValidationService", MagicMock)
    monkeypatch.setattr(main, "TDReportService", MagicMock)
    monkeypatch.setattr(main.PerformanceMonitor, "__call__", lambda **k: mock_monitor)

    with patch.object(main, "error"), patch.object(main, "info"):
        main.main(mode="A", host_generator_key="HOST-A")

    assert mock_batch_mgr.get_batch_info.call_count == 2


def test_main_batch_failure_abort(
    batch_info: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CONTINUE_ON_BATCH_FAILURE=False re-raises batch setup exceptions."""
    mock_batch_mgr = MagicMock()
    mock_batch_mgr.get_batches.return_value = [batch_info["batch_folder"]]
    mock_batch_mgr.get_batch_info.side_effect = RuntimeError("fatal")
    mock_monitor = MagicMock()

    monkeypatch.setattr(main, "CONTINUE_ON_BATCH_FAILURE", False)
    monkeypatch.setattr(main, "BatchManager", lambda **k: mock_batch_mgr)
    monkeypatch.setattr(main, "ValidationService", MagicMock)
    monkeypatch.setattr(main, "TDValidationService", MagicMock)
    monkeypatch.setattr(main, "TDReportService", MagicMock)
    monkeypatch.setattr(main.PerformanceMonitor, "__call__", lambda **k: mock_monitor)

    with patch.object(main, "error"), patch.object(main, "info"), pytest.raises(RuntimeError, match="fatal"):
        main.main(mode="A", host_generator_key="HOST-A")


def test_main_reads_working_rules_for_host_key(
    batch_info: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Host generator key is resolved from working rules when not passed."""
    mock_batch_mgr = MagicMock()
    mock_batch_mgr.get_batches.return_value = [batch_info["batch_folder"]]
    mock_batch_mgr.get_batch_info.return_value = batch_info
    mock_batch_mgr.get_host_generator_key.return_value = "RESOLVED-KEY"

    working_df = pd.DataFrame({"Batch": ["x"], "Host Generator Key": ["RESOLVED-KEY"]})
    mock_validation = MagicMock()
    mock_monitor = MagicMock()

    monkeypatch.setattr(main, "BatchManager", lambda **k: mock_batch_mgr)
    monkeypatch.setattr(main, "ValidationService", lambda: mock_validation)
    monkeypatch.setattr(main, "TDValidationService", MagicMock)
    monkeypatch.setattr(main, "TDReportService", MagicMock)
    monkeypatch.setattr(main.PerformanceMonitor, "__call__", lambda **k: mock_monitor)
    monkeypatch.setattr(main, "pd", pd)

    with patch.object(pd, "read_excel", return_value=working_df), patch.object(main, "success"), patch.object(main, "info"):
        main.main(mode="A")

    mock_batch_mgr.get_host_generator_key.assert_called_once()
