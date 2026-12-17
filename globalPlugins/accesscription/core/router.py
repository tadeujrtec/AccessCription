# -*- coding: UTF-8 -*-
"""Task routing for the local runtime.

Everything runs on this computer: llama.cpp for text and vision and
whisper.cpp for dictation.  The router asks the runtime to get the right model
ready and hands back a small client object for the task.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..providers.local_whisper import LocalWhisperProvider
from ..providers.openai_compat import OpenAICompatProvider
from ..runtime import catalog
from . import config as configModule
from .errors import E_LOCAL, E_MODEL, ProviderError
from .logging import getLogger

__all__ = ["Selection", "Preview", "Router"]

logger = getLogger("router")

LOCAL_ID = "local"
LOCAL_NAME = "Local"


@dataclass
class Selection:
	task: str
	model: str
	vision: bool = False
	providerId: str = LOCAL_ID
	displayName: str = LOCAL_NAME


@dataclass
class Preview:
	providerId: str
	name: str
	model: str


def _get(section, key: str, default=None):
	try:
		value = section[key]
	except (KeyError, TypeError):
		return default
	return default if value is None else value


class Router:
	def __init__(self, localRuntime=None, confGetter=None):
		self.localRuntime = localRuntime
		self._conf = confGetter or configModule.conf

	def _configuredModel(self, task: str) -> str:
		"""Saved choice, or "" for automatic (best installed, 1.0.8)."""
		localConf = _get(self._conf(), "local", {})
		key = "whisperModel" if task == "dictate" else "textModel"
		value = str(_get(localConf, key, "") or "").strip()
		return "" if value.lower() == "auto" else value

	def _automaticModelId(self, task: str) -> str:
		"""Best installed model id for ``task``, or "" if none is."""
		runtime = self.localRuntime
		if runtime is None:
			return ""
		try:
			if task == "dictate":
				asset = runtime.bestInstalledWhisper()
			else:
				asset = runtime.bestInstalledLlama(task)
		except Exception:
			asset = None
		return asset.id if asset is not None else ""

	def resolve(self, task: str, online: bool = False) -> Selection:
		"""Prepares the runtime for ``task``; raises ``ProviderError`` if it cannot.

		With ``online=True`` the task will run online first, so a
		missing local model must not block it (1.0.8: online dictation
		was refused because automatic demanded whisper-base).  The
		selection then names the best installed local model for the
		fallback, or "" when none is installed; the fallback itself
		still errors clearly if it is ever needed.
		"""
		if online:
			# The task runs online first (dictation, cleanup, rewrite,
			# description/questions since 1.2.0); the selection only
			# names the local fallback, so a missing local model must
			# never block the online run.  For description the
			# fallback must be a vision model, so the best installed
			# vision model wins over a saved text-only choice.
			if task == "describe":
				model = self._automaticModelId(task) or self._configuredModel(task)
			else:
				model = self._configuredModel(task) or self._automaticModelId(task)
			return Selection(task=task, model=model)
		if self.localRuntime is None:
			raise ProviderError(E_LOCAL, "o runtime local não está disponível nesta instalação.")
		endpoint = self.localRuntime.prepare(task, "")
		if task == "dictate":
			if not endpoint.whisperModel:
				raise ProviderError(E_MODEL, "nenhum modelo local de transcrição está instalado.")
			return Selection(task=task, model=endpoint.whisperModel)
		if task == "describe" and not endpoint.vision:
			raise ProviderError(
				E_MODEL,
				"o modelo local escolhido não aceita imagens. Selecione o modelo de visão nas configurações.",
			)
		return Selection(task=task, model=endpoint.model, vision=endpoint.vision)

	def preview(self, task: str) -> Preview | None:
		"""Best-effort label for the palette; never raises and never starts anything."""
		try:
			modelId = self._configuredModel(task) or self._automaticModelId(task)
			if not modelId:
				return Preview(LOCAL_ID, LOCAL_NAME, "")
			asset = catalog.findModel(modelId)
			return Preview(LOCAL_ID, LOCAL_NAME, asset.name if asset is not None else modelId)
		except Exception:
			return None

	def makeProvider(
		self,
		selection: Selection,
		timeout: float = 180,
		maxTokens: int = 0,
		model: str = "",
		kind: str = "",
	):
		"""Builds a provider; ``kind`` is "stt" (Whisper) or "text" (llama).

		Callers that mix both in one task (dictation cleanup/translation)
		must pass ``kind`` explicitly: an empty ``model`` means "automatic
		model", never "use the transcription provider for chat".
		"""
		if self.localRuntime is None:
			raise ProviderError(E_LOCAL, "runtime local indisponível")
		if kind == "stt" or (not kind and selection.task == "dictate" and not model):
			return LocalWhisperProvider(
				self.localRuntime,
				model=selection.model,
				timeout=timeout,
				name=selection.displayName,
			)
		# Text and vision always go through the managed llama-server.  Asking
		# the runtime here also restarts it if it was stopped after idling.
		# An empty model means automatic (best installed); a dictation
		# selection's model is a Whisper id and must never be passed
		# as the text model.
		chosen = (model or "").strip()
		if not chosen and selection.task != "dictate":
			chosen = selection.model
		endpoint = self.localRuntime.textEndpoint(chosen)
		return OpenAICompatProvider(
			baseUrl=endpoint.baseUrl,
			model=endpoint.model,
			timeout=timeout,
			maxTokens=maxTokens,
			name=selection.displayName,
			vision=selection.vision,
			preflight=self.localRuntime.waitLlamaReady,
			runtime=self.localRuntime,
			serverKind="llama",
		)
