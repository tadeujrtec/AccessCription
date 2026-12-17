# -*- coding: UTF-8 -*-
"""Encrypted local history: one JSON file per artifact or conversation.

NVDA's Python has no ``sqlite3``, so every item is a small JSON document
protected with DPAPI (or a plain codec in tests and on non-Windows systems).
The index is a single encrypted list of metadata; if it is damaged it is
rebuilt by scanning the item folders.  Nothing here imports NVDA or wx.
"""

from __future__ import annotations

import json
import os
import secrets as _secrets
import shutil
import threading
import time

from .crypto import defaultCodec
from .text import normalizeWhitespace, sanitizeId, truncate

__all__ = [
	"HistoryStore",
	"KIND_ARTIFACT",
	"KIND_THREAD",
	"makeTitle",
	"makeSummary",
]

KIND_ARTIFACT = "artifact"
KIND_THREAD = "thread"
_KINDS = (KIND_ARTIFACT, KIND_THREAD)
_KIND_FOLDER = {KIND_ARTIFACT: "artifacts", KIND_THREAD: "threads"}


def _now() -> int:
	return int(time.time())


def makeTitle(text: str | None, fallback: str = "") -> str:
	"""First meaningful line, shortened; used for the history list."""
	raw = normalizeWhitespace(text or "")
	if not raw:
		return fallback or "—"
	line = raw.split("\n", 1)[0].strip()
	return truncate(line, 70, "…") or fallback or "—"


def makeSummary(text: str | None, maxChars: int = 180) -> str:
	raw = normalizeWhitespace(text or "")
	if not raw:
		return ""
	oneLine = normalizeWhitespace(raw.replace("\n", " "))
	return truncate(oneLine, maxChars, "…")


def _newId(prefix: str) -> str:
	return sanitizeId(f"{prefix}-{_secrets.token_hex(6)}")


class HistoryStore:
	"""Encrypted artifacts and conversation threads under ``<dataDir>/history``."""

	_lock = threading.RLock()

	def __init__(
		self,
		dataDir: str,
		codec=None,
		enabled: bool = True,
		saveDictations: bool = True,
	):
		self.root = os.path.join(dataDir, "history")
		self.indexPath = os.path.join(self.root, "index.json")
		self.bakPath = self.indexPath + ".bak"
		self.enabled = bool(enabled)
		self.saveDictations = bool(saveDictations)
		self._codec = codec or defaultCodec()
		self._index: list[dict] | None = None
		for folder in _KINDS:
			os.makedirs(self._folder(folder), exist_ok=True)

	# -- low level -------------------------------------------------------

	def _folder(self, kind: str) -> str:
		return os.path.join(self.root, _KIND_FOLDER[kind])

	def _itemPath(self, kind: str, itemId: str) -> str:
		clean = sanitizeId(itemId)
		return os.path.join(self._folder(kind), clean + ".json")

	def _protect(self, raw: bytes) -> bytes:
		return self._codec.protect(raw)

	def _unprotect(self, raw: bytes) -> bytes:
		return self._codec.unprotect(raw)

	def _writeFile(self, path: str, payload: dict) -> None:
		folder = os.path.dirname(path)
		if folder and not os.path.isdir(folder):
			os.makedirs(folder, exist_ok=True)
		raw = json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8")
		data = self._protect(raw)
		tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
		with open(tmp, "wb") as handle:
			handle.write(data)
		os.replace(tmp, path)

	def _readFile(self, path: str) -> dict | None:
		try:
			with open(path, "rb") as handle:
				raw = handle.read()
		except OSError:
			return None
		try:
			payload = json.loads(self._unprotect(raw).decode("utf-8"))
		except (ValueError, UnicodeError):
			return None
		return payload if isinstance(payload, dict) else None

	# -- index -----------------------------------------------------------

	def _cleanEntry(self, entry) -> dict | None:
		if not isinstance(entry, dict):
			return None
		kind = str(entry.get("kind") or KIND_ARTIFACT)
		if kind not in _KINDS:
			return None
		try:
			itemId = sanitizeId(entry.get("id"))
		except ValueError:
			return None
		out = {
			"id": itemId,
			"kind": kind,
			"title": str(entry.get("title") or "—")[:200],
			"task": str(entry.get("task") or ""),
			"created": int(entry.get("created") or 0),
			"updated": int(entry.get("updated") or entry.get("created") or 0),
			"pinned": bool(entry.get("pinned")),
			"provider": str(entry.get("provider") or ""),
			"model": str(entry.get("model") or ""),
			"summary": str(entry.get("summary") or "")[:400],
		}
		return out

	def _loadIndex(self) -> list[dict]:
		with self._lock:
			if self._index is not None:
				return self._index
			for path in (self.indexPath, self.bakPath):
				if not os.path.isfile(path):
					continue
				try:
					with open(path, "rb") as handle:
						raw = self._unprotect(handle.read())
					data = json.loads(raw.decode("utf-8"))
				except (OSError, ValueError, UnicodeError):
					continue
				if isinstance(data, list):
					entries = [entry for entry in (self._cleanEntry(item) for item in data) if entry]
					self._index = entries
					return self._index
			self._index = self._rebuildIndex()
			return self._index

	def _saveIndex(self) -> None:
		with self._lock:
			raw = json.dumps(self._index or [], ensure_ascii=False, indent=1).encode("utf-8")
			data = self._protect(raw)
			folder = os.path.dirname(self.indexPath)
			if folder and not os.path.isdir(folder):
				os.makedirs(folder, exist_ok=True)
			try:
				if os.path.isfile(self.indexPath):
					shutil.copyfile(self.indexPath, self.bakPath)
			except OSError:
				pass
			tmp = f"{self.indexPath}.{os.getpid()}.{threading.get_ident()}.tmp"
			with open(tmp, "wb") as handle:
				handle.write(data)
			os.replace(tmp, self.indexPath)

	def _rebuildIndex(self) -> list[dict]:
		entries: list[dict] = []
		for kind in _KINDS:
			folder = self._folder(kind)
			try:
				names = sorted(os.listdir(folder))
			except OSError:
				continue
			for name in names:
				if not name.endswith(".json"):
					continue
				item = self._readFile(os.path.join(folder, name))
				if not item or str(item.get("kind") or kind) != kind:
					continue
				entry = self._cleanEntry(item)
				if entry:
					entries.append(entry)
		entries.sort(key=lambda entry: entry["created"], reverse=True)
		return entries

	def _find(self, itemId: str) -> dict | None:
		try:
			clean = sanitizeId(itemId)
		except ValueError:
			return None
		for entry in self._loadIndex():
			if entry["id"] == clean:
				return entry
		return None

	def _upsertIndex(self, entry: dict) -> None:
		index = self._loadIndex()
		index[:] = [item for item in index if item["id"] != entry["id"]]
		index.append(entry)
		index.sort(key=lambda item: (item.get("pinned", False), item.get("updated", 0)), reverse=True)
		self._saveIndex()

	def _removeIndex(self, itemId: str) -> None:
		index = self._loadIndex()
		index[:] = [item for item in index if item["id"] != itemId]
		self._saveIndex()

	# -- public API ------------------------------------------------------

	def setEnabled(self, enabled: bool) -> None:
		with self._lock:
			self.enabled = bool(enabled)

	def setSaveDictations(self, enabled: bool) -> None:
		with self._lock:
			self.saveDictations = bool(enabled)

	def list(self, kind: str | None = None) -> list[dict]:
		with self._lock:
			entries = [dict(entry) for entry in self._loadIndex()]
		if kind in _KINDS:
			entries = [entry for entry in entries if entry["kind"] == kind]
		entries.sort(key=lambda item: (item.get("pinned", False), item.get("updated", 0)), reverse=True)
		return entries

	def get(self, itemId: str) -> dict | None:
		with self._lock:
			entry = self._find(itemId)
			if entry is None:
				return None
			item = self._readFile(self._itemPath(entry["kind"], entry["id"]))
		if item is None:
			return None
		item["kind"] = entry["kind"]
		item["id"] = entry["id"]
		item.setdefault("title", entry["title"])
		item.setdefault("pinned", entry["pinned"])
		return item

	def _shouldSave(self, task: str) -> bool:
		if not self.enabled:
			return False
		if task == "dictate" and not self.saveDictations:
			return False
		return True

	def saveArtifact(
		self,
		task: str,
		text: str,
		*,
		title: str = "",
		provider: str = "",
		model: str = "",
		meta: dict | None = None,
		pinned: bool = False,
	) -> str | None:
		"""Stores a describe/dictate/rewrite result. Returns the id or ``None``."""
		if not self._shouldSave(task):
			return None
		text = str(text or "")
		now = _now()
		itemId = _newId("art")
		item = {
			"id": itemId,
			"kind": KIND_ARTIFACT,
			"task": task,
			"title": title or makeTitle(text, task),
			"text": text,
			"summary": makeSummary(text),
			"created": now,
			"updated": now,
			"pinned": bool(pinned),
			"provider": provider,
			"model": model,
			"meta": dict(meta or {}),
		}
		with self._lock:
			self._writeFile(self._itemPath(KIND_ARTIFACT, itemId), item)
			self._upsertIndex(self._cleanEntry(item) or {})
		return itemId

	def saveThread(self, thread: dict) -> str | None:
		"""Creates or replaces a conversation thread. Returns the id."""
		if not self.enabled:
			return None
		thread = dict(thread or {})
		itemId = str(thread.get("id") or "").strip()
		now = _now()
		if not itemId:
			itemId = _newId("th")
		itemId = sanitizeId(itemId)
		thread.setdefault("kind", KIND_THREAD)
		thread["id"] = itemId
		thread["kind"] = KIND_THREAD
		thread.setdefault("title", "—")
		thread.setdefault("created", now)
		thread["updated"] = now
		thread.setdefault("pinned", False)
		turns = thread.get("turns")
		thread["turns"] = turns if isinstance(turns, list) else []
		thread.setdefault("summary", "")
		text = "\n".join(str(turn.get("text") or "") for turn in thread["turns"])
		thread["preview"] = makeSummary(text)
		entry = self._cleanEntry(thread)
		if entry is None:
			return None
		entry["summary"] = thread.get("preview") or thread.get("summary") or ""
		with self._lock:
			self._writeFile(self._itemPath(KIND_THREAD, itemId), thread)
			self._upsertIndex(entry)
		return itemId

	def appendTurn(self, threadId: str, turn: dict) -> dict | None:
		with self._lock:
			thread = self.get(threadId)
			if thread is None or thread.get("kind") != KIND_THREAD:
				return None
			thread.setdefault("turns", []).append(dict(turn or {}))
			text = "\n".join(str(item.get("text") or "") for item in thread["turns"])
			thread["preview"] = makeSummary(text)
			self.saveThread(thread)
			return thread

	def update(self, itemId: str, **fields) -> bool:
		with self._lock:
			item = self.get(itemId)
			if item is None:
				return False
			allowed = {"title", "pinned", "summary", "provider", "model", "task"}
			for key, value in fields.items():
				if key in allowed:
					item[key] = value
			self._writeFile(self._itemPath(item["kind"], item["id"]), item)
			entry = self._cleanEntry(item)
			if entry is not None:
				self._upsertIndex(entry)
			return True

	def rename(self, itemId: str, title: str) -> bool:
		return self.update(itemId, title=str(title or "—")[:200])

	def pin(self, itemId: str, pinned: bool = True) -> bool:
		return self.update(itemId, pinned=bool(pinned))

	def delete(self, itemId: str) -> bool:
		with self._lock:
			entry = self._find(itemId)
			if entry is None:
				return False
			try:
				os.remove(self._itemPath(entry["kind"], entry["id"]))
			except OSError:
				pass
			self._removeIndex(entry["id"])
			return True

	def clear(self) -> None:
		with self._lock:
			for kind in _KINDS:
				folder = self._folder(kind)
				try:
					for name in os.listdir(folder):
						if name.endswith(".json"):
							try:
								os.remove(os.path.join(folder, name))
							except OSError:
								pass
				except OSError:
					pass
			self._index = []
			for path in (self.indexPath, self.bakPath):
				try:
					os.remove(path)
				except OSError:
					pass

	def prune(
		self,
		retentionDays: int = 90,
		maxArtifacts: int = 500,
		maxThreads: int = 200,
		now: int | None = None,
	) -> int:
		"""Removes unpinned items beyond the age or count limits."""
		now = _now() if now is None else int(now)
		removed = 0
		limits = {KIND_ARTIFACT: max(1, int(maxArtifacts)), KIND_THREAD: max(1, int(maxThreads))}
		with self._lock:
			entries = list(self._loadIndex())
			for kind in _KINDS:
				group = [entry for entry in entries if entry["kind"] == kind and not entry["pinned"]]
				group.sort(key=lambda item: item["created"], reverse=True)
				keep = limits[kind]
				for position, entry in enumerate(group):
					tooOld = bool(retentionDays) and (now - entry["created"]) > retentionDays * 86400
					tooMany = position >= keep
					if not (tooOld or tooMany):
						continue
					try:
						os.remove(self._itemPath(kind, entry["id"]))
					except OSError:
						pass
					entries = [item for item in entries if item["id"] != entry["id"]]
					removed += 1
			self._index = entries
			self._saveIndex()
		return removed

	def stats(self) -> dict:
		entries = self.list()
		return {
			"artifacts": sum(1 for entry in entries if entry["kind"] == KIND_ARTIFACT),
			"threads": sum(1 for entry in entries if entry["kind"] == KIND_THREAD),
			"bytes": _folderBytes(self.root),
		}

	# -- export ----------------------------------------------------------

	def exportText(self, itemId: str, fmt: str = "md") -> str | None:
		item = self.get(itemId)
		if item is None:
			return None
		fmt = (fmt or "md").lower()
		if fmt == "json":
			return json.dumps(item, ensure_ascii=False, indent=2)
		if item.get("kind") == KIND_THREAD:
			return self._exportThread(item, fmt)
		return self._exportArtifact(item, fmt)

	def _exportArtifact(self, item: dict, fmt: str) -> str:
		title = str(item.get("title") or "—")
		text = str(item.get("text") or "")
		if fmt == "txt":
			return text
		meta = []
		for key, label in (("task", "Tipo"), ("provider", "Origem"), ("model", "Modelo")):
			value = str(item.get(key) or "").strip()
			if value:
				meta.append(f"- **{label}:** {value}")
		created = _formatTime(item.get("created"))
		if created:
			meta.append(f"- **Data:** {created}")
		return f"# {title}\n\n" + "\n".join(meta) + f"\n\n{text}\n"

	def _exportThread(self, item: dict, fmt: str) -> str:
		title = str(item.get("title") or "—")
		turns = item.get("turns") if isinstance(item.get("turns"), list) else []
		if fmt == "txt":
			lines = []
			for turn in turns:
				role = "Você" if str(turn.get("role")) == "user" else "Assistente"
				lines.append(f"{role}: {str(turn.get('text') or '').strip()}")
			return "\n\n".join(lines)
		lines = [f"# {title}", ""]
		for turn in turns:
			role = "Você" if str(turn.get("role")) == "user" else "Assistente"
			badge = ""
			if role == "Assistente" and turn.get("provider"):
				badge = f" ({turn.get('provider')} · {turn.get('model') or '—'})"
			lines.append(f"## {role}{badge}")
			lines.append("")
			lines.append(str(turn.get("text") or "").strip())
			lines.append("")
		return "\n".join(lines).rstrip() + "\n"


def _formatTime(value) -> str:
	try:
		stamp = int(value)
	except (TypeError, ValueError):
		return ""
	if stamp <= 0:
		return ""
	return time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp))


def _folderBytes(folder: str) -> int:
	total = 0
	try:
		for root, _dirs, files in os.walk(folder):
			for name in files:
				try:
					total += os.path.getsize(os.path.join(root, name))
				except OSError:
					pass
	except OSError:
		pass
	return total
