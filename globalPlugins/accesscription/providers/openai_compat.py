# -*- coding: UTF-8 -*-
"""Client for OpenAI-compatible Chat Completions APIs.

It deliberately uses ``http.client`` instead of ``urllib`` so a request can be
cancelled by closing its connection from another thread.  The module depends
only on the standard library (plus ``core.errors``) and can be unit tested
outside NVDA.
"""

from __future__ import annotations

import base64
import http.client
import json
import secrets as _secrets
import socket
import threading
import time
from urllib.parse import urlsplit

from ..core import errors
from ..core.errors import E_CANCELLED, E_CONTENT, E_MODEL, E_NET, E_SERVER, E_TIMEOUT, ProviderError
from ..core.i18n import _
from ..core.logging import getLogger
from ..core.text import redactSecrets, truncate

__all__ = [
	"OpenAICompatProvider",
	"buildChatBody",
	"buildMessages",
	"buildMultipart",
	"parseSseLines",
	"validateBaseUrl",
	"dataUrl",
	"abortConnection",
	"MAX_RESPONSE_BYTES",
]

logger = getLogger("openai_compat")

USER_AGENT = "AccessCription/0.1 (NVDA add-on)"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_ERROR_BYTES = 1 * 1024 * 1024


def abortConnection(connection) -> None:
	"""Really closes an HTTP connection from another thread.

	``HTTPConnection.close()`` alone does not close the socket while a
	response is open: the buffered reader from ``makefile`` keeps the file
	descriptor alive, so no FIN is sent and a thread blocked reading keeps
	waiting.  Shutting the socket down first interrupts the reader and tells
	the server the client is gone.
	"""
	if connection is None:
		return
	sock = getattr(connection, "sock", None)
	if sock is not None:
		try:
			sock.shutdown(socket.SHUT_RDWR)
		except OSError:
			pass
	try:
		connection.close()
	except Exception:
		pass


def validateBaseUrl(baseUrl: str) -> str:
	"""Accepts only plain HTTP on this computer: the runtime never leaves it."""
	raw = (baseUrl or "").strip()
	if not raw:
		raise ProviderError(E_NET, "empty base URL")
	try:
		parts = urlsplit(raw)
		host = parts.hostname
	except ValueError as error:
		raise ProviderError(E_NET, f"invalid URL: {error}")
	if parts.scheme != "http":
		raise ProviderError(E_NET, _("a URL do runtime local deve começar com http://"))
	if not host:
		raise ProviderError(E_NET, "missing host")
	if parts.username or parts.password:
		raise ProviderError(E_NET, "credentials in URL are not allowed")
	if host.lower() not in LOCAL_HOSTS:
		raise ProviderError(E_NET, _("o runtime só pode ser acessado neste computador (localhost/127.0.0.1)"))
	return raw.rstrip("/")


def dataUrl(mime: str, data: bytes | bytearray | memoryview | str) -> str:
	if isinstance(data, str):
		encoded = data
	else:
		encoded = base64.b64encode(bytes(data)).decode("ascii")
	return f"data:{mime or 'image/png'};base64,{encoded}"


def buildMessages(messages) -> list[dict]:
	"""Normalizes task messages to the Chat Completions content format.

	Input messages are dictionaries ``{"role", "text", "images"}`` where
	``images`` is a list of ``{"mime", "data"}``.
	"""
	out: list[dict] = []
	for message in messages or []:
		role = str(message.get("role") or "user")
		text = str(message.get("text") or "")
		images = message.get("images") or []
		if images:
			content: list[dict] = [{"type": "text", "text": text}]
			for image in images:
				content.append({
					"type": "image_url",
					"image_url": {"url": dataUrl(image.get("mime") or "image/png", image.get("data") or b"")},
				})
			out.append({"role": role, "content": content})
		else:
			out.append({"role": role, "content": text})
	return out


def buildMultipart(fields: dict, files: list[tuple]) -> tuple[str, bytes]:
	"""Builds a multipart/form-data body.

	``files`` items are ``(fieldName, fileName, contentType, bytes)``.  The
	function is pure so the STT request can be tested without a socket.
	"""
	boundary = "----AccessCription" + _secrets.token_hex(12)
	lines: list[bytes] = []
	for name, value in (fields or {}).items():
		if value is None:
			continue
		lines.append(f"--{boundary}\r\n".encode("ascii"))
		lines.append(
			f'Content-Disposition: form-data; name="{str(name).replace(chr(34), "")}"\r\n\r\n'.encode("utf-8")
		)
		lines.append(str(value).encode("utf-8"))
		lines.append(b"\r\n")
	for name, fileName, contentType, data in files or []:
		lines.append(f"--{boundary}\r\n".encode("ascii"))
		safeName = str(fileName or "file").replace('"', "")
		lines.append(
			f'Content-Disposition: form-data; name="{str(name).replace(chr(34), "")}"; filename="{safeName}"\r\n'.encode(
				"utf-8"
			)
		)
		lines.append(f"Content-Type: {contentType or 'application/octet-stream'}\r\n\r\n".encode("ascii"))
		lines.append(bytes(data or b""))
		lines.append(b"\r\n")
	lines.append(f"--{boundary}--\r\n".encode("ascii"))
	return f"multipart/form-data; boundary={boundary}", b"".join(lines)


def buildChatBody(model: str, messages, systemPrompt: str = "", maxTokens: int = 0, stream: bool = True) -> dict:
	body: dict = {
		"model": (model or "").strip(),
		"messages": buildMessages(messages),
		"stream": bool(stream),
	}
	if systemPrompt:
		body["messages"].insert(0, {"role": "system", "content": systemPrompt})
	if maxTokens:
		body["max_tokens"] = int(maxTokens)
	return body


def _contentFrom(container) -> str:
	if not isinstance(container, dict):
		return ""
	content = container.get("content")
	if isinstance(content, str):
		return content
	if isinstance(content, list):
		parts = []
		for item in content:
			if isinstance(item, str):
				parts.append(item)
			elif isinstance(item, dict):
				if item.get("text") is not None:
					parts.append(str(item["text"]))
				elif item.get("content") is not None:
					parts.append(str(item["content"]))
		return "".join(parts)
	return ""


def _eventError(event: dict) -> ProviderError:
	message = ""
	error = event.get("error")
	if isinstance(error, dict):
		message = str(error.get("message") or error.get("type") or error)
	elif isinstance(error, str):
		message = error
	return ProviderError(E_CONTENT, message or "provider error event")


def parseSseLines(lines, onDelta=None, cancel=None) -> tuple[str, str | None]:
	"""Parses ``data:`` lines and returns ``(text, finishReason)``.

	``lines`` can contain bytes or strings; this makes the parser easy to test
	without a socket.
	"""
	parts: list[str] = []
	finishReason: str | None = None
	for raw in lines:
		if cancel is not None and cancel.is_set():
			raise ProviderError(E_CANCELLED, "cancelled")
		line = raw.strip()
		if not line:
			continue
		if isinstance(line, bytes):
			if not line.startswith(b"data:"):
				continue
			payload = line[5:].strip()
			if payload == b"[DONE]":
				break
			try:
				event = json.loads(payload.decode("utf-8", "replace"))
			except ValueError:
				continue
		else:
			if not line.startswith("data:"):
				continue
			payload = line[5:].strip()
			if payload == "[DONE]":
				break
			try:
				event = json.loads(payload)
			except ValueError:
				continue
		if not isinstance(event, dict):
			continue
		if event.get("error"):
			raise _eventError(event)
		for choice in event.get("choices") or []:
			if not isinstance(choice, dict):
				continue
			finishReason = str(choice.get("finish_reason") or finishReason or "") or None
			delta = choice.get("delta")
			content = _contentFrom(delta) if isinstance(delta, dict) else ""
			if not content:
				content = _contentFrom(choice.get("message")) if isinstance(choice.get("message"), dict) else ""
			if content:
				parts.append(content)
				if onDelta is not None:
					onDelta(content)
	return "".join(parts).strip(), finishReason


def _extractMessageText(payload: dict) -> tuple[str, str | None]:
	choices = payload.get("choices") or []
	for choice in choices:
		if not isinstance(choice, dict):
			continue
		message = choice.get("message")
		text = _contentFrom(message) if isinstance(message, dict) else ""
		finish = str(choice.get("finish_reason") or "") or None
		if text:
			return text.strip(), finish
		if isinstance(message, dict) and message.get("refusal"):
			return "", "refusal"
	return "", None


class OpenAICompatProvider:
	name = "OpenAI-compatible"

	def __init__(
		self,
		baseUrl: str,
		model: str = "",
		timeout: float = 180,
		maxTokens: int = 0,
		name: str = "",
		vision: bool = True,
		preflight=None,
		runtime=None,
		serverKind: str = "llama",
	):
		self.baseUrl = validateBaseUrl(baseUrl)
		self.model = (model or "").strip()
		self.timeout = max(5.0, float(timeout or 180))
		self.maxTokens = max(0, int(maxTokens or 0))
		self.name = name or self.name
		self.vision = bool(vision)
		self.preflight = preflight
		# The managed local runtime (duck-typed) and which of its servers
		# this provider talks to, so cancelling can stop that server and
		# really interrupt the inference.  Providers are single-task: the
		# router builds a fresh one per task, so a cancel that arrives
		# before chat()/transcribe() starts is honoured, never cleared.
		self.runtime = runtime
		self.serverKind = serverKind
		self._cancel = threading.Event()
		self._conn = None
		self._lock = threading.Lock()
		self._active = False
		self._generation = None

	# Cancellation -------------------------------------------------------

	def cancel(self) -> None:
		"""Cancels the in-flight request and frees the CPU for real.

		Aborting the connection only stops the client waiting; the local
		server keeps computing.  So when a request is actually in flight
		(including waiting for the model to load), the runtime is asked to
		stop that one server process; the next task restarts it on demand.
		When nothing is in flight (the usual close() after success), the
		warm server is left running.  Stopping runs on a daemon thread so
		the NVDA UI thread never blocks on the runtime lock.
		"""
		self._cancel.set()
		with self._lock:
			connection = self._conn
			active = self._active
		abortConnection(connection)
		if active and self.runtime is not None:
			threading.Thread(
				target=self._stopServerForCancel,
				name="accesscription-cancel-server",
				daemon=True,
			).start()

	def _stopServerForCancel(self) -> None:
		try:
			self.runtime.stopForCancel(self.serverKind)
		except Exception:
			logger.debug("could not stop %s server on cancel", self.serverKind, exc_info=True)

	def _beginActive(self) -> None:
		with self._lock:
			self._active = True
		if self.runtime is not None:
			try:
				self._generation = self.runtime.requestStarted(self.serverKind)
			except Exception:
				self._generation = None

	def _endActive(self) -> None:
		with self._lock:
			wasActive = self._active
			self._active = False
		if wasActive and self.runtime is not None:
			try:
				self.runtime.requestFinished(self.serverKind)
			except Exception:
				pass

	def _serverStoppedUnderUs(self) -> bool:
		"""True if our server was stopped to cancel some task (maybe another)."""
		if self.runtime is None or self._generation is None:
			return False
		try:
			return self.runtime.requestGeneration(self.serverKind) != self._generation
		except Exception:
			return False

	def _checkCancelled(self) -> None:
		if self._cancel.is_set():
			raise ProviderError(E_CANCELLED, "cancelled")

	def _runPreflight(self) -> None:
		"""Lets the caller wait for a lazily started server before the request.

		The preflight may return the server's current base URL (it can have
		been restarted on a new port after a cancel); adopt it so this
		provider never talks to a dead port.
		"""
		self._checkCancelled()
		preflight = self.preflight
		if preflight is None:
			return
		try:
			result = preflight(self._cancel)
		except TypeError:
			result = preflight()
		if isinstance(result, str) and result:
			self.baseUrl = validateBaseUrl(result)
		self._checkCancelled()

	# HTTP ---------------------------------------------------------------

	def _parts(self):
		return urlsplit(self.baseUrl)

	def _path(self, suffix: str) -> str:
		path = self._parts().path.rstrip("/")
		result = f"{path}{suffix}" if path else suffix
		return result or "/"

	def _newConnection(self):
		parts = self._parts()
		return http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=self.timeout)

	def _headers(self, accept: str) -> dict:
		headers = {
			"User-Agent": USER_AGENT,
			"Accept": accept,
			"Connection": "close",
		}
		return headers

	def _errorFromResponse(self, status: int, response) -> ProviderError:
		try:
			raw = response.read(MAX_ERROR_BYTES)
		except Exception:
			raw = b""
		payload = None
		if raw:
			try:
				payload = json.loads(raw.decode("utf-8", "replace"))
			except ValueError:
				payload = {"message": raw.decode("utf-8", "replace")[:1000]}
		error = errors.httpError(status, payload, f"HTTP {status}")
		logger.warning("provider HTTP error status=%s code=%s detail=%s", status, error.code, truncate(error.detail, 300))
		return error

	def _requestBytes(self, method: str, suffix: str, body: dict | None = None, accept: str = "application/json") -> tuple[bytes, str]:
		data = None
		contentType = ""
		if body is not None:
			data = json.dumps(body, ensure_ascii=False).encode("utf-8")
			contentType = "application/json"
		return self._requestBytesRaw(method, suffix, data, contentType, accept)

	def _requestBytesRaw(
		self,
		method: str,
		suffix: str,
		data: bytes | None,
		contentType: str = "",
		accept: str = "application/json",
	) -> tuple[bytes, str]:
		self._checkCancelled()
		connection = self._newConnection()
		with self._lock:
			self._conn = connection
		headers = self._headers(accept)
		response = None
		if contentType:
			headers["Content-Type"] = contentType
		try:
			connection.request(method, self._path(suffix), body=data, headers=headers)
			response = connection.getresponse()
			status = response.status
			if 300 <= status <= 399:
				raise ProviderError(E_NET, f"redirect refused (HTTP {status})")
			if status < 200 or status >= 300:
				raise self._errorFromResponse(status, response)
			contentType = (response.getheader("Content-Type") or "").lower()
			raw = response.read(MAX_RESPONSE_BYTES + 1)
			if len(raw) > MAX_RESPONSE_BYTES:
				raise ProviderError(E_SERVER, "answer too large")
			return raw, contentType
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

	def _streamRequest(self, body: dict, onDelta=None) -> str:
		self._checkCancelled()
		connection = self._newConnection()
		with self._lock:
			self._conn = connection
		data = json.dumps(body, ensure_ascii=False).encode("utf-8")
		headers = self._headers("text/event-stream")
		headers["Content-Type"] = "application/json"
		response = None
		try:
			connection.request("POST", self._path("/chat/completions"), body=data, headers=headers)
			response = connection.getresponse()
			status = response.status
			if 300 <= status <= 399:
				raise ProviderError(E_NET, f"redirect refused (HTTP {status})")
			if status < 200 or status >= 300:
				raise self._errorFromResponse(status, response)
			contentType = (response.getheader("Content-Type") or "").lower()
			if "text/event-stream" not in contentType:
				# Some local servers ignore stream=true and answer JSON.
				raw = response.read(MAX_RESPONSE_BYTES + 1)
				if len(raw) > MAX_RESPONSE_BYTES:
					raise ProviderError(E_SERVER, "answer too large")
				return self._textFromRaw(raw, onDelta)
			total = 0

			def lineGenerator():
				nonlocal total
				for line in response:
					total += len(line)
					if total > MAX_RESPONSE_BYTES:
						raise ProviderError(E_SERVER, "answer too large")
					yield line

			text, finishReason = parseSseLines(lineGenerator(), onDelta, self._cancel)
			if not text:
				raise ProviderError(E_CONTENT, f"empty answer (finish_reason: {finishReason or 'unknown'})")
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

	def _textFromRaw(self, raw: bytes, onDelta=None) -> str:
		text = raw.decode("utf-8", "replace")
		if text.lstrip().startswith("data:"):
			parsed, finishReason = parseSseLines(text.splitlines(), onDelta, self._cancel)
			if not parsed:
				raise ProviderError(E_CONTENT, f"empty answer (finish_reason: {finishReason or 'unknown'})")
			return parsed
		try:
			payload = json.loads(text)
		except ValueError:
			raise ProviderError(E_SERVER, "invalid JSON response")
		if isinstance(payload, dict) and payload.get("error"):
			raise _eventError(payload)
		answer, finishReason = _extractMessageText(payload if isinstance(payload, dict) else {})
		if not answer:
			raise ProviderError(E_CONTENT, f"empty answer (finish_reason: {finishReason or 'unknown'})")
		if onDelta is not None:
			onDelta(answer)
		return answer

	# Public API ---------------------------------------------------------

	def chat(self, messages, systemPrompt: str = "", onDelta=None) -> str:
		"""Sends the chat and returns the answer. ``onDelta`` receives streamed chunks."""
		self._beginActive()
		try:
			self._checkCancelled()
			return self._chat(messages, systemPrompt, onDelta)
		except ProviderError as error:
			if error.code != E_CANCELLED and self._serverStoppedUnderUs():
				raise ProviderError(E_CANCELLED, "cancelled")
			raise
		finally:
			self._endActive()

	def _chat(self, messages, systemPrompt: str = "", onDelta=None) -> str:
		self._runPreflight()
		body = buildChatBody(self.model, messages, systemPrompt, self.maxTokens, stream=True)
		received: list[str] = []

		def delta(text: str) -> None:
			received.append(text)
			if onDelta is not None:
				try:
					onDelta(text)
				except Exception:
					logger.debug("onDelta callback failed", exc_info=True)

		try:
			return self._streamRequest(body, delta)
		except ProviderError as error:
			# Some reasoning models reject max_tokens; retry once without it when
			# no text was streamed yet (so the user does not hear duplicates).
			if (
				error.code == E_MODEL
				and self.maxTokens
				and not received
				and "max_tokens" in error.detail.lower()
			):
				body.pop("max_tokens", None)
				logger.info("provider rejected max_tokens; retrying without it")
				return self._streamRequest(body, delta)
			raise

	def transcribe(
		self,
		audio: bytes,
		model: str = "",
		language: str = "",
		prompt: str = "",
		filename: str = "audio.wav",
	) -> str:
		"""Sends a WAV recording to ``/audio/transcriptions`` and returns text."""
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
		self._runPreflight()
		chosenModel = (model or self.model or "").strip()
		if not chosenModel:
			raise ProviderError(E_MODEL, "no transcription model is configured")
		if not audio:
			raise ProviderError(E_CONTENT, "empty audio")
		fields = {"model": chosenModel, "response_format": "json"}
		if language:
			fields["language"] = language
		if prompt:
			fields["prompt"] = prompt
		contentType, body = buildMultipart(
			fields,
			[("file", filename, "audio/wav", audio)],
		)
		raw, _contentType = self._requestBytesRaw("POST", "/audio/transcriptions", body, contentType)
		try:
			payload = json.loads(raw.decode("utf-8", "replace"))
		except ValueError:
			raise ProviderError(E_SERVER, "invalid JSON response")
		if isinstance(payload, dict) and payload.get("error"):
			raise _eventError(payload)
		text = payload.get("text") if isinstance(payload, dict) else None
		if text is None and isinstance(payload, dict):
			text = payload.get("transcription")
		text = str(text or "").strip()
		if not text:
			raise ProviderError(E_CONTENT, "empty transcription")
		return text

	def listModels(self) -> list[str]:
		raw, _contentType = self._requestBytes("GET", "/models")
		try:
			payload = json.loads(raw.decode("utf-8", "replace"))
		except ValueError:
			raise ProviderError(E_SERVER, "invalid JSON response")
		if not isinstance(payload, dict):
			raise ProviderError(E_SERVER, "unexpected response")
		items = payload.get("data")
		if not isinstance(items, list):
			items = payload.get("models") if isinstance(payload.get("models"), list) else []
		ids = []
		for item in items:
			if isinstance(item, dict):
				modelId = item.get("id") or item.get("name") or ""
				if modelId:
					ids.append(str(modelId))
			elif isinstance(item, str):
				ids.append(item)
		return sorted(set(ids))

	def testConnection(self) -> tuple[list[str], float]:
		started = time.monotonic()
		models = self.listModels()
		return models, time.monotonic() - started

	def close(self) -> None:
		self.cancel()
