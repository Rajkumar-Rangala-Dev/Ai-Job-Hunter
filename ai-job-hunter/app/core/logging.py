"""
app/core/logging.py
Structured logging via loguru — file rotation + console.
"""
import sys
from loguru import logger
from app.core.config import get_settings


def setup_logging() -> None:
    settings = get_settings()
    logger.remove()

    fmt = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
        "<level>{message}</level>"
    )

    # Console
    logger.add(
        sys.stdout,
        format=fmt,
        level="DEBUG" if settings.debug else "INFO",
        colorize=True,
    )

    # Rotating file — 10 MB cap, 7-day retention
    logger.add(
        settings.log_path / "app.log",
        format=fmt,
        level="DEBUG",
        rotation="10 MB",
        retention="7 days",
        compression="zip",
    )

    # Separate error log
    logger.add(
        settings.log_path / "errors.log",
        format=fmt,
        level="ERROR",
        rotation="5 MB",
        retention="30 days",
        compression="zip",
    )
