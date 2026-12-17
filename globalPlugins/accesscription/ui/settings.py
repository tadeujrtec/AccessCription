# -*- coding: UTF-8 -*-
"""AccessCription categories inside NVDA Settings.

One single category holds everything, in groups: models, description,
dictation (including cleanup, spoken punctuation and vocabulary), general
and system (log level and data/log/reset buttons).  Everything technical (CPU threads, context, GPU layers, idle
shutdown, timeouts, history limits) is an embedded default in code and no
longer appears here; old values in nvda.ini are still read where noted in
core/config.py.  Every labelled control is created right after its label so
screen readers pair them.
"""

from __future__ import annotations

import os
import threading

import wx
from gui.settingsDialogs import SettingsPanel

from ..core import config as addonConfig
from ..core import online as onlineCore
from ..core.i18n import _
from ..core.logging import logPath
from ..core.secrets import SecretStore
from ..core.settings_save import runSteps
from ..runtime import catalog
from ..tasks import prompts as promptTasks
from ..tasks import translate as translateTask

__all__ = ["AccessCriptionSettingsPanel"]

#: Panels currently alive, so "restore defaults" can refresh all of them.
_PANELS: list = []

_DICTATE_LANGUAGES = (
	("pt", "Português"),
	("en", "English"),
	("es", "Español"),
	("fr", "Français"),
	("de", "Deutsch"),
	("it", "Italiano"),
)


def _selectableModels(kinds) -> list:
	"""Catalog models the user can pick; parts such as the vision projector are left out."""
	parts = {part for asset in catalog.ASSETS for part in asset.requires}
	return [asset for asset in catalog.ASSETS if asset.kind in kinds and asset.id not in parts]


class _ValueChoice(wx.Choice):
	"""A wx.Choice that keeps the stored values next to the translated labels."""

	def __init__(self, parent, values, labels):
		super().__init__(parent, choices=list(labels))
		self.values = list(values)

	def setOptions(self, values, labels) -> None:
		self.Set(list(labels))
		self.values = list(values)


class _Group:
	"""A titled group box whose rows are built label first, control second."""

	def __init__(self, panel, settingsSizer, title: str):
		self.sizer = wx.StaticBoxSizer(wx.VERTICAL, panel, title)
		self.box = self.sizer.GetStaticBox()
		settingsSizer.Add(self.sizer, 0, wx.EXPAND | wx.ALL, 6)
		self._grid = None

	def _rows(self):
		if self._grid is None:
			grid = wx.FlexGridSizer(cols=2, hgap=10, vgap=8)
			grid.AddGrowableCol(1, 1)
			self.sizer.Add(grid, 0, wx.EXPAND | wx.ALL, 6)
			self._grid = grid
		return self._grid

	def labeled(self, text: str, factory):
		# The label must exist before the control: assistive technology uses
		# the static text that comes right before a control as its name.
		label = wx.StaticText(self.box, label=text)
		control = factory(self.box)
		grid = self._rows()
		grid.Add(label, 0, wx.ALIGN_CENTER_VERTICAL)
		grid.Add(control, 1, wx.EXPAND)
		return control

	def choice(self, text: str, values, labels) -> _ValueChoice:
		return self.labeled(text, lambda parent: _ValueChoice(parent, values, labels))

	def plainChoice(self, text: str) -> wx.Choice:
		return self.labeled(text, lambda parent: wx.Choice(parent, choices=[]))

	def spin(self, text: str, minimum: int, maximum: int, initial: int) -> wx.SpinCtrl:
		return self.labeled(
			text,
			lambda parent: wx.SpinCtrl(parent, min=minimum, max=maximum, initial=initial),
		)

	def text(self, text: str, multiline: bool = False, password: bool = False) -> wx.TextCtrl:
		if multiline:
			return self.labeled(
				text,
				lambda parent: wx.TextCtrl(parent, style=wx.TE_MULTILINE, size=(-1, 80)),
			)
		style = wx.TE_PASSWORD if password else 0
		return self.labeled(text, lambda parent: wx.TextCtrl(parent, style=style))

	def check(self, text: str) -> wx.CheckBox:
		box = wx.CheckBox(self.box, label=text)
		self.sizer.Add(box, 0, wx.ALL, 6)
		self._grid = None
		return box

	def info(self, text: str, wrap: int = 560) -> wx.StaticText:
		label = wx.StaticText(self.box, label=text)
		label.Wrap(wrap)
		self.sizer.Add(label, 0, wx.EXPAND | wx.ALL, 6)
		self._grid = None
		return label

	def buttons(self, *specs) -> list:
		row = wx.BoxSizer(wx.HORIZONTAL)
		created = []
		for label, handler in specs:
			button = wx.Button(self.box, label=label)
			button.Bind(wx.EVT_BUTTON, handler)
			row.Add(button, 0, wx.RIGHT, 6)
			created.append(button)
		self.sizer.Add(row, 0, wx.ALL, 6)
		self._grid = None
		return created


class _BasePanel(SettingsPanel):
	plugin = None

	def makeSettings(self, settingsSizer):
		_PANELS.append(self)
		self.Bind(wx.EVT_WINDOW_DESTROY, self._onDestroyed)
		self._build(settingsSizer)
		self._loadFromConfig()

	def _onDestroyed(self, event) -> None:
		if event.GetEventObject() is self:
			try:
				_PANELS.remove(self)
			except ValueError:
				pass
		event.Skip()

	def _group(self, settingsSizer, title: str) -> _Group:
		return _Group(self, settingsSizer, title)

	def _applyPlugin(self) -> None:
		if self.plugin is not None:
			# applySettings logs and guards its own steps; this is the
			# last line of defence so applying can never take the
			# settings dialog down.
			try:
				self.plugin.applySettings()
			except Exception:
				from ..core.logging import getLogger

				getLogger("settings").warning(
					"applySettings raised", exc_info=True
				)

	@staticmethod
	def _setChoice(choice: wx.Choice, value) -> None:
		values = getattr(choice, "values", [])
		try:
			index = values.index(str(value))
		except ValueError:
			index = 0
		choice.SetSelection(index if values else wx.NOT_FOUND)

	@staticmethod
	def _choiceValue(choice: wx.Choice, default: str) -> str:
		index = choice.GetSelection()
		values = getattr(choice, "values", [])
		if index == wx.NOT_FOUND or index >= len(values):
			return default
		return values[index]

	@staticmethod
	def _listedChoiceValue(choice: wx.Choice, values: list[str], default: str) -> str:
		index = choice.GetSelection()
		if index == wx.NOT_FOUND or not (0 <= index < len(values)):
			return default
		return values[index]


# ---------------------------------------------------------------------------
# Basic category
# ---------------------------------------------------------------------------


class AccessCriptionSettingsPanel(_BasePanel):
	title = _("AccessCription")

	def _build(self, settingsSizer) -> None:
		models = self._group(settingsSizer, _("Modelos offline"))
		models.info(
			_(
				"Tudo roda neste computador, sem enviar nada para a internet. "
				"Baixe os modelos uma vez para usar o AccessCription."
			)
		)
		self.whisperChoice = models.plainChoice(_("Modelo de ditado:"))
		self._whisperValues: list[str] = []
		self.describeModelChoice = models.plainChoice(_("Modelo de descrição:"))
		self._describeModelValues: list[str] = []
		self.processingChoice = models.choice(
			_("Processamento dos modelos:"),
			["auto", "cpu", "gpu"],
			[
				_("Automático (recomendado)"),
				_("Somente processador (CPU)"),
				_("Placa de vídeo (GPU)"),
			],
		)
		models.info(
			_(
				"Automático usa o processador, que foi o mais rápido nos testes "
				"com placa de vídeo integrada. Escolha Placa de vídeo só se o "
				"computador tiver uma placa dedicada; nesse caso baixe também o "
				"motor Vulkan em Baixar e gerenciar modelos. Se a placa não "
				"funcionar, o AccessCription volta sozinho para o processador."
			)
		)
		(self.runtimeButton,) = models.buttons(
			(_("&Baixar e gerenciar modelos…"), self._onManageRuntime),
		)

		describe = self._group(settingsSizer, _("Descrição"))
		self.describePrompt = describe.text(
			_("Prompt de descrição (como você quer as descrições):"),
			multiline=True,
		)
		describe.info(
			_(
				"Este texto é a instrução enviada ao modelo ao descrever. "
				"Apague tudo e salve para voltar ao prompt padrão. "
				"A marca {language} é trocada pelo idioma da resposta."
			)
		)

		dictate = self._group(settingsSizer, _("Ditado"))
		self.dictateLanguage = dictate.choice(
			_("Idioma do ditado:"),
			[code for code, _name in _DICTATE_LANGUAGES],
			[name for _code, name in _DICTATE_LANGUAGES],
		)
		self.dictateMode = dictate.choice(
			_("Depois de ditar:"),
			["review", "insert", "clipboard"],
			[
				_("Mostrar o texto para revisar antes de inserir"),
				_("Inserir direto no campo"),
				_("Somente copiar para a área de transferência"),
			],
		)

		self.dictateCleanup = dictate.choice(
			_("Limpeza do texto ditado:"),
			["off", "punctuation", "full"],
			[_("Sem limpeza"), _("Somente pontuação"), _("Limpeza completa")],
		)
		dictate.info(
			_(
				"A limpeza só corrige: sem limpeza, somente pontuação "
				"ou limpeza completa, que também corrige palavras "
				"claramente transcritas erradas. Para mudar o tom do "
				"texto, use Reescrever e escolha o modo na janela que "
				"abre: corrigir, formal, casual, resumida, detalhada, "
				"técnica, descontraída ou instrução livre."
			)
		)
		self.dictatePunctuation = dictate.check(
			_("Aceitar comandos de pontuação falados (vírgula, ponto, nova linha…)"),
		)
		self.dictateVocabulary = dictate.text(
			_("Vocabulário do ditado (nomes próprios, separados por vírgula):"),
		)

		translateValues, translateLabels = translateTask.languageOptions(self._promptLocale())
		self.dictateTranslateTarget = dictate.choice(
			_("Idioma de destino do ditado traduzido:"),
			translateValues,
			translateLabels,
		)

		translate = self._group(settingsSizer, _("Tradução"))
		sourceValues, sourceLabels = translateTask.languageOptions(
			self._promptLocale(), includeAuto=True
		)
		self.translateSource = translate.choice(
			_("Idioma de origem da tradução:"),
			sourceValues,
			sourceLabels,
		)
		self.translateTarget = translate.choice(
			_("Idioma de destino da tradução:"),
			translateValues,
			translateLabels,
		)
		translate.info(
			_(
				"Local, a tradução roda neste computador, com o mesmo "
				"modelo da descrição. Online, ela usa o Microsoft "
				"Translator, sem chave; a escolha fica no grupo Modelos "
				"online. Os comandos de ditar e traduzir e de traduzir "
				"texto podem receber atalhos em Gestos de entrada."
			)
		)

		online = self._group(settingsSizer, _("Modelos online"))
		self.onlineEnabledCheck = online.check(_("Permitir modelos online"))
		online.info(
			_(
				"Desligado, tudo roda neste computador e nada sai daqui. "
				"Ligado, cada função abaixo pode rodar online: o ditado "
				"pelo Groq, a tradução pelo Microsoft Translator (sem "
				"chave), a descrição e as perguntas pela Gemini e a "
				"limpeza do ditado e a reescrita pelo Groq, "
				"com a mesma chave do ditado. Só o conteúdo da função "
				"escolhida é enviado, e só quando você usa o comando. "
				"Sem internet ou com erro online, o AccessCription volta "
				"sozinho para o modelo local e avisa. As chaves ficam "
				"guardadas criptografadas neste computador, nunca em "
				"texto puro."
			)
		)
		localLabel = _("Neste computador (local)")
		self.onlineDictate = online.choice(
			_("Ditado:"),
			["local", "online"],
			[localLabel, _("Online (Groq)")],
		)
		self.onlineTranslate = online.choice(
			_("Tradução:"),
			["local", "online"],
			[localLabel, _("Online (Microsoft Translator, sem chave)")],
		)
		self.onlineDescribe = online.choice(
			_("Descrição e perguntas:"),
			["local", "online"],
			[localLabel, _("Online (Gemini)")],
		)
		self.onlineRewrite = online.choice(
			_("Reescrita:"),
			["local", "online"],
			[localLabel, _("Online (Groq)")],
		)
		self.onlineCleanup = online.choice(
			_("Limpeza do ditado:"),
			["local", "online"],
			[localLabel, _("Online (Groq)")],
		)
		self.onlineRetriesSpin = online.spin(
			_("Tentativas online em erro temporário:"),
			0,
			onlineCore.MAX_ONLINE_RETRIES,
			onlineCore.DEFAULT_ONLINE_RETRIES,
		)
		online.info(
			_(
				"Se o provedor online estiver sobrecarregado ou a "
				"conexão cair, a chamada é repetida esse número de "
				"vezes, esperando 5 segundos entre cada uma, antes "
				"de voltar para o modelo local. Zero volta para o "
				"local na hora. Chave recusada, limite de uso e "
				"modelo indisponível não são repetidos."
			)
		)
		# No model lists for Gemini or Groq text (1.2.0): fixed
		# sensible defaults, so nobody picks a model their account
		# cannot reach.  Whisper (dictation) keeps its two choices.
		self.geminiKeyText = online.text(
			_("Chave da Gemini:"), password=True
		)
		(self.geminiTestButton,) = online.buttons(
			(_("Testar chave da &Gemini"), lambda event: self._onTestKey("gemini")),
		)
		self.groqModelChoice = online.choice(
			_("Modelo do Groq (ditado):"),
			[modelId for modelId, _label in onlineCore.GROQ_MODELS],
			[label for _modelId, label in onlineCore.GROQ_MODELS],
		)
		self.groqKeyText = online.text(_("Chave do Groq:"), password=True)
		(self.groqTestButton,) = online.buttons(
			(_("Testar chave do &Groq"), lambda event: self._onTestKey("groq")),
		)
		online.info(
			_(
				"Apague o campo da chave e salve para remover a chave "
				"guardada. O botão de testar confere o formato e faz uma "
				"consulta leve ao provedor, sem enviar texto seu. Os "
				"modelos da Gemini e do Groq para limpeza e reescrita "
				"são escolhidos automaticamente pelo AccessCription."
			)
		)

		results = self._group(settingsSizer, _("Resultados"))
		self.speakCheck = results.check(_("Falar os resultados"))
		self.showPanelCheck = results.check(_("Mostrar janela com o resultado"))
		self.copyResultCheck = results.check(
			_("Copiar o resultado para a área de transferência")
		)
		self.progressBeepCheck = results.check(_("Bipar enquanto trabalha"))
		results.info(
			_(
				"Vale para descrição, tradução, reescrita e pergunta. "
				"Se falar e mostrar estiverem desligados, o resultado é "
				"copiado para a área de transferência para não se perder. "
				"Ao descrever uma imagem copiada, copiar o resultado "
				"substitui a imagem na área de transferência. "
				"Bipar enquanto trabalha emite um bipe curto a cada "
				"2 segundos enquanto uma tarefa roda, para saber que ela "
				"não travou; tarefas rápidas não bipam."
			)
		)

		system = self._group(settingsSizer, _("Sistema"))
		self.showWhatsNewCheck = system.check(
			_("Mostrar novidades ao atualizar")
		)
		self.historyCheck = system.check(
			_("Salvar histórico neste computador")
		)
		(self.whatsNewButton,) = system.buttons(
			(_("&Ler as novidades"), self._onWhatsNew),
		)
		self.logLevelChoice = system.choice(
			_("Nível de detalhe do log:"),
			["debug", "info", "warning", "error"],
			["debug", "info", "warning", "error"],
		)
		self.dataPathLabel = system.info("")
		self.openDataButton, self.openLogButton, self.resetButton = system.buttons(
			(_("Abrir &pasta de dados"), self._onOpenData),
			(_("Abrir &log"), self._onOpenLog),
			(_("&Restaurar padrões"), self._onReset),
		)

	# -- data ------------------------------------------------------------

	def _reloadWhisperModels(self) -> None:
		# Only installed models are listed, plus automatic.  A configured
		# model that is not installed shows as automatic; saving then stores
		# automatic, which resolves to the recommended default at run time.
		runtime = getattr(self.plugin, "localRuntime", None) if self.plugin is not None else None
		chosen = str(addonConfig.getValue(("local", "whisperModel"), "") or "")
		assets = [
			asset
			for asset in _selectableModels((catalog.KIND_STT,))
			if runtime is not None and runtime.installed(asset)
		]
		labels = [_("Automático (recomendado)")]
		for asset in assets:
			label = asset.name
			if asset.id == "whisper-small":
				label += " — " + _("mais preciso, recomendado para português")
			labels.append(label)
		self._whisperValues = [""] + [asset.id for asset in assets]
		self.whisperChoice.Set(labels)
		try:
			index = self._whisperValues.index(chosen)
		except ValueError:
			index = 0
		self.whisperChoice.SetSelection(index)

	def _reloadDescribeModels(self) -> None:
		# Same rule as dictation: installed models only, plus automatic.
		runtime = getattr(self.plugin, "localRuntime", None) if self.plugin is not None else None
		chosen = str(addonConfig.getValue(("local", "textModel"), "") or "")
		assets = [
			asset
			for asset in _selectableModels((catalog.KIND_VISION, catalog.KIND_TEXT))
			if runtime is not None and runtime.installed(asset)
		]
		labels = [_("Automático (recomendado)")] + [asset.name for asset in assets]
		self._describeModelValues = [""] + [asset.id for asset in assets]
		self.describeModelChoice.Set(labels)
		try:
			index = self._describeModelValues.index(chosen)
		except ValueError:
			index = 0
		self.describeModelChoice.SetSelection(index)

	def _promptLocale(self) -> str:
		language = str(addonConfig.getValue(("language",), "auto") or "auto")
		return promptTasks.resolvePromptLocale(None if language == "auto" else language)

	def _addonDir(self) -> str:
		# ui/settings.py -> accesscription package folder, where prompts/ lives.
		return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

	def _loadDescribePrompt(self) -> None:
		dataDir = getattr(self.plugin, "dataDir", "") if self.plugin is not None else ""
		text = promptTasks.loadPrompt(
			"describe", self._promptLocale(), self._addonDir(), dataDir or None
		)
		self.describePrompt.SetValue(text)

	def _saveDescribePrompt(self, capturedText=None) -> None:
		dataDir = getattr(self.plugin, "dataDir", "") if self.plugin is not None else ""
		if not dataDir:
			return
		locale = self._promptLocale()
		text = (
			self.describePrompt.GetValue().strip()
			if capturedText is None
			else capturedText.strip()
		)
		builtin = promptTasks.loadPrompt("describe", locale, self._addonDir(), None).strip()
		if not text or text == builtin:
			promptTasks.resetOverride("describe", locale, dataDir)
		else:
			promptTasks.saveOverride("describe", locale, self._addonDir(), dataDir, text + "\n")

	def _reloadDictateLanguages(self) -> None:
		current = str(addonConfig.getValue(("tasks", "dictate", "language"), "pt") or "pt").strip() or "pt"
		values = [code for code, _name in _DICTATE_LANGUAGES]
		labels = [name for _code, name in _DICTATE_LANGUAGES]
		if current not in values:
			values.append(current)
			labels.append(current)
		self.dictateLanguage.setOptions(values, labels)
		self._setChoice(self.dictateLanguage, current)

	def _secretStore(self):
		store = getattr(self.plugin, "secretStore", None) if self.plugin is not None else None
		if store is not None:
			return store
		dataDir = getattr(self.plugin, "dataDir", "") if self.plugin is not None else ""
		return SecretStore(dataDir) if dataDir else None

	def _loadOnline(self) -> None:
		self.onlineEnabledCheck.SetValue(
			bool(addonConfig.getValue(("online", "enabled"), False))
		)
		for control, function in (
			(self.onlineDictate, "dictate"),
			(self.onlineTranslate, "translate"),
			(self.onlineDescribe, "describe"),
			(self.onlineRewrite, "rewrite"),
			(self.onlineCleanup, "cleanup"),
		):
			self._setChoice(
				control,
				onlineCore.resolveChoice(
					addonConfig.getValue(("online", function), "local")
				),
			)
		self._setChoice(
			self.groqModelChoice,
			addonConfig.getValue(("online", "groqModel"), onlineCore.DEFAULT_GROQ_MODEL),
		)
		self.onlineRetriesSpin.SetValue(
			onlineCore.resolveOnlineRetries(
				addonConfig.getValue(
					("online", "retries"), onlineCore.DEFAULT_ONLINE_RETRIES
				)
			)
		)
		# Keys are decrypted off the NVDA thread: opening settings
		# must never wait on DPAPI or disk.  The fields start empty
		# and are filled when the read lands, unless the user has
		# already typed something.  What was loaded is remembered so
		# saving can tell "unchanged" from "cleared on purpose" and
		# never silently delete a stored key that did not decrypt.
		self._loadedKeys = {"gemini": "", "groq": ""}
		self.geminiKeyText.SetValue("")
		self.groqKeyText.SetValue("")
		store = self._secretStore()
		if store is None:
			return

		def readKeys() -> None:
			keys = {}
			for provider in ("gemini", "groq"):
				try:
					keys[provider] = store.get(provider)
				except Exception:
					keys[provider] = ""
			wx.CallAfter(fillKeys, keys)

		def fillKeys(keys) -> None:
			for provider, control in (
				("gemini", self.geminiKeyText),
				("groq", self.groqKeyText),
			):
				try:
					if not control.GetValue():
						control.SetValue(keys.get(provider, ""))
						self._loadedKeys[provider] = keys.get(provider, "")
				except Exception:
					pass

		threading.Thread(
			target=readKeys, name="accesscription-load-keys", daemon=True
		).start()

	def _saveOnline(self) -> None:
		addonConfig.setValue(
			("online", "enabled"), bool(self.onlineEnabledCheck.GetValue())
		)
		for control, function in (
			(self.onlineDictate, "dictate"),
			(self.onlineTranslate, "translate"),
			(self.onlineDescribe, "describe"),
			(self.onlineRewrite, "rewrite"),
			(self.onlineCleanup, "cleanup"),
		):
			addonConfig.setValue(
				("online", function), self._choiceValue(control, "local")
			)
		# Fixed models since 1.2.0: saving migrates any old choice.
		addonConfig.setValue(
			("online", "geminiModel"), onlineCore.DEFAULT_GEMINI_MODEL
		)
		addonConfig.setValue(
			("online", "groqModel"),
			self._choiceValue(self.groqModelChoice, onlineCore.DEFAULT_GROQ_MODEL),
		)
		addonConfig.setValue(
			("online", "groqTextModel"), onlineCore.DEFAULT_GROQ_TEXT_MODEL
		)
		addonConfig.setValue(
			("online", "retries"),
			onlineCore.resolveOnlineRetries(self.onlineRetriesSpin.GetValue()),
		)
		# The keys themselves are written by _saveKeys, off the NVDA
		# thread; here we only capture what the fields hold.
		self._pendingKeys = {
			"gemini": self.geminiKeyText.GetValue(),
			"groq": self.groqKeyText.GetValue(),
		}

	def _saveKeys(self) -> None:
		"""Write changed keys (background thread; DPAPI + disk IO).

		A field left exactly as loaded is not rewritten.  In
		particular, an empty field whose stored key could not be
		decrypted does NOT delete that stored entry; only clearing
		a key that was actually shown removes it.
		"""
		store = self._secretStore()
		if store is None:
			return
		pending = getattr(self, "_pendingKeys", {})
		loaded = getattr(self, "_loadedKeys", {})
		for provider in ("gemini", "groq"):
			value = pending.get(provider, "")
			if value.strip() == str(loaded.get(provider, "")).strip():
				continue
			store.set(provider, value)

	def _onTestKey(self, provider: str) -> None:
		keyText = self.geminiKeyText if provider == "gemini" else self.groqKeyText
		button = self.geminiTestButton if provider == "gemini" else self.groqTestButton
		key = keyText.GetValue().strip()
		name = "Gemini" if provider == "gemini" else "Groq"
		button.Disable()

		def work() -> None:
			status, _detail = onlineCore.testKey(provider, key)
			wx.CallAfter(done, status)

		def done(status: str) -> None:
			button.Enable()
			messages = {
				"ok": _("A chave do {name} funciona.").format(name=name),
				"empty": _("Cole a chave primeiro, depois teste."),
				"format": _(
					"Essa chave não tem o formato esperado. Confira se "
					"copiou a chave inteira, sem espaços."
				),
				"invalid": _(
					"O provedor recusou essa chave. Confira se ela está "
					"certa e ativa na sua conta."
				),
				"quota": _(
					"A chave foi aceita, mas o provedor respondeu que a "
					"cota ou o limite de uso foi atingido. Espere um "
					"pouco ou confira os limites da sua conta."
				),
				"network": _(
					"Não deu para falar com o provedor agora. Confira a "
					"internet e teste de novo."
				),
			}
			wx.MessageBox(
				messages.get(status, messages["network"]),
				_("Testar chave"),
				wx.OK | wx.ICON_INFORMATION,
				self,
			)

		threading.Thread(
			target=work, name=f"accesscription-test-{provider}", daemon=True
		).start()

	def _loadFromConfig(self) -> None:
		self._reloadDictateLanguages()
		self._reloadWhisperModels()
		self._reloadDescribeModels()
		self._loadDescribePrompt()
		self.speakCheck.SetValue(bool(addonConfig.getValue(("speakResults",), True)))
		self.showPanelCheck.SetValue(
			bool(addonConfig.getValue(("showResultPanel",), True))
		)
		self.copyResultCheck.SetValue(
			bool(addonConfig.getValue(("copyResultToClipboard",), False))
		)
		self.progressBeepCheck.SetValue(
			bool(addonConfig.getValue(("progressBeep",), True))
		)
		self.showWhatsNewCheck.SetValue(
			bool(addonConfig.getValue(("showWhatsNew",), True))
		)
		self.historyCheck.SetValue(
			bool(addonConfig.getValue(("history",), True))
		)
		self._setChoice(self.dictateMode, addonConfig.getValue(("tasks", "dictate", "mode"), "review"))
		self._setChoice(self.dictateCleanup, addonConfig.getValue(("tasks", "dictate", "cleanup"), "off"))
		self.dictatePunctuation.SetValue(
			bool(addonConfig.getValue(("tasks", "dictate", "punctuation"), True))
		)
		self.dictateVocabulary.SetValue(addonConfig.effectiveVocabulary(addonConfig.getValue(("audio", "vocabulary_pt"), "")))
		self._setChoice(self.processingChoice, addonConfig.getValue(("local", "processing"), "auto"))
		self._setChoice(
			self.dictateTranslateTarget,
			translateTask.resolveLanguage(
				addonConfig.getValue(("tasks", "dictate", "translateTarget"), "en"), default="en"
			),
		)
		self._setChoice(
			self.translateSource,
			translateTask.resolveLanguage(
				addonConfig.getValue(("tasks", "translate", "sourceLanguage"), "auto"),
				allowAuto=True,
				default="auto",
			),
		)
		self._setChoice(
			self.translateTarget,
			translateTask.resolveLanguage(
				addonConfig.getValue(("tasks", "translate", "targetLanguage"), "pt"), default="pt"
			),
		)
		self._loadOnline()
		self._setChoice(self.logLevelChoice, addonConfig.getValue(("logLevel",), "info"))
		dataDir = getattr(self.plugin, "dataDir", "") if self.plugin is not None else ""
		self.dataPathLabel.SetLabel(_("Pasta de dados: {path}").format(path=dataDir or "—"))
		self.dataPathLabel.Wrap(560)
		self.Layout()

	# -- events ----------------------------------------------------------

	def _onWhatsNew(self, event) -> None:
		if self.plugin is None:
			return
		self.plugin.showWhatsNew()

	def _onManageRuntime(self, event) -> None:
		if self.plugin is None:
			return
		self.plugin.openRuntimeDialog(parent=self)
		self._reloadWhisperModels()
		self._reloadDescribeModels()


	def _onOpenData(self, event) -> None:
		if self.plugin is None:
			return
		try:
			os.startfile(self.plugin.dataDir)
		except Exception:
			wx.MessageBox(
				_("Não foi possível abrir a pasta: {path}").format(path=self.plugin.dataDir),
				_("Pasta de dados"),
				wx.OK | wx.ICON_ERROR,
				self,
			)

	def _onOpenLog(self, event) -> None:
		if self.plugin is None:
			return
		path = logPath(self.plugin.dataDir)
		if not os.path.isfile(path):
			wx.MessageBox(
				_("O log ainda não existe nesta sessão."),
				_("Log"),
				wx.OK | wx.ICON_INFORMATION,
				self,
			)
			return
		try:
			os.startfile(path)
		except Exception:
			wx.MessageBox(
				_("Não foi possível abrir o log: {path}").format(path=path),
				_("Log"),
				wx.OK | wx.ICON_ERROR,
				self,
			)

	def _onReset(self, event) -> None:
		if wx.MessageBox(
			_("Restaurar as configurações do AccessCription para os padrões? Os modelos baixados e o histórico não serão apagados."),
			_("Restaurar padrões"),
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
			self,
		) != wx.YES:
			return
		addonConfig.resetDefaults()
		for panel in list(_PANELS):
			try:
				panel._loadFromConfig()
			except Exception:
				try:
					_PANELS.remove(panel)
				except ValueError:
					pass

	# -- save ------------------------------------------------------------

	def _saveConfigValues(self):
		addonConfig.setValue(("speakResults",), bool(self.speakCheck.GetValue()))
		addonConfig.setValue(
			("showResultPanel",), bool(self.showPanelCheck.GetValue())
		)
		addonConfig.setValue(
			("copyResultToClipboard",), bool(self.copyResultCheck.GetValue())
		)
		addonConfig.setValue(
			("progressBeep",), bool(self.progressBeepCheck.GetValue())
		)
		addonConfig.setValue(
			("showWhatsNew",), bool(self.showWhatsNewCheck.GetValue())
		)
		addonConfig.setValue(
			("history",), bool(self.historyCheck.GetValue())
		)
		addonConfig.setValue(
			("tasks", "dictate", "language"),
			self._choiceValue(self.dictateLanguage, "pt") or "pt",
		)
		# "" means automatic, like the description model below.
		addonConfig.setValue(
			("local", "whisperModel"),
			self._listedChoiceValue(self.whisperChoice, self._whisperValues, ""),
		)
		addonConfig.setValue(
			("local", "processing"), self._choiceValue(self.processingChoice, "auto")
		)
		addonConfig.setValue(
			("tasks", "dictate", "translateTarget"),
			self._choiceValue(self.dictateTranslateTarget, "en"),
		)
		addonConfig.setValue(
			("tasks", "translate", "sourceLanguage"),
			self._choiceValue(self.translateSource, "auto"),
		)
		addonConfig.setValue(
			("tasks", "translate", "targetLanguage"),
			self._choiceValue(self.translateTarget, "pt"),
		)
		# "" means automatic; keep the stored value empty so the runtime picks
		# the recommended vision model.  An explicit old choice is preserved.
		addonConfig.setValue(
			("local", "textModel"),
			self._listedChoiceValue(self.describeModelChoice, self._describeModelValues, ""),
		)
		addonConfig.setValue(("tasks", "dictate", "mode"), self._choiceValue(self.dictateMode, "review"))
		addonConfig.setValue(("tasks", "dictate", "cleanup"), self._choiceValue(self.dictateCleanup, "off"))
		addonConfig.setValue(
			("tasks", "dictate", "punctuation"), bool(self.dictatePunctuation.GetValue())
		)
		addonConfig.setValue(("audio", "vocabulary_pt"), self.dictateVocabulary.GetValue().strip())
		addonConfig.setValue(("logLevel",), self._choiceValue(self.logLevelChoice, "info"))
		self._saveOnline()

	def onSave(self):
		# Applying settings runs inside NVDA's settings dialog on its
		# main thread: nothing here may raise into the dialog or block
		# speech.  Config values are captured and written in guarded
		# steps; the file work (encrypted keys, prompt override) runs
		# on a background thread and only reports back if it fails.
		promptText = ""
		try:
			promptText = self.describePrompt.GetValue()
		except Exception:
			pass
		failed = runSteps(
			[
				("config values", self._saveConfigValues),
				("apply to plugin", self._applyPlugin),
			]
		)
		if failed:
			self._warnSaveFailed()

		def background() -> None:
			failedBg = runSteps(
				[
					("api keys", self._saveKeys),
					(
						"describe prompt",
						lambda: self._saveDescribePrompt(promptText),
					),
				],
				label="apply settings (background)",
			)
			if failedBg:
				wx.CallAfter(self._warnSaveFailed)

		threading.Thread(
			target=background, name="accesscription-save-settings", daemon=True
		).start()

	def _warnSaveFailed(self) -> None:
		try:
			wx.MessageBox(
				_(
					"Algumas configurações do AccessCription não puderam "
					"ser salvas. O restante foi aplicado normalmente. "
					"Detalhes foram registrados no log do complemento."
				),
				_("AccessCription"),
				wx.OK | wx.ICON_WARNING,
			)
		except Exception:
			pass
