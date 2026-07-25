import json
import re
from pathlib import Path

import pandas as pd

from config import ROW_INDEX_OFFSET, SDTM_DOMAINS
from core.logger import info, error


from core.constants.primitives import Primitive
from core.constants.validation import ValidationStatus, MatchResult
from core.constants.audit_keys import AuditKey
from core.constants.report_columns import ReportColumn
from core.constants.messages import ValidationMessage

class DataComparisonService:
    """Validate original vs dirty CSV using injection audit details."""

    def _extract_row_count(self, text: str) -> int:
        """Extract the numeric row count from a text value."""
        match = re.search(r"(\d+)\s*rows?", str(text))
        return int(match.group(1)) if match else 0

    def compare_original_dirty(
        self,
        original_data_dir: str,
        dirty_data_dir: str,
        export_detail_df: pd.DataFrame,
    ) -> pd.DataFrame:
        """Compare original and dirty CSVs for injected changes."""
        try:
            results = []

            original_dir = Path(original_data_dir)
            dirty_dir = Path(dirty_data_dir)

            export_detail_df.columns = export_detail_df.columns.str.strip()
            csv_cache = {}

            for index, (_, detail_row) in enumerate(export_detail_df.iterrows()):
                if index % 50 == 0:
                    info(
                        f"Processing row {index + 1}/{len(export_detail_df)} | "
                        f"Rule={detail_row.get('rule_id')} | "
                        f"Domain={detail_row.get('domain')}"
                    )

                rule_id = str(detail_row.get("rule_id", "")).strip()
                error_id = str(detail_row.get("error_id", "")).strip()
                domain = str(detail_row.get("domain", "")).strip()
                usubjid_value = detail_row.get("USUBJID", "")

                if pd.isna(usubjid_value):
                    usubjid = ""
                else:
                    usubjid = str(usubjid_value).strip()
                primitive = str(detail_row.get("primitive", "")).strip().lower()

                status = str(detail_row.get("status", "")).strip().lower()

                if status == "failed_self_validation":
                    results.append(
                        {
                            ReportColumn.RULE_ID: rule_id,
                            ReportColumn.ERROR_ID: error_id,
                            ReportColumn.AUDIT_DOMAIN: domain,
                            ReportColumn.TARGET_DOMAIN: domain,
                            ReportColumn.USUBJID: usubjid,
                            ReportColumn.VARIABLE: "",
                            ReportColumn.IMPUTATION_MATCH: MatchResult.NO,
                            ReportColumn.VALIDATION_STATUS: (
                                ValidationStatus.SELF_VALIDATION_FAILED
                            ),
                            ReportColumn.COMMENTS: str(
                                detail_row.get("failure_reason", "")
                            ).strip(),
                        }
                    )
                    continue

                variables_modified = self._parse_variables_modified(detail_row)


                target_domain = self._get_target_domain(
                    audit_domain=domain,
                    variables_modified=variables_modified,
                )

                original_file = original_dir / f"{target_domain}.csv"
                dirty_file = dirty_dir / f"{target_domain}.csv"

                # Handle complete domain deletion
                if (
                    primitive == Primitive.DROP_DOMAIN
                    and "__domain__" in variables_modified
                ):

                    results.append(
                        self._validate_drop_domain(
                            rule_id=rule_id,
                            error_id=error_id,
                            audit_domain=domain,
                            target_domain=target_domain,
                            original_file=original_file,
                            dirty_file=dirty_file,
                        )
                    )

                    continue

                if (
                    primitive != Primitive.DROP_DOMAIN
                    and (
                        not original_file.exists()
                        or not dirty_file.exists()
                    )
                ):
                    results.append(
                        {
                            ReportColumn.RULE_ID: rule_id,
                            ReportColumn.ERROR_ID: error_id,
                            ReportColumn.AUDIT_DOMAIN: domain,
                            ReportColumn.TARGET_DOMAIN: target_domain,
                            ReportColumn.USUBJID: usubjid,
                            ReportColumn.IMPUTATION_MATCH: MatchResult.NO,
                            ReportColumn.VALIDATION_STATUS: ValidationStatus.FAIL,
                            ReportColumn.COMMENTS: (
                                f"{target_domain}.csv missing in original "
                                "or dirty folder"
                            ),
                        }
                    )
                    continue

                original_df, dirty_df = self._load_csv_data(
                    target_domain=target_domain,
                    original_file=original_file,
                    dirty_file=dirty_file,
                    csv_cache=csv_cache,
                )
                row_index, csv_row_number, pandas_index = self._get_row_indexes(
                    detail_row
                )
                for variable, values in variables_modified.items():

                    variable = str(variable).strip()

                    expected_original = self._normalize_value(
                        values.get(AuditKey.ORIGINAL, "")
                    )
                    expected_injected = self._normalize_value(
                        values.get(AuditKey.INJECTED, "")
                    )

                    # Handles Batch 14 TS case:
                    # {"TSPARMCD": {"original": "TITLE", "injected": "(row deleted)"}}
                    if expected_injected.lower() == AuditKey.ROW_DELETED.lower():
                        results.append(
                            self._validate_row_deleted_by_key_value(
                                rule_id=rule_id,
                                error_id=error_id,
                                audit_domain=domain,
                                target_domain=target_domain,
                                usubjid=usubjid,
                                variable=variable,
                                expected_original=expected_original,
                                row_index=row_index,
                                csv_row_number=csv_row_number,
                                pandas_index=pandas_index,
                                original_df=original_df,
                                dirty_df=dirty_df,
                            )
                        )
                        continue

                    if primitive in (Primitive.DROP_COLUMN, Primitive.DROP_COLUMNS):

                        results.append(
                            self._validate_drop_column(
                                rule_id=rule_id,
                                error_id=error_id,
                                audit_domain=domain,
                                target_domain=target_domain,
                                variable=variable,
                                original_df=original_df,
                                dirty_df=dirty_df,
                            )
                        )

                        continue

                    if primitive == Primitive.DELETE_ROW:
                        results.append(
                            self._validate_delete_row_by_index(
                                rule_id=rule_id,
                                error_id=error_id,
                                audit_domain=domain,
                                target_domain=target_domain,
                                usubjid=usubjid,
                                row_index=row_index,
                                csv_row_number=csv_row_number,
                                pandas_index=pandas_index,
                                original_df=original_df,
                                dirty_df=dirty_df,
                            )
                        )
                        continue

                    if (
                        variable.upper() == target_domain.upper()
                        and "rows" in str(values).lower()
                    ):
                        results.append(
                            self._validate_row_count_change(
                                rule_id=rule_id,
                                error_id=error_id,
                                audit_domain=domain,
                                target_domain=target_domain,
                                usubjid=usubjid,
                                variable=variable,
                                values=values,
                                original_df=original_df,
                                dirty_df=dirty_df,
                            )
                        )
                        continue

                    if primitive == Primitive.DUPLICATE_WITH_MUTATION:

                        results.append(
                            self._validate_duplicate_with_mutation(
                                rule_id=rule_id,
                                error_id=error_id,
                                audit_domain=domain,
                                target_domain=target_domain,
                                variable=variable,
                                expected_original=expected_original,
                                expected_injected=expected_injected,
                                row_index=row_index,
                                csv_row_number=csv_row_number,
                                pandas_index=pandas_index,
                                original_df=original_df,
                                dirty_df=dirty_df,
                            )
                        )

                        continue

                    if variable == AuditKey.ROW:
                        if pandas_index is None:
                            results.append(
                                self._failure_row(
                                    rule_id,
                                    error_id,
                                    domain,
                                    target_domain,
                                    usubjid,
                                    variable,
                                    csv_row_number,
                                    "row_index missing for duplicate row validation",
                                )
                            )
                            continue

                        results.append(
                            self._validate_duplicate_row(
                                rule_id=rule_id,
                                error_id=error_id,
                                audit_domain=domain,
                                target_domain=target_domain,
                                usubjid=usubjid,
                                row_index=row_index,
                                csv_row_number=csv_row_number,
                                pandas_index=pandas_index,
                                original_df=original_df,
                                dirty_df=dirty_df,
                            )
                        )
                        continue

                    if pandas_index is None:

                        # Dataset-level rules (no USUBJID and no row_index)
                        if (
                            not usubjid
                            and primitive == Primitive.ADD_COLUMN
                        ):
                            # Skip USUBJID validation.
                            # Dataset-level add_column validation is handled below.
                            pass

                        else:
                            results.append(
                                self._validate_using_usubjid(
                                    rule_id=rule_id,
                                    error_id=error_id,
                                    audit_domain=domain,
                                    target_domain=target_domain,
                                    usubjid=usubjid,
                                    variable=variable,
                                    expected_original=expected_original,
                                    expected_injected=expected_injected,
                                    original_df=original_df,
                                    dirty_df=dirty_df,
                                )
                            )
                            continue

                   
                    if variable not in original_df.columns:

                        if variable in dirty_df.columns:

                            results.append(
                                self._validate_add_column(
                                    rule_id=rule_id,
                                    error_id=error_id,
                                    audit_domain=domain,
                                    target_domain=target_domain,
                                    usubjid=usubjid,
                                    variable=variable,
                                    row_index=row_index,
                                    csv_row_number=csv_row_number,
                                    pandas_index=pandas_index,
                                    expected_injected=expected_injected,
                                    original_df=original_df,
                                    dirty_df=dirty_df,
                                )
                            )
                            continue

                        results.append(
                            self._failure_row(
                                rule_id,
                                error_id,
                                domain,
                                target_domain,
                                usubjid,
                                variable,
                                csv_row_number,
                                f"{variable} not found in original or dirty CSV",
                            )
                        )
                        continue

                        

                    if variable not in dirty_df.columns:
                        results.append(
                            self._failure_row(
                                rule_id,
                                error_id,
                                domain,
                                target_domain,
                                usubjid,
                                variable,
                                csv_row_number,
                                f"{variable} not found in dirty CSV",
                            )
                        )
                        continue

                    if pandas_index >= len(original_df) or pandas_index >= len(dirty_df):
                        results.append(
                            self._failure_row(
                                rule_id,
                                error_id,
                                domain,
                                target_domain,
                                usubjid,
                                variable,
                                csv_row_number,
                                "Row index out of range",
                            )
                        )
                        continue

                    actual_original = self._normalize_value(
                        original_df.iloc[pandas_index][variable]
                    )

                    # If there is no row identifier (USUBJID/Row Index),
                    # validate the new column at dataset level.

                    if (
                        not usubjid
                        and (
                            pd.isna(row_index)
                            or str(row_index).strip() == ""
                        )
                    ):

                        actual_values = (
                            dirty_df[variable]
                            .dropna()
                            .astype(str)
                            .str.strip()
                            .unique()
                            .tolist()
                        )

                        actual_dirty = ", ".join(actual_values)

                    else:

                        dirty_row = self._find_matching_row(
                            original_df,
                            dirty_df,
                            pandas_index,
                            target_domain,
                            usubjid,
                        )

                        if dirty_row is not None:

                            actual_dirty = self._normalize_value(
                                dirty_row[variable]
                            )

                        else:

                            actual_dirty = ""

                    original_match = self._values_match(
                        actual_original,
                        expected_original,
                    )
                    dirty_match = self._values_match(
                        actual_dirty,
                        expected_injected,
                    )

                    imputation_match = original_match and dirty_match

                    results.append(
                        {
                            ReportColumn.RULE_ID: rule_id,
                            ReportColumn.ERROR_ID: error_id,
                            ReportColumn.AUDIT_DOMAIN: domain,
                            ReportColumn.TARGET_DOMAIN: target_domain,
                            ReportColumn.USUBJID: usubjid,
                            ReportColumn.VARIABLE: variable,
                            ReportColumn.AUDIT_ROW_INDEX: row_index,
                            ReportColumn.CSV_ROW_INDEX_CHECKED: csv_row_number,
                            ReportColumn.EXPECTED_ORIGINAL: expected_original,
                            ReportColumn.ACTUAL_ORIGINAL: actual_original,
                            ReportColumn.EXPECTED_DIRTY: expected_injected,
                            ReportColumn.ACTUAL_DIRTY: actual_dirty,
                            ReportColumn.ORIGINAL_MATCH: (
                                MatchResult.YES if original_match else MatchResult.NO
                            ),
                            ReportColumn.DIRTY_MATCH: (
                                MatchResult.YES if dirty_match else MatchResult.NO
                            ),
                            ReportColumn.IMPUTATION_MATCH: (
                                MatchResult.YES if imputation_match else MatchResult.NO
                            ),
                            ReportColumn.VALIDATION_STATUS: (
                                ValidationStatus.PASS
                                if imputation_match
                                else ValidationStatus.FAIL
                            ),
                            ReportColumn.COMMENTS: (
                                "Imputation verified successfully"
                                if imputation_match
                                else "Original or dirty value mismatch"
                            ),
                        }
                    )

            results_df = pd.DataFrame(results)

            return results_df

        except Exception as ex:
            error(f"Original vs dirty comparison failed : {ex}")
            raise

    def _load_csv_data(
        self,
        target_domain: str,
        original_file: Path,
        dirty_file: Path,
        csv_cache: dict,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        Load original and dirty CSV files using an in-memory cache.

        Each domain is loaded only once during comparison.
        """

        if target_domain not in csv_cache:
            csv_cache[target_domain] = (
                pd.read_csv(
                    original_file,
                    dtype=str,
                    keep_default_na=False,
                ).apply(lambda column: column.str.strip()),
                pd.read_csv(
                    dirty_file,
                    dtype=str,
                    keep_default_na=False,
                ).apply(lambda column: column.str.strip()),
            )

        return csv_cache[target_domain]


    def _parse_variables_modified(
        self,
        detail_row: pd.Series,
    ) -> dict:
        """
        Parse the variables_modified JSON from the audit row.

        Returns
        -------
        dict
            Parsed variables_modified dictionary.

        Raises
        ------
        json.JSONDecodeError
            If the JSON content is invalid.
        """
        return json.loads(
            str(detail_row.get("variables_modified", "{}"))
        )


    def _get_row_indexes(
        self,
        detail_row: pd.Series,
    ) -> tuple[int | None, int | str, int | None]:
        """
        Extract row index information from the audit row.
        """

        row_index_value = detail_row.get("row_index", "")

        row_index = None
        csv_row_number = ""
        pandas_index = None

        if not pd.isna(row_index_value) and str(row_index_value).strip() != "":
            row_index = int(float(row_index_value))
            csv_row_number = row_index + ROW_INDEX_OFFSET
            pandas_index = row_index

        return row_index, csv_row_number, pandas_index
    
    
    def _get_target_domain(
        self,
        audit_domain: str,
        variables_modified: dict,
    ) -> str:
        """Resolve the target domain from the modified variables."""
        for key in variables_modified.keys():
            key = str(key).strip().upper()
            if key in SDTM_DOMAINS:
                return key

        return audit_domain.strip().upper()

    


    # ------------------------------------------------------------------
    # Shared success-path result-row builder.
    #
    # All _validate_* methods below share the same ~17-key result shape
    # (mirrors the columns of the "Imputation Results" report sheet).
    # Each caller computes its own field values exactly as before; this
    # helper only removes the duplicated dict-literal boilerplate.
    # ------------------------------------------------------------------

    

    def _build_result_row(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        usubjid: str,
        variable: str,
        audit_row_index,
        csv_row_index_checked,
        expected_original_value,
        actual_original_value,
        expected_injected_value,
        actual_dirty_value,
        original_match: str,
        dirty_match: str,
        imputation_match: str,
        validation_status: str,
        comments: str,
    ) -> dict:
        return {
            ReportColumn.RULE_ID: rule_id,
            ReportColumn.ERROR_ID: error_id,
            ReportColumn.AUDIT_DOMAIN: audit_domain,
            ReportColumn.TARGET_DOMAIN: target_domain,
            ReportColumn.USUBJID: usubjid,
            ReportColumn.VARIABLE: variable,
            ReportColumn.AUDIT_ROW_INDEX: audit_row_index,
            ReportColumn.CSV_ROW_INDEX_CHECKED: csv_row_index_checked,
            ReportColumn.EXPECTED_ORIGINAL: expected_original_value,
            ReportColumn.ACTUAL_ORIGINAL: actual_original_value,
            ReportColumn.EXPECTED_DIRTY: expected_injected_value,
            ReportColumn.ACTUAL_DIRTY: actual_dirty_value,
            ReportColumn.ORIGINAL_MATCH: original_match,
            ReportColumn.DIRTY_MATCH: dirty_match,
            ReportColumn.IMPUTATION_MATCH: imputation_match,
            ReportColumn.VALIDATION_STATUS: validation_status,
            ReportColumn.COMMENTS: comments,
        }

    def _validate_row_deleted_by_key_value(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        usubjid: str,
        variable: str,
        expected_original: str,
        row_index: int | None,
        csv_row_number: int | str,
        pandas_index: int | None,
        original_df: pd.DataFrame,
        dirty_df: pd.DataFrame,
    ) -> dict:
        """Validate a row-deletion injection based on a key value match."""
        if variable not in original_df.columns:
            return self._failure_row(
                rule_id,
                error_id,
                audit_domain,
                target_domain,
                usubjid,
                variable,
                csv_row_number,
                f"{variable} not found in original CSV",
            )

        if variable not in dirty_df.columns:
            return self._failure_row(
                rule_id,
                error_id,
                audit_domain,
                target_domain,
                usubjid,
                variable,
                csv_row_number,
                f"{variable} not found in dirty CSV",
            )

        original_matches = original_df[
            original_df[variable]
            .astype(str)
            .str.strip()
            .eq(expected_original)
        ]

        dirty_matches = dirty_df[
            dirty_df[variable]
            .astype(str)
            .str.strip()
            .eq(expected_original)
        ]

        original_exists = not original_matches.empty
        dirty_exists = not dirty_matches.empty
        imputation_match = original_exists and not dirty_exists

        return self._build_result_row(
            rule_id=rule_id,
            error_id=error_id,
            audit_domain=audit_domain,
            target_domain=target_domain,
            usubjid=usubjid,
            variable=variable,
            audit_row_index=row_index,
            csv_row_index_checked=csv_row_number,
            expected_original_value=f"Row where {variable}={expected_original}",
            actual_original_value=(
                "Row present in original"
                if original_exists
                else "Row not present in original"
            ),
            expected_injected_value="Entire row deleted",
            actual_dirty_value=(
                "Row still present in dirty"
                if dirty_exists
                else "Entire row deleted from dirty"
            ),
            original_match="Yes" if original_exists else "No",
            dirty_match="Yes" if not dirty_exists else "No",
            imputation_match="Yes" if imputation_match else "No",
            validation_status="PASS" if imputation_match else "FAIL",
            comments=(
                f"Entire row containing {variable}={expected_original} "
                "deleted successfully"
                if imputation_match
                else (
                    f"Entire row containing {variable}={expected_original} "
                    "was not deleted correctly"
                )
            ),
        )

    def _validate_delete_row_by_index(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        usubjid: str,
        row_index: int | None,
        csv_row_number: int | str,
        pandas_index: int | None,
        original_df: pd.DataFrame,
        dirty_df: pd.DataFrame,
    ) -> dict:
        """Validate a row-deletion injection using the audit row index."""
        if pandas_index is None:
            return self._failure_row(
                rule_id,
                error_id,
                audit_domain,
                target_domain,
                usubjid,
                "__row_deleted__",
                csv_row_number,
                "row_index missing for delete_row validation",
            )

        if pandas_index >= len(original_df):
            return self._failure_row(
                rule_id,
                error_id,
                audit_domain,
                target_domain,
                usubjid,
                "__row_deleted__",
                csv_row_number,
                "Row index out of range for delete_row validation",
            )

        original_row = original_df.iloc[pandas_index].astype(str).str.strip()

        common_columns = [
            col for col in original_df.columns if col in dirty_df.columns
        ]

        row_exists_in_dirty = (
            dirty_df[common_columns]
            .astype(str)
            .apply(lambda col: col.str.strip())
            .eq(original_row[common_columns])
            .all(axis=1)
            .any()
        )

        imputation_match = not row_exists_in_dirty

        return self._build_result_row(
            rule_id=rule_id,
            error_id=error_id,
            audit_domain=audit_domain,
            target_domain=target_domain,
            usubjid=usubjid,
            variable="__row_deleted__",
            audit_row_index=row_index,
            csv_row_index_checked=csv_row_number,
            expected_original_value="Row present in original",
            actual_original_value="Present",
            expected_injected_value="Row removed from dirty",
            actual_dirty_value=(
                "Still present" if row_exists_in_dirty else "Removed"
            ),
            original_match="Yes",
            dirty_match="Yes" if imputation_match else "No",
            imputation_match="Yes" if imputation_match else "No",
            validation_status="PASS" if imputation_match else "FAIL",
            comments=(
                "Delete row imputation verified successfully"
                if imputation_match
                else "Deleted row still exists in dirty CSV"
            ),
        )

    def _validate_row_count_change(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        usubjid: str,
        variable: str,
        values: dict,
        original_df: pd.DataFrame,
        dirty_df: pd.DataFrame,
    ) -> dict:
        """Validate row-count changes between original and dirty data."""
        expected_original_text = self._normalize_value(
            values.get(AuditKey.ORIGINAL, "")
        )
        expected_injected_text = self._normalize_value(
            values.get(AuditKey.INJECTED, "")
        )

        expected_original_count = self._extract_row_count(expected_original_text)
        expected_dirty_count = self._extract_row_count(expected_injected_text)

        actual_original_count = len(original_df)
        actual_dirty_count = len(dirty_df)

        original_match = actual_original_count >= expected_original_count
        dirty_match = actual_dirty_count <= expected_dirty_count
        imputation_match = dirty_match

        return self._build_result_row(
            rule_id=rule_id,
            error_id=error_id,
            audit_domain=audit_domain,
            target_domain=target_domain,
            usubjid=usubjid,
            variable=variable,
            audit_row_index="",
            csv_row_index_checked="",
            expected_original_value=expected_original_text,
            actual_original_value=f"{actual_original_count} rows",
            expected_injected_value=expected_injected_text,
            actual_dirty_value=f"{actual_dirty_count} rows",
            original_match="Yes" if original_match else "No",
            dirty_match="Yes" if dirty_match else "No",
            imputation_match="Yes" if imputation_match else "No",
            validation_status="PASS" if imputation_match else "FAIL",
            comments=(
                "Cumulative row-count validation accepted"
                if imputation_match
                else "Cumulative row-count mismatch"
            ),
        )

    def _validate_duplicate_row(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        usubjid: str,
        row_index: int,
        csv_row_number: int,
        pandas_index: int,
        original_df: pd.DataFrame,
        dirty_df: pd.DataFrame,
    ) -> dict:
        """Validate that a duplicate-row injection was applied correctly."""

        # USUBJID is required only for SV duplicate validation.
        if (
            target_domain.upper() == "SV"
            and (
                "USUBJID" not in original_df.columns
                or "USUBJID" not in dirty_df.columns
            )
        ):
            return self._failure_row(
            rule_id,
            error_id,
            audit_domain,
            target_domain,
            usubjid,
            AuditKey.ROW,
            csv_row_number,
            "USUBJID column missing for duplicate row validation",
        )

        if (
            target_domain.upper() == "SV"
            and "VISITNUM" in original_df.columns
            and "VISITNUM" in dirty_df.columns
        ):

            if (
                pandas_index is None
                or pandas_index < 0
                or pandas_index >= len(original_df)
            ):
                return self._failure_row(
                    rule_id,
                    error_id,
                    audit_domain,
                    target_domain,
                    usubjid,
                    AuditKey.ROW,
                    csv_row_number,
                    (
                        f"Row index {pandas_index} is out of bounds "
                        f"(Original {target_domain}.csv has {len(original_df)} rows)"
                    ),
                )

            visitnum = self._normalize_value(
                original_df.iloc[pandas_index]["VISITNUM"]
            )

            original_count = (
                (
                    original_df["USUBJID"].astype(str).str.strip()
                    == usubjid
                )
                & (
                    original_df["VISITNUM"].astype(str).str.strip()
                    == visitnum
                )
            ).sum()

            dirty_count = (
                (
                    dirty_df["USUBJID"].astype(str).str.strip()
                    == usubjid
                )
                & (
                    dirty_df["VISITNUM"].astype(str).str.strip()
                    == visitnum
                )
            ).sum()

            duplicate_key = f"USUBJID={usubjid}, VISITNUM={visitnum}"

        else:

            # -------------------------------------------------------
            # DM duplicate validation
            # Duplicate should be identified by USUBJID
            # -------------------------------------------------------
            if (
                target_domain.upper() == "DM"
                and "USUBJID" in original_df.columns
                and "USUBJID" in dirty_df.columns
            ):

                original_count = (
                    original_df["USUBJID"]
                    .astype(str)
                    .str.strip()
                    .eq(usubjid.strip())
                    .sum()
                )

                dirty_count = (
                    dirty_df["USUBJID"]
                    .astype(str)
                    .str.strip()
                    .eq(usubjid.strip())
                    .sum()
                )

                duplicate_key = f"USUBJID={usubjid}"

            else:

                if (
                    pandas_index is None
                    or pandas_index < 0
                    or pandas_index >= len(original_df)
                ):
                    return self._failure_row(
                        rule_id,
                        error_id,
                        audit_domain,
                        target_domain,
                        usubjid,
                        AuditKey.ROW,
                        csv_row_number,
                        (
                            f"Row index {pandas_index} is out of bounds "
                            f"(Original {target_domain}.csv has {len(original_df)} rows)"
                        ),
                    )

            # Get the complete original row
            original_row = (
                original_df.iloc[pandas_index]
                .fillna("")
                .astype(str)
            )

            # Count occurrences of the complete row in Original
            original_count = (
                original_df
                .fillna("")
                .astype(str)
                .eq(original_row)
                .all(axis=1)
                .sum()
            )

            # Count occurrences of the same complete row in Dirty
            dirty_count = (
                dirty_df
                .fillna("")
                .astype(str)
                .eq(original_row)
                .all(axis=1)
                .sum()
            )

            duplicate_key = f"Complete Row @ CSV Row {csv_row_number}"

        original_match = original_count == 1
        dirty_match = dirty_count > 1
        imputation_match = original_match and dirty_match

        return self._build_result_row(
            rule_id=rule_id,
            error_id=error_id,
            audit_domain=audit_domain,
            target_domain=target_domain,
            usubjid=usubjid,
            variable=AuditKey.ROW,
            audit_row_index=row_index,
            csv_row_index_checked=csv_row_number,
            expected_original_value="unique",
            actual_original_value=f"{duplicate_key}; count={original_count}",
            expected_injected_value="duplicated",
            actual_dirty_value=f"{duplicate_key}; count={dirty_count}",
            original_match="Yes" if original_match else "No",
            dirty_match="Yes" if dirty_match else "No",
            imputation_match="Yes" if imputation_match else "No",
            validation_status="PASS" if imputation_match else "FAIL",
            comments=(
                "Duplicate row injection verified successfully"
                if imputation_match
                else "Duplicate row injection mismatch"
            ),
        )

    def _validate_using_usubjid(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        usubjid: str,
        variable: str,
        expected_original: str,
        expected_injected: str,
        original_df: pd.DataFrame,
        dirty_df: pd.DataFrame,
    ) -> dict:
        """Validate an injected change using USUBJID-based row matching."""
        if "USUBJID" not in original_df.columns or "USUBJID" not in dirty_df.columns:
            return self._failure_row(
                rule_id,
                error_id,
                audit_domain,
                target_domain,
                usubjid,
                variable,
                "",
                "row_index missing and USUBJID column unavailable",
            )

        original_rows = original_df[
            original_df["USUBJID"].astype(str).str.strip() == usubjid
        ]

        dirty_rows = dirty_df[
            dirty_df["USUBJID"].astype(str).str.strip() == usubjid
        ]

        if original_rows.empty or dirty_rows.empty:
            return self._failure_row(
                rule_id,
                error_id,
                audit_domain,
                target_domain,
                usubjid,
                variable,
                "",
                "USUBJID not found in original or dirty CSV",
            )

        if variable not in original_rows.columns or variable not in dirty_rows.columns:
            return self._failure_row(
                rule_id,
                error_id,
                audit_domain,
                target_domain,
                usubjid,
                variable,
                "",
                f"{variable} not found while validating with USUBJID",
            )

        actual_original = self._normalize_value(original_rows.iloc[0][variable])
        actual_dirty = self._normalize_value(dirty_rows.iloc[0][variable])

        original_match = self._values_match(actual_original, expected_original)
        dirty_match = self._values_match(actual_dirty, expected_injected)
        imputation_match = original_match and dirty_match

        return self._build_result_row(
            rule_id=rule_id,
            error_id=error_id,
            audit_domain=audit_domain,
            target_domain=target_domain,
            usubjid=usubjid,
            variable=variable,
            audit_row_index="",
            csv_row_index_checked="",
            expected_original_value=expected_original,
            actual_original_value=actual_original,
            expected_injected_value=expected_injected,
            actual_dirty_value=actual_dirty,
            original_match="Yes" if original_match else "No",
            dirty_match="Yes" if dirty_match else "No",
            imputation_match="Yes" if imputation_match else "No",
            validation_status="PASS" if imputation_match else "FAIL",
            comments=(
                "USUBJID-based validation successful"
                if imputation_match
                else "USUBJID-based value mismatch"
            ),
        )

    def _failure_row(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        usubjid: str,
        variable: str,
        csv_row_number: int | str,
        comments: str,
    ) -> dict:
        return {
            ReportColumn.RULE_ID: rule_id,
            ReportColumn.ERROR_ID: error_id,
            ReportColumn.AUDIT_DOMAIN: audit_domain,
            ReportColumn.TARGET_DOMAIN: target_domain,
            ReportColumn.USUBJID: usubjid,
            ReportColumn.VARIABLE: variable,
            ReportColumn.CSV_ROW_INDEX_CHECKED: csv_row_number,
            ReportColumn.IMPUTATION_MATCH: MatchResult.NO,
            ReportColumn.VALIDATION_STATUS: ValidationStatus.FAIL,
            ReportColumn.COMMENTS: comments,
        }

    def _normalize_value(self, value: object) -> str:
        """Normalize values before comparing original and dirty data."""
        value = "" if pd.isna(value) else str(value).strip()

        if not self._looks_like_date(value):
            return value

        for date_format in ("%Y-%m-%d", "%d-%m-%Y"):
            parsed_date = pd.to_datetime(
                value,
                format=date_format,
                errors="coerce",
            )

            if pd.notna(parsed_date):
                return parsed_date.strftime("%Y-%m-%d")

        return value

    def _values_match(self, actual: str, expected: str) -> bool:
        """Compare two values after normalization."""
        return self._normalize_value(actual) == self._normalize_value(expected)

    def _looks_like_date(self, value: str) -> bool:
        """Check whether the supplied value resembles a date."""
        return "-" in value and len(value) >= 8

    def _find_matching_row(
        self,
        original_df,
        dirty_df,
        pandas_index,
        domain,
        usubjid=None,
    ):
        """Find the matching dirty-row candidate using row index or key columns."""
        """
        Finds the matching row in the dirty dataset.

        Priority:
        1. Row Index
        2. USUBJID
        3. Domain-specific key
        """

        # -----------------------------
        # 1. Use Row Index
        # -----------------------------
        if pandas_index is not None:

            if pandas_index < len(dirty_df):

                return dirty_df.iloc[pandas_index]

        # -----------------------------
        # 2. Use USUBJID
        # -----------------------------
        if (
            usubjid
            and "USUBJID" in dirty_df.columns
        ):

            rows = dirty_df[
                dirty_df["USUBJID"]
                .astype(str)
                .str.strip()
                == str(usubjid).strip()
            ]

            if not rows.empty:

                return rows.iloc[0]

        # -----------------------------
        # 3. Domain Specific Keys
        # -----------------------------

        key_columns = {

            "TS": "TSPARMCD",
            "TA": "ARMCD",
            "TV": "VISITNUM",
            "TI": "IETESTCD",
            "TE": "ETCD",

        }

        if domain in key_columns:

            key = key_columns[domain]

            if key in original_df.columns and key in dirty_df.columns:

                value = original_df.iloc[pandas_index][key]

                rows = dirty_df[
                    dirty_df[key]
                    .astype(str)
                    .str.strip()
                    == str(value).strip()
                ]

                if not rows.empty:

                    return rows.iloc[0]

        return None

    def _validate_drop_domain(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        original_file,
        dirty_file,
    ) -> dict:
        """Validate a full-domain deletion injection."""

        original_exists = original_file.exists()
        dirty_exists = dirty_file.exists()

        original_match = original_exists
        dirty_match = not dirty_exists

        imputation_match = original_match and dirty_match

        return self._build_result_row(
            rule_id=rule_id,
            error_id=error_id,
            audit_domain=audit_domain,
            target_domain=target_domain,
            usubjid="",
            variable="__domain__",
            audit_row_index="",
            csv_row_index_checked="",
            expected_original_value="Domain exists",
            actual_original_value=(
                "Present" if original_exists else "Missing"
            ),
            expected_injected_value="removed",
            actual_dirty_value=(
                "Missing" if not dirty_exists else "Present"
            ),
            original_match="Yes" if original_match else "No",
            dirty_match="Yes" if dirty_match else "No",
            imputation_match="Yes" if imputation_match else "No",
            validation_status="PASS" if imputation_match else "FAIL",
            comments=(
                "Domain successfully removed"
                if imputation_match
                else "Domain removal mismatch"
            ),
        )

    def _validate_drop_column(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        variable: str,
        original_df: pd.DataFrame,
        dirty_df: pd.DataFrame,
    ) -> dict:
        """Validate a dropped-column injection."""

        original_exists = variable in original_df.columns
        dirty_exists = variable in dirty_df.columns

        original_match = original_exists
        dirty_match = not dirty_exists

        imputation_match = (
            original_match
            and dirty_match
        )

        return self._build_result_row(
            rule_id=rule_id,
            error_id=error_id,
            audit_domain=audit_domain,
            target_domain=target_domain,
            usubjid="",
            variable=variable,
            audit_row_index="",
            csv_row_index_checked="",
            expected_original_value="present",
            actual_original_value=(
                "present"
                if original_exists
                else "removed"
            ),
            expected_injected_value="removed",
            actual_dirty_value=(
                "removed"
                if not dirty_exists
                else "present"
            ),
            original_match="Yes" if original_match else "No",
            dirty_match="Yes" if dirty_match else "No",
            imputation_match="Yes" if imputation_match else "No",
            validation_status="PASS" if imputation_match else "FAIL",
            comments=(
                "Column successfully removed"
                if imputation_match
                else "Column removal mismatch"
            ),
        )

    def _validate_duplicate_with_mutation(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        variable: str,
        expected_original: str,
        expected_injected: str,
        row_index: int,
        csv_row_number: int,
        pandas_index: int,
        original_df: pd.DataFrame,
        dirty_df: pd.DataFrame,
    ) -> dict:
        """Validate a duplicate-with-mutation injection."""

        if pandas_index is None or pandas_index >= len(original_df):
            return self._failure_row(
                rule_id,
                error_id,
                audit_domain,
                target_domain,
                "",
                variable,
                csv_row_number,
                "Row index out of range",
            )

        # Original row
        original_row = (
            original_df.iloc[pandas_index]
            .fillna("")
            .astype(str)
            .copy()
        )

        # ---------------------------------------------------------
        # Find matching duplicate rows
        # ---------------------------------------------------------

        common_cols = original_df.columns.tolist()

        candidate_rows = dirty_df.copy()

        for col in common_cols:

            candidate_rows = candidate_rows[
                candidate_rows[col]
                .fillna("")
                .astype(str)
                .str.strip()
                ==
                str(original_row[col]).strip()
            ]

        # ---------------------------------------------------------
        # Original value
        # Variable may not exist in Original CSV (SD2238)
        # ---------------------------------------------------------

        if variable in original_df.columns:

            actual_original = self._normalize_value(
            original_row[variable]
        )

        else:

            actual_original = ""

        original_match = self._values_match(
            actual_original,
            expected_original,
        )

        # Create expected duplicated row
        expected_row = original_row.copy()

        # ---------------------------------------------------------
        # If the variable doesn't exist in Original,
        # add it before comparing.
        # ---------------------------------------------------------

        if variable not in expected_row.index:
            expected_row[variable] = ""

        expected_row[variable] = expected_injected

        # Compare complete row
        comparison_df = (
            dirty_df
            .fillna("")
            .astype(str)
        )

        # Add missing columns into expected_row
        for col in comparison_df.columns:

            if col not in expected_row.index:
                expected_row[col] = ""

        # Match column order
        expected_row = expected_row[
            comparison_df.columns
        ]

        # ---------------------------------------------------------
        # Find duplicated row containing injected value
        # ---------------------------------------------------------

        actual_dirty = ""
        dirty_match = False

        for _, row in candidate_rows.iterrows():

            value = self._normalize_value(
                row.get(variable, "")
            )

            if self._values_match(
                value,
                expected_injected,
            ):

                actual_dirty = value
                dirty_match = True
                break

        imputation_match = (
            original_match
            and dirty_match
        )

        return self._build_result_row(
            rule_id=rule_id,
            error_id=error_id,
            audit_domain=audit_domain,
            target_domain=target_domain,
            usubjid="",
            variable=variable,
            audit_row_index=row_index,
            csv_row_index_checked=csv_row_number,
            expected_original_value=expected_original,
            actual_original_value=actual_original,
            expected_injected_value=expected_injected,
            actual_dirty_value=actual_dirty,
            original_match="Yes" if original_match else "No",
            dirty_match="Yes" if dirty_match else "No",
            imputation_match="Yes" if imputation_match else "No",
            validation_status="PASS" if imputation_match else "FAIL",
            comments=(
                "Duplicate with mutation verified successfully"
                if imputation_match
                else "Duplicate with mutation mismatch"
            ),
        )



    def _validate_add_column(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        usubjid: str,
        variable: str,
        row_index,
        csv_row_number,
        pandas_index,
        expected_injected: str,
        original_df: pd.DataFrame,
        dirty_df: pd.DataFrame,
    ) -> dict:
        """Validate a new column injection."""

        if (
            not usubjid
            and (
                pd.isna(row_index)
                or str(row_index).strip() == ""
            )
        ):
            actual_values = (
                dirty_df[variable]
                .dropna()
                .astype(str)
                .str.strip()
                .unique()
                .tolist()
            )

            actual_dirty = ", ".join(actual_values)

            dirty_match = any(
                self._values_match(value, expected_injected)
                for value in actual_values
            )

        else:
            dirty_row = self._find_matching_row(
                original_df,
                dirty_df,
                pandas_index,
                target_domain,
                usubjid,
            )

            if dirty_row is not None:
                actual_dirty = self._normalize_value(
                dirty_row[variable]
                )
            else:
                actual_dirty = ""

            dirty_match = self._values_match(
                actual_dirty,
                expected_injected,
            )

        return self._build_result_row(
            rule_id=rule_id,
            error_id=error_id,
            audit_domain=audit_domain,
            target_domain=target_domain,
            usubjid=usubjid,
            variable=variable,
            audit_row_index=row_index,
            csv_row_index_checked=csv_row_number,
            expected_original_value="Column not present in original",
            actual_original_value="Column not present in original",
            expected_injected_value=expected_injected,
            actual_dirty_value=actual_dirty,
            original_match="Yes",
            dirty_match="Yes" if dirty_match else "No",
            imputation_match="Yes" if dirty_match else "No",
            validation_status="PASS" if dirty_match else "FAIL",
            comments=(
                "New column injection verified successfully"
                if dirty_match
                else "New column injection mismatch"
            ),
    )

    def _validate_value_change(
        self,
        rule_id: str,
        error_id: str,
        audit_domain: str,
        target_domain: str,
        usubjid: str,
        variable: str,
        row_index,
        csv_row_number,
        pandas_index,
        expected_original,
        expected_injected,
        original_df: pd.DataFrame,
        dirty_df: pd.DataFrame,
    ) -> dict:
        pass