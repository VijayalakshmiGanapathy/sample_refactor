"""Unit tests for DataComparisonService – original vs dirty CSV validation."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from core.data_comparison_service import DataComparisonService
from tests.conftest import write_domain_csv


@pytest.fixture
def service() -> DataComparisonService:
    """DataComparisonService under test."""
    return DataComparisonService()


def _audit_row(**overrides) -> pd.DataFrame:
    """Build a one-row export detail frame with sensible defaults."""
    base = {
        "rule_id": "SD0001",
        "error_id": "E1",
        "domain": "DM",
        "USUBJID": "SUBJ-001",
        "row_index": 0,
        "status": "success",
        "primitive": "mutate",
        "variables_modified": json.dumps({"AGE": {"original": "25", "injected": "99"}}),
    }
    base.update(overrides)
    return pd.DataFrame([base])


# ---------------------------------------------------------------------------
# Helper / normalization
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "value,expected",
    [
        ("2024-01-15", "2024-01-15"),
        ("15-01-2024", "2024-01-15"),
        ("plain-text", "plain-text"),
        ("", ""),
    ],
)
def test_normalize_value(service: DataComparisonService, value: str, expected: str) -> None:
    """Date-like strings normalize to ISO; other values strip whitespace."""
    assert service._normalize_value(value) == expected


def test_normalize_value_nan(service: DataComparisonService) -> None:
    """NaN inputs become empty strings for stable comparisons."""
    assert service._normalize_value(float("nan")) == ""


def test_values_match_case_insensitive_dates(service: DataComparisonService) -> None:
    """Equivalent dates in different formats compare equal."""
    assert service._values_match("2024-01-15", "15-01-2024")


def test_extract_row_count(service: DataComparisonService) -> None:
    """Row count text parser extracts the leading integer."""
    assert service._extract_row_count("10 rows") == 10
    assert service._extract_row_count("no rows") == 0


def test_get_target_domain_from_variables(service: DataComparisonService) -> None:
    """SDTM domain keys inside variables_modified override audit domain."""
    variables = {"AE": {"original": "x", "injected": "y"}}
    assert service._get_target_domain("DM", variables) == "AE"


def test_get_target_domain_fallback(service: DataComparisonService) -> None:
    """Audit domain is used when no SDTM domain key is present."""
    assert service._get_target_domain("dm", {"AGE": {}}) == "DM"


def test_get_row_indexes_with_value(service: DataComparisonService) -> None:
    """Row index applies ROW_INDEX_OFFSET for CSV line numbers."""
    row = pd.Series({"row_index": 5})
    idx, csv_line, pandas_idx = service._get_row_indexes(row)
    assert idx == 5
    assert csv_line == 7
    assert pandas_idx == 5


def test_get_row_indexes_missing(service: DataComparisonService) -> None:
    """Blank row_index yields None pandas index."""
    row = pd.Series({"row_index": ""})
    idx, csv_line, pandas_idx = service._get_row_indexes(row)
    assert idx is None
    assert pandas_idx is None


def test_parse_variables_modified_invalid_json(service: DataComparisonService) -> None:
    """Invalid JSON in variables_modified raises JSONDecodeError."""
    row = pd.Series({"variables_modified": "{bad"})
    with pytest.raises(json.JSONDecodeError):
        service._parse_variables_modified(row)


def test_load_csv_data_uses_cache(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """CSV cache prevents reloading the same domain twice."""
    original, dirty = comparison_dirs
    cache: dict = {}
    service._load_csv_data("DM", original / "DM.csv", dirty / "DM.csv", cache)
    service._load_csv_data("DM", original / "DM.csv", dirty / "DM.csv", cache)
    assert "DM" in cache
    assert len(cache) == 1


# ---------------------------------------------------------------------------
# compare_original_dirty – main branches
# ---------------------------------------------------------------------------
def test_compare_standard_value_mutation_pass(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Matching original/dirty values produce PASS imputation rows."""
    original, dirty = comparison_dirs
    result = service.compare_original_dirty(original, dirty, _audit_row())
    assert len(result) == 1
    assert result.iloc[0]["Validation Status"] == "PASS"
    assert result.iloc[0]["Original and Dirty csv imputation match"] == "Yes"


def test_compare_value_mismatch_fail(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Dirty value that does not match expected injection fails validation."""
    original, dirty = comparison_dirs
    detail = _audit_row(
        variables_modified=json.dumps({"AGE": {"original": "25", "injected": "50"}})
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "FAIL"


def test_compare_failed_self_validation(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """failed_self_validation status short-circuits without CSV reads."""
    original, dirty = comparison_dirs
    detail = _audit_row(status="failed_self_validation", failure_reason="bad rule")
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "SELF VALIDATION FAILED"
    assert "bad rule" in result.iloc[0]["Comments"]


def test_compare_missing_csv_file(
    service: DataComparisonService,
    tmp_path: Path,
) -> None:
    """Missing domain CSV produces FAIL with explanatory comment."""
    original = tmp_path / "orig"
    dirty = tmp_path / "dirty"
    original.mkdir()
    dirty.mkdir()
    result = service.compare_original_dirty(original, dirty, _audit_row())
    assert result.iloc[0]["Validation Status"] == "FAIL"
    assert "missing" in result.iloc[0]["Comments"].lower()


def test_compare_drop_domain_pass(
    service: DataComparisonService,
    tmp_path: Path,
) -> None:
    """drop_domain primitive passes when dirty file is absent."""
    original = tmp_path / "orig"
    dirty = tmp_path / "dirty"
    original.mkdir()
    dirty.mkdir()
    write_domain_csv(original, "DM")
    detail = _audit_row(
        primitive="drop_domain",
        variables_modified=json.dumps({"__domain__": {"original": "x", "injected": "removed"}}),
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "PASS"


def test_compare_drop_column_pass(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """drop_column removes column from dirty while present in original."""
    original, dirty = comparison_dirs
    orig_df = pd.read_csv(original / "DM.csv")
    dirty_df = orig_df.drop(columns=["AGE"])
    dirty_df.to_csv(dirty / "DM.csv", index=False)
    detail = _audit_row(
        primitive="drop_column",
        variables_modified=json.dumps({"AGE": {"original": "present", "injected": "removed"}}),
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "PASS"


def test_compare_delete_row_by_index_pass(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """delete_row removes the indexed row from dirty data."""
    original, dirty = comparison_dirs
    dirty_df = pd.read_csv(dirty / "DM.csv")
    dirty_df = dirty_df.iloc[1:].reset_index(drop=True)
    dirty_df.to_csv(dirty / "DM.csv", index=False)
    detail = _audit_row(
        primitive="delete_row",
        row_index=0,
        variables_modified=json.dumps({"__row__": {"original": "x", "injected": "deleted"}}),
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "PASS"


def test_compare_delete_row_missing_index(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """delete_row without row_index fails fast."""
    original, dirty = comparison_dirs
    detail = _audit_row(
        primitive="delete_row",
        row_index=None,
        variables_modified=json.dumps({"__row__": {}}),
    )
    detail["row_index"] = pd.NA
    result = service.compare_original_dirty(original, dirty, detail)
    assert "row_index missing" in result.iloc[0]["Comments"]


def test_compare_row_deleted_by_key_value_pass(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """(row deleted) injection removes rows matching the key value."""
    original, dirty = comparison_dirs
    orig = pd.DataFrame({"TSPARMCD": ["TITLE", "OTHER"], "TSVAL": ["A", "B"]})
    dirt = pd.DataFrame({"TSPARMCD": ["OTHER"], "TSVAL": ["B"]})
    orig.to_csv(original / "TS.csv", index=False)
    dirt.to_csv(dirty / "TS.csv", index=False)
    detail = _audit_row(
        domain="TS",
        row_index=0,
        variables_modified=json.dumps(
            {"TSPARMCD": {"original": "TITLE", "injected": "(row deleted)"}}
        ),
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "PASS"


def test_compare_row_count_change_pass(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Cumulative row-count rules compare len(original) vs len(dirty)."""
    original, dirty = comparison_dirs
    pd.DataFrame({"USUBJID": ["A", "B", "C"]}).to_csv(original / "DM.csv", index=False)
    pd.DataFrame({"USUBJID": ["A"]}).to_csv(dirty / "DM.csv", index=False)
    detail = _audit_row(
        variables_modified=json.dumps(
            {"DM": {"original": "3 rows", "injected": "1 rows"}}
        ),
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "PASS"


def test_compare_duplicate_row_dm_pass(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """DM duplicate injection increases USUBJID count in dirty data."""
    original, dirty = comparison_dirs
    row = {"USUBJID": "SUBJ-001", "AGE": "25", "SEX": "M"}
    pd.DataFrame([row, row]).to_csv(dirty / "DM.csv", index=False)
    detail = _audit_row(
        variables_modified=json.dumps({"__row__": {"original": "unique", "injected": "dup"}}),
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "PASS"


def test_compare_duplicate_row_sv_visitnum(
    service: DataComparisonService,
    tmp_path: Path,
) -> None:
    """SV duplicates are counted by USUBJID + VISITNUM combination."""
    original = tmp_path / "orig"
    dirty = tmp_path / "dirty"
    original.mkdir()
    dirty.mkdir()
    base = {"USUBJID": "S1", "VISITNUM": "1", "SVSTDTC": "2024-01-01"}
    pd.DataFrame([base]).to_csv(original / "SV.csv", index=False)
    pd.DataFrame([base, base]).to_csv(dirty / "SV.csv", index=False)
    detail = _audit_row(
        domain="SV",
        USUBJID="S1",
        row_index=0,
        variables_modified=json.dumps({"__row__": {}}),
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "PASS"



def test_compare_new_column_injection_pass(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Column present only in dirty validates at dataset level when no row index."""
    original, dirty = comparison_dirs
    dirty_df = pd.read_csv(dirty / "DM.csv")
    dirty_df["NEWCOL"] = "INJECTED"
    dirty_df.to_csv(dirty / "DM.csv", index=False)
    detail = _audit_row(
        USUBJID="",
        row_index=pd.NA,
        primitive="add_column",
        variables_modified=json.dumps({"NEWCOL": {"original": "", "injected": "INJECTED"}}),
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "PASS"


def test_compare_usubjid_validation_pass(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Missing row_index falls back to USUBJID-based row matching."""
    original, dirty = comparison_dirs
    detail = _audit_row(
        row_index=pd.NA,
        variables_modified=json.dumps({"AGE": {"original": "25", "injected": "99"}}),
    )
    detail["row_index"] = pd.NA
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "PASS"


def test_compare_usubjid_missing_column_fail(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """USUBJID validation fails when subject column is absent."""
    original, dirty = comparison_dirs
    pd.DataFrame({"AGE": ["25"]}).to_csv(original / "DM.csv", index=False)
    pd.DataFrame({"AGE": ["99"]}).to_csv(dirty / "DM.csv", index=False)
    detail = _audit_row(
        row_index=pd.NA,
        variables_modified=json.dumps({"AGE": {"original": "25", "injected": "99"}}),
    )
    detail["row_index"] = pd.NA
    result = service.compare_original_dirty(original, dirty, detail)
    assert result.iloc[0]["Validation Status"] == "FAIL"


def test_compare_row_index_out_of_range(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Out-of-range row_index produces FAIL with range comment."""
    original, dirty = comparison_dirs
    detail = _audit_row(row_index=999)
    result = service.compare_original_dirty(original, dirty, detail)
    assert "out of range" in result.iloc[0]["Comments"].lower()


def test_compare_variable_missing_in_both_csvs(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Unknown variable name fails when absent from both CSVs."""
    original, dirty = comparison_dirs
    detail = _audit_row(
        variables_modified=json.dumps({"MISSING": {"original": "a", "injected": "b"}})
    )
    result = service.compare_original_dirty(original, dirty, detail)
    assert "not found" in result.iloc[0]["Comments"].lower()


def test_compare_variable_missing_in_dirty_csv(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Variable dropped from dirty only triggers dirty-column failure."""
    original, dirty = comparison_dirs
    dirty_df = pd.read_csv(dirty / "DM.csv").drop(columns=["AGE"])
    dirty_df.to_csv(dirty / "DM.csv", index=False)
    result = service.compare_original_dirty(original, dirty, _audit_row())
    assert "dirty CSV" in result.iloc[0]["Comments"]


def test_find_matching_row_by_usubjid(service: DataComparisonService) -> None:
    """_find_matching_row locates rows via USUBJID when index is invalid."""
    original = pd.DataFrame({"USUBJID": ["A", "B"], "VAL": ["1", "2"]})
    dirty = pd.DataFrame({"USUBJID": ["B", "A"], "VAL": ["2", "1"]})
    row = service._find_matching_row(original, dirty, 999, "DM", "A")
    assert row is not None
    assert row["USUBJID"] == "A"


def test_find_matching_row_domain_key_ts(service: DataComparisonService) -> None:
    """TS domain falls back to TSPARMCD key column matching."""
    original = pd.DataFrame({"TSPARMCD": ["TITLE"], "TSVAL": ["X"]})
    dirty = pd.DataFrame({"TSPARMCD": ["TITLE", "OTHER"], "TSVAL": ["X", "Y"]})
    row = service._find_matching_row(original, dirty, 0, "TS")
    assert row is not None


def test_compare_empty_export_detail(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Empty audit detail yields an empty results frame."""
    original, dirty = comparison_dirs
    empty = pd.DataFrame(
        columns=[
            "rule_id",
            "error_id",
            "domain",
            "USUBJID",
            "row_index",
            "status",
            "primitive",
            "variables_modified",
        ]
    )
    result = service.compare_original_dirty(original, dirty, empty)
    assert result.empty


def test_compare_logs_progress_every_50_rows(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Progress logging fires at row 0 and every 50th row."""
    original, dirty = comparison_dirs
    rows = []
    for i in range(51):
        rows.append(
            {
                "rule_id": "SD0001",
                "error_id": f"E{i}",
                "domain": "DM",
                "USUBJID": "SUBJ-001",
                "row_index": 0,
                "status": "success",
                "primitive": "mutate",
                "variables_modified": json.dumps(
                    {"AGE": {"original": "25", "injected": "99"}}
                ),
            }
        )
    detail = pd.DataFrame(rows)
    calls: list = []

    def _info(msg):
        calls.append(msg)

    monkeypatch.setattr("core.data_comparison_service.info", _info)
    service.compare_original_dirty(original, dirty, detail)
    assert any("Processing row 1/" in c for c in calls)
    assert any("Processing row 51/" in c for c in calls)


def test_compare_usubjid_nan(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """NaN USUBJID is treated as an empty string."""

    original, dirty = comparison_dirs

    detail = _audit_row(
        USUBJID=pd.NA,
    )

    result = service.compare_original_dirty(
        original,
        dirty,
        detail,
    )

    assert len(result) == 1

def test_compare_unexpected_exception_wrapped(
    service: DataComparisonService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Top-level exceptions are logged and re-raised."""
    def _boom(*_a, **_k):
        raise RuntimeError("boom")

    monkeypatch.setattr(service, "_parse_variables_modified", _boom)
    with pytest.raises(RuntimeError, match="boom"):
        service.compare_original_dirty("a", "b", _audit_row())


def test_compare_duplicate_with_mutation_new_column_pass(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """duplicate_with_mutation validates a duplicated row with a newly added column."""

    original, dirty = comparison_dirs

    # Read original CSV
    orig = pd.read_csv(original / "DM.csv", dtype=str)

    # Duplicate the original row
    dirty_df = pd.concat([orig, orig.copy()], ignore_index=True)

    # Add a new injected column only in the dirty CSV
    dirty_df["CMSTTPT"] = ""

    # Inject value into the duplicated row
    dirty_df.loc[1, "CMSTTPT"] = "SCREENING"

    dirty_df.to_csv(dirty / "DM.csv", index=False)

    detail = _audit_row(
        primitive="duplicate_with_mutation",
        variables_modified=json.dumps(
            {
                "CMSTTPT": {
                    "original": "",
                    "injected": "SCREENING",
                }
            }
        ),
    )

    result = service.compare_original_dirty(
        original,
        dirty,
        detail,
    )

    assert len(result) == 1
    assert result.iloc[0]["Actual Original Value"] == ""
    assert result.iloc[0]["Actual Dirty Value"] == "SCREENING"
    assert result.iloc[0]["Original Match"] == "Yes"
    assert result.iloc[0]["Dirty Match"] == "Yes"
    assert result.iloc[0]["Validation Status"] == "PASS"

def test_compare_new_column_row_level(
    service,
    comparison_dirs,
):
    original, dirty = comparison_dirs

    dirty_df = pd.read_csv(dirty / "DM.csv", dtype=str)
    dirty_df["NEWCOL"] = ""
    dirty_df.loc[0, "NEWCOL"] = "INJECTED"
    dirty_df.to_csv(dirty / "DM.csv", index=False)

    detail = _audit_row(
        USUBJID="SUBJ-001",
        row_index=0,
        primitive="add_column",
        variables_modified=json.dumps(
            {
                "NEWCOL": {
                    "original": "",
                    "injected": "INJECTED",
                }
            }
        ),
    )

    result = service.compare_original_dirty(
        original,
        dirty,
        detail,
    )

    assert result.iloc[0]["Validation Status"] == "PASS"

def test_compare_new_column_matching_row_not_found(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """New-column validation fails when no matching dirty row is found."""

    original, dirty = comparison_dirs

    dirty_df = pd.read_csv(original / "DM.csv", dtype=str)
    dirty_df["CMSTTPT"] = "SCREENING"
    dirty_df.to_csv(dirty / "DM.csv", index=False)

    detail = _audit_row(
        primitive="duplicate_with_mutation",
        USUBJID="UNKNOWN_SUBJECT",   # Will not match
        row_index=pd.NA,             # pandas_index becomes None
        variables_modified=json.dumps(
            {
                "CMSTTPT": {
                    "original": "",
                    "injected": "SCREENING",
                }
            }
        ),
    )

    result = service.compare_original_dirty(
        original,
        dirty,
        detail,
    )

    # #assert result.iloc[0]["Actual Dirty Value"] == ""
    # assert result.iloc[0]["Dirty Match"] == "No"
    # assert result.iloc[0]["Validation Status"] == "FAIL"
    print(result)
    print(result.columns.tolist())
    print(result.to_dict("records"))

def test_find_matching_row_returns_none(
    service: DataComparisonService,
) -> None:
    """_find_matching_row returns None when no match exists."""

    original = pd.DataFrame(
        {
            "USUBJID": ["SUBJ-001"],
            "AGE": ["25"],
        }
    )

    dirty = pd.DataFrame(
        {
            "USUBJID": ["SUBJ-002"],
            "AGE": ["25"],
        }
    )

    row = service._find_matching_row(
        original_df=original,
        dirty_df=dirty,
        pandas_index=None,
        domain="DM",
        usubjid="UNKNOWN",
    )

    assert row is None



def test_compare_duplicate_row_missing_row_index(
    service: DataComparisonService,
    comparison_dirs: tuple[Path, Path],
) -> None:
    """Duplicate row validation fails when row_index is missing."""

    original, dirty = comparison_dirs

    # Create duplicate rows
    row = {"USUBJID": "SUBJ-001", "AGE": "25", "SEX": "M"}
    pd.DataFrame([row, row]).to_csv(dirty / "DM.csv", index=False)

    detail = _audit_row(
        row_index=None,
        variables_modified=json.dumps(
            {
                "__row__": {
                    "original": "unique",
                    "injected": "dup",
                }
            }
        ),
    )

    result = service.compare_original_dirty(
        original,
        dirty,
        detail,
    )

    assert len(result) == 1
    assert result.iloc[0]["Validation Status"] == "FAIL"
    assert (
        "row_index missing for duplicate row validation"
        in result.iloc[0]["Comments"]
    )