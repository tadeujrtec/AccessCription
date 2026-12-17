# -*- coding: UTF-8 -*-
"""Guarded execution of the settings-save steps.

Pure module (no NVDA or wx imports) so it can be tested outside NVDA.

Applying settings runs on NVDA's main thread, inside its settings
dialog.  A step that raises there can take the dialog (and the user's
place in it) down with it, and a step that blocks freezes speech.
``runSteps`` therefore runs each named step isolated: a failure is
logged with the step name and collected, the remaining steps still
run, and the caller gets the list of failed step names to warn the
user about in plain words.  Start and finish are logged with the
elapsed time so a future freeze leaves a trace of where it stopped.
"""

from __future__ import annotations

import time

from .logging import getLogger

__all__ = ["runSteps"]

logger = getLogger("settings")


def runSteps(steps, label: str = "apply settings") -> list[str]:
	"""Run ``(name, callable)`` steps; return names of the failed ones.

	Never raises: each step is isolated, and even a broken logger
	cannot take the save down.
	"""
	failed: list[str] = []
	started = time.monotonic()
	_safeLog("info", "%s: started (%d steps)", label, len(steps))
	for name, step in steps:
		stepStarted = time.monotonic()
		try:
			step()
		except Exception:
			failed.append(name)
			_safeLog("warning", "%s: step %r failed", label, name, exc_info=True)
		else:
			_safeLog(
				"debug",
				"%s: step %r done in %.3fs",
				label,
				name,
				time.monotonic() - stepStarted,
			)
	_safeLog(
		"info",
		"%s: finished in %.3fs, failed steps: %s",
		label,
		time.monotonic() - started,
		", ".join(failed) if failed else "none",
	)
	return failed


def _safeLog(level: str, message: str, *args, **kwargs) -> None:
	try:
		getattr(logger, level)(message, *args, **kwargs)
	except Exception:
		pass
