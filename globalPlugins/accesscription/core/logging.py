# -*- coding: UTF-8 -*-
"""Rotating file log with secret redaction.

The add-on never logs prompts, answers, keys or audio/image content.  Error
details from providers are redacted by ``core.errors`` before they reach here,
and this module applies an extra safety net.
"""

from __future__ import annotations

import logging
import os
import threading

from .text import redactSecrets

__all__ = ["setup", "getLogger", "logPath", "logFolder", "redact"]

LOGGER_NAME = "accesscription"
_MAX_BYTES = 1_000_000
_BACKUPS = 3
_configured = False
_lock = threading.Lock()


class _RedactionFilter(logging.Filter):
	def filter(self, record: logging.LogRecord) -> bool:
		try:
			record.msg = redactSecrets(record.getMessage())
			record.args = ()
		except Exception:
			pass
		return True


class _RotatingFileHandler(logging.FileHandler):
	"""Minimal size-based rotation.

	NVDA's bundled Python does not ship ``logging.handlers``, so the add-on
	cannot rely on ``RotatingFileHandler``.
	"""

	def __init__(self, filename: str, maxBytes: int, backupCount: int, encoding: str = "utf-8") -> None:
		super().__init__(filename, mode="a", encoding=encoding, delay=True)
		self._maxBytes = maxBytes
		self._backupCount = backupCount

	def _rotate(self) -> None:
		if self.stream:
			self.stream.close()
			self.stream = None
		base = self.baseFilename
		for i in range(self._backupCount - 1, 0, -1):
			src, dst = f"{base}.{i}", f"{base}.{i + 1}"
			if os.path.exists(src):
				try:
					os.replace(src, dst)
				except OSError:
					pass
		try:
			if self._backupCount > 0:
				os.replace(base, f"{base}.1")
			else:
				os.remove(base)
		except OSError:
			pass

	def emit(self, record: logging.LogRecord) -> None:
		try:
			if os.path.exists(self.baseFilename) and os.path.getsize(self.baseFilename) >= self._maxBytes:
				self._rotate()
		except OSError:
			pass
		super().emit(record)


def logFolder(dataDir: str) -> str:
	return os.path.join(dataDir, "logs")


def logPath(dataDir: str) -> str:
	return os.path.join(logFolder(dataDir), "accesscription.log")


def setup(dataDir: str, level: str = "info") -> logging.Logger:
	"""Configures the add-on logger once. Safe to call from a worker thread."""
	global _configured
	logger = logging.getLogger(LOGGER_NAME)
	logger.propagate = False
	logger.setLevel(_level(level))
	with _lock:
		if _configured:
			return logger
		folder = logFolder(dataDir)
		try:
			os.makedirs(folder, exist_ok=True)
			handler = _RotatingFileHandler(
				logPath(dataDir),
				maxBytes=_MAX_BYTES,
				backupCount=_BACKUPS,
				encoding="utf-8",
			)
			handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
			handler.addFilter(_RedactionFilter())
			logger.addHandler(handler)
		except Exception:
			# A log must never prevent the add-on from loading.
			pass
		_configured = True
	return logger


def _level(value: str) -> int:
	value = (value or "info").lower()
	return {
		"debug": logging.DEBUG,
		"info": logging.INFO,
		"warning": logging.WARNING,
		"warn": logging.WARNING,
		"error": logging.ERROR,
	}.get(value, logging.INFO)


def getLogger(name: str = "") -> logging.Logger:
	if not name:
		return logging.getLogger(LOGGER_NAME)
	return logging.getLogger(f"{LOGGER_NAME}.{name}")


def redact(text: str) -> str:
	return redactSecrets(text)

