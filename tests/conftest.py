"""
Shared pytest fixtures for TD Validation Automation unit tests.

All external I/O is isolated via tmp_path or mocks so tests remain
deterministic and independent of production data paths.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest

# Stub Metric_Logger at import time so test collection can import main.py.
_mock_metric_logger_module = MagicMock()
_mock_metric_logger_module.PerformanceMonitor.return_value = MagicMock()
sys.modules.setdefault("Metric_Logger", MagicMock())
sys.modules.setdefault("Metric_Logger.metric_logger", _mock_metric_logger_module)


# ---------------------------------------------------------------------------
# Batch folder structure (tmp_path)
# ---------------------------------------------------------------------------
@pytest.fixture
def batch_name() -> str:
    """Canonical batch folder name used across fixtures."""
    return "B03_DM_arm_age_flags_p1"


@pytest.fixture
def batch_prefix(batch_name: str) -> str:
    """First three characters of the batch name (export file prefix)."""
    return batch_name[:3]


@pytest.fixture
def batch_folder(tmp_path: Path, batch_name: str, batch_prefix: str) -> Path:
    """
    Minimal valid batch directory tree for BatchManager integration tests.

    Includes original/dirty CSVs, export files, and a numbered P21 report.
    """
    root = tmp_path / batch_name
    original = root / "Original_Data"
    dirty = root / "imputed"
    p21 = root / "P21 Report"
    original.mkdir(parents=True)
    dirty.mkdir(parents=True)
    p21.mkdir(parents=True)

    dm_csv = "USUBJID,AGE,SEX\nSUBJ-001,25,M\nSUBJ-002,30,F\n"
    (original / "DM.csv").write_text(dm_csv, encoding="utf-8")
    (dirty / "DM.csv").write_text(
        "USUBJID,AGE,SEX\nSUBJ-001,99,M\nSUBJ-002,30,F\n",
        encoding="utf-8",
    )

    (root / f"export_summary_{batch_prefix}.csv").write_text(
        "rule_id,injected\nSD0001,1\n",
        encoding="utf-8",
    )
    (root / f"export_audit_report_{batch_prefix}.csv").write_text(
        "rule_id,error_id,domain,USUBJID,row_index,status,variables_modified\n",
        encoding="utf-8",
    )
    (p21 / f"P21_{batch_prefix}_RUN1.xlsx").write_bytes(b"placeholder")
    (p21 / f"P21_{batch_prefix}_RUN2.xlsx").write_bytes(b"placeholder")
    return root


# ---------------------------------------------------------------------------
# DataFrames – export / audit
# ---------------------------------------------------------------------------
@pytest.fixture
def export_summary_df() -> pd.DataFrame:
    """Export summary with one injected rule."""
    return pd.DataFrame(
        {
            "rule_id": ["SD0001", "SD0002"],
            "injected": [1, 0],
        }
    )


@pytest.fixture
def export_detail_df() -> pd.DataFrame:
    """Single audit row representing a standard value mutation."""
    variables = json.dumps({"AGE": {"original": "25", "injected": "99"}})
    return pd.DataFrame(
        {
            "rule_id": ["SD0001"],
            "error_id": ["ERR-001"],
            "domain": ["DM"],
            "USUBJID": ["SUBJ-001"],
            "row_index": [0],
            "status": ["success"],
            "primitive": ["mutate"],
            "variables_modified": [variables],
        }
    )


@pytest.fixture
def working_rules_df(batch_name: str) -> pd.DataFrame:
    """Working rules sheet rows for a single batch and host key."""
    return pd.DataFrame(
        {
            "Batch": [batch_name, batch_name, "OTHER_BATCH"],
            "Host Generator Key": ["HOST-A", "HOST-A", "HOST-B"],
            "Rule ID": ["SD0001", "SD0002", "SD9999"],
            "Domain": ["DM", "DM", "AE"],
        }
    )


@pytest.fixture
def p21_issue_df() -> pd.DataFrame:
    """P21 Issue Summary rows aligned with SD0001."""
    return pd.DataFrame(
        {
            "Source": ["DM", "DM"],
            "Pinnacle 21 ID": ["SD0001", "SD0001"],
            "Found": [1, 0],
        }
    )


@pytest.fixture
def p21_rules_df() -> pd.DataFrame:
    """P21 Rules sheet containing SD0001."""
    return pd.DataFrame({"Pinnacle 21 ID": ["SD0001", "SD0003"]})


@pytest.fixture
def test_case_sheets() -> dict[str, pd.DataFrame]:
    """SDTMIG workbook sheets used by ValidationService lookups."""
    return {
        "Study": pd.DataFrame({"Rule ID": ["SD0001"]}),
        "Test Case": pd.DataFrame({"Rule ID": ["SD0001", "SD0002"]}),
        "Rule Cases": pd.DataFrame(
            {
                "Case A": ["SD0001", "OTHER"],
                "Case B": ["X", "SD0002"],
            }
        ),
    }


@pytest.fixture
def imputation_results_df() -> pd.DataFrame:
    """Imputation comparison output for rule-level aggregation tests."""
    return pd.DataFrame(
        {
            "Rule ID": ["SD0001", "SD0001", "SD0002"],
            "Original and Dirty csv imputation match": ["Yes", "Yes", "No"],
        }
    )


@pytest.fixture
def td_validation_row(batch_name: str) -> pd.Series:
    """Single working-rule row for TDValidationService rule tests."""
    return pd.Series(
        {
            "Batch": batch_name,
            "Host Generator Key": "HOST-A",
            "Rule ID": "SD0001",
            "Domain": "DM",
        }
    )


@pytest.fixture
def sdtmig_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Study, Test Case, and Rule Cases frames for Mode B validation."""
    study = pd.DataFrame({"Rule ID": ["SD0001"]})
    test_case = pd.DataFrame({"Rule ID": ["SD0001"]})
    rule_cases = pd.DataFrame({"Col1": ["SD0001"], "Col2": ["OTHER"]})
    return study, test_case, rule_cases


@pytest.fixture
def td_report_df() -> pd.DataFrame:
    """Minimal Mode B validation report before serial-number insertion."""
    return pd.DataFrame(
        {
            "Batch": ["B03"],
            "Host Generator Key": ["HOST-A"],
            "Rule ID": ["SD0001"],
            "Expected Domain": ["DM"],
            "P21 Domain": ["DM"],
            "Domain Match": ["YES"],
            "P21 Issue Summary Present": ["YES"],
            "P21 Rules Present": ["YES"],
            "SDTMIG Study Present": ["YES"],
            "SDTMIG Test Case Present": ["YES"],
            "SDTMIG Rule Cases Present": ["YES"],
            "Final Status": ["PASS"],
            "Remarks": ["All validations passed"],
        }
    )


def write_domain_csv(
    folder: Path,
    domain: str,
    rows: list[dict] | None = None,
) -> Path:
    """
    Helper to materialize a domain CSV under *folder* for comparison tests.

    Parameters
    ----------
    folder : Path
        Target directory (original or dirty).
    domain : str
        SDTM domain code used as the file stem.
    rows : list[dict], optional
        Row dictionaries; defaults to a single DM-style row.
    """
    if rows is None:
        rows = [{"USUBJID": "SUBJ-001", "AGE": "25", "SEX": "M"}]
    df = pd.DataFrame(rows)
    path = folder / f"{domain}.csv"
    df.to_csv(path, index=False)
    return path


@pytest.fixture
def comparison_dirs(tmp_path: Path) -> tuple[Path, Path]:
    """Original and dirty folders pre-populated with matching DM CSVs."""
    original = tmp_path / "original"
    dirty = tmp_path / "dirty"
    original.mkdir()
    dirty.mkdir()
    write_domain_csv(original, "DM")
    write_domain_csv(dirty, "DM", [{"USUBJID": "SUBJ-001", "AGE": "99", "SEX": "M"}])
    return original, dirty
