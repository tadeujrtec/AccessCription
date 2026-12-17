# -*- coding: UTF-8 -*-
"""OpenAI-like transcription client for the bundled whisper.cpp server.

whisper.cpp exposes ``POST /inference`` with a multipart ``file`` field and a
JSON response containing ``text``.  Language is a server-start option, so the
runtime restarts Whisper when the dictation language changes.
"""

from __future__ import annotations

import http.client
import json
import socket
import threading
from urllib.parse import urlsplit

from ..core.errors import E_CANCELLED, E_CONTENT, E_NET, E_SERVER, E_TIMEOUT, ProviderError
from ..core.logging import getLogger
from ..core.text import truncate
from .openai_compat import MAX_RESPONSE_BYTES, USER_AGENT, abortConnection, buildMultipart

__all__ = ["LocalWhisperProvider"]

logger = getLogger("local_whisper")


class LocalWhisperProvider:
	name = "AccessCription local (Whisper)"

	def __init__(self, runtime, model: str = "", timeout: float = 180, name: str = ""):
		self.runtime = runtime
		self.model = (model or "").strip()
		self.timeout = max(10.0, float(timeout or 180))
		self.name = name or self.name
		self._cancel = threading.Event()
		self._conn = None
		self._lock = threading.Lock()
		self._active = False
		self._generation = None
		self.lastSegmentEnd = 0.0

	def cancel(self) -> None:
		"""Cancels the transcription and frees the CPU for real.

		Aborting the connection only stops the client waiting; whisper.cpp
		keeps computing.  When a transcription is actually in flight
		(including waiting for the model to load), the runtime stops the
		whisper server process and the next dictation restarts it.  When
		nothing is in flight (the usual close() after success), the warm
		server is left running.  Providers are single-task, so a cancel
		that arrives before transcribe() starts is honoured, never cleared.
		"""
		self._cancel.set()
		with self._lock:
			connection = self._conn
			active = self._active
		abortConnection(connection)
		if active and self.runtime is not None:
			threading.Thread(
				target=self._stopServerForCancel,
				name="accesscription-cancel-whisper",
				daemon=True,
			).start()

	def _stopServerForCancel(self) -> None:
		try:
			self.runtime.stopForCancel("whisper")
		except Exception:
			logger.debug("could not stop whisper server on cancel", exc_info=True)

	def _beginActive(self) -> None:
		with self._lock:
			self._active = True
		if self.runtime is not None:
			try:
				self._generation = self.runtime.requestStarted("whisper")
			except Exception:
				self._generation = None

	def _endActive(self) -> None:
		with self._lock:
			wasActive = self._active
			self._active = False
		if wasActive and self.runtime is not None:
			try:
				self.runtime.requestFinished("whisper")
			except Exception:
				pass

	def _serverStoppedUnderUs(self) -> bool:
		if self.runtime is None or self._generation is None:
			return False
		try:
			return self.runtime.requestGeneration("whisper") != self._generation
		except Exception:
			return False

	def close(self) -> None:
		self.cancel()

	def _checkCancelled(self) -> None:
		if self._cancel.is_set():
			raise ProviderError(E_CANCELLED, "cancelled")

	def transcribe(
		self,
		audio: bytes,
		model: str = "",
		language: str = "",
		prompt: str = "",
		filename: str = "audio.wav",
	) -> str:
		self._beginActive()
		try:
			self._checkCancelled()
			return self._transcribe(audio, model, language, prompt, filename)
		except ProviderError as error:
			if error.code != E_CANCELLED and self._serverStoppedUnderUs():
				raise ProviderError(E_CANCELLED, "cancelled")
			raise
		finally:
			self._endActive()

	def _transcribe(
		self,
		audio: bytes,
		model: str = "",
		language: str = "",
		prompt: str = "",
		filename: str = "audio.wav",
	) -> str:
		if not audio:
			raise ProviderError(E_CONTENT, "empty audio")
		chosenModel = (model or self.model or "").strip()
		baseUrl = self.runtime.ensureWhisper(chosenModel, language, self._cancel)
		self._checkCancelled()
		fields = {"temperature": "0.0", "response_format": "json"}
		if prompt:
			fields["prompt"] = prompt
		contentType, body = buildMultipart(fields, [("file", filename, "audio/wav", audio)])
		parts = urlsplit(baseUrl)
		connection = http.client.HTTPConnection(
			parts.hostname or "127.0.0.1",
			parts.port or 80,
			timeout=self.timeout,
		)
		with self._lock:
			self._conn = connection
		response = None
		try:
			connection.request(
				"POST",
				"/inference",
				body=body,
				headers={
					"User-Agent": USER_AGENT,
					"Accept": "application/json",
					"Content-Type": contentType,
					"Connection": "close",
				},
			)
			response = connection.getresponse()
			status = response.status
			raw = response.read(MAX_RESPONSE_BYTES + 1)
			if len(raw) > MAX_RESPONSE_BYTES:
				raise ProviderError(E_SERVER, "transcription too large")
			if status < 200 or status >= 300:
				detail = raw.decode("utf-8", "replace")[:500]
				raise ProviderError(E_SERVER, f"HTTP {status}: {truncate(detail, 300)}")
			try:
				payload = json.loads(raw.decode("utf-8", "replace"))
			except ValueError:
				raise ProviderError(E_SERVER, "invalid JSON response")
			if not isinstance(payload, dict):
				raise ProviderError(E_SERVER, "unexpected transcription response")
			text = payload.get("text")
			if text is None:
				text = payload.get("transcription")
			text = str(text or "").strip()
			segments = payload.get("segments")
			if isinstance(segments, list):
				for segment in segments:
					if isinstance(segment, dict):
						try:
							self.lastSegmentEnd = max(
								self.lastSegmentEnd,
								float(segment.get("end") or segment.get("t1") or 0),
							)
						except (TypeError, ValueError):
							pass
			if not text:
				raise ProviderError(E_CONTENT, "empty transcription")
			return text
		except ProviderError:
			raise
		except (socket.timeout, TimeoutError):
			if self._cancel.is_set():
				raise ProviderError(E_CANCELLED, "cancelled")
			raise ProviderError(E_TIMEOUT, "timeout")
		except (ConnectionError, OSError, http.client.HTTPException) as error:
			if self._cancel.is_set():
				raise ProviderError(E_CANCELLED, "cancelled")
			raise ProviderError(E_NET, str(error))
		finally:
			try:
				if response is not None:
					response.close()
			except Exception:
				pass
			try:
				connection.close()
			except Exception:
				pass
			with self._lock:
				if self._conn is connection:
					self._conn = None
