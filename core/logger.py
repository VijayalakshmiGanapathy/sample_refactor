"""
Logging utilities.
"""

import uuid
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler

from config import LOG_FOLDER

LOG_FOLDER.mkdir(exist_ok=True)

LOG_FILE = LOG_FOLDER / "automation.log"

MAX_LOG_SIZE = 10 * 1024 * 1024      # 10 MB
BACKUP_COUNT = 5

EXECUTION_ID = (
    f"RUN-{datetime.now():%Y%m%d-%H%M%S}-"
    f"{uuid.uuid4().hex[:4].upper()}"
)

logger = logging.getLogger("td_val_auto")
logger.setLevel(logging.INFO)
logger.handlers.clear()

formatter = logging.Formatter(
    "%(asctime)s | %(message)s",
    "%Y-%m-%d %H:%M:%S"
)

file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=MAX_LOG_SIZE,
    backupCount=BACKUP_COUNT,
    encoding="utf-8",
)
file_handler.setFormatter(formatter)

console_handler = logging.StreamHandler()
console_handler.setFormatter(logging.Formatter("%(message)s"))

logger.addHandler(file_handler)
logger.addHandler(console_handler)


def _write(level, message):

    text = f"{EXECUTION_ID} | {level:<7} | {message}"

    logger.info(text)


def separator():

    _write("INFO", "-" * 70)


def section(title: str):

    line = "=" * 60

    info(line)

    info(title)

    info(line)


def subitem(text: str):

    info(f"    • {text}")


def blank():

    logger.info("")


def info(message):

    _write("INFO", message)


def success(message):

    _write("SUCCESS", message)


def warning(message):

    _write("WARNING", message)


def error(message):

    _write("ERROR", message)


def start_run():

    separator()
    info("TD Validation Automation Started")
    separator()

    return EXECUTION_ID


def end_run():

    separator()
    success("Automation Completed")
    separator()
