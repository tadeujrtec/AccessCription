# -*- coding: UTF-8 -*-
"""The Describe task: snapshot the screen, build context and call a provider.

The module keeps the pure text/tree helpers separate from the NVDA imports so
they can be unit tested.  ``captureSnapshot`` is the only entry point that uses
``api``/``controlTypes``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..core.errors import E_IMAGE, ProviderError
from ..core.logging import getLogger
from ..core.text import normalizeWhitespace, truncate

__all__ = [
	"Snapshot",
	"captureSnapshot",
	"resolveScope",
	"smartScope",
	"isGraphic",
	"walkTree",
	"nodeSummary",
	"formatContext",
	"appName",
	"windowTitle",
]

logger = getLogger("describe")

MAX_CONTEXT_CHARS = 14000
MAX_TREE_NODES = 120
MAX_CHILDREN = 40
MAX_DEPTH = 5
MAX_FIELD_CHARS = 140

_WANTED_STATES = {
	"FOCUSED",
	"SELECTED",
	"CHECKED",
	"HALFCHECKED",
	"PRESSED",
	"EXPANDED",
	"COLLAPSED",
	"UNAVAILABLE",
	"READONLY",
	"REQUIRED",
	"INVALID",
	"VISITED",
	"BUSY",
	"OFFSCREEN",
}

_SCOPE_LABELS = {
	"pt": {
		"screen": "tela inteira",
		"window": "janela",
		"focus": "elemento em foco",
		"navigator": "objeto do navegador",
		"clipboard": "área de transferência",
	},
	"es": {
		"screen": "pantalla completa",
		"window": "ventana",
		"focus": "elemento enfocado",
		"navigator": "objeto navegador",
		"clipboard": "portapapeles",
	},
	"fr": {
		"screen": "écran entier",
		"window": "fenêtre",
		"focus": "élément focalisé",
		"navigator": "objet navigateur",
		"clipboard": "presse-papiers",
	},
	"de": {
		"screen": "ganzer Bildschirm",
		"window": "Fenster",
		"focus": "fokussiertes Element",
		"navigator": "Navigator-Objekt",
		"clipboard": "Zwischenablage",
	},
	"it": {
		"screen": "schermo intero",
		"window": "finestra",
		"focus": "elemento con il focus",
		"navigator": "oggetto navigatore",
		"clipboard": "appunti",
	},
	"en": {
		"screen": "whole screen",
		"window": "window",
		"focus": "focused element",
		"navigator": "navigator object",
		"clipboard": "clipboard",
	},
}

_CONTEXT_LABELS = {
	"pt": {
		"app": "Aplicativo",
		"window": "Janela",
		"scope": "Escopo",
		"focus": "Foco",
		"selection": "Seleção",
		"clipboard": "Texto da área de transferência",
		"tree": "Árvore de acessibilidade",
		"notes": "Observações",
		"image": "Imagem anexada",
	},
	"es": {
		"app": "Aplicación",
		"window": "Ventana",
		"scope": "Alcance",
		"focus": "Foco",
		"selection": "Selección",
		"clipboard": "Texto del portapapeles",
		"tree": "Árbol de accesibilidad",
		"notes": "Observaciones",
		"image": "Imagen adjunta",
	},
	"fr": {
		"app": "Application",
		"window": "Fenêtre",
		"scope": "Portée",
		"focus": "Focus",
		"selection": "Sélection",
		"clipboard": "Texte du presse-papiers",
		"tree": "Arbre d'accessibilité",
		"notes": "Remarques",
		"image": "Image jointe",
	},
	"de": {
		"app": "Anwendung",
		"window": "Fenster",
		"scope": "Bereich",
		"focus": "Fokus",
		"selection": "Auswahl",
		"clipboard": "Text aus der Zwischenablage",
		"tree": "Barrierefreiheitsbaum",
		"notes": "Anmerkungen",
		"image": "Angehängtes Bild",
	},
	"it": {
		"app": "Applicazione",
		"window": "Finestra",
		"scope": "Ambito",
		"focus": "Focus",
		"selection": "Selezione",
		"clipboard": "Testo degli appunti",
		"tree": "Albero di accessibilità",
		"notes": "Osservazioni",
		"image": "Immagine allegata",
	},
	"en": {
		"app": "Application",
		"window": "Window",
		"scope": "Scope",
		"focus": "Focus",
		"selection": "Selection",
		"clipboard": "Clipboard text",
		"tree": "Accessibility tree",
		"notes": "Notes",
		"image": "Attached image",
	},
}


@dataclass
class Snapshot:
	scope: str = "window"
	image: bytes | None = None
	mime: str = "image/png"
	width: int = 0
	height: int = 0
	appName: str = ""
	windowTitle: str = ""
	focusSummary: str = ""
	selection: str = ""
	clipboardText: str = ""
	clipboardKind: str = ""
	clipboardFile: str = ""
	treeText: str = ""
	notes: list[str] = field(default_factory=list)

	@property
	def hasImage(self) -> bool:
		return bool(self.image)

	@property
	def kind(self) -> str:
		return "image" if self.image else "text"

	def contextText(self, locale: str = "pt") -> str:
		return formatContext(self, locale)


def _locale(locale: str | None) -> str:
	value = (locale or "").replace("-", "_").lower()
	for code in ("pt", "es", "fr", "de", "it"):
		if value.startswith(code):
			return code
	return "en"


def _clean(value, maxChars: int = MAX_FIELD_CHARS) -> str:
	if value is None:
		return ""
	text = str(value).replace("\r", " ").replace("\n", " ")
	text = re.sub(r"[ \t]+", " ", text).strip()
	return truncate(text, maxChars, "…")


def _safeAttr(obj, name: str, default=None):
	try:
		return getattr(obj, name)
	except Exception:
		return default


def _roleText(obj) -> str:
	text = _safeAttr(obj, "roleText", None)
	if text:
		return _clean(text, 60)
	try:
		import controlTypes

		role = _safeAttr(obj, "role", None)
		if role is None:
			return ""
		try:
			return _clean(controlTypes.Role(role).displayString, 60)
		except Exception:
			return _clean(role, 60)
	except Exception:
		return ""


def _statesText(obj) -> str:
	try:
		states = _safeAttr(obj, "states", None)
		if not states:
			return ""
		names: list[str] = []
		for state in states:
			name = str(getattr(state, "name", "") or "").upper()
			if name and name not in _WANTED_STATES:
				continue
			display = _safeAttr(state, "displayString", "") or name.lower()
			display = _clean(display, 40)
			if display and display not in names:
				names.append(display)
		return ", ".join(names[:8])
	except Exception:
		return ""


def isGraphic(obj) -> bool:
	if obj is None:
		return False
	try:
		import controlTypes

		role = _safeAttr(obj, "role", None)
		roleClass = getattr(controlTypes, "Role", None)
		if roleClass is None:
			return False
		candidates = []
		for name in ("GRAPHIC", "IMAGE", "CHART", "IMAGEMAP"):
			value = getattr(roleClass, name, None)
			if value is not None:
				candidates.append(value)
		return role in candidates
	except Exception:
		return False


def _isFocused(obj, focusObj) -> bool:
	if obj is None:
		return False
	if focusObj is not None and obj is focusObj:
		return True
	states = _safeAttr(obj, "states", None)
	if not states:
		return False
	try:
		import controlTypes

		focused = getattr(controlTypes.State, "FOCUSED", None)
		return focused is not None and focused in states
	except Exception:
		return False


def _isInvisible(obj) -> bool:
	states = _safeAttr(obj, "states", None)
	if not states:
		return False
	try:
		import controlTypes

		invisible = getattr(controlTypes.State, "INVISIBLE", None)
		return invisible is not None and invisible in states
	except Exception:
		return False


def _nodeLine(obj, depth: int = 0, focusObj=None) -> str:
	role = _roleText(obj)
	name = _clean(_safeAttr(obj, "name", ""))
	value = _clean(_safeAttr(obj, "value", ""))
	description = _clean(_safeAttr(obj, "description", ""))
	states = _statesText(obj)
	level = _safeAttr(obj, "level", None)
	position = _clean(_safeAttr(obj, "positionInfo", ""), 60)
	parts = [part for part in (role, name) if part]
	line = ": ".join(parts) if len(parts) > 1 else (parts[0] if parts else "elemento")
	if value and value != name:
		line += f" = {value}"
	if description and description != name:
		line += f" ({description})"
	if level not in (None, 0, ""):
		line += f" nível {level}"
	if position:
		line += f" [{position}]"
	if states:
		line += f" {{{states}}}"
	if _isFocused(obj, focusObj):
		line += " [FOCUS]"
	return f"{'  ' * max(0, depth)}- {line}"


def nodeSummary(obj, focusObj=None) -> str:
	if obj is None:
		return ""
	try:
		line = _nodeLine(obj, 0, focusObj)
	except Exception:
		return ""
	return line[2:] if line.startswith("- ") else line


def _children(obj) -> list:
	try:
		count = int(_safeAttr(obj, "childCount", 0) or 0)
	except Exception:
		count = 0
	if count <= 0:
		return []
	result = []
	for index in range(min(count, MAX_CHILDREN)):
		try:
			child = obj.getChild(index)
		except Exception:
			child = None
		if child is not None:
			result.append(child)
	return result


def walkTree(root, focusObj=None, maxNodes: int = MAX_TREE_NODES, maxDepth: int = MAX_DEPTH) -> str:
	"""Depth-first, bounded accessibility tree used as extra screen context."""
	if root is None:
		return ""
	lines: list[str] = []
	seen: set[int] = set()
	stack = [(root, 0)]
	truncated = False
	while stack:
		obj, depth = stack.pop()
		if obj is None:
			continue
		marker = id(obj)
		if marker in seen:
			continue
		seen.add(marker)
		focused = _isFocused(obj, focusObj)
		if _isInvisible(obj) and not focused and depth > 0:
			continue
		if len(lines) >= maxNodes:
			truncated = True
			break
		try:
			lines.append(_nodeLine(obj, depth, focusObj))
		except Exception:
			continue
		if depth >= maxDepth:
			continue
		children = _children(obj)
		for child in reversed(children):
			stack.append((child, depth + 1))
	if truncated:
		lines.append("  […]")
	return "\n".join(lines)


def _selectionText(focus) -> str:
	# Same robust selection lookup as translate/rewrite (focus, browse-mode
	# tree interceptor, navigator, review); imported lazily to avoid a
	# circular import, since context imports this module.
	try:
		from . import context as contextTask

		return _clean(contextTask.selectionText(1200), 1200)
	except Exception:
		return ""


def _clipboardText() -> str:
	try:
		import api

		return _clean(api.getClipData() or "", 2000)
	except Exception:
		return ""


def _appName(obj) -> str:
	module = _safeAttr(obj, "appModule", None)
	if module is None:
		return ""
	return _clean(_safeAttr(module, "productName", "") or _safeAttr(module, "appName", ""), 80)


def _windowTitle(obj) -> str:
	for name in ("name", "windowText", "description"):
		value = _clean(_safeAttr(obj, name, ""), 160)
		if value:
			return value
	return ""


def appName(obj) -> str:
	"""Public wrapper used by the Ask context collector."""
	return _appName(obj)


def windowTitle(obj) -> str:
	"""Public wrapper used by the Ask context collector."""
	return _windowTitle(obj)


def resolveScope(scope: str, focus=None, clipboardHasImage: bool = False) -> str:
	scope = (scope or "auto").strip().lower()
	if scope in {"focus", "navigator", "window", "screen", "clipboard"}:
		return scope
	if clipboardHasImage:
		return "clipboard"
	if isGraphic(focus):
		return "focus"
	return "window"


def smartScope() -> str:
	"""The first palette action: clipboard image, focused graphic, or window."""
	try:
		import api

		focus = api.getFocusObject()
	except Exception:
		focus = None
	hasImage = False
	try:
		from ..imaging.capture import hasClipboardImage

		hasImage = hasClipboardImage()
	except Exception:
		hasImage = False
	return resolveScope("auto", focus, hasImage)


def _captureForScope(scope: str, focus, navigator, foreground, maxSide: int, screenMaxSide: int = 1568):
	from ..imaging import capture

	if scope == "clipboard":
		return capture.clipboardImage(maxSide)
	if scope == "focus" and focus is not None:
		return capture.captureObject(focus, screenMaxSide)
	if scope == "navigator" and navigator is not None:
		return capture.captureObject(navigator, screenMaxSide)
	if scope == "screen":
		return capture.captureScreen(screenMaxSide)
	if foreground is not None:
		return capture.captureWindow(foreground, screenMaxSide)
	return capture.captureScreen(screenMaxSide)


def captureSnapshot(
	scope: str = "auto",
	includeTree: str = "auto",
	maxSide: int = 1024,
	screenMaxSide: int = 1568,
	locale: str = "pt",
) -> Snapshot:
	"""Collects image, accessibility tree and focus information.

	Must run on the NVDA main thread.  No network call happens here.
	"""
	import api

	focus = navigator = foreground = None
	try:
		focus = api.getFocusObject()
	except Exception:
		pass
	try:
		navigator = api.getNavigatorObject()
	except Exception:
		pass
	try:
		foreground = api.getForegroundObject()
	except Exception:
		pass

	clipboardImage = None
	clipboardKind = ""
	clipboardFile = ""
	if (scope or "auto").strip().lower() in {"auto", "clipboard"}:
		try:
			from ..imaging.capture import clipboardContent

			content = clipboardContent(maxSide)
			clipboardImage = content.get("image")
			clipboardKind = content.get("kind") or ""
			clipboardFile = content.get("filename") or ""
		except Exception:
			clipboardImage = None

	scope = resolveScope(scope, focus, bool(clipboardImage))
	snapshot = Snapshot(scope=scope, clipboardKind=clipboardKind, clipboardFile=clipboardFile)
	if foreground is not None:
		snapshot.appName = _appName(foreground)
		snapshot.windowTitle = _windowTitle(foreground)
	elif focus is not None:
		snapshot.appName = _appName(focus)
		snapshot.windowTitle = _windowTitle(focus)

	captured = None
	if scope == "clipboard":
		if clipboardImage:
			captured = clipboardImage
		elif clipboardKind == "non-image-file":
			pass  # plugin warns clearly; do not describe a file name as text
		else:
			snapshot.clipboardText = _clipboardText()
			if snapshot.clipboardText and not snapshot.clipboardKind:
				snapshot.clipboardKind = "text"
	else:
		try:
			captured = _captureForScope(scope, focus, navigator, foreground, maxSide, screenMaxSide)
		except Exception as error:
			# A screen-curtain failure must reach the user as a clear
			# warning, never as a description of a black screen (or a
			# silent tree-only description) (1.6.0).
			from ..imaging.screencurtain import ScreenCurtainError

			if isinstance(error, ScreenCurtainError):
				raise
			snapshot.notes.append(str(error))
			logger.debug("describe capture failed scope=%s: %s", scope, error)

	if captured:
		snapshot.image, snapshot.width, snapshot.height = captured
		snapshot.mime = "image/png"

	includeTree = (includeTree or "auto").strip().lower()
	wantTree = includeTree == "always" or (
		includeTree == "auto" and scope in {"window", "screen", "focus", "navigator"}
	)
	if wantTree:
		root = foreground if foreground is not None else focus
		try:
			snapshot.treeText = walkTree(root, focus)
		except Exception as error:
			snapshot.notes.append(str(error))
			logger.debug("describe tree failed: %s", error)

	if focus is not None:
		snapshot.focusSummary = nodeSummary(focus, focus)
		snapshot.selection = _selectionText(focus)

	if scope != "clipboard" and not snapshot.image and not snapshot.treeText and not snapshot.clipboardText and not snapshot.focusSummary:
		raise ProviderError(E_IMAGE, "nothing to describe")
	return snapshot


def formatContext(snapshot: Snapshot, locale: str = "pt") -> str:
	loc = _locale(locale)
	labels = _CONTEXT_LABELS[loc]
	scopeLabels = _SCOPE_LABELS[loc]
	lines: list[str] = []
	if snapshot.appName:
		lines.append(f"{labels['app']}: {snapshot.appName}")
	if snapshot.windowTitle:
		lines.append(f"{labels['window']}: {snapshot.windowTitle}")
	lines.append(f"{labels['scope']}: {scopeLabels.get(snapshot.scope, snapshot.scope)}")
	if snapshot.image:
		lines.append(f"{labels['image']}: {snapshot.width}x{snapshot.height}")
	if snapshot.focusSummary:
		lines.append(f"{labels['focus']}: {snapshot.focusSummary}")
	if snapshot.selection:
		lines.append(f"{labels['selection']}: {snapshot.selection}")
	if snapshot.clipboardText:
		lines.append(f"{labels['clipboard']}:\n{snapshot.clipboardText}")
	if snapshot.treeText:
		lines.append(f"{labels['tree']}:\n{snapshot.treeText}")
	if snapshot.notes:
		lines.append(f"{labels['notes']}: " + "; ".join(_clean(note, 200) for note in snapshot.notes))
	text = normalizeWhitespace("\n".join(lines))
	if len(text) > MAX_CONTEXT_CHARS:
		text = truncate(text, MAX_CONTEXT_CHARS, "\n[…]")
	return text
