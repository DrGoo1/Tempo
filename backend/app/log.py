from __future__ import annotations
import logging
from .settings import settings

_STREAM_FORMATTER = logging.Formatter("[%(levelname)s] %(name)s: %(message)s")
_FILE_HANDLER: logging.Handler | None = None


def _get_file_handler() -> logging.Handler:
    global _FILE_HANDLER
    if _FILE_HANDLER is None:
        log_dir = settings.cache_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        file_path = log_dir / "backend.log"
        handler = logging.FileHandler(file_path, encoding="utf-8")
        handler.setFormatter(_STREAM_FORMATTER)
        _FILE_HANDLER = handler
    return _FILE_HANDLER


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(_STREAM_FORMATTER)
        logger.addHandler(stream_handler)
    if _get_file_handler() not in logger.handlers:
        logger.addHandler(_get_file_handler())
    logger.setLevel(logging.INFO)
    return logger
