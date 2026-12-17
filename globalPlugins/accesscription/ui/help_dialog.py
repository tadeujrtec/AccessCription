# -*- coding: UTF-8 -*-
"""Help window: the help text as a list, one topic per item.

Same pattern as the what's-new window and the image-question history:
a labelled ListBox where each item holds the full paragraph, readable
whole with the up/down arrows, Esc or Close to leave.  Shown modally
by the caller only after the NVDA script has returned (wx.CallAfter
plus prePopup/postPopup in plugin.showHelp), never inside a script.
"""

from __future__ import annotations

import wx

from ..core.i18n import _

__all__ = ["HelpDialog", "helpItems"]


def helpItems(text: str) -> list[str]:
	"""Splits help text into list items, one paragraph per item."""
	items = []
	for block in (text or "").split("\n\n"):
		item = " ".join(block.split())
		if item:
			items.append(item)
	return items


class HelpDialog(wx.Dialog):
	def __init__(self, parent, text: str):
		super().__init__(
			parent,
			title=_("Ajuda do AccessCription"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		intro = wx.StaticText(
			panel,
			label=_("Use as setas para ler a ajuda, item por item."),
		)
		intro.Wrap(640)
		root.Add(intro, 0, wx.EXPAND | wx.ALL, 8)

		helpLabel = wx.StaticText(panel, label=_("Ajuda:"))
		root.Add(helpLabel, 0, wx.LEFT | wx.RIGHT, 8)

		self.helpList = wx.ListBox(panel, style=wx.LB_SINGLE | wx.LB_NEEDED_SB)
		self.helpList.SetName(_("Ajuda"))
		self.helpList.Set(helpItems(text))
		if self.helpList.GetCount():
			self.helpList.SetSelection(0)
		root.Add(self.helpList, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		buttons.AddStretchSpacer(1)
		self.closeButton = wx.Button(panel, label=_("&Fechar"))
		buttons.Add(self.closeButton, 0)
		root.Add(buttons, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

		panel.SetSizer(root)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((560, 420))
		self.SetSize((720, 560))

		self.closeButton.Bind(wx.EVT_BUTTON, lambda event: self.EndModal(wx.ID_CANCEL))
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self.Bind(wx.EVT_CLOSE, lambda event: self.EndModal(wx.ID_CANCEL))
		self.helpList.SetFocus()

	def _onCharHook(self, event) -> None:
		if event.GetKeyCode() == wx.WXK_ESCAPE:
			self.EndModal(wx.ID_CANCEL)
			return
		event.Skip()

	def destroy(self) -> None:
		try:
			self.Destroy()
		except Exception:
			pass
