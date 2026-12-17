# -*- coding: UTF-8 -*-
"""Resumable, checksum-verified downloads for the local runtime.

Only the standard library is used.  A ``.part`` file keeps a partial download
so a cancelled or interrupted transfer resumes with a Range request.  The
final file is written atomically and a ``.sha256`` sidecar records the verified
digest, which makes later installed checks cheap.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from ..core.errors import E_CANCELLED, E_DOWNLOAD, E_NET, ProviderError
from ..core.i18n import _
from ..core.logging import getLogger
from .catalog import Asset

__all__ = [
	"USER_AGENT",
	"download",
	"extractZip",
	"sha256File",
	"isComplete",
	"remove",
	"state",
	"sidecarPath",
	"partPath",
]

logger = getLogger("download")

USER_AGENT = "AccessCription/local-runtime"
CHUNK = 256 * 1024


def sidecarPath(destination: str) -> str:
	return destination + ".sha256"


def partPath(destination: str) -> str:
	return destination + ".part"


def sha256File(path: str, cancel=None) -> str:
	digest = hashlib.sha256()
	with open(path, "rb") as handle:
		while True:
			if cancel is not None and cancel.is_set():
				raise ProviderError(E_CANCELLED, "download cancelled")
			block = handle.read(1024 * 1024)
			if not block:
				break
			digest.update(block)
	return digest.hexdigest()


def _readSidecar(destination: str) -> str:
	try:
		with open(sidecarPath(destination), "r", encoding="ascii") as handle:
			return handle.read().strip().lower()
	except OSError:
		return ""


def _writeSidecar(destination: str, digest: str) -> None:
	try:
		with open(sidecarPath(destination), "w", encoding="ascii") as handle:
			handle.write(digest + "\n")
	except OSError:
		logger.debug("could not write checksum sidecar for %s", destination, exc_info=True)


def isComplete(asset: Asset, destination: str, cancel=None) -> bool:
	"""True when ``destination`` matches the pinned size and digest."""
	try:
		if os.path.getsize(destination) != asset.size:
			return False
	except OSError:
		return False
	if _readSidecar(destination) == asset.sha256:
		return True
	try:
		digest = sha256File(destination, cancel)
	except ProviderError:
		raise
	except OSError:
		return False
	if digest == asset.sha256:
		_writeSidecar(destination, digest)
		return True
	return False


def state(asset: Asset, root: str) -> str:
	destination = os.path.join(root, *asset.path.replace("\\", "/").split("/"))
	if isComplete(asset, destination):
		return "installed"
	if os.path.isfile(partPath(destination)) or os.path.isfile(destination):
		return "partial"
	return "missing"


def _destination(asset: Asset, root: str) -> str:
	parts = [part for part in asset.path.replace("\\", "/").split("/") if part]
	return os.path.join(root, *parts)


def download(
	asset: Asset,
	root: str,
	progress=None,
	cancel=None,
	opener=None,
	timeout: float = 45.0,
) -> str:
	"""Downloads ``asset`` below ``root`` and returns the final path.

	``progress`` is called as ``progress(received, total)``.  ``cancel`` is a
	``threading.Event``.  Errors become ``ProviderError`` with a stable code.
	"""
	destination = _destination(asset, root)
	os.makedirs(os.path.dirname(destination), exist_ok=True)
	if isComplete(asset, destination, cancel):
		if progress is not None:
			progress(asset.size, asset.size)
		return destination

	# A stale or truncated final file must not be resumed as if it were the
	# partial transfer.
	for stale in (destination, sidecarPath(destination)):
		try:
			os.remove(stale)
		except FileNotFoundError:
			pass
		except OSError as error:
			raise ProviderError(E_DOWNLOAD, f"não foi possível substituir {stale}: {error}")

	partial = partPath(destination)
	try:
		offset = os.path.getsize(partial)
	except OSError:
		offset = 0
	if offset > asset.size:
		try:
			os.remove(partial)
		except OSError:
			pass
		offset = 0

	headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
	if offset:
		headers["Range"] = f"bytes={offset}-"
	request = urllib.request.Request(asset.url, headers=headers)
	response = None
	try:
		if opener is None:
			response = urllib.request.urlopen(request, timeout=timeout)
		else:
			response = opener(request, timeout=timeout)
		status = int(getattr(response, "status", None) or 200)
		if status == 206 and offset:
			contentRange = ""
			try:
				contentRange = response.headers.get("Content-Range") or ""
			except Exception:
				contentRange = ""
			if contentRange and not contentRange.startswith(f"bytes {offset}-"):
				raise ProviderError(E_DOWNLOAD, "o servidor devolveu um intervalo inesperado")
			mode = "ab"
			start = offset
		elif status == 200:
			mode = "wb"
			start = 0
			offset = 0
		else:
			raise ProviderError(E_DOWNLOAD, f"resposta inesperada do servidor (HTTP {status})")

		total = asset.size
		if progress is not None:
			progress(start, total)
		received = start
		with open(partial, mode) as handle:
			while True:
				if cancel is not None and cancel.is_set():
					raise ProviderError(E_CANCELLED, "download cancelled")
				block = response.read(CHUNK)
				if not block:
					break
				handle.write(block)
				received += len(block)
				if received > asset.size:
					raise ProviderError(E_DOWNLOAD, "o arquivo baixado é maior que o esperado")
				if progress is not None:
					progress(received, total)
	except ProviderError:
		raise
	except (OSError, ValueError) as error:
		if cancel is not None and cancel.is_set():
			raise ProviderError(E_CANCELLED, "download cancelled")
		if isinstance(error, urllib.error.HTTPError) and error.code == 416:
			# The partial file no longer matches the server: start over next time.
			try:
				os.remove(partial)
			except OSError:
				pass
		host = urllib.parse.urlsplit(asset.url).netloc
		raise ProviderError(E_NET, f"falha ao baixar {asset.name} de {host}: {error}")
	finally:
		if response is not None:
			try:
				response.close()
			except Exception:
				pass

	try:
		actual = os.path.getsize(partial)
	except OSError:
		actual = -1
	if actual != asset.size:
		raise ProviderError(
			E_DOWNLOAD,
			f"{asset.name}: tamanho inesperado ({actual} bytes, esperado {asset.size}).",
		)
	try:
		digest = sha256File(partial, cancel)
	except ProviderError:
		raise
	except OSError as error:
		raise ProviderError(E_DOWNLOAD, f"não foi possível verificar {asset.name}: {error}")
	if digest != asset.sha256:
		try:
			os.remove(partial)
		except OSError:
			pass
		raise ProviderError(
			E_DOWNLOAD,
			f"{asset.name}: soma SHA-256 não confere. O download foi descartado.",
		)
	try:
		os.replace(partial, destination)
	except OSError as error:
		raise ProviderError(E_DOWNLOAD, f"não foi possível concluir {asset.name}: {error}")
	_writeSidecar(destination, digest)
	if progress is not None:
		progress(asset.size, asset.size)
	return destination


def remove(asset: Asset, root: str) -> None:
	destination = _destination(asset, root)
	for path in (destination, sidecarPath(destination), partPath(destination)):
		try:
			os.remove(path)
		except FileNotFoundError:
			pass
		except OSError as error:
			raise ProviderError(E_DOWNLOAD, f"não foi possível remover {path}: {error}")


def extractZip(zipPath: str, targetDir: str, cancel=None) -> None:
	"""Extracts a verified ZIP below ``targetDir``, refusing path traversal."""
	base = os.path.abspath(targetDir)
	os.makedirs(base, exist_ok=True)
	try:
		with zipfile.ZipFile(zipPath) as archive:
			for info in archive.infolist():
				if cancel is not None and cancel.is_set():
					raise ProviderError(E_CANCELLED, "download cancelled")
				name = info.filename.replace("\\", "/")
				if not name or name.startswith("/") or name.startswith("../"):
					continue
				parts = [part for part in name.split("/") if part not in ("", ".")]
				if not parts or ".." in parts:
					continue
				destination = os.path.abspath(os.path.join(base, *parts))
				if destination != base and not destination.startswith(base + os.sep):
					continue
				if info.is_dir():
					os.makedirs(destination, exist_ok=True)
					continue
				os.makedirs(os.path.dirname(destination), exist_ok=True)
				with archive.open(info) as source, open(destination, "wb") as target:
					shutil.copyfileobj(source, target, 1024 * 1024)
	except ProviderError:
		raise
	except (OSError, zipfile.BadZipFile) as error:
		raise ProviderError(E_DOWNLOAD, f"não foi possível extrair o arquivo: {error}")
