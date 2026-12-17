# -*- coding: UTF-8 -*-
"""Review dialog shown after a dictation is transcribed."""

from __future__ import annotations

import wx

from ..core.i18n import _
from .speech import message
from .insert import copyText

__all__ = ["DictateDialog", "DictateResult"]


class DictateResult:
	INSERT = "insert"
	COPY = "copy"
	CANCEL = "cancel"


class DictateDialog(wx.Dialog):
	"""Editable transcript with Enter to insert and Esc to cancel."""

	def __init__(self, parent, text: str, *, status: str = "", targetFocus=None):
		super().__init__(
			parent,
			title=_("AccessCription — Ditado"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.choice = DictateResult.CANCEL
		self.targetFocus = targetFocus
		self._alive = True

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		self.statusLabel = wx.StaticText(panel, label=status or "")
		self.statusLabel.Wrap(620)
		root.Add(self.statusLabel, 0, wx.EXPAND | wx.ALL, 8)

		hint = wx.StaticText(
			panel,
			label=_(
				"Revise o texto. Enter insere no campo anterior; Shift+Enter cria uma nova linha; Esc cancela."
			),
		)
		hint.Wrap(620)
		root.Add(hint, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

		self.textCtrl = wx.TextCtrl(
			panel,
			value=text or "",
			style=wx.TE_MULTILINE | wx.TE_PROCESS_ENTER | wx.TE_PROCESS_TAB,
		)
		self.textCtrl.SetName(_("Texto ditado"))
		root.Add(self.textCtrl, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		self.insertButton = wx.Button(panel, label=_("&Inserir"))
		self.copyButton = wx.Button(panel, label=_("&Copiar"))
		self.cancelButton = wx.Button(panel, label=_("&Cancelar"))
		buttons.Add(self.insertButton, 0, wx.RIGHT, 6)
		buttons.Add(self.copyButton, 0, wx.RIGHT, 6)
		buttons.AddStretchSpacer(1)
		buttons.Add(self.cancelButton, 0)
		root.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)

		panel.SetSizer(root)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((540, 340))
		self.SetSize((700, 480))

		self.insertButton.Bind(wx.EVT_BUTTON, self._onInsert)
		self.copyButton.Bind(wx.EVT_BUTTON, self._onCopy)
		self.cancelButton.Bind(wx.EVT_BUTTON, self._onCancel)
		self.textCtrl.Bind(wx.EVT_KEY_DOWN, self._onKey)
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self.Bind(wx.EVT_CLOSE, lambda event: self._onCancel(event))

		self.textCtrl.SetInsertionPointEnd()
		self.textCtrl.SetFocus()

	@property
	def text(self) -> str:
		return self.textCtrl.GetValue()

	def _onInsert(self, event) -> None:
		self.choice = DictateResult.INSERT
		self._alive = False
		self.EndModal(wx.ID_OK)

	def _onCopy(self, event) -> None:
		if copyText(self.text):
			try:
				message(_("Texto copiado"))
			except Exception:
				pass

	def _onCancel(self, event) -> None:
		self.choice = DictateResult.CANCEL
		self._alive = False
		self.EndModal(wx.ID_CANCEL)

	def _onKey(self, event) -> None:
		code = event.GetKeyCode()
		if code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and not event.ShiftDown():
			self._onInsert(event)
			return
		if code == wx.WXK_ESCAPE:
			self._onCancel(event)
			return
		event.Skip()

	def _onCharHook(self, event) -> None:
		code = event.GetKeyCode()
		if code == wx.WXK_ESCAPE:
			self._onCancel(event)
			return
		if event.AltDown():
			if code == ord("I"):
				self._onInsert(event)
				return
			if code == ord("C"):
				self._onCopy(event)
				return
		event.Skip()

	def destroy(self) -> None:
		self._alive = False
		try:
			self.Destroy()
		except Exception:
			pass
