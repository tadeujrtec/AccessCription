# -*- coding: UTF-8 -*-
"""What's-new window, shown once per update (the AccessWeather pattern).

Modeless on purpose: it must never block NVDA startup or speech.  The
news is a labelled list, one item per version heading or change, each
read whole with the arrow keys (the same pattern as the help window),
the checkbox turns the window off for future updates, and Esc closes.
"""

from __future__ import annotations

import wx

from ..core.i18n import _

__all__ = ["WhatsNewDialog"]


class WhatsNewDialog(wx.Dialog):
	"""News text, opt-out checkbox and close button.

	``onClose(dontShowAgain)`` is called once when the window closes, by
	button, Esc or the window's own close control.
	"""

	def __init__(self, parent, items, onClose=None):
		super().__init__(
			parent,
			title=_("AccessCription — Novidades"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self._onClose = onClose
		self._closed = False

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		intro = wx.StaticText(
			panel,
			label=_("Veja o que mudou no AccessCription, da versão mais recente para a mais antiga."),
		)
		intro.Wrap(640)
		root.Add(intro, 0, wx.EXPAND | wx.ALL, 8)

		newsLabel = wx.StaticText(panel, label=_("Novidades:"))
		root.Add(newsLabel, 0, wx.LEFT | wx.RIGHT, 8)

		if isinstance(items, str):
			items = [line.strip() for line in items.splitlines() if line.strip()]
		self.newsList = wx.ListBox(panel, style=wx.LB_SINGLE | wx.LB_NEEDED_SB)
		self.newsList.SetName(_("Novidades"))
		self.newsList.Set(list(items or []))
		if self.newsList.GetCount():
			self.newsList.SetSelection(0)
		root.Add(self.newsList, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

		self.dontShowCheck = wx.CheckBox(
			panel,
			label=_("Não mostrar novidades nas próximas atualizações"),
		)
		root.Add(self.dontShowCheck, 0, wx.ALL, 8)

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

		self.closeButton.Bind(wx.EVT_BUTTON, lambda event: self.Close())
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self.Bind(wx.EVT_CLOSE, self._onCloseEvent)

	def present(self) -> None:
		if not self.IsShown():
			self.Show()
		self.Raise()
		self.newsList.SetFocus()
		if self.newsList.GetCount() and self.newsList.GetSelection() == wx.NOT_FOUND:
			self.newsList.SetSelection(0)

	# -- events ----------------------------------------------------------

	def _onCharHook(self, event) -> None:
		if event.GetKeyCode() == wx.WXK_ESCAPE:
			self.Close()
			return
		event.Skip()

	def _onCloseEvent(self, event) -> None:
		if not self._closed:
			self._closed = True
			callback = self._onClose
			self._onClose = None
			if callback is not None:
				try:
					callback(bool(self.dontShowCheck.GetValue()))
				except Exception:
					pass
		event.Skip()

	def destroy(self) -> None:
		try:
			self.Destroy()
		except Exception:
			pass
