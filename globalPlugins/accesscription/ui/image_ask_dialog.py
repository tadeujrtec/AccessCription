# -*- coding: UTF-8 -*-
"""Dialog for follow-up questions about the last described image.

Modal and deliberately conversational (1.3.0, window fix 1.3.1): the
temporary history of this image (an accessible list, 1.4.0: each item
carries a short label and the full text, so arrowing through it reads
everything without pressing Enter; since 1.4.1 the initial description
is the first item of that same list, instead of a separate box, so it
can be re-read and is included when copying the conversation), the
question box, an optional
dictate button that fills the question by voice, and Ask/Close.
Enter (or Ask) sends the question and the window stays open: the
answer is appended to the history, spoken through the normal result
path, and the question box is cleared for the next question.  Only
Esc or the Close button closes it.  Errors are appended to the
history and spoken, without closing, keeping the question for a
retry.
"""

from __future__ import annotations

import wx

from ..core.i18n import _
from .insert import copyText
from .speech import message

__all__ = ["ImageAskDialog"]


class ImageAskDialog(wx.Dialog):
	def __init__(
		self,
		parent,
		description: str = "",
		turns: list | None = None,
		callbacks: dict | None = None,
	):
		super().__init__(
			parent,
			title=_("AccessCription — Perguntar sobre a última imagem"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.callbacks = callbacks or {}
		self.questionText = ""
		self._recording = False
		self._transcribing = False
		self._busy = False
		self._alive = True

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		historyLabel = wx.StaticText(
			panel, label=_("Descrição, perguntas e respostas:")
		)
		root.Add(historyLabel, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.historyCtrl = wx.ListBox(
			panel,
			choices=[],
			style=wx.LB_SINGLE | wx.LB_NEEDED_SB,
			size=(-1, 240),
		)
		self.historyCtrl.SetName(_("Descrição, perguntas e respostas"))
		root.Add(self.historyCtrl, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
		# 1.4.1: the initial description opens the history list, once,
		# with its own label and the full text, before any exchange
		# already made about this image.  Reopening the window with
		# previous turns therefore never duplicates it: the turns hold
		# only questions and answers, and the description is added
		# exactly here.  Copying the conversation includes it.
		self.description = str(description or "").strip()
		if self.description:
			self._appendHistoryItem(
				_("Descrição: {description}").format(
					description=self.description
				)
			)
		for turn in turns or []:
			self._appendExchangeText(
				str(turn.get("question", "")), str(turn.get("answer", ""))
			)

		questionLabel = wx.StaticText(
			panel, label=_("Sua pergunta sobre a imagem:")
		)
		root.Add(questionLabel, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.questionCtrl = wx.TextCtrl(
			panel,
			value="",
			style=wx.TE_MULTILINE | wx.TE_PROCESS_ENTER,
			size=(-1, 72),
		)
		self.questionCtrl.SetName(_("Sua pergunta sobre a imagem"))
		root.Add(self.questionCtrl, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		hint = wx.StaticText(
			panel,
			label=_(
				"Enter envia a pergunta e a janela continua aberta; "
				"Shift+Enter cria uma nova linha; Esc fecha."
			),
		)
		hint.Wrap(700)
		root.Add(hint, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		self.askButton = wx.Button(panel, label=_("&Perguntar"))
		self.dictateButton = wx.Button(panel, label=_("&Ditar a pergunta"))
		self.copyButton = wx.Button(panel, label=_("Copiar conversa"))
		self.closeButton = wx.Button(panel, label=_("&Fechar"))
		buttons.Add(self.askButton, 0, wx.RIGHT, 6)
		buttons.Add(self.dictateButton, 0, wx.RIGHT, 6)
		buttons.Add(self.copyButton, 0, wx.RIGHT, 6)
		buttons.AddStretchSpacer(1)
		buttons.Add(self.closeButton, 0)
		root.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)

		panel.SetSizer(root)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((560, 460))
		self.SetSize((720, 560))

		self.askButton.Bind(wx.EVT_BUTTON, self._onAsk)
		self.dictateButton.Bind(wx.EVT_BUTTON, self._onDictate)
		self.copyButton.Bind(wx.EVT_BUTTON, self._onCopy)
		self.closeButton.Bind(wx.EVT_BUTTON, self._onClose)
		self.questionCtrl.Bind(wx.EVT_KEY_DOWN, self._onQuestionKey)
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self.Bind(wx.EVT_CLOSE, self._onClose)

	# -- state used by the plugin ----------------------------------------

	@property
	def alive(self) -> bool:
		return self._alive

	@property
	def recording(self) -> bool:
		return self._recording

	@property
	def busy(self) -> bool:
		return self._busy

	def _refreshButtons(self) -> None:
		# 1.3.1: never disable the question box or the Ask button.
		# Disabling the focused control on Enter moved the focus and
		# NVDA announced it as if another window had opened; the
		# busy guard in _onAsk already refuses a second question.
		# Focus stays put and NVDA only says "Perguntando...".
		self.dictateButton.Enable(not self._transcribing and not self._busy)
		self.Layout()

	def setRecording(self, recording: bool) -> None:
		self._recording = bool(recording)
		self.dictateButton.SetLabel(
			_("&Parar a gravação") if self._recording else _("&Ditar a pergunta")
		)
		self._refreshButtons()

	def setTranscribing(self, transcribing: bool) -> None:
		self._transcribing = bool(transcribing)
		self._refreshButtons()

	def setBusy(self, busy: bool) -> None:
		"""While an answer is being generated the window stays open."""
		self._busy = bool(busy)
		self._refreshButtons()

	def setQuestion(self, text: str) -> None:
		self.questionCtrl.ChangeValue(text or "")
		self.questionCtrl.SetInsertionPointEnd()
		self.questionCtrl.SetFocus()

	def focusQuestion(self) -> None:
		if self._alive:
			self.questionCtrl.SetFocus()

	def _appendHistoryItem(self, text: str) -> None:
		# One list item per question, answer or notice, holding the
		# full text: arrowing to it reads it whole, no Enter needed.
		# The newest item is selected so it is easy to find, without
		# stealing focus from the question box.
		self.historyCtrl.Append(text)
		self.historyCtrl.SetSelection(self.historyCtrl.GetCount() - 1)

	def _appendExchangeText(self, question: str, answer: str) -> None:
		self._appendHistoryItem(_("Você: {question}").format(question=question))
		self._appendHistoryItem(_("Resposta: {answer}").format(answer=answer))

	def historyItems(self) -> list:
		return [
			self.historyCtrl.GetString(index)
			for index in range(self.historyCtrl.GetCount())
		]

	def conversationText(self) -> str:
		return "\n\n".join(self.historyItems())

	def appendExchange(self, question: str, answer: str) -> None:
		"""Records one answered question and clears the question box.

		The box stays enabled while waiting (1.3.1), so a next
		question typed in the meantime is kept, not erased.
		"""
		if not self._alive:
			return
		self._appendExchangeText(question, answer)
		if self.questionCtrl.GetValue().strip() == (question or "").strip():
			self.questionCtrl.ChangeValue("")
		self.questionText = ""

	def appendNotice(self, text: str) -> None:
		"""Records a warning/error in the history, without closing."""
		if not self._alive or not (text or "").strip():
			return
		self._appendHistoryItem(text.strip())

	def present(self) -> int:
		"""Shows the dialog modally; focus lands on the question box.

		Only ever called from the deferred show step in the plugin
		(wx.CallAfter), never inside the command script itself.
		"""
		wx.CallAfter(self.questionCtrl.SetFocus)
		return self.ShowModal()

	# -- events ----------------------------------------------------------

	def _onAsk(self, event=None) -> None:
		if self._recording or self._transcribing or self._busy:
			return
		question = self.questionCtrl.GetValue().strip()
		if not question:
			try:
				message(_("Digite uma pergunta."))
			except Exception:
				pass
			self.questionCtrl.SetFocus()
			return
		self.questionText = question
		callback = self.callbacks.get("onAsk")
		if callback is None:
			# No handler wired (should not happen): keep the old
			# behaviour of handing the question back to the caller.
			self._alive = False
			self.EndModal(wx.ID_OK)
			return
		self.setBusy(True)
		try:
			started = callback(question, self)
		except Exception:
			started = False
		if not started:
			self.setBusy(False)
			self.focusQuestion()
		# On success the plugin clears the busy state, appends the
		# exchange and refocuses the (now empty) question box; the
		# window never closes on Enter.

	def _onCopy(self, event=None) -> None:
		text = self.conversationText()
		if text and copyText(text):
			try:
				message(_("Conversa copiada"))
			except Exception:
				pass

	def _onDictate(self, event=None) -> None:
		if self._busy:
			return
		callback = self.callbacks.get("onDictateToggle")
		if callback is not None:
			callback(self)

	def _onClose(self, event=None) -> None:
		self._alive = False
		if self.IsModal():
			self.EndModal(wx.ID_CANCEL)
		else:
			self.Close()

	def _onCharHook(self, event) -> None:
		if event.GetKeyCode() == wx.WXK_ESCAPE:
			self._onClose()
			return
		event.Skip()

	def _onQuestionKey(self, event) -> None:
		code = event.GetKeyCode()
		if code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and not event.ShiftDown():
			self._onAsk()
			return
		event.Skip()
