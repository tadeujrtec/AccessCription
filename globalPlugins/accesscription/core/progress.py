# -*- coding: UTF-8 -*-
"""Progress beeper: a short tone every couple of seconds while work runs.

Pure module, no NVDA or wx import: the caller passes the ``beep`` callable
(``tones.beep`` in the plugin), so this is testable outside NVDA with a fake
timer factory.

Design choices (0.4.12, stage 1):

- One shared controller with reference counting.  Overlapping tasks share a
  single beep stream; the beeping only stops when the last task finishes.
- The first beep comes one interval *after* the task starts, not at the
  start.  A task shorter than the interval therefore never beeps, which
  keeps quick translations/rewrite from chirping for nothing.  The task's
  own start announcements already cover the first seconds.
- ``release`` is idempotent and ``stopAll`` forgets every token, so a late
  callback (success, error or cancelled) after a manual cancel cannot
  restart the beeping or drive the count negative.
- A generation counter invalidates timer callbacks that were already
  queued when the beeper stopped and restarted, so no stale timer can
  beep out of turn or leak.
"""

from __future__ import annotations

import threading

__all__ = ["ProgressBeeper"]

#: Seconds between progress beeps (also the delay before the first one).
DEFAULT_INTERVAL = 2.0


def _defaultTimerFactory(delay, callback):
	timer = threading.Timer(delay, callback)
	timer.daemon = True
	return timer


class ProgressBeeper:
	"""Reference-counted periodic beeper.

	``acquire()`` returns an opaque token per running task; pass it back to
	``release(token)`` when the task ends, however it ends.  ``enabled``
	False at acquire time returns an inert token that never beeps, so the
	setting is honoured per task without special cases at the call site.
	"""

	def __init__(self, beep, interval: float = DEFAULT_INTERVAL, timerFactory=None):
		self._beep = beep
		self._interval = float(interval)
		self._timerFactory = timerFactory or _defaultTimerFactory
		self._lock = threading.Lock()
		self._tokens: set[int] = set()
		self._nextToken = 0
		self._timer = None
		self._generation = 0

	@property
	def activeCount(self) -> int:
		with self._lock:
			return len(self._tokens)

	@property
	def beeping(self) -> bool:
		with self._lock:
			return bool(self._tokens)

	def acquire(self, enabled: bool = True) -> int | None:
		"""Registers one running task.  Returns a token, or None if disabled."""
		if not enabled:
			return None
		with self._lock:
			self._nextToken += 1
			token = self._nextToken
			wasIdle = not self._tokens
			self._tokens.add(token)
			if wasIdle:
				self._scheduleLocked()
			return token

	def release(self, token: int | None) -> None:
		"""Marks one task as finished.  Safe to call twice or with None."""
		if token is None:
			return
		with self._lock:
			self._tokens.discard(token)
			if not self._tokens:
				self._stopTimerLocked()

	def stopAll(self) -> None:
		"""Stops beeping now and forgets every token (manual cancel/shutdown)."""
		with self._lock:
			self._tokens.clear()
			self._stopTimerLocked()

	# -- internals -------------------------------------------------------

	def _scheduleLocked(self) -> None:
		self._generation += 1
		generation = self._generation
		timer = self._timerFactory(
			self._interval, lambda: self._tick(generation)
		)
		self._timer = timer
		timer.start()

	def _stopTimerLocked(self) -> None:
		# Invalidate any callback already queued, then cancel the timer.
		self._generation += 1
		timer, self._timer = self._timer, None
		if timer is not None:
			try:
				timer.cancel()
			except Exception:
				pass

	def _tick(self, generation: int) -> None:
		with self._lock:
			if generation != self._generation or not self._tokens:
				return
			# Schedule the next beep first so the cadence stays steady even
			# if the beep callable is slow.
			self._scheduleLocked()
		try:
			self._beep()
		except Exception:
			pass
