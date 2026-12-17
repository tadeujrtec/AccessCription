# -*- coding: UTF-8 -*-
"""Global plugin wiring for AccessCription.

Only this module imports NVDA's wx/UI modules.  The pure modules (text,
prompts, router, tests) stay importable outside NVDA.
"""

from __future__ import annotations

import os
import threading
import time

import addonHandler
import api
import config
import globalPluginHandler
import globalVars
import gui
import tones
import ui
import wx
from logHandler import log
from scriptHandler import script

# Install translations before importing add-on modules, so module-level
# strings (script descriptions, palette labels) are localised too.
addonHandler.initTranslation()

from .core import changelog as whatsNew
from .core import config as addonConfig
from .core import online as onlineCore
from .core import errors, logging as coreLogging
from .core.errors import E_CANCELLED, E_CONFIG, E_LOCAL, ProviderError
from .core.busy import activeTask
from .core.history import HistoryStore, makeTitle
from .core.i18n import _
from .core.jobs import JobManager
from .core.lastimage import LastDescribedImage
from .core.progress import ProgressBeeper
from .core.results import resultDelivery, speechPlan
from .core.router import Router, Selection
from .core.secrets import SecretStore
from .providers.gemini import GeminiProvider
from .providers.groq_chat import GroqChatProvider
from .providers.groq_whisper import GroqWhisperProvider
from .providers.microsoft_translate import MicrosoftTranslateProvider
from .audio.recorder import Recorder
from .audio.wav import durationSeconds, noSpeechReason, splitWav
from .imaging.screencurtain import ScreenCurtainError
from .runtime.manager import LocalRuntime
from .tasks import ask as askTask
from .tasks import context as contextTask
from .tasks import describe, dictate as dictateTask, prompts, rewrite as rewriteTask
from .tasks import translate as translateTask
from .ui.ask_dialog import AskDialog
from .ui.image_ask_dialog import ImageAskDialog
from .ui.dictate_dialog import DictateDialog, DictateResult
from .ui.history_dialog import openHistoryDialog
from .ui.insert import copyText, pasteText
from .ui.palette import PaletteAction, PaletteDialog
from .ui.result import ResultPanel
from .ui.rewrite_mode_dialog import RewriteModeDialog
from .ui.speech import SpeechStreamer, lastSpoken, message, speak, suppressCapture
from .ui.help_dialog import HelpDialog
from .ui.whatsnew_dialog import WhatsNewDialog


ADDON_DIR = os.path.dirname(os.path.abspath(__file__))

# Translators: category of the AccessCription commands in Input Gestures.
SCRIPT_CATEGORY = _("AccessCription")

_LOGGER = coreLogging.getLogger("plugin")


def _configBool(path, default: bool = False) -> bool:
	try:
		return bool(addonConfig.getValue(path, default))
	except Exception:
		return default


def _configStr(path, default: str = "") -> str:
	try:
		return str(addonConfig.getValue(path, default) or default or "")
	except Exception:
		return default


def _configInt(path, default: int) -> int:
	try:
		return int(addonConfig.getValue(path, default))
	except Exception:
		return default


class AccessCriptionPlugin:
	"""Lifecycle, menu, palette and the Describe workflow."""

	def __init__(self):
		configPath = getattr(globalVars.appArgs, "configPath", None) or os.path.expanduser("~")
		self.dataDir = os.path.join(configPath, "accesscription")
		os.makedirs(self.dataDir, exist_ok=True)
		addonConfig.initConfig()
		coreLogging.setup(self.dataDir, _configStr(("logLevel",), "info"))
		self.localRuntime = LocalRuntime(self.dataDir, confGetter=addonConfig.conf)
		# API keys for online models, DPAPI-encrypted; never in nvda.ini.
		self.secretStore = SecretStore(self.dataDir)
		self.router = Router(localRuntime=self.localRuntime)
		self.jobs = JobManager(post=wx.CallAfter)
		# Short discreet tone every 2 seconds while a task works, so the
		# user knows it has not frozen.  First beep only after 2 seconds:
		# quick tasks never beep.  See core/progress.py.
		self.progressBeeper = ProgressBeeper(lambda: tones.beep(520, 40))
		self.resultPanel: ResultPanel | None = None
		self.history = HistoryStore(
			self.dataDir,
			enabled=self._historyEnabled(),
			saveDictations=_configBool(("saveDictations",), True),
		)
		self.recorder = Recorder()
		self._activeProvider = None
		self._lastScope = ""
		self._settingsPanel = None
		self._menu = None
		self._menuItem = None
		self._menuOwner = None
		self._menuBindings: list[tuple[object, object, int]] = []
		self._dictateTarget = None
		self._dictateProvider = None
		self._dictateStarted = 0.0
		self._dictateTranslate = False
		self._translateProvider = None
		self._rewriteProvider = None
		self._rewriteTarget = None
		self._rewriteDialogOpen = False
		self._askDialog: AskDialog | None = None
		self._askProvider = None
		self._askTurns: list[dict] = []
		self._askThreadId = ""
		self._speechCapturePoint = None
		# Last described image + follow-up Q&A, memory only.  Stopping
		# the models does not clear it; unloading the add-on does.
		self._lastImage = LastDescribedImage()
		self._imageAskProvider = None
		self._imageAskDialog = None
		self._stoppingModels = False
		# Who owns the open recording: "dictate" or "imageAsk".
		self._recordingOwner: str | None = None
		self._whatsNewDialog = None
		self._whatsNewTimer = None
		self._registerSpeechCapture()
		self._registerSettings()
		self._buildMenu()
		_LOGGER.info("AccessCription loaded; data=%s", self.dataDir)
		# What's new, once per update, delayed so it never blocks NVDA
		# startup or cuts the startup announcements.  Modeless window.
		try:
			self._whatsNewTimer = wx.CallLater(2000, self._maybeShowWhatsNew)
		except Exception:
			_LOGGER.warning("could not schedule the what's-new check", exc_info=True)

	# -- lifecycle -------------------------------------------------------

	def terminate(self) -> None:
		if self._whatsNewTimer is not None:
			try:
				self._whatsNewTimer.Stop()
			except Exception:
				pass
			self._whatsNewTimer = None
		if self._whatsNewDialog is not None:
			try:
				self._whatsNewDialog.destroy()
			except Exception:
				pass
			self._whatsNewDialog = None
		self._unregisterSpeechCapture()
		self._lastImage.clear()
		try:
			self.progressBeeper.stopAll()
		except Exception:
			pass
		try:
			self.jobs.shutdown()
		except Exception:
			pass
		try:
			if self.recorder.active:
				self.recorder.cancel()
		except Exception:
			pass
		for providerName in ("_activeProvider", "_dictateProvider", "_translateProvider", "_rewriteProvider", "_askProvider", "_imageAskProvider"):
			provider = getattr(self, providerName, None)
			if provider is None:
				continue
			try:
				provider.cancel()
			except Exception:
				pass
			setattr(self, providerName, None)
		try:
			self.localRuntime.shutdown()
		except Exception:
			_LOGGER.warning("could not stop the local runtime", exc_info=True)
		# No cancelSpeech on unload: it would cut whatever NVDA is
		# saying just because the add-on is being disabled/restarted.
		if self.resultPanel is not None:
			try:
				self.resultPanel.destroy()
			except Exception:
				pass
			self.resultPanel = None
		if self._askDialog is not None:
			try:
				self._askDialog.destroy()
			except Exception:
				pass
			self._askDialog = None
		self._unregisterSettings()
		self._removeMenu()
		_LOGGER.info("AccessCription unloaded")

	def applySettings(self) -> None:
		# Runs on the NVDA thread from the settings dialog: every step
		# is guarded and logged, nothing blocks (the runtime reset
		# already stops servers on a background thread), and a failure
		# here must never take the dialog or NVDA down.
		_LOGGER.info("applySettings: started")
		try:
			coreLogging.setup(self.dataDir, _configStr(("logLevel",), "info"))
		except Exception:
			_LOGGER.warning("could not apply log settings", exc_info=True)
		try:
			self.history.setEnabled(self._historyEnabled())
			self.history.setSaveDictations(_configBool(("saveDictations",), True))
		except Exception:
			_LOGGER.warning("could not apply history settings", exc_info=True)
		try:
			self.localRuntime.reset()
		except Exception:
			_LOGGER.warning("could not reset the local runtime", exc_info=True)
		if self._askDialog is not None:
			try:
				self._askDialog.setHistoryEnabled(self._historyEnabled())
			except Exception:
				_LOGGER.warning("could not update the ask dialog", exc_info=True)
		_LOGGER.info("applySettings: finished")

	# -- last spoken text capture ----------------------------------------

	def _registerSpeechCapture(self) -> None:
		"""Feeds NVDA speech into the last-spoken capture.

		``speech.extensions.pre_speech`` is NVDA's own extension point,
		notified with the speech sequence right before NVDA speaks it
		(the same point NVDA's repeat-last-spoken feature uses).  The
		handler only reads strings and never touches the sequence, so
		normal speech is unaffected.  ``pre_speechQueued`` is the
		fallback on builds without ``pre_speech``.
		"""
		try:
			from speech import extensions as speechExtensions
		except Exception:
			_LOGGER.warning("speech extensions unavailable; last-spoken capture off")
			return
		for name in ("pre_speech", "pre_speechQueued"):
			point = getattr(speechExtensions, name, None)
			if point is None:
				continue
			try:
				point.register(self._onNvdaSpeech)
			except Exception:
				_LOGGER.warning("could not register %s", name, exc_info=True)
				continue
			self._speechCapturePoint = point
			_LOGGER.info("last-spoken capture registered on speech.extensions.%s", name)
			return
		_LOGGER.warning("no speech extension point found; last-spoken capture off")

	def _unregisterSpeechCapture(self) -> None:
		point = getattr(self, "_speechCapturePoint", None)
		self._speechCapturePoint = None
		if point is not None:
			try:
				point.unregister(self._onNvdaSpeech)
			except Exception:
				pass
		lastSpoken.clear()

	def _onNvdaSpeech(self, speechSequence=None, **kwargs) -> None:
		# Runs inside NVDA's speak path: never raise, never block.
		try:
			lastSpoken.noteSequence(speechSequence)
		except Exception:
			pass

	# -- helpers ---------------------------------------------------------

	def _historyEnabled(self) -> bool:
		return _configBool(("history",), True)

	def _promptLocale(self) -> str:
		language = _configStr(("language",), "auto")
		return prompts.resolvePromptLocale(None if language == "auto" else language)

	def _outputLanguage(self) -> str:
		return prompts.resolveOutputLanguage(_configStr(("prompts", "outputLanguage"), "auto"))

	def _resolveTask(self, task: str, online: bool = False):
		"""Returns ``(selection, None)`` or ``(None, ProviderError)``.

		``online=True``: the task runs online first, so a missing
		local model never blocks it (see Router.resolve).
		"""
		try:
			return self.router.resolve(task, online=online), None
		except ProviderError as error:
			return None, error

	def _onlineFor(self, function: str) -> bool:
		"""True when the master switch is on and ``function`` chose online."""
		return onlineCore.shouldUseOnline(
			_configBool(("online", "enabled"), False),
			_configStr(("online", function), "local"),
		)

	def _onlineRetries(self) -> int:
		"""Extra online attempts after a temporary failure (1.5.0)."""
		return onlineCore.resolveOnlineRetries(
			_configInt(("online", "retries"), onlineCore.DEFAULT_ONLINE_RETRIES)
		)

	def _runOnlineWithRetries(self, job, attempt, task: str, provider: str):
		"""One online call, repeated on temporary failure (1.5.0).

		Overload (5xx), timeout and network drops are retried the
		configured number of times with a fixed five-second wait
		that stop-models cancels at once; the progress beep keeps
		running because this stays inside the same job.  Nothing is
		spoken between attempts -- the caller warns only if every
		attempt fails and it falls back to the local model.  Each
		retry is logged.  Refused keys, quota, unavailable models
		(the reserve model covers those) and cancellation are
		never repeated.
		"""

		def onRetry(error, retryNumber, retries):
			_LOGGER.warning(
				"online %s temporary failure, retrying in %.0fs "
				"(attempt %d of %d): %s",
				task,
				onlineCore.ONLINE_RETRY_WAIT_SECONDS,
				retryNumber,
				retries,
				errors.diagnostic(error, f"task={task} provider={provider}"),
			)

		return onlineCore.runOnlineWithRetries(
			job,
			attempt,
			retries=self._onlineRetries(),
			onRetry=onRetry,
		)

	def _groqModel(self) -> str:
		model = _configStr(("online", "groqModel"), onlineCore.DEFAULT_GROQ_MODEL).strip()
		known = {modelId for modelId, _label in onlineCore.GROQ_MODELS}
		return model if model in known else onlineCore.DEFAULT_GROQ_MODEL

	def _groqTextModel(self) -> str:
		# Fixed default since 1.2.0 (qwen/qwen3.8-27b, proven on the
		# user's account): the settings list only invited picking a
		# model the account cannot reach, so any saved choice is
		# ignored and an unavailable default retries the automatic
		# reserve instead of sending the user to settings.
		return onlineCore.resolveGroqTextModel(
			_configStr(("online", "groqTextModel"), "")
		)

	def _geminiModel(self) -> str:
		# Fixed sensible default (Gemini 3.5 Flash Lite since 1.2.1,
		# after Google retired 2.5 Flash for new users), no settings
		# list; an unavailable default retries the automatic reserve.
		return onlineCore.resolveGeminiModel(
			_configStr(("online", "geminiModel"), "")
		)

	def _geminiProvider(self, timeout, maxTokens, model=None):
		try:
			apiKey = self.secretStore.get("gemini")
		except Exception:
			apiKey = ""
		return GeminiProvider(
			apiKey,
			model=model or self._geminiModel(),
			timeout=timeout,
			maxTokens=maxTokens,
		)

	def _runGeminiOnline(self, job, run, timeout, maxTokens, task):
		"""Runs one Gemini request, retrying the reserve model once.

		Returns ``(text, model, warning)``; warning is spoken when the
		reserve model had to be used.  Raises the last ProviderError
		when every attempt fails, so the caller falls back to the
		local vision model with the usual clear warning.  Only an
		unavailable model (404) is worth the reserve model; a
		temporary failure (503 high demand, timeout, network) is
		repeated with the same model first (1.5.0), so overload
		never drops straight to the slow local model.
		"""
		model = self._geminiModel()

		def attemptOnce():
			modelsToTry = [model]
			if model != onlineCore.FALLBACK_GEMINI_MODEL:
				modelsToTry.append(onlineCore.FALLBACK_GEMINI_MODEL)
			onlineError = None
			for attemptModel in modelsToTry:
				gemini = self._geminiProvider(
					timeout, maxTokens, model=attemptModel
				)
				try:
					text = run(job, gemini)
					_LOGGER.info(
						"%s online: provider=gemini model=%s", task, gemini.model
					)
					warning = ""
					if attemptModel != model:
						warning = _(
							"O modelo padrão da Gemini não está disponível "
							"na sua conta; foi usado outro modelo da Gemini."
						)
					return text, gemini.model, warning
				except ProviderError as error:
					if error.code == E_CANCELLED or job.cancelled:
						raise ProviderError(E_CANCELLED, "cancelled") from None
					onlineError = error
					_LOGGER.warning(
						"online %s failed (model=%s): %s",
						task,
						attemptModel,
						errors.diagnostic(error, f"task={task} provider=gemini"),
					)
					if onlineCore.dictationFallbackReason(error) != "model":
						break
			raise onlineError

		return self._runOnlineWithRetries(job, attemptOnce, task, "gemini")

	def _onlineGeminiWarning(self, error, generic: str) -> str:
		"""Clear spoken reason for falling back from Gemini to local."""
		messages = {
			"key": _(
				"A chave da Gemini foi recusada ou não está configurada; "
				"usando o modelo local."
			),
			"model": _(
				"O modelo da Gemini não está disponível na sua conta; "
				"usando o modelo local."
			),
			"quota": _(
				"A Gemini atingiu o limite de uso; usando o modelo local."
			),
			"timeout": _(
				"A Gemini demorou demais para responder; "
				"usando o modelo local."
			),
			"network": _(
				"Sem conexão com a Gemini; usando o modelo local."
			),
		}
		return messages.get(onlineCore.dictationFallbackReason(error), generic)

	def _onlineCleanupWarning(self, error) -> str:
		"""Clear spoken reason for falling back from Groq cleanup."""
		messages = {
			"key": _(
				"A chave do Groq foi recusada ou não está configurada; "
				"a limpeza foi feita no modelo local."
			),
			"model": _(
				"O modelo de limpeza não está disponível na sua conta "
				"do Groq; a limpeza foi feita no modelo local."
			),
			"quota": _(
				"O Groq atingiu o limite de uso; a limpeza foi feita "
				"no modelo local."
			),
			"timeout": _(
				"O Groq demorou demais para responder; a limpeza foi "
				"feita no modelo local."
			),
			"network": _(
				"Sem conexão com o Groq; a limpeza foi feita no "
				"modelo local."
			),
		}
		return messages.get(
			onlineCore.dictationFallbackReason(error),
			_("A limpeza online falhou; usando o modelo local."),
		)

	def _onlineDictationWarning(self, error) -> str:
		"""Clear spoken reason for falling back from Groq to local."""
		messages = {
			"key": _(
				"A chave do Groq foi recusada ou não está configurada; "
				"usando o modelo local."
			),
			"model": _(
				"O modelo de ditado escolhido não está disponível na "
				"sua conta do Groq; usando o modelo local. Escolha outro "
				"modelo nas configurações, no grupo Modelos online."
			),
			"quota": _(
				"O Groq atingiu o limite de uso; usando o modelo local."
			),
			"tooLong": _(
				"A gravação é longa demais para o Groq; "
				"usando o modelo local."
			),
			"timeout": _(
				"O Groq demorou demais para responder; "
				"usando o modelo local."
			),
			"network": _(
				"Sem conexão com o Groq; usando o modelo local."
			),
		}
		return messages.get(
			onlineCore.dictationFallbackReason(error),
			_("O ditado online falhou; usando o modelo local."),
		)

	def _noAudioDetected(self, stats) -> bool:
		"""True (and spoken) when a recording holds no speech (1.6.0).

		Silence, a near-silent peak or an accidental tap never reach
		transcription, so nothing is inserted and no transcript is
		invented.  Thresholds are conservative (see audio/wav.py):
		quiet real speech still transcribes.
		"""
		reason = noSpeechReason(stats)
		if reason is None:
			return False
		_LOGGER.info(
			"dictation: no audio detected reason=%s seconds=%.2f peak=%s rms=%.1f",
			reason,
			float((stats or {}).get("seconds") or 0),
			(stats or {}).get("peak"),
			float((stats or {}).get("rms") or 0),
		)
		message(_("Nenhum áudio detectado."))
		return True

	def _screenCurtainMessage(self, error) -> str:
		"""Clear spoken warning for a screen-curtain failure (1.6.0)."""
		if getattr(error, "kind", "") == "restore":
			return _(
				"A tela foi capturada, mas não foi possível religar "
				"a cortina de tela. Religue a cortina de tela manualmente."
			)
		return _(
			"Não foi possível desligar a cortina de tela para "
			"capturar a tela. Desligue a cortina de tela e tente de novo."
		)

	def _logUnpunctuatedTranscript(self, text, source) -> None:
		"""Debug-logs a long raw transcript with no punctuation (1.0.5).

		Lets the frequency of Whisper ignoring the style example be
		measured from the log; the minimal safety net (initial capital
		and final full stop) is applied later in ``cleanTranscript``.
		"""
		if dictateTask.needsPunctuationSafetyNet(text):
			_LOGGER.debug(
				"raw transcript without punctuation: source=%s words=%d characters=%d",
				source,
				len((text or "").split()),
				len(text or ""),
			)

	def _transcribeDictation(
		self, job, audio, selection, localProvider, language, vocabulary,
		locale="", warnings=None,
	):
		"""Transcribes locally, or online through Groq with local fallback.

		Returns ``(text, effectiveSelection)``; the effective selection
		names Groq when the online transcription succeeded, so history
		and status tell the truth.  The recording is never lost: any
		online failure (key refused, quota, no network, audio too long)
		falls back to the local Whisper with the same audio and a clear
		spoken warning.  Cancellation never falls back.

		Long recordings are transcribed in pieces under Whisper's
		30-second window, cut at quiet moments (1.0.8: one 40-second
		request came back truncated mid-sentence).  Warnings are
		collected into ``warnings`` and spoken by the caller only after
		the dictated text has been delivered, so the paste keystroke
		never cuts them off.
		"""
		if warnings is None:
			warnings = []
		prompt = dictateTask.buildTranscriptionPrompt(language, vocabulary, locale)
		chunks = splitWav(audio) or [audio]
		totalSeconds = durationSeconds(audio)
		texts = []
		effective = selection
		for chunk in chunks:
			text, effective = self._transcribeChunk(
				job, chunk, selection, localProvider, language, vocabulary,
				locale, prompt, warnings,
			)
			if text:
				texts.append(text)
		joined = " ".join(texts).strip()
		_LOGGER.info(
			"dictation transcribed: source=%s seconds=%.1f characters=%d chunks=%d",
			getattr(effective, "providerId", "local"),
			totalSeconds,
			len(joined),
			len(chunks),
		)
		return joined, effective

	def _transcribeChunk(
		self, job, audio, selection, localProvider, language, vocabulary,
		locale, prompt, warnings,
	):
		"""One piece of a dictation; see ``_transcribeDictation``."""
		chunkSeconds = durationSeconds(audio)
		lang = "" if language.lower() == "auto" else language

		def localText(usePrompt):
			text = localProvider.transcribe(
				audio, model=selection.model, language=lang, prompt=usePrompt,
			)
			return dictateTask.stripTranscriptionPromptEcho(
				text, language, vocabulary, locale
			)

		def suspectTruncation(provider) -> bool:
			segmentEnd = float(getattr(provider, "lastSegmentEnd", 0) or 0)
			return bool(
				segmentEnd
				and chunkSeconds > 18
				and segmentEnd < chunkSeconds - 6
			)

		def truncationWarning():
			warning = _(
				"A transcrição pode ter cortado no meio. "
				"Confira o texto ditado."
			)
			if warning not in warnings:
				warnings.append(warning)

		def finishLocal(text):
			if suspectTruncation(localProvider):
				_LOGGER.warning(
					"local transcript may be truncated: seconds=%.1f "
					"segmentEnd=%.1f characters=%d; retrying without prompt",
					chunkSeconds,
					float(getattr(localProvider, "lastSegmentEnd", 0) or 0),
					len(text or ""),
				)
				try:
					retried = localText("")
					if len(retried or "") > len(text or ""):
						text = retried
				except ProviderError as retryError:
					if retryError.code == E_CANCELLED or job.cancelled:
						raise
				if suspectTruncation(localProvider):
					truncationWarning()
			self._logUnpunctuatedTranscript(text, "local")
			return text, selection

		if not self._onlineFor("dictate"):
			return finishLocal(localText(prompt))
		model = self._groqModel()
		try:
			apiKey = self.secretStore.get("groq")
		except Exception:
			apiKey = ""
		groqProvider = GroqWhisperProvider(apiKey, model=model, timeout=90)
		try:
			job.addCancelHook(groqProvider.cancel)

			def groqText(usePrompt):
				text = groqProvider.transcribe(
					audio, model=model, language=lang, prompt=usePrompt,
				)
				return dictateTask.stripTranscriptionPromptEcho(
					text, language, vocabulary, locale
				)

			def groqAttempt():
				transcribed = groqText(prompt)
				if not transcribed:
					# Silent/short audio: the model only echoed the
					# style example.  Treat as empty so the local
					# model tries; empty is never retried online.
					raise ProviderError(
						errors.E_CONTENT, "empty transcription from Groq"
					)
				return transcribed

			text = self._runOnlineWithRetries(
				job, groqAttempt, "dictate", "groq"
			)
			if suspectTruncation(groqProvider):
				_LOGGER.warning(
					"online transcript may be truncated: seconds=%.1f "
					"segmentEnd=%.1f characters=%d; retrying without prompt",
					chunkSeconds,
					float(getattr(groqProvider, "lastSegmentEnd", 0) or 0),
					len(text or ""),
				)
				try:
					retried = groqText("")
					if len(retried or "") > len(text or ""):
						text = retried
				except ProviderError as retryError:
					if retryError.code == E_CANCELLED or job.cancelled:
						raise
				if suspectTruncation(groqProvider):
					truncationWarning()
		except ProviderError as onlineError:
			if onlineError.code == E_CANCELLED or job.cancelled:
				raise ProviderError(E_CANCELLED, "cancelled") from None
			_LOGGER.warning(
				"online dictation failed, falling back to local: %s",
				errors.diagnostic(onlineError, "task=dictate provider=groq"),
			)
			warning = self._onlineDictationWarning(onlineError)
			if warning not in warnings:
				warnings.append(warning)
		else:
			_LOGGER.info("dictation transcribed online: provider=groq model=%s", model)
			self._logUnpunctuatedTranscript(text, "groq")
			return text, Selection(
				task="dictate",
				model=model,
				providerId="groq",
				displayName="Groq",
			)
		finally:
			try:
				groqProvider.close()
			except Exception:
				pass
		if job.cancelled:
			raise ProviderError(E_CANCELLED, "cancelled")
		text, localSelection = finishLocal(localText(prompt))
		self._logUnpunctuatedTranscript(text, "local-fallback")
		return text, localSelection

	def _busyTask(self) -> str | None:
		"""What model work is busy right now, or None (see core/busy.py)."""
		return activeTask(
			self.jobs.activeKeys(),
			recording=self.recorder.active,
			stopping=self._stoppingModels,
		)

	def _refuseIfBusy(self) -> bool:
		"""Refuses a new task command while another task works.

		0.4.20: pressing a command during a description (or any model
		task) used to queue a second request on the same local server
		or cancel the running one, which could feel like a freeze.
		Now the new command is refused at once, naming the active
		task; nothing is queued and the active task is untouched.
		Stopping the models, help, settings, palette and read-only
		windows do not go through here and stay available.
		"""
		busy = self._busyTask()
		if busy is None:
			return False
		messages = {
			"describe": _(
				"Já há uma descrição em andamento. "
				"Aguarde ou pare os modelos para cancelar."
			),
			"dictate": _(
				"Já há um ditado sendo processado. "
				"Aguarde ou pare os modelos para cancelar."
			),
			"translate": _(
				"Já há uma tradução em andamento. "
				"Aguarde ou pare os modelos para cancelar."
			),
			"rewrite": _(
				"Já há uma reescrita em andamento. "
				"Aguarde ou pare os modelos para cancelar."
			),
			"ask": _(
				"Já há uma pergunta sendo respondida. "
				"Aguarde ou pare os modelos para cancelar."
			),
			"imageAsk": _(
				"Já há uma pergunta sobre a imagem sendo respondida. "
				"Aguarde ou pare os modelos para cancelar."
			),
			"imageAskDictate": _(
				"A pergunta ditada ainda está sendo transcrita. "
				"Aguarde ou pare os modelos para cancelar."
			),
			"recording": _(
				"Há uma gravação em andamento. "
				"Pare a gravação ou pare os modelos para cancelar."
			),
			"stopping": _("Os modelos estão parando. Aguarde um instante."),
		}
		_LOGGER.info("task command refused: busy=%s", busy)
		message(messages[busy])
		return True

	def _pruneHistory(self) -> None:
		if not self._historyEnabled():
			return
		try:
			self.history.prune(
				retentionDays=addonConfig.EMBEDDED["historyRetentionDays"],
				maxArtifacts=addonConfig.EMBEDDED["historyMaxArtifacts"],
				maxThreads=addonConfig.EMBEDDED["historyMaxThreads"],
			)
		except Exception:
			_LOGGER.warning("could not prune history", exc_info=True)

	# -- settings --------------------------------------------------------

	def _registerSettings(self) -> None:
		from .ui.settings import AccessCriptionSettingsPanel

		self._settingsPanel = AccessCriptionSettingsPanel
		self._settingsPanels = [AccessCriptionSettingsPanel]
		for panel in self._settingsPanels:
			panel.plugin = self
		try:
			categories = gui.settingsDialogs.NVDASettingsDialog.categoryClasses
			for panel in self._settingsPanels:
				if panel not in categories:
					categories.append(panel)
		except Exception:
			_LOGGER.warning("could not register the settings category", exc_info=True)

	def _unregisterSettings(self) -> None:
		panels = getattr(self, "_settingsPanels", None) or (
			[self._settingsPanel] if self._settingsPanel is not None else []
		)
		for panel in panels:
			try:
				gui.settingsDialogs.NVDASettingsDialog.categoryClasses.remove(panel)
			except (ValueError, AttributeError):
				pass
		self._settingsPanels = []
		self._settingsPanel = None

	def openSettings(self) -> None:
		from .ui.settings import AccessCriptionSettingsPanel

		def show():
			try:
				popup = getattr(gui.mainFrame, "popupSettingsDialog", None)
				if popup is not None:
					try:
						popup(gui.settingsDialogs.NVDASettingsDialog, AccessCriptionSettingsPanel)
					except TypeError:
						popup(AccessCriptionSettingsPanel)
				else:
					gui.mainFrame._popupSettingsDialog(AccessCriptionSettingsPanel)
			except Exception:
				_LOGGER.error("could not open settings", exc_info=True)
				message(_("Não foi possível abrir as configurações do AccessCription."))

		wx.CallAfter(show)

	def openRuntimeDialog(self, parent=None) -> None:
		from .ui.runtime_dialog import openRuntimeDialog

		parent = parent or gui.mainFrame
		try:
			openRuntimeDialog(parent, self.localRuntime)
		except Exception:
			_LOGGER.error("could not open the local runtime dialog", exc_info=True)
			message(_("Não foi possível abrir o gerenciador de modelos locais."))

	# -- menu ------------------------------------------------------------

	def _buildMenu(self) -> None:
		try:
			owner = gui.mainFrame.sysTrayIcon
			toolsMenu = owner.toolsMenu
			menu = wx.Menu()
			self._menu = menu
			self._addMenuItem(menu, _("Abrir &paleta") + "\tNVDA+Alt+Espaço", self.openPalette)
			self._addMenuItem(menu, _("&Descrever a janela atual"), lambda: self.describeNow("window"))
			self._addMenuItem(menu, _("&Ditar por voz"), self.dictateNow)
			self._addMenuItem(menu, _("Ditar e &traduzir"), lambda: self.dictateNow(translate=True))
			self._addMenuItem(menu, _("&Traduzir a seleção"), lambda: self.translateNow("selection"))
			self._addMenuItem(
				menu, _("Traduzir a área de &transferência"), lambda: self.translateNow("clipboard")
			)
			self._addMenuItem(
				menu,
				_("Traduzir o último texto &falado"),
				lambda: self.translateNow("lastSpoken"),
			)
			self._addMenuItem(menu, _("&Reescrever a seleção"), self.rewriteNow)
			self._addMenuItem(menu, _("&Perguntar sobre conteúdo…"), self.askNow)
			self._addMenuItem(
				menu,
				_("Perguntar sobre a última &imagem"),
				self.askLastImageNow,
			)
			menu.AppendSeparator()
			self._addMenuItem(menu, _("&Histórico…"), self.openHistory)
			self._addMenuItem(menu, _("&Modelos e runtime local…"), lambda: self.openRuntimeDialog())
			self._addMenuItem(menu, _("&Configurações…"), self.openSettings)
			self._addMenuItem(menu, _("&Novidades desta versão"), self.showWhatsNew)
			self._addMenuItem(menu, _("A&juda"), self.showHelp)
			self._menuItem = toolsMenu.AppendSubMenu(menu, _("AccessCription"))
			self._menuOwner = owner
		except Exception:
			_LOGGER.warning("could not add the Tools menu", exc_info=True)

	def _addMenuItem(self, menu, label: str, callback) -> None:
		item = menu.Append(wx.ID_ANY, label)
		owner = gui.mainFrame.sysTrayIcon

		def handler(event):
			try:
				callback()
			except Exception:
				_LOGGER.error("menu action failed", exc_info=True)

		owner.Bind(wx.EVT_MENU, handler, item)
		self._menuBindings.append((owner, handler, item.GetId()))

	def _removeMenu(self) -> None:
		for owner, handler, itemId in self._menuBindings:
			try:
				owner.Unbind(wx.EVT_MENU, handler=handler, id=itemId)
			except Exception:
				pass
		self._menuBindings = []
		if self._menuItem is not None:
			try:
				gui.mainFrame.sysTrayIcon.toolsMenu.Remove(self._menuItem)
			except Exception:
				pass
			self._menuItem = None
		if self._menu is not None:
			try:
				self._menu.Destroy()
			except Exception:
				pass
			self._menu = None

	# -- palette ---------------------------------------------------------

	def _providerText(self, task: str) -> str:
		if task == "translate" and self._onlineFor("translate"):
			return "Microsoft Translator · online"
		if task == "dictate" and self._onlineFor("dictate"):
			return "Groq · online"
		if task in ("rewrite", "cleanup") and self._onlineFor(task):
			return "Groq · online"
		preview = self.router.preview(task)
		if preview is None:
			return ""
		return f"{preview.name} · {preview.model}"

	def _paletteActions(self) -> list[PaletteAction]:
		smart = describe.smartScope()
		scopeLabels = {
			"focus": _("Descrever o elemento em foco"),
			"window": _("Descrever a janela atual"),
			"screen": _("Descrever a tela inteira"),
			"clipboard": _("Descrever a área de transferência"),
			"navigator": _("Descrever o objeto do navegador"),
		}
		describeProvider = self._providerText("describe")
		actions = [
			PaletteAction(
				"describe:" + smart,
				scopeLabels.get(smart, _("Descrever")),
				_("Ação inteligente para este contexto."),
				describeProvider,
				"NVDA+Alt+Espaço",
			)
		]
		for scope in ("focus", "window", "screen", "clipboard", "navigator"):
			if scope == smart:
				continue
			actions.append(
				PaletteAction(
					"describe:" + scope,
					scopeLabels[scope],
					_("Captura e descreve com o provedor configurado."),
					describeProvider,
				)
			)
		actions.extend(
			[
				PaletteAction(
					"dictate",
					_("Ditar por voz"),
					_("Transcrever a fala e inserir o texto."),
					self._providerText("dictate"),
				),
				PaletteAction(
					"dictate-translate",
					_("Ditar e traduzir"),
					_("Ditar em um idioma e inserir já traduzido."),
					self._providerText("dictate"),
				),
				PaletteAction(
					"translate-selection",
					_("Traduzir a seleção"),
					_("Traduzir o texto selecionado."),
					self._providerText("translate"),
				),
				PaletteAction(
					"translate-clipboard",
					_("Traduzir a área de transferência"),
					_("Traduzir o texto copiado."),
					self._providerText("translate"),
				),
				PaletteAction(
					"translate-last-spoken",
					_("Traduzir o último texto falado"),
					_("Traduzir o último texto falado pelo NVDA."),
					self._providerText("translate"),
				),
				PaletteAction(
					"rewrite",
					_("Reescrever texto"),
					_("Reescrever a seleção ou a área de transferência."),
					self._providerText("rewrite"),
				),
				PaletteAction(
					"ask",
					_("Perguntar sobre conteúdo"),
					_("Conversar sobre a seleção, a área de transferência ou a tela."),
					self._providerText("ask"),
				),
				PaletteAction(
					"ask-last-image",
					_("Perguntar sobre a última imagem"),
					_("Fazer perguntas sobre a última imagem descrita, sem descrever de novo."),
					self._providerText("describe"),
				),
				PaletteAction(
					"history",
					_("Histórico…"),
					_("Ver textos e conversas salvos neste computador."),
				),
				PaletteAction(
					"settings",
					_("Configurações do AccessCription…"),
					_("Abre a categoria do addon nas configurações do NVDA."),
				),
				PaletteAction(
					"runtime",
					_("Modelos e runtime local…"),
					_("Baixar, atualizar e remover os modelos que rodam neste computador."),
				),
				PaletteAction(
					"stop-models",
					_("Parar os modelos e liberar memória"),
					_(
						"Para os modelos locais e libera a memória, cancelando "
						"qualquer tarefa ou gravação em andamento; eles acordam sozinhos no próximo uso."
					),
				),
				PaletteAction(
					"whats-new",
					_("Novidades desta versão"),
					_("Ler o que mudou nas versões recentes do AccessCription."),
				),
				PaletteAction("help", _("Ajuda do AccessCription"), _("Atalhos, privacidade e dicas.")),
			]
		)
		return actions

	def openPalette(self) -> None:
		"""Opens the palette without blocking the NVDA script.

		Calling ``ShowModal`` directly inside a script freezes NVDA's core
		(watchdog "freeze"), so the dialog is shown after the script returns, with
		NVDA's own pre/post popup handling.
		"""

		def show():
			dialog = None
			try:
				actions = self._paletteActions()
				dialog = PaletteDialog(gui.mainFrame, actions, self._helpText())
				gui.mainFrame.prePopup()
				try:
					# Navigating the palette must not overwrite the last
					# spoken text the user may want to translate.
					with suppressCapture():
						result = dialog.ShowModal()
						chosen = dialog.chosen
				finally:
					gui.mainFrame.postPopup()
			except Exception:
				_LOGGER.exception("Failed to open the palette")
				message(_("Não foi possível abrir a paleta. Veja o log do NVDA."))
				return
			finally:
				if dialog is not None:
					dialog.Destroy()
			if result == wx.ID_OK and chosen is not None:
				wx.CallAfter(self._runAction, chosen.id)

		wx.CallAfter(show)

	def _runAction(self, actionId: str) -> None:
		if actionId.startswith("describe:"):
			self.describeNow(actionId.split(":", 1)[1])
			return
		if actionId == "dictate":
			self.dictateNow()
			return
		if actionId == "dictate-translate":
			self.dictateNow(translate=True)
			return
		if actionId == "translate-selection":
			self.translateNow("selection")
			return
		if actionId == "translate-clipboard":
			self.translateNow("clipboard")
			return
		if actionId == "translate-last-spoken":
			self.translateNow("lastSpoken")
			return
		if actionId == "rewrite":
			self.rewriteNow()
			return
		if actionId == "ask":
			self.askNow()
			return
		if actionId == "ask-last-image":
			self.askLastImageNow()
			return
		if actionId == "history":
			self.openHistory()
			return
		if actionId == "settings":
			self.openSettings()
			return
		if actionId == "runtime":
			self.openRuntimeDialog()
			return
		if actionId == "stop-models":
			self.stopModelsAndFreeMemory()
			return
		if actionId == "whats-new":
			self.showWhatsNew()
			return
		if actionId == "help":
			self.showHelp()
			return

	def _helpText(self) -> str:
		return _(
			"AccessCription usa IA que roda neste computador para descrever telas, ditar, traduzir, reescrever e responder perguntas. Com os modelos online ligados nas configurações, as funções que você escolher podem rodar na internet.\n\n"
			"Atalho fixo: NVDA+Alt+Espaço abre a paleta. Outros comandos podem receber atalhos em "
			"NVDA, Preferências, Gestos de entrada, categoria AccessCription — o addon nunca cria conflitos sozinho.\n\n"
			"Ditar: o mesmo comando inicia e encerra a gravação. O texto abre para revisão por padrão; "
			"você pode escolher inserir direto ou apenas copiar nas configurações.\n\n"
			"Ditar e traduzir: dite em um idioma e o texto entra já traduzido para o idioma de destino das configurações.\n\n"
			"Traduzir: traduz a seleção, a área de transferência ou o último texto falado entre os idiomas escolhidos nas configurações.\n\n"
			"Reescrever: substitui direto o texto selecionado pelo texto reescrito. Se não der para substituir, o resultado vai para a área de transferência.\n\n"
			"Perguntar: conversa com contexto de seleção, área de transferência ou tela, com histórico cifrado.\n\n"
			"Enquanto uma tarefa trabalha, um bipe curto a cada 2 segundos mostra que ela não travou; dá para desligar em Configurações, grupo Resultados, \"Bipar enquanto trabalha\". Tarefas rápidas não bipam e a gravação do ditado nunca bipa.\n\n"
			"Parar os modelos e liberar memória: fecha os modelos locais e libera a memória, cancelando qualquer tarefa ou gravação em andamento, pela paleta ou por um atalho atribuído no gestor de gestos. No próximo uso eles acordam sozinhos.\n\n"
			"Privacidade: com os modelos online desligados, nada sai deste computador; só o download dos modelos usa a internet. O histórico fica cifrado com a sua conta do Windows."
		) + "\n\n" + _(
			"Perguntar sobre a última imagem: depois de descrever uma imagem, faça perguntas sobre ela (por exemplo, a cor de uma roupa) sem descrever tudo de novo. A imagem e a descrição ficam só na memória; parar os modelos não apaga, fechar o NVDA apaga."
		) + "\n\n" + _(
			"Uma tarefa por vez: enquanto uma descrição, tradução, reescrita, pergunta ou ditado trabalha, outros comandos de tarefa avisam o que já está em andamento e não enfileiram nem travam. Parar os modelos cancela a tarefa ativa; ajuda, configurações, paleta e histórico continuam disponíveis."
		) + "\n\n" + _(
			"Traduzir o último texto falado: traduz a última coisa que o NVDA falou, entre os idiomas de tradução das configurações. Só o último texto fica guardado, na memória, e a fala do próprio AccessCription não entra nessa captura."
		) + "\n\n" + _(
			"Modelos online: desligados por padrão. Ligando em Configurações, grupo Modelos online, cada função pode rodar local ou online: ditado, limpeza do ditado e reescrita pelo Groq, tradução pelo Microsoft Translator sem chave, descrição e perguntas pela Gemini. Só o conteúdo da função escolhida sai do computador, e só quando você usa o comando; sem internet ou com erro, volta sozinho para o modelo local e avisa. As chaves ficam criptografadas neste computador."
		) + "\n\n" + _(
			"Novidades: a cada atualização, uma janela mostra o que mudou, com o histórico das versões recentes. Dá para reler quando quiser pela paleta, pelo menu Ferramentas ou nas configurações, e desligar nas configurações, grupo Sistema, \"Mostrar novidades ao atualizar\", ou na própria janela."
		)

	def showHelp(self) -> None:
		"""Shows help after the script returns (1.6.1 freeze fix).

		wx.MessageBox directly inside a script froze NVDA, the same
		class of bug as the 1.0.9 rewrite dialog: defer with
		wx.CallAfter plus pre/postPopup, log each step, and speak
		any error instead of hanging.
		"""
		if getattr(self, "_helpOpen", False):
			message(_("A ajuda já está aberta."))
			return
		self._helpOpen = True
		_LOGGER.info("help command: started")

		def show() -> None:
			try:
				_LOGGER.info("help dialog: opening")
				gui.mainFrame.prePopup()
				try:
					with suppressCapture():
						dialog = HelpDialog(gui.mainFrame, self._helpText())
						try:
							dialog.ShowModal()
						finally:
							dialog.destroy()
				finally:
					gui.mainFrame.postPopup()
				_LOGGER.info("help dialog: closed")
			except Exception:
				_LOGGER.exception("could not open help")
				message(_("Não foi possível abrir a ajuda. Veja o log do NVDA."))
			finally:
				self._helpOpen = False

		wx.CallAfter(show)

	# -- what's new ------------------------------------------------------

	def _addonVersion(self) -> str:
		try:
			version = addonHandler.getCodeAddon().manifest["version"]
			if version:
				return str(version)
		except Exception:
			pass
		return whatsNew.CURRENT_VERSION

	def _maybeShowWhatsNew(self) -> None:
		"""Shows the news once per update; records the version either way."""
		self._whatsNewTimer = None
		try:
			version = self._addonVersion()
			seen = _configStr(("lastSeenVersion",), "")
			enabled = _configBool(("showWhatsNew",), True)
			show = whatsNew.shouldShowNews(seen, version, enabled)
			# Record before showing: closing the window at once, or the
			# window failing to open, must not make it pop up next start.
			# The full history stays available on demand.
			addonConfig.setValue(("lastSeenVersion",), version)
			_LOGGER.info(
				"what's new check: version=%s seen=%s enabled=%s show=%s",
				version,
				seen or "none",
				enabled,
				show,
			)
			if show:
				self._openWhatsNew(whatsNew.newsFor(seen, version))
		except Exception:
			_LOGGER.warning("what's-new check failed", exc_info=True)

	def showWhatsNew(self) -> None:
		"""Re-reads the full recent history, on demand, any time."""
		self._openWhatsNew(list(whatsNew.CHANGELOG))

	def _openWhatsNew(self, entries) -> None:
		def show():
			try:
				if self._whatsNewDialog is not None:
					try:
						self._whatsNewDialog.destroy()
					except Exception:
						pass
					self._whatsNewDialog = None
				dialog = WhatsNewDialog(
					gui.mainFrame,
					whatsNew.newsItems(entries),
					onClose=self._whatsNewClosed,
				)
				self._whatsNewDialog = dialog
				dialog.present()
			except Exception:
				_LOGGER.error("could not open the what's-new window", exc_info=True)
				message(_("Não foi possível abrir as novidades. Veja o log do NVDA."))

		wx.CallAfter(show)

	def _whatsNewClosed(self, dontShowAgain: bool) -> None:
		self._whatsNewDialog = None
		if dontShowAgain:
			try:
				addonConfig.setValue(("showWhatsNew",), False)
				_LOGGER.info("what's new turned off from the window")
			except Exception:
				_LOGGER.warning("could not save the what's-new opt-out", exc_info=True)

	# -- describe --------------------------------------------------------

	def describeNow(self, scope: str | None = None) -> None:
		if self._refuseIfBusy():
			return
		scope = (scope or addonConfig.EMBEDDED["describeScope"]).strip()
		online = self._onlineFor("describe")
		_LOGGER.info("describe started: requested scope=%s online=%s", scope, online)
		try:
			selection = self.router.resolve("describe", online=online)
		except ProviderError as error:
			self._reportSetupError(error)
			return
		except Exception as error:
			_LOGGER.error("could not resolve the describe provider", exc_info=True)
			self._reportSetupError(ProviderError(errors.E_INTERNAL, str(error)))
			return

		message(_("Preparando a descrição…"))
		try:
			snapshot = describe.captureSnapshot(
				scope=scope,
				includeTree=addonConfig.EMBEDDED["describeIncludeTree"],
				maxSide=addonConfig.EMBEDDED["describeMaxImageSide"],
				screenMaxSide=addonConfig.EMBEDDED["describeScreenMaxImageSide"],
			)
		except ScreenCurtainError as error:
			_LOGGER.warning(
				"describe failed at capture: scope=%s screen curtain kind=%s %s",
				scope, error.kind, error.detail,
			)
			message(self._screenCurtainMessage(error))
			return
		except ProviderError as error:
			_LOGGER.warning("describe failed at capture: scope=%s %s", scope, error)
			self._reportSetupError(error)
			return
		except Exception as error:
			_LOGGER.error("snapshot failed", exc_info=True)
			self._reportSetupError(ProviderError(errors.E_IMAGE, str(error)))
			return

		_LOGGER.info(
			"describe scope resolved: requested=%s resolved=%s image=%s clipboardText=%s clipboardKind=%s",
			scope,
			snapshot.scope,
			bool(snapshot.image),
			bool(snapshot.clipboardText),
			snapshot.clipboardKind or "-",
		)
		if snapshot.scope == "clipboard" and not snapshot.image and not snapshot.clipboardText:
			if snapshot.clipboardKind == "non-image-file":
				_LOGGER.warning("describe aborted: clipboard file is not an image")
				message(
					_(
						"A área de transferência tem um arquivo que não é imagem. "
						"Copie uma foto ou imagem primeiro."
					)
				)
			else:
				_LOGGER.warning("describe aborted: clipboard has no image or text")
				message(
					_(
						"A área de transferência não tem imagem nem texto para "
						"descrever. Copie uma imagem primeiro."
					)
				)
			return
		if snapshot.scope == "clipboard" and snapshot.clipboardText and not snapshot.image:
			message(_("Área de transferência com texto; descrevendo o texto copiado…"))
		if scope == "auto" and snapshot.scope == "window":
			message(_("Sem imagem copiada; descrevendo a janela atual…"))
		promptLocale = prompts.resolvePromptLocale(
			None if _configStr(("language",), "auto") == "auto" else _configStr(("language",), "auto")
		)
		outputLanguage = prompts.resolveOutputLanguage(
			_configStr(("prompts", "outputLanguage"), "auto")
		)
		request = prompts.buildDescribeRequest(
			snapshot.contextText(promptLocale),
			image=snapshot.image,
			mime=snapshot.mime,
			detail=addonConfig.EMBEDDED["describeDetail"],
			scope=snapshot.scope,
			language=outputLanguage,
			locale=promptLocale,
			addonDir=ADDON_DIR,
			dataDir=self.dataDir,
			personalInstructions=_configStr(("prompts", "personalInstructions"), ""),
			promptProfile=addonConfig.EMBEDDED["promptProfile"],
		)
		if _configBool(("prompts", "showFinalPrompt"), False):
			_LOGGER.debug("describe prompt nonce=%s", request.nonce)
		self._startDescribe(selection, snapshot, request, set(), online=online)

	def _startDescribe(
		self, selection, snapshot, request, attempted: set[str], online: bool = False
	) -> None:
		# Online (Gemini) first when chosen, local vision model as the
		# automatic fallback with a spoken warning (1.2.0); the local
		# provider is only created when needed, so an online success
		# never starts the local server.  One job either way, so the
		# progress beep, one-task-at-a-time and stop-models cancel
		# apply online exactly as locally.
		self._lastScope = snapshot.scope
		timeout = addonConfig.EMBEDDED["requestTimeout"]
		maxTokens = addonConfig.EMBEDDED["maxTokens"]
		token = object()
		self._describeToken = token
		holder: dict = {"provider": None}
		try:
			tones.beep(440, 30)
		except Exception:
			pass

		options = self._resultOptions()
		showPanel = options["show"]
		speakEnabled = options["speak"]
		streamSpeech = _configBool(("streamSpeech",), True)
		panel = self._ensurePanel()
		targetFocus = None
		try:
			targetFocus = api.getFocusObject()
		except Exception:
			pass
		status = (
			f"Gemini · {self._geminiModel()}" if online else self._statusFor(selection)
		)
		if panel is not None:
			if not showPanel and panel.IsShown():
				panel.Hide()
			panel.prepare(
				title=_("AccessCription — Descrição"),
				status=status,
				targetFocus=targetFocus,
				busy=True,
			)
			if showPanel:
				panel.present()
		speech = SpeechStreamer(enabled=speakEnabled and streamSpeech)

		def onDelta(chunk: str) -> None:
			# Ignore late chunks from a job that was replaced by a newer one.
			if getattr(self, "_describeToken", None) is not token:
				return
			try:
				speech.feed(chunk)
			except Exception:
				pass
			if panel is not None:
				wx.CallAfter(panel.streamText, chunk)

		def run(job, provider) -> str:
			holder["provider"] = provider
			self._activeProvider = provider
			job.addCancelHook(provider.cancel)
			try:
				return provider.chat(
					request.messages, systemPrompt=request.system, onDelta=onDelta
				)
			finally:
				try:
					provider.close()
				except Exception:
					pass
				if holder["provider"] is provider:
					holder["provider"] = None

		def work(job):
			warning = ""
			if online:
				try:
					text, model, warning = self._runGeminiOnline(
						job, run, timeout, maxTokens, "describe"
					)
					_LOGGER.info("describe online scope=%s", snapshot.scope)
					return text, f"Gemini · {model}", warning
				except ProviderError as error:
					if error.code == E_CANCELLED or job.cancelled:
						raise ProviderError(E_CANCELLED, "cancelled") from None
					_LOGGER.warning(
						"online describe failed, falling back: %s",
						errors.diagnostic(error, "task=describe provider=gemini"),
					)
					warning = self._onlineGeminiWarning(
						error,
						_("A descrição online falhou; usando o modelo local."),
					)
			provider = self.router.makeProvider(
				selection, timeout=timeout, maxTokens=maxTokens, kind="text"
			)
			text = run(job, provider)
			return text, self._statusFor(selection), warning

		def finish() -> bool:
			current = getattr(self, "_describeToken", None) is token
			if current:
				self._activeProvider = None
			return current

		def onSuccess(result) -> None:
			if not finish():
				return
			text, statusText, warning = result
			_LOGGER.info(
				"describe finished: scope=%s characters=%s", snapshot.scope, len(text or "")
			)
			if snapshot.image:
				# Keep for follow-up questions, memory only; a new
				# described image replaces this one.
				self._lastImage.remember(
					snapshot.image,
					mime=snapshot.mime,
					scope=snapshot.scope,
					description=text,
					contextText=snapshot.contextText(self._promptLocale()),
				)
			self._copyResultIfAsked(text, options)
			# Panel first: presenting it moves focus, and that focus
			# speech must not land on top of the spoken result.
			if panel is not None:
				panel.finish(text, statusText, present=showPanel)
			if warning and (speakEnabled or showPanel):
				message(warning)
			self._speakResult("describe", text, options, streamSpeech, speech)
			if not speakEnabled and not showPanel:
				ready = _("Descrição pronta e copiada.")
				message(f"{warning} {ready}" if warning else ready)

		def onError(error) -> None:
			if not finish():
				return
			_LOGGER.warning("describe failed: scope=%s %s", snapshot.scope, error)
			self._onDescribeError(error, selection, snapshot, request, attempted)

		def onCancelled() -> None:
			if not finish():
				return
			try:
				speech.stop()
			except Exception:
				pass
			if panel is not None:
				panel.setBusy(False)
				panel.setStatus(_("Descrição cancelada."))
			message(_("Descrição cancelada."))

		self._startJob(
			"describe",
			"describe",
			work,
			onSuccess=onSuccess,
			onError=onError,
			onCancelled=onCancelled,
			timeout=timeout,
		)

	def _onDescribeError(self, error, selection, snapshot, request, attempted: set[str]) -> None:
		if not isinstance(error, ProviderError):
			error = ProviderError(errors.E_INTERNAL, str(error))
		if error.code == E_CANCELLED:
			return
		self._showDescribeError(error, selection)

	def _statusFor(self, selection) -> str:
		return f"{selection.displayName} · {selection.model}"

	def _resultOptions(self) -> dict:
		return resultDelivery(
			_configBool(("speakResults",), True),
			_configBool(("showResultPanel",), True),
			_configBool(("copyResultToClipboard",), False),
		)

	def _copyResultIfAsked(self, text: str, options: dict) -> None:
		if options.get("copy") and (text or "").strip():
			try:
				copyText(text)
			except Exception:
				_LOGGER.warning("could not copy the result", exc_info=True)

	def _speakResult(self, task, text, options, streamSpeech=False, streamer=None):
		"""Speaks a finished result exactly once and logs the delivery.

		Streaming on: sentences were spoken during generation; flush the
		remainder. Streaming off but speaking on: speak the complete text
		now (a saved streamSpeech=False must never mean silence).
		"""
		plan = speechPlan(options.get("speak"), streamSpeech)
		spoken = 0
		try:
			if plan == "stream" and streamer is not None:
				streamer.flush()
				spoken = streamer.spokenCharacters
			elif plan == "full":
				spoken = speak(text) or 0
			elif streamer is not None:
				streamer.flush()
		except Exception:
			_LOGGER.warning("could not speak the %s result", task, exc_info=True)
		_LOGGER.info(
			"result delivery: task=%s speak=%s stream=%s show=%s copy=%s "
			"spokenCharacters=%s",
			task,
			bool(options.get("speak")),
			bool(streamSpeech),
			bool(options.get("show")),
			bool(options.get("copy")),
			spoken,
		)
		return spoken

	def _showDescribeError(self, error: ProviderError, selection) -> None:
		text = errors.userMessage(error, selection.displayName)
		diagnosticText = errors.diagnostic(
			error,
			context=f"task=describe provider={selection.providerId} model={selection.model}",
		)
		_LOGGER.warning("describe failed: %s", diagnosticText)
		options = self._resultOptions()
		panel = self._ensurePanel()
		if panel is not None:
			panel.showError(
				text,
				diagnosticText,
				status=_("Erro em {name}").format(name=selection.displayName),
				present=options["show"],
			)
		if options["speak"]:
			speak(text)
		elif not options["show"]:
			message(text)
		if error.code in {E_CONFIG, E_LOCAL}:
			wx.CallAfter(self._offerRuntimeSetup, text)

	def _offerRuntimeSetup(self, message: str) -> None:
		if (
			wx.MessageBox(
				message + "\n\n" + _("Deseja abrir Modelos e runtime local agora?"),
				_("Configurar runtime local"),
				wx.YES_NO | wx.ICON_QUESTION,
				gui.mainFrame,
			)
			!= wx.YES
		):
			return
		self.openRuntimeDialog()

	def _reportSetupError(self, error, task: str = "describe") -> None:
		message = errors.userMessage(error)
		_LOGGER.warning("%s setup failed: %s", task, errors.diagnostic(error, f"task={task}"))
		# Only the warning dialog: announcing the same text first meant
		# the dialog's focus speech cut the announcement off.
		self._showWarning(message, error.code)

	def _showWarning(self, message: str, code: str) -> None:
		"""Shows the warning after the current script returns.

		A modal box opened inside a script freezes NVDA (the watchdog reports a
		freeze) until it is closed, so it is always deferred.
		"""

		def show():
			try:
				gui.mainFrame.prePopup()
				try:
					wx.MessageBox(message, _("AccessCription"), wx.OK | wx.ICON_WARNING, gui.mainFrame)
					if code in {E_CONFIG, E_LOCAL}:
						self._offerRuntimeSetup(message)
				finally:
					gui.mainFrame.postPopup()
			except Exception:
				_LOGGER.exception("could not show the warning")

		wx.CallAfter(show)

	def _reportTaskError(self, task: str, error, selection=None) -> None:
		if not isinstance(error, ProviderError):
			error = ProviderError(errors.E_INTERNAL, str(error))
		name = getattr(selection, "displayName", "")
		message = errors.userMessage(error, name)
		_LOGGER.warning("%s failed: %s", task, errors.diagnostic(error, f"task={task}"))
		# One announcement only: message() already speaks, so speaking
		# the same text again restarted/cut it, and the warning dialog
		# that follows reads the text itself when it takes focus.
		self._showWarning(message, error.code)

	# -- dictate ---------------------------------------------------------

	def dictateNow(self, translate: bool = False) -> None:
		"""One command starts the recording, a second one stops it.

		With translate=True the transcript is delivered already translated
		to the configured target language (source detected automatically).
		"""
		if self.recorder.active and self._recordingOwner == "dictate":
			self._stopDictation()
			return
		if self._refuseIfBusy():
			return
		selection, error = self._resolveTask("dictate", online=self._onlineFor("dictate"))
		if selection is None:
			self._reportSetupError(error, "dictate")
			return
		try:
			self._dictateTarget = api.getFocusObject()
		except Exception:
			self._dictateTarget = None
		try:
			self.recorder.start()
		except ProviderError as error:
			self._reportSetupError(error, "dictate")
			return
		except Exception as error:
			self._reportSetupError(ProviderError(errors.E_AUDIO, str(error)), "dictate")
			return
		self._recordingOwner = "dictate"
		try:
			tones.beep(660, 90)
		except Exception:
			pass
		self._dictateStarted = time.monotonic()
		self._dictateTranslate = bool(translate)
		if translate:
			message(_("Gravando para traduzir. Use o mesmo comando para parar."))
		else:
			message(_("Gravando. Use o mesmo comando para parar."))

	def _stopDictation(self) -> None:
		self._recordingOwner = None
		duration = self.recorder.elapsed
		try:
			audio = self.recorder.stop()
		except ProviderError as error:
			self._reportSetupError(error, "dictate")
			return
		except Exception as error:
			self._reportSetupError(ProviderError(errors.E_AUDIO, str(error)), "dictate")
			return
		try:
			tones.beep(440, 90)
		except Exception:
			pass
		if not audio:
			message(_("Nenhum áudio detectado."))
			return
		if self._noAudioDetected(self.recorder.lastStats):
			return
		selection, error = self._resolveTask("dictate", online=self._onlineFor("dictate"))
		if selection is None:
			self._reportSetupError(error, "dictate")
			return
		translateDictation = self._dictateTranslate
		message(_("Transcrevendo e traduzindo…") if translateDictation else _("Transcrevendo…"))
		locale = self._promptLocale()
		outputLanguage = self._outputLanguage()
		promptProfile = addonConfig.EMBEDDED["promptProfile"]
		spoken = _configBool(("audio", "punctuationCommands"), True) and _configBool(
			("tasks", "dictate", "punctuation"), True
		)
		language = _configStr(("tasks", "dictate", "language"), "pt").strip()
		vocabulary = dictateTask.buildVocabularyPrompt(
			addonConfig.effectiveVocabulary(_configStr(("audio", "vocabulary_pt"), "")).replace(";", ",").split(",")
		)
		cleanupLevel = dictateTask.resolveCleanup(
			_configStr(("tasks", "dictate", "cleanup"), "off")
		)
		timeout = addonConfig.EMBEDDED["requestTimeout"]
		maxTokens = addonConfig.EMBEDDED["maxTokens"]
		try:
			provider = self.router.makeProvider(selection, timeout=timeout, maxTokens=maxTokens, kind="stt")
		except ProviderError as error:
			self._reportSetupError(error, "dictate")
			return
		self._dictateProvider = provider

		def work(job):
			# Warnings are collected and spoken after delivery, so
			# the paste keystroke never cuts them off (1.0.8).
			warnings: list[str] = []
			job.addCancelHook(provider.cancel)
			text, effectiveSelection = self._transcribeDictation(
				job, audio, selection, provider, language, vocabulary, locale,
				warnings=warnings,
			)
			_LOGGER.debug(
				"raw transcript (%d characters, model %s): %r",
				len(text or ""),
				effectiveSelection.model,
				text,
			)
			processed = dictateTask.cleanTranscript(text, locale, spoken)
			processed = self._cleanupDictation(
				job,
				processed,
				selection,
				cleanupLevel,
				locale,
				outputLanguage,
				promptProfile,
				timeout,
				maxTokens,
				warnings=warnings,
			)
			if translateDictation:
				target = translateTask.resolveLanguage(
					_configStr(("tasks", "dictate", "translateTarget"), "en"), default="en"
				)
				request = translateTask.buildTranslateRequest(
					processed,
					sourceLanguage="auto",
					targetLanguage=target,
					dictated=True,
					locale=locale,
					addonDir=ADDON_DIR,
					dataDir=self.dataDir,
					promptProfile=promptProfile,
				)
				if request is None:
					return processed, effectiveSelection, warnings
				translated = ""
				if self._onlineFor("translate"):
					onlineProvider = MicrosoftTranslateProvider(timeout=20)
					try:
						job.addCancelHook(onlineProvider.cancel)
						translated = self._runOnlineWithRetries(
							job,
							lambda: onlineProvider.translate(
								processed, source="auto", target=target
							),
							"dictate-translate",
							"microsoft",
						)
					except ProviderError as onlineError:
						if onlineError.code == E_CANCELLED:
							raise
						_LOGGER.warning(
							"online dictation translation failed, falling back to local: %s",
							errors.diagnostic(onlineError, "task=dictate-translate"),
						)
						warnings.append(
							_("A tradução online falhou; usando o modelo local.")
						)
					finally:
						try:
							onlineProvider.close()
						except Exception:
							pass
				if not translated:
					chatModel = _configStr(("local", "textModel"), "")
					translateProvider = self.router.makeProvider(
						selection, timeout=timeout, maxTokens=maxTokens, model=chatModel, kind="text"
					)
					try:
						job.addCancelHook(translateProvider.cancel)
						translated = translateProvider.chat(
							request.messages, systemPrompt=request.system
						)
					finally:
						try:
							translateProvider.close()
						except Exception:
							pass
				translated = rewriteTask.postProcess(translated) or (translated or "").strip()
				if not translated:
					raise ProviderError(errors.E_CONTENT, "empty translation")
				_LOGGER.debug(
					"dictation translation (auto -> %s): original=%r translated=%r",
					target,
					processed,
					translated,
				)
				return translated, effectiveSelection, warnings
			return processed, effectiveSelection, warnings

		def onSuccess(result) -> None:
			text, effectiveSelection, warnings = result
			current = self._dictateProvider is provider
			if current:
				self._dictateProvider = None
			try:
				provider.close()
			except Exception:
				pass
			if not current:
				return
			self._deliverDictation(text, effectiveSelection, duration, warnings=warnings)

		def onError(error) -> None:
			current = self._dictateProvider is provider
			if current:
				self._dictateProvider = None
			try:
				provider.close()
			except Exception:
				pass
			if not current:
				return
			self._reportTaskError("dictate", error, selection)

		def onCancelled() -> None:
			if self._dictateProvider is provider:
				self._dictateProvider = None
			try:
				provider.close()
			except Exception:
				pass
			message(_("Transcrição cancelada."))

		self._startJob(
			"dictate",
			"dictate",
			work,
			onSuccess=onSuccess,
			onError=onError,
			onCancelled=onCancelled,
			timeout=timeout,
		)

	def _cleanupDictation(
		self,
		job,
		processed,
		selection,
		cleanupLevel,
		locale,
		outputLanguage,
		promptProfile,
		timeout,
		maxTokens,
		warnings=None,
	):
		"""Dictation cleanup: Groq online, local, or none.

		Correction only since 1.0.9 (style moved to rewrite modes):
		off, punctuation only, or full.  Online when the master
		switch is on and cleanup chose online.  Any online failure
		(key, quota, network) falls back to the local cleanup with a
		clear spoken warning; the dictation is never lost.
		Cancellation never falls back.  Warnings go to ``warnings``
		and are spoken after the text is delivered, never before the
		paste (1.0.8).
		"""
		if warnings is None:
			warnings = []
		online = self._onlineFor("cleanup")
		request = dictateTask.buildCleanupRequest(
			processed,
			cleanupLevel,
			language=outputLanguage,
			locale=locale,
			addonDir=ADDON_DIR,
			dataDir=self.dataDir,
			promptProfile=promptProfile,
			online=online,
		)
		if request is None:
			return processed
		if online:
			model = self._groqTextModel()
			try:
				apiKey = self.secretStore.get("groq")
			except Exception:
				apiKey = ""
			# Output room grows with the dictation, so a long cleanup
			# is never cut off by a small default limit.
			cleanupTokens = max(
				int(maxTokens or 0), min(8192, len(processed) // 2 + 512)
			)
			# Temporary failures (overload, timeout, network) are
			# repeated before the local cleanup (1.5.0); only an
			# unavailable model tries the reserve model inside
			# each attempt.
			def cleanupAttempt():
				modelsToTry = [model]
				if model != onlineCore.FALLBACK_GROQ_TEXT_MODEL:
					modelsToTry.append(onlineCore.FALLBACK_GROQ_TEXT_MODEL)
				onlineError = None
				for attemptModel in modelsToTry:
					groqProvider = GroqChatProvider(
						apiKey, model=attemptModel, timeout=60
					)
					try:
						job.addCancelHook(groqProvider.cancel)
						fixed = groqProvider.chat(
							request.messages,
							systemPrompt=request.system,
							maxTokens=cleanupTokens,
						)
						if fixed and fixed.strip():
							cleaned = rewriteTask.postProcess(fixed) or processed
							_LOGGER.info(
								"dictation cleanup online: provider=groq model=%s",
								attemptModel,
							)
							_LOGGER.debug(
								"text after cleanup (online): %r", cleaned
							)
							if attemptModel != model:
								warnings.append(
									_(
										"O modelo de limpeza não está disponível "
										"na sua conta do Groq; a limpeza foi feita "
										"com outro modelo do Groq."
									)
								)
							return cleaned
						raise ProviderError(
							errors.E_CONTENT, "empty cleanup from Groq"
						)
					except ProviderError as error:
						if error.code == E_CANCELLED or job.cancelled:
							raise ProviderError(E_CANCELLED, "cancelled") from None
						onlineError = error
						_LOGGER.warning(
							"online dictation cleanup failed (model=%s): %s",
							attemptModel,
							errors.diagnostic(error, "task=cleanup provider=groq"),
						)
						# Only an unavailable model is worth a second try,
						# with the widely available fallback model.
						if onlineCore.dictationFallbackReason(error) != "model":
							break
					finally:
						try:
							groqProvider.close()
						except Exception:
							pass
				raise onlineError

			try:
				return self._runOnlineWithRetries(
					job, cleanupAttempt, "cleanup", "groq"
				)
			except ProviderError as onlineError:
				if onlineError.code == E_CANCELLED or job.cancelled:
					raise ProviderError(E_CANCELLED, "cancelled") from None
				warnings.append(self._onlineCleanupWarning(onlineError))
			if job.cancelled:
				raise ProviderError(E_CANCELLED, "cancelled")
			if cleanupLevel == "off":
				return processed
			request = dictateTask.buildCleanupRequest(
				processed,
				cleanupLevel,
				language=outputLanguage,
				locale=locale,
				addonDir=ADDON_DIR,
				dataDir=self.dataDir,
				promptProfile=promptProfile,
			)
			if request is None:
				return processed
		chatModel = _configStr(("local", "textModel"), "")
		cleanupProvider = None
		try:
			cleanupProvider = self.router.makeProvider(
				selection,
				timeout=timeout,
				maxTokens=max(
					int(maxTokens or 0), min(4096, len(processed) // 2 + 512)
				),
				model=chatModel,
				kind="text",
			)
			job.addCancelHook(cleanupProvider.cancel)
			fixed = cleanupProvider.chat(
				request.messages,
				systemPrompt=request.system,
			)
			if fixed and fixed.strip():
				processed = rewriteTask.postProcess(fixed) or processed
				_LOGGER.debug("text after cleanup (%s): %r", cleanupLevel, processed)
		except ProviderError as cleanupError:
			if cleanupError.code == E_CANCELLED:
				raise
			_LOGGER.warning(
				"dictation cleanup failed: %s",
				errors.diagnostic(cleanupError, "task=cleanup"),
			)
		except Exception:
			_LOGGER.warning("dictation cleanup failed", exc_info=True)
		finally:
			if cleanupProvider is not None:
				try:
					cleanupProvider.close()
				except Exception:
					pass
		return processed

	def _deliverDictation(
		self, text: str, selection, duration: float, warnings=None
	) -> None:
		# Fallback/truncation warnings collected during the work are
		# spoken only here, after the paste has landed (or with the
		# copy/review announcement), never during processing: spoken
		# earlier, the synthetic Ctrl+V cut them off (1.0.8).
		warningText = " ".join(warnings or []).strip()
		text = (text or "").strip()
		if not text:
			# Empty/echoed transcript: no speech was detected (1.6.0).
			_LOGGER.info(
				"dictation: empty transcript, no audio detected warnings=%r",
				warningText,
			)
			message(_("Nenhum áudio detectado."))
			return
		if self._historyEnabled() and _configBool(("saveDictations",), True):
			try:
				self.history.saveArtifact(
					"dictate",
					text,
					provider=selection.displayName,
					model=selection.model,
					meta={
						"language": _configStr(("tasks", "dictate", "language"), "pt"),
						"duration": round(duration, 1),
					},
				)
			except Exception:
				_LOGGER.warning("could not save the dictation", exc_info=True)
		mode = _configStr(("tasks", "dictate", "mode"), "review")
		speakResults = _configBool(("speakResults",), True)
		if mode == "clipboard":
			self._copyWithMessage(
				text,
				(warningText + " " if warningText else "")
				+ _("Texto ditado copiado para a área de transferência."),
			)
			if speakResults:
				speak(text)
			return
		if mode == "insert":
			def announceInserted() -> None:
				# Runs after the synthetic Ctrl+V landed (see pasteText):
				# announcing before it meant the paste keystroke cut the
				# completion message off.
				message(
					(warningText + " " if warningText else "")
					+ _("Texto ditado inserido.")
				)
				if speakResults:
					speak(text)

			if self._dictateTarget is not None and pasteText(
				text, self._dictateTarget, onPasted=announceInserted
			):
				return
			self._copyWithMessage(
				text,
				(warningText + " " if warningText else "")
				+ _("Não foi possível inserir; o texto está na área de transferência."),
			)
			if speakResults:
				speak(text)
			return
		if speakResults or warningText:
			speak(
				(warningText + " " if warningText else "")
				+ _("Texto transcrito. Revise e pressione Enter para inserir.")
			)
		dialog = DictateDialog(
			gui.mainFrame,
			text,
			status=self._statusFor(selection),
			targetFocus=self._dictateTarget,
		)
		try:
			dialog.ShowModal()
			choice = dialog.choice
			finalText = dialog.text
		finally:
			dialog.destroy()
		if choice == DictateResult.INSERT:
			target = self._dictateTarget
			if target is not None and pasteText(
				finalText,
				target,
				onPasted=lambda: message(
					(warningText + " " if warningText else "")
					+ _("Texto ditado inserido.")
				),
			):
				pass
			else:
				self._copyWithMessage(
					finalText,
					_("Não foi possível inserir; o texto está na área de transferência."),
				)

	# -- translate -------------------------------------------------------

	def translateNow(self, sourceKind: str = "selection") -> None:
		"""Translates selection, clipboard or last spoken text.

		Local by default; online through Microsoft Translator when the
		user allowed online models and chose online translation, with
		automatic fallback to the local model on any online failure.

		The last spoken text comes from the in-memory capture fed by
		NVDA's ``pre_speech`` extension point; the add-on's own speech
		is filtered out, so this never translates the add-on itself.
		"""
		if self._refuseIfBusy():
			return
		if sourceKind == "clipboard":
			text = contextTask.clipboardText()
			emptyMessage = _("Copie um texto para a área de transferência primeiro.")
		elif sourceKind == "lastSpoken":
			text = lastSpoken.lastText
			emptyMessage = _(
				"Ainda não há texto falado para traduzir. Ouça algo com o NVDA e tente de novo."
			)
		else:
			text = contextTask.selectionText()
			emptyMessage = _("Selecione um texto primeiro.")
		if not text.strip():
			message(emptyMessage)
			return
		online = self._onlineFor("translate")
		selection = None
		if online:
			selection = Selection(
				task="translate",
				model="microsoft-translator",
				providerId="microsoft",
				displayName="Microsoft Translator",
			)
		else:
			selection, error = self._resolveTask("translate")
			if selection is None:
				self._reportSetupError(error, "translate")
				return
		locale = self._promptLocale()
		source = translateTask.resolveLanguage(
			_configStr(("tasks", "translate", "sourceLanguage"), "auto"),
			allowAuto=True,
			default="auto",
		)
		target = translateTask.resolveLanguage(
			_configStr(("tasks", "translate", "targetLanguage"), "pt"), default="pt"
		)
		request = translateTask.buildTranslateRequest(
			text,
			sourceLanguage=source,
			targetLanguage=target,
			locale=locale,
			addonDir=ADDON_DIR,
			dataDir=self.dataDir,
			promptProfile=addonConfig.EMBEDDED["promptProfile"],
		)
		if request is None:
			message(emptyMessage)
			return
		timeout = addonConfig.EMBEDDED["requestTimeout"]
		maxTokens = addonConfig.EMBEDDED["maxTokens"]
		if online:
			provider = MicrosoftTranslateProvider(timeout=20)
		else:
			try:
				provider = self.router.makeProvider(selection, timeout=timeout, maxTokens=maxTokens, kind="text")
			except ProviderError as error:
				self._reportSetupError(error, "translate")
				return
		self._translateProvider = provider
		targetFocus = None
		try:
			targetFocus = api.getFocusObject()
		except Exception:
			pass
		options = self._resultOptions()
		panel = self._ensurePanel()
		if panel is not None:
			if not options["show"] and panel.IsShown():
				panel.Hide()
			panel.prepare(
				title=_("AccessCription — Tradução"),
				status=self._statusFor(selection),
				targetFocus=targetFocus,
				busy=True,
			)
			if options["show"]:
				panel.present()
		message(_("Traduzindo…"))

		def work(job):
			job.addCancelHook(provider.cancel)
			if not online:
				return provider.chat(request.messages, systemPrompt=request.system)
			try:
				return self._runOnlineWithRetries(
					job,
					lambda: provider.translate(text, source=source, target=target),
					"translate",
					"microsoft",
				)
			except ProviderError as onlineError:
				if onlineError.code == E_CANCELLED or job.cancelled:
					raise ProviderError(E_CANCELLED, "cancelled") from None
				_LOGGER.warning(
					"online translation failed, falling back to local: %s",
					errors.diagnostic(onlineError, "task=translate"),
				)
				wx.CallAfter(
					message,
					_("A tradução online falhou; usando o modelo local."),
				)
				localSelection, setupError = self._resolveTask("translate")
				if localSelection is None:
					raise setupError
				localProvider = self.router.makeProvider(
					localSelection, timeout=timeout, maxTokens=maxTokens, kind="text"
				)
				try:
					job.addCancelHook(localProvider.cancel)
					return localProvider.chat(
						request.messages, systemPrompt=request.system
					)
				finally:
					try:
						localProvider.close()
					except Exception:
						pass

		def finishProvider() -> bool:
			current = self._translateProvider is provider
			if current:
				self._translateProvider = None
			try:
				provider.close()
			except Exception:
				pass
			return current

		def onSuccess(answer: str) -> None:
			if not finishProvider():
				return
			translated = rewriteTask.postProcess(answer)
			if not translated:
				self._reportTaskError(
					"translate",
					ProviderError(errors.E_CONTENT, "empty translation"),
					selection,
				)
				return
			_LOGGER.debug(
				"text translation (%s -> %s, source=%s): original=%r translated=%r",
				source,
				target,
				sourceKind,
				text,
				translated,
			)
			if self._historyEnabled():
				try:
					self.history.saveArtifact(
						"translate",
						translated,
						provider=selection.displayName,
						model=selection.model,
						meta={"source": sourceKind, "from": source, "to": target},
					)
				except Exception:
					_LOGGER.warning("could not save the translation", exc_info=True)
			self._copyResultIfAsked(translated, options)
			if panel is not None:
				panel.finish(translated, self._statusFor(selection), present=options["show"])
			self._speakResult("translate", translated, options)
			if not options["speak"] and options["copy"]:
				# Only announcement when nothing was spoken or shown.
				message(_("Tradução pronta e copiada."))

		def onError(error) -> None:
			if not finishProvider():
				return
			if panel is not None:
				panel.setBusy(False)
			if getattr(error, "code", "") == E_CANCELLED:
				message(_("Tradução cancelada."))
				return
			self._reportTaskError("translate", error, selection)

		def onCancelled() -> None:
			finishProvider()
			if panel is not None:
				panel.setBusy(False)
				panel.setStatus(_("Tradução cancelada."))
			message(_("Tradução cancelada."))

		self._startJob(
			"translate",
			"translate",
			work,
			onSuccess=onSuccess,
			onError=onError,
			onCancelled=onCancelled,
			timeout=timeout,
		)

	# -- rewrite ---------------------------------------------------------

	def rewriteNow(self) -> None:
		"""Opens the mode dialog, then rewrites (1.1.0 freeze fix).

		ShowModal directly inside a script freezes NVDA's core (the
		watchdog reports a freeze) -- the palette and the image-question
		dialog already defer with wx.CallAfter plus pre/postPopup, and
		the 1.0.9 mode dialog did not, which is exactly where it hung:
		after the selection was found, before anything else logged.
		So: capture selection/target now, show the dialog after this
		script returns, and start the task from a fresh CallAfter.
		"""
		_LOGGER.info("rewrite command: started")
		if self._rewriteDialogOpen:
			message(_("A janela de modos de reescrita já está aberta."))
			return
		if self._refuseIfBusy():
			return
		target = None
		try:
			target = api.getFocusObject()
		except Exception:
			pass
		text = contextTask.selectionText()
		source = "selection"
		if not text:
			text = contextTask.clipboardText()
			source = "clipboard"
		if not text.strip():
			_LOGGER.info("rewrite command: no selection or clipboard text")
			message(_("Selecione um texto ou copie algo para a área de transferência."))
			return
		_LOGGER.info(
			"rewrite command: source=%s characters=%d", source, len(text)
		)
		locale = self._promptLocale()
		initialMode = _configStr(("tasks", "rewrite", "preset"), "correct")
		self._rewriteDialogOpen = True

		def show() -> None:
			dialog = None
			mode = None
			instruction = ""
			try:
				_LOGGER.info("rewrite mode dialog: opening")
				dialog = RewriteModeDialog(
					gui.mainFrame, locale=locale, initialMode=initialMode
				)
				gui.mainFrame.prePopup()
				try:
					with suppressCapture():
						result = dialog.present()
						mode = dialog.mode
						instruction = dialog.instruction
				finally:
					gui.mainFrame.postPopup()
			except Exception:
				_LOGGER.exception("could not open the rewrite mode dialog")
				message(_("Não foi possível abrir os modos de reescrita. Veja o log do NVDA."))
				return
			finally:
				self._rewriteDialogOpen = False
				if dialog is not None:
					try:
						dialog.Destroy()
					except Exception:
						pass
			if result != wx.ID_OK or mode is None:
				_LOGGER.info("rewrite mode dialog: cancelled")
				message(_("Reescrita cancelada."))
				return
			_LOGGER.info("rewrite mode dialog: mode=%s chosen", mode)
			wx.CallAfter(
				self._startRewrite, text, target, source, locale, mode, instruction
			)

		wx.CallAfter(show)

	def _startRewrite(self, text, target, source, locale, mode, instruction) -> None:
		if self._refuseIfBusy():
			return
		try:
			addonConfig.setValue(("tasks", "rewrite", "preset"), mode)
		except Exception:
			pass
		_LOGGER.info(
			"rewrite task: starting mode=%s source=%s characters=%d",
			mode, source, len(text),
		)
		online = self._onlineFor("rewrite")
		selection, error = self._resolveTask("rewrite", online=online)
		if selection is None:
			self._reportSetupError(error, "rewrite")
			return
		outputLanguage = self._outputLanguage()
		request = rewriteTask.buildRewriteRequest(
			text,
			mode=mode,
			instruction=instruction,
			language=outputLanguage,
			locale=locale,
			addonDir=ADDON_DIR,
			dataDir=self.dataDir,
			personalInstructions=_configStr(("prompts", "personalInstructions"), ""),
			promptProfile=addonConfig.EMBEDDED["promptProfile"],
		)
		timeout = addonConfig.EMBEDDED["requestTimeout"]
		maxTokens = addonConfig.EMBEDDED["maxTokens"]
		warnings: list[str] = []
		message(_("Reescrevendo…"))

		def localRewrite(job) -> str:
			provider = self.router.makeProvider(
				selection, timeout=timeout, maxTokens=maxTokens, kind="text"
			)
			self._rewriteProvider = provider
			try:
				job.addCancelHook(provider.cancel)
				return provider.chat(request.messages, systemPrompt=request.system)
			finally:
				if self._rewriteProvider is provider:
					self._rewriteProvider = None
				try:
					provider.close()
				except Exception:
					pass

		def work(job):
			if online:
				model = self._groqTextModel()
				try:
					apiKey = self.secretStore.get("groq")
				except Exception:
					apiKey = ""
				rewriteTokens = max(
					int(maxTokens or 0), min(8192, len(text) // 2 + 512)
				)
				# Temporary failures are repeated before the local
				# rewrite (1.5.0); only an unavailable model tries
				# the reserve model inside each attempt.
				def rewriteAttempt():
					modelsToTry = [model]
					if model != onlineCore.FALLBACK_GROQ_TEXT_MODEL:
						modelsToTry.append(onlineCore.FALLBACK_GROQ_TEXT_MODEL)
					onlineError = None
					for attemptModel in modelsToTry:
						groqProvider = GroqChatProvider(
							apiKey, model=attemptModel, timeout=60
						)
						self._rewriteProvider = groqProvider
						try:
							job.addCancelHook(groqProvider.cancel)
							answer = groqProvider.chat(
								request.messages,
								systemPrompt=request.system,
								maxTokens=rewriteTokens,
							)
							if answer and rewriteTask.postProcess(answer):
								_LOGGER.info(
									"rewrite online: provider=groq model=%s mode=%s",
									attemptModel,
									mode,
								)
								if attemptModel != model:
									warnings.append(
										_(
											"O modelo de reescrita não está disponível "
											"na sua conta do Groq; a reescrita foi feita "
											"com outro modelo do Groq."
										)
									)
								return answer
							raise ProviderError(
								errors.E_CONTENT, "empty rewrite from Groq"
							)
						except ProviderError as error:
							if error.code == E_CANCELLED or job.cancelled:
								raise ProviderError(E_CANCELLED, "cancelled") from None
							onlineError = error
							_LOGGER.warning(
								"online rewrite failed (model=%s): %s",
								attemptModel,
								errors.diagnostic(error, "task=rewrite provider=groq"),
							)
							if onlineCore.dictationFallbackReason(error) != "model":
								break
						finally:
							if self._rewriteProvider is groqProvider:
								self._rewriteProvider = None
							try:
								groqProvider.close()
							except Exception:
								pass
					raise onlineError

				try:
					return self._runOnlineWithRetries(
						job, rewriteAttempt, "rewrite", "groq"
					)
				except ProviderError as onlineError:
					if onlineError.code == E_CANCELLED or job.cancelled:
						raise ProviderError(E_CANCELLED, "cancelled") from None
					warnings.append(self._onlineRewriteWarning(onlineError))
			return localRewrite(job)

		def onSuccess(answer: str) -> None:
			rewritten = rewriteTask.postProcess(answer)
			if not rewritten:
				self._reportTaskError(
					"rewrite",
					ProviderError(errors.E_CONTENT, "empty answer"),
					selection,
				)
				return
			self._deliverRewrite(
				text, rewritten, target, source, selection, mode,
				warnings=warnings,
			)

		def onError(error) -> None:
			if getattr(error, "code", "") == E_CANCELLED:
				message(_("Reescrita cancelada."))
				return
			self._reportTaskError("rewrite", error, selection)

		def onCancelled() -> None:
			message(_("Reescrita cancelada."))

		self._rewriteTarget = target
		self._startJob(
			"rewrite",
			"rewrite",
			work,
			onSuccess=onSuccess,
			onError=onError,
			onCancelled=onCancelled,
			timeout=timeout,
		)

	def _onlineRewriteWarning(self, error) -> str:
		"""Clear spoken reason for falling back from Groq rewrite."""
		messages = {
			"key": _(
				"A chave do Groq foi recusada ou não está configurada; "
				"a reescrita foi feita no modelo local."
			),
			"model": _(
				"O modelo de reescrita não está disponível na sua conta "
				"do Groq; a reescrita foi feita no modelo local."
			),
			"quota": _(
				"O Groq atingiu o limite de uso; a reescrita foi feita "
				"no modelo local."
			),
			"timeout": _(
				"O Groq demorou demais para responder; a reescrita foi "
				"feita no modelo local."
			),
			"network": _(
				"Sem conexão com o Groq; a reescrita foi feita no "
				"modelo local."
			),
		}
		return messages.get(
			onlineCore.dictationFallbackReason(error),
			_("A reescrita online falhou; usando o modelo local."),
		)

	def _deliverRewrite(self, original, rewritten, target, source, selection, preset, warnings=None) -> None:
		"""Direct rewrite: replace the selection in place, no preview window."""
		rewritten = (rewritten or "").strip()
		if not rewritten:
			message(_("Nada foi reescrito."))
			return
		options = self._resultOptions()
		warningText = " ".join(warnings or []).strip()

		def deliver() -> None:
			if warningText:
				message(warningText)
			if options["copy"]:
				self._copyResultIfAsked(rewritten, options)
			self._speakResult("rewrite", rewritten, options)

		if source == "selection" and target is not None:
			def announceRewritten() -> None:
				# After the synthetic Ctrl+V: announcing before it let
				# the paste keystroke cut the message off.
				message(_("Texto reescrito."))
				deliver()

			if pasteText(rewritten, target, onPasted=announceRewritten):
				self._saveRewrite(rewritten, selection, preset, source)
				return
		# Clipboard source or a read-only field: never lose the result.
		self._copyWithMessage(
			rewritten,
			_("Não foi possível substituir; o texto reescrito está na área de transferência."),
		)
		self._saveRewrite(rewritten, selection, preset, source)
		deliver()

	def _saveRewrite(self, text: str, selection, preset: str, source: str) -> None:
		if not self._historyEnabled():
			return
		try:
			self.history.saveArtifact(
				"rewrite",
				text,
				provider=selection.displayName,
				model=selection.model,
				meta={"preset": preset, "source": source},
			)
		except Exception:
			_LOGGER.warning("could not save the rewrite", exc_info=True)

	# -- ask -------------------------------------------------------------

	def askNow(self) -> None:
		if self._askDialog is None:
			self._askDialog = AskDialog(
				gui.mainFrame,
				callbacks={
					"onAsk": self._askQuestion,
					"onStop": self.cancelAsk,
					"onNew": self._newAskThread,
					"onHistory": self.openHistory,
				},
			)
			self._askDialog.setHistoryEnabled(self._historyEnabled())
			try:
				if not contextTask.hasSelection():
					self._askDialog.selectionCheck.SetValue(False)
					self._askDialog.clipboardCheck.SetValue(True)
			except Exception:
				pass
		self._askDialog.present()

	def _askQuestion(self, question: str, options: dict) -> None:
		dialog = self._askDialog
		if dialog is None or dialog.busy:
			return
		if self._refuseIfBusy():
			return
		selection, error = self._resolveTask("ask")
		if selection is None:
			dialog.showError(errors.userMessage(error))
			self._reportSetupError(error, "ask")
			return
		opts = dict(options or {})
		if opts.get("selection") and not contextTask.hasSelection():
			opts["selection"] = False
			opts["clipboard"] = True
		locale = self._promptLocale()
		try:
			context = contextTask.collectContext(
				selection=bool(opts.get("selection")),
				clipboard=bool(opts.get("clipboard")),
				screen=bool(opts.get("screen")),
				image=bool(opts.get("image")),
				scope="window",
				locale=locale,
			)
		except ScreenCurtainError as error:
			_LOGGER.warning(
				"ask failed at capture: screen curtain kind=%s %s",
				error.kind, error.detail,
			)
			text = self._screenCurtainMessage(error)
			dialog.showError(text)
			message(text)
			return
		image = context.get("image")
		note = ""
		if image and not selection.vision:
			image = None
			note = _("O modelo local escolhido não aceita imagens; o contexto foi enviado só como texto.")
		images = (
			[{"mime": context.get("mime") or "image/png", "data": image}]
			if image
			else []
		)
		request = askTask.buildAskRequest(
			question,
			context.get("text") or "",
			turns=self._askTurns,
			language=self._outputLanguage(),
			locale=locale,
			addonDir=ADDON_DIR,
			dataDir=self.dataDir,
			personalInstructions=_configStr(("prompts", "personalInstructions"), ""),
			promptProfile=addonConfig.EMBEDDED["promptProfile"],
			images=images,
		)
		detail = self._contextLabel(opts)
		if note:
			detail = f"{detail}; {note}" if detail else note
		dialog.appendUser(question, detail)
		dialog.clearQuestion()
		dialog.beginAnswer()
		dialog.setBusy(True)
		dialog.setStatus(self._statusFor(selection))
		timeout = addonConfig.EMBEDDED["requestTimeout"]
		maxTokens = addonConfig.EMBEDDED["maxTokens"]
		try:
			provider = self.router.makeProvider(selection, timeout=timeout, maxTokens=maxTokens, kind="text")
		except ProviderError as error:
			dialog.showError(errors.userMessage(error, selection.displayName))
			self._reportSetupError(error, "ask")
			return
		self._askProvider = provider
		speakResults = _configBool(("speakResults",), True)
		streamSpeech = _configBool(("streamSpeech",), True)
		speech = SpeechStreamer(enabled=speakResults and streamSpeech)
		started = time.monotonic()
		userTurn = askTask.makeTurn("user", question, task="ask")

		def onDelta(chunk: str) -> None:
			if self._askProvider is not provider:
				return
			try:
				speech.feed(chunk)
			except Exception:
				pass
			wx.CallAfter(dialog.streamText, chunk)

		def work(job):
			job.addCancelHook(provider.cancel)
			return provider.chat(request.messages, systemPrompt=request.system, onDelta=onDelta)

		def onSuccess(answer: str) -> None:
			current = self._askProvider is provider
			if current:
				self._askProvider = None
			try:
				provider.close()
			except Exception:
				pass
			if not current:
				return
			answer = (answer or "").strip()
			options = self._resultOptions()
			self._copyResultIfAsked(answer, options)
			dialog.finishAnswer(answer, self._statusFor(selection))
			options["show"] = True  # the ask dialog is always shown
			self._speakResult("ask", answer, options, streamSpeech, speech)
			self._askTurns.append(userTurn)
			self._askTurns.append(
				askTask.makeTurn(
					"assistant",
					answer,
					task="ask",
					provider=selection.displayName,
					model=selection.model,
					tokens=askTask.estimateTokens(answer),
					latency=time.monotonic() - started,
				)
			)
			self._saveAskThread()

		def onError(error) -> None:
			current = self._askProvider is provider
			if current:
				self._askProvider = None
			try:
				provider.close()
			except Exception:
				pass
			if not current:
				return
			try:
				speech.stop()
			except Exception:
				pass
			if isinstance(error, ProviderError) and error.code == E_CANCELLED:
				dialog.setStatus(_("Resposta cancelada."))
				dialog.setBusy(False)
				message(_("Resposta cancelada."))
				return
			message = errors.userMessage(error, selection.displayName)
			_LOGGER.warning("ask failed: %s", errors.diagnostic(error, "task=ask"))
			dialog.showError(message)
			if speakResults:
				speak(message)
			if getattr(error, "code", "") in {E_CONFIG, E_LOCAL}:
				wx.CallAfter(self._offerRuntimeSetup, message)

		def onCancelled() -> None:
			if self._askProvider is provider:
				self._askProvider = None
			try:
				provider.close()
			except Exception:
				pass
			try:
				speech.stop()
			except Exception:
				pass
			dialog.setStatus(_("Resposta cancelada."))
			dialog.setBusy(False)
			message(_("Resposta cancelada."))

		self._startJob(
			"ask",
			"ask",
			work,
			onSuccess=onSuccess,
			onError=onError,
			onCancelled=onCancelled,
			timeout=timeout,
		)

	def _saveAskThread(self) -> None:
		if not self._historyEnabled() or not self._askTurns:
			return
		title = makeTitle(self._askTurns[0].get("text"), _("Conversa"))
		thread = {
			"id": self._askThreadId,
			"title": title,
			"task": "ask",
			"turns": self._askTurns,
		}
		try:
			saved = self.history.saveThread(thread)
			if saved:
				self._askThreadId = saved
		except Exception:
			_LOGGER.warning("could not save the conversation", exc_info=True)

	def _newAskThread(self) -> None:
		if self.jobs.active("ask"):
			self.jobs.cancel("ask")
		self._askTurns = []
		self._askThreadId = ""
		if self._askDialog is not None:
			self._askDialog.clearConversation()
		message(_("Nova conversa."))

	def cancelAsk(self) -> None:
		if self.jobs.cancel("ask"):
			message(_("Cancelando…"))
		else:
			message(_("Nenhuma pergunta em andamento."))


	# -- ask about the last described image ------------------------------

	def askLastImageNow(self) -> None:
		"""Follow-up questions about the last described image.

		The image and its description live only in memory; stopping the
		models does not clear them, unloading the add-on does.  The
		question can be typed or dictated into the dialog.
		"""
		if self._refuseIfBusy():
			return
		entry = self._lastImage.snapshot()
		if entry is None:
			message(
				_(
					"Ainda não há imagem descrita. Descreva uma imagem "
					"primeiro e depois pergunte sobre ela."
				)
			)
			return
		_LOGGER.info(
			"image ask dialog: opening turns=%s", len(entry["turns"])
		)

		def show():
			# 1.3.0: the window stays open across questions.  Enter
			# sends the question through onAsk, the answer is appended
			# to the history inside the window and the question box is
			# cleared; only Esc or the Close button closes it.  The
			# dialog is still shown from this deferred step, never
			# inside the command script (the 1.1.0 freeze lesson).
			dialog = ImageAskDialog(
				gui.mainFrame,
				description=entry["description"],
				turns=entry["turns"],
				callbacks={
					"onDictateToggle": self._dictateImageQuestion,
					"onAsk": lambda question, dlg: self._askImageQuestion(
						entry, question, dialog=dlg
					),
				},
			)
			self._imageAskDialog = dialog
			try:
				gui.mainFrame.prePopup()
				try:
					# Navigating the dialog must not overwrite the last
					# spoken text capture.
					with suppressCapture():
						_LOGGER.info("image ask dialog: opened")
						dialog.present()
				finally:
					gui.mainFrame.postPopup()
			except Exception:
				_LOGGER.exception("could not open the image question dialog")
				message(_("Não foi possível abrir a pergunta sobre a imagem."))
				return
			finally:
				_LOGGER.info("image ask dialog: closed")
				if self.recorder.active and self._recordingOwner == "imageAsk":
					try:
						self.recorder.cancel()
					except Exception:
						pass
					self._recordingOwner = None
				self._imageAskDialog = None
				dialog.Destroy()

		wx.CallAfter(show)

	def _dictateImageQuestion(self, dialog) -> None:
		"""Dictate button inside the image question dialog.

		Reuses the recorder and the Whisper provider, filling the
		question box instead of inserting into another application.
		"""
		if self.recorder.active and self._recordingOwner == "imageAsk":
			self._recordingOwner = None
			duration = self.recorder.elapsed
			try:
				audio = self.recorder.stop()
			except Exception as error:
				dialog.setRecording(False)
				self._reportSetupError(ProviderError(errors.E_AUDIO, str(error)), "dictate")
				return
			dialog.setRecording(False)
			try:
				tones.beep(440, 90)
			except Exception:
				pass
			if not audio:
				message(_("Nenhum áudio detectado."))
				return
			if self._noAudioDetected(self.recorder.lastStats):
				return
			selection, error = self._resolveTask("dictate", online=self._onlineFor("dictate"))
			if selection is None:
				self._reportSetupError(error, "dictate")
				return
			message(_("Transcrevendo a pergunta…"))
			dialog.setTranscribing(True)
			locale = self._promptLocale()
			spoken = _configBool(("audio", "punctuationCommands"), True) and _configBool(
				("tasks", "dictate", "punctuation"), True
			)
			language = _configStr(("tasks", "dictate", "language"), "pt").strip()
			vocabulary = dictateTask.buildVocabularyPrompt(
				addonConfig.effectiveVocabulary(_configStr(("audio", "vocabulary_pt"), "")).replace(";", ",").split(",")
			)
			timeout = addonConfig.EMBEDDED["requestTimeout"]
			try:
				provider = self.router.makeProvider(
					selection,
					timeout=timeout,
					maxTokens=addonConfig.EMBEDDED["maxTokens"],
					kind="stt",
				)
			except ProviderError as error:
				dialog.setTranscribing(False)
				self._reportSetupError(error, "dictate")
				return

			def work(job):
				warnings: list[str] = []
				job.addCancelHook(provider.cancel)
				text, _effectiveSelection = self._transcribeDictation(
					job, audio, selection, provider, language, vocabulary, locale,
					warnings=warnings,
				)
				return dictateTask.cleanTranscript(text, locale, spoken), warnings

			def finish() -> None:
				try:
					provider.close()
				except Exception:
					pass
				try:
					dialog.setTranscribing(False)
				except Exception:
					pass

			def onSuccess(result) -> None:
				finish()
				text, warnings = result
				text = (text or "").strip()
				if warnings and text:
					message(" ".join(warnings))
				if text:
					try:
						dialog.setQuestion(text)
					except Exception:
						pass
				else:
					message(_("Nenhum áudio detectado."))

			def onError(error) -> None:
				finish()
				if getattr(error, "code", "") != E_CANCELLED:
					self._reportTaskError("dictate", error, selection)

			def onCancelled() -> None:
				finish()

			self._startJob(
				"imageAskDictate",
				"dictate",
				work,
				onSuccess=onSuccess,
				onError=onError,
				onCancelled=onCancelled,
				timeout=timeout,
			)
			return
		if self._refuseIfBusy():
			return
		selection, error = self._resolveTask("dictate", online=self._onlineFor("dictate"))
		if selection is None:
			self._reportSetupError(error, "dictate")
			return
		try:
			self.recorder.start()
		except Exception as error:
			self._reportSetupError(ProviderError(errors.E_AUDIO, str(error)), "dictate")
			return
		self._recordingOwner = "imageAsk"
		try:
			tones.beep(660, 90)
		except Exception:
			pass
		dialog.setRecording(True)
		message(_("Gravando a pergunta. Ative o botão de novo para parar."))

	def _askImageQuestion(self, entry: dict, question: str, dialog=None) -> bool:
		"""Answers one question, keeping the dialog open (1.3.0).

		Returns True when the job started; the dialog then stays busy
		until onSuccess/onError appends the exchange (or the error) to
		its history and clears the busy state.  False means nothing
		started and the dialog re-enables itself at once.
		"""
		_LOGGER.info(
			"image ask: question submitted characters=%s", len(question)
		)
		# Refresh the entry so follow-up questions see the turns added
		# by the previous answers in this same window session.
		fresh = self._lastImage.snapshot()
		if fresh is not None and fresh["generation"] == entry["generation"]:
			entry = fresh
		if self._refuseIfBusy():
			return False
		# Resolve as "describe" so the vision model is the fallback;
		# online, Gemini answers first and a missing local model
		# never blocks it (1.2.0).
		online = self._onlineFor("describe")
		selection, error = self._resolveTask("describe", online=online)
		if selection is None:
			if dialog is not None:
				text = errors.userMessage(error)
				_LOGGER.warning(
					"image ask setup failed: %s",
					errors.diagnostic(error, "task=imageAsk"),
				)
				dialog.appendNotice(text)
				message(text)
			else:
				self._reportSetupError(error, "ask")
			return False
		locale = self._promptLocale()
		request = askTask.buildImageAskRequest(
			question,
			image=entry["image"],
			mime=entry["mime"],
			description=entry["description"],
			contextText=entry["contextText"],
			turns=entry["turns"],
			language=self._outputLanguage(),
			locale=locale,
			addonDir=ADDON_DIR,
			dataDir=self.dataDir,
			personalInstructions=_configStr(("prompts", "personalInstructions"), ""),
			promptProfile=addonConfig.EMBEDDED["promptProfile"],
		)
		timeout = addonConfig.EMBEDDED["requestTimeout"]
		maxTokens = addonConfig.EMBEDDED["maxTokens"]
		token = object()
		self._imageAskToken = token
		holder: dict = {"provider": None}
		options = self._resultOptions()
		streamSpeech = _configBool(("streamSpeech",), True)
		speech = SpeechStreamer(enabled=options["speak"] and streamSpeech)
		# 1.3.1: with the question dialog open, no other window may
		# appear on Enter -- the history inside the dialog is the
		# result.  The panel is not created, not streamed into and
		# not presented; if a previous description left it shown, it
		# is hidden so NVDA does not announce it over the dialog.
		panel = None
		if dialog is None:
			panel = self._ensurePanel()
		elif self.resultPanel is not None and self.resultPanel.IsShown():
			self.resultPanel.Hide()
			_LOGGER.info("image ask: result panel hidden, dialog is the result")
		targetFocus = None
		try:
			targetFocus = api.getFocusObject()
		except Exception:
			pass
		status = (
			f"Gemini · {self._geminiModel()}" if online else self._statusFor(selection)
		)
		if panel is not None:
			if not options["show"] and panel.IsShown():
				panel.Hide()
			panel.prepare(
				title=_("AccessCription — Pergunta sobre a imagem"),
				status=status,
				targetFocus=targetFocus,
				busy=True,
			)
			if options["show"]:
				panel.present()
		message(_("Perguntando…"))

		def onDelta(chunk: str) -> None:
			if getattr(self, "_imageAskToken", None) is not token:
				return
			try:
				speech.feed(chunk)
			except Exception:
				pass
			if panel is not None:
				wx.CallAfter(panel.streamText, chunk)

		def run(job, provider) -> str:
			holder["provider"] = provider
			self._imageAskProvider = provider
			job.addCancelHook(provider.cancel)
			try:
				return provider.chat(
					request.messages, systemPrompt=request.system, onDelta=onDelta
				)
			finally:
				try:
					provider.close()
				except Exception:
					pass
				if holder["provider"] is provider:
					holder["provider"] = None

		def work(job):
			warning = ""
			if online:
				try:
					answer, model, warning = self._runGeminiOnline(
						job, run, timeout, maxTokens, "imageAsk"
					)
					return answer, f"Gemini · {model}", warning
				except ProviderError as error:
					if error.code == E_CANCELLED or job.cancelled:
						raise ProviderError(E_CANCELLED, "cancelled") from None
					_LOGGER.warning(
						"online image question failed, falling back: %s",
						errors.diagnostic(error, "task=imageAsk provider=gemini"),
					)
					warning = self._onlineGeminiWarning(
						error,
						_("A pergunta online falhou; usando o modelo local."),
					)
			provider = self.router.makeProvider(
				selection, timeout=timeout, maxTokens=maxTokens, kind="text"
			)
			answer = run(job, provider)
			return answer, self._statusFor(selection), warning

		def finishProvider() -> bool:
			current = getattr(self, "_imageAskToken", None) is token
			if current:
				self._imageAskProvider = None
			return current

		def dialogDone(notice: str = "") -> None:
			if dialog is None:
				return
			try:
				if notice:
					dialog.appendNotice(notice)
				dialog.setBusy(False)
				dialog.focusQuestion()
			except Exception:
				_LOGGER.warning(
					"could not update the image ask dialog", exc_info=True
				)

		def onSuccess(result) -> None:
			if not finishProvider():
				return
			answer, statusText, warning = result
			answer = (answer or "").strip()
			if not answer:
				error = ProviderError(errors.E_CONTENT, "empty answer")
				if dialog is not None:
					text = errors.userMessage(error, selection.displayName)
					_LOGGER.warning(
						"image ask failed: %s",
						errors.diagnostic(error, "task=imageAsk"),
					)
					message(text)
					dialogDone(text)
				else:
					self._reportTaskError("ask", error, selection)
				return
			_LOGGER.info(
				"image follow-up finished: scope=%s turns=%s characters=%s",
				entry["scope"] or "-",
				len(entry["turns"]) + 1,
				len(answer),
			)
			self._lastImage.addTurn(entry["generation"], question, answer)
			self._copyResultIfAsked(answer, options)
			if dialog is not None:
				try:
					if warning:
						dialog.appendNotice(warning)
					dialog.appendExchange(question, answer)
					dialog.setBusy(False)
					dialog.focusQuestion()
				except Exception:
					_LOGGER.warning(
						"could not update the image ask dialog", exc_info=True
					)
			elif panel is not None:
				panel.finish(answer, statusText, present=options["show"])
			if warning and (options["speak"] or options["show"] or dialog is not None):
				message(warning)
			self._speakResult("imageAsk", answer, options, streamSpeech, speech)
			if not options["speak"] and not options["show"] and dialog is None:
				ready = _("Resposta pronta e copiada.")
				message(f"{warning} {ready}" if warning else ready)

		def onError(error) -> None:
			if not finishProvider():
				return
			try:
				speech.stop()
			except Exception:
				pass
			if panel is not None:
				panel.setBusy(False)
			if getattr(error, "code", "") == E_CANCELLED:
				text = _("Pergunta sobre a imagem cancelada.")
				message(text)
				dialogDone(text)
				return
			if dialog is not None:
				if not isinstance(error, ProviderError):
					error = ProviderError(errors.E_INTERNAL, str(error))
				text = errors.userMessage(error, selection.displayName)
				_LOGGER.warning(
					"image ask failed: %s",
					errors.diagnostic(error, "task=imageAsk"),
				)
				message(text)
				dialogDone(text)
				return
			self._reportTaskError("ask", error, selection)

		def onCancelled() -> None:
			finishProvider()
			try:
				speech.stop()
			except Exception:
				pass
			if panel is not None:
				panel.setBusy(False)
				panel.setStatus(_("Pergunta sobre a imagem cancelada."))
			text = _("Pergunta sobre a imagem cancelada.")
			message(text)
			dialogDone(text)

		self._startJob(
			"imageAsk",
			"ask",
			work,
			onSuccess=onSuccess,
			onError=onError,
			onCancelled=onCancelled,
			timeout=timeout,
		)
		_LOGGER.info("image ask: job started online=%s", online)
		return True

	# -- history ---------------------------------------------------------

	def openHistory(self) -> None:
		"""Opens history after the script returns (1.6.1 fix).

		Two bugs met here: with history off in an old saved config
		(and no settings toggle left after the simplification) a
		local variable shadowed the speech ``message`` function, so
		the command died silently; and with history on, ShowModal
		ran directly inside the script, the freeze class fixed for
		rewrite in 1.1.0 and for help above. The toggle is back in
		settings (System group), so off is a choice with a spoken
		explanation, never a dead command.
		"""
		_LOGGER.info("history command: started enabled=%s", self._historyEnabled())
		if not self._historyEnabled():
			message(
				_(
					"O histórico está desligado. Para ligar, abra as configurações "
					"do AccessCription, grupo Sistema, e marque Salvar histórico "
					"neste computador."
				)
			)
			return
		if getattr(self, "_historyOpen", False):
			message(_("O histórico já está aberto."))
			return
		self._historyOpen = True
		target = None
		try:
			target = api.getFocusObject()
		except Exception:
			pass

		def show() -> None:
			action, text = "", ""
			try:
				self._pruneHistory()
				_LOGGER.info("history dialog: opening")
				gui.mainFrame.prePopup()
				try:
					with suppressCapture():
						action, text = openHistoryDialog(
							gui.mainFrame, self.history, targetFocus=target
						)
				finally:
					gui.mainFrame.postPopup()
				_LOGGER.info("history dialog: closed action=%s", action or "none")
			except Exception:
				_LOGGER.exception("could not open history")
				message(_("Não foi possível abrir o histórico. Veja o log do NVDA."))
				return
			finally:
				self._historyOpen = False
			if action == "insert" and text:
				if target is not None and pasteText(
					text, target, onPasted=lambda: message(_("Item inserido."))
				):
					pass
				else:
					self._copyWithMessage(
						text,
						_("Não foi possível inserir; o texto está na área de transferência."),
					)

		wx.CallAfter(show)

	def _contextLabel(self, options: dict) -> str:
		labels = []
		if options.get("selection"):
			labels.append(_("seleção"))
		if options.get("clipboard"):
			labels.append(_("área de transferência"))
		if options.get("screen"):
			labels.append(_("tela"))
		if options.get("image"):
			labels.append(_("imagem"))
		if not labels:
			return _("Sem contexto anexado")
		return _("Contexto: {items}").format(items=", ".join(labels))

	def _copyWithMessage(self, text: str, announcement: str) -> None:
		if copyText(text):
			message(announcement)

	# -- result panel ----------------------------------------------------

	def _ensurePanel(self) -> ResultPanel | None:
		if self.resultPanel is not None:
			return self.resultPanel
		try:
			self.resultPanel = ResultPanel(
				gui.mainFrame,
				callbacks={
					"onInsert": self._insertResult,
					"onRepeat": self.repeatLast,
					"onModel": lambda: self.openRuntimeDialog(self.resultPanel),
					"onStop": self.cancelDescribe,
				},
			)
		except Exception:
			_LOGGER.error("could not create the result panel", exc_info=True)
			self.resultPanel = None
		return self.resultPanel

	def _insertResult(self, text: str, targetFocus) -> None:
		from .ui.insert import pasteText

		if not text:
			return
		if targetFocus is None:
			from .ui.insert import copyText

			copyText(text)
			message(_("Texto copiado; não há um campo anterior para inserir."))
			return
		if self.resultPanel is not None:
			self.resultPanel.Hide()
		if not pasteText(
			text, targetFocus, onPasted=lambda: message(_("Item inserido."))
		):
			message(_("Não foi possível inserir automaticamente; o texto está na área de transferência."))

	def repeatLast(self) -> None:
		if not self._lastScope:
			message(_("Nada para repetir ainda."))
			return
		self.describeNow(self._lastScope)

	def _startJob(self, key, name, work, onSuccess=None, onError=None, onCancelled=None, timeout=None):
		"""Starts a job with the progress beeper tied to its lifecycle.

		Every task (describe, dictate processing, translate, rewrite, ask)
		goes through here, so the beeping starts and stops with the work:
		released on success, error and cancel, and immediately through the
		job's cancel hook when the user cancels.  Dictation recording is
		not a job, so it never beeps with the microphone open.
		"""
		token = self.progressBeeper.acquire(
			enabled=_configBool(("progressBeep",), True)
		)

		def wrap(callback):
			if callback is None:
				return lambda *args: self.progressBeeper.release(token)

			def wrapped(*args):
				self.progressBeeper.release(token)
				callback(*args)

			return wrapped

		job = self.jobs.start(
			key,
			name,
			work,
			onSuccess=wrap(onSuccess),
			onError=wrap(onError),
			onCancelled=wrap(onCancelled),
			timeout=timeout,
		)
		# Stop beeping the moment the job is cancelled, without waiting
		# for the worker thread to notice and post onCancelled.
		job.addCancelHook(lambda: self.progressBeeper.release(token))
		return job

	def stopModelsAndFreeMemory(self) -> None:
		"""Stops every local server and frees memory, cancelling any work.

		This is the only stop/cancel command (the separate "cancel the
		current task" command was removed in 0.4.14: in practice both did
		the same thing, because cancelling a busy task already stops its
		server).  Cancelling first runs the providers' hooks, which abort
		the HTTP connection and stop the busy server mid-inference, freeing
		the CPU in seconds; stopAll then closes any other warm server.
		Servers are stopped off the NVDA thread because termination can
		take a few seconds; the spoken result is announced when they are
		actually down.  The next task restarts the runtime on its own.

		0.4.19: the completion announcement never arrived -- the worker
		shadowed the imported ``message`` function with a local string
		and handed that string to ``wx.CallAfter`` as the callable, so
		nothing was spoken and the user pressed the command again and
		again; and each press could hang NVDA behind the runtime lock
		held through termination.  The announcement is fixed, repeated
		presses while stopping just say so, and the runtime no longer
		holds its lock while servers die.
		"""
		if self._stoppingModels:
			message(_("Já estou parando os modelos…"))
			return
		busyKinds = []
		wasRunning = False
		try:
			busyKinds = self.localRuntime.activeRequestKinds()
			status = self.localRuntime.status()
			wasRunning = bool(status.get("llama") or status.get("whisper"))
		except Exception:
			pass
		# Cancelling runs the providers' hooks, which abort the HTTP
		# connection and stop the busy server mid-inference (that is what
		# frees the CPU); stopAll below then closes any other warm server.
		cancelled = self.jobs.cancelAll()
		self._recordingOwner = None
		if self.recorder.active:
			try:
				self.recorder.cancel()
			except Exception:
				pass
			cancelled.append("recording")
		self.progressBeeper.stopAll()
		self._activeProvider = None
		self._stoppingModels = True
		if cancelled or wasRunning:
			message(_("Parando os modelos…"))

		def work() -> None:
			try:
				stopped = self.localRuntime.stopAll()
			except Exception:
				_LOGGER.exception("stop models and free memory failed")
				wx.CallAfter(self._stopModelsDone, None)
				return
			freed = wasRunning or stopped or bool(busyKinds)
			_LOGGER.info(
				"stop models and free memory: cancelled=%s busyServers=%s wasRunning=%s stopped=%s",
				",".join(cancelled) or "none",
				",".join(busyKinds) or "none",
				wasRunning,
				stopped,
			)
			if freed:
				text = _("Modelos parados e memória liberada.")
			elif cancelled:
				text = _("Tarefa cancelada.")
			else:
				text = _("Os modelos já estavam parados.")
			wx.CallAfter(self._stopModelsDone, text)

		threading.Thread(
			target=work, name="accesscription-stop-models", daemon=True
		).start()

	def _stopModelsDone(self, text) -> None:
		self._stoppingModels = False
		if text is None:
			message(_("Não foi possível parar os modelos. Veja o log."))
		else:
			message(text)

	def cancelDescribe(self) -> None:
		busyKinds = []
		try:
			busyKinds = self.localRuntime.activeRequestKinds()
		except Exception:
			pass
		if self.jobs.cancel("describe"):
			if "llama" in busyKinds:
				message(
					_("Cancelando e parando o modelo para liberar o processador…")
				)
			else:
				message(_("Cancelando…"))
		else:
			message(_("Nenhuma descrição em andamento."))


def disableInSecureMode(cls):
	"""Never load network or capture code on the secure desktop."""
	if getattr(globalVars.appArgs, "secure", False):
		return globalPluginHandler.GlobalPlugin
	return cls


@disableInSecureMode
class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = SCRIPT_CATEGORY

	def __init__(self):
		super().__init__()
		self._accesscription = AccessCriptionPlugin()

	def terminate(self):
		try:
			self._accesscription.terminate()
		except Exception:
			log.error("AccessCription: terminate failed", exc_info=True)
		super().terminate()

	@script(
		description=_("Abre a paleta de comandos do AccessCription"),
		gesture="kb:NVDA+alt+space",
	)
	def script_openPalette(self, gesture):
		self._accesscription.openPalette()

	@script(description=_("Descreve o elemento em foco com o AccessCription"))
	def script_describeFocus(self, gesture):
		self._accesscription.describeNow("focus")

	@script(description=_("Descreve a janela atual com o AccessCription"))
	def script_describeWindow(self, gesture):
		self._accesscription.describeNow("window")

	@script(description=_("Descreve a tela inteira com o AccessCription"))
	def script_describeScreen(self, gesture):
		self._accesscription.describeNow("screen")

	@script(description=_("Descreve a área de transferência com o AccessCription"))
	def script_describeClipboard(self, gesture):
		self._accesscription.describeNow("clipboard")

	@script(description=_("Dita por voz com o AccessCription"))
	def script_dictate(self, gesture):
		self._accesscription.dictateNow()

	@script(description=_("Dita por voz e insere já traduzido com o AccessCription"))
	def script_dictateTranslate(self, gesture):
		self._accesscription.dictateNow(translate=True)

	@script(description=_("Traduz o texto selecionado com o AccessCription"))
	def script_translateSelection(self, gesture):
		self._accesscription.translateNow("selection")

	@script(description=_("Traduz o texto da área de transferência com o AccessCription"))
	def script_translateClipboard(self, gesture):
		self._accesscription.translateNow("clipboard")

	@script(description=_("Traduz o último texto falado pelo NVDA com o AccessCription"))
	def script_translateLastSpoken(self, gesture):
		self._accesscription.translateNow("lastSpoken")

	@script(description=_("Reescreve o texto selecionado com o AccessCription"))
	def script_rewrite(self, gesture):
		self._accesscription.rewriteNow()

	@script(description=_("Pergunta sobre o conteúdo com o AccessCription"))
	def script_ask(self, gesture):
		self._accesscription.askNow()

	@script(description=_("Pergunta sobre a última imagem descrita com o AccessCription"))
	def script_askLastImage(self, gesture):
		self._accesscription.askLastImageNow()

	@script(description=_("Abre o histórico do AccessCription"))
	def script_history(self, gesture):
		self._accesscription.openHistory()

	@script(description=_("Abre as configurações do AccessCription"))
	def script_openSettings(self, gesture):
		self._accesscription.openSettings()

	@script(description=_("Descreve automaticamente o contexto atual com o AccessCription"))
	def script_describeSmart(self, gesture):
		self._accesscription.describeNow(describe.smartScope())

	@script(description=_("Descreve o objeto do navegador com o AccessCription"))
	def script_describeNavigator(self, gesture):
		self._accesscription.describeNow("navigator")

	@script(description=_("Abre o gerenciador de modelos do AccessCription"))
	def script_manageModels(self, gesture):
		self._accesscription.openRuntimeDialog()

	@script(description=_("Abre a ajuda do AccessCription"))
	def script_help(self, gesture):
		self._accesscription.showHelp()

	@script(description=_("Lê as novidades das versões recentes do AccessCription"))
	def script_whatsNew(self, gesture):
		self._accesscription.showWhatsNew()

	@script(
		description=_(
			"Para os modelos do AccessCription e libera a memória, cancelando a tarefa em andamento"
		)
	)
	def script_stopModelsAndFreeMemory(self, gesture):
		self._accesscription.stopModelsAndFreeMemory()
