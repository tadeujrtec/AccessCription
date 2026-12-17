# -*- coding: UTF-8 -*-
"""The last described image, kept in memory for follow-up questions.

Pure and NVDA-free so it can be unit tested.  Only the most recent
described image is kept (the reduced bytes exactly as sent to the
model), together with the description that was generated and a short
question/answer history about that same image.  Nothing is written to
disk; a new description replaces the old one, stopping the models does
not clear it, and unloading the add-on does.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

__all__ = ["LastDescribedImage", "MAX_TURNS", "MAX_HISTORY_CHARS"]

#: Follow-up exchanges kept per image (question + answer pairs).
MAX_TURNS = 6
#: Character budget for the kept history; oldest exchanges drop first.
MAX_HISTORY_CHARS = 12000
_MAX_DESCRIPTION_CHARS = 8000


@dataclass
class _Entry:
	image: bytes
	mime: str
	scope: str
	description: str
	contextText: str
	generation: int
	turns: list[dict] = field(default_factory=list)


class LastDescribedImage:
	"""Thread-safe holder for the last described image and its Q&A."""

	def __init__(self, maxTurns: int = MAX_TURNS, maxHistoryChars: int = MAX_HISTORY_CHARS):
		self._lock = threading.Lock()
		self._entry: _Entry | None = None
		self._generation = 0
		self._maxTurns = max(1, int(maxTurns))
		self._maxHistoryChars = max(0, int(maxHistoryChars))

	def remember(
		self,
		image: bytes | None,
		*,
		mime: str = "image/png",
		scope: str = "",
		description: str = "",
		contextText: str = "",
	) -> int:
		"""Stores a newly described image, replacing any previous one.

		Returns the generation number, or 0 when there is no image to
		store (a text-only description never replaces the last image).
		"""
		if not image:
			return 0
		with self._lock:
			self._generation += 1
			self._entry = _Entry(
				image=bytes(image),
				mime=mime or "image/png",
				scope=str(scope or ""),
				description=str(description or "").strip()[:_MAX_DESCRIPTION_CHARS],
				contextText=str(contextText or "").strip(),
				generation=self._generation,
			)
			return self._generation

	def clear(self) -> None:
		with self._lock:
			self._entry = None

	@property
	def hasImage(self) -> bool:
		with self._lock:
			return self._entry is not None

	def snapshot(self) -> dict | None:
		"""A copy of the current entry, or ``None`` when nothing is kept."""
		with self._lock:
			entry = self._entry
			if entry is None:
				return None
			return {
				"image": entry.image,
				"mime": entry.mime,
				"scope": entry.scope,
				"description": entry.description,
				"contextText": entry.contextText,
				"generation": entry.generation,
				"turns": [dict(turn) for turn in entry.turns],
			}

	def addTurn(self, generation: int, question: str, answer: str) -> bool:
		"""Appends one exchange, only if the image is still the same one.

		A question that was in flight while a new image was described
		must not pollute the new image's history, so the generation has
		to match.  The oldest exchanges drop past the turn/char budget.
		"""
		question = str(question or "").strip()
		answer = str(answer or "").strip()
		if not question or not answer:
			return False
		with self._lock:
			entry = self._entry
			if entry is None or entry.generation != generation:
				return False
			entry.turns.append({"question": question, "answer": answer})
			while len(entry.turns) > self._maxTurns:
				entry.turns.pop(0)
			while (
				len(entry.turns) > 1
				and self._maxHistoryChars
				and sum(len(t["question"]) + len(t["answer"]) for t in entry.turns)
				> self._maxHistoryChars
			):
				entry.turns.pop(0)
			return True
