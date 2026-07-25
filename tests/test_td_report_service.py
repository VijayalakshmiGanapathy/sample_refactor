"""Unit tests for TDReportService (Mode B Excel report generation)."""

from pathlib import Path

import pandas as pd
import pytest

from core.td_report_service import TDReportService


@pytest.fixture
def service() -> TDReportService:
    """Fresh report service instance."""
    return TDReportService()


def test_build_summary_counts(service: TDReportService, td_report_df: pd.DataFrame) -> None:
    """Summary aggregates totals and pass/fail counts from the report frame."""
    summary = service._build_summary(td_report_df)
    metrics = dict(zip(summary["Metric"], summary["Count"]))
    assert metrics["Total Working Rules"] == 1
    assert metrics["PASS"] == 1
    assert metrics["FAIL"] == 0


def test_build_summary_missing_p21_count(service: TDReportService) -> None:
    """Rules absent from P21 Issue Summary increment the missing counter."""
    df = pd.DataFrame(
        {
            "P21 Issue Summary Present": ["NO", "YES"],
            "Final Status": ["FAIL", "PASS"],
        }
    )
    summary = service._build_summary(df)
    missing = summary.loc[summary["Metric"] == "Rule Missing in P21", "Count"].iloc[0]
    assert missing == 1


def test_generate_report_adds_serial_number(
    service: TDReportService,
    td_report_df: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """S.No column is inserted as the first column before writing."""
    output = tmp_path / "report.xlsx"
    service.generate_report("B03", td_report_df.copy(), output)
    written = pd.read_excel(output, sheet_name="Validation_Report")
    assert written.columns[0] == "S.No"
    assert written["S.No"].tolist() == [1]


def test_generate_report_creates_workbook(
    service: TDReportService,
    td_report_df: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Both Validation_Report and Summary sheets are written."""
    output = tmp_path / "out" / "report.xlsx"
    result = service.generate_report("B03", td_report_df.copy(), output)
    assert result == output
    assert output.exists()
    xl = pd.ExcelFile(output)
    assert "Validation_Report" in xl.sheet_names
    assert "Summary" in xl.sheet_names


def test_generate_report_creates_parent_directory(
    service: TDReportService,
    td_report_df: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Nested output directories are created automatically."""
    output = tmp_path / "nested" / "dir" / "report.xlsx"
    service.generate_report("B03", td_report_df.copy(), output)
    assert output.parent.exists()


def test_generate_report_empty_dataframe(
    service: TDReportService,
    tmp_path: Path,
) -> None:
    """Empty validation results still produce a valid workbook."""
    empty = pd.DataFrame(
        columns=[
            "P21 Issue Summary Present",
            "Final Status",
        ]
    )
    output = tmp_path / "empty.xlsx"
    service.generate_report("B03", empty, output)
    summary = pd.read_excel(output, sheet_name="Summary")
    assert summary.loc[summary["Metric"] == "Total Working Rules", "Count"].iloc[0] == 0


def test_generate_report_write_failure_propagates(
    service: TDReportService,
    td_report_df: pd.DataFrame,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Excel write failures bubble up after logging."""
    output = tmp_path / "report.xlsx"

    def _fail(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(service, "_write_report", _fail)
    with pytest.raises(OSError, match="disk full"):
        service.generate_report("B03", td_report_df.copy(), output)
