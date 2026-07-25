from pathlib import Path

from openpyxl.styles import (
    Font,
    PatternFill,
    Border,
    Side,
    Alignment,
)

from openpyxl.utils import get_column_letter


import pandas as pd


class ReportWriter:
    """Generate the Mode A Excel report with batch-wise replace logic.

    Deletes any existing report at ``output_path`` and writes a fresh one
    (no append logic - each run fully replaces the prior report).
    """

    def write_report(
        self,
        rule_results: pd.DataFrame,
        imputation_results: pd.DataFrame,
        skipped_rules: pd.DataFrame,
        batch_summary: pd.DataFrame,
        output_path: Path,
    ) -> str:
        """Write the validation workbook to Excel with the required report sheets."""

        # Create folder if it doesn't exist
        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        # Delete old validation report
        if output_path.exists():
            output_path.unlink()

        sheets_data = {
            "Interpretation": self._interpretation_sheet(),
            "Rule Validation Results": rule_results,
            "Imputation Results": imputation_results,
            "Skipped Rules": skipped_rules,
            "Batch Summary": batch_summary,
        }

        with pd.ExcelWriter(
            output_path,
            engine="openpyxl",
        ) as writer:

            for sheet_name, df in sheets_data.items():

                df.to_excel(
                    writer,
                    sheet_name=sheet_name,
                    index=False,
                )

                worksheet = writer.sheets[sheet_name]

                if sheet_name == "Interpretation":

                    # Column Width
                    worksheet.column_dimensions["A"].width = 45
                    worksheet.column_dimensions["B"].width = 110

                    # Styles
                    title_fill = PatternFill(
                        fill_type="solid",
                        fgColor="1F4E78",
                    )

                    section_fill = PatternFill(
                        fill_type="solid",
                        fgColor="D9EAD3",
                    )

                    header_fill = PatternFill(
                        fill_type="solid",
                        fgColor="D9D9D9",
                    )

                    thin = Side(
                        style="thin",
                        color="000000",
                    )

                    border = Border(
                        left=thin,
                        right=thin,
                        top=thin,
                        bottom=thin,
                    )

                    # Format every row
                    for row in worksheet.iter_rows():

                        cell_a = row[0]
                        cell_b = row[1]

                        cell_a.alignment = Alignment(
                            vertical="top",
                            wrap_text=True,
                        )

                        cell_b.alignment = Alignment(
                            vertical="top",
                            wrap_text=True,
                        )

                        cell_a.border = border
                        cell_b.border = border

                        value = str(cell_a.value).strip().upper()

                        # Section Heading
                        section_titles = {
                            "REPORT SHEETS",
                            "RULE VALIDATION RESULTS",
                            "IMPUTATION RESULTS",
                            "SKIPPED RULES",
                            "BATCH SUMMARY",
                            "VALIDATION STATUS",
                        }

                        if value in section_titles:
    
                            cell_a.font = Font(
                                bold=True,
                                size=13,
                            )

                            cell_b.font = Font(
                                bold=True,
                                size=13,
                            )

                            cell_a.fill = section_fill
                            cell_b.fill = section_fill

                            # Table Header
                        elif cell_a.value in (
                            "Sheet Name",
                            "Column Name",
                            "Metric",
                            "Status",
                        ):

                            cell_a.font = Font(bold=True)
                            cell_b.font = Font(bold=True)

                            cell_a.fill = header_fill
                            cell_b.fill = header_fill
                else:
                    # Add filters
                    worksheet.auto_filter.ref = worksheet.dimensions

                    # Freeze only the header row
                    worksheet.freeze_panes = "A2"


                    # Auto-fit column widths
                    for column_cells in worksheet.columns:
                        max_length = 0
                        column_letter = get_column_letter(column_cells[0].column)

                        for cell in column_cells:
                            try:
                                if cell.value is not None:
                                    max_length = max(max_length, len(str(cell.value)))
                            except Exception:
                                pass

                        # Add a little padding
                        adjusted_width = max_length + 2

                        # Optional: Limit the maximum width
                        adjusted_width = min(adjusted_width, 50)

                        worksheet.column_dimensions[column_letter].width = adjusted_width
                    
               

               
        return str(output_path)

    

    def _interpretation_sheet(self) -> pd.DataFrame:
        """Create Interpretation sheet."""

        rows = []

        # ==========================================================
        # Report Sheets
        # ==========================================================
        

        rows.append(["REPORT SHEETS", ""])
        rows.append(["Sheet Name", "Description"])

        rows.append([
            "Rule Validation Results",
            "Contains the complete validation results for each Rule ID after comparing the Working Rules, Export Summary, Audit Report, P21 Validation Report and SDTMIG Rule Test Case workbook.",
        ])

        rows.append([
            "Imputation Results",
            "Contains the detailed comparison between Original CSV and Dirty CSV values for every injected record.",
        ])

        rows.append([
            "Skipped Rules",
            "Lists Rule IDs that are present in the Working Rules sheet but not found in the Export Summary.",
        ])

        rows.append([
            "Batch Summary",
            "Provides the overall validation statistics and summary for the processed batch.",
        ])

        rows.append(["", ""])

        # ==========================================================
        # Rule Validation Results
        # ==========================================================

        rows.append(["RULE VALIDATION RESULTS", ""])
        rows.append(["Column Name", "Description"])

        rule_validation = [
            ("Batch Name", "Name of the validation batch."),
            ("Host Generator Key", "Host Generator Key used for the batch."),
            ("Rule ID", "SDTM Rule ID under validation."),
            ("Domain", "SDTM domain associated with the Rule ID."),
            ("Rule in Batches Sheet", "Indicates whether the Rule ID exists in the Working Rules sheet."),
            ("Rule Present in Export Summary", "Indicates whether the Rule ID is present in the Export Summary."),
            ("Rule Skipped", "Indicates whether the Rule ID was skipped during injection."),
            ("Rule Details Available in Audit Report", "Indicates whether the Audit Report contains injection details."),
            ("Original and Dirty CSV Imputation Match", "Indicates whether Original CSV and Dirty CSV values match."),
            ("Injection Count Expected", "Expected number of injected records from the Audit Report."),
            ("P21 Count Actual", "Actual number of findings reported in the P21 Issue Summary."),
            ("Rule Present in P21 Issue Summary", "Indicates whether the Rule ID exists in the P21 Issue Summary."),
            ("Rule in P21 Rules Sheet", "Indicates whether the Rule ID exists in the P21 Rules sheet."),
            ("Domain Match", "Indicates whether the Audit Report domain matches the P21 domain."),
            ("Count Match", "Indicates whether the Expected Count matches the Actual Count."),
            ("Rule in Study Sheet", "Indicates whether the Rule ID exists in the Study sheet."),
            ("Rule in Test Case Sheet", "Indicates whether the Rule ID exists in the Test Case sheet."),
            ("Rule in Rule Cases Sheet", "Indicates whether the Rule ID exists in the Rule Cases sheet."),
            ("Validation Status", "Overall validation result for the Rule ID."),
            ("Comments", "Additional remarks explaining the validation result."),
        ]

        rows.extend(rule_validation)

        rows.append(["", ""])

        # ==========================================================
        # Imputation Results
        # ==========================================================

        rows.append(["IMPUTATION RESULTS", ""])
        rows.append(["Column Name", "Description"])

        imputation = [
            ("Rule ID", "SDTM Rule ID."),
            ("Error ID", "Error ID associated with the injection."),
            ("Audit Domain", "Domain recorded in the Audit Report."),
            ("Target Domain", "Target SDTM domain."),
            ("USUBJID", "Unique Subject Identifier."),
            ("Variable", "Variable modified during injection."),
            ("Audit Row Index", "Row number from the Audit Report."),
            ("CSV Row Index Checked", "Corresponding row verified in the CSV."),
            ("Expected Original Value", "Expected value before injection."),
            ("Actual Original Value", "Original value found in the Original CSV."),
            ("Expected Injected Value", "Expected value after injection."),
            ("Actual Dirty Value", "Value found in the Dirty CSV."),
            ("Original Match", "Indicates whether Original CSV matches the expected value."),
            ("Dirty Match", "Indicates whether Dirty CSV matches the expected value."),
            ("Original and Dirty CSV Imputation Match", "Overall comparison result."),
            ("Validation Status", "PASS or FAIL."),
            ("Comments", "Additional validation remarks."),
        ]

        rows.extend(imputation)

        rows.append(["", ""])

        # ==========================================================
        # Skipped Rules
        # ==========================================================

        rows.append(["SKIPPED RULES", ""])
        rows.append(["Column Name", "Description"])

        skipped = [
            ("Batch Name", "Name of the validation batch."),
            ("Host Generator Key", "Host Generator Key."),
            ("Skipped Rule ID", "Rule ID skipped during injection."),
            ("Rule in Batches Sheet", "Indicates whether the Rule ID exists in the Working Rules sheet."),
            ("Rule Present in Export Summary", "Indicates whether the Rule ID exists in the Export Summary."),
            ("Rule Present in P21 Issue Summary", "Indicates whether the Rule ID exists in the P21 Issue Summary."),
            ("Rule in P21 Rules Sheet", "Indicates whether the Rule ID exists in the P21 Rules sheet."),
            ("Rule in Study Sheet", "Indicates whether the Rule ID exists in the Study sheet."),
            ("Rule in Test Case Sheet", "Indicates whether the Rule ID exists in the Test Case sheet."),
            ("Rule in Rule Cases Sheet", "Indicates whether the Rule ID exists in the Rule Cases sheet."),
            ("Validation Status", "Validation status of the skipped rule."),
            ("Comments", "Reason why the Rule ID was skipped."),
        ]

        rows.extend(skipped)

        rows.append(["", ""])

        # ==========================================================
        # Batch Summary
        # ==========================================================

        rows.append(["BATCH SUMMARY", ""])
        rows.append(["Metric", "Description"])

        summary = [
            ("Batch Name", "Name of the processed batch."),
            ("Host Generator Key", "Host Generator Key associated with the batch."),
            ("Total Rules", "Total number of Rule IDs processed."),
            ("Passed Rules", "Number of Rule IDs with PASS status."),
            ("Failed Rules", "Number of Rule IDs with FAIL status."),
            ("Pass Percentage", "Percentage of Rule IDs that passed validation."),
            ("Imputation Passed", "Number of successful Original and Dirty CSV comparisons."),
            ("Imputation Failed", "Number of failed Original and Dirty CSV comparisons."),
            ("Rules Missing in P21 Issue Summary", "Number of Rule IDs not found in the P21 Issue Summary."),
            ("Rules Missing in P21 Rules Sheet", "Number of Rule IDs not found in the P21 Rules sheet."),
            ("Rules Missing in Rule Cases Sheet", "Number of Rule IDs not found in the Rule Cases sheet."),
            ("Rules Missing in Test Case Sheet", "Number of Rule IDs not found in the Test Case sheet."),
            ("Rules Missing in Study Sheet", "Number of Rule IDs not found in the Study sheet."),
            ("Count Mismatches", "Number of Rule IDs where Expected Count differs from Actual Count."),
            ("Skipped Rules", "Number of Rule IDs skipped during validation."),
            ("Manual Review Required", "Number of Rule IDs requiring manual verification."),
        ]

        rows.extend(summary)

        rows.append(["", ""])

        # ==========================================================
        # Validation Status
        # ==========================================================

        rows.append(["VALIDATION STATUS", ""])
        rows.append(["Status", "Description"])

        rows.extend([
            ("PASS", "All validation checks completed successfully."),
            ("FAIL", "One or more validation checks failed. Refer to the Comments column."),
            ("SKIPPED", "Rule exists in the Working Rules sheet but was not injected into the Export Summary."),
            ("MANUAL REVIEW", "Automated validation could not determine the final result and requires manual verification."),
        ])

        return pd.DataFrame(
            rows,
            columns=["Item", "Description"],
        )