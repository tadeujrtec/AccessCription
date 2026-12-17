# -*- coding: UTF-8 -*-
"""Rewrite mode dialog: choose how to rewrite before rewriting (1.0.9).

Style lives in rewrite now, not in dictation.  The dialog is a plain
accessible list of modes plus a free-instruction field, opened by
every rewrite entry point (palette, gesture, menu) before the task
starts, so cancelling costs nothing and no task is left running.
"""

from __future__ import annotations

import wx

from ..core.i18n import _
from ..tasks import rewrite as rewriteTask

__all__ = ["RewriteModeDialog"]


class RewriteModeDialog(wx.Dialog):
	"""Mode list + free instruction; ``mode``/``instruction`` after OK."""

	def __init__(self, parent, *, locale: str = "pt", initialMode: str = "correct"):
		super().__init__(
			parent,
			title=_("AccessCription — Reescrever"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.mode = rewriteTask.resolveMode(initialMode)
		self.instruction = ""
		self._modes = list(rewriteTask.MODE_ORDER)
		labels = rewriteTask.MODE_LABELS.get(locale, rewriteTask.MODE_LABELS["en"])

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		modeLabel = wx.StaticText(panel, label=_("Como reescrever:"))
		root.Add(modeLabel, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.modeList = wx.ListBox(
			panel,
			choices=[labels.get(mode, mode) for mode in self._modes],
			style=wx.LB_SINGLE,
		)
		self.modeList.SetName(_("Modo de reescrita"))
		if self.mode in self._modes:
			self.modeList.SetSelection(self._modes.index(self.mode))
		root.Add(self.modeList, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		instructionLabel = wx.StaticText(
			panel,
			label=_("Instrução livre (só para o modo Instrução livre):"),
		)
		root.Add(instructionLabel, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.instructionCtrl = wx.TextCtrl(panel, style=wx.TE_PROCESS_ENTER)
		self.instructionCtrl.SetName(_("Instrução livre"))
		root.Add(self.instructionCtrl, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		hint = wx.StaticText(
			panel,
			label=_("Setas escolhem o modo; Enter reescreve; Esc cancela."),
		)
		hint.Wrap(480)
		root.Add(hint, 0, wx.EXPAND | wx.ALL, 8)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		self.okButton = wx.Button(panel, wx.ID_OK, label=_("&Reescrever"))
		self.cancelButton = wx.Button(panel, wx.ID_CANCEL, label=_("&Cancelar"))
		buttons.Add(self.okButton, 0, wx.RIGHT, 6)
		buttons.AddStretchSpacer(1)
		buttons.Add(self.cancelButton, 0)
		root.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)

		panel.SetSizer(root)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((420, 380))
		self.SetSize((520, 460))

		self.okButton.Bind(wx.EVT_BUTTON, self._onOk)
		self.cancelButton.Bind(wx.EVT_BUTTON, self._onCancel)
		self.modeList.Bind(wx.EVT_LISTBOX_DCLICK, self._onOk)
		self.instructionCtrl.Bind(wx.EVT_TEXT_ENTER, self._onOk)
		self.Bind(wx.EVT_CLOSE, self._onCancel)
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)

	def present(self) -> int:
		"""Shows modally; focus lands on the mode list once visible.

		Setting focus in __init__, before the dialog is shown, is
		unreliable; the image-question dialog defers it the same way.
		"""
		wx.CallAfter(self.modeList.SetFocus)
		return self.ShowModal()

	def _onCharHook(self, event) -> None:
		if event.GetKeyCode() == wx.WXK_ESCAPE:
			self._onCancel(event)
			return
		event.Skip()

	def _onOk(self, event) -> None:
		index = self.modeList.GetSelection()
		if index != wx.NOT_FOUND and 0 <= index < len(self._modes):
			self.mode = self._modes[index]
		self.instruction = self.instructionCtrl.GetValue().strip()
		if self.instruction and self.mode != "custom":
			# Typed words win: a free instruction means custom mode.
			self.mode = "custom"
		self.EndModal(wx.ID_OK)

	def _onCancel(self, event) -> None:
		self.EndModal(wx.ID_CANCEL)
