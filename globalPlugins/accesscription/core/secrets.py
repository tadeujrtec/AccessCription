# -*- coding: UTF-8 -*-
"""API keys, stored encrypted with DPAPI and never in plain text.

The file is ``secrets.dat`` in the add-on data folder: a small JSON
object mapping provider id to base64 of the DPAPI-protected key.  DPAPI
binds the data to the Windows user account, so copying the file to
another computer or another user does not reveal the keys; the user
just pastes them again there.  Keys are never written to nvda.ini and
never logged.

Old files (from the pre-0.4 cloud prototype) can hold entries this
version cannot decrypt.  Those entries are *preserved verbatim* when
the file is rewritten: saving a new key must never silently destroy a
stored one that might still be recoverable.  A file that cannot even
be parsed is moved aside to ``secrets.dat.unreadable`` before a new
one is written, for the same reason.
"""

from __future__ import annotations

import base64
import json
import os
import threading

from .crypto import defaultCodec
from .logging import getLogger

__all__ = ["SecretStore"]

logger = getLogger("secrets")

_FILE_NAME = "secrets.dat"


class SecretStore:
	"""Encrypted key/value store for provider API keys."""

	def __init__(self, dataDir: str, codec=None):
		self._path = os.path.join(dataDir, _FILE_NAME)
		self._codec = codec or defaultCodec()
		self._lock = threading.Lock()
		self._cache: dict[str, str] | None = None
		# Raw on-disk entries, including ones that do not decrypt here.
		self._raw: dict[str, str] = {}
		# Providers whose stored entry could not be decrypted.
		self._unreadable: set[str] = set()
		# The file exists but is not a JSON object we understand.
		self._fileUnreadable = False
		# Providers the user explicitly set/cleared in this session.
		self._explicit: set[str] = set()

	def _load(self) -> dict[str, str]:
		if self._cache is not None:
			return self._cache
		values: dict[str, str] = {}
		raw: dict[str, str] = {}
		try:
			with open(self._path, "r", encoding="utf-8") as handle:
				parsed = json.load(handle)
		except FileNotFoundError:
			parsed = {}
		except Exception:
			logger.warning(
				"could not read the secrets file; it will be kept aside "
				"instead of overwritten"
			)
			parsed = None
		if parsed is None or not isinstance(parsed, dict):
			if parsed is not None:
				logger.warning("secrets file has an unexpected shape; keeping it aside")
			self._fileUnreadable = True
			parsed = {}
		for provider, encoded in parsed.items():
			provider = str(provider)
			raw[provider] = str(encoded)
			try:
				plain = self._codec.unprotect(base64.b64decode(str(encoded)))
				values[provider] = plain.decode("utf-8")
			except Exception:
				# A key protected on another computer/user, or written
				# by an old version, cannot be opened here.  Keep the
				# raw entry so a later save preserves it verbatim.
				self._unreadable.add(provider)
				logger.warning(
					"a stored key could not be decrypted and was ignored "
					"(provider=%s; the stored entry is preserved)",
					provider,
				)
		self._raw = raw
		self._cache = values
		return values

	def _save(self, values: dict[str, str]) -> None:
		# Start from what is on disk so entries we cannot decrypt (and
		# providers this version does not know) survive the rewrite.
		encoded = dict(self._raw)
		for provider, key in values.items():
			if key:
				encoded[provider] = base64.b64encode(
					self._codec.protect(key.encode("utf-8"))
				).decode("ascii")
		for provider in list(encoded):
			# Explicitly cleared providers are removed, including an
			# unreadable entry the user chose to replace/clear.
			if provider in self._explicit and not values.get(provider):
				del encoded[provider]
		if self._fileUnreadable and os.path.isfile(self._path):
			aside = self._path + ".unreadable"
			try:
				os.replace(self._path, aside)
				logger.warning("unreadable secrets file kept aside as %s", aside)
				self._fileUnreadable = False
			except OSError:
				logger.warning("could not keep the unreadable secrets file aside", exc_info=True)
		tmpPath = self._path + ".tmp"
		with open(tmpPath, "w", encoding="utf-8") as handle:
			json.dump(encoded, handle)
			handle.flush()
			try:
				os.fsync(handle.fileno())
			except OSError:
				pass
		os.replace(tmpPath, self._path)
		self._raw = encoded
		self._cache = dict(values)
		self._unreadable = {p for p in self._unreadable if p in encoded and p not in values}

	def get(self, provider: str) -> str:
		with self._lock:
			return self._load().get(provider, "")

	def has(self, provider: str) -> bool:
		return bool(self.get(provider))

	def unreadableProviders(self) -> list[str]:
		"""Providers with a stored entry that does not decrypt here."""
		with self._lock:
			self._load()
			return sorted(self._unreadable)

	def set(self, provider: str, key: str) -> None:
		key = str(key or "").strip()
		with self._lock:
			values = dict(self._load())
			self._explicit = set(self._explicit) | {provider}
			if key:
				values[provider] = key
			else:
				values.pop(provider, None)
			self._save(values)
