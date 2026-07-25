"""
TD_Val_Auto Configuration
"""

from pathlib import Path

# ==========================================================
# EXECUTION MODE
# ==========================================================

# Options:
#   "single" -> Process only SINGLE_BATCH
#   "all"    -> Process every batch under DATA_FOLDER
RUN_MODE = "single"

# Used only when RUN_MODE = "single"
SINGLE_BATCH = "B03_DM_arm_age_flags_p1"

# ==========================================================
# VALIDATION MODE
# ==========================================================

# Options:
#   "A"    -> ValidationService / DataComparisonService / ReportWriter
#   "B"    -> TDValidationService / TDReportService
#   "both" -> Run both modes
VALIDATION_MODE = "both"

# ==========================================================
# FOLDER STRUCTURE
# ==========================================================

DATA_FOLDER = Path(r"D:\Test Automation\Data\Batches")
STATIC_FOLDER = Path(r"D:\Test Automation\Data\Static")

ORIGINAL_DATA_FOLDER = "Original_Data"
DIRTY_FOLDER = "imputed"
P21_REPORT_FOLDER = "P21 Report"

MODE_A_REPORT_FOLDER = "TD_Validation_Report"
MODE_B_REPORT_FOLDER = "TD_Validation_Summary"

MODE_A_REPORT_PREFIX = "TD_Validation_Report"
MODE_B_REPORT_PREFIX = "TD_Validation_Summary"

LOG_FOLDER = Path("logs")

LOG_FOLDER.mkdir(exist_ok=True)

# ==========================================================
# WORKING RULES / TEST CASE FILES
# ==========================================================

WORKING_RULES_FILE = STATIC_FOLDER / "VR3_Batches.xlsx"

TEST_CASE_FILE = STATIC_FOLDER / "SDTMIG Rule Test Case.xlsx"

# Production default sheet name. Real numbered batches (B01, B04, ...) live
# on this sheet. There is no silent fallback to a "demo" sheet: pass
# --sheet Batches_Demo explicitly at the CLI when testing against B00_Demo.
WORKING_RULES_SHEET = "Batches"

ISSUE_SUMMARY_SHEET = "Issue Summary"
P21_RULES_SHEET = "Rules"

STUDY_SHEET = "Study"
RULE_SHEET = "Rule Cases"
TEST_CASE_SHEET = "Test Case"

# ==========================================================
# VALIDATION SETTINGS
# ==========================================================

ROW_INDEX_OFFSET = 2
IMPUTATION_MATCH_THRESHOLD = 80.0

SDTM_DOMAINS = {
    "DM", "AE", "DS", "DV", "MH", "EX", "EC", "CM",
    "LB", "VS", "QS", "EG", "IE", "SE", "SV", "TS",
    "TA", "TE", "TI", "TV", "RELREC", "SUPPDM",
}

# ==========================================================
# CONTINUE ON FAILURE
# ==========================================================

CONTINUE_ON_BATCH_FAILURE = True
