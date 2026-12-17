# -*- coding: UTF-8 -*-
"""Microsoft Translator, key-free, through the Edge translate endpoint.

This is the same engine other NVDA translation add-ons expose as
"Microsoft Translator (key-free)" (for example Polyglot, which migrated
to this endpoint after Microsoft retired the old
``edge.microsoft.com/translate/auth`` token flow -- that endpoint now
answers 404).  The current shape is:

    POST https://edge.microsoft.com/translate/translatetext
         ?from=<source or empty for auto-detect>&to=<target>
         &isEnterpriseClient=false
    Content-Type: application/json
    Body: ["text to translate", ...]

    -> [{"detectedLanguage": {"language": "pt", "score": 1.0},
         "translations": [{"text": "...", "to": "en"}]}]

No key, no account.  It is an unofficial endpoint with no SLA, so every
failure here is a normal :class:`ProviderError` and the caller falls
back to the local model.  Long texts are split into chunks well under
the empirical 50,000-character request limit.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

from ..core import errors
from ..core.errors import ProviderError
from ..core.logging import getLogger
from ..core.online import microsoftLanguage

__all__ = ["MicrosoftTranslateProvider", "splitChunks"]

logger = getLogger("microsoft")

_ENDPOINT = "https://edge.microsoft.com/translate/translatetext"
#: Safe chunk size: the endpoint's empirical hard limit is 50,000
#: characters per request; stay well under it.
_MAX_CHUNK = 10000
_USER_AGENT = (
	"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
	"(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0"
)


def splitChunks(text: str, limit: int = _MAX_CHUNK) -> list[str]:
	"""Splits ``text`` into chunks of at most ``limit`` characters.

	Splits on paragraph, then sentence, then word boundaries where
	possible, so the translation keeps its shape.  Joining the chunks
	with "" reproduces the original text exactly.
	"""
	if len(text) <= limit:
		return [text]
	chunks: list[str] = []
	rest = text
	while len(rest) > limit:
		window = rest[:limit]
		cut = window.rfind("\n\n")
		if cut < limit // 2:
			cut = max(window.rfind(". "), window.rfind(".\n"), window.rfind("! "), window.rfind("? "))
			if cut >= 0:
				cut += 1
		if cut < limit // 2:
			cut = window.rfind(" ")
		if cut <= 0:
			cut = limit
		chunks.append(rest[:cut])
		rest = rest[cut:]
	if rest:
		chunks.append(rest)
	return chunks


class MicrosoftTranslateProvider:
	"""One-shot translation client; ``cancel`` aborts between chunks."""

	name = "Microsoft Translator"

	def __init__(self, timeout: float = 20, opener=None):
		self._timeout = timeout
		self._opener = opener or urllib.request.urlopen
		self._cancelled = threading.Event()
		self._response = None
		self._lock = threading.Lock()

	def cancel(self) -> None:
		self._cancelled.set()
		with self._lock:
			response = self._response
		if response is not None:
			try:
				response.close()
			except Exception:
				pass

	def close(self) -> None:
		self.cancel()

	def _checkCancelled(self) -> None:
		if self._cancelled.is_set():
			raise ProviderError(errors.E_CANCELLED, "translation cancelled")

	def _translateChunk(self, text: str, source: str, target: str) -> str:
		query = urllib.parse.urlencode(
			{
				"from": microsoftLanguage(source),
				"to": microsoftLanguage(target),
				"isEnterpriseClient": "false",
			}
		)
		request = urllib.request.Request(
			f"{_ENDPOINT}?{query}",
			data=json.dumps([text], ensure_ascii=False).encode("utf-8"),
			headers={"Content-Type": "application/json", "User-Agent": _USER_AGENT},
			method="POST",
		)
		try:
			response = self._opener(request, timeout=self._timeout)
		except urllib.error.HTTPError as error:
			raise errors.httpError(error.code, fallbackDetail="Microsoft Translator") from None
		except Exception as error:
			if self._cancelled.is_set():
				raise ProviderError(errors.E_CANCELLED, "translation cancelled") from None
			raise ProviderError(
				errors.E_NET, f"Microsoft Translator: {type(error).__name__}"
			) from None
		with self._lock:
			self._response = response
		try:
			body = response.read()
		except Exception as error:
			if self._cancelled.is_set():
				raise ProviderError(errors.E_CANCELLED, "translation cancelled") from None
			raise ProviderError(
				errors.E_NET, f"Microsoft Translator: {type(error).__name__}"
			) from None
		finally:
			with self._lock:
				self._response = None
			try:
				response.close()
			except Exception:
				pass
		try:
			data = json.loads(body.decode("utf-8", "replace"))
			translated = data[0]["translations"][0]["text"]
		except Exception:
			raise ProviderError(
				errors.E_CONTENT, "unexpected response from Microsoft Translator"
			) from None
		if not isinstance(translated, str) or not translated.strip():
			raise ProviderError(errors.E_CONTENT, "empty translation from Microsoft Translator")
		return translated

	def translate(self, text: str, source: str = "auto", target: str = "pt") -> str:
		self._checkCancelled()
		parts = []
		for chunk in splitChunks(text):
			self._checkCancelled()
			if not chunk.strip():
				parts.append(chunk)
				continue
			parts.append(self._translateChunk(chunk, source, target))
		self._checkCancelled()
		return "".join(parts)
