# -*- coding: UTF-8 -*-
"""Speech helpers: queue whole sentences while an answer streams in.

Everything the add-on itself speaks goes through here (``speak`` for
results, ``message`` for announcements), so it can be kept out of the
last-spoken-text capture: the add-on must never translate itself.
"""

from __future__ import annotations

from ..core.lastspoken import LastSpokenCapture
from ..core.text import stripMarkdown, takeFirstSentence

__all__ = [
	"SpeechStreamer",
	"speak",
	"message",
	"stopSpeech",
	"lastSpoken",
	"suppressCapture",
]

#: The last useful text NVDA spoke, fed by the plugin's ``pre_speech``
#: handler.  In memory only; the add-on's own speech is filtered out.
lastSpoken = LastSpokenCapture()


def suppressCapture():
	"""Context manager: speech generated inside is not captured.

	Used while the palette is open, so navigating it does not overwrite
	the text the user was listening to before.
	"""
	return lastSpoken.suppress()


def message(text: str) -> None:
	"""``ui.message`` that does not become the last spoken text."""
	text = (text or "").strip()
	if not text:
		return
	lastSpoken.expectOwn(text)
	with lastSpoken.suppress():
		try:
			import ui

			ui.message(text)
		except Exception:
			pass


def _speakText(text: str) -> int:
	"""Speaks text; returns how many characters were sent to speech."""
	text = (text or "").strip()
	if not text:
		return 0
	lastSpoken.expectOwn(text)
	with lastSpoken.suppress():
		try:
			import speech

			priority = getattr(getattr(speech, "Spri", None), "NORMAL", None)
			if priority is None:
				speech.speak([text])
			else:
				speech.speak([text], priority=priority)
		except Exception:
			try:
				import ui

				ui.message(text)
			except Exception:
				pass
	return len(text)


def speak(text: str) -> int:
	"""Speaks a status or a complete answer; returns characters spoken."""
	return _speakText(stripMarkdown(text))


def stopSpeech() -> None:
	try:
		import speech

		speech.cancelSpeech()
	except Exception:
		pass


class SpeechStreamer:
	"""Accumulates streamed markdown and speaks it one sentence at a time.

	``feed`` is called from the provider worker thread.  NVDA's ``speech.speak``
	is safe to call from a worker; a failure falls back to the result panel only.
	"""

	def __init__(self, enabled: bool = True):
		self.enabled = bool(enabled)
		self.buffer = ""
		self.spokenCharacters = 0

	def feed(self, chunk: str) -> None:
		if not self.enabled or not chunk:
			return
		self.buffer += chunk
		while True:
			sentence, remainder = takeFirstSentence(self.buffer)
			if not sentence:
				break
			self.buffer = remainder
			self.spokenCharacters += _speakText(stripMarkdown(sentence))

	def flush(self) -> None:
		if not self.enabled:
			self.buffer = ""
			return
		remainder = self.buffer.strip()
		self.buffer = ""
		if remainder:
			self.spokenCharacters += _speakText(stripMarkdown(remainder))

	def stop(self) -> None:
		"""Stops streamed speech, but only if this streamer spoke.

		``speech.cancelSpeech()`` silences *all* NVDA speech, not just
		ours, so calling it when nothing was streamed (streaming off, or
		cancelled before the first sentence) cut off unrelated speech
		for no reason.  When we did speak, cancelling is the point: the
		user asked to stop this answer.  Callers announce the
		cancellation after this returns, so that message is not cut.
		"""
		self.buffer = ""
		if self.enabled and self.spokenCharacters:
			stopSpeech()
