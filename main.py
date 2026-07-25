"""
TD Validation Automation

Author : Minaz Syed
"""

from pathlib import Path
import sys

PROJECT_ROOT = (
    Path(__file__).resolve().parent.parent
)

if str(PROJECT_ROOT) not in sys.path:

    sys.path.insert(
        0,
        str(PROJECT_ROOT),
    )

import pandas as pd

import config

from config import (
    CONTINUE_ON_BATCH_FAILURE,
    WORKING_RULES_FILE,
)

from Metric_Logger.metric_logger import (
    PerformanceMonitor,
)

from core.batch_manager import BatchManager
from core.validation_service import ValidationService
from core.td_validation_service import TDValidationService
from core.td_report_service import TDReportService

from core.logger import (
    separator,
    section,
    info,
    success,
    warning,
    error,
)

from core.timer import StepTimer


def main(
    run_mode=None,
    batch=None,
    log_id=None,
    mode=None,
    sheet=None,
    host_generator_key=None,
):

    separator()

    info("Starting TD Validation Automation")

    mode = mode or config.VALIDATION_MODE

    if mode not in ("A", "B", "both"):

        error(f"Invalid --mode '{mode}'. Expected one of: A, B, both.")

        return

    info(f"Validation Mode : {mode}")

    batch_manager = BatchManager(
        run_mode=run_mode,
        batch=batch,
    )

    validation_service = ValidationService()
    td_validation_service = TDValidationService()
    td_report_service = TDReportService()

    batches = batch_manager.get_batches()

    info(f"Found {len(batches)} batch(es).")

    successful = 0
    failed = 0
    mode_a_reports = 0
    mode_b_reports = 0

    overall_timer = StepTimer()
    overall_timer.start()

    monitor = PerformanceMonitor(
        log_id=log_id,
    )
    monitor.start()

    for batch_folder in batches:

        try:

            batch_info = batch_manager.get_batch_info(batch_folder)

            section(f"Study : {batch_info['batch_name']}")

            resolved_sheet = sheet or config.WORKING_RULES_SHEET

            info(f"Working Rules Sheet : {resolved_sheet}")

            if host_generator_key:

                resolved_host_key = host_generator_key

            else:

                working_rules_df = pd.read_excel(
                    WORKING_RULES_FILE,
                    sheet_name=resolved_sheet,
                )

                resolved_host_key = batch_manager.get_host_generator_key(
                    working_rules_df,
                    batch_info["batch_name"],
                )

            info(f"Host Generator Key : {resolved_host_key}")

            monitor.capture(
                batch=batch_info["batch_name"],
                step="Before TD Validation",
            )

            timer = StepTimer()
            timer.start()

            mode_a_requested = mode in ("A", "both")
            mode_b_requested = mode in ("B", "both")

            mode_a_ok = not mode_a_requested
            mode_b_ok = not mode_b_requested

            if mode_a_requested:

                try:

                    info("Running Mode A validation...")

                    validation_service.run(
                        batch_folder=batch_info["batch_folder"],
                        batch_name=batch_info["batch_name"],
                        host_generator_key=resolved_host_key,
                        working_rules_sheet=resolved_sheet,
                        original_data_folder=batch_info["original_data_folder"],
                        dirty_folder=batch_info["dirty_folder"],
                        export_summary_path=batch_info["export_summary_path"],
                        audit_report_path=batch_info["audit_report_path"],
                        p21_report_path=batch_info["latest_p21_report"],
                        output_path=batch_info["mode_a_report_path"],
                    )

                    mode_a_reports += 1
                    mode_a_ok = True

                    success("Mode A Validation Completed Successfully.")

                except Exception as ex:

                    error(
                        f"Mode A validation failed for batch "
                        f"{batch_info['batch_name']} : {ex}"
                    )

            if mode_b_requested:

                try:

                    info("Running Mode B validation...")

                    report_df = td_validation_service.validate(
                        batch=batch_info["batch_name"],
                        host_generator_key=resolved_host_key,
                        working_rules_sheet=resolved_sheet,
                    )

                    mode_b_output_path = batch_manager.get_mode_b_report_path(
                        batch_info["batch_folder"],
                        batch_info["latest_p21_report"],
                    )

                    td_report_service.generate_report(
                        batch=batch_info["batch_name"],
                        report_df=report_df,
                        output_file=mode_b_output_path,
                    )

                    mode_b_reports += 1
                    mode_b_ok = True

                    success("Mode B Validation Completed Successfully.")

                except Exception as ex:

                    error(
                        f"Mode B validation failed for batch "
                        f"{batch_info['batch_name']} : {ex}"
                    )

            elapsed = timer.stop()

            monitor.batch_info(
                batch=batch_info["batch_name"],
                td_validation=elapsed,
            )

            monitor.record_step_timeline(
                batch=batch_info["batch_name"],
                step="TD Validation",
                start_time="",
                end_time="",
                duration=elapsed,
            )

            if mode_a_ok and mode_b_ok:

                successful += 1

            elif mode_a_ok or mode_b_ok:

                # "both" mode where only one side succeeded - don't abort
                # the run, but don't count it as a clean success either.
                successful += 1

                warning(
                    f"Batch {batch_info['batch_name']} partially succeeded "
                    "(one requested mode failed)."
                )

            else:

                failed += 1

                error(f"Batch {batch_info['batch_name']} failed all requested modes.")

            info(f"Elapsed Time : {elapsed:.2f} sec")

        except Exception as ex:

            failed += 1

            error(str(ex))

            if not CONTINUE_ON_BATCH_FAILURE:

                raise

    total = overall_timer.stop()

    monitor.stop()

    separator()

    section("Automation Summary")

    success("Automation Completed")

    info(f"Studies Processed : {len(batches)}")

    info(f"Successful        : {successful}")

    info(f"Failed            : {failed}")

    info(f"Mode A Reports    : {mode_a_reports}")

    info(f"Mode B Reports    : {mode_b_reports}")

    info(f"Execution Time    : {total:.2f} sec")

    separator()


if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run-mode",
        default=None,
    )

    parser.add_argument(
        "--batch",
        default=None,
    )

    parser.add_argument(
        "--log-id",
        default=None,
    )

    parser.add_argument(
        "--mode",
        choices=["A", "B", "both"],
        default=None,
    )

    parser.add_argument(
        "--sheet",
        default=None,
    )

    parser.add_argument(
        "--host-generator-key",
        default=None,
    )

    args = parser.parse_args()

    main(
        run_mode=args.run_mode,
        batch=args.batch,
        log_id=args.log_id,
        mode=args.mode,
        sheet=args.sheet,
        host_generator_key=args.host_generator_key,
    )
