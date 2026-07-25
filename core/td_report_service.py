"""
TD Report Service

Generates the TD Validation Excel report.

Sheets:
    1. Validation_Report
    2. Summary
"""

from pathlib import Path

import pandas as pd

from core.logger import info, error


class TDReportService:
    """
    Generate TD Validation Report.
    """

    def generate_report(
        self,
        batch: str,
        report_df: pd.DataFrame,
        output_file: Path,
    ) -> Path:
        """Generate the TD validation Excel report for a batch."""
        """
        Generate TD Validation Report.

        Parameters
        ----------
        batch : str
            Batch Name.

        report_df : DataFrame
            Validation report.

        output_file : Path
            Destination report path (from BatchManager.get_mode_b_report_path).

        Returns
        -------
        Path
            Generated report path.
        """

        info("=" * 80)
        info("Generating TD Validation Report")
        info("=" * 80)

        try:

            # ----------------------------------------------------------
            # Add Serial Number
            # ----------------------------------------------------------

            report_df.insert(
                0,
                "S.No",
                range(1, len(report_df) + 1),
            )

            # ----------------------------------------------------------
            # Build Summary
            # ----------------------------------------------------------

            summary_df = self._build_summary(
                report_df,
            )

            info(f"Output Report : {output_file}")

            # ----------------------------------------------------------
            # Write Report
            # ----------------------------------------------------------

            self._write_report(
                sheets={
                    "Validation_Report": report_df,
                    "Summary": summary_df,
                },
                output_file=output_file,
            )

            info("TD Validation Report Generated Successfully.")

            return output_file

        except Exception as ex:

            error(f"Failed to generate TD Validation Report for batch {batch} : {ex}")

            raise

    # ==============================================================
    # Summary
    # ==============================================================

    def _build_summary(
        self,
        report_df: pd.DataFrame,
    ) -> pd.DataFrame:
        """Build the Summary worksheet from the validation results."""
        

        info("Preparing Summary Sheet.")

        summary = [

            [
                "Total Working Rules",
                len(report_df),
            ],

            [
                "Target Rules",
                len(report_df),
            ],

            

            [
                "Rule Missing in P21",
                (
                    report_df["P21 Issue Summary Present"]
                    == "NO"
                ).sum(),
            ],

            [
                "PASS",
                (
                    report_df["Final Status"]
                    == "PASS"
                ).sum(),
            ],

            [
                "FAIL",
                (
                    report_df["Final Status"]
                    == "FAIL"
                ).sum(),
            ],
        ]

        return pd.DataFrame(
            summary,
            columns=[
                "Metric",
                "Count",
            ],
        )

    # ==============================================================
    # Write Excel Report
    # ==============================================================

    def _write_report(
        self,
        sheets: dict[str, pd.DataFrame],
        output_file: Path,
    ) -> None:
        """Write the report sheets to an Excel workbook."""
        """
        Write all DataFrames to Excel.

        Parameters
        ----------
        sheets : dict
            Dictionary of sheet name and DataFrame.

        output_file : Path
            Output excel file.
        """

        info("Writing Excel Report.")

        output_file.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with pd.ExcelWriter(
            output_file,
            engine="openpyxl",
        ) as writer:

            for sheet_name, dataframe in sheets.items():

                dataframe.to_excel(
                    writer,
                    sheet_name=sheet_name,
                    index=False,
                )

        info("Excel Report Saved Successfully.")
