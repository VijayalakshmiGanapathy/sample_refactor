from pathlib import Path

import pandas as pd

from core.logger import info


def read_csv_file(file_path: str) -> pd.DataFrame:
    """Read a CSV file and return a DataFrame."""
    path = Path(file_path)
    try:
        info(f"Reading CSV file: {path}")
        return pd.read_csv(path)
    except Exception as exc:
        raise FileNotFoundError(f"Unable to read CSV file: {path}") from exc


def read_excel_sheet(file_path: str, sheet_name: str) -> pd.DataFrame:
    """Read a specific Excel sheet and return a DataFrame."""
    path = Path(file_path)
    try:
        info(f"Reading Excel file: {path} | sheet: {sheet_name}")
        if sheet_name == "Issue Summary":
            return pd.read_excel(path, sheet_name=sheet_name, skiprows=3)

        return pd.read_excel(path, sheet_name=sheet_name)

    except ValueError as exc:
        raise ValueError(
            f"Sheet '{sheet_name}' not found in workbook: {path}"
        ) from exc
    except Exception as exc:
        raise FileNotFoundError(f"Unable to read Excel file: {path}") from exc


def clean_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Clean DataFrame column names by removing leading/trailing spaces.

    Parameters
    ----------
    df : DataFrame
        Input DataFrame.

    Returns
    -------
    DataFrame
        DataFrame with cleaned column names.
    """

    info("Cleaning DataFrame column names.")

    df.columns = (
        df.columns.astype(str)
        .str.strip()
    )

    return df
