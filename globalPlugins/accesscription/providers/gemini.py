# -*- coding: UTF-8 -*-
"""Gemini description and image questions (online, 1.2.0).

Google AI Studio / Gemini API, one-shot generateContent:

    POST https://generativelanguage.googleapis.com/v1beta/models/
         gemini-3.5-flash-lite:generateContent
    x-goog-api-key: <key>
    {"systemInstruction": {"parts": [{"text": ...}]},
     "contents": [{"role": "user", "parts": [
         {"text": ...},
         {"inlineData": {"mimeType": "image/png", "data": "<base64>"}}]}],
     "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048}}

    -> {"candidates": [{"content": {"parts": [{"text": "..."}]},
                        "finishReason": "STOP"}]}

Only the image/text of the chosen function leaves the computer, and
only when the user allowed online models and chose online description.
The key (old ``AIza`` and new ``AQ.`` formats alike) travels in the
``x-goog-api-key`` header, never in the URL, and is never logged or
included in an error detail.  Every failure is a
:class:`ProviderError` with a status the caller can turn into a clear
spoken reason before falling back to the local vision model, so no
description is lost because the network misbehaved.

Cancellation really cancels: the connection is shut down from another
thread (see ``abortConnection``), interrupting upload and reading.
The answer is not streamed; ``onDelta`` is called once with the full
text so the speech streamer speaks it sentence by sentence.
"""

from __future__ import annotations

import base64
import http.client
import json
import socket
import threading

from ..core import errors
from ..core.errors import ProviderError
from ..core.logging import getLogger
from .openai_compat import MAX_RESPONSE_BYTES, USER_AGENT, abortConnection

__all__ = ["GeminiProvider", "buildGeminiRequestBody", "extractGeminiText"]

logger = getLogger("gemini")

_HOST = "generativelanguage.googleapis.com"
_PATH = "/v1beta/models/{model}:generateContent"


def _parts(text: str, images) -> list[dict]:
	parts: list[dict] = []
	if text:
		parts.append({"text": text})
	for image in images or []:
		if not isinstance(image, dict):
			continue
		data = image.get("data") or b""
		if isinstance(data, str):
			encoded = data
		else:
			encoded = base64.b64encode(bytes(data)).decode("ascii")
		if not encoded:
			continue
		parts.append(
			{
				"inlineData": {
					"mimeType": image.get("mime") or "image/png",
					"data": encoded,
				}
			}
		)
	return parts


def buildGeminiRequestBody(messages, systemPrompt: str = "", maxTokens: int = 0) -> dict:
	"""generateContent body for task messages (pure, testable).

	Input messages are ``{"role", "text", "images"}`` like every other
	provider here; assistant turns become Gemini's ``model`` role.
	"""
	contents = []
	for message in messages or []:
		if not isinstance(message, dict):
			continue
		role = "model" if str(message.get("role") or "user") == "assistant" else "user"
		parts = _parts(str(message.get("text") or ""), message.get("images"))
		if parts:
			contents.append({"role": role, "parts": parts})
	body: dict = {"contents": contents}
	if systemPrompt:
		body["systemInstruction"] = {"parts": [{"text": systemPrompt}]}
	generation: dict = {"temperature": 0.2}
	if maxTokens and int(maxTokens) > 0:
		generation["maxOutputTokens"] = int(maxTokens)
	body["generationConfig"] = generation
	return body


def extractGeminiText(payload) -> str:
	"""Answer text from a generateContent payload, or ""."""
	if not isinstance(payload, dict):
		return ""
	candidates = payload.get("candidates")
	if not isinstance(candidates, list) or not candidates:
		return ""
	first = candidates[0]
	if not isinstance(first, dict):
		return ""
	content = first.get("content")
	if not isinstance(content, dict):
		return ""
	parts = content.get("parts")
	if not isinstance(parts, list):
		return ""
	texts = [
		str(part["text"])
		for part in parts
		if isinstance(part, dict) and part.get("text") is not None
	]
	return "".join(texts).strip()


def _blockedReason(payload) -> str:
	"""Safety-block reason from a payload, or "" when not blocked."""
	if not isinstance(payload, dict):
		return ""
	feedback = payload.get("promptFeedback")
	if isinstance(feedback, dict) and feedback.get("blockReason"):
		return str(feedback["blockReason"])
	candidates = payload.get("candidates")
	if isinstance(candidates, list) and candidates:
		first = candidates[0]
		if isinstance(first, dict):
			reason = str(first.get("finishReason") or "")
			if reason in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"):
				return reason
	return ""


class GeminiProvider:
	"""One-shot Gemini client; ``cancel`` aborts the request."""

	name = "Gemini"

	def __init__(
		self,
		apiKey: str,
		model: str = "gemini-3.5-flash-lite",
		timeout: float = 120,
		maxTokens: int = 0,
		connectionFactory=None,
	):
		self._apiKey = (apiKey or "").strip()
		self.model = (model or "").strip() or "gemini-3.5-flash-lite"
		self.timeout = max(10.0, float(timeout or 120))
		self.maxTokens = int(maxTokens or 0)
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

	def chat(self, messages, systemPrompt: str = "", onDelta=None, maxTokens: int = 0) -> str:
		self._checkCancelled()
		if not self._apiKey:
			raise ProviderError(
				errors.E_CONFIG, "Gemini key is not configured", status=401
			)
		body = json.dumps(
			buildGeminiRequestBody(
				messages, systemPrompt, maxTokens or self.maxTokens
			),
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
				_PATH.format(model=self.model),
				body=body,
				headers={
					"x-goog-api-key": self._apiKey,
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
				raise ProviderError(
					errors.E_SERVER, "Gemini response too large", status=status
				)
			if status < 200 or status >= 300:
				payload = None
				try:
					payload = json.loads(raw.decode("utf-8", "replace"))
				except ValueError:
					payload = None
				error = errors.httpError(status, payload, fallbackDetail="Gemini")
				# Gemini answers 400 "API key not valid" for a refused
				# key; that is a configuration problem, not content,
				# so the spoken warning names the key.
				if status in (400, 401, 403) and "api key" in error.detail.lower():
					raise ProviderError(errors.E_CONFIG, error.detail, status=status)
				raise error
			try:
				payload = json.loads(raw.decode("utf-8", "replace"))
			except ValueError:
				raise ProviderError(
					errors.E_SERVER, "invalid JSON response from Gemini", status=status
				)
			text = extractGeminiText(payload)
			if not text:
				blocked = _blockedReason(payload)
				detail = (
					f"Gemini blocked the content ({blocked})"
					if blocked
					else "empty answer from Gemini"
				)
				raise ProviderError(errors.E_CONTENT, detail, status=status)
			self._checkCancelled()
			if onDelta is not None:
				try:
					onDelta(text)
				except Exception:
					pass
			return text
		except ProviderError:
			raise
		except (socket.timeout, TimeoutError):
			if self._cancel.is_set():
				raise ProviderError(errors.E_CANCELLED, "cancelled") from None
			raise ProviderError(errors.E_TIMEOUT, "Gemini timeout") from None
		except (ConnectionError, OSError, http.client.HTTPException) as error:
			if self._cancel.is_set():
				raise ProviderError(errors.E_CANCELLED, "cancelled") from None
			raise ProviderError(
				errors.E_NET, f"Gemini: {type(error).__name__}"
			) from None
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
