# -*- coding: UTF-8 -*-
"""Last text spoken by NVDA, kept in memory only.

Pure and testable outside NVDA.  The plugin registers a handler on NVDA's
``speech.extensions.pre_speech`` extension point (notified with the speech
sequence right before NVDA speaks it) and feeds every sequence here.

The add-on's own speech must never become the "last spoken text", or
translating it would translate the add-on to itself in a loop.  Two guards:

* ``suppress()`` -- a re-entrant counter held while the add-on speaks or
  while its palette is open (navigating the palette must not overwrite
  what the user was listening to before opening it).  ``pre_speech`` is
  notified synchronously inside the speak call, so this catches it.
* ``expectOwn(text)`` -- the exact normalised text the add-on is about to
  speak is remembered briefly and the next matching capture is dropped.
  This covers any path where the notification arrives after the speak
  call returns.  An identical genuine utterance inside the short window
  would also be dropped once; that is the accepted trade-off.

Only the last useful text is kept, in memory, never on disk.  "Useful"
means it has at least one letter or digit and is not a single typed
character echo; very long utterances are truncated.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from contextlib import contextmanager

__all__ = ["LastSpokenCapture", "normaliseSpokenText", "MAX_LAST_SPOKEN_CHARS"]

MAX_LAST_SPOKEN_CHARS = 4000
_OWN_TEXT_TTL_SECONDS = 15.0
_OWN_TEXT_MAX = 32


def normaliseSpokenText(text: str) -> str:
	"""Collapses whitespace so sequences and announcements compare equal."""
	return " ".join((text or "").split())


def _isUseful(text: str) -> bool:
	if len(text) < 2:
		# Single characters are typing echo or spelling, not content.
		return False
	return any(char.isalnum() for char in text)


class LastSpokenCapture:
	"""Thread-safe holder for the last useful text NVDA spoke."""

	def __init__(self, clock=time.monotonic):
		self._clock = clock
		self._lock = threading.Lock()
		self._lastText = ""
		self._suppressDepth = 0
		self._ownTexts: deque[tuple[str, float]] = deque()

	@property
	def lastText(self) -> str:
		with self._lock:
			return self._lastText

	def clear(self) -> None:
		with self._lock:
			self._lastText = ""
			self._ownTexts.clear()

	# -- suppression of the add-on's own speech --------------------------

	def beginSuppress(self) -> None:
		with self._lock:
			self._suppressDepth += 1

	def endSuppress(self) -> None:
		with self._lock:
			if self._suppressDepth > 0:
				self._suppressDepth -= 1

	@contextmanager
	def suppress(self):
		self.beginSuppress()
		try:
			yield
		finally:
			self.endSuppress()

	def expectOwn(self, text: str) -> None:
		"""Marks text the add-on is about to speak, to drop its capture."""
		normalised = normaliseSpokenText(text)
		if not normalised:
			return
		with self._lock:
			self._pruneOwnLocked()
			self._ownTexts.append((normalised, self._clock() + _OWN_TEXT_TTL_SECONDS))
			while len(self._ownTexts) > _OWN_TEXT_MAX:
				self._ownTexts.popleft()

	def _pruneOwnLocked(self) -> None:
		now = self._clock()
		while self._ownTexts and self._ownTexts[0][1] <= now:
			self._ownTexts.popleft()

	def _consumeOwnLocked(self, normalised: str) -> bool:
		self._pruneOwnLocked()
		for index, (own, _expiry) in enumerate(self._ownTexts):
			if own == normalised:
				del self._ownTexts[index]
				return True
		return False

	# -- capture -----------------------------------------------------------

	def noteText(self, text: str) -> bool:
		"""Records one spoken text; returns True when it was stored."""
		normalised = normaliseSpokenText(text)
		if not _isUseful(normalised):
			return False
		with self._lock:
			if self._suppressDepth > 0:
				return False
			if self._consumeOwnLocked(normalised):
				return False
			self._lastText = normalised[:MAX_LAST_SPOKEN_CHARS]
			return True

	def noteSequence(self, sequence) -> bool:
		"""Records an NVDA speech sequence (strings and speech commands).

		Only the string items are text; commands (language changes, breaks,
		indexes, pitch changes...) are ignored.  Items are joined with a
		space, like NVDA's own braille speech-output mode, then whitespace
		is collapsed.
		"""
		if not sequence:
			return False
		try:
			parts = [item for item in sequence if isinstance(item, str)]
		except TypeError:
			return False
		if not parts:
			return False
		return self.noteText(" ".join(parts))
