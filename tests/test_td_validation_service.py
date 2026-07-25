"""Unit tests for TDValidationService (Mode B rule validation)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from core.td_validation_service import TDValidationService


@pytest.fixture
def service() -> TDValidationService:
    """TDValidationService with a real BatchManager instance."""
    return TDValidationService()


def test_check_required_columns_success(service: TDValidationService) -> None:
    """All required columns present passes silently."""
    df = pd.DataFrame(
        {
            "Batch": ["B01"],
            "Host Generator Key": ["H"],
            "Rule ID": ["R1"],
            "Domain": ["DM"],
        }
    )
    service._check_required_columns(df, ["Batch", "Rule ID"], "Sheet")


def test_check_required_columns_missing(service: TDValidationService) -> None:
    """Missing columns raise ValueError listing the absent headers."""
    df = pd.DataFrame({"Batch": ["B01"]})
    with pytest.raises(ValueError, match="Missing columns"):
        service._check_required_columns(
            df,
            ["Batch", "Rule ID", "Domain"],
            "Batches",
        )


def test_build_remarks_all_pass(service: TDValidationService) -> None:
    """No failing checks yields the all-passed remark."""
    assert service._build_remarks(True, True, True, True, True, True) == "All validations passed"


def test_build_remarks_multiple_failures(service: TDValidationService) -> None:
    """Each failed check contributes a semicolon-separated remark."""
    remarks = service._build_remarks(False, False, True, True, True, False)
    assert "P21 Issue Summary" in remarks
    assert "P21 Rules" in remarks
    assert "Domain mismatch" in remarks


def test_check_rule_cases_found(service: TDValidationService) -> None:
    """Rule ID found in any column returns True."""
    df = pd.DataFrame({"A": ["X"], "B": ["SD0001"]})
    assert service._check_rule_cases(df, "SD0001") is True


def test_check_rule_cases_not_found(service: TDValidationService) -> None:
    """Absent rule ID returns False."""
    df = pd.DataFrame({"A": ["X"]})
    assert service._check_rule_cases(df, "MISSING") is False


def test_load_working_rules_filters(
    service: TDValidationService,
    working_rules_df: pd.DataFrame,
    batch_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Batch and host key filters reduce the working-rules frame."""
    monkeypatch.setattr(
        "core.td_validation_service.read_excel_sheet",
        lambda *_a, **_k: working_rules_df,
    )
    monkeypatch.setattr(
        "core.td_validation_service.clean_columns",
        lambda df: df,
    )
    df = service._load_working_rules(batch_name, "HOST-A", "Batches")
    assert len(df) == 2
    assert (df["Host Generator Key"] == "HOST-A").all()


def test_load_sdtmig(service: TDValidationService, monkeypatch: pytest.MonkeyPatch) -> None:
    """SDTMIG loader returns three cleaned frames."""
    frames = {
        "Study": pd.DataFrame({"Rule ID": ["R1"]}),
        "Test Case": pd.DataFrame({"Rule ID": ["R1"]}),
        "Rule Cases": pd.DataFrame({"C": ["R1"]}),
    }

    def _read(path, sheet):
        return frames[sheet]

    monkeypatch.setattr("core.td_validation_service.read_excel_sheet", _read)
    monkeypatch.setattr("core.td_validation_service.clean_columns", lambda df: df)
    study, test_case, rule_cases = service._load_sdtmig()
    assert not study.empty
    assert not test_case.empty
    assert not rule_cases.empty


def test_load_p21_report(service: TDValidationService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """P21 loader returns issue and rules frames with forward-filled Source."""
    p21 = tmp_path / "P21_B03_RUN1.xlsx"
    p21.write_bytes(b"x")
    issue = pd.DataFrame({"Source": ["DM", "DM"], "Pinnacle 21 ID": ["R1", "R1"]})
    rules = pd.DataFrame({"Pinnacle 21 ID": ["R1"]})

    def _read(path, sheet):
        return issue if "Issue" in sheet else rules

    monkeypatch.setattr("core.td_validation_service.read_excel_sheet", _read)
    monkeypatch.setattr("core.td_validation_service.clean_columns", lambda df: df)
    issue_df, rules_df = service._load_p21_report(p21)
    assert issue_df["Source"].notna().all()
    assert not rules_df.empty


def test_validate_rule_p21_not_found(
    service: TDValidationService,
    td_validation_row: pd.Series,
    sdtmig_frames: tuple,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing P21 report returns FAIL with explicit remarks."""
    study, test_case, rule_cases = sdtmig_frames
    monkeypatch.setattr(service.batch_manager, "get_latest_p21_report", lambda _b: None)
    result = service._validate_rule(td_validation_row, study, test_case, rule_cases)
    assert result["Final Status"] == "FAIL"
    assert result["Remarks"] == "P21 Report not found"


def test_validate_rule_all_pass(
    service: TDValidationService,
    td_validation_row: pd.Series,
    sdtmig_frames: tuple,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All checks passing yields PASS final status."""
    study, test_case, rule_cases = sdtmig_frames
    p21 = tmp_path / "P21.xlsx"
    p21.write_bytes(b"x")
    monkeypatch.setattr(service.batch_manager, "get_latest_p21_report", lambda _b: p21)

    issue = pd.DataFrame({"Source": ["DM"], "Pinnacle 21 ID": ["SD0001"]})
    rules = pd.DataFrame({"Pinnacle 21 ID": ["SD0001"]})

    monkeypatch.setattr(
        service,
        "_load_p21_report",
        lambda _p: (issue, rules),
    )

    result = service._validate_rule(td_validation_row, study, test_case, rule_cases)
    assert result["Final Status"] == "PASS"
    assert result["Domain Match"] == "YES"


def test_validate_rule_domain_mismatch(
    service: TDValidationService,
    td_validation_row: pd.Series,
    sdtmig_frames: tuple,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Domain mismatch fails even when rule id is present in P21."""
    study, test_case, rule_cases = sdtmig_frames
    p21 = tmp_path / "P21.xlsx"
    monkeypatch.setattr(service.batch_manager, "get_latest_p21_report", lambda _b: p21)
    issue = pd.DataFrame({"Source": ["AE"], "Pinnacle 21 ID": ["SD0001"]})
    rules = pd.DataFrame({"Pinnacle 21 ID": ["SD0001"]})
    monkeypatch.setattr(service, "_load_p21_report", lambda _p: (issue, rules))

    result = service._validate_rule(td_validation_row, study, test_case, rule_cases)
    assert result["Final Status"] == "FAIL"
    assert "Domain mismatch" in result["Remarks"]


def test_validate_full_workflow(
    service: TDValidationService,
    working_rules_df: pd.DataFrame,
    batch_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """validate() iterates working rules and returns a combined report frame."""
    filtered = working_rules_df[working_rules_df["Batch"] == batch_name].head(1)
    monkeypatch.setattr(service, "_load_working_rules", lambda *a, **k: filtered)
    monkeypatch.setattr(
        service,
        "_load_sdtmig",
        lambda: (
            pd.DataFrame({"Rule ID": ["SD0001"]}),
            pd.DataFrame({"Rule ID": ["SD0001"]}),
            pd.DataFrame({"C": ["SD0001"]}),
        ),
    )
    monkeypatch.setattr(
        service,
        "_validate_rule",
        lambda row, *_a, **_k: {"Rule ID": row["Rule ID"], "Final Status": "PASS"},
    )

    report = service.validate(batch=batch_name, host_generator_key="HOST-A")
    assert len(report) == 1
    assert report.iloc[0]["Final Status"] == "PASS"


def test_validate_wraps_exception_as_runtime_error(
    service: TDValidationService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Top-level failures are wrapped in RuntimeError for main.py handling."""
    def _raise(*_a, **_k):
        raise ValueError("bad sheet")

    monkeypatch.setattr(service, "_load_working_rules", _raise)
    with pytest.raises(RuntimeError, match="TD Validation Failed"):
        service.validate(batch="B01")
