# -*- coding: UTF-8 -*-
"""Encrypted history browser: artifacts and conversations."""

from __future__ import annotations

import os
import time

import wx

from ..core.i18n import _
from .speech import message
from ..core.text import removeDiacritics
from .insert import copyText

__all__ = ["HistoryDialog", "openHistoryDialog"]


def _formatTime(value) -> str:
	try:
		stamp = int(value)
	except (TypeError, ValueError):
		return "—"
	if stamp <= 0:
		return "—"
	return time.strftime("%d/%m/%Y %H:%M", time.localtime(stamp))


def _kindLabel(kind: str) -> str:
	return _("Conversa") if kind == "thread" else _("Texto")


class HistoryDialog(wx.Dialog):
	def __init__(self, parent, store, *, targetFocus=None, speakLast=None):
		super().__init__(
			parent,
			title=_("AccessCription — Histórico"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.store = store
		self.targetFocus = targetFocus
		self.speakLast = speakLast
		self.action = ""
		self.resultText = ""
		self._entries: list[dict] = []
		self._visible: list[dict] = []
		self._alive = True

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		intro = wx.StaticText(
			panel,
			label=_(
				"Textos e conversas salvos neste computador, cifrados com a sua conta do Windows."
			),
		)
		intro.Wrap(720)
		root.Add(intro, 0, wx.EXPAND | wx.ALL, 8)

		searchLabel = wx.StaticText(panel, label=_("Buscar no histórico:"))
		root.Add(searchLabel, 0, wx.LEFT | wx.RIGHT, 8)

		# 1.6.3: plain TextCtrl, not wx.SearchCtrl.  SearchCtrl is a
		# composite whose inner edit takes focus without inheriting the
		# label association, so NVDA did not announce "Buscar no
		# histórico" on Tab (the label was only findable by object
		# navigation).  A plain edit right after its StaticText label
		# announces like the list and preview below, which work.
		self.search = wx.TextCtrl(panel, style=wx.TE_PROCESS_ENTER)
		self.search.SetName(_("Buscar no histórico"))
		root.Add(self.search, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		listLabel = wx.StaticText(panel, label=_("Itens do histórico:"))
		root.Add(listLabel, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)

		self.listCtrl = wx.ListCtrl(panel, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
		self.listCtrl.SetName(_("Itens do histórico"))
		self.listCtrl.InsertColumn(0, _("Título"), width=300)
		self.listCtrl.InsertColumn(1, _("Tipo"), width=90)
		self.listCtrl.InsertColumn(2, _("Data"), width=140)
		self.listCtrl.InsertColumn(3, _("Origem"), width=170)
		root.Add(self.listCtrl, 1, wx.EXPAND | wx.ALL, 8)

		previewLabel = wx.StaticText(panel, label=_("Prévia do item:"))
		root.Add(previewLabel, 0, wx.LEFT | wx.RIGHT, 8)

		self.preview = wx.TextCtrl(
			panel,
			value="",
			style=wx.TE_MULTILINE | wx.TE_READONLY,
		)
		self.preview.SetName(_("Prévia do item"))
		root.Add(self.preview, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		buttons1 = wx.BoxSizer(wx.HORIZONTAL)
		self.copyButton = wx.Button(panel, label=_("&Copiar"))
		self.insertButton = wx.Button(panel, label=_("&Inserir"))
		self.renameButton = wx.Button(panel, label=_("&Renomear…"))
		self.pinButton = wx.Button(panel, label=_("&Fixar"))
		for button in (self.copyButton, self.insertButton, self.renameButton, self.pinButton):
			buttons1.Add(button, 0, wx.RIGHT, 6)
		root.Add(buttons1, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

		buttons2 = wx.BoxSizer(wx.HORIZONTAL)
		self.exportButton = wx.Button(panel, label=_("&Exportar…"))
		self.deleteButton = wx.Button(panel, label=_("E&xcluir"))
		self.clearButton = wx.Button(panel, label=_("Limpar &tudo…"))
		self.closeButton = wx.Button(panel, label=_("&Fechar"))
		for button in (self.exportButton, self.deleteButton, self.clearButton):
			buttons2.Add(button, 0, wx.RIGHT, 6)
		buttons2.AddStretchSpacer(1)
		buttons2.Add(self.closeButton, 0)
		root.Add(buttons2, 0, wx.EXPAND | wx.ALL, 8)

		panel.SetSizer(root)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((700, 520))
		self.SetSize((900, 680))

		self.search.Bind(wx.EVT_TEXT, lambda event: self._refresh())
		self.listCtrl.Bind(wx.EVT_LIST_ITEM_SELECTED, self._onSelection)
		self.listCtrl.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self._onCopy)
		self.copyButton.Bind(wx.EVT_BUTTON, self._onCopy)
		self.insertButton.Bind(wx.EVT_BUTTON, self._onInsert)
		self.renameButton.Bind(wx.EVT_BUTTON, self._onRename)
		self.pinButton.Bind(wx.EVT_BUTTON, self._onPin)
		self.exportButton.Bind(wx.EVT_BUTTON, self._onExport)
		self.deleteButton.Bind(wx.EVT_BUTTON, self._onDelete)
		self.clearButton.Bind(wx.EVT_BUTTON, self._onClear)
		self.closeButton.Bind(wx.EVT_BUTTON, lambda event: self.EndModal(wx.ID_CANCEL))
		self.Bind(wx.EVT_CLOSE, self._onClose)
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)

		self._reload()

	# -- data ------------------------------------------------------------

	def _reload(self) -> None:
		self._entries = self.store.list()
		self._refresh()
		self.search.SetFocus()

	def _refresh(self) -> None:
		query = removeDiacritics(self.search.GetValue()).strip().lower()
		if query:
			words = [word for word in query.split() if word]
			self._visible = [
				entry
				for entry in self._entries
				if all(
					word in removeDiacritics(f"{entry.get('title', '')} {entry.get('summary', '')}").lower()
					for word in words
				)
			]
		else:
			self._visible = list(self._entries)
		self.listCtrl.DeleteAllItems()
		for index, entry in enumerate(self._visible):
			title = ("★ " if entry.get("pinned") else "") + str(entry.get("title") or "—")
			self.listCtrl.InsertItem(index, title)
			self.listCtrl.SetItem(index, 1, _kindLabel(entry.get("kind", "")))
			self.listCtrl.SetItem(index, 2, _formatTime(entry.get("updated") or entry.get("created")))
			self.listCtrl.SetItem(index, 3, str(entry.get("provider") or "—"))
		if self._visible:
			self.listCtrl.Select(0)
			self.listCtrl.Focus(0)
		self._onSelection(None)

	def _selectedEntry(self) -> dict | None:
		index = self.listCtrl.GetFirstSelected()
		if index < 0 or index >= len(self._visible):
			return None
		return self._visible[index]

	def _selectedText(self) -> str:
		entry = self._selectedEntry()
		if entry is None:
			return ""
		try:
			return self.store.exportText(entry["id"], "txt") or ""
		except Exception:
			return ""

	def _onSelection(self, event) -> None:
		entry = self._selectedEntry()
		enabled = entry is not None
		for button in (
			self.copyButton,
			self.insertButton,
			self.renameButton,
			self.pinButton,
			self.exportButton,
			self.deleteButton,
		):
			button.Enable(enabled)
		if entry is None:
			self.preview.ChangeValue("")
			self.pinButton.SetLabel(_("&Fixar"))
			return
		self.pinButton.SetLabel(_("&Desafixar") if entry.get("pinned") else _("&Fixar"))
		text = self._selectedText()
		self.preview.ChangeValue(text)

	# -- actions ---------------------------------------------------------

	def _onCopy(self, event) -> None:
		text = self._selectedText()
		if text and copyText(text):
			try:
				message(_("Conteúdo copiado"))
			except Exception:
				pass

	def _onInsert(self, event) -> None:
		text = self._selectedText()
		entry = self._selectedEntry()
		if not text or entry is None:
			return
		self.resultText = text
		self.action = "insert"
		self._alive = False
		self.EndModal(wx.ID_OK)

	def _onRename(self, event) -> None:
		entry = self._selectedEntry()
		if entry is None:
			return
		dialog = wx.TextEntryDialog(
			self,
			_("Novo título:"),
			_("Renomear item"),
			str(entry.get("title") or ""),
		)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				title = dialog.GetValue().strip()
				if title:
					self.store.rename(entry["id"], title)
					self._entries = self.store.list()
					self._refresh()
		finally:
			dialog.Destroy()

	def _onPin(self, event) -> None:
		entry = self._selectedEntry()
		if entry is None:
			return
		self.store.pin(entry["id"], not bool(entry.get("pinned")))
		self._entries = self.store.list()
		self._refresh()

	def _onExport(self, event) -> None:
		entry = self._selectedEntry()
		if entry is None:
			return
		title = str(entry.get("title") or "accesscription").strip()
		safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in title)[:60].strip() or "accesscription"
		dialog = wx.FileDialog(
			self,
			_("Exportar item"),
			defaultFile=safe + ".md",
			wildcard=_("Markdown (*.md)|*.md|Texto (*.txt)|*.txt|JSON (*.json)|*.json"),
			style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
		)
		try:
			if dialog.ShowModal() != wx.ID_OK:
				return
			path = dialog.GetPath()
			extension = os.path.splitext(path)[1].lower().lstrip(".") or "md"
			fmt = extension if extension in {"md", "txt", "json"} else "md"
			text = self.store.exportText(entry["id"], fmt)
			if text is None:
				return
			with open(path, "w", encoding="utf-8") as handle:
				handle.write(text)
			try:
				message(_("Item exportado para {path}").format(path=path))
			except Exception:
				pass
		except Exception as error:
			wx.MessageBox(
				_("Não foi possível exportar: {detail}").format(detail=error),
				_("Exportar"),
				wx.OK | wx.ICON_ERROR,
				self,
			)
		finally:
			dialog.Destroy()

	def _onDelete(self, event) -> None:
		entry = self._selectedEntry()
		if entry is None:
			return
		if wx.MessageBox(
			_("Excluir “{title}” do histórico?").format(title=entry.get("title") or "—"),
			_("Excluir item"),
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
			self,
		) != wx.YES:
			return
		self.store.delete(entry["id"])
		self._entries = self.store.list()
		self._refresh()

	def _onClear(self, event) -> None:
		if not self._entries:
			return
		if wx.MessageBox(
			_("Apagar todos os itens do histórico? Esta ação não pode ser desfeita."),
			_("Limpar histórico"),
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
			self,
		) != wx.YES:
			return
		self.store.clear()
		self._entries = []
		self._refresh()

	def _onCharHook(self, event) -> None:
		if event.GetKeyCode() == wx.WXK_ESCAPE:
			self.EndModal(wx.ID_CANCEL)
			return
		event.Skip()

	def _onClose(self, event) -> None:
		self._alive = False
		self.EndModal(wx.ID_CANCEL)

	def destroy(self) -> None:
		self._alive = False
		try:
			self.Destroy()
		except Exception:
			pass


def openHistoryDialog(parent, store, *, targetFocus=None):
	"""Shows the dialog and returns ``(action, text)``."""
	dialog = HistoryDialog(parent, store, targetFocus=targetFocus)
	try:
		dialog.ShowModal()
		return dialog.action, dialog.resultText
	finally:
		dialog.destroy()
