import logging

import config

_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
}

_logger = logging.getLogger("server")


def _setup() -> None:
    if _logger.handlers:
        return
    _logger.setLevel(logging.DEBUG)
    _logger.propagate = False

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(threadName)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(config.LOG_FILE, encoding=config.ENCODING)
    file_handler.setFormatter(formatter)
    _logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    _logger.addHandler(console_handler)


def log_event(message: str, level: str = "INFO") -> None:
    _setup()
    _logger.log(_LEVELS.get(level.upper(), logging.INFO), message)
