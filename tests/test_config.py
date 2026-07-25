"""Unit tests for config constants and path definitions."""

from pathlib import Path

import config
import pytest


@pytest.mark.parametrize(
    "path_obj",
    [
        config.DATA_FOLDER,
        config.STATIC_FOLDER,
        config.LOG_FOLDER,
        config.WORKING_RULES_FILE,
        config.TEST_CASE_FILE,
    ],
)
def test_path_objects(path_obj: Path) -> None:
    """Configuration paths must be pathlib.Path instances for safe joining."""
    assert isinstance(path_obj, Path)


def test_run_mode_is_valid() -> None:
    """RUN_MODE must be one of the supported execution modes."""
    assert config.RUN_MODE in ("single", "all")


def test_validation_mode_is_valid() -> None:
    """VALIDATION_MODE must map to Mode A, B, or both."""
    assert config.VALIDATION_MODE in ("A", "B", "both")


def test_single_batch_is_string() -> None:
    """Single-batch name is a non-empty string identifier."""
    assert isinstance(config.SINGLE_BATCH, str)
    assert config.SINGLE_BATCH.strip()


@pytest.mark.parametrize(
    "name",
    [
        "Original_Data",
        "imputed",
        "P21 Report",
        "TD_Validation_Report",
        "TD_Validation_Summary",
    ],
)
def test_folder_names(name: str) -> None:
    """Folder name constants must remain stable for BatchManager."""
    assert name in (
        config.ORIGINAL_DATA_FOLDER,
        config.DIRTY_FOLDER,
        config.P21_REPORT_FOLDER,
        config.MODE_A_REPORT_FOLDER,
        config.MODE_B_REPORT_FOLDER,
    )


@pytest.mark.parametrize(
    "prefix",
    ["TD_Validation_Report", "TD_Validation_Summary"],
)
def test_report_prefixes(prefix: str) -> None:
    """Report filename prefixes must match their folder constants."""
    assert prefix in (config.MODE_A_REPORT_PREFIX, config.MODE_B_REPORT_PREFIX)


def test_log_folder_exists() -> None:
    """LOG_FOLDER is created at import time and must exist."""
    assert config.LOG_FOLDER.exists()


def test_row_index_offset() -> None:
    """Row index offset aligns audit row numbers with CSV line numbers."""
    assert config.ROW_INDEX_OFFSET == 2


def test_imputation_threshold() -> None:
    """Imputation pass threshold is expressed as a percentage."""
    assert 0 < config.IMPUTATION_MATCH_THRESHOLD <= 100


def test_sdtm_domains_is_set() -> None:
    """SDTM domain registry must be a set for O(1) membership checks."""
    assert isinstance(config.SDTM_DOMAINS, set)


def test_sdtm_domains_not_empty() -> None:
    """At least DM must be present because most tests target DM injections."""
    assert "DM" in config.SDTM_DOMAINS


@pytest.mark.parametrize("domain", ["DM", "AE", "LB", "VS", "CM", "DS"])
def test_expected_domains_exist(domain: str) -> None:
    """Core SDTM domains referenced in validation logic must be registered."""
    assert domain in config.SDTM_DOMAINS


@pytest.mark.parametrize(
    "sheet",
    ["Batches", "Issue Summary", "Rules", "Study", "Rule Cases", "Test Case"],
)
def test_sheet_names(sheet: str) -> None:
    """Workbook sheet constants must match reader/service expectations."""
    assert sheet in (
        config.WORKING_RULES_SHEET,
        config.ISSUE_SUMMARY_SHEET,
        config.P21_RULES_SHEET,
        config.STUDY_SHEET,
        config.RULE_SHEET,
        config.TEST_CASE_SHEET,
    )


def test_working_rules_file() -> None:
    """Working rules path lives under STATIC_FOLDER."""
    assert config.WORKING_RULES_FILE.parent == config.STATIC_FOLDER


def test_test_case_file() -> None:
    """SDTMIG test case path lives under STATIC_FOLDER."""
    assert config.TEST_CASE_FILE.parent == config.STATIC_FOLDER


def test_continue_on_batch_failure() -> None:
    """Batch failure flag must be boolean for main loop control flow."""
    assert isinstance(config.CONTINUE_ON_BATCH_FAILURE, bool)
