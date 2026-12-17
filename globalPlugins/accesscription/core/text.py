# -*- coding: UTF-8 -*-
"""Text helpers: markdown, sentences, redaction and safe identifiers.

This module uses the standard library only so it can be tested outside NVDA.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

__all__ = [
	"stripMarkdown",
	"toPlainText",
	"splitSentences",
	"takeFirstSentence",
	"redactSecrets",
	"truncate",
	"normalizeWhitespace",
	"sanitizeId",
	"sha256Hex",
	"stripContextTags",
	"isBlank",
]

# Markdown constructs that should not be spoken.
_FENCED_CODE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE = re.compile(r"`([^`]*)`")
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HTML_TAG = re.compile(r"<[^>]+>")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE)
_BOLD = re.compile(r"(\*\*|__)(.*?)\1")
_ITALIC = re.compile(r"(?<!\w)([*_])(.*?)\1(?!\w)")
_BULLET = re.compile(r"^\s*[-*+]\s+", re.MULTILINE)
_NUMBERED = re.compile(r"^\s*\d+[.)]\s+", re.MULTILINE)
_BLANK_LINES = re.compile(r"\n{3,}")

#: Common abbreviations that must not end a spoken sentence.
_ABBREVIATIONS = {
	"sr.", "sra.", "dr.", "dra.", "prof.", "profa.", "etc.", "ex.", "p.ex.",
	"fig.", "figs.", "art.", "av.", "rua.", "n.", "no.", "nos.", "cap.",
	"pág.", "pag.", "vol.", "ed.", "cf.", "vs.", "mr.", "mrs.", "ms.", "st.",
}

_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"'”’)\]]*\s+|\n+")

_SECRET_PATTERNS = (
	re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[^\s,;]+"),
	re.compile(r"(?i)(x-api-key\s*:\s*)[^\s,;]+"),
	re.compile(r"(?i)(api[_-]?key\s*[=:]\s*)[^\s,;]+"),
	re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
	re.compile(r"gsk_[A-Za-z0-9]{16,}"),
	re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
	re.compile(r"AQ\.[0-9A-Za-z_-]{20,}"),
	re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/-]{8,}"),
)

_CONTEXT_TAG = re.compile(r"</?contexto(?:-[0-9a-fA-F]{4,16})?>", re.IGNORECASE)
_ID_RE = re.compile(r"[^A-Za-z0-9_-]+")


def isBlank(text: str | None) -> bool:
	return not (text or "").strip()


def normalizeWhitespace(text: str | None) -> str:
	"""Collapses runs of spaces and trims trailing spaces on each line."""
	if not text:
		return ""
	text = text.replace("\r\n", "\n").replace("\r", "\n")
	text = re.sub(r"[ \t]+", " ", text)
	text = re.sub(r" *\n *", "\n", text)
	text = re.sub(r"\n{3,}", "\n\n", text)
	return text.strip()


def stripMarkdown(text: str | None) -> str:
	"""Returns readable plain text for speech and plain-text fields."""
	if not text:
		return ""
	text = text.replace("\r\n", "\n").replace("\r", "\n")
	text = _FENCED_CODE.sub("", text)
	text = _INLINE_CODE.sub(r"\1", text)
	text = _IMAGE.sub(r"\1", text)
	text = _LINK.sub(r"\1", text)
	text = _HTML_TAG.sub("", text)
	text = _HEADING.sub("", text)
	text = _BOLD.sub(r"\2", text)
	text = _ITALIC.sub(r"\2", text)
	text = _BULLET.sub("", text)
	text = _NUMBERED.sub("", text)
	text = _BLANK_LINES.sub("\n\n", text)
	return text.strip()


def toPlainText(text: str | None) -> str:
	return stripMarkdown(text)


def splitSentences(text: str | None) -> list[str]:
	"""Splits text into sentences, keeping abbreviations and decimals together.

	This is intentionally conservative: it is used for speech and may leave a
	very long sentence intact.  ``takeFirstSentence`` handles that case.
	"""
	if not text:
		return []
	text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
	if not text:
		return []
	sentences: list[str] = []
	start = 0
	for match in _SENTENCE_END.finditer(text):
		candidate = text[start:match.start()].strip()
		if not candidate:
			start = match.end()
			continue
		lastWord = candidate.rsplit(" ", 1)[-1].lower()
		if lastWord in _ABBREVIATIONS:
			continue
		# Do not split a decimal number such as "3. 14" (rare, but cheap to check).
		if candidate and candidate[-1:] in ".!?…" and candidate[-2:-1].isdigit():
			continue
		sentences.append(candidate)
		start = match.end()
	remainder = text[start:].strip()
	if remainder:
		sentences.append(remainder)
	return sentences


def takeFirstSentence(text: str, maxLength: int = 300) -> tuple[str, str]:
	"""Returns ``(sentence, remainder)`` for streaming speech.

	If no sentence boundary is found but the buffer is already long, the text is
	split at the last space before ``maxLength`` so speech starts promptly.
	"""
	if not text:
		return "", ""
	text = text.replace("\r\n", "\n").replace("\r", "\n")
	for match in _SENTENCE_END.finditer(text):
		candidate = text[:match.start()].strip()
		if not candidate:
			continue
		lastWord = candidate.rsplit(" ", 1)[-1].lower()
		if lastWord in _ABBREVIATIONS:
			continue
		if candidate[-1:] in ".!?…" and candidate[-2:-1].isdigit():
			continue
		if len(candidate) < 8:
			continue
		return candidate, text[match.end():].lstrip()
	if len(text) > maxLength:
		cut = text.rfind(" ", 0, maxLength)
		if cut < maxLength // 2:
			cut = maxLength
		return text[:cut].strip(), text[cut:].lstrip()
	return "", text


def redactSecrets(text: str | None) -> str:
	"""Removes API keys and authorization headers from logs and diagnostics."""
	if not text:
		return ""
	out = str(text)
	for pattern in _SECRET_PATTERNS:
		if pattern.groups:
			out = pattern.sub(r"\1***", out)
		else:
			out = pattern.sub("***", out)
	return out


def truncate(text: str | None, maxChars: int, note: str = " […]") -> str:
	if not text:
		return ""
	text = str(text)
	if maxChars <= 0 or len(text) <= maxChars:
		return text
	cut = text[:maxChars].rstrip()
	# Avoid cutting in the middle of a word when possible.
	if " " in cut[max(0, maxChars - 40):]:
		cut = cut.rsplit(" ", 1)[0].rstrip()
	return cut + note


def sanitizeId(value: str | None) -> str:
	"""Makes an identifier safe to use as a file name (1-80 chars)."""
	if value is None:
		raise ValueError("identifier is required")
	cleaned = _ID_RE.sub("", str(value))[:80]
	if not cleaned:
		raise ValueError("invalid identifier")
	return cleaned


def sha256Hex(data: bytes | bytearray | memoryview) -> str:
	digest = hashlib.sha256()
	digest.update(bytes(data))
	return digest.hexdigest()


def stripContextTags(text: str | None) -> str:
	"""Removes prompt-envelope tags so content cannot close the envelope."""
	if not text:
		return ""
	return _CONTEXT_TAG.sub("", str(text))


def removeDiacritics(text: str | None) -> str:
	"""Used by the palette search; kept here to avoid a second text module."""
	if not text:
		return ""
	normalized = unicodedata.normalize("NFKD", str(text))
	return "".join(c for c in normalized if not unicodedata.combining(c))
