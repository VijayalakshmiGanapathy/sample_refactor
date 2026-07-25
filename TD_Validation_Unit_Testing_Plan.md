# Production Unit Testing Plan

## SDTM Imputation Check Validation Automation

**Project:** TD Validation Automation (Mode A & Mode B)\
**Testing Framework:** pytest + pytest-mock + unittest.mock\
**Target Coverage:** 95--100% meaningful coverage

------------------------------------------------------------------------

# 1. Objective

The objective is to build a production-quality unit test suite that
verifies correctness, robustness, maintainability, and reliability while
achieving high meaningful coverage.

# 2. Scope

  Module                       Priority
  ---------------------------- ----------
  config.py                    Medium
  logger.py                    Medium
  timer.py                     Medium
  file_reader.py               High
  batch_manager.py             High
  report_writer.py             High
  td_report_service.py         High
  data_comparison_service.py   Critical
  validation_service.py        Critical
  td_validation_service.py     Critical
  main.py                      Critical

# 3. Testing Goals

-   Positive scenarios
-   Negative scenarios
-   Edge cases
-   Boundary conditions
-   Exception handling
-   Logging validation
-   File validation
-   JSON validation
-   Excel validation
-   CSV validation
-   Business rule validation

# 4. Test Architecture

``` text
tests/
├── conftest.py
├── fixtures/
├── test_config.py
├── test_logger.py
├── test_timer.py
├── test_file_reader.py
├── test_batch_manager.py
├── test_report_writer.py
├── test_td_report_service.py
├── test_data_comparison_service.py
├── test_validation_service.py
├── test_td_validation_service.py
└── test_main.py
```

# 5. Mocking Strategy

Mock all external dependencies:

-   pathlib.Path
-   pandas.read_csv
-   pandas.read_excel
-   ExcelWriter
-   json.load / json.loads
-   logging
-   datetime
-   perf_counter
-   open()
-   shutil
-   os
-   network/browser interactions

# 6. Common Fixtures

Reusable fixtures for:

-   Original DataFrame
-   Dirty DataFrame
-   Working Rules
-   Audit Report
-   Export Summary
-   P21 Issue Summary
-   P21 Rules
-   Rule Cases
-   Study
-   Test Case
-   Manifest JSON
-   Temporary folders using tmp_path

# 7. Module-wise Test Plan

## config.py

-   Constants
-   Enums
-   Paths
-   Thresholds

## logger.py

-   info
-   warning
-   error
-   success
-   separator
-   section
-   start_run
-   end_run

## timer.py

-   start
-   stop
-   elapsed
-   reset

## file_reader.py

-   CSV success/failure
-   Excel success/failure
-   Missing sheet
-   Empty workbook
-   clean_columns

## batch_manager.py

-   Batch discovery
-   Folder validation
-   Report paths
-   Latest P21 report
-   Host generator key

## report_writer.py

-   Workbook generation
-   Formatting
-   Filters
-   Freeze panes
-   Auto width
-   Existing report replacement

## td_report_service.py

-   Summary generation
-   Serial numbers
-   Report writing
-   Exception handling

## data_comparison_service.py

Largest module.

Cover: - CSV loading - Cache - JSON parsing - Primitive validations -
Drop Column - Drop Domain - Delete Row - Duplicate Row - Duplicate With
Mutation - Dataset validation - Row validation - USUBJID validation -
Value comparison - Result generation - Helper methods - Exception
handling

## validation_service.py

-   Workflow
-   Rule results
-   Skipped rules
-   Batch summary
-   Report generation

## td_validation_service.py

-   Working Rules
-   SDTMIG
-   P21 validation
-   Rule validation
-   Missing rules

## main.py

-   Mode A
-   Mode B
-   Both
-   Invalid mode
-   Failure handling

# 8. Execution Order

1.  config.py
2.  logger.py
3.  timer.py
4.  file_reader.py
5.  batch_manager.py
6.  report_writer.py
7.  td_report_service.py
8.  data_comparison_service.py
9.  validation_service.py
10. td_validation_service.py
11. main.py

# 9. Coverage Goals

-   Statement Coverage: 100%
-   Branch Coverage: 95--100%
-   Function Coverage: 100%
-   Exception Coverage: 100%
-   Business Logic Coverage: 100%

# 10. Deliverables

Each module will include:

-   Source analysis
-   Dependency analysis
-   Branch analysis
-   Test scenario matrix
-   Mocking strategy
-   Fixtures
-   Production-quality pytest module
-   Coverage estimate
-   Refactoring suggestions (only if required)
