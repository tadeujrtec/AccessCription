# -*- coding: UTF-8 -*-
"""Non-modal, read-only result panel shared by every action."""

from __future__ import annotations

import wx

from ..core.i18n import _
from .speech import message
from .insert import copyText, pasteText

__all__ = ["ResultPanel"]

_DEFAULT_COLOUR = None


class ResultPanel(wx.Dialog):
	"""A modeless window that never steals the result from the clipboard."""

	def __init__(self, parent, callbacks: dict | None = None):
		super().__init__(
			parent,
			title=_("AccessCription — Resultado"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.callbacks = callbacks or {}
		self._plain = ""
		self._pending: list[str] = []
		self._targetFocus = None
		self._diagnostic = ""
		self._busy = False
		self._timer = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, self._onTimer, self._timer)

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		self.statusLabel = wx.StaticText(panel, label="")
		root.Add(self.statusLabel, 0, wx.EXPAND | wx.ALL, 8)

		self.textCtrl = wx.TextCtrl(
			panel,
			value="",
			style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_PROCESS_ENTER,
		)
		self.textCtrl.SetName(_("Resultado"))
		root.Add(self.textCtrl, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		self.copyButton = wx.Button(panel, label=_("&Copiar"))
		self.insertButton = wx.Button(panel, label=_("&Inserir"))
		self.repeatButton = wx.Button(panel, label=_("&Repetir"))
		self.modelButton = wx.Button(panel, label=_("&Modelo…"))
		self.stopButton = wx.Button(panel, label=_("&Parar"))
		self.diagnosticButton = wx.Button(panel, label=_("Copiar &diagnóstico"))
		self.closeButton = wx.Button(panel, label=_("&Fechar"))
		for button in (
			self.copyButton,
			self.insertButton,
			self.repeatButton,
			self.modelButton,
			self.stopButton,
			self.diagnosticButton,
			self.closeButton,
		):
			buttons.Add(button, 0, wx.RIGHT, 6)
		buttons.AddStretchSpacer(1)
		root.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)
		panel.SetSizer(root)

		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((520, 320))
		self.SetSize((700, 460))

		self.copyButton.Bind(wx.EVT_BUTTON, self._onCopy)
		self.insertButton.Bind(wx.EVT_BUTTON, self._onInsert)
		self.repeatButton.Bind(wx.EVT_BUTTON, self._onRepeat)
		self.modelButton.Bind(wx.EVT_BUTTON, self._onModel)
		self.stopButton.Bind(wx.EVT_BUTTON, self._onStop)
		self.diagnosticButton.Bind(wx.EVT_BUTTON, self._onCopyDiagnostic)
		self.closeButton.Bind(wx.EVT_BUTTON, lambda event: self.Hide())
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self.Bind(wx.EVT_CLOSE, self._onClose)

	def _callback(self, name: str):
		return self.callbacks.get(name)

	def prepare(
		self,
		*,
		title: str = "",
		status: str = "",
		targetFocus=None,
		busy: bool = True,
	) -> None:
		self._plain = ""
		self._pending = []
		self._targetFocus = targetFocus
		self._diagnostic = ""
		self._busy = bool(busy)
		self._stopTimer()
		self.textCtrl.ChangeValue("")
		self.statusLabel.SetForegroundColour(
			wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
		)
		self.setStatus(status)
		self.diagnosticButton.Hide()
		self.stopButton.Show(self._busy)
		self.insertButton.Enable(bool(targetFocus))
		self.repeatButton.Enable(True)
		self.SetTitle(title or _("AccessCription — Resultado"))
		self.Layout()

	def setStatus(self, text: str) -> None:
		self.statusLabel.SetLabel(text or "")
		self.Layout()

	def setBusy(self, busy: bool) -> None:
		self._busy = bool(busy)
		self.stopButton.Show(self._busy)
		self.Layout()

	def streamText(self, chunk: str) -> None:
		if not chunk:
			return
		self._pending.append(chunk)
		if not self._timer.IsRunning():
			self._timer.Start(120, True)

	def _onTimer(self, event) -> None:
		self._flushPending()

	def _flushPending(self) -> None:
		if not self._pending:
			return
		chunk = "".join(self._pending)
		self._pending = []
		if not chunk:
			return
		self._plain += chunk
		self.textCtrl.AppendText(chunk)
		self.textCtrl.ShowPosition(self.textCtrl.GetLastPosition())

	def _stopTimer(self) -> None:
		try:
			if self._timer.IsRunning():
				self._timer.Stop()
		except Exception:
			pass

	def finish(self, text: str, status: str = "", present: bool = True) -> None:
		self._flushPending()
		final = text or self._plain
		if final != self._plain:
			self._plain = final
			self.textCtrl.ChangeValue(final)
		self._plain = final
		self.setBusy(False)
		if status:
			self.setStatus(status)
		if present:
			self._present()
		elif self.IsShown():
			self.Hide()

	def showError(self, message: str, diagnostic: str = "", status: str = "", present: bool = True) -> None:
		self._flushPending()
		self._plain = message or ""
		self._diagnostic = diagnostic or ""
		self.textCtrl.ChangeValue(self._plain)
		self.statusLabel.SetForegroundColour(wx.Colour(170, 0, 0))
		self.setStatus(status or _("Erro"))
		self.diagnosticButton.Show(bool(self._diagnostic))
		self.setBusy(False)
		self.Layout()
		if present:
			self._present()
		elif self.IsShown():
			self.Hide()

	def present(self) -> None:
		"""Shows the panel and moves focus to the result, so speech starts there."""
		self._present()

	def _present(self) -> None:
		if not self.IsShown():
			self.Show()
		self.Raise()
		self.textCtrl.SetInsertionPoint(0)
		self.textCtrl.SetFocus()
		self.textCtrl.ShowPosition(0)

	def currentText(self) -> str:
		return self._plain

	def targetFocus(self):
		return self._targetFocus

	def _onCopy(self, event) -> None:
		if copyText(self._plain):
			try:
				message(_("Texto copiado"))
			except Exception:
				pass

	def _onInsert(self, event) -> None:
		callback = self._callback("onInsert")
		if callback is not None:
			callback(self._plain, self._targetFocus)
			return
		if self._targetFocus is None:
			self._onCopy(event)
			return
		self.Hide()
		pasteText(
			self._plain,
			self._targetFocus,
			onPasted=lambda: message(_("Item inserido.")),
		)

	def _onRepeat(self, event) -> None:
		callback = self._callback("onRepeat")
		if callback is not None:
			callback()

	def _onModel(self, event) -> None:
		callback = self._callback("onModel")
		if callback is not None:
			callback()

	def _onStop(self, event) -> None:
		callback = self._callback("onStop")
		if callback is not None:
			callback()

	def _onCopyDiagnostic(self, event) -> None:
		if self._diagnostic and copyText(self._diagnostic):
			try:
				message(_("Diagnóstico copiado"))
			except Exception:
				pass

	def _onCharHook(self, event) -> None:
		code = event.GetKeyCode()
		if code == wx.WXK_ESCAPE:
			self.Hide()
			return
		if event.AltDown():
			if code == ord("I"):
				self._onInsert(event)
				return
			if code == ord("R"):
				self._onRepeat(event)
				return
			if code == ord("M"):
				self._onModel(event)
				return
		event.Skip()

	def _onClose(self, event) -> None:
		self._stopTimer()
		self.Hide()

	def destroy(self) -> None:
		self._stopTimer()
		try:
			self.Destroy()
		except Exception:
			pass
