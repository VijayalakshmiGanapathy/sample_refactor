"""Unit tests for BatchManager batch discovery and path resolution."""

from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from core.batch_manager import BatchManager


@pytest.fixture
def manager(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> BatchManager:
    """BatchManager aimed at an isolated temporary data folder."""
    monkeypatch.setattr("core.batch_manager.DATA_FOLDER", tmp_path)
    return BatchManager()


def test_constructor_defaults() -> None:
    """Defaults come from config when no overrides are supplied."""
    mgr = BatchManager()
    assert mgr.run_mode is not None
    assert mgr.single_batch is not None


def test_constructor_custom_run_mode() -> None:
    """run_mode constructor argument overrides config default."""
    mgr = BatchManager(run_mode="all")
    assert mgr.run_mode == "all"


def test_constructor_custom_batch() -> None:
    """batch constructor argument overrides SINGLE_BATCH."""
    mgr = BatchManager(batch="CUSTOM")
    assert mgr.single_batch == "CUSTOM"


def test_constructor_custom_values() -> None:
    """Both run_mode and batch can be overridden together."""
    mgr = BatchManager(run_mode="single", batch="B99")
    assert mgr.run_mode == "single"
    assert mgr.single_batch == "B99"


def test_get_batches_single_success(manager: BatchManager, batch_folder: Path) -> None:
    """Single mode returns exactly one existing batch folder."""
    manager.run_mode = "single"
    manager.single_batch = batch_folder.name
    batches = manager.get_batches()
    assert batches == [batch_folder]


def test_get_batches_single_missing(manager: BatchManager) -> None:
    """Single mode raises when the configured batch folder is absent."""
    manager.run_mode = "single"
    manager.single_batch = "NONEXISTENT"
    with pytest.raises(FileNotFoundError, match="Batch not found"):
        manager.get_batches()


def test_get_batches_all_multiple(manager: BatchManager, tmp_path: Path) -> None:
    """All mode collects every subdirectory under DATA_FOLDER."""
    (tmp_path / "B01").mkdir()
    (tmp_path / "B02").mkdir()
    manager.run_mode = "all"
    batches = manager.get_batches()
    assert len(batches) == 2


def test_get_batches_all_single_folder(manager: BatchManager, batch_folder: Path) -> None:
    """All mode includes a lone batch directory."""
    manager.run_mode = "all"
    batches = manager.get_batches()
    assert batch_folder in batches


def test_get_batches_returns_sorted(manager: BatchManager, tmp_path: Path) -> None:
    """Batch folders are returned in sorted order for deterministic runs."""
    (tmp_path / "Z_batch").mkdir()
    (tmp_path / "A_batch").mkdir()
    manager.run_mode = "all"
    names = [b.name for b in manager.get_batches()]
    assert names == sorted(names)


def test_get_batches_ignores_files(manager: BatchManager, tmp_path: Path) -> None:
    """Loose files in DATA_FOLDER must not be treated as batches."""
    (tmp_path / "readme.txt").write_text("x", encoding="utf-8")
    manager.run_mode = "all"
    assert manager.get_batches() == []


def test_get_batches_empty_directory(manager: BatchManager) -> None:
    """All mode on an empty data root returns an empty list."""
    manager.run_mode = "all"
    assert manager.get_batches() == []


def test_get_batches_case_insensitive_mode(
    manager: BatchManager,
    batch_folder: Path,
) -> None:
    """run_mode comparison is case-insensitive for 'single'."""
    manager.run_mode = "SINGLE"
    manager.single_batch = batch_folder.name
    assert manager.get_batches() == [batch_folder]


def test_get_original_data_folder_success(
    manager: BatchManager,
    batch_folder: Path,
) -> None:
    """Original data folder resolves when CSVs are present."""
    path = manager.get_original_data_folder(batch_folder)
    assert path.name == "Original_Data"


def test_get_original_data_folder_missing(manager: BatchManager, tmp_path: Path) -> None:
    """Missing Original_Data folder raises FileNotFoundError."""
    empty = tmp_path / "empty_batch"
    empty.mkdir()
    with pytest.raises(FileNotFoundError, match="Original data folder not found"):
        manager.get_original_data_folder(empty)


def test_get_original_data_folder_no_csv(
    manager: BatchManager,
    tmp_path: Path,
) -> None:
    """Original folder without CSV files is invalid."""
    batch = tmp_path / "B01"
    (batch / "Original_Data").mkdir(parents=True)
    with pytest.raises(FileNotFoundError, match="No CSV files found"):
        manager.get_original_data_folder(batch)


def test_get_original_data_folder_multiple_csv(
    manager: BatchManager,
    batch_folder: Path,
) -> None:
    """Multiple CSV files still satisfy the folder validation."""
    original = batch_folder / "Original_Data"
    (original / "AE.csv").write_text("a\n1\n", encoding="utf-8")
    assert manager.get_original_data_folder(batch_folder).exists()


def test_get_dirty_folder_success(manager: BatchManager, batch_folder: Path) -> None:
    """Dirty folder resolves when imputed CSVs exist."""
    assert manager.get_dirty_folder(batch_folder).name == "imputed"


def test_get_dirty_folder_missing(manager: BatchManager, tmp_path: Path) -> None:
    """Missing imputed folder raises FileNotFoundError."""
    batch = tmp_path / "B01"
    batch.mkdir()
    with pytest.raises(FileNotFoundError, match="Dirty folder not found"):
        manager.get_dirty_folder(batch)


def test_get_dirty_folder_no_csv(manager: BatchManager, tmp_path: Path) -> None:
    """Empty imputed folder raises when no CSVs are found."""
    batch = tmp_path / "B01"
    (batch / "imputed").mkdir(parents=True)
    with pytest.raises(FileNotFoundError, match="No CSV files found"):
        manager.get_dirty_folder(batch)


def test_get_dirty_folder_multiple_csv(
    manager: BatchManager,
    batch_folder: Path,
) -> None:
    """Multiple dirty CSV files are acceptable."""
    dirty = batch_folder / "imputed"
    (dirty / "AE.csv").write_text("a\n1\n", encoding="utf-8")
    assert manager.get_dirty_folder(batch_folder).exists()


def test_get_export_summary_path_success(
    manager: BatchManager,
    batch_folder: Path,
    batch_prefix: str,
) -> None:
    """Export summary path uses the three-letter batch prefix."""
    path = manager.get_export_summary_path(batch_folder)
    assert path.name == f"export_summary_{batch_prefix}.csv"


def test_get_export_summary_path_missing(
    manager: BatchManager,
    tmp_path: Path,
) -> None:
    """Missing export summary raises FileNotFoundError."""
    batch = tmp_path / "B01_x"
    batch.mkdir()
    with pytest.raises(FileNotFoundError, match="Export summary not found"):
        manager.get_export_summary_path(batch)


def test_get_audit_report_path_success(
    manager: BatchManager,
    batch_folder: Path,
    batch_prefix: str,
) -> None:
    """Audit report path follows export_summary naming convention."""
    path = manager.get_audit_report_path(batch_folder)
    assert path.name == f"export_audit_report_{batch_prefix}.csv"


def test_get_audit_report_path_missing(manager: BatchManager, tmp_path: Path) -> None:
    """Missing audit report raises FileNotFoundError."""
    batch = tmp_path / "B01_x"
    batch.mkdir()
    with pytest.raises(FileNotFoundError, match="Export audit report not found"):
        manager.get_audit_report_path(batch)


def test_get_p21_report_folder_created(
    manager: BatchManager,
    tmp_path: Path,
) -> None:
    """P21 folder is created on demand when missing."""
    batch = tmp_path / "B01"
    batch.mkdir()
    folder = manager.get_p21_report_folder(batch)
    assert folder.exists()


def test_get_p21_report_folder_existing(
    manager: BatchManager,
    batch_folder: Path,
) -> None:
    """Existing P21 folder is returned without error."""
    folder = manager.get_p21_report_folder(batch_folder)
    assert folder.name == "P21 Report"


def test_get_latest_p21_report_single(
    manager: BatchManager,
    batch_folder: Path,
    batch_prefix: str,
) -> None:
    """Single P21 file with RUN token is selected."""
    p21 = batch_folder / "P21 Report"
    for old in p21.glob("*.xlsx"):
        old.unlink()
    only = p21 / f"P21_{batch_prefix}_RUN5.xlsx"
    only.write_bytes(b"x")
    assert manager.get_latest_p21_report(batch_folder) == only


def test_get_latest_p21_report_highest_run(
    manager: BatchManager,
    batch_folder: Path,
    batch_prefix: str,
) -> None:
    """Highest numeric RUN suffix wins when multiple reports exist."""
    result = manager.get_latest_p21_report(batch_folder)
    assert result is not None
    assert "RUN2" in result.name


def test_get_latest_p21_report_numeric_sort(
    manager: BatchManager,
    batch_folder: Path,
    batch_prefix: str,
) -> None:
    """RUN10 must sort above RUN9 (numeric, not lexical)."""
    p21 = batch_folder / "P21 Report"
    (p21 / f"P21_{batch_prefix}_RUN9.xlsx").write_bytes(b"x")
    (p21 / f"P21_{batch_prefix}_RUN10.xlsx").write_bytes(b"x")
    result = manager.get_latest_p21_report(batch_folder)
    assert result.name.endswith("RUN10.xlsx")


def test_get_latest_p21_report_none(
    manager: BatchManager,
    tmp_path: Path,
) -> None:
    """No matching P21 files returns None."""
    batch = tmp_path / "B01"
    (batch / "P21 Report").mkdir(parents=True)
    assert manager.get_latest_p21_report(batch) is None


def test_get_latest_p21_report_invalid_run_number(
    manager: BatchManager,
    batch_folder: Path,
) -> None:
    """Non-numeric RUN suffix is skipped without crashing."""
    p21 = batch_folder / "P21 Report"
    for old in p21.glob("*.xlsx"):
        old.unlink()
    (p21 / "P21_B03_RUNabc.xlsx").write_bytes(b"x")
    assert manager.get_latest_p21_report(batch_folder) is None


def test_get_latest_p21_report_invalid_filename(
    manager: BatchManager,
    batch_folder: Path,
) -> None:
    """Files without RUN token are ignored."""
    p21 = batch_folder / "P21 Report"
    for old in p21.glob("*.xlsx"):
        old.unlink()
    (p21 / "P21_invalid.xlsx").write_bytes(b"x")
    assert manager.get_latest_p21_report(batch_folder) is None


def test_get_latest_p21_report_mixed_files(
    manager: BatchManager,
    batch_folder: Path,
    batch_prefix: str,
) -> None:
    """Valid RUN files are chosen even when invalid names coexist."""
    p21 = batch_folder / "P21 Report"
    (p21 / "notes.xlsx").write_bytes(b"x")
    result = manager.get_latest_p21_report(batch_folder)
    assert result is not None
    assert "RUN" in result.stem


def test_get_host_generator_key_success(
    manager: BatchManager,
    working_rules_df: pd.DataFrame,
    batch_name: str,
) -> None:
    """Exactly one host key for the batch is returned."""
    key = manager.get_host_generator_key(working_rules_df, batch_name)
    assert key == "HOST-A"


def test_get_host_generator_key_missing_batch(
    manager: BatchManager,
    working_rules_df: pd.DataFrame,
) -> None:
    """Unknown batch name raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError, match="No Host Generator Key"):
        manager.get_host_generator_key(working_rules_df, "UNKNOWN")


def test_get_host_generator_key_multiple_keys(
    manager: BatchManager,
    batch_name: str,
) -> None:
    """Multiple distinct keys log a warning and return None."""
    df = pd.DataFrame(
        {
            "Batch": [batch_name, batch_name],
            "Host Generator Key": ["KEY-1", "KEY-2"],
        }
    )
    with patch("core.batch_manager.warning") as mock_warn:
        result = manager.get_host_generator_key(df, batch_name)
    assert result is None
    mock_warn.assert_called_once()


def test_get_host_generator_key_duplicate_rows(
    manager: BatchManager,
    batch_name: str,
) -> None:
    """Duplicate rows with the same key still resolve to that key."""
    df = pd.DataFrame(
        {
            "Batch": [batch_name, batch_name],
            "Host Generator Key": ["SAME", "SAME"],
        }
    )
    assert manager.get_host_generator_key(df, batch_name) == "SAME"


def test_get_host_generator_key_case_insensitive(
    manager: BatchManager,
    batch_name: str,
) -> None:
    """Batch matching ignores case differences."""
    df = pd.DataFrame(
        {
            "Batch": [batch_name.upper()],
            "Host Generator Key": ["HOST-X"],
        }
    )
    assert manager.get_host_generator_key(df, batch_name.lower()) == "HOST-X"


def test_get_host_generator_key_trims_whitespace(
    manager: BatchManager,
    batch_name: str,
) -> None:
    """Whitespace around batch and key values is stripped."""
    df = pd.DataFrame(
        {
            "Batch": [f"  {batch_name}  "],
            "Host Generator Key": ["  TRIM-KEY  "],
        }
    )
    assert manager.get_host_generator_key(df, batch_name) == "TRIM-KEY"


def test_get_mode_a_report_path_creates_folder(
    manager: BatchManager,
    tmp_path: Path,
) -> None:
    """Mode A report folder is created when absent."""
    batch = tmp_path / "B01_batch"
    batch.mkdir()
    path = manager.get_mode_a_report_path(batch)
    assert path.parent.exists()


def test_get_mode_a_report_path_existing_folder(
    manager: BatchManager,
    batch_folder: Path,
    batch_prefix: str,
) -> None:
    """Mode A filename embeds prefix and configured report prefix."""
    path = manager.get_mode_a_report_path(batch_folder)
    assert path.name == f"TD_Validation_Report_{batch_prefix}.xlsx"


def test_get_mode_b_report_path_success(
    manager: BatchManager,
    batch_folder: Path,
    batch_prefix: str,
) -> None:
    """Mode B path rewrites P21 prefix to summary prefix."""
    p21 = batch_folder / "P21 Report" / f"P21_{batch_prefix}_RUN1.xlsx"
    path = manager.get_mode_b_report_path(batch_folder, p21)
    assert "TD_Validation_Summary" in path.name


def test_get_mode_b_report_path_missing_p21(
    manager: BatchManager,
    batch_folder: Path,
) -> None:
    """None P21 report cannot produce a Mode B output path."""
    with pytest.raises(FileNotFoundError, match="no P21 report found"):
        manager.get_mode_b_report_path(batch_folder, None)


def test_get_batch_info(
    manager: BatchManager,
    batch_folder: Path,
    batch_name: str,
) -> None:
    """get_batch_info aggregates all required batch metadata keys."""
    info = manager.get_batch_info(batch_folder)
    assert info["batch_name"] == batch_name
    assert info["batch_folder"] == batch_folder
    assert info["latest_p21_report"] is not None


def test_get_batch_info_calls_dependencies(
    manager: BatchManager,
    batch_folder: Path,
) -> None:
    """Each sub-resolver contributes to the returned dictionary."""
    with patch.object(manager, "get_original_data_folder", wraps=manager.get_original_data_folder) as m1, patch.object(
        manager, "get_dirty_folder", wraps=manager.get_dirty_folder
    ) as m2:
        manager.get_batch_info(batch_folder)
    m1.assert_called_once_with(batch_folder)
    m2.assert_called_once_with(batch_folder)
