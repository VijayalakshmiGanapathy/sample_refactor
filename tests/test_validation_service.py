"""Unit tests for ValidationService (Mode A orchestration)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from core.validation_service import ValidationService


@pytest.fixture
def service() -> ValidationService:
    """ValidationService with real helper methods."""
    return ValidationService()


@pytest.fixture
def rule_context(
    export_summary_df: pd.DataFrame,
    export_detail_df: pd.DataFrame,
    p21_issue_df: pd.DataFrame,
    p21_rules_df: pd.DataFrame,
    working_rules_df: pd.DataFrame,
    test_case_sheets: dict,
    imputation_results_df: pd.DataFrame,
    batch_name: str,
) -> dict:
    """Shared kwargs for _build_rule_results and related helpers."""
    return {
        "batch_name": batch_name,
        "host_generator_key": "HOST-A",
        "export_summary_df": export_summary_df,
        "export_detail_df": export_detail_df,
        "p21_issue_df": p21_issue_df,
        "p21_rules_df": p21_rules_df,
        "working_rules_df": working_rules_df[
            working_rules_df["Batch"] == batch_name
        ],
        "test_case_sheets": test_case_sheets,
        "imputation_results": imputation_results_df,
    }


def test_is_rule_skipped(service: ValidationService) -> None:
    """Skipped rules are identified via set membership."""
    assert service._is_rule_skipped("SD0002", {"SD0002"}) == "Yes"
    assert service._is_rule_skipped("SD0001", {"SD0002"}) == "No"


def test_filter_export_detail_by_rule(
    service: ValidationService,
    export_detail_df: pd.DataFrame,
) -> None:
    """Audit detail filter matches rule_id exactly after strip."""
    rows = service._filter_export_detail_by_rule(export_detail_df, "SD0001")
    assert len(rows) == 1


def test_filter_p21_issue_by_rule(
    service: ValidationService,
    p21_issue_df: pd.DataFrame,
) -> None:
    """P21 issue filter is case-insensitive on rule id."""
    rows = service._filter_p21_issue_by_rule(p21_issue_df, "sd0001")
    assert len(rows) == 2


def test_is_rule_in_export_summary_injected(
    service: ValidationService,
    export_summary_df: pd.DataFrame,
) -> None:
    """Positive injected count yields Yes."""
    assert service._is_rule_in_export_summary(export_summary_df, "SD0001") == "Yes"


def test_is_rule_in_export_summary_not_injected(
    service: ValidationService,
    export_summary_df: pd.DataFrame,
) -> None:
    """Zero injected count yields No even when row exists."""
    assert service._is_rule_in_export_summary(export_summary_df, "SD0002") == "No"


def test_is_rule_in_export_summary_missing(
    service: ValidationService,
    export_summary_df: pd.DataFrame,
) -> None:
    """Unknown rule id returns No."""
    assert service._is_rule_in_export_summary(export_summary_df, "MISSING") == "No"


def test_get_p21_actual_count_with_found(
    service: ValidationService,
    p21_issue_df: pd.DataFrame,
) -> None:
    """Found column values are summed when present."""
    rows = service._filter_p21_issue_by_rule(p21_issue_df, "SD0001")
    assert service._get_p21_actual_count(rows) == 1


def test_get_p21_actual_count_without_found_column(
    service: ValidationService,
) -> None:
    """Row count fallback applies when Found column is absent."""
    df = pd.DataFrame({"Pinnacle 21 ID": ["A", "A"]})
    assert service._get_p21_actual_count(df) == 2


def test_get_p21_actual_count_empty(service: ValidationService) -> None:
    """Empty issue rows return zero actual count."""
    assert service._get_p21_actual_count(pd.DataFrame()) == 0


def test_domain_match_yes(service: ValidationService, export_detail_df: pd.DataFrame) -> None:
    """Intersecting domains between audit and P21 yield Yes."""
    p21 = pd.DataFrame({"Source": ["DM"], "Pinnacle 21 ID": ["SD0001"]})
    assert service._domain_match(export_detail_df, p21) == "Yes"


def test_domain_match_no_empty_p21(
    service: ValidationService,
    export_detail_df: pd.DataFrame,
) -> None:
    """Empty P21 rows cannot match domains."""
    assert service._domain_match(export_detail_df, pd.DataFrame()) == "No"


def test_exists_in_test_sheet_yes(
    service: ValidationService,
    test_case_sheets: dict,
) -> None:
    """Rule present in Study sheet returns Yes."""
    assert service._exists_in_test_sheet(test_case_sheets, "Study", "SD0001") == "Yes"


def test_exists_in_test_sheet_missing_column(
    service: ValidationService,
) -> None:
    """Sheets without Rule ID column report the missing column state."""
    sheets = {"Study Sheet": pd.DataFrame({"Other": [1]})}
    assert service._exists_in_test_sheet(sheets, "Study", "SD0001") == "Rule ID Column Missing"


def test_exists_in_test_sheet_not_found(
    service: ValidationService,
    test_case_sheets: dict,
) -> None:
    """Unknown sheet name returns Sheet Not Found."""
    assert service._exists_in_test_sheet(test_case_sheets, "Missing", "SD0001") == "Sheet Not Found"


def test_exists_in_rule_cases_sheet_yes(
    service: ValidationService,
    test_case_sheets: dict,
) -> None:
    """Rule ID found in any Rule Cases column returns Yes."""
    assert service._exists_in_rule_cases_sheet(test_case_sheets, "SD0002") == "Yes"


def test_exists_in_rule_cases_sheet_missing_sheet(service: ValidationService) -> None:
    """Absent Rule Cases sheet returns Sheet Not Found."""
    assert service._exists_in_rule_cases_sheet({}, "SD0001") == "Sheet Not Found"


def test_safe_first_value(service: ValidationService, export_detail_df: pd.DataFrame) -> None:
    """First non-null domain value is returned."""
    assert service._safe_first_value(export_detail_df, "domain") == "DM"


def test_safe_first_value_missing_column(service: ValidationService) -> None:
    """Missing column returns empty string."""
    assert service._safe_first_value(pd.DataFrame(), "domain") == ""


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        ({"rule_skipped": True}, "SKIPPED"),
        ({"detail_available": False, "rule_skipped": False}, "MANUAL REVIEW - Injection detail missing"),
        ({"imputation_match": False, "detail_available": True, "rule_skipped": False}, "FAIL - Imputation mismatch"),
        (
            {
                "detail_available": True,
                "imputation_match": True,
                "rule_present_in_issue": False,
                "rule_skipped": False,
            },
            "FAIL - Missing in P21 Issue Summary",
        ),
        (
            {
                "detail_available": True,
                "imputation_match": True,
                "rule_present_in_issue": True,
                "domain_match": "No",
                "rule_skipped": False,
            },
            "FAIL - Domain mismatch",
        ),
        (
            {
                "detail_available": True,
                "imputation_match": True,
                "rule_present_in_issue": True,
                "domain_match": "Yes",
                "rule_skipped": False,
            },
            "PASS",
        ),
    ],
)
def test_status(service: ValidationService, kwargs: dict, expected: str) -> None:
    """Validation status reflects the first failing check in priority order."""
    base = {
        "detail_available": True,
        "rule_present_in_issue": True,
        "domain_match": "Yes",
        "imputation_match": True,
        "rule_skipped": False,
    }
    base.update(kwargs)
    assert service._status(**base) == expected


def test_comments_skipped(service: ValidationService) -> None:
    """Skipped rules get a dedicated comment without aggregating other issues."""
    assert "skipped" in service._comments(rule_skipped=True, rule_in_batch=True, detail_available=True, rule_present_in_issue=True, rule_present_in_rules=True, count_match=True).lower()


def test_comments_success(service: ValidationService) -> None:
    """All checks passing yields a success comment."""
    text = service._comments(
        rule_skipped=False,
        rule_in_batch=True,
        detail_available=True,
        rule_present_in_issue=True,
        rule_present_in_rules=True,
        count_match=True,
    )
    assert "successful" in text.lower()


def test_build_rule_results_pass(
    service: ValidationService,
    rule_context: dict,
) -> None:
    """End-to-end rule row includes PASS when all signals align."""
    df = service._build_rule_results(**rule_context)
    sd0001 = df[df["Rule ID"] == "SD0001"].iloc[0]
    assert sd0001["Validation Status"] == "PASS"


def test_build_rule_results_skipped_rule(
    service: ValidationService,
    rule_context: dict,
) -> None:
    """Rules absent from export summary are marked SKIPPED."""
    # SD0002 must not appear in export summary to be treated as skipped.
    rule_context["export_summary_df"] = rule_context["export_summary_df"][
        rule_context["export_summary_df"]["rule_id"] == "SD0001"
    ]
    df = service._build_rule_results(**rule_context)
    sd0002 = df[df["Rule ID"] == "SD0002"].iloc[0]
    assert sd0002["Rule Skipped"] == "Yes"
    assert sd0002["Validation Status"] == "SKIPPED"


def test_build_skipped_rules(
    service: ValidationService,
    rule_context: dict,
) -> None:
    """Skipped rules sheet lists SD0002 with skipped status."""
    rule_context["export_summary_df"] = rule_context["export_summary_df"][
        rule_context["export_summary_df"]["rule_id"] == "SD0001"
    ]
    skipped = service._build_skipped_rules(
        batch_name=rule_context["batch_name"],
        host_generator_key=rule_context["host_generator_key"],
        working_rules_df=rule_context["working_rules_df"],
        export_summary_df=rule_context["export_summary_df"],
        p21_issue_df=rule_context["p21_issue_df"],
        p21_rules_df=rule_context["p21_rules_df"],
        test_case_sheets=rule_context["test_case_sheets"],
    )
    assert "SD0002" in skipped["Skipped Rule ID"].values
    assert (skipped["Validation Status"] == "Skipped in Error Imputation").any()


def test_build_batch_summary(
    service: ValidationService,
    rule_context: dict,
) -> None:
    """Batch summary aggregates counts from rule results."""
    rules = service._build_rule_results(**rule_context)
    summary = service._build_batch_summary(
        batch_name=rule_context["batch_name"],
        host_generator_key=rule_context["host_generator_key"],
        rule_results=rules,
    )
    metrics = dict(zip(summary["Metric"], summary["Value"]))
    assert metrics["Total Rules"] == 2
    assert "Pass Percentage" in metrics


def test_extract_rule_ids(
    service: ValidationService,
    export_summary_df: pd.DataFrame,
) -> None:
    """Rule IDs are extracted sorted and de-duplicated."""
    assert service._extract_rule_ids(export_summary_df) == ["SD0001", "SD0002"]


def test_run_success(
    service: ValidationService,
    tmp_path: Path,
    batch_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Full run delegates to comparison and report writer."""
    output = tmp_path / "report.xlsx"
    imputation = pd.DataFrame({"Rule ID": ["SD0001"], "Original and Dirty csv imputation match": ["Yes"]})

    monkeypatch.setattr(
        "core.validation_service.read_csv_file",
        lambda p: pd.DataFrame({"rule_id": ["SD0001"], "injected": [1], "domain": ["DM"]}),
    )
    monkeypatch.setattr(
        "core.validation_service.read_excel_sheet",
        lambda p, s: pd.DataFrame(
            {
                "Source": ["DM"],
                "Pinnacle 21 ID": ["SD0001"],
                "Found": [1],
            }
        ),
    )
    monkeypatch.setattr(
        "core.validation_service.pd.read_excel",
        lambda *a, **k: pd.DataFrame(
            {
                "Batch": [batch_name],
                "Host Generator Key": ["HOST-A"],
                "Rule ID": ["SD0001"],
            }
        )
        if k.get("sheet_name") != None
        else {"Study": pd.DataFrame({"Rule ID": ["SD0001"]})},
    )

    with patch.object(service.data_comparison_service, "compare_original_dirty", return_value=imputation), patch.object(
        service.report_writer, "write_report", return_value=str(output)
    ) as mock_write:
        result = service.run(
            batch_folder=tmp_path,
            batch_name=batch_name,
            host_generator_key="HOST-A",
            working_rules_sheet="Batches",
            original_data_folder=tmp_path,
            dirty_folder=tmp_path,
            export_summary_path=tmp_path / "summary.csv",
            audit_report_path=tmp_path / "audit.csv",
            p21_report_path=tmp_path / "p21.xlsx",
            output_path=output,
        )

    assert result == str(output)
    mock_write.assert_called_once()


def test_run_host_generator_key_none_filter(
    service: ValidationService,
    tmp_path: Path,
    batch_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """None host key keeps all batch rows without key filter."""
    imputation = pd.DataFrame({"Rule ID": [], "Original and Dirty csv imputation match": []})
    working = pd.DataFrame(
        {
            "Batch": [batch_name, batch_name],
            "Host Generator Key": ["K1", "K2"],
            "Rule ID": ["SD0001", "SD0003"],
        }
    )

    monkeypatch.setattr(
        "core.validation_service.read_csv_file",
        lambda p: pd.DataFrame(
            {
                "rule_id": ["SD0001"],
                "injected": [1],
                "domain": ["DM"],
            }
        ),
    )
    monkeypatch.setattr(
        "core.validation_service.read_excel_sheet",
        lambda p, s: pd.DataFrame({"Source": ["DM"], "Pinnacle 21 ID": ["SD0001"], "Found": [1]}),
    )

    def _read_excel(path, sheet_name=None, **kwargs):
        if sheet_name is None:
            return {"Study": pd.DataFrame({"Rule ID": ["SD0001"]})}
        return working

    monkeypatch.setattr("core.validation_service.pd.read_excel", _read_excel)

    with patch.object(service.data_comparison_service, "compare_original_dirty", return_value=imputation), patch.object(
        service.report_writer, "write_report", return_value="out.xlsx"
    ):
        service.run(
            batch_folder=tmp_path,
            batch_name=batch_name,
            host_generator_key=None,
            working_rules_sheet="Batches",
            original_data_folder=tmp_path,
            dirty_folder=tmp_path,
            export_summary_path=tmp_path / "s.csv",
            audit_report_path=tmp_path / "a.csv",
            p21_report_path=tmp_path / "p.xlsx",
            output_path=tmp_path / "o.xlsx",
        )


def test_run_failure_reraises(
    service: ValidationService,
    tmp_path: Path,
    batch_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exceptions during run are logged and re-raised."""
    def _missing(_path):
        raise FileNotFoundError("missing")

    monkeypatch.setattr("core.validation_service.read_csv_file", _missing)
    with pytest.raises(FileNotFoundError):
        service.run(
            batch_folder=tmp_path,
            batch_name=batch_name,
            host_generator_key="HOST-A",
            working_rules_sheet="Batches",
            original_data_folder=tmp_path,
            dirty_folder=tmp_path,
            export_summary_path=tmp_path / "s.csv",
            audit_report_path=tmp_path / "a.csv",
            p21_report_path=tmp_path / "p.xlsx",
            output_path=tmp_path / "o.xlsx",
        )
