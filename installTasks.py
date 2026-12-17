# -*- coding: UTF-8 -*-
"""Install and remove hooks for AccessCription.

NVDA calls ``onUninstall`` both on a real uninstall and when an update replaces
the old copy.  The data folder must survive updates, so it is only offered for
deletion on a real uninstall.  If anything fails, the default is to keep the
data.
"""

from __future__ import annotations

import os
import shutil

import globalVars

DATA_FOLDER = "accesscription"
CONFIG_SECTION = "accesscription"
_ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
_ADDON_DIR_NAME = os.path.basename(_ADDON_DIR)


def _configPath() -> str:
	return getattr(globalVars.appArgs, "configPath", "") or ""


def _dataPath() -> str:
	return os.path.join(_configPath(), DATA_FOLDER)


def isUpdate() -> bool:
	"""True when NVDA is removing this copy because another version is pending."""
	configPath = _configPath()
	if not configPath:
		return False
	addonsDir = os.path.join(configPath, "addons")
	for name in {_ADDON_DIR_NAME, "AccessCription"}:
		if name and os.path.isdir(os.path.join(addonsDir, name + ".pendingInstall")):
			return True
	try:
		import addonHandler
		from addonStore.models.status import AddonStateCategory

		pending = addonHandler.state[AddonStateCategory.PENDING_INSTALL]
		return _ADDON_DIR_NAME in pending or "AccessCription" in pending
	except Exception:
		return False


def _removeConfigSection() -> None:
	try:
		import config

		section = config.conf.get(CONFIG_SECTION)
		if section is not None:
			del config.conf[CONFIG_SECTION]
			config.conf.save()
	except Exception:
		# Settings left in nvda.ini are harmless and never contain secrets.
		pass


def onInstall() -> None:
	# Nothing to migrate yet.  The plugin creates its data folder on first run.
	pass


def onUninstall() -> None:
	if isUpdate():
		return
	dataPath = _dataPath()
	if not dataPath or not os.path.isdir(dataPath):
		_removeConfigSection()
		return
	try:
		import wx
	except Exception:
		# Without a GUI, keep the user's data instead of deleting it silently.
		return
	message = (
		"Remover também os dados do AccessCription?\n\n"
		"Isso apaga configurações, chaves de API cifradas, histórico, prompts "
		"personalizados e modelos baixados de:\n"
		f"{dataPath}\n\n"
		"Escolha Não para manter os dados para uma futura reinstalação."
	)
	try:
		answer = wx.MessageBox(
			message,
			"Desinstalar AccessCription",
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
		)
	except Exception:
		return
	if answer != wx.YES:
		return
	shutil.rmtree(dataPath, ignore_errors=True)
	_removeConfigSection()
