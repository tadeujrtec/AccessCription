# -*- coding: UTF-8 -*-
"""Preview dialog shown before rewriting text in place."""

from __future__ import annotations

import wx

from ..core.i18n import _

__all__ = ["RewriteDialog", "RewriteResult"]


class RewriteResult:
	REPLACE = "replace"
	COPY = "copy"
	CANCEL = "cancel"


class RewriteDialog(wx.Dialog):
	"""Shows the original and the rewritten text side by side."""

	def __init__(self, parent, original: str, rewritten: str, *, status: str = ""):
		super().__init__(
			parent,
			title=_("AccessCription — Reescrever"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.choice = RewriteResult.CANCEL
		self._alive = True

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		self.statusLabel = wx.StaticText(panel, label=status or "")
		self.statusLabel.Wrap(680)
		root.Add(self.statusLabel, 0, wx.EXPAND | wx.ALL, 8)

		originalLabel = wx.StaticText(panel, label=_("Texto original:"))
		root.Add(originalLabel, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.originalCtrl = wx.TextCtrl(
			panel,
			value=original or "",
			style=wx.TE_MULTILINE | wx.TE_READONLY,
		)
		self.originalCtrl.SetName(_("Texto original"))
		root.Add(self.originalCtrl, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		rewrittenLabel = wx.StaticText(panel, label=_("Texto reescrito (editável):"))
		root.Add(rewrittenLabel, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.rewrittenCtrl = wx.TextCtrl(
			panel,
			value=rewritten or "",
			style=wx.TE_MULTILINE | wx.TE_PROCESS_ENTER | wx.TE_PROCESS_TAB,
		)
		self.rewrittenCtrl.SetName(_("Texto reescrito"))
		root.Add(self.rewrittenCtrl, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		hint = wx.StaticText(
			panel,
			label=_("Ctrl+Enter substitui o texto original; Alt+C copia; Esc cancela."),
		)
		hint.Wrap(680)
		root.Add(hint, 0, wx.EXPAND | wx.ALL, 8)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		self.replaceButton = wx.Button(panel, label=_("&Substituir"))
		self.copyButton = wx.Button(panel, label=_("&Copiar"))
		self.cancelButton = wx.Button(panel, label=_("&Cancelar"))
		buttons.Add(self.replaceButton, 0, wx.RIGHT, 6)
		buttons.Add(self.copyButton, 0, wx.RIGHT, 6)
		buttons.AddStretchSpacer(1)
		buttons.Add(self.cancelButton, 0)
		root.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)

		panel.SetSizer(root)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((620, 480))
		self.SetSize((780, 620))

		self.replaceButton.Bind(wx.EVT_BUTTON, self._onReplace)
		self.copyButton.Bind(wx.EVT_BUTTON, self._onCopy)
		self.cancelButton.Bind(wx.EVT_BUTTON, self._onCancel)
		self.rewrittenCtrl.Bind(wx.EVT_KEY_DOWN, self._onKey)
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self.Bind(wx.EVT_CLOSE, lambda event: self._onCancel(event))

		self.rewrittenCtrl.SetInsertionPointEnd()
		self.rewrittenCtrl.SetFocus()

	@property
	def text(self) -> str:
		return self.rewrittenCtrl.GetValue()

	def _onReplace(self, event) -> None:
		self.choice = RewriteResult.REPLACE
		self._alive = False
		self.EndModal(wx.ID_OK)

	def _onCopy(self, event) -> None:
		self.choice = RewriteResult.COPY
		self._alive = False
		self.EndModal(wx.ID_OK)

	def _onCancel(self, event) -> None:
		self.choice = RewriteResult.CANCEL
		self._alive = False
		self.EndModal(wx.ID_CANCEL)

	def _onKey(self, event) -> None:
		code = event.GetKeyCode()
		if code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and event.ControlDown():
			self._onReplace(event)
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
			if code == ord("S"):
				self._onReplace(event)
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
