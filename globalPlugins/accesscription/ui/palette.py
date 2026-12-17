# -*- coding: UTF-8 -*-
"""Command palette: one searchable list, no deep menus."""

from __future__ import annotations

from dataclasses import dataclass

import wx

from ..core.i18n import _
from ..core.text import removeDiacritics
from .help_dialog import HelpDialog

__all__ = ["PaletteAction", "PaletteDialog"]


@dataclass
class PaletteAction:
	id: str
	label: str
	detail: str = ""
	provider: str = ""
	shortcut: str = ""

	@property
	def display(self) -> str:
		label = self.label
		if self.shortcut:
			return f"{label} ({self.shortcut})"
		return label

	def searchText(self) -> str:
		return removeDiacritics(f"{self.label} {self.detail} {self.provider}").lower()


class PaletteDialog(wx.Dialog):
	def __init__(self, parent, actions: list[PaletteAction], helpText: str = ""):
		super().__init__(
			parent,
			title=_("AccessCription"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.actions = list(actions)
		self.filtered: list[PaletteAction] = list(actions)
		self.chosen: PaletteAction | None = None
		self.helpText = helpText

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		intro = wx.StaticText(panel, label=_("O que você quer fazer?"))
		root.Add(intro, 0, wx.ALL, 8)

		self.search = wx.SearchCtrl(panel, style=wx.TE_PROCESS_ENTER)
		self.search.SetName(_("Buscar ação"))
		self.search.SetDescriptiveText(_("Digite para filtrar as ações"))
		root.Add(self.search, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		self.listBox = wx.ListBox(panel, style=wx.LB_SINGLE | wx.LB_NEEDED_SB)
		self.listBox.SetName(_("Ações disponíveis"))
		root.Add(self.listBox, 1, wx.EXPAND | wx.ALL, 8)

		self.detailLabel = wx.StaticText(panel, label="")
		self.detailLabel.Wrap(620)
		root.Add(self.detailLabel, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		self.runButton = wx.Button(panel, label=_("&Executar"))
		self.helpButton = wx.Button(panel, label=_("A&juda"))
		self.closeButton = wx.Button(panel, label=_("&Fechar"))
		buttons.Add(self.runButton, 0, wx.RIGHT, 6)
		buttons.Add(self.helpButton, 0, wx.RIGHT, 6)
		buttons.AddStretchSpacer(1)
		buttons.Add(self.closeButton, 0)
		root.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)

		panel.SetSizer(root)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((460, 380))
		self.SetSize((640, 500))

		self.search.Bind(wx.EVT_TEXT, self._onSearch)
		self.search.Bind(wx.EVT_KEY_DOWN, self._onSearchKey)
		self.listBox.Bind(wx.EVT_LISTBOX, self._onSelection)
		self.listBox.Bind(wx.EVT_LISTBOX_DCLICK, self._onRun)
		self.listBox.Bind(wx.EVT_KEY_DOWN, self._onListKey)
		self.runButton.Bind(wx.EVT_BUTTON, self._onRun)
		self.helpButton.Bind(wx.EVT_BUTTON, self._onHelp)
		self.closeButton.Bind(wx.EVT_BUTTON, lambda event: self.EndModal(wx.ID_CANCEL))
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)

		self._refresh()
		self.search.SetFocus()

	def _onSearch(self, event) -> None:
		self._refresh()

	def _refresh(self) -> None:
		query = removeDiacritics(self.search.GetValue()).strip().lower()
		if query:
			words = [word for word in query.split() if word]
			self.filtered = [
				action
				for action in self.actions
				if all(word in action.searchText() for word in words)
			]
		else:
			self.filtered = list(self.actions)
		self.listBox.Set([action.display for action in self.filtered])
		if self.filtered:
			self.listBox.SetSelection(0)
		self._showDetails()

	def _onSelection(self, event) -> None:
		self._showDetails()

	def _showDetails(self) -> None:
		index = self.listBox.GetSelection()
		if index == wx.NOT_FOUND or index >= len(self.filtered):
			self.detailLabel.SetLabel(_("Nenhuma ação corresponde à busca."))
		else:
			action = self.filtered[index]
			parts = [action.detail] if action.detail else []
			if action.provider:
				parts.append(action.provider)
			self.detailLabel.SetLabel(" · ".join(part for part in parts if part))
		self.detailLabel.Wrap(max(300, self.GetClientSize().width - 40))
		self.Layout()

	def _onSearchKey(self, event) -> None:
		if event.GetKeyCode() in (wx.WXK_DOWN, wx.WXK_UP):
			self.listBox.SetFocus()
			return
		event.Skip()

	def _onListKey(self, event) -> None:
		if event.GetKeyCode() == wx.WXK_RETURN:
			self._onRun(event)
			return
		event.Skip()

	def _onRun(self, event) -> None:
		index = self.listBox.GetSelection()
		if index == wx.NOT_FOUND or index >= len(self.filtered):
			return
		self.chosen = self.filtered[index]
		self.EndModal(wx.ID_OK)

	def _onHelp(self, event) -> None:
		text = self.helpText or _(
			"Use as setas para escolher uma ação, digite para filtrar, Enter executa e Esc fecha. "
			"O atalho NVDA+Alt+Espaço abre esta paleta. Outros atalhos podem ser definidos em "
			"NVDA, Preferências, Gestos de entrada, AccessCription."
		)
		if getattr(self, "_helpOpen", False):
			return
		self._helpOpen = True
		try:
			dialog = HelpDialog(self, text)
			try:
				dialog.ShowModal()
			finally:
				dialog.destroy()
		finally:
			self._helpOpen = False

	def _onCharHook(self, event) -> None:
		code = event.GetKeyCode()
		if code == wx.WXK_ESCAPE:
			self.EndModal(wx.ID_CANCEL)
			return
		if code == wx.WXK_F1:
			self._onHelp(event)
			return
		event.Skip()
