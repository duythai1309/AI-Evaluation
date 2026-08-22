from __future__ import annotations

import logging as py_logging
from enum import StrEnum


class LoggingLevel(StrEnum):
    """Supported application logging levels."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"

    @classmethod
    def from_value(
        cls,
        value: str | int | None,
        default: "LoggingLevel | None" = None,
    ) -> "LoggingLevel":
        if default is None:
            default = cls.INFO
        if value is None:
            return default
        if isinstance(value, int):
            return _LEVEL_BY_NUMBER.get(value, default)
        try:
            return cls(value.strip().upper())
        except ValueError:
            return default

    @property
    def number(self) -> int:
        return _LEVEL_TO_NUMBER[self]


_LEVEL_TO_NUMBER: dict[LoggingLevel, int] = {
    LoggingLevel.DEBUG: py_logging.DEBUG,
    LoggingLevel.INFO: py_logging.INFO,
    LoggingLevel.WARNING: py_logging.WARNING,
    LoggingLevel.ERROR: py_logging.ERROR,
    LoggingLevel.CRITICAL: py_logging.CRITICAL,
}

_LEVEL_BY_NUMBER = {number: level for level, number in _LEVEL_TO_NUMBER.items()}


def setup_logging(level: str | int | LoggingLevel | None = None) -> LoggingLevel:
    """Configure root logging and return the normalized level."""

    normalized = (
        level if isinstance(level, LoggingLevel) else LoggingLevel.from_value(level)
    )
    py_logging.basicConfig(
        level=normalized.number,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    py_logging.getLogger().setLevel(normalized.number)
    return normalized
