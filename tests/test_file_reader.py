"""Unit tests for file_reader module."""

from unittest.mock import patch

import pandas as pd
import pytest

from core.file_reader import clean_columns, read_csv_file, read_excel_sheet


def test_read_csv_file_success(tmp_path) -> None:
    """Successful CSV read returns the DataFrame from pandas."""
    csv_path = tmp_path / "data.csv"
    csv_path.write_text("a,b\n1,2\n", encoding="utf-8")
    expected = pd.DataFrame({"a": [1], "b": [2]})

    with patch("core.file_reader.pd.read_csv", return_value=expected) as mock_read:
        result = read_csv_file(str(csv_path))

    mock_read.assert_called_once()
    pd.testing.assert_frame_equal(result, expected)


def test_read_csv_file_failure(tmp_path) -> None:
    """Any pandas failure is wrapped as FileNotFoundError for callers."""
    csv_path = tmp_path / "missing.csv"
    with patch("core.file_reader.pd.read_csv", side_effect=OSError("denied")):
        with pytest.raises(FileNotFoundError, match="Unable to read CSV"):
            read_csv_file(str(csv_path))


def test_read_excel_sheet_success(tmp_path) -> None:
    """Standard sheets are read without skiprows."""
    xlsx = tmp_path / "book.xlsx"
    xlsx.write_bytes(b"x")
    expected = pd.DataFrame({"Col": [1]})

    with patch("core.file_reader.pd.read_excel", return_value=expected) as mock_read:
        result = read_excel_sheet(str(xlsx), "Rules")

    mock_read.assert_called_once_with(xlsx, sheet_name="Rules")
    pd.testing.assert_frame_equal(result, expected)


def test_issue_summary_uses_skiprows(tmp_path) -> None:
    """Issue Summary sheet requires skiprows=3 per P21 export layout."""
    xlsx = tmp_path / "p21.xlsx"
    xlsx.write_bytes(b"x")

    with patch("core.file_reader.pd.read_excel", return_value=pd.DataFrame()) as mock_read:
        read_excel_sheet(str(xlsx), "Issue Summary")

    mock_read.assert_called_once_with(xlsx, sheet_name="Issue Summary", skiprows=3)


def test_read_excel_sheet_value_error(tmp_path) -> None:
    """Missing sheet names raise ValueError with sheet context."""
    xlsx = tmp_path / "book.xlsx"
    with patch(
        "core.file_reader.pd.read_excel",
        side_effect=ValueError("Worksheet not found"),
    ):
        with pytest.raises(ValueError, match="Sheet 'Missing' not found"):
            read_excel_sheet(str(xlsx), "Missing")


def test_read_excel_sheet_general_exception(tmp_path) -> None:
    """Non-ValueError failures are wrapped as FileNotFoundError."""
    xlsx = tmp_path / "book.xlsx"
    with patch("core.file_reader.pd.read_excel", side_effect=PermissionError("locked")):
        with pytest.raises(FileNotFoundError, match="Unable to read Excel"):
            read_excel_sheet(str(xlsx), "Rules")


def test_clean_columns_removes_spaces() -> None:
    """Leading/trailing spaces are stripped from column headers."""
    df = pd.DataFrame({"  AGE  ": [1], " SEX": ["M"]})
    cleaned = clean_columns(df)
    assert list(cleaned.columns) == ["AGE", "SEX"]


def test_clean_columns_already_clean() -> None:
    """Clean headers remain unchanged."""
    df = pd.DataFrame({"AGE": [1]})
    cleaned = clean_columns(df.copy())
    assert list(cleaned.columns) == ["AGE"]


def test_clean_columns_empty_dataframe() -> None:
    """Empty frames still return a DataFrame object."""
    df = pd.DataFrame()
    cleaned = clean_columns(df)
    assert isinstance(cleaned, pd.DataFrame)


def test_clean_columns_numeric_column_names() -> None:
    """Numeric headers are stringified then stripped."""
    df = pd.DataFrame({1: [1], " 2 ": [2]})
    cleaned = clean_columns(df)
    assert "1" in cleaned.columns
    assert "2" in cleaned.columns


def test_clean_columns_mixed_column_names() -> None:
    """Mixed string/numeric headers are normalized consistently."""
    df = pd.DataFrame({" Rule ID ": [1], 99: [2]})
    cleaned = clean_columns(df)
    assert "Rule ID" in cleaned.columns
    assert "99" in cleaned.columns


def test_clean_columns_returns_same_dataframe() -> None:
    """clean_columns mutates and returns the same object reference."""
    df = pd.DataFrame({" X ": [1]})
    result = clean_columns(df)
    assert result is df
