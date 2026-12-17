# -*- coding: UTF-8 -*-
"""One worker per task with cancellation, deadlines and safe UI callbacks.

No NVDA or wx import here: the caller passes a ``post`` function (usually
``wx.CallAfter``) so this module is testable and the threading rules stay in one
place.
"""

from __future__ import annotations

import threading
import time

from .errors import E_CANCELLED, E_INTERNAL, E_TIMEOUT, ProviderError

__all__ = ["Job", "JobManager", "JobCancelled", "JobTimeout"]


class JobCancelled(Exception):
	pass


class JobTimeout(JobCancelled):
	pass


class Job:
	def __init__(self, key: str, name: str, timeout: float | None = None):
		self.key = key
		self.name = name
		self.cancelEvent = threading.Event()
		self.timedOut = False
		self.started = time.monotonic()
		self.deadline = self.started + timeout if timeout else None
		self._hooks: list = []
		self._lock = threading.Lock()

	def addCancelHook(self, hook) -> None:
		"""Registers a callable that closes sockets/files when the job is cancelled.

		If the job was already cancelled before the hook was registered (the
		user cancelled before the worker thread got going), the hook runs
		immediately, so the work never starts behind the user's back.
		"""
		with self._lock:
			self._hooks.append(hook)
			already = self.cancelEvent.is_set()
		if already:
			try:
				hook()
			except Exception:
				pass

	def cancel(self) -> None:
		already = self.cancelEvent.is_set()
		self.cancelEvent.set()
		if already:
			return
		with self._lock:
			hooks = list(self._hooks)
		for hook in hooks:
			try:
				hook()
			except Exception:
				pass

	def _timeout(self) -> None:
		self.timedOut = True
		self.cancel()

	@property
	def cancelled(self) -> bool:
		return self.cancelEvent.is_set()

	def check(self) -> None:
		if self.timedOut:
			raise JobTimeout()
		if self.cancelEvent.is_set():
			raise JobCancelled()


class JobManager:
	def __init__(self, post=None):
		self._jobs: dict[str, Job] = {}
		self._lock = threading.RLock()
		self._post = post or (lambda func, *args: func(*args))
		self._shutdown = False

	def _postSafe(self, func, *args) -> None:
		if func is None or self._shutdown:
			return
		try:
			self._post(func, *args)
		except Exception:
			# The NVDA window may be gone during shutdown.
			pass

	def start(
		self,
		key: str,
		name: str,
		work,
		onSuccess=None,
		onError=None,
		onCancelled=None,
		timeout: float | None = None,
	) -> Job:
		"""Runs ``work(job)`` in a daemon thread. A previous job with the same key is cancelled."""
		with self._lock:
			previous = self._jobs.get(key)
			if previous is not None:
				previous.cancel()
			job = Job(key, name, timeout)
			self._jobs[key] = job

		timer = None
		if timeout:
			timer = threading.Timer(timeout, job._timeout)
			timer.daemon = True
			timer.start()

		def runner():
			try:
				result = work(job)
				job.check()
			except JobTimeout:
				self._postSafe(onError, ProviderError(E_TIMEOUT, "deadline"))
			except JobCancelled:
				self._postSafe(onCancelled)
			except ProviderError as error:
				if error.code == E_CANCELLED or job.cancelled:
					self._postSafe(onCancelled)
				elif job.timedOut:
					self._postSafe(onError, ProviderError(E_TIMEOUT, "deadline"))
				else:
					self._postSafe(onError, error)
			except Exception as error:
				if job.cancelled:
					self._postSafe(onCancelled)
				elif job.timedOut:
					self._postSafe(onError, ProviderError(E_TIMEOUT, "deadline"))
				else:
					self._postSafe(onError, ProviderError(E_INTERNAL, str(error)))
			else:
				self._postSafe(onSuccess, result)
			finally:
				if timer is not None:
					timer.cancel()
				with self._lock:
					if self._jobs.get(key) is job:
						self._jobs.pop(key, None)
				if job.cancelled:
					# Tell the UI that streaming stopped even when work returned.
					pass

		thread = threading.Thread(target=runner, name=f"AccessCription-{key}", daemon=True)
		thread.start()
		return job

	def get(self, key: str) -> Job | None:
		with self._lock:
			return self._jobs.get(key)

	def active(self, key: str) -> bool:
		return self.get(key) is not None

	def cancel(self, key: str) -> bool:
		job = self.get(key)
		if job is None:
			return False
		job.cancel()
		return True

	def activeKeys(self) -> list[str]:
		with self._lock:
			return list(self._jobs)

	def cancelAll(self) -> list[str]:
		with self._lock:
			jobs = list(self._jobs.values())
		for job in jobs:
			job.cancel()
		return [job.key for job in jobs]

	def shutdown(self) -> None:
		with self._lock:
			self._shutdown = True
			jobs = list(self._jobs.values())
			self._jobs.clear()
		for job in jobs:
			job.cancel()
