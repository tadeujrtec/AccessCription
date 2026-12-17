# -*- coding: UTF-8 -*-
"""Conversation window for the Ask action."""

from __future__ import annotations

import wx

from ..core.i18n import _
from .speech import message
from .insert import copyText

__all__ = ["AskDialog"]


class AskDialog(wx.Dialog):
	"""Modeless conversation: question box, context toggles and transcript."""

	def __init__(self, parent, callbacks: dict | None = None):
		super().__init__(
			parent,
			title=_("AccessCription — Perguntar"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.callbacks = callbacks or {}
		self._busy = False
		self._answerStart = 0
		self._answerEnd = 0
		self._alive = True

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		self.statusLabel = wx.StaticText(panel, label="")
		self.statusLabel.Wrap(700)
		root.Add(self.statusLabel, 0, wx.EXPAND | wx.ALL, 8)

		self.transcript = wx.TextCtrl(
			panel,
			value="",
			style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2,
		)
		self.transcript.SetName(_("Conversa"))
		root.Add(self.transcript, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		contextBox = wx.StaticBoxSizer(wx.HORIZONTAL, panel, _("Contexto enviado"))
		self.selectionCheck = wx.CheckBox(panel, label=_("Seleção"))
		self.clipboardCheck = wx.CheckBox(panel, label=_("Área de transferência"))
		self.screenCheck = wx.CheckBox(panel, label=_("Tela e árvore de acessibilidade"))
		self.imageCheck = wx.CheckBox(panel, label=_("Imagem da tela"))
		self.selectionCheck.SetValue(True)
		for control in (
			self.selectionCheck,
			self.clipboardCheck,
			self.screenCheck,
			self.imageCheck,
		):
			contextBox.Add(control, 0, wx.ALL, 6)
		root.Add(contextBox, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

		questionLabel = wx.StaticText(panel, label=_("Sua pergunta:"))
		root.Add(questionLabel, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.questionCtrl = wx.TextCtrl(
			panel,
			value="",
			style=wx.TE_MULTILINE | wx.TE_PROCESS_ENTER,
			size=(-1, 72),
		)
		self.questionCtrl.SetName(_("Sua pergunta"))
		root.Add(self.questionCtrl, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		hint = wx.StaticText(
			panel,
			label=_("Enter envia a pergunta; Shift+Enter cria uma nova linha."),
		)
		hint.Wrap(700)
		root.Add(hint, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		self.askButton = wx.Button(panel, label=_("&Perguntar"))
		self.stopButton = wx.Button(panel, label=_("&Parar"))
		self.newButton = wx.Button(panel, label=_("&Nova conversa"))
		self.historyButton = wx.Button(panel, label=_("&Histórico…"))
		self.copyButton = wx.Button(panel, label=_("Copiar conversa"))
		self.closeButton = wx.Button(panel, label=_("&Fechar"))
		for button in (
			self.askButton,
			self.stopButton,
			self.newButton,
			self.historyButton,
			self.copyButton,
		):
			buttons.Add(button, 0, wx.RIGHT, 6)
		buttons.AddStretchSpacer(1)
		buttons.Add(self.closeButton, 0)
		root.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)

		panel.SetSizer(root)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((620, 500))
		self.SetSize((820, 640))

		self.askButton.Bind(wx.EVT_BUTTON, self._onAsk)
		self.stopButton.Bind(wx.EVT_BUTTON, self._onStop)
		self.newButton.Bind(wx.EVT_BUTTON, self._onNew)
		self.historyButton.Bind(wx.EVT_BUTTON, self._onHistory)
		self.copyButton.Bind(wx.EVT_BUTTON, self._onCopy)
		self.closeButton.Bind(wx.EVT_BUTTON, lambda event: self.Hide())
		self.questionCtrl.Bind(wx.EVT_KEY_DOWN, self._onQuestionKey)
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self.Bind(wx.EVT_CLOSE, self._onClose)
		self.setBusy(False)

	# -- state -----------------------------------------------------------

	@property
	def busy(self) -> bool:
		return self._busy

	def contextOptions(self) -> dict:
		return {
			"selection": bool(self.selectionCheck.GetValue()),
			"clipboard": bool(self.clipboardCheck.GetValue()),
			"screen": bool(self.screenCheck.GetValue()),
			"image": bool(self.imageCheck.GetValue()),
		}

	def setHistoryEnabled(self, enabled: bool) -> None:
		self.historyButton.Show(bool(enabled))
		self.Layout()

	def setBusy(self, busy: bool) -> None:
		self._busy = bool(busy)
		self.askButton.Enable(not self._busy)
		self.stopButton.Enable(self._busy)
		self.newButton.Enable(not self._busy)
		self.historyButton.Enable(not self._busy)
		for control in (
			self.selectionCheck,
			self.clipboardCheck,
			self.screenCheck,
			self.imageCheck,
		):
			control.Enable(not self._busy)
		self.Layout()

	def setStatus(self, text: str) -> None:
		self.statusLabel.SetLabel(text or "")
		self.Layout()

	def present(self) -> None:
		if not self.IsShown():
			self.Show()
		self.Raise()
		self.questionCtrl.SetFocus()

	# -- transcript ------------------------------------------------------

	def appendUser(self, question: str, detail: str = "") -> None:
		self._append(f"\n\nVocê: {question.strip()}")
		if detail:
			self._append(f"\n[{detail}]")

	def beginAnswer(self) -> None:
		self._append("\n\nAssistente: ")
		self._answerStart = self.transcript.GetLastPosition()
		self._answerEnd = self._answerStart

	def streamText(self, chunk: str) -> None:
		if not chunk:
			return
		self.transcript.AppendText(chunk)
		self._answerEnd = self.transcript.GetLastPosition()
		self.transcript.ShowPosition(self._answerEnd)

	def finishAnswer(self, text: str, status: str = "") -> None:
		text = (text or "").strip()
		if text:
			self.transcript.Replace(self._answerStart, self._answerEnd, text)
			self._answerEnd = self._answerStart + len(text)
			self.transcript.ShowPosition(self._answerEnd)
		self.setStatus(status)
		self.setBusy(False)

	def showError(self, message: str) -> None:
		text = _("Erro: {message}").format(message=message)
		self.transcript.Replace(self._answerStart, self._answerEnd, text)
		self._answerEnd = self._answerStart + len(text)
		self.setStatus(_("Falha ao responder."))
		self.setBusy(False)

	def clearConversation(self) -> None:
		self.transcript.ChangeValue("")
		self._answerStart = 0
		self._answerEnd = 0
		self.setStatus("")
		self.setBusy(False)

	def transcriptText(self) -> str:
		return self.transcript.GetValue()

	def question(self) -> str:
		return self.questionCtrl.GetValue().strip()

	def clearQuestion(self) -> None:
		self.questionCtrl.ChangeValue("")

	# -- events ----------------------------------------------------------

	def _append(self, text: str) -> None:
		self.transcript.AppendText(text)
		self.transcript.ShowPosition(self.transcript.GetLastPosition())

	def _callback(self, name: str):
		return self.callbacks.get(name)

	def _onAsk(self, event=None) -> None:
		if self._busy:
			return
		question = self.question()
		if not question:
			try:
				message(_("Digite uma pergunta."))
			except Exception:
				pass
			self.questionCtrl.SetFocus()
			return
		callback = self._callback("onAsk")
		if callback is None:
			return
		callback(question, self.contextOptions())

	def _onStop(self, event) -> None:
		callback = self._callback("onStop")
		if callback is not None:
			callback()

	def _onNew(self, event) -> None:
		callback = self._callback("onNew")
		if callback is not None:
			callback()
		else:
			self.clearConversation()

	def _onHistory(self, event) -> None:
		callback = self._callback("onHistory")
		if callback is not None:
			callback()

	def _onCopy(self, event) -> None:
		if copyText(self.transcript.GetValue()):
			try:
				message(_("Conversa copiada"))
			except Exception:
				pass

	def _onQuestionKey(self, event) -> None:
		code = event.GetKeyCode()
		if code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and not event.ShiftDown():
			self._onAsk()
			return
		event.Skip()

	def _onCharHook(self, event) -> None:
		code = event.GetKeyCode()
		if code == wx.WXK_ESCAPE:
			self.Hide()
			return
		event.Skip()

	def _onClose(self, event) -> None:
		self.Hide()

	def destroy(self) -> None:
		self._alive = False
		try:
			self.Destroy()
		except Exception:
			pass
