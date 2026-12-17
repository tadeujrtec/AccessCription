# -*- coding: UTF-8 -*-
"""Download manager and status window for the local runtime."""

from __future__ import annotations

import os
import threading
import time

import wx

from ..core.errors import E_CANCELLED, ProviderError, userMessage
from ..core.i18n import _
from .speech import message
from ..core.logging import getLogger
from ..runtime import catalog
from ..runtime.download import state as downloadState

__all__ = ["RuntimeDialog", "openRuntimeDialog"]

_STATUS_LABELS = {
	"installed": _("Instalado"),
	"partial": _("Incompleto"),
	"missing": _("Não baixado"),
}


logger = getLogger("runtime_dialog")


class RuntimeDialog(wx.Dialog):
	def __init__(self, parent, runtime):
		super().__init__(
			parent,
			title=_("AccessCription — Modelos e runtime local"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.runtime = runtime
		self._alive = True
		self._busy = False
		self._cancel = threading.Event()
		self._assets: list[catalog.Asset] = []
		self._lastProgress = 0.0

		panel = wx.Panel(self)
		root = wx.BoxSizer(wx.VERTICAL)

		intro = wx.StaticText(
			panel,
			label=_(
				"Baixe uma vez e use tudo sem internet. O llama.cpp cuida de descrever, reescrever e "
				"perguntar; o whisper.cpp transcreve o ditado. Os arquivos ficam na pasta de dados do "
				"AccessCription e são verificados por SHA-256."
			),
		)
		intro.Wrap(760)
		root.Add(intro, 0, wx.EXPAND | wx.ALL, 8)

		self.listCtrl = wx.ListCtrl(
			panel,
			style=wx.LC_REPORT,
		)
		self.listCtrl.SetName(_("Componentes do runtime local"))
		self.listCtrl.InsertColumn(0, _("Componente"), width=260)
		self.listCtrl.InsertColumn(1, _("Tipo"), width=120)
		self.listCtrl.InsertColumn(2, _("Tamanho"), width=90)
		self.listCtrl.InsertColumn(3, _("Status"), width=110)
		root.Add(self.listCtrl, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		self.detailLabel = wx.StaticText(panel, label="")
		self.detailLabel.Wrap(740)
		root.Add(self.detailLabel, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

		self.gauge = wx.Gauge(panel, range=1000)
		self.gauge.SetName(_("Progresso do download"))
		root.Add(self.gauge, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

		self.statusLabel = wx.StaticText(panel, label="")
		self.statusLabel.Wrap(740)
		root.Add(self.statusLabel, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

		self.downloadButton = wx.Button(panel, label=_("Baixar &selecionados"))
		self.recommendedButton = wx.Button(panel, label=_("Baixar &recomendados"))
		self.removeButton = wx.Button(panel, label=_("&Remover"))
		self.cancelButton = wx.Button(panel, label=_("&Cancelar download"))
		self.openButton = wx.Button(panel, label=_("Abrir &pasta"))
		self.startButton = wx.Button(panel, label=_("&Testar modelos agora"))
		self.stopButton = wx.Button(panel, label=_("&Parar modelos"))
		self.closeButton = wx.Button(panel, label=_("&Fechar"))
		buttons = wx.BoxSizer(wx.VERTICAL)
		downloadRow = wx.BoxSizer(wx.HORIZONTAL)
		for button in (
			self.downloadButton,
			self.recommendedButton,
			self.removeButton,
			self.cancelButton,
		):
			downloadRow.Add(button, 0, wx.RIGHT, 6)
		downloadRow.AddStretchSpacer(1)
		buttons.Add(downloadRow, 0, wx.EXPAND | wx.BOTTOM, 6)
		runtimeRow = wx.BoxSizer(wx.HORIZONTAL)
		for button in (self.openButton, self.startButton, self.stopButton):
			runtimeRow.Add(button, 0, wx.RIGHT, 6)
		runtimeRow.AddStretchSpacer(1)
		runtimeRow.Add(self.closeButton, 0)
		buttons.Add(runtimeRow, 0, wx.EXPAND)
		root.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)

		panel.SetSizer(root)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)
		self.SetMinSize((820, 520))
		self.SetSize((980, 640))

		self.listCtrl.Bind(wx.EVT_LIST_ITEM_SELECTED, self._onSelection)
		self.listCtrl.Bind(wx.EVT_LIST_ITEM_DESELECTED, self._onSelection)
		self.downloadButton.Bind(wx.EVT_BUTTON, self._onDownloadSelected)
		self.recommendedButton.Bind(wx.EVT_BUTTON, self._onDownloadRecommended)
		self.removeButton.Bind(wx.EVT_BUTTON, self._onRemove)
		self.cancelButton.Bind(wx.EVT_BUTTON, self._onCancel)
		self.openButton.Bind(wx.EVT_BUTTON, self._onOpenFolder)
		self.startButton.Bind(wx.EVT_BUTTON, self._onStart)
		self.stopButton.Bind(wx.EVT_BUTTON, self._onStop)
		self.closeButton.Bind(wx.EVT_BUTTON, lambda event: self._close())
		self.Bind(wx.EVT_CLOSE, lambda event: self._close())

		self._refresh()

	# -- helpers ---------------------------------------------------------

	def _post(self, callback, *args) -> None:
		def run():
			if not self._alive:
				return
			try:
				callback(*args)
			except RuntimeError:
				pass

		wx.CallAfter(run)

	def _close(self) -> None:
		if self._busy:
			self._cancel.set()
		self._alive = False
		self.EndModal(wx.ID_CANCEL)

	def _assetStatus(self, asset: catalog.Asset) -> str:
		if self.runtime.installed(asset):
			return "installed"
		return self._downloadState(asset)

	def _downloadState(self, asset: catalog.Asset) -> str:
		try:
			return downloadState(asset, self.runtime.dataDir)
		except Exception:
			return "missing"

	def _refresh(self) -> None:
		selected = {asset.id for asset in self._selectedAssets()}
		self._assets = list(catalog.ASSETS)
		self.listCtrl.DeleteAllItems()
		for index, asset in enumerate(self._assets):
			self.listCtrl.InsertItem(index, asset.name)
			self.listCtrl.SetItem(index, 1, self._kindLabel(asset.kind))
			self.listCtrl.SetItem(index, 2, catalog.humanSize(asset.size))
			self.listCtrl.SetItem(index, 3, _STATUS_LABELS.get(self._assetStatus(asset), "—"))
			if asset.id in selected:
				self.listCtrl.Select(index)
		status = self.runtime.status()
		self.startButton.Enable(not self._busy and not status["llama"])
		self.stopButton.Enable(not self._busy and (status["llama"] or status["whisper"]))
		self.downloadButton.Enable(not self._busy)
		self.recommendedButton.Enable(not self._busy)
		self.cancelButton.Enable(self._busy)
		self.removeButton.Enable(not self._busy and bool(self._selectedAssets()))
		self._onSelection(None)

	@staticmethod
	def _kindLabel(kind: str) -> str:
		return {
			catalog.KIND_LLAMA: _("Runtime de texto"),
			catalog.KIND_WHISPER: _("Runtime de áudio"),
			catalog.KIND_VISION: _("Modelo com visão"),
			catalog.KIND_TEXT: _("Modelo de texto"),
			catalog.KIND_STT: _("Modelo de fala"),
		}.get(kind, kind)

	def _selectedAssets(self) -> list[catalog.Asset]:
		result = []
		index = self.listCtrl.GetFirstSelected()
		while index >= 0:
			if 0 <= index < len(self._assets):
				result.append(self._assets[index])
			index = self.listCtrl.GetNextSelected(index)
		return result

	def _onSelection(self, event) -> None:
		selected = self._selectedAssets()
		self.removeButton.Enable(not self._busy and bool(selected))
		if not selected:
			self.detailLabel.SetLabel("")
			return
		asset = selected[0]
		details = [asset.name, catalog.humanSize(asset.size)]
		if asset.license:
			details.append(_("Licença: {license}").format(license=asset.license))
		if asset.notes:
			details.append(asset.notes)
		if asset.requires:
			names = [
				required.name
				for requiredId in asset.requires
				for required in [catalog.getAsset(requiredId)]
				if required is not None
			]
			if names:
				details.append(_("Também instala: {names}").format(names=", ".join(names)))
		self.detailLabel.SetLabel(" \u00b7 ".join(details))
		self.detailLabel.Wrap(740)
		self.Layout()

	# -- downloads -------------------------------------------------------

	def _onDownloadSelected(self, event) -> None:
		assets = [asset for asset in self._selectedAssets() if not self.runtime.installed(asset)]
		self._download(assets)

	def _onDownloadRecommended(self, event) -> None:
		assets = []
		for assetId in catalog.RECOMMENDED_IDS:
			asset = catalog.getAsset(assetId)
			if asset is not None and not self.runtime.installed(asset):
				assets.append(asset)
		if not assets:
			self.statusLabel.SetLabel(_("Todos os componentes recomendados já estão instalados."))
			return
		self._download(assets)

	def _download(self, assets: list[catalog.Asset]) -> None:
		if self._busy:
			return
		if not assets:
			self.statusLabel.SetLabel(_("Nada para baixar na seleção."))
			return
		total = sum(asset.size for asset in assets)
		if wx.MessageBox(
			_("Baixar {count} componente(s), cerca de {size}? O download pode ser retomado depois.").format(
				count=len(assets),
				size=catalog.humanSize(total),
			),
			_title(),
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
			self,
		) != wx.YES:
			return
		self._busy = True
		self._cancel.clear()
		self._refresh()
		self.gauge.SetValue(0)
		self.statusLabel.SetLabel(_("Preparando o download…"))

		def work():
			try:
				for asset in assets:
					if self._cancel.is_set():
						raise ProviderError(E_CANCELLED, "cancelled")
					self._post(self._beginAsset, asset)
					self.runtime.install(asset, progress=self._progress, cancel=self._cancel)
				self._post(self._finish, None)
			except ProviderError as error:
				if error.code != E_CANCELLED:
					logger.error("download failed: code=%s detail=%s", error.code, getattr(error, "detail", "") or error)
				self._post(self._finish, error)
			except Exception as error:
				logger.exception("unexpected download error")
				self._post(self._finish, error)

		threading.Thread(target=work, name="accesscription-model-download", daemon=True).start()

	def _beginAsset(self, asset: catalog.Asset) -> None:
		self.statusLabel.SetLabel(
			_("Baixando {name} ({size})…").format(name=asset.name, size=catalog.humanSize(asset.size))
		)
		self._lastProgress = 0.0

	def _progress(self, received: int, total: int) -> None:
		now = time.monotonic()
		if now - self._lastProgress < 0.15 and received < total:
			return
		self._lastProgress = now
		self._post(self._showProgress, received, total)

	def _showProgress(self, received: int, total: int) -> None:
		if total > 0:
			self.gauge.SetValue(max(0, min(1000, int(received * 1000 / total))))
			percent = int(received * 100 / total)
			self.statusLabel.SetLabel(
				_("Baixando… {percent}% — {done} de {total}").format(
					percent=percent,
					done=catalog.humanSize(received),
					total=catalog.humanSize(total),
				)
			)
		else:
			self.gauge.Pulse()

	def _finish(self, error) -> None:
		self._busy = False
		self._cancel.clear()
		self.gauge.SetValue(0)
		self._refresh()
		if error is None:
			self.statusLabel.SetLabel(_("Downloads concluídos. O runtime local já pode ser usado."))
			self._announce(_("Downloads concluídos."))
			return
		if isinstance(error, ProviderError) and error.code == E_CANCELLED:
			self.statusLabel.SetLabel(_("Download cancelado. Os arquivos parciais serão retomados."))
			self._announce(_("Download cancelado."))
			return
		message = userMessage(error, _("runtime local")) if isinstance(error, ProviderError) else str(error)
		self.statusLabel.SetLabel(message)
		wx.MessageBox(message, _title(), wx.OK | wx.ICON_ERROR, self)

	@staticmethod
	def _announce(announcement: str) -> None:
		try:
			message(announcement)
		except Exception:
			pass

	# -- actions ---------------------------------------------------------

	def _onCancel(self, event) -> None:
		self._cancel.set()
		self.statusLabel.SetLabel(_("Cancelando com segurança…"))
		self.cancelButton.Enable(False)

	def _onRemove(self, event) -> None:
		assets = self._selectedAssets()
		if not assets:
			return
		if wx.MessageBox(
			_("Remover {count} componente(s) do disco? Modelos e runtimes serão baixados de novo se precisar.").format(
				count=len(assets)
			),
			_title(),
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
			self,
		) != wx.YES:
			return
		try:
			for asset in assets:
				self.runtime.remove(asset)
		except ProviderError as error:
			wx.MessageBox(userMessage(error, _("runtime local")), _title(), wx.OK | wx.ICON_ERROR, self)
		self._refresh()

	def _onOpenFolder(self, event) -> None:
		try:
			os.startfile(self.runtime.dataDir)
		except Exception:
			wx.MessageBox(
				_("Não foi possível abrir a pasta: {path}").format(path=self.runtime.dataDir),
				_title(),
				wx.OK | wx.ICON_ERROR,
				self,
			)

	def _onStart(self, event) -> None:
		if self._busy:
			return
		self._busy = True
		self._refresh()
		self.statusLabel.SetLabel(_("Testando os modelos, pode demorar um pouco…"))

		def work():
			try:
				self.runtime.prepare("ask", "")
				self.runtime.waitLlamaReady()
				self._post(self._started, None)
			except Exception as error:
				self._post(self._started, error)

		threading.Thread(target=work, name="accesscription-runtime-start", daemon=True).start()

	def _started(self, error) -> None:
		self._busy = False
		self._refresh()
		if error is None:
			status = self.runtime.status()
			backend = status.get("llamaBackend") or "cpu"
			where = _("placa de vídeo") if backend == "vulkan" else _("processador")
			message = _("Modelos funcionando no {where}.").format(where=where)
			if status.get("processingMode") == "gpu" and not status.get("gpuRuntimeInstalled"):
				message += " " + _(
					"A placa de vídeo foi escolhida nas configurações, mas o motor "
					"Vulkan ainda não foi baixado: selecione-o na lista acima e baixe. "
					"Até lá, o processador é usado."
				)
			elif status.get("processingMode") == "gpu" and backend != "vulkan":
				message += " " + _(
					"A placa de vídeo não respondeu, então o processador assumiu."
				)
			self.statusLabel.SetLabel(message)
			self._announce(message)
			return
		message = userMessage(error, _("runtime local")) if isinstance(error, ProviderError) else str(error)
		self.statusLabel.SetLabel(message)
		wx.MessageBox(message, _title(), wx.OK | wx.ICON_ERROR, self)

	def _onStop(self, event) -> None:
		# Termination can take seconds per server; never wait for it on
		# the NVDA thread (that froze the dialog and NVDA speech).
		if getattr(self, "_stopping", False):
			return
		self._stopping = True
		self.statusLabel.SetLabel(_("Parando os modelos…"))

		def work() -> None:
			try:
				self.runtime.stopAll()
			except Exception:
				pass
			wx.CallAfter(self._stopped)

		threading.Thread(
			target=work, name="accesscription-dialog-stop", daemon=True
		).start()

	def _stopped(self) -> None:
		self._stopping = False
		try:
			self.statusLabel.SetLabel(
				_("Modelos parados. Eles acordam sozinhos no próximo uso.")
			)
			self._refresh()
		except Exception:
			pass


def _title() -> str:
	return _("Modelos e runtime local")


def openRuntimeDialog(parent, runtime):
	dialog = RuntimeDialog(parent, runtime)
	try:
		try:
			import gui

			gui.mainFrame.prePopup()
			popup = True
		except Exception:
			popup = False
		try:
			dialog.ShowModal()
		finally:
			if popup:
				gui.mainFrame.postPopup()
	finally:
		dialog.Destroy()
