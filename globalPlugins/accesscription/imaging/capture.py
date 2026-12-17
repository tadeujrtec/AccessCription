# -*- coding: UTF-8 -*-
"""Screen and clipboard capture for the Describe action.

Images are reduced so that the longest side is at most ``maxSide`` pixels.
That keeps uploads small and inside the limits of the vision APIs.  The module
is only imported on the NVDA main thread; the worker thread receives already
encoded PNG bytes.
"""

from __future__ import annotations

import io
import os

import wx

from . import screencurtain

__all__ = [
	"MAX_SIDE",
	"SCREEN_MAX_SIDE",
	"captureRect",
	"captureScreen",
	"captureObject",
	"captureWindow",
	"monitorRectAt",
	"virtualScreenRect",
	"clipboardImage",
	"clipboardContent",
	"classifyClipboard",
	"firstImageFile",
	"hasClipboardImage",
	"encodePng",
	"clampToScreen",
]

MAX_SIDE = 1024  # photos / clipboard images
SCREEN_MAX_SIDE = 1568  # screen/window captures keep small text readable


def _clamp(value: int, low: int, high: int) -> int:
	return max(low, min(high, int(value)))


def virtualScreenRect() -> tuple[int, int, int, int]:
	"""Union of every monitor, in physical pixels."""
	try:
		count = wx.Display.GetCount()
		if count <= 0:
			raise ValueError
		rects = [wx.Display(index).GetGeometry() for index in range(count)]
		left = min(rect.x for rect in rects)
		top = min(rect.y for rect in rects)
		right = max(rect.x + rect.width for rect in rects)
		bottom = max(rect.y + rect.height for rect in rects)
		return left, top, right - left, bottom - top
	except Exception:
		size = wx.GetDisplaySize()
		return 0, 0, int(size.width), int(size.height)


def monitorRectAt(x: int, y: int) -> tuple[int, int, int, int]:
	"""Geometry of the monitor containing the point."""
	try:
		index = wx.Display.GetFromPoint(wx.Point(int(x), int(y)))
	except Exception:
		index = wx.NOT_FOUND
	if index == wx.NOT_FOUND:
		index = 0
	try:
		rect = wx.Display(index).GetGeometry()
		return rect.x, rect.y, rect.width, rect.height
	except Exception:
		return virtualScreenRect()


def clampToScreen(left: int, top: int, width: int, height: int) -> tuple[int, int, int, int]:
	"""Intersects a rectangle with the virtual screen so capture never crashes."""
	sleft, stop, swidth, sheight = virtualScreenRect()
	left = int(left)
	top = int(top)
	width = int(width)
	height = int(height)
	if width <= 0 or height <= 0:
		raise ValueError("empty rectangle")
	right = min(left + width, sleft + swidth)
	bottom = min(top + height, stop + sheight)
	left = max(left, sleft)
	top = max(top, stop)
	if right <= left or bottom <= top:
		raise ValueError("rectangle outside the screen")
	return left, top, right - left, bottom - top


def encodePng(image: wx.Image, maxSide: int = MAX_SIDE) -> tuple[bytes, int, int]:
	width, height = int(image.GetWidth()), int(image.GetHeight())
	if width <= 0 or height <= 0:
		raise ValueError("empty image")
	longest = max(width, height)
	if maxSide and longest > maxSide:
		factor = float(maxSide) / float(longest)
		newWidth = max(1, int(width * factor))
		newHeight = max(1, int(height * factor))
		image = image.Scale(newWidth, newHeight, wx.IMAGE_QUALITY_HIGH)
		width, height = newWidth, newHeight
	stream = io.BytesIO()
	if not image.SaveFile(stream, wx.BITMAP_TYPE_PNG):
		raise RuntimeError("could not encode PNG")
	return stream.getvalue(), width, height


def captureRect(left: int, top: int, width: int, height: int, maxSide: int = SCREEN_MAX_SIDE) -> tuple[bytes, int, int]:
	"""Captures a screen rectangle and returns ``(png, width, height)``.

	NVDA's screen curtain is lifted only for the blit itself and
	restored immediately after (see ``screencurtain``), so the screen
	is exposed for the shortest possible moment; encoding happens
	after the curtain is back.  Raises ``ScreenCurtainError`` when
	the curtain cannot be handled safely, instead of returning a
	black image.
	"""
	left, top, width, height = clampToScreen(left, top, width, height)
	with screencurtain.temporarilyDisabled():
		screen = wx.ScreenDC()
		bitmap = wx.Bitmap(width, height)
		memory = wx.MemoryDC(bitmap)
		try:
			memory.Blit(0, 0, width, height, screen, int(left), int(top))
		finally:
			memory.SelectObject(wx.NullBitmap)
		image = bitmap.ConvertToImage()
	return encodePng(image, maxSide)


def _locationRect(obj) -> tuple[int, int, int, int] | None:
	try:
		location = getattr(obj, "location", None)
		if not location:
			return None
		left, top, width, height = (int(value) for value in tuple(location)[:4])
	except Exception:
		return None
	if width <= 0 or height <= 0:
		return None
	return left, top, width, height


def _windowRect(obj) -> tuple[int, int, int, int] | None:
	handle = getattr(obj, "windowHandle", None)
	if not handle:
		return None
	try:
		import ctypes
		from ctypes import wintypes

		class RECT(ctypes.Structure):
			_fields_ = [
				("left", wintypes.LONG),
				("top", wintypes.LONG),
				("right", wintypes.LONG),
				("bottom", wintypes.LONG),
			]

		rect = RECT()
		if not ctypes.windll.user32.GetWindowRect(int(handle), ctypes.byref(rect)):
			return None
		width = rect.right - rect.left
		height = rect.bottom - rect.top
		if width <= 0 or height <= 0:
			return None
		return rect.left, rect.top, width, height
	except Exception:
		return None


def captureObject(obj, maxSide: int = SCREEN_MAX_SIDE) -> tuple[bytes, int, int]:
	"""Captures the object rectangle, then the window, then the screen."""
	rect = _locationRect(obj)
	if rect is None:
		rect = _windowRect(obj)
	if rect is None:
		return captureScreen(maxSide)
	return captureRect(*rect, maxSide=maxSide)


def captureWindow(obj, maxSide: int = SCREEN_MAX_SIDE) -> tuple[bytes, int, int]:
	rect = _windowRect(obj) or _locationRect(obj)
	if rect is None:
		return captureScreen(maxSide)
	return captureRect(*rect, maxSide=maxSide)


def captureScreen(maxSide: int = SCREEN_MAX_SIDE) -> tuple[bytes, int, int]:
	try:
		from api import getForegroundObject

		foreground = getForegroundObject()
		location = _locationRect(foreground)
		if location:
			x = location[0] + location[2] // 2
			y = location[1] + location[3] // 2
			return captureRect(*monitorRectAt(x, y), maxSide=maxSide)
	except Exception:
		pass
	return captureRect(*virtualScreenRect(), maxSide=maxSide)


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}


def firstImageFile(filenames) -> str:
	"""First copied file that looks like an image, or "" (pure, testable)."""
	for name in filenames or []:
		if os.path.splitext(str(name))[1].lower() in IMAGE_EXTENSIONS:
			return str(name)
	return ""


def classifyClipboard(hasBitmap: bool, filenames, text: str = "") -> str:
	"""Kind of clipboard content: bitmap, image-file, non-image-file, text, empty."""
	if hasBitmap:
		return "bitmap"
	if firstImageFile(filenames):
		return "image-file"
	if filenames:
		return "non-image-file"
	if (text or "").strip():
		return "text"
	return "empty"


def _readClipboard():
	"""(bitmap, filenames, text) read in a single clipboard opening."""
	if not wx.TheClipboard.Open():
		return None, [], ""
	try:
		bitmap = None
		data = wx.BitmapDataObject()
		if wx.TheClipboard.GetData(data):
			candidate = data.GetBitmap()
			if candidate and candidate.IsOk():
				bitmap = candidate
		filenames = []
		fileData = wx.FileDataObject()
		if wx.TheClipboard.GetData(fileData):
			filenames = list(fileData.GetFilenames() or [])
		text = ""
		textData = wx.TextDataObject()
		if wx.TheClipboard.GetData(textData):
			text = textData.GetText() or ""
		return bitmap, filenames, text
	except Exception:
		return None, [], ""
	finally:
		wx.TheClipboard.Close()


def _loadImageFile(path: str, maxSide: int):
	try:
		wx.InitAllImageHandlers()
		image = wx.Image(path)
		if image.IsOk():
			return encodePng(image, maxSide)
	except Exception:
		pass
	return None


def clipboardContent(maxSide: int = MAX_SIDE) -> dict:
	"""Clipboard content for Describe: {kind, image, filename, text}.

	Recognises a copied bitmap, a copied image file (Explorer Ctrl+C,
	CF_HDROP), a copied non-image file, plain text, or empty.
	"""
	bitmap, filenames, text = _readClipboard()
	kind = classifyClipboard(bitmap is not None, filenames, text)
	image = None
	filename = firstImageFile(filenames)
	if bitmap is not None:
		try:
			image = encodePng(bitmap.ConvertToImage(), maxSide)
		except Exception:
			image = None
		finally:
			try:
				bitmap.Destroy()
			except Exception:
				pass
	if image is None and filename:
		image = _loadImageFile(filename, maxSide)
		if image is not None:
			kind = "image-file"
	return {"kind": kind, "image": image, "filename": filename, "text": text}


def clipboardImage(maxSide: int = MAX_SIDE) -> tuple[bytes, int, int] | None:
	"""Returns the PNG of the clipboard image (bitmap or copied file), or None."""
	return clipboardContent(maxSide)["image"]


def hasClipboardImage() -> bool:
	bitmap, filenames, _text = _readClipboard()
	if bitmap is not None:
		try:
			bitmap.Destroy()
		except Exception:
			pass
		return True
	return bool(firstImageFile(filenames))
