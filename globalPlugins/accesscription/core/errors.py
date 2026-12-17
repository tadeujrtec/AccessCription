# -*- coding: UTF-8 -*-
"""Error taxonomy and user-facing messages.

The codes follow the design document (section 13).  Modules raise
``ProviderError`` with one of these codes; the UI asks this module for a short,
translated message and for a redacted diagnostic string.
"""

from __future__ import annotations

import json

from .i18n import _
from .text import redactSecrets, truncate

__all__ = [
	"ProviderError",
	"E_CONFIG",
	"E_NET",
	"E_TIMEOUT",
	"E_SERVER",
	"E_MODEL",
	"E_CONTENT",
	"E_LOCAL",
	"E_OOM",
	"E_DOWNLOAD",
	"E_AUDIO",
	"E_IMAGE",
	"E_PERM",
	"E_INTERNAL",
	"E_CANCELLED",
	"httpError",
	"userMessage",
	"diagnostic",
	"isRetriable",
]

E_CONFIG = "E-CONFIG"
E_NET = "E-NET"
E_TIMEOUT = "E-TIMEOUT"
E_SERVER = "E-SERVER-5xx"
E_MODEL = "E-MODEL"
E_CONTENT = "E-CONTENT"
E_LOCAL = "E-LOCAL"
E_OOM = "E-OOM"
E_DOWNLOAD = "E-DOWNLOAD"
E_AUDIO = "E-AUDIO"
E_IMAGE = "E-IMAGE"
E_PERM = "E-PERM"
E_INTERNAL = "E-INTERNAL"
E_CANCELLED = "E-CANCELLED"

_RETRIABLE = {E_NET, E_TIMEOUT, E_SERVER, E_LOCAL}


class ProviderError(Exception):
	"""An error with a stable code, a safe detail and an optional HTTP status."""

	def __init__(self, code: str, detail: str = "", status: int | None = None, retryAfter: float | None = None):
		self.code = code
		self.detail = redactSecrets(str(detail or ""))[:2000]
		self.status = status
		self.retryAfter = retryAfter
		super().__init__(self.detail or code)

	def __str__(self) -> str:  # keeps tracebacks short
		return f"{self.code}: {self.detail}" if self.detail else self.code


def _extractMessage(payload) -> str:
	if isinstance(payload, dict):
		error = payload.get("error")
		if isinstance(error, dict):
			return str(error.get("message") or error.get("type") or error)
		if isinstance(error, str):
			return error
		for key in ("message", "detail", "error_description"):
			if payload.get(key):
				return str(payload[key])
	return ""


def _retryAfter(payload) -> float | None:
	if not isinstance(payload, dict):
		return None
	value = payload.get("retry_after") or payload.get("retryAfter")
	try:
		return float(value) if value is not None else None
	except (TypeError, ValueError):
		return None


def httpError(status: int, payload=None, fallbackDetail: str = "") -> ProviderError:
	"""Maps an HTTP status and error body to the taxonomy of the design."""
	detail = _extractMessage(payload) or fallbackDetail or f"HTTP {status}"
	low = detail.lower()
	if status in (404, 410):
		code = E_MODEL
	elif status in (400, 413, 422):
		modelWords = ("model", "context", "token", "image", "vision", "modality", "unsupported", "too large")
		code = E_MODEL if any(word in low for word in modelWords) else E_CONTENT
	elif status == 429 or 500 <= status <= 599:
		code = E_SERVER
	elif 300 <= status <= 399:
		code = E_NET
	elif status == 408:
		code = E_TIMEOUT
	else:
		code = E_CONTENT
	return ProviderError(code, detail, status=status, retryAfter=_retryAfter(payload))


def _detailsSuffix(detail: str) -> str:
	detail = redactSecrets(detail).strip()
	if not detail:
		return ""
	return " " + _("Detalhes: {detail}").format(detail=truncate(detail, 180))


def userMessage(error: ProviderError | Exception, providerName: str = "") -> str:
	"""Returns a friendly, translated message. Never includes a stack trace."""
	code = getattr(error, "code", E_INTERNAL)
	detail = getattr(error, "detail", "") or str(error)
	if code == E_CONFIG:
		if detail:
			return _(
				"Configuração incompleta do AccessCription: {detail} Abra Preferências, Configurações do NVDA, AccessCription."
			).format(detail=truncate(detail, 180))
		return _("Configuração incompleta do AccessCription. Abra Preferências, Configurações do NVDA, AccessCription.")
	if code == E_NET:
		return _(
			"Não foi possível falar com o runtime local do AccessCription. Tente de novo; se continuar, reinicie o NVDA."
		) + _detailsSuffix(detail)
	if code == E_TIMEOUT:
		return _(
			"O modelo local demorou demais para responder. Tente de novo ou aumente o tempo limite nas configurações avançadas."
		)
	if code == E_SERVER:
		return _("O runtime local teve um problema. Tente de novo em alguns instantes.") + _detailsSuffix(detail)
	if code == E_MODEL:
		return _(
			"O modelo local não está disponível ou não aceita este conteúdo (por exemplo, uma imagem em um modelo só de texto)."
		) + _detailsSuffix(detail)
	if code == E_CONTENT:
		return _("O modelo local não retornou conteúdo.") + _detailsSuffix(detail)
	if code == E_LOCAL:
		return _(
			"O runtime local do AccessCription não está disponível ou não iniciou. "
			"Abra o menu AccessCription, Modelos e runtime local, para baixar os componentes."
		) + _detailsSuffix(detail)
	if code == E_OOM:
		return _("Memória insuficiente para carregar o modelo. Feche outros aplicativos ou escolha um modelo menor.")
	if code == E_DOWNLOAD:
		return _("O download não foi concluído. Verifique o espaço em disco e a conexão; o AccessCription tenta retomar.") + _detailsSuffix(detail)
	if code == E_AUDIO:
		return _(
			"Não foi possível gravar ou transcrever o áudio. Verifique se o microfone padrão do Windows está "
			"ligado, se os aplicativos de área de trabalho têm permissão para usá-lo e se outro programa não o está usando."
		) + _detailsSuffix(detail)
	if code == E_IMAGE:
		return _("Não foi possível capturar a imagem ou o conteúdo da tela.") + _detailsSuffix(detail)
	if code == E_PERM:
		return _("Não foi possível acessar este conteúdo. Telas seguras, UAC e alguns aplicativos protegidos não permitem captura.")
	if code == E_CANCELLED:
		return _("Operação cancelada.")
	return _("Ocorreu um erro interno no AccessCription.") + _detailsSuffix(detail)


def diagnostic(error: ProviderError | Exception, context: str = "") -> str:
	"""A compact, redacted diagnostic suitable for the clipboard or the log."""
	code = getattr(error, "code", E_INTERNAL)
	detail = redactSecrets(getattr(error, "detail", "") or str(error))
	status = getattr(error, "status", None)
	parts = [f"code={code}"]
	if status is not None:
		parts.append(f"status={status}")
	if context:
		parts.append(f"context={redactSecrets(context)}")
	if detail:
		parts.append(f"detail={truncate(detail, 500)}")
	return " ".join(parts)


def isRetriable(code: str) -> bool:
	return code in _RETRIABLE

