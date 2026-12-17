# -*- coding: UTF-8 -*-
"""Groq Whisper transcription (online dictation).

Groq exposes an OpenAI-compatible transcription endpoint:

    POST https://api.groq.com/openai/v1/audio/transcriptions
    Authorization: Bearer <key>
    multipart/form-data: file=<wav>, model=whisper-large-v3,
                         response_format=json, temperature=0,
                         language=<code> (optional), prompt=<vocabulary>

    -> {"text": "..."}

The recording itself is made locally exactly as before; only the WAV
bytes leave the computer, and only when the user allowed online models
and chose online dictation.  The API key is never logged, never put in
a URL and never included in an error detail.  Every failure is a
:class:`ProviderError` with a status the caller can turn into a clear
spoken reason before falling back to the local Whisper with the same
recording, so no dictation is lost because the network misbehaved.

Cancellation really cancels: the connection is shut down from another
thread (see ``abortConnection``), interrupting upload and reading.
"""

from __future__ import annotations

import http.client
import json
import socket
import threading

from ..core import errors
from ..core.errors import ProviderError
from ..core.logging import getLogger
from .openai_compat import MAX_RESPONSE_BYTES, USER_AGENT, abortConnection, buildMultipart

__all__ = ["GroqWhisperProvider", "MAX_AUDIO_BYTES", "buildTranscriptionFields", "extractTranscription"]

logger = getLogger("groq")

_HOST = "api.groq.com"
_PATH = "/openai/v1/audio/transcriptions"
#: Groq rejects audio files above 25 MB on the standard tier.  At
#: 16 kHz mono 16-bit that is roughly 13 minutes of dictation; longer
#: recordings go straight to the local model instead of failing online.
MAX_AUDIO_BYTES = 25 * 1024 * 1024


def buildTranscriptionFields(model: str, language: str = "", prompt: str = "") -> dict:
	"""Multipart fields for one transcription request (pure, testable)."""
	fields = {
		"model": (model or "").strip(),
		# verbose_json carries segment timestamps, so a transcript
		# that stops mid-recording can be detected (and retried)
		# instead of silently delivered truncated (1.0.8).
		"response_format": "verbose_json",
		"temperature": "0",
	}
	language = (language or "").strip().lower()
	if language and language != "auto":
		fields["language"] = language
	prompt = (prompt or "").strip()
	if prompt:
		fields["prompt"] = prompt
	return fields


def extractTranscription(payload) -> tuple[str, float]:
	"""``(text, lastSegmentEndSeconds)`` from a transcription payload.

	The segment texts win when they carry more than the top-level
	text (a truncated top-level field with complete segments), and
	the last segment end lets the caller compare against the audio
	duration.  Plain ``{"text": ...}`` payloads still work.
	"""
	if not isinstance(payload, dict):
		return "", 0.0
	text = str(payload.get("text") or "").strip()
	segments = payload.get("segments")
	lastEnd = 0.0
	if isinstance(segments, list) and segments:
		parts = []
		for segment in segments:
			if not isinstance(segment, dict):
				continue
			part = str(segment.get("text") or "").strip()
			if part:
				parts.append(part)
			try:
				lastEnd = max(lastEnd, float(segment.get("end") or 0))
			except (TypeError, ValueError):
				pass
		joined = " ".join(parts).strip()
		if len(joined) > len(text) * 1.1:
			text = joined
	return text, lastEnd


class GroqWhisperProvider:
	"""One-shot Groq transcription client; ``cancel`` aborts the request."""

	name = "Groq"

	def __init__(self, apiKey: str, model: str = "", timeout: float = 90, connectionFactory=None):
		self._apiKey = (apiKey or "").strip()
		self.model = (model or "").strip()
		self.timeout = max(10.0, float(timeout or 90))
		self._connectionFactory = connectionFactory or (
			lambda host, timeout: http.client.HTTPSConnection(host, timeout=timeout)
		)
		self._cancel = threading.Event()
		self._conn = None
		self._lock = threading.Lock()
		#: End of the last transcribed segment, seconds (diagnostics).
		self.lastSegmentEnd = 0.0

	def cancel(self) -> None:
		self._cancel.set()
		with self._lock:
			connection = self._conn
		abortConnection(connection)

	def close(self) -> None:
		self.cancel()

	def _checkCancelled(self) -> None:
		if self._cancel.is_set():
			raise ProviderError(errors.E_CANCELLED, "cancelled")

	def transcribe(
		self,
		audio: bytes,
		model: str = "",
		language: str = "",
		prompt: str = "",
		filename: str = "audio.wav",
	) -> str:
		self._checkCancelled()
		if not audio:
			raise ProviderError(errors.E_CONTENT, "empty audio")
		if len(audio) > MAX_AUDIO_BYTES:
			raise ProviderError(
				errors.E_CONTENT,
				"audio too large for Groq",
				status=413,
			)
		if not self._apiKey:
			raise ProviderError(errors.E_CONFIG, "Groq key is not configured", status=401)
		chosenModel = (model or self.model or "").strip()
		if not chosenModel:
			raise ProviderError(errors.E_CONFIG, "Groq model is not configured")
		fields = buildTranscriptionFields(chosenModel, language, prompt)
		contentType, body = buildMultipart(
			fields, [("file", filename, "audio/wav", audio)]
		)
		connection = self._connectionFactory(_HOST, self.timeout)
		with self._lock:
			self._conn = connection
		response = None
		try:
			self._checkCancelled()
			connection.request(
				"POST",
				_PATH,
				body=body,
				headers={
					"Authorization": "Bearer " + self._apiKey,
					"User-Agent": USER_AGENT,
					"Accept": "application/json",
					"Content-Type": contentType,
					"Connection": "close",
				},
			)
			response = connection.getresponse()
			status = int(response.status)
			raw = response.read(MAX_RESPONSE_BYTES + 1)
			if len(raw) > MAX_RESPONSE_BYTES:
				raise ProviderError(errors.E_SERVER, "transcription too large", status=status)
			if status < 200 or status >= 300:
				payload = None
				try:
					payload = json.loads(raw.decode("utf-8", "replace"))
				except ValueError:
					payload = None
				raise errors.httpError(status, payload, fallbackDetail="Groq")
			try:
				payload = json.loads(raw.decode("utf-8", "replace"))
			except ValueError:
				raise ProviderError(errors.E_SERVER, "invalid JSON response from Groq", status=status)
			text, self.lastSegmentEnd = extractTranscription(payload)
			if not text:
				raise ProviderError(errors.E_CONTENT, "empty transcription from Groq", status=status)
			self._checkCancelled()
			return text
		except ProviderError:
			raise
		except (socket.timeout, TimeoutError):
			if self._cancel.is_set():
				raise ProviderError(errors.E_CANCELLED, "cancelled") from None
			raise ProviderError(errors.E_TIMEOUT, "Groq timeout") from None
		except (ConnectionError, OSError, http.client.HTTPException) as error:
			if self._cancel.is_set():
				raise ProviderError(errors.E_CANCELLED, "cancelled") from None
			raise ProviderError(errors.E_NET, f"Groq: {type(error).__name__}") from None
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
