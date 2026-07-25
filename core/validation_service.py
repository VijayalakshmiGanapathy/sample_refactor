import pandas as pd

from config import (
    ISSUE_SUMMARY_SHEET,
    P21_RULES_SHEET,
    IMPUTATION_MATCH_THRESHOLD,
    WORKING_RULES_FILE,
    TEST_CASE_FILE,
)

from core.data_comparison_service import DataComparisonService
from core.report_writer import ReportWriter
from core.file_reader import read_csv_file, read_excel_sheet
from core.logger import info, error


class ValidationService:
    """Main validation orchestration service (Mode A)."""

    def __init__(self):
        """Initialize the validation service with its report writer and comparator."""
        self.report_writer = ReportWriter()

        self.data_comparison_service = DataComparisonService()

    def run(
        self,
        batch_folder,
        batch_name,
        host_generator_key,
        working_rules_sheet,
        original_data_folder,
        dirty_folder,
        export_summary_path,
        audit_report_path,
        p21_report_path,
        output_path,
    ):
        """Run the full Mode A validation workflow and generate the report."""
        try:
            info(
                f"Starting Mode A validation for batch={batch_name} "
                f"(folder={batch_folder}) host_generator_key={host_generator_key}"
            )

            export_summary_df = read_csv_file(export_summary_path)

            export_detail_df = read_csv_file(audit_report_path)

            export_summary_df.columns = export_summary_df.columns.str.strip()
            export_detail_df.columns = export_detail_df.columns.str.strip()

            p21_issue_df = read_excel_sheet(
                p21_report_path,
                ISSUE_SUMMARY_SHEET,
            )

            p21_issue_df.columns = p21_issue_df.columns.str.strip()

            p21_issue_df["Source"] = p21_issue_df["Source"].ffill()

            p21_issue_df["Source"] = (
                p21_issue_df["Source"]
                .astype(str)
                .str.replace(".xpt", "", regex=False)
                .str.strip()
                .str.upper()
            )

            p21_issue_df["Pinnacle 21 ID"] = (
                p21_issue_df["Pinnacle 21 ID"]
                .astype(str)
                .str.strip()
                .str.upper()
            )

            p21_rules_df = read_excel_sheet(
                p21_report_path,
                P21_RULES_SHEET,
            )

            p21_rules_df.columns = p21_rules_df.columns.str.strip()

            working_rules_df = pd.read_excel(
                WORKING_RULES_FILE,
                sheet_name=working_rules_sheet,
            )

            working_rules_df.columns = working_rules_df.columns.str.strip()

            working_rules_df["Batch"] = (
                working_rules_df["Batch"]
                    .astype(str)
                    .str.strip()
                )

            working_rules_df["Host Generator Key"] = (
                working_rules_df["Host Generator Key"]
                    .astype(str)
                    .str.strip()
                )

            working_rules_df["Rule ID"] = (
                working_rules_df["Rule ID"]
                .astype(str)
                .str.strip()
            )

            info(
                f"Filtering working rules | sheet={working_rules_sheet} "
                f"batch={batch_name} host_generator_key={host_generator_key}"
            )

            batch_filter = working_rules_df["Batch"].str.contains(
                batch_name,
                case=False,
                na=False,
                regex=False,
            )

            if host_generator_key is None:
                # No single Host Generator Key for this batch - keep all
                # of its working-rule rows (see BatchManager.get_host_generator_key).
                working_rules_df = working_rules_df[batch_filter]
            else:
                key_filter = (
                    working_rules_df["Host Generator Key"].str.lower()
                    == str(host_generator_key).strip().lower()
                )
                working_rules_df = working_rules_df[batch_filter & key_filter]

            info(f"Filtered working rules row count: {len(working_rules_df)}")

            test_case_sheets = pd.read_excel(
                TEST_CASE_FILE,
                sheet_name=None,
            )

            info("Starting Original vs Dirty comparison...")

            imputation_results = (
                self.data_comparison_service.compare_original_dirty(
                    original_data_folder,
                    dirty_folder,
                    export_detail_df,
                )
            )

            info("Original vs Dirty comparison completed.")

            info("Building rule validation results...")

            rule_results = self._build_rule_results(
                batch_name=batch_name,
                host_generator_key=host_generator_key,
                export_summary_df=export_summary_df,
                export_detail_df=export_detail_df,
                p21_issue_df=p21_issue_df,
                p21_rules_df=p21_rules_df,
                working_rules_df=working_rules_df,
                test_case_sheets=test_case_sheets,
                imputation_results=imputation_results,
            )

            info("Rule validation results built successfully.")

            skipped_rules = self._build_skipped_rules(
                batch_name=batch_name,
                host_generator_key=host_generator_key,
                working_rules_df=working_rules_df,
                export_summary_df=export_summary_df,
                p21_issue_df=p21_issue_df,
                p21_rules_df=p21_rules_df,
                test_case_sheets=test_case_sheets,
            )

            

            batch_summary = self._build_batch_summary(
                batch_name=batch_name,
                host_generator_key=host_generator_key,
                rule_results=rule_results,
            )

            info("Starting Excel report generation...")

            report_path = self.report_writer.write_report(
                rule_results=rule_results,
                imputation_results=imputation_results,
                skipped_rules=skipped_rules,
                batch_summary=batch_summary,
                output_path=output_path,
            )

            info("Test Validation Report Generated Successfully")

            return report_path

        except Exception as ex:
            error(f"Mode A validation failed for batch {batch_name} : {ex}")
            raise

    def _is_rule_skipped(
        self,
        rule_id: str,
        skipped_rule_ids: set,
    ) -> str:
        rule_id = self._normalize_rule_id(rule_id)
        return "Yes" if rule_id in skipped_rule_ids else "No"

    def _build_rule_results(
        self,
        batch_name: str,
        host_generator_key: str | None,
        export_summary_df: pd.DataFrame,
        export_detail_df: pd.DataFrame,
        p21_issue_df: pd.DataFrame,
        p21_rules_df: pd.DataFrame,
        working_rules_df: pd.DataFrame,
        test_case_sheets: dict[str, pd.DataFrame],
        imputation_results: pd.DataFrame,
    ) -> pd.DataFrame:
        """Build rule-level validation result rows using exact columns."""

        rule_ids = (
            working_rules_df["Rule ID"]
                .dropna()
                .astype(str)
                .str.strip()
                .str.upper()
                .unique()
                .tolist()
            )

        # Build skipped rule set
        working_rule_ids = set(rule_ids)

        summary_rule_ids = set(
            export_summary_df["rule_id"]
                .dropna()
                .astype(str)
                .str.strip()
                .str.upper()
            )

        skipped_rule_ids = working_rule_ids - summary_rule_ids

        rows = []

        for rule_id in rule_ids:
            detail_rows = self._filter_export_detail_by_rule(
                export_detail_df,
                rule_id,
            )

            working_rule_rows = self._filter_working_rules_by_rule(
                working_rules_df,
                rule_id,
            )

            p21_issue_rows = self._filter_p21_issue_by_rule(
                p21_issue_df,
                rule_id,
            )

            p21_rules_rows = self._filter_p21_rules_by_rule(
                p21_rules_df,
                rule_id,
            )

            domain_match = self._domain_match(
                detail_rows,
                p21_issue_rows,
            )

            if "Rule ID" not in imputation_results.columns:
                imputation_results["Rule ID"] = ""

            if "Original and Dirty csv imputation match" not in imputation_results.columns:
                imputation_results["Original and Dirty csv imputation match"] = "No"

            rule_imputation = imputation_results[
                imputation_results["Rule ID"].astype(str) == str(rule_id)
            ]

            total_count = len(rule_imputation)

            success_count = (
                rule_imputation[
                    rule_imputation[
                        "Original and Dirty csv imputation match"
                    ] == "Yes"
                ]
                .shape[0]
            )

            success_percentage = (
                (success_count / total_count) * 100
            ) if total_count > 0 else 0.0

            imputation_match = success_percentage >= IMPUTATION_MATCH_THRESHOLD

            domain = self._safe_first_value(detail_rows, "domain")
            expected_count = len(detail_rows)
            actual_count = self._get_p21_actual_count(p21_issue_rows)

            rule_present_in_issue = not p21_issue_rows.empty
            rule_present_in_rules = not p21_rules_rows.empty
            rule_in_batch = not working_rule_rows.empty
            count_match = expected_count == actual_count

            row = {
                "Batch Name": batch_name,
                "Host Generator Key": host_generator_key,
                "Rule ID": rule_id,
                "Domain": domain,
                "Rule in Batches Sheet": "Yes" if rule_in_batch else "No",
                "Rule injected in Export Summary": self._is_rule_in_export_summary(
                    export_summary_df,
                    rule_id,
                ),
                "Rule Skipped": self._is_rule_skipped(
                    rule_id,
                    skipped_rule_ids,
                ),
                "Rule details available in Audit Report": (
                    "Yes" if not detail_rows.empty else "No"
                ),
                "Original and Dirty csv imputation match": (
                    "Yes" if imputation_match else "No"
                ),
                "Injection Count Expected": expected_count,
                "P21 Count Actual": actual_count,
                "Rule present in P21 Issue Summary": (
                    "Yes" if rule_present_in_issue else "No"
                ),
                "Rule in P21 Rules Sheet": (
                    "Yes" if rule_present_in_rules else "No"
                ),
                "Domain Match": domain_match,
                "Count Match": "Yes" if count_match else "No",
                "Rule in Study Sheet": self._exists_in_test_sheet(
                    test_case_sheets,
                    "Study",
                    rule_id,
                ),
                "Rule in Test Case Sheet": self._exists_in_test_sheet(
                    test_case_sheets,
                    "Test Case",
                    rule_id,
                ),
                "Rule in Rule Cases Sheet": self._exists_in_rule_cases_sheet(
                    test_case_sheets,
                    rule_id,
                ),
                "Validation Status": self._status(
                    detail_available=not detail_rows.empty,
                    rule_present_in_issue=rule_present_in_issue,
                    domain_match=domain_match,
                    imputation_match=imputation_match,
                    rule_skipped=(
                        self._is_rule_skipped(
                            rule_id,
                            skipped_rule_ids,
                        )
                        == "Yes"
                    ),
                ),
                "Comments": self._comments(
                    rule_in_batch=rule_in_batch,
                    detail_available=not detail_rows.empty,
                    rule_present_in_issue=rule_present_in_issue,
                    rule_present_in_rules=rule_present_in_rules,
                    count_match=count_match,
                    rule_skipped=(
                        self._is_rule_skipped(
                            rule_id,
                            skipped_rule_ids,
                        ) == "Yes"
                    ),
                ),
            }

            rows.append(row)

        return pd.DataFrame(rows)

    def _build_skipped_rules(
        self,
        batch_name: str,
        host_generator_key: str | None,
        working_rules_df: pd.DataFrame,
        export_summary_df: pd.DataFrame,
        p21_issue_df: pd.DataFrame,
        p21_rules_df: pd.DataFrame,
        test_case_sheets: dict[str, pd.DataFrame],
    ) -> pd.DataFrame:
        """Build the skipped-rules report for rules not present in export summary."""
        columns = [
            "Batch Name",
            "Host Generator Key",
            "Skipped Rule ID",
            "Rule in Batches Sheet",
            "Rule present in Export Summary",
            "Rule present in P21 Issue Summary",
            "Rule in P21 Rules Sheet",
            "Rule in Study Sheet",
            "Rule in Test Case Sheet",
            "Rule in Rule Cases Sheet",
            "Validation Status",
            "Comments",
        ]

        def normalize_rule_id(series):
            return (
                series.dropna()
                .astype(str)
                .str.strip()
                .str.upper()
                .str.replace(".0", "", regex=False)
            )

        working_rule_ids = set(
            normalize_rule_id(working_rules_df["Rule ID"])
        )

        summary_rule_ids = set(
            normalize_rule_id(export_summary_df["rule_id"])
        )

        skipped_rule_ids = sorted(working_rule_ids - summary_rule_ids)

        
        info(
            f"Working Rule IDs: {len(working_rule_ids)} | "
            f"Summary Rule IDs: {len(summary_rule_ids)} | "
            f"Skipped Rule IDs: {skipped_rule_ids}"
        )

        rows = []

        for rule_id in skipped_rule_ids:
            working_rule_rows = self._filter_working_rules_by_rule(
                working_rules_df,
                rule_id,
            )

            p21_issue_rows = self._filter_p21_issue_by_rule(
                p21_issue_df,
                rule_id,
            )

            p21_rules_rows = self._filter_p21_rules_by_rule(
                p21_rules_df,
                rule_id,
            )

            rows.append(
                {
                    "Batch Name": batch_name,
                    "Host Generator Key": host_generator_key,
                    "Skipped Rule ID": rule_id,
                    "Rule in Batches Sheet": (
                        "Yes" if not working_rule_rows.empty else "No"
                    ),
                    "Rule present in Audit Report": "No",
                    "Rule present in Export Summary": "No",
                    "Rule present in P21 Issue Summary": (
                        "Yes" if not p21_issue_rows.empty else "No"
                    ),
                    "Rule in P21 Rules Sheet": (
                        "Yes" if not p21_rules_rows.empty else "No"
                    ),
                    "Rule in Study Sheet": self._exists_in_test_sheet(
                        test_case_sheets,
                        "Study",
                        rule_id,
                    ),
                    "Rule in Test Case Sheet": self._exists_in_test_sheet(
                        test_case_sheets,
                        "Test Case",
                        rule_id,
                    ),
                    "Rule in Rule Cases Sheet": self._exists_in_rule_cases_sheet(
                        test_case_sheets,
                        rule_id,
                    ),
                    "Validation Status": "Skipped in Error Imputation",
                    "Comments": (
                        "Rule is present in SDTM_P21 Working file for the selected "
                        "batch and host generator key, but not present in Export Summary."
                    ),
                }
            )

        return pd.DataFrame(rows, columns=columns)

    def _extract_rule_ids(self, export_summary_df: pd.DataFrame) -> list[str]:
        """Extract Rule IDs from Export File 1 using exact column."""
        return sorted(
            export_summary_df["rule_id"]
            .dropna()
            .astype(str)
            .str.strip()
            .unique()
            .tolist()
        )

    def _filter_export_detail_by_rule(
        self,
        export_detail_df: pd.DataFrame,
        rule_id: str,
    ) -> pd.DataFrame:
        """Return audit-detail rows matching the supplied rule ID."""
        return export_detail_df[
            export_detail_df["rule_id"].astype(str).str.strip() == str(rule_id)
        ]

    def _filter_p21_issue_by_rule(
        self,
        p21_issue_df: pd.DataFrame,
        rule_id: str,
    ) -> pd.DataFrame:
        """Return P21 issue rows matching the supplied rule ID."""
        rule_id = self._normalize_rule_id(rule_id)

        return p21_issue_df[
            p21_issue_df["Pinnacle 21 ID"] == rule_id
        ]

    def _filter_p21_rules_by_rule(
        self,
        p21_rules_df: pd.DataFrame,
        rule_id: str,
    ) -> pd.DataFrame:
        """Return P21 rules rows matching the supplied rule ID."""
        return p21_rules_df[
            p21_rules_df["Pinnacle 21 ID"].astype(str).str.strip()
            == str(rule_id)
        ]

    def _filter_working_rules_by_rule(
        self,
        working_rules_df: pd.DataFrame,
        rule_id: str,
    ) -> pd.DataFrame:
        """Return working-rule rows matching the supplied rule ID."""
        rule_id = self._normalize_rule_id(rule_id)

        return working_rules_df[
            working_rules_df["Rule ID"]
            .astype(str)
            .str.strip()
            .str.upper()
            == rule_id
        ]

    def _is_rule_in_export_summary(
        self,
        export_summary_df: pd.DataFrame,
        rule_id: str,
    ) -> str:
        rows = export_summary_df[
            export_summary_df["rule_id"].astype(str).str.strip() == str(rule_id)
        ]

        if rows.empty:
            return "No"

        injected_count = int(rows["injected"].fillna(0).iloc[0])
        return "Yes" if injected_count > 0 else "No"

    def _get_p21_actual_count(self, p21_issue_rows: pd.DataFrame) -> int:
        if p21_issue_rows.empty:
            return 0

        if "Found" not in p21_issue_rows.columns:
            return len(p21_issue_rows)

        return int(pd.to_numeric(p21_issue_rows["Found"], errors="coerce").fillna(0).sum())

    def _domain_match(
        self,
        detail_rows: pd.DataFrame,
        p21_issue_rows: pd.DataFrame,
        ) -> str:
        """Check whether Export Detail Rule ID + Domain is present in P21."""

        if detail_rows.empty or p21_issue_rows.empty:
            return "No"

        export_domains = set(
        detail_rows["domain"]
        .astype(str)
        .str.strip()
        .str.upper()
        )

        p21_domains = set(
            p21_issue_rows["Source"]
            .astype(str)
            .str.replace(".xpt", "", regex=False)
            .str.strip()
            .str.upper()
        )

        return "Yes" if export_domains.intersection(p21_domains) else "No"

    def _exists_in_test_sheet(
        self,
        sheets: dict[str, pd.DataFrame],
        sheet_name: str,
        rule_id: str,
    ) -> str:
        for name, df in sheets.items():
            if sheet_name.lower() in name.lower():
                if "Rule ID" not in df.columns:
                    return "Rule ID Column Missing"

                result = df[
                    df["Rule ID"].astype(str).str.strip() == str(rule_id)
                ]

                return "Yes" if not result.empty else "No"

        return "Sheet Not Found"

    def _exists_in_rule_cases_sheet(
        self,
        sheets: dict[str, pd.DataFrame],
        rule_id: str,
    ) -> str:
        rule_cases_df = sheets.get("Rule Cases")

        if rule_cases_df is None:
            return "Sheet Not Found"

        exists = (
            rule_cases_df.astype(str)
            .apply(lambda col: col.str.strip())
            .eq(str(rule_id))
            .any()
            .any()
        )

        return "Yes" if exists else "No"

    def _safe_first_value(self, df: pd.DataFrame, column: str) -> str:
        if column in df.columns and not df.empty:
            value = df[column].dropna()
            if not value.empty:
                return str(value.iloc[0]).strip()
        return ""

    def _normalize_rule_id(self, rule_id: str) -> str:
        """Normalize a rule identifier for consistent comparisons."""
        return str(rule_id).strip().upper()

    def _status(
        self,
        detail_available: bool,
        rule_present_in_issue: bool,
        domain_match: str,
        imputation_match: bool,
        rule_skipped: bool,

    ) -> str:
        
        if rule_skipped:
            return "SKIPPED"
        
        if not detail_available:
            return "MANUAL REVIEW - Injection detail missing"

        if not imputation_match:
            return "FAIL - Imputation mismatch"

        if not rule_present_in_issue:
            return "FAIL - Missing in P21 Issue Summary"

        if domain_match != "Yes":
            return "FAIL - Domain mismatch"

        return "PASS"

    def _comments(
        self,
        rule_in_batch: bool,
        detail_available: bool,
        rule_present_in_issue: bool,
        rule_present_in_rules: bool,
        count_match: bool,
        rule_skipped: bool,
    ) -> str:
        comments = []

        if rule_skipped:
            return "Rule not found in Export Summary. Validation skipped."
        
        comments = []

        if not rule_in_batch:
            comments.append("Rule ID not found in Batches sheet.")

        if not detail_available:
            comments.append("Injection metadata not found in Export File 2.")

        if not rule_present_in_rules:
            comments.append("Rule ID not found in P21 Rules sheet.")

        if not rule_present_in_issue:
            comments.append("Rule ID not found in P21 Issue Summary.")

        if not count_match:
            comments.append("Expected injection count and P21 Found count mismatch.")

        if not comments:
            comments.append("Rule validation successful.")

        return " ".join(comments)

    def _build_batch_summary(
        self,
        batch_name: str,
        host_generator_key: str | None,
        rule_results: pd.DataFrame,
    ) -> pd.DataFrame:
        """Build batch summary from Rule Validation Results."""

        total_rules = len(rule_results)

        passed_rules = (
            rule_results["Validation Status"] == "PASS"
        ).sum()

        failed_rules = (
            rule_results["Validation Status"]
            .astype(str)
            .str.startswith("FAIL")
        ).sum()

        imputation_passed = (
            rule_results["Original and Dirty csv imputation match"] == "Yes"
        ).sum()

        imputation_failed = (
            rule_results["Original and Dirty csv imputation match"] == "No"
        ).sum()

        missing_in_p21 = (
            rule_results["Rule present in P21 Issue Summary"] == "No"
        ).sum()

        missing_in_rule_sheet = (
            rule_results["Rule in P21 Rules Sheet"] == "No"
        ).sum()

        missing_in_rule_cases = (
            rule_results["Rule in Rule Cases Sheet"] == "No"
        ).sum()

        missing_in_test_case = (
            rule_results["Rule in Test Case Sheet"] == "No"
        ).sum()

        missing_in_study_sheet = (
            rule_results["Rule in Study Sheet"] == "No"
        ).sum()

        count_mismatches = (
            rule_results["Count Match"] == "No"
        ).sum()

        skipped_rules = (
            rule_results["Rule Skipped"] == "Yes"
        ).sum()

        manual_review = (
            rule_results["Validation Status"]
            == "MANUAL REVIEW - Injection detail missing"
        ).sum()

        pass_percentage = round(
            (passed_rules / total_rules) * 100,
            2,
        ) if total_rules else 0.0

        summary = [
            # Batch Information
            ["Batch Name", batch_name],
            ["Host Generator Key", host_generator_key],

            # Overall Statistics
            ["Total Rules", total_rules],
            ["Passed Rules", passed_rules],
            ["Failed Rules", failed_rules],
            ["Pass Percentage", f"{pass_percentage:.2f}%"],

            # Imputation Results
            ["Imputation Passed", imputation_passed],
            ["Imputation Failed", imputation_failed],

            # Validation Checks
            ["Rules Missing in P21 Issue Summary", missing_in_p21],
            ["Rules Missing in P21 Rules Sheet", missing_in_rule_sheet],
            ["Rules Missing in Rule Cases Sheet", missing_in_rule_cases],
            ["Rules Missing in Test Case Sheet", missing_in_test_case],
            ["Rules Missing in Study Sheet", missing_in_study_sheet],
            ["Count Mismatches", count_mismatches],
            ["Skipped Rules", skipped_rules],
            ["Manual Review Required", manual_review],
        ]

        return pd.DataFrame(summary, columns=["Metric", "Value"])