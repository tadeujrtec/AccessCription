# -*- coding: UTF-8 -*-
"""One model task at a time: which task is busy, if any.

Pure logic, no NVDA/wx import, so the refusal decision is testable
outside NVDA.  The plugin turns the returned key into a spoken,
localised message naming the active task.

Before 0.4.20 each command only looked at its own job key (pressing
translate again cancelled the translation, pressing describe during a
translation queued a second request on the same local server, and so
on), which could pile work onto the single llama/whisper server and
feel like a freeze.  Now any running model task refuses new task
commands immediately; stopping the models, help, settings, palette
and read-only windows stay available.
"""

from __future__ import annotations

__all__ = ["TASK_KEYS", "activeTask"]

# Job keys that use a model.  ``imageAskDictate`` is the transcription
# of a dictated follow-up question about the last described image.
TASK_KEYS = (
	"describe",
	"dictate",
	"translate",
	"rewrite",
	"ask",
	"imageAsk",
	"imageAskDictate",
)


def activeTask(jobKeys, recording: bool = False, stopping: bool = False) -> str | None:
	"""Returns what is busy, or None when a new task may start.

	``jobKeys`` is the iterable of currently running job keys.
	Priority: a running model task first (it is the thing the user is
	waiting for), then an open dictation recording, then the models
	still stopping (starting then would fight the shutdown; the stop
	finishes in seconds and announces itself).
	"""
	keys = set(jobKeys or ())
	for key in TASK_KEYS:
		if key in keys:
			return key
	if recording:
		return "recording"
	if stopping:
		return "stopping"
	return None
