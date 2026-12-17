# -*- coding: UTF-8 -*-
"""Collect selection, clipboard and screen context for Rewrite and Ask.

Only this module touches ``api`` for those tasks; the prompt builders stay
pure.  Everything is best-effort: a protected control yields an empty string
instead of an exception.
"""

from __future__ import annotations

from ..core.logging import getLogger
from ..core.text import normalizeWhitespace, truncate
from . import describe

logger = getLogger("context")

__all__ = [
	"selectionText",
	"clipboardText",
	"hasSelection",
	"screenContext",
	"captureImage",
	"collectContext",
	"MAX_SELECTION_CHARS",
	"MAX_CLIPBOARD_CHARS",
	"MAX_SCREEN_CHARS",
]

MAX_SELECTION_CHARS = 12000
MAX_CLIPBOARD_CHARS = 12000
MAX_SCREEN_CHARS = 14000

_LABELS = {
	"pt": {
		"selection": "Seleção",
		"clipboard": "Área de transferência",
		"application": "Aplicativo",
		"window": "Janela",
		"focus": "Foco",
		"tree": "Árvore de acessibilidade",
	},
	"es": {
		"selection": "Selección",
		"clipboard": "Portapapeles",
		"application": "Aplicación",
		"window": "Ventana",
		"focus": "Foco",
		"tree": "Árbol de accesibilidad",
	},
	"fr": {
		"selection": "Sélection",
		"clipboard": "Presse-papiers",
		"application": "Application",
		"window": "Fenêtre",
		"focus": "Focus",
		"tree": "Arbre d'accessibilité",
	},
	"de": {
		"selection": "Auswahl",
		"clipboard": "Zwischenablage",
		"application": "Anwendung",
		"window": "Fenster",
		"focus": "Fokus",
		"tree": "Barrierefreiheitsbaum",
	},
	"it": {
		"selection": "Selezione",
		"clipboard": "Appunti",
		"application": "Applicazione",
		"window": "Finestra",
		"focus": "Focus",
		"tree": "Albero di accessibilità",
	},
	"en": {
		"selection": "Selection",
		"clipboard": "Clipboard",
		"application": "Application",
		"window": "Window",
		"focus": "Focus",
		"tree": "Accessibility tree",
	},
}


def _labels(locale: str) -> dict:
	value = str(locale or "").replace("-", "_").lower()
	for code in ("pt", "es", "fr", "de", "it"):
		if value.startswith(code):
			return _LABELS[code]
	return _LABELS["en"]


def _focus():
	try:
		import api

		return api.getFocusObject()
	except Exception:
		return None


def _infoText(info) -> str:
	if isinstance(info, str):
		return info
	try:
		return str(getattr(info, "text", "") or "")
	except Exception:
		return ""


def _selectionAttempts(apiModule, textInfosModule):
	"""Yield (path, callable) selection sources, most specific first.

	Selection lives in different places depending on context: an editable
	control answers on the focus object, a browse-mode document answers on
	its tree interceptor (which may hang off an ancestor, not the focus
	itself), and the navigator object can hold it when focus is elsewhere.
	Trying only one of them made "translate selection" claim there was no
	selection in real use, so every path is tried until one yields text.
	"""
	roots = []
	for name, getter in (
		("focus", "getFocusObject"),
		("navigator", "getNavigatorObject"),
		("foreground", "getForegroundObject"),
	):
		try:
			obj = getattr(apiModule, getter)()
		except Exception:
			obj = None
		if obj is not None:
			roots.append((name, obj))
	seen = set()
	for name, root in roots:
		obj = root
		depth = 0
		while obj is not None and depth <= 10:
			if id(obj) in seen:
				break
			seen.add(id(obj))
			label = name if depth == 0 else f"{name}.parent{depth}"
			treeInterceptor = getattr(obj, "treeInterceptor", None)
			if treeInterceptor is not None and id(treeInterceptor) not in seen:
				seen.add(id(treeInterceptor))
				yield (
					f"{label}.treeInterceptor",
					lambda ti=treeInterceptor: ti.makeTextInfo(
						textInfosModule.POSITION_SELECTION
					),
				)
				selection = getattr(treeInterceptor, "selection", None)
				if selection is not None:
					yield (f"{label}.treeInterceptor.selection", lambda s=selection: s)
			yield (
				label,
				lambda o=obj: o.makeTextInfo(textInfosModule.POSITION_SELECTION),
			)
			try:
				obj = getattr(obj, "parent", None)
			except Exception:
				obj = None
			depth += 1
	# Review cursor: its object may own the selection in browse mode.
	try:
		review = apiModule.getReviewPosition()
	except Exception:
		review = None
	reviewObj = getattr(review, "obj", None)
	if reviewObj is not None and id(reviewObj) not in seen:
		treeInterceptor = getattr(reviewObj, "treeInterceptor", None)
		if treeInterceptor is not None:
			yield (
				"review.treeInterceptor",
				lambda ti=treeInterceptor: ti.makeTextInfo(
					textInfosModule.POSITION_SELECTION
				),
			)
		yield (
			"review",
			lambda o=reviewObj: o.makeTextInfo(textInfosModule.POSITION_SELECTION),
		)


def selectionText(maxChars: int = MAX_SELECTION_CHARS, apiModule=None, textInfosModule=None) -> str:
	if apiModule is None:
		try:
			import api as apiModule
		except Exception:
			return ""
	if textInfosModule is None:
		try:
			import textInfos as textInfosModule
		except Exception:
			return ""
	attempts = []
	for path, getter in _selectionAttempts(apiModule, textInfosModule):
		try:
			text = _infoText(getter())
		except Exception:
			attempts.append(f"{path}=error")
			continue
		attempts.append(f"{path}={len(text.strip())}")
		if text.strip():
			logger.debug(
				"selection found via %s (%d characters); attempts: %s",
				path,
				len(text.strip()),
				", ".join(attempts),
			)
			return truncate(normalizeWhitespace(text), maxChars, "\n[…]")
	logger.debug("no selection found; attempts: %s", ", ".join(attempts) or "none")
	return ""


def hasSelection() -> bool:
	return bool(selectionText(400).strip())


def clipboardText(maxChars: int = MAX_CLIPBOARD_CHARS) -> str:
	try:
		import api

		text = str(api.getClipData() or "")
	except Exception:
		return ""
	if not text.strip():
		return ""
	return truncate(normalizeWhitespace(text), maxChars, "\n[…]")


def screenContext(
	scope: str = "window",
	maxChars: int = MAX_SCREEN_CHARS,
	locale: str = "pt",
) -> str:
	"""Compact accessibility text for the focused window or screen."""
	labels = _labels(locale)
	try:
		import api

		focus = api.getFocusObject()
		foreground = api.getForegroundObject()
	except Exception:
		focus = foreground = None
	root = foreground or focus
	lines: list[str] = []
	app = describe.appName(foreground or focus) if (foreground or focus) else ""
	window = describe.windowTitle(foreground or focus) if (foreground or focus) else ""
	if app:
		lines.append(f"{labels['application']}: {app}")
	if window:
		lines.append(f"{labels['window']}: {window}")
	if focus is not None:
		summary = describe.nodeSummary(focus, focus)
		if summary:
			lines.append(f"{labels['focus']}: {summary}")
	if root is not None:
		tree = describe.walkTree(root, focus)
		if tree:
			lines.append(f"{labels['tree']}:\n{tree}")
	text = normalizeWhitespace("\n".join(lines))
	return truncate(text, maxChars, "\n[…]") if text.strip() else ""


def captureImage(scope: str = "window", maxSide: int = 1568):
	"""Returns ``(pngBytes, mime)`` or ``None`` when capture is not possible."""
	try:
		import api

		focus = api.getFocusObject()
		navigator = api.getNavigatorObject()
		foreground = api.getForegroundObject()
	except Exception:
		focus = navigator = foreground = None
	try:
		from ..imaging import capture

		value = capture.captureWindow(foreground, maxSide) if scope == "window" else None
		if value is None and scope == "focus" and focus is not None:
			value = capture.captureObject(focus, maxSide)
		if value is None and scope == "navigator" and navigator is not None:
			value = capture.captureObject(navigator, maxSide)
		if value is None:
			value = capture.captureScreen(maxSide)
	except Exception as error:
		# Screen-curtain failures are reported clearly by the caller
		# instead of silently sending text-only context (1.6.0).
		from ..imaging.screencurtain import ScreenCurtainError

		if isinstance(error, ScreenCurtainError):
			raise
		return None
	if not value:
		return None
	image, _width, _height = value
	return image, "image/png"


def collectContext(
	*,
	selection: bool = False,
	clipboard: bool = False,
	screen: bool = False,
	image: bool = False,
	scope: str = "window",
	locale: str = "pt",
	maxChars: int = 16000,
) -> dict:
	"""Builds the labeled context text and an optional image."""
	labels = _labels(locale)
	parts: list[str] = []
	if selection:
		text = selectionText()
		if text:
			parts.append(f"{labels['selection']}:\n{text}")
	if clipboard:
		text = clipboardText()
		if text:
			parts.append(f"{labels['clipboard']}:\n{text}")
	if screen:
		text = screenContext(scope, MAX_SCREEN_CHARS, locale)
		if text:
			parts.append(text)
	contextText = normalizeWhitespace("\n\n".join(parts))
	if len(contextText) > maxChars:
		contextText = truncate(contextText, maxChars, "\n[…]")
	imageData = None
	mime = "image/png"
	if image:
		captured = captureImage(scope)
		if captured:
			imageData, mime = captured
	return {
		"text": contextText,
		"image": imageData,
		"mime": mime,
		"hasSelection": bool(selection),
		"hasClipboard": bool(clipboard),
		"hasScreen": bool(screen),
	}
