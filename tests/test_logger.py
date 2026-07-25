"""Unit tests for logging utilities."""

from unittest.mock import MagicMock, patch

import pytest

from core import logger as logger_module


@pytest.fixture
def isolated_logger(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Replace module logger with a mock to assert log side effects."""
    mock_logger = MagicMock()
    monkeypatch.setattr(logger_module, "logger", mock_logger)
    return mock_logger


def test_logger_name() -> None:
    """Module exposes a named logger for downstream handler configuration."""
    assert logger_module.logger.name == "td_val_auto"


def test_logger_level() -> None:
    """Default log level is INFO for operational messages."""
    assert logger_module.logger.level == 20  # logging.INFO


def test_logger_has_handlers() -> None:
    """File and console handlers are attached at import time."""
    assert len(logger_module.logger.handlers) >= 2


def test_execution_id_format() -> None:
    """Execution ID embeds date prefix and a short random suffix."""
    assert logger_module.EXECUTION_ID.startswith("RUN-")
    assert len(logger_module.EXECUTION_ID) > 10


def test_write_logs_message(isolated_logger: MagicMock) -> None:
    """Internal _write always routes through logger.info with execution id."""
    logger_module._write("INFO", "hello")
    isolated_logger.info.assert_called_once()
    assert "hello" in isolated_logger.info.call_args[0][0]


def test_separator(isolated_logger: MagicMock) -> None:
    """separator emits a dashed rule line."""
    logger_module.separator()
    isolated_logger.info.assert_called_once()


def test_section(isolated_logger: MagicMock) -> None:
    """section wraps a title with banner lines."""
    logger_module.section("Batch X")
    assert isolated_logger.info.call_count == 3


def test_subitem(isolated_logger: MagicMock) -> None:
    """subitem prefixes bullet formatting for nested log lines."""
    logger_module.subitem("detail")
    assert "detail" in isolated_logger.info.call_args[0][0]


def test_blank(isolated_logger: MagicMock) -> None:
    """blank writes an empty log line for visual spacing."""
    logger_module.blank()
    isolated_logger.info.assert_called_once_with("")


def test_info(isolated_logger: MagicMock) -> None:
    """info records an INFO-level message."""
    logger_module.info("status")
    assert "status" in isolated_logger.info.call_args[0][0]


def test_success(isolated_logger: MagicMock) -> None:
    """success uses SUCCESS label in the formatted message."""
    logger_module.success("done")
    assert "SUCCESS" in isolated_logger.info.call_args[0][0]


def test_warning(isolated_logger: MagicMock) -> None:
    """warning uses WARNING label in the formatted message."""
    logger_module.warning("careful")
    assert "WARNING" in isolated_logger.info.call_args[0][0]


def test_error(isolated_logger: MagicMock) -> None:
    """error uses ERROR label in the formatted message."""
    logger_module.error("failed")
    assert "ERROR" in isolated_logger.info.call_args[0][0]


def test_start_run(isolated_logger: MagicMock) -> None:
    """start_run returns the execution id and logs startup banners."""
    execution_id = logger_module.start_run()
    assert execution_id == logger_module.EXECUTION_ID
    assert isolated_logger.info.call_count >= 3


def test_end_run(isolated_logger: MagicMock) -> None:
    """end_run logs completion banners."""
    logger_module.end_run()
    assert isolated_logger.info.call_count >= 3
