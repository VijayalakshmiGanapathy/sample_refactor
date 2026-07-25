"""
TD Validation Service

This service validates each Rule ID from the Working Rules file against

1. P21 Issue Summary
2. P21 Rules
3. SDTMIG Study
4. SDTMIG Test Case
5. SDTMIG Rule Cases

The service returns a pandas DataFrame which will later be used
by TDReportService to generate the Excel report.
"""

from pathlib import Path

import pandas as pd

from config import (
    DATA_FOLDER,
    WORKING_RULES_FILE,
    TEST_CASE_FILE,
    WORKING_RULES_SHEET,
    ISSUE_SUMMARY_SHEET,
    P21_RULES_SHEET,
    STUDY_SHEET,
    RULE_SHEET,
    TEST_CASE_SHEET,
)

from core.batch_manager import BatchManager
from core.file_reader import (
    read_excel_sheet,
    clean_columns,
)
from core.logger import info, warning, error


class TDValidationService:
    """
    Performs validation between

    - Working Rules
    - SDTMIG
    - P21 Report

    Returns
    -------
    pandas.DataFrame
        Validation report.
    """

    def __init__(self):
        """Initialize the validation service with the batch manager."""
        self.batch_manager = BatchManager()

    def validate(
        self,
        batch: str | None = None,
        host_generator_key: str | None = None,
        working_rules_sheet: str | None = None,
    ) -> pd.DataFrame:
        """Validate all working rules against P21 and SDTMIG sources."""
        """
        Perform Rule ID validation.

        Parameters
        ----------
        batch : str, optional
            Batch name.

        host_generator_key : str, optional
            TrialGen Host Generator Key.

        working_rules_sheet : str, optional
            Working-rules sheet name (defaults to config.WORKING_RULES_SHEET).

        Returns
        -------
        pandas.DataFrame
        """

        info("=" * 80)
        info("TD Validation Started")
        info("=" * 80)

        try:

            # ------------------------------------------------------------------
            # Load Working Rules
            # ------------------------------------------------------------------

            working_df = self._load_working_rules(
                batch=batch,
                host_generator_key=host_generator_key,
                working_rules_sheet=working_rules_sheet or WORKING_RULES_SHEET,
            )

            info(f"Total Working Rules : {len(working_df)}")

            # ------------------------------------------------------------------
            # Load SDTMIG Master
            # ------------------------------------------------------------------

            (
                study_df,
                test_case_df,
                rule_cases_df,
            ) = self._load_sdtmig()

            info("SDTMIG Master Loaded Successfully")

            results = []

            # ------------------------------------------------------------------
            # Validate every Rule
            # ------------------------------------------------------------------

            for _, row in working_df.iterrows():

                info(f"Validating Rule ID : {row['Rule ID']}")

                result = self._validate_rule(
                    row=row,
                    study_df=study_df,
                    test_case_df=test_case_df,
                    rule_cases_df=rule_cases_df,
                )

                results.append(result)

            report_df = pd.DataFrame(results)

            info("Validation Completed Successfully.")

            info(f"Total Records Generated : {len(report_df)}")

            return report_df

        except Exception as ex:

            error(f"Error while validating Rule IDs. : {ex}")

            raise RuntimeError(
                "TD Validation Failed."
            ) from ex

    # ==================================================================
    # Load Working Rules
    # ==================================================================

    def _load_working_rules(
        self,
        batch: str | None,
        host_generator_key: str | None,
        working_rules_sheet: str,
    ) -> pd.DataFrame:
        """Load and filter the working-rules workbook for the selected batch."""
        """
        Load Working Rules file.
        """

        info("Loading Working Rules...")

        df = clean_columns(
            read_excel_sheet(
                WORKING_RULES_FILE,
                working_rules_sheet,
            )
        )

        required_columns = [
            "Batch",
            "Host Generator Key",
            "Rule ID",
            "Domain",
            
        ]

        self._check_required_columns(
            df,
            required_columns,
            working_rules_sheet,
        )

        if batch:

            info(f"Filtering Batch : {batch}")

            df = df[
                df["Batch"]
                .astype(str)
                .str.strip()
                == batch
            ]

        if host_generator_key:

            info(f"Filtering Host Generator Key : {host_generator_key}")

            df = df[
                df["Host Generator Key"]
                .astype(str)
                .str.strip()
                == host_generator_key
            ]

        info(f"Working Rules Loaded : {len(df)}")

        return df

    # ==================================================================
    # Load SDTMIG
    # ==================================================================

    def _load_sdtmig(
        self,
    ) -> tuple[
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
    ]:
        """Load the SDTMIG workbook sheets required for validation."""
        """
        Load SDTMIG sheets.
        """

        info("Loading SDTMIG Workbook...")

        study_df = clean_columns(
            read_excel_sheet(
                TEST_CASE_FILE,
                STUDY_SHEET,
            )
        )

        test_case_df = clean_columns(
            read_excel_sheet(
                TEST_CASE_FILE,
                TEST_CASE_SHEET,
            )
        )

        rule_cases_df = clean_columns(
            read_excel_sheet(
                TEST_CASE_FILE,
                RULE_SHEET,
            )
        )

        info("SDTMIG Workbook Loaded Successfully.")

        return (
            study_df,
            test_case_df,
            rule_cases_df,
        )

    # ==================================================================
    # Load P21 Report
    # ==================================================================

    def _load_p21_report(
        self,
        report_file: Path,
    ) -> tuple[
        pd.DataFrame,
        pd.DataFrame,
    ]:
        """Load the issue summary and rules sheets from a P21 report."""
        """
        Load Issue Summary and Rules sheet.
        """

        info(f"Loading P21 Report : {report_file.name}")

        issue_df = clean_columns(
            read_excel_sheet(
                report_file,
                ISSUE_SUMMARY_SHEET,
            )
        )

        issue_df["Source"] = (
            issue_df["Source"]
            .ffill()
            .astype(str)
            .str.strip()
        )

        rules_df = clean_columns(
            read_excel_sheet(
                report_file,
                P21_RULES_SHEET,
            )
        )

        info("P21 Report Loaded Successfully.")

        return (
            issue_df,
            rules_df,
        )

    # ==================================================================
    # Validate Rule
    # ==================================================================

    def _validate_rule(
        self,
        row: pd.Series,
        study_df: pd.DataFrame,
        test_case_df: pd.DataFrame,
        rule_cases_df: pd.DataFrame,
    ) -> dict:
        """Validate a single rule against P21 and SDTMIG sources."""
        """
        Validate a single Rule ID against:
            - P21 Issue Summary
            - P21 Rules
            - SDTMIG Study
            - SDTMIG Test Case
            - SDTMIG Rule Cases

        Returns
        -------
        dict
            Validation result for one rule.
        """

        try:

            batch = str(row["Batch"]).strip()
            host_generator_key = str(row["Host Generator Key"]).strip()
            rule_id = str(row["Rule ID"]).strip()
            expected_domain = str(row["Domain"]).strip()

            info(f"Processing Rule ID [{rule_id}] for Batch [{batch}]")

            # ----------------------------------------------------------
            # Find corresponding P21 report
            # ----------------------------------------------------------

            batch_folder = DATA_FOLDER / batch

            p21_report = self.batch_manager.get_latest_p21_report(batch_folder)

            if p21_report is None:

                warning(f"P21 Report not found for Batch [{batch}]")

                return {
                    "Batch": batch,
                    "Host Generator Key": host_generator_key,
                    "Rule ID": rule_id,
                    "Expected Domain": expected_domain,
                    "P21 Domain": "",
                    "Domain Match": "NO",
                    "P21 Issue Summary Present": "NO",
                    "P21 Rules Present": "NO",
                    "SDTMIG Study Present": "NO",
                    "SDTMIG Test Case Present": "NO",
                    "SDTMIG Rule Cases Present": "NO",
                    
                    "Final Status": "FAIL",
                    "Remarks": "P21 Report not found",
                }

            # ----------------------------------------------------------
            # Load P21 Report
            # ----------------------------------------------------------

            issue_df, rules_df = self._load_p21_report(
                p21_report
            )

            # ----------------------------------------------------------
            # Issue Summary Validation
            # ----------------------------------------------------------

            issue_matches = issue_df[
                issue_df["Pinnacle 21 ID"]
                .astype(str)
                .str.strip()
                == rule_id
            ]

            issue_present = not issue_matches.empty

            p21_domain = ""

            if issue_present:

                p21_domain = ", ".join(
                    sorted(
                        issue_matches["Source"]
                        .dropna()
                        .astype(str)
                        .str.strip()
                        .unique()
                    )
                )

            # ----------------------------------------------------------
            # Domain Validation
            # ----------------------------------------------------------

            domain_match = False

            if issue_present:

                domain_match = (
                    expected_domain
                    in p21_domain.split(", ")
                )

            # ----------------------------------------------------------
            # P21 Rules Validation
            # ----------------------------------------------------------

            p21_rules_present = (
                rules_df["Pinnacle 21 ID"]
                .astype(str)
                .str.strip()
                == rule_id
            ).any()

            # ----------------------------------------------------------
            # SDTMIG Study Validation
            # ----------------------------------------------------------

            study_present = (
                study_df["Rule ID"]
                .astype(str)
                .str.strip()
                == rule_id
            ).any()

            # ----------------------------------------------------------
            # SDTMIG Test Case Validation
            # ----------------------------------------------------------

            test_case_present = (
                test_case_df["Rule ID"]
                .astype(str)
                .str.strip()
                == rule_id
            ).any()

            # ----------------------------------------------------------
            # SDTMIG Rule Cases Validation
            # ----------------------------------------------------------

            rule_cases_present = self._check_rule_cases(
                rule_cases_df,
                rule_id,
            )

            

            # ----------------------------------------------------------
            # Final Status
            # ----------------------------------------------------------

            checks = [

                issue_present,

                p21_rules_present,

                study_present,

                test_case_present,

                rule_cases_present,

                domain_match,

                

            ]

            final_status = (
                "PASS"
                if all(checks)
                else "FAIL"
            )

            # ----------------------------------------------------------
            # Remarks
            # ----------------------------------------------------------

            remarks = self._build_remarks(
                issue_present=issue_present,
                p21_rule_present=p21_rules_present,
                study_present=study_present,
                test_case_present=test_case_present,
                rule_cases_present=rule_cases_present,
                domain_match=domain_match,
                
            )

            info(f"Rule [{rule_id}] Validation Completed : {final_status}")

            return {

                "Batch": batch,

                "Host Generator Key": host_generator_key,

                "Rule ID": rule_id,

                "Expected Domain": expected_domain,

                "P21 Domain": p21_domain,

                "Domain Match":
                    "YES"
                    if domain_match
                    else "NO",

                "P21 Issue Summary Present":
                    "YES"
                    if issue_present
                    else "NO",

                "P21 Rules Present":
                    "YES"
                    if p21_rules_present
                    else "NO",

                "SDTMIG Study Present":
                    "YES"
                    if study_present
                    else "NO",

                "SDTMIG Test Case Present":
                    "YES"
                    if test_case_present
                    else "NO",

                "SDTMIG Rule Cases Present":
                    "YES"
                    if rule_cases_present
                    else "NO",

               
                "Final Status": final_status,

                "Remarks": remarks,
            }

        except Exception as ex:

            error(f"Error while validating Rule ID [{row.get('Rule ID')}] : {ex}")

            raise

    # ==================================================================
    # Check Rule Cases
    # ==================================================================

    def _check_rule_cases(
        self,
        rule_cases_df: pd.DataFrame,
        rule_id: str,
    ) -> bool:
        """Check whether a rule ID appears in any rule-cases column."""
        """
        Search Rule ID in all Rule Cases columns.
        """

        for column in rule_cases_df.columns:

            if (
                rule_cases_df[column]
                .astype(str)
                .str.strip()
                .eq(rule_id)
                .any()
            ):

                return True

        return False

    

    # ==================================================================
    # Build Remarks
    # ==================================================================

    def _build_remarks(
        self,
        issue_present: bool,
        p21_rule_present: bool,
        study_present: bool,
        test_case_present: bool,
        rule_cases_present: bool,
        domain_match: bool,
        
    ) -> str:
        """
        Build validation remarks.

        Returns
        -------
        str
            Validation remarks.
        """

        remarks = []

        

        if not issue_present:
            remarks.append("Rule ID missing in P21 Issue Summary")

        if not p21_rule_present:
            remarks.append("Rule ID missing in P21 Rules")

        if not study_present:
            remarks.append("Rule ID missing in SDTMIG Study")

        if not test_case_present:
            remarks.append("Rule ID missing in SDTMIG Test Case")

        if not rule_cases_present:
            remarks.append("Rule ID missing in SDTMIG Rule Cases")

        if not domain_match:
            remarks.append("Domain mismatch")

        if not remarks:
            return "All validations passed"

        return "; ".join(remarks)

    # ==================================================================
    # Check Required Columns
    # ==================================================================

    def _check_required_columns(
        self,
        df: pd.DataFrame,
        required_columns: list[str],
        sheet_name: str,
    ) -> None:
        """Ensure all required workbook columns exist before processing."""
        """
        Validate required columns in a worksheet.

        Parameters
        ----------
        df : DataFrame
            Worksheet.

        required_columns : list
            Mandatory columns.

        sheet_name : str
            Excel sheet name.
        """

        info(f"Validating required columns for sheet [{sheet_name}]")

        missing_columns = [

            column

            for column in required_columns

            if column not in df.columns

        ]

        if missing_columns:

            error(
                f"Missing columns in [{sheet_name}]: {', '.join(missing_columns)}"
            )

            raise ValueError(
                f"Missing columns in sheet '{sheet_name}' : "
                f"{', '.join(missing_columns)}"
            )

        info(f"All required columns are present in [{sheet_name}]")
