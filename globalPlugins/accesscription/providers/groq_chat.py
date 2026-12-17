# -*- coding: UTF-8 -*-
"""Groq text models (online dictation cleanup and rewrite).

Groq exposes an OpenAI-compatible chat endpoint:

    POST https://api.groq.com/openai/v1/chat/completions
    Authorization: Bearer <key>
    {"model": "qwen/qwen3.8-27b", "temperature": 0,
     "messages": [{"role": "system", ...}, {"role": "user", ...}]}

    -> {"choices": [{"message": {"content": "..."}}]}

Only the dictated text leaves the computer, and only when the user
allowed online models and chose online dictation cleanup.  The API key
is never logged, never put in a URL and never included in an error
detail.  Every failure is a :class:`ProviderError` with a status the
caller can turn into a clear spoken reason before falling back to the
local cleanup, so no dictation is lost because the network misbehaved.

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
from .openai_compat import MAX_RESPONSE_BYTES, USER_AGENT, abortConnection, buildMessages

__all__ = ["GroqChatProvider", "buildChatRequestBody", "extractChatText"]

logger = getLogger("groq")

_HOST = "api.groq.com"
_PATH = "/openai/v1/chat/completions"


def buildChatRequestBody(
	model: str, messages, systemPrompt: str = "", maxTokens: int = 0
) -> dict:
	"""Chat Completions body for one cleanup request (pure, testable).

	Temperature 0: cleanup must be faithful, not creative.  The
	output limit grows with the dictated text, so cleaning a long
	dictation is never cut off by a small default (1.0.8).
	"""
	body = {
		"model": (model or "").strip(),
		"messages": buildMessages(messages),
		"temperature": 0,
	}
	if maxTokens and int(maxTokens) > 0:
		body["max_completion_tokens"] = int(maxTokens)
	if systemPrompt:
		body["messages"].insert(0, {"role": "system", "content": systemPrompt})
	return body


def extractChatText(payload) -> str:
	"""Assistant text from a Chat Completions payload, or ""."""
	if not isinstance(payload, dict):
		return ""
	choices = payload.get("choices")
	if not isinstance(choices, list) or not choices:
		return ""
	first = choices[0]
	if not isinstance(first, dict):
		return ""
	message = first.get("message")
	if isinstance(message, dict):
		content = message.get("content")
		if isinstance(content, str):
			return content.strip()
		if isinstance(content, list):
			parts = []
			for item in content:
				if isinstance(item, str):
					parts.append(item)
				elif isinstance(item, dict) and item.get("text") is not None:
					parts.append(str(item["text"]))
			return "".join(parts).strip()
	return ""


class GroqChatProvider:
	"""One-shot Groq chat client; ``cancel`` aborts the request."""

	name = "Groq"

	def __init__(self, apiKey: str, model: str = "", timeout: float = 60, connectionFactory=None):
		self._apiKey = (apiKey or "").strip()
		self.model = (model or "").strip()
		self.timeout = max(10.0, float(timeout or 60))
		self._connectionFactory = connectionFactory or (
			lambda host, timeout: http.client.HTTPSConnection(host, timeout=timeout)
		)
		self._cancel = threading.Event()
		self._conn = None
		self._lock = threading.Lock()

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

	def chat(
		self, messages, systemPrompt: str = "", model: str = "", maxTokens: int = 0
	) -> str:
		self._checkCancelled()
		if not self._apiKey:
			raise ProviderError(errors.E_CONFIG, "Groq key is not configured", status=401)
		chosenModel = (model or self.model or "").strip()
		if not chosenModel:
			raise ProviderError(errors.E_CONFIG, "Groq text model is not configured")
		body = json.dumps(
			buildChatRequestBody(chosenModel, messages, systemPrompt, maxTokens),
			ensure_ascii=False,
		).encode("utf-8")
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
					"Content-Type": "application/json",
					"Connection": "close",
				},
			)
			response = connection.getresponse()
			status = int(response.status)
			raw = response.read(MAX_RESPONSE_BYTES + 1)
			if len(raw) > MAX_RESPONSE_BYTES:
				raise ProviderError(errors.E_SERVER, "cleanup response too large", status=status)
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
			text = extractChatText(payload)
			if not text:
				raise ProviderError(errors.E_CONTENT, "empty cleanup from Groq", status=status)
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
