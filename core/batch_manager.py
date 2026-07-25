"""
Batch Manager

Responsible for:
- Discovering batches
- Supporting Single / All execution
- Validating original-data / dirty folders
- Locating the latest P21 report (numeric Run-number aware)
- Deriving the Host Generator Key for a batch from the working-rules sheet
- Building Mode A / Mode B output report paths
"""

from pathlib import Path

import pandas as pd

from config import (
    RUN_MODE,
    SINGLE_BATCH,
    DATA_FOLDER,
    ORIGINAL_DATA_FOLDER,
    DIRTY_FOLDER,
    P21_REPORT_FOLDER,
    MODE_A_REPORT_FOLDER,
    MODE_A_REPORT_PREFIX,
    MODE_B_REPORT_FOLDER,
    MODE_B_REPORT_PREFIX,
)

from core.logger import warning


class BatchManager:

    def __init__(
        self,
        run_mode=None,
        batch=None,
    ):

        self.data_folder = DATA_FOLDER

        self.run_mode = (
            run_mode
            or RUN_MODE
        )

        self.single_batch = (
            batch
            or SINGLE_BATCH
        )

    # ======================================================
    # Batch Discovery
    # ======================================================

    def get_batches(self):

        if self.run_mode.lower() == "single":

            batch = self.data_folder / self.single_batch

            if not batch.exists():
                raise FileNotFoundError(
                    f"Batch not found : {batch}"
                )

            return [batch]

        batches = []

        for folder in sorted(self.data_folder.iterdir()):

            if folder.is_dir():
                batches.append(folder)

        return batches

    # ======================================================
    # Original Data Folder
    # ======================================================

    def get_original_data_folder(self, batch_folder: Path):

        original_data_folder = batch_folder / ORIGINAL_DATA_FOLDER

        if not original_data_folder.exists():

            raise FileNotFoundError(
                f"Original data folder not found : {original_data_folder}"
            )

        csv_files = list(original_data_folder.glob("*.csv"))

        if not csv_files:

            raise FileNotFoundError(
                f"No CSV files found in {original_data_folder}"
            )

        return original_data_folder

    # ======================================================
    # Dirty Folder
    # ======================================================

    def get_dirty_folder(self, batch_folder: Path):

        dirty_folder = batch_folder / DIRTY_FOLDER

        if not dirty_folder.exists():

            raise FileNotFoundError(
                f"Dirty folder not found : {dirty_folder}"
            )

        csv_files = list(dirty_folder.glob("*.csv"))

        if not csv_files:

            raise FileNotFoundError(
                f"No CSV files found in {dirty_folder}"
            )

        return dirty_folder

    # ======================================================
    # Export Summary / Audit Report Paths
    # ======================================================

    def get_export_summary_path(self, batch_folder: Path):

        prefix = batch_folder.name[:3]

        path = batch_folder / f"export_summary_{prefix}.csv"

        if not path.exists():

            raise FileNotFoundError(
                f"Export summary not found : {path}"
            )

        return path

    def get_audit_report_path(self, batch_folder: Path):

        prefix = batch_folder.name[:3]

        path = batch_folder / f"export_audit_report_{prefix}.csv"

        if not path.exists():

            raise FileNotFoundError(
                f"Export audit report not found : {path}"
            )

        return path

    # ======================================================
    # P21 Report Folder
    # ======================================================

    def get_p21_report_folder(self, batch_folder: Path):

        report_folder = batch_folder / P21_REPORT_FOLDER

        # Read-only relative to this program (P21_Run_Auto owns this
        # folder) - only created here if genuinely missing.
        report_folder.mkdir(
            parents=True,
            exist_ok=True,
        )

        return report_folder

    # ======================================================
    # Latest P21 Report (numeric Run-number aware)
    # ======================================================

    def get_latest_p21_report(self, batch_folder: Path):

        report_folder = self.get_p21_report_folder(batch_folder)

        best_file = None
        best_run_number = None

        for file in report_folder.glob("P21_*.xlsx"):

            stem = file.stem

            parts = stem.split("_")

            for part in parts:

                if part.upper().startswith("RUN"):

                    try:

                        number = int(part[3:])

                    except ValueError:
                        continue

                    if best_run_number is None or number > best_run_number:
                        best_run_number = number
                        best_file = file

                    break

        return best_file

    # ======================================================
    # Host Generator Key
    # ======================================================

    def get_host_generator_key(
        self,
        working_rules_df: pd.DataFrame,
        batch_name: str,
    ):
        """
        Derive the Host Generator Key for a batch from its own rows in the
        working-rules sheet.

        - Exactly one distinct key  -> return it.
        - No rows for the batch     -> raise FileNotFoundError.
        - More than one distinct key-> log a warning and return None
          (caller skips the host-key filter entirely, keeping all rows).
        """

        df = working_rules_df.copy()

        df["Batch"] = df["Batch"].astype(str).str.strip()
        df["Host Generator Key"] = df["Host Generator Key"].astype(str).str.strip()

        batch_rows = df[
            df["Batch"].str.lower() == str(batch_name).strip().lower()
        ]

        keys = sorted(
            set(
                batch_rows["Host Generator Key"]
                .dropna()
                .astype(str)
                .str.strip()
            )
        )

        if len(keys) == 0:

            raise FileNotFoundError(
                f"No Host Generator Key found for batch '{batch_name}' "
                "in the working-rules sheet."
            )

        if len(keys) > 1:

            warning(
                f"Batch '{batch_name}' has multiple Host Generator Keys "
                f"({keys}) - skipping host-key filter for this batch."
            )

            return None

        return keys[0]

    # ======================================================
    # Mode A Report Path
    # ======================================================

    def get_mode_a_report_path(self, batch_folder: Path):

        report_folder = batch_folder / MODE_A_REPORT_FOLDER

        report_folder.mkdir(
            parents=True,
            exist_ok=True,
        )

        prefix = batch_folder.name[:3]

        filename = f"{MODE_A_REPORT_PREFIX}_{prefix}.xlsx"

        return report_folder / filename

    # ======================================================
    # Mode B Report Path
    # ======================================================

    def get_mode_b_report_path(self, batch_folder: Path, latest_p21_report: Path):

        if latest_p21_report is None:

            raise FileNotFoundError(
                f"Cannot derive Mode B report name : no P21 report found "
                f"for batch '{batch_folder.name}'."
            )

        report_folder = batch_folder / MODE_B_REPORT_FOLDER

        report_folder.mkdir(
            parents=True,
            exist_ok=True,
        )

        report_name = latest_p21_report.name.replace(
            "P21_",
            f"{MODE_B_REPORT_PREFIX}_",
        )

        return report_folder / report_name

    # ======================================================
    # Batch Information
    # ======================================================

    def get_batch_info(self, batch_folder: Path):

        original_data_folder = self.get_original_data_folder(batch_folder)
        dirty_folder = self.get_dirty_folder(batch_folder)
        p21_report_folder = self.get_p21_report_folder(batch_folder)
        latest_p21_report = self.get_latest_p21_report(batch_folder)

        return {

            "batch_name": batch_folder.name,

            "batch_folder": batch_folder,

            "batch_prefix": batch_folder.name[:3],

            "original_data_folder": original_data_folder,

            "dirty_folder": dirty_folder,

            "export_summary_path": self.get_export_summary_path(batch_folder),

            "audit_report_path": self.get_audit_report_path(batch_folder),

            "p21_report_folder": p21_report_folder,

            "latest_p21_report": latest_p21_report,

            "mode_a_report_path": self.get_mode_a_report_path(batch_folder),
        }
