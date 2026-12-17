# -*- coding: UTF-8 -*-
"""Insert text into the previously focused control.

Clipboard paste is the primary path because it preserves Unicode and speed.
A per-character ``SendInput`` fallback exists for controls that refuse paste.
"""

from __future__ import annotations

import ctypes

__all__ = ["copyText", "sendCtrlV", "typeText", "pasteText"]

VK_CONTROL = 0x11
VK_V = 0x56
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD = 1


def copyText(text: str) -> bool:
	try:
		import api

		api.copyToClip(text or "")
		return True
	except Exception:
		try:
			import wx

			if wx.TheClipboard.Open():
				try:
					wx.TheClipboard.SetData(wx.TextDataObject(text or ""))
					wx.TheClipboard.Flush()
					return True
				finally:
					wx.TheClipboard.Close()
		except Exception:
			pass
	return False


def sendCtrlV() -> bool:
	try:
		user32 = ctypes.windll.user32
		user32.keybd_event(VK_CONTROL, 0, 0, 0)
		user32.keybd_event(VK_V, 0, 0, 0)
		user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
		user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
		return True
	except Exception:
		return False


class _KEYBDINPUT(ctypes.Structure):
	_fields_ = [
		("wVk", ctypes.c_ushort),
		("wScan", ctypes.c_ushort),
		("dwFlags", ctypes.c_ulong),
		("time", ctypes.c_ulong),
		("dwExtraInfo", ctypes.c_size_t),
	]


class _MOUSEINPUT(ctypes.Structure):
	_fields_ = [
		("dx", ctypes.c_long),
		("dy", ctypes.c_long),
		("mouseData", ctypes.c_ulong),
		("dwFlags", ctypes.c_ulong),
		("time", ctypes.c_ulong),
		("dwExtraInfo", ctypes.c_size_t),
	]


class _HARDWAREINPUT(ctypes.Structure):
	_fields_ = [
		("uMsg", ctypes.c_ulong),
		("wParamL", ctypes.c_ushort),
		("wParamH", ctypes.c_ushort),
	]


class _INPUTUNION(ctypes.Union):
	_fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
	_fields_ = [("type", ctypes.c_ulong), ("u", _INPUTUNION)]


def typeText(text: str) -> bool:
	"""Types Unicode text with SendInput; useful when paste is refused."""
	if not text:
		return True
	try:
		utf16 = text.encode("utf-16-le")
		units = [utf16[i] | (utf16[i + 1] << 8) for i in range(0, len(utf16), 2)]
		count = len(units) * 2
		inputs = (_INPUT * count)()
		index = 0
		for unit in units:
			inputs[index].type = INPUT_KEYBOARD
			inputs[index].u.ki.wVk = 0
			inputs[index].u.ki.wScan = unit
			inputs[index].u.ki.dwFlags = KEYEVENTF_UNICODE
			index += 1
			inputs[index].type = INPUT_KEYBOARD
			inputs[index].u.ki.wVk = 0
			inputs[index].u.ki.wScan = unit
			inputs[index].u.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP
			index += 1
		sent = ctypes.windll.user32.SendInput(count, ctypes.byref(inputs), ctypes.sizeof(_INPUT))
		return sent == count
	except Exception:
		return False


def pasteText(text: str, target=None, restoreClipboard: bool = True, onPasted=None) -> bool:
	"""Copies text and pastes it into ``target`` after the caller hides its UI.

	Returns ``False`` when there is no target; the text is still on the
	clipboard so the user can paste it manually.

	``onPasted`` runs only after the synthetic Ctrl+V has landed.  Callers
	must announce completion from there, never right after this returns:
	the paste keystroke (and any focus/text-change speech it triggers in
	NVDA) interrupts speech that is already playing, which used to cut
	the "inserted" announcement off mid-sentence.
	"""
	if not text:
		return False
	oldClipboard = None
	if restoreClipboard:
		try:
			import api

			oldClipboard = api.getClipData()
		except Exception:
			oldClipboard = None
	if not copyText(text):
		return False
	if target is None:
		return False
	try:
		try:
			target.setFocus()
		except Exception:
			return False
		try:
			import wx

			wx.CallLater(140, sendCtrlV)
			if onPasted is not None:
				# Well after the keystroke, so NVDA has processed the paste
				# (and interrupted whatever it was saying) before the caller
				# speaks its completion announcement.
				wx.CallLater(550, onPasted)
			if restoreClipboard:
				def restore():
					if oldClipboard:
						copyText(oldClipboard)

				wx.CallLater(1400, restore)
		except Exception:
			sendCtrlV()
			if onPasted is not None:
				onPasted()
		return True
	except Exception:
		return False
