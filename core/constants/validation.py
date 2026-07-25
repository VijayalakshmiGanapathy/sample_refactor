class ValidationStatus:
    PASS = "PASS"
    FAIL = "FAIL"
    SKIPPED = "SKIPPED"

    SELF_VALIDATION_FAILED = "SELF VALIDATION FAILED"


class MatchResult:
    YES = "Yes"
    NO = "No"
    NOT_APPLICABLE = "N/A"


class AuditStatus:
    FAILED_SELF_VALIDATION = "failed_self_validation"