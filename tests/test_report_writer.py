"""Unit tests for ReportWriter (Mode A Excel report generation)."""

from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

from core.report_writer import ReportWriter


@pytest.fixture
def writer() -> ReportWriter:
    """ReportWriter instance for Mode A output tests."""
    return ReportWriter()


@pytest.fixture
def minimal_report_frames() -> dict[str, pd.DataFrame]:
    """Minimal DataFrames for each Mode A report sheet."""
    return {
        "rule_results": pd.DataFrame({"Rule ID": ["SD0001"], "Validation Status": ["PASS"]}),
        "imputation_results": pd.DataFrame({"Rule ID": ["SD0001"]}),
        "skipped_rules": pd.DataFrame({"Skipped Rule ID": []}),
        "batch_summary": pd.DataFrame({"Metric": ["Total Rules"], "Value": [1]}),
    }


def test_interpretation_sheet_structure(writer: ReportWriter) -> None:
    """Interpretation sheet contains documented section headings."""
    df = writer._interpretation_sheet()
    assert "Item" in df.columns
    assert "REPORT SHEETS" in df["Item"].values
    assert "VALIDATION STATUS" in df["Item"].values


def test_write_report_creates_file(
    writer: ReportWriter,
    minimal_report_frames: dict,
    tmp_path: Path,
) -> None:
    """write_report materializes an Excel file at output_path."""
    output = tmp_path / "report.xlsx"
    path = writer.write_report(
        rule_results=minimal_report_frames["rule_results"],
        imputation_results=minimal_report_frames["imputation_results"],
        skipped_rules=minimal_report_frames["skipped_rules"],
        batch_summary=minimal_report_frames["batch_summary"],
        output_path=output,
    )
    assert Path(path).exists()


def test_write_report_all_sheets_present(
    writer: ReportWriter,
    minimal_report_frames: dict,
    tmp_path: Path,
) -> None:
    """All five Mode A sheets are present in the workbook."""
    output = tmp_path / "report.xlsx"
    writer.write_report(
        rule_results=minimal_report_frames["rule_results"],
        imputation_results=minimal_report_frames["imputation_results"],
        skipped_rules=minimal_report_frames["skipped_rules"],
        batch_summary=minimal_report_frames["batch_summary"],
        output_path=output,
    )
    wb = load_workbook(output)
    assert set(wb.sheetnames) == {
        "Interpretation",
        "Rule Validation Results",
        "Imputation Results",
        "Skipped Rules",
        "Batch Summary",
    }


def test_write_report_replaces_existing_file(
    writer: ReportWriter,
    minimal_report_frames: dict,
    tmp_path: Path,
) -> None:
    """Prior report at the same path is deleted before rewrite."""
    output = tmp_path / "report.xlsx"
    output.write_bytes(b"old")
    writer.write_report(
        rule_results=minimal_report_frames["rule_results"],
        imputation_results=minimal_report_frames["imputation_results"],
        skipped_rules=minimal_report_frames["skipped_rules"],
        batch_summary=minimal_report_frames["batch_summary"],
        output_path=output,
    )
    wb = load_workbook(output)
    assert "Rule Validation Results" in wb.sheetnames


def test_write_report_creates_parent_directory(
    writer: ReportWriter,
    minimal_report_frames: dict,
    tmp_path: Path,
) -> None:
    """Parent folders are created when missing."""
    output = tmp_path / "nested" / "report.xlsx"
    writer.write_report(
        rule_results=minimal_report_frames["rule_results"],
        imputation_results=minimal_report_frames["imputation_results"],
        skipped_rules=minimal_report_frames["skipped_rules"],
        batch_summary=minimal_report_frames["batch_summary"],
        output_path=output,
    )
    assert output.parent.exists()


def test_write_report_applies_filters_and_freeze(
    writer: ReportWriter,
    minimal_report_frames: dict,
    tmp_path: Path,
) -> None:
    """Data sheets receive auto-filter and frozen header row."""
    output = tmp_path / "report.xlsx"
    writer.write_report(
        rule_results=minimal_report_frames["rule_results"],
        imputation_results=minimal_report_frames["imputation_results"],
        skipped_rules=minimal_report_frames["skipped_rules"],
        batch_summary=minimal_report_frames["batch_summary"],
        output_path=output,
    )
    wb = load_workbook(output)
    ws = wb["Rule Validation Results"]
    assert ws.auto_filter.ref is not None
    assert ws.freeze_panes == "A2"


def test_write_report_interpretation_column_widths(
    writer: ReportWriter,
    minimal_report_frames: dict,
    tmp_path: Path,
) -> None:
    """Interpretation sheet sets wide columns for readability."""
    output = tmp_path / "report.xlsx"
    writer.write_report(
        rule_results=minimal_report_frames["rule_results"],
        imputation_results=minimal_report_frames["imputation_results"],
        skipped_rules=minimal_report_frames["skipped_rules"],
        batch_summary=minimal_report_frames["batch_summary"],
        output_path=output,
    )
    wb = load_workbook(output)
    ws = wb["Interpretation"]
    assert ws.column_dimensions["A"].width == 45
    assert ws.column_dimensions["B"].width == 110


def test_write_report_returns_string_path(
    writer: ReportWriter,
    minimal_report_frames: dict,
    tmp_path: Path,
) -> None:
    """Return value is the string form of the output path."""
    output = tmp_path / "report.xlsx"
    result = writer.write_report(
        rule_results=minimal_report_frames["rule_results"],
        imputation_results=minimal_report_frames["imputation_results"],
        skipped_rules=minimal_report_frames["skipped_rules"],
        batch_summary=minimal_report_frames["batch_summary"],
        output_path=output,
    )
    assert result == str(output)
