# -*- coding: UTF-8 -*-
"""Online models: choices, model catalogues and API-key checks.

Stage 1 of the online design approved by the user:

- one master switch, "allow online models", off by default, so a fresh
  install stays 100% offline until the user turns it on;
- per-function choice, local or online: dictation online is Groq
  (Whisper), translation online is Microsoft Translator without a key,
  description/questions and rewrite online are Gemini, and dictation
  cleanup and style online are Groq text models (same key as dictation);
- API keys live in :mod:`.secrets` (DPAPI), never in the config file,
  never in the log;
- a "test key" check per provider: format first, then a lightweight
  authenticated request, so a wrong key is found in settings and not in
  the middle of a description.

This module is pure (no NVDA, no wx) and the HTTP opener is injectable,
so every decision here is testable outside NVDA without real keys.
Groq dictation execution arrived in 1.0.3 (see
``providers/groq_whisper.py``), Groq cleanup in 1.0.7, Groq rewrite
in 1.0.9 (see ``providers/groq_chat.py``) and Gemini description and
image questions in 1.2.0 (see ``providers/gemini.py``).  Since 1.2.0
the Groq text model and the Gemini model are fixed sensible defaults,
not settings choices: a list only invited picking a model the account
cannot reach (the Llama models answer 404 on the user's account, while
``qwen/qwen3.8-27b`` works), so an unavailable default is retried once
with an automatic reserve and reported, never sent back to settings.

Since 1.5.0 a temporary online failure (the provider answering 5xx
under high demand, a timeout, a network drop) is retried before the
local fallback: the user picks how many extra attempts (0-5, default
2) in settings, with a fixed five-second wait between them that
stop-models cancels at once.  A refused key, quota, an unavailable
model (the reserve model above covers that) and cancellation are
never retried.  :func:`runOnlineWithRetries` is that loop, shared by
every online path so the rule lives in one place.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from .errors import E_CANCELLED, E_NET, E_TIMEOUT, ProviderError

__all__ = [
	"FUNCTIONS",
	"PROVIDER_FOR_FUNCTION",
	"GROQ_MODELS",
	"DEFAULT_GROQ_TEXT_MODEL",
	"FALLBACK_GROQ_TEXT_MODEL",
	"DEFAULT_GEMINI_MODEL",
	"FALLBACK_GEMINI_MODEL",
	"DEFAULT_GROQ_MODEL",
	"DEFAULT_ONLINE_RETRIES",
	"MAX_ONLINE_RETRIES",
	"ONLINE_RETRY_WAIT_SECONDS",
	"resolveChoice",
	"shouldUseOnline",
	"validateKeyFormat",
	"testKey",
	"microsoftLanguage",
	"dictationFallbackReason",
	"resolveGroqTextModel",
	"resolveGeminiModel",
	"resolveOnlineRetries",
	"isTemporaryOnlineError",
	"runOnlineWithRetries",
]

#: Functions that can run locally or online, in settings order.
FUNCTIONS = ("dictate", "translate", "describe", "rewrite", "cleanup")

#: Which online provider serves each function.
PROVIDER_FOR_FUNCTION = {
	"dictate": "groq",
	"translate": "microsoft",
	"describe": "gemini",  # description and questions about content/images
	"rewrite": "groq",  # Gemini rewrite comes later (1.0.9)
	"cleanup": "groq",
}

#: Gemini description/questions model: one fixed sensible default
#: (1.2.0), no settings list to pick wrong from.  A saved choice from
#: earlier versions is ignored and migrated on save.  Google retired
#: gemini-2.5-flash for new users (404 on the user's account, 1.2.1)
#: and pointed to gemini-3.5-flash-lite, which is the default now.
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
#: Tried once, automatically, when the fixed default is refused as
#: unavailable (404), before falling back to the local vision model.
#: The "latest" alias follows Google's current Flash model, so a
#: retired default never takes online description down with it.
FALLBACK_GEMINI_MODEL = "gemini-flash-latest"

#: Whisper on Groq.  The large model is the default: it is the most
#: accurate for Portuguese; turbo is faster.
GROQ_MODELS = (
	("whisper-large-v3", "Whisper Large v3"),
	("whisper-large-v3-turbo", "Whisper Large v3 Turbo"),
)
DEFAULT_GROQ_MODEL = "whisper-large-v3"

#: Groq text model for dictation cleanup and rewrite: one fixed
#: default (1.2.0), proven on the user's account.  The previous
#: settings list only invited choosing a model the account cannot
#: reach (llama-3.3-70b-versatile and llama-3.1-8b-instant both
#: answer 404 there; a weak allam-2-7b invented preambles), so the
#: choice was removed and any saved value is ignored/migrated.
DEFAULT_GROQ_TEXT_MODEL = "qwen/qwen3.8-27b"
#: Tried once, automatically, when the fixed default is refused as
#: unavailable (404), so cleanup/rewrite still run online and the
#: user is told, without being sent to settings to pick a model.
FALLBACK_GROQ_TEXT_MODEL = "openai/gpt-oss-120b"


def resolveGroqTextModel(saved: str = "", options=None) -> str:
	"""The fixed Groq text model; any saved choice is migrated away.

	Kept as a function so callers (and old saved values such as a
	weak allam-2-7b or an unreachable Llama) resolve without
	breaking: the answer is always the proven default (1.2.0).
	"""
	return DEFAULT_GROQ_TEXT_MODEL


def resolveGeminiModel(saved: str = "") -> str:
	"""The fixed Gemini model; any saved choice is migrated away."""
	return DEFAULT_GEMINI_MODEL


#: Extra online attempts after a temporary failure (1.5.0): the user
#: picks 0-5 in settings (Online models group); 0 means fall back to
#: the local model at once, as before.  The wait between attempts is
#: fixed, long enough for a demand spike to pass and short enough
#: that the progress beep still reads as "working", not "stuck".
DEFAULT_ONLINE_RETRIES = 2
MAX_ONLINE_RETRIES = 5
ONLINE_RETRY_WAIT_SECONDS = 5.0


def resolveOnlineRetries(value) -> int:
	"""Normalises the saved retry count to 0..MAX_ONLINE_RETRIES."""
	try:
		retries = int(value)
	except (TypeError, ValueError):
		return DEFAULT_ONLINE_RETRIES
	return max(0, min(MAX_ONLINE_RETRIES, retries))


def isTemporaryOnlineError(error) -> bool:
	"""True when repeating the same online call may succeed.

	Temporary means the provider was overloaded (HTTP 5xx, e.g.
	Gemini answering 503 "high demand"), the call timed out, or the
	network dropped.  Never temporary: a refused or missing key
	(400/401/403, E-CONFIG), quota (429 -- repeating only burns the
	limit faster), an unavailable model (404/410, E-MODEL -- the
	automatic reserve model covers that), content the provider
	refused or returned empty (E-CONTENT) and cancellation.
	"""
	code = getattr(error, "code", "")
	if code in (E_TIMEOUT, E_NET):
		return True
	status = getattr(error, "status", None)
	return isinstance(status, int) and 500 <= status <= 599


def runOnlineWithRetries(
	job,
	attempt,
	*,
	retries=DEFAULT_ONLINE_RETRIES,
	waitSeconds: float = ONLINE_RETRY_WAIT_SECONDS,
	onRetry=None,
):
	"""Runs ``attempt()``, repeating temporary online failures.

	``attempt`` is a zero-argument callable doing one online call;
	it must build a fresh provider per call where the provider's
	cancel state is sticky.  After a temporary failure (see
	:func:`isTemporaryOnlineError`) the call is repeated up to
	``retries`` extra times, waiting ``waitSeconds`` between tries.
	The wait ends at once when the job is cancelled (stop-models),
	and cancellation is never retried nor turned into a fallback:
	it raises ``ProviderError(E_CANCELLED)``.  Any other failure
	raises the last error unchanged, so the caller falls back to
	the local model and speaks the usual warning only then.

	``onRetry(error, retryNumber, retries)`` is called before each
	wait, for logging; nothing is spoken here.  ``job`` only needs
	``cancelled`` and, for the cancellable wait, ``cancelEvent``.
	"""
	retries = resolveOnlineRetries(retries)
	retryNumber = 0
	while True:
		try:
			return attempt()
		except ProviderError as error:
			if error.code == E_CANCELLED or getattr(job, "cancelled", False):
				raise ProviderError(E_CANCELLED, "cancelled") from None
			if retryNumber >= retries or not isTemporaryOnlineError(error):
				raise
			retryNumber += 1
			if onRetry is not None:
				try:
					onRetry(error, retryNumber, retries)
				except Exception:
					pass
			cancelEvent = getattr(job, "cancelEvent", None)
			if cancelEvent is not None:
				if cancelEvent.wait(waitSeconds):
					raise ProviderError(E_CANCELLED, "cancelled") from None
			elif waitSeconds > 0:
				time.sleep(waitSeconds)
			if getattr(job, "cancelled", False):
				raise ProviderError(E_CANCELLED, "cancelled") from None


# Accepted key prefixes per provider.  Google AI Studio keys used to
# start with "AIza"; newer keys start with "AQ." instead.  Both are
# accepted, and both authenticate through the x-goog-api-key header
# below (never the ?key= query string).
_KEY_PREFIXES = {
	"gemini": ("AIza", "AQ."),
	"groq": ("gsk_",),
}

#: Lightweight authenticated endpoints used only by "test key".
_TEST_URLS = {
	"gemini": "https://generativelanguage.googleapis.com/v1beta/models",
	"groq": "https://api.groq.com/openai/v1/models",
}

# Microsoft language codes that differ from ours.
_MICROSOFT_LANGUAGES = {
	"zh": "zh-Hans",
	"pt": "pt",
}


def resolveChoice(value) -> str:
	"""Normalises a per-function choice to "local" or "online"."""
	return "online" if str(value or "").strip().lower() == "online" else "local"


def shouldUseOnline(enabled, choice) -> bool:
	"""Online only when the master switch is on AND the function chose it."""
	return bool(enabled) and resolveChoice(choice) == "online"


def microsoftLanguage(code: str) -> str:
	"""Maps our language code to Microsoft Translator's; auto stays empty."""
	code = str(code or "").strip().lower()
	if code in ("", "auto"):
		return ""
	return _MICROSOFT_LANGUAGES.get(code, code)


def validateKeyFormat(provider: str, key: str) -> str:
	"""Returns "" when the format looks right, else a short reason code.

	Reason codes: "empty", "spaces", "short", "prefix".  Deliberately
	lenient about length: providers change key sizes, and the real test
	is the authenticated request in :func:`testKey`.
	"""
	key = str(key or "").strip()
	if not key:
		return "empty"
	if any(char.isspace() for char in key):
		return "spaces"
	if len(key) < 20:
		return "short"
	prefixes = _KEY_PREFIXES.get(provider, ())
	if prefixes and not key.startswith(prefixes):
		return "prefix"
	return ""


def _testRequest(provider: str, key: str) -> urllib.request.Request:
	url = _TEST_URLS[provider]
	headers = {"Accept": "application/json", "User-Agent": "AccessCription"}
	if provider == "gemini":
		headers["x-goog-api-key"] = key
	else:
		headers["Authorization"] = "Bearer " + key
	return urllib.request.Request(url, headers=headers, method="GET")


def testKey(provider: str, key: str, *, opener=None, timeout: float = 15) -> tuple[str, str]:
	"""Checks a key: format, then one lightweight authenticated request.

	Returns ``(status, detail)`` with status one of "ok", "empty",
	"format", "invalid", "quota", "network".  The key itself is never returned,
	logged or included in the detail.
	"""
	key = str(key or "").strip()
	reason = validateKeyFormat(provider, key)
	if reason == "empty":
		return "empty", ""
	if reason:
		return "format", reason
	if provider not in _TEST_URLS:
		return "format", "provider"
	openUrl = opener or urllib.request.urlopen
	try:
		response = openUrl(_testRequest(provider, key), timeout=timeout)
		try:
			status = int(getattr(response, "status", 200) or 200)
			body = response.read(65536) if hasattr(response, "read") else b""
		finally:
			close = getattr(response, "close", None)
			if callable(close):
				close()
	except urllib.error.HTTPError as error:
		if error.code == 429:
			return "quota", f"HTTP {error.code}"
		if error.code in (400, 401, 403):
			return "invalid", f"HTTP {error.code}"
		return "network", f"HTTP {error.code}"
	except Exception as error:  # DNS, TLS, timeout, offline...
		return "network", type(error).__name__
	if status == 429:
		return "quota", f"HTTP {status}"
	if status in (400, 401, 403):
		return "invalid", f"HTTP {status}"
	if status >= 400:
		return "network", f"HTTP {status}"
	# A 200 with a JSON body is a working key; a 200 with anything else
	# (a captive portal page, say) proves connectivity, not the key.
	try:
		json.loads(body.decode("utf-8", "replace"))
	except Exception:
		return "network", "unexpected response"
	return "ok", ""


def dictationFallbackReason(error) -> str:
	"""Classifies a Groq failure for the spoken fallback warning.

	Returns one of "key", "model", "quota", "tooLong", "timeout",
	"network" or "generic".  Pure and status/code based, so the plugin only has to
	map the reason to a translated sentence.
	"""
	status = getattr(error, "status", None)
	code = getattr(error, "code", "")
	if status in (401, 403) or code == "E-CONFIG":
		return "key"
	if status in (404, 410) or code == "E-MODEL":
		return "model"
	if status == 429:
		return "quota"
	if status == 413:
		return "tooLong"
	if code == "E-TIMEOUT":
		return "timeout"
	if code == "E-NET":
		return "network"
	return "generic"
