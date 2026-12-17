# -*- coding: UTF-8 -*-
"""Lifecycle of the bundled llama.cpp and whisper.cpp servers.

No NVDA or wx import: the manager only uses ``subprocess`` and sockets.  The
processes are started lazily, bound to ``127.0.0.1`` on a free port and stopped
after an idle period.  Model loading is waited for inside the worker thread
(the provider calls ``waitLlamaReady`` before its first request), never on the
UI thread.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from ..core.errors import E_CANCELLED, E_LOCAL, E_MODEL, ProviderError
from ..core.i18n import _
from ..core.logging import getLogger
from . import catalog
from . import download as downloadModule
from .catalog import Asset

__all__ = [
	"Endpoint",
	"LocalRuntime",
	"findExecutable",
	"freePort",
]

logger = getLogger("runtime")


def _get(section, key: str, default=None):
	try:
		value = section[key]
	except (KeyError, TypeError):
		return default
	return default if value is None else value


def freePort(host: str = "127.0.0.1") -> int:
	sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
	try:
		sock.bind((host, 0))
		return int(sock.getsockname()[1])
	finally:
		sock.close()


def findExecutable(folder: str, fileName: str) -> str | None:
	if not folder or not os.path.isdir(folder):
		return None
	wanted = fileName.lower()
	for root, _dirs, files in os.walk(folder):
		for name in files:
			if name.lower() == wanted:
				return os.path.join(root, name)
	return None


def _logTail(path: str, limit: int = 1200) -> str:
	try:
		with open(path, "rb") as handle:
			handle.seek(0, os.SEEK_END)
			size = handle.tell()
			handle.seek(max(0, size - limit))
			return handle.read().decode("utf-8", "replace").strip()
	except OSError:
		return ""


def _normalizeLanguage(value: str) -> str:
	text = str(value or "").strip().lower()
	if not text or text in {"auto", "detect"}:
		return "auto"
	return text


class _Server:
	def __init__(self, kind: str, process, port: int, modelId: str, exe: str, logPath: str):
		self.kind = kind
		self.process = process
		self.port = port
		self.modelId = modelId
		self.exe = exe
		self.logPath = logPath
		self.ready = False
		self.language = ""
		self.backend = ""
		self.modelPath = ""
		self.mmproj = ""

	def alive(self) -> bool:
		return self.process is not None and self.process.poll() is None

	@property
	def url(self) -> str:
		return f"http://127.0.0.1:{self.port}"

	@property
	def baseUrl(self) -> str:
		return f"{self.url}/v1"


class Endpoint:
	def __init__(
		self,
		baseUrl: str,
		model: str,
		vision: bool,
		whisperModel: str = "",
		llamaPort: int = 0,
	):
		self.baseUrl = baseUrl
		self.model = model
		self.vision = bool(vision)
		self.whisperModel = whisperModel
		self.llamaPort = int(llamaPort or 0)

	def __repr__(self) -> str:
		return (
			f"Endpoint(baseUrl={self.baseUrl!r}, model={self.model!r}, "
			f"vision={self.vision!r}, whisperModel={self.whisperModel!r})"
		)


class LocalRuntime:
	def __init__(self, dataDir: str, confGetter=None):
		self.dataDir = os.path.abspath(dataDir)
		self.modelsDir = os.path.join(self.dataDir, "models")
		self.runtimeDir = os.path.join(self.dataDir, "runtime")
		self.downloadsDir = os.path.join(self.dataDir, "downloads")
		self.logsDir = os.path.join(self.dataDir, "logs")
		for folder in (self.modelsDir, self.runtimeDir, self.downloadsDir, self.logsDir):
			try:
				os.makedirs(folder, exist_ok=True)
			except OSError:
				logger.warning("could not create %s", folder, exc_info=True)
		self._conf = confGetter or self._nvdaConf
		self._lock = threading.RLock()
		self._llama: _Server | None = None
		self._whisper: _Server | None = None
		self._lastUsed = time.monotonic()
		self._stopEvent = threading.Event()
		# Set while stopAll is terminating servers (outside _lock), so a
		# task started during the stop waits for it and then restarts the
		# runtime instead of racing the dying processes.
		self._stopping = threading.Event()
		self._reaper: threading.Thread | None = None
		self._vulkanFailed = False
		self._lastLlama: tuple[str, str, str] | None = None
		# Requests currently talking to each server, and a generation counter
		# bumped whenever a server is stopped to cancel work.  Providers use
		# the generation to tell "my server was stopped under me" (cancelled)
		# apart from a genuine network error.
		self._activeRequests = {"llama": 0, "whisper": 0}
		self._requestGeneration = {"llama": 0, "whisper": 0}
		self._activeLock = threading.Lock()

	# -- paths and installed state ---------------------------------------

	@staticmethod
	def _nvdaConf():
		from ..core import config as addonConfig

		return addonConfig.conf()

	def _root(self):
		return self._conf()

	def _localConf(self):
		return _get(self._root(), "local", {})

	def assetPath(self, asset: Asset) -> str:
		parts = [part for part in asset.path.replace("\\", "/").split("/") if part]
		return os.path.join(self.dataDir, *parts)

	def targetPath(self, asset: Asset) -> str:
		return os.path.join(self.dataDir, *asset.target.replace("\\", "/").split("/"))

	def _markerPath(self, asset: Asset) -> str:
		return os.path.join(self.runtimeDir, asset.id + ".ok")

	def installed(self, asset: Asset) -> bool:
		if asset.isBinary:
			try:
				with open(self._markerPath(asset), "r", encoding="ascii") as handle:
					if handle.read().strip().lower() != asset.sha256:
						return False
			except OSError:
				return False
			exeName = "llama-server.exe" if asset.kind == catalog.KIND_LLAMA else "whisper-server.exe"
			return findExecutable(self.targetPath(asset), exeName) is not None
		path = self.assetPath(asset)
		try:
			if os.path.getsize(path) != asset.size:
				return False
		except OSError:
			return False
		try:
			with open(downloadModule.sidecarPath(path), "r", encoding="ascii") as handle:
				recorded = handle.read().strip().lower()
		except OSError:
			recorded = ""
		return not recorded or recorded == asset.sha256

	def installedModels(self, kind: str | None = None) -> tuple[Asset, ...]:
		return tuple(
			asset
			for asset in catalog.ASSETS
			if asset.isModel and (kind is None or asset.kind == kind) and self.installed(asset)
		)

	def downloadRoot(self) -> str:
		return self.dataDir

	def install(self, asset: Asset, progress=None, cancel=None) -> None:
		"""Downloads and (for binaries) extracts one catalog entry."""
		if asset.isBinary:
			self.stopAll()
			zipPath = downloadModule.download(asset, self.dataDir, progress, cancel)
			downloadModule.extractZip(zipPath, self.targetPath(asset), cancel)
			try:
				os.remove(zipPath)
			except OSError:
				pass
			marker = self._markerPath(asset)
			try:
				with open(marker, "w", encoding="ascii") as handle:
					handle.write(asset.sha256 + "\n")
			except OSError as error:
				raise ProviderError(E_LOCAL, f"não foi possível registrar a instalação: {error}")
			return
		self.stopAll()
		downloadModule.download(asset, self.dataDir, progress, cancel)

	def remove(self, asset: Asset) -> None:
		self.stopAll()
		if asset.isBinary:
			shutil.rmtree(self.targetPath(asset), ignore_errors=True)
			for path in (self._markerPath(asset), self.assetPath(asset)):
				try:
					os.remove(path)
				except FileNotFoundError:
					pass
				except OSError as error:
					raise ProviderError(E_LOCAL, f"não foi possível remover {path}: {error}")
			return
		downloadModule.remove(asset, self.dataDir)

	# -- model selection -------------------------------------------------

	def _missing(self, assets) -> ProviderError:
		names = ", ".join(asset.name for asset in assets if not self.installed(asset))
		return ProviderError(
			E_LOCAL,
			_(
				"Faltam componentes do runtime local: {names}. "
				"Abra o menu AccessCription, Modelos e runtime local, e baixe os componentes."
			).format(names=names or "?"),
		)

	def _require(self, assets) -> None:
		missing = [asset for asset in assets if not self.installed(asset)]
		if missing:
			raise self._missing(missing)

	def _configured(self, key: str, default: str = "") -> str:
		"""Saved local model choice; "" (or "auto") means automatic."""
		value = str(_get(self._localConf(), key, "") or "").strip()
		if value.lower() == "auto":
			return ""
		return value or default

	#: Automatic picks the best installed model, never a fixed default
	#: that may not be downloaded (1.0.8: automatic used to fall to
	#: whisper-base and block dictation, even online, for a user who
	#: only had Whisper Small installed).
	_STT_PREFERENCE = ("whisper-small", "whisper-base", "whisper-tiny")
	_LLAMA_PREFERENCE = ("qwen2.5-vl-3b", "qwen2.5-3b-text")

	def _bestInstalled(self, preference, kinds) -> Asset | None:
		for assetId in preference:
			asset = catalog.getAsset(assetId)
			if asset is not None and asset.kind in kinds and self.installed(asset):
				# A vision model without its projector cannot describe.
				if all(
					self.installed(required)
					for required in catalog.requiredAssets(asset)
				):
					return asset
		for asset in self.installedModels():
			if asset.kind in kinds and all(
				self.installed(required)
				for required in catalog.requiredAssets(asset)
			):
				return asset
		return None

	def bestInstalledWhisper(self) -> Asset | None:
		"""Best installed transcription model, or None; never raises."""
		try:
			return self._bestInstalled(self._STT_PREFERENCE, (catalog.KIND_STT,))
		except Exception:
			return None

	def bestInstalledLlama(self, task: str = "") -> Asset | None:
		kinds = (
			(catalog.KIND_VISION,)
			if task == "describe"
			else (catalog.KIND_VISION, catalog.KIND_TEXT)
		)
		try:
			return self._bestInstalled(self._LLAMA_PREFERENCE, kinds)
		except Exception:
			return None

	def resolveLlama(self, requested: str = "", task: str = "") -> tuple[str, str, str, bool]:
		"""Returns ``(modelId, modelPath, mmprojPath, vision)``.

		Automatic (empty/"auto"), and a saved choice that is not
		installed, resolve to the best installed model instead of
		demanding a fixed default (1.0.8).  Only when nothing suitable
		is installed does this raise, naming what to download.
		"""
		fallback = self._configured("textModel")
		candidate = str(requested or "").strip()
		if candidate.lower() == "auto":
			candidate = ""
		candidate = candidate or fallback
		asset = catalog.findModel(candidate) if candidate else None
		if asset is not None and asset.kind in (catalog.KIND_TEXT, catalog.KIND_VISION):
			if not all(
				self.installed(required)
				for required in catalog.requiredAssets(asset)
			):
				# Chosen but not downloaded: automatic behaviour, use
				# the best installed instead of blocking the task.
				asset = self.bestInstalledLlama(task) or asset
			if task == "describe" and asset.kind != catalog.KIND_VISION:
				vision = self.bestInstalledLlama("describe")
				if vision is None:
					raise ProviderError(
						E_MODEL,
						_(
							"O modelo local {name} não aceita imagens. "
							"Escolha o modelo de visão Qwen2.5-VL nas configurações do AccessCription."
						).format(name=asset.name),
					)
				asset = vision
			assets = catalog.requiredAssets(asset)
			self._require(assets)
			mmproj = ""
			for required in assets[1:]:
				if required.kind == catalog.KIND_VISION and "mmproj" in required.id:
					mmproj = self.assetPath(required)
			return asset.id, self.assetPath(asset), mmproj, asset.kind == catalog.KIND_VISION

		# A custom GGUF placed in models/ (or an absolute path) is allowed for
		# text tasks; images need a catalog entry with a matching projector.
		if candidate:
			path = candidate
			if not os.path.isabs(path):
				path = os.path.join(self.modelsDir, path)
			if os.path.isfile(path) and candidate.lower().endswith(".gguf"):
				if task == "describe":
					raise ProviderError(
						E_MODEL,
						_(
							"Para descrever telas, instale o modelo de visão Qwen2.5-VL e o projetor. "
							"O arquivo personalizado {name} não tem projetor de visão."
						).format(name=os.path.basename(path)),
					)
				return os.path.basename(path), path, "", False

		asset = self.bestInstalledLlama(task)
		if asset is None:
			asset = catalog.getAsset(
				catalog.DEFAULT_VISION_MODEL
				if task == "describe"
				else catalog.DEFAULT_TEXT_MODEL
			)
		if asset is None:
			raise ProviderError(E_LOCAL, _("Nenhum modelo local está disponível no catálogo."))
		assets = catalog.requiredAssets(asset)
		self._require(assets)
		mmproj = ""
		for required in assets[1:]:
			if required.kind == catalog.KIND_VISION and "mmproj" in required.id:
				mmproj = self.assetPath(required)
		return asset.id, self.assetPath(asset), mmproj, asset.kind == catalog.KIND_VISION

	def resolveWhisper(self, requested: str = "") -> Asset:
		"""Transcription model to use.

		Automatic (empty/"auto"), and a saved choice that is not
		installed, resolve to the best installed Whisper (Small over
		Base over Tiny) instead of demanding whisper-base (1.0.8).
		Only when no Whisper model is installed does this raise.
		"""
		candidate = str(requested or "").strip()
		if candidate.lower() == "auto":
			candidate = ""
		candidate = candidate or self._configured("whisperModel")
		asset = catalog.findModel(candidate) if candidate else None
		if asset is None or asset.kind != catalog.KIND_STT or not self.installed(asset):
			asset = self.bestInstalledWhisper() or asset
		if asset is None or asset.kind != catalog.KIND_STT:
			asset = catalog.getAsset(catalog.DEFAULT_STT_MODEL)
		if asset is None:
			raise ProviderError(E_LOCAL, _("Nenhum modelo de transcrição está no catálogo."))
		binary = catalog.getAsset("whisper-cpu")
		self._require([required for required in (binary, asset) if required is not None])
		return asset

	# -- public API used by the router -----------------------------------

	def prepare(self, task: str = "ask", model: str = "") -> Endpoint:
		"""Chooses models and starts what is needed for ``task``.

		Dictation only starts Whisper here; llama.cpp starts when a text
		provider is actually created (``textEndpoint``), so a dictation with
		cleanup off does not load a 2 GB model.
		"""
		self._ensureReaper()
		if task == "dictate":
			whisper = self.resolveWhisper(model)
			self._touch()
			return Endpoint(
				baseUrl="",
				model="",
				vision=False,
				whisperModel=whisper.id,
			)
		modelId, modelPath, mmproj, vision = self.resolveLlama(model, task)
		self._startLlamaIfNeeded(modelId, modelPath, mmproj)
		self._touch()
		server = self._llama
		return Endpoint(
			baseUrl=server.baseUrl if server is not None else "",
			model=modelId,
			vision=vision,
			llamaPort=server.port if server is not None else 0,
		)

	def textEndpoint(self, model: str = "") -> Endpoint:
		"""Like ``prepare`` for a text task, used by dictation cleanup."""
		return self.prepare("rewrite", model)

	def waitLlamaReady(self, cancel=None) -> str:
		"""Waits for llama-server and returns its current base URL.

		The server may have been stopped to cancel a previous task after this
		provider was created (possibly on a different port), so a missing or
		dead server is restarted here from the last used model instead of
		failing the new task.  A cancelled caller never restarts anything.
		"""
		self._waitStopping(cancel)
		with self._lock:
			if cancel is not None and cancel.is_set():
				raise ProviderError(E_CANCELLED, "cancelled")
			server = self._llama
			if server is None or not server.alive():
				if self._lastLlama is None:
					raise ProviderError(
						E_LOCAL,
						_("O servidor local de texto não está em execução. Tente novamente."),
					)
				logger.info("llama-server was stopped; restarting it for the new task")
				self._stopLlama()
				self._startLlamaIfNeeded(*self._lastLlama)
				server = self._llama
				if server is None:
					raise ProviderError(
						E_LOCAL,
						_("O servidor local de texto não está em execução. Tente novamente."),
					)
			if server.ready:
				self._touch()
				return server.baseUrl
			timeout = max(30, int(_get(self._root(), "requestTimeout", 180) or 180))
			try:
				self._waitHttp(server.url + "/health", server, timeout, cancel)
			except ProviderError:
				# Vulkan can fail while loading the model (no usable device,
				# old driver...).  Fall back once to the CPU runtime so the
				# user never has to configure anything.
				if server.backend != "vulkan" or cancel is not None and cancel.is_set():
					raise
				logger.warning("llama Vulkan backend failed to become ready; falling back to CPU")
				self._vulkanFailed = True
				modelId, modelPath, mmproj = server.modelId, server.modelPath, server.mmproj
				self._stopLlama()
				self._startLlamaIfNeeded(modelId, modelPath, mmproj)
				server = self._llama
				if server is None:
					raise
				self._waitHttp(server.url + "/health", server, timeout, cancel)
			server.ready = True
			self._touch()
			return server.baseUrl

	def ensureWhisper(self, model: str = "", language: str = "", cancel=None) -> str:
		"""Starts Whisper if needed and returns its base URL."""
		self._waitStopping(cancel)
		with self._lock:
			asset = self.resolveWhisper(model)
			lang = _normalizeLanguage(language)
			server = self._whisper
			if server is not None and (not server.alive() or server.modelId != asset.id or server.language != lang):
				self._stopWhisper()
				server = None
			if server is None:
				server = self._startWhisper(asset, lang)
			if not server.ready:
				timeout = max(30, int(_get(self._root(), "requestTimeout", 180) or 180))
				self._waitPort(server, timeout, cancel)
				server.ready = True
			self._touch()
			return server.url

	# -- process management ----------------------------------------------

	def _threads(self) -> int:
		# Embedded default: always automatic (all cores but one), so the
		# screen reader keeps a core free.  The old "threads" setting is
		# ignored on purpose; see core/config.py EMBEDDED.
		return max(1, (os.cpu_count() or 4) - 1)

	def _spawn(self, args, cwd: str, logPath: str) -> subprocess.Popen:
		try:
			logFile = open(logPath, "ab")
		except OSError:
			logFile = None
		creationFlags = 0
		if os.name == "nt":
			creationFlags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
		try:
			process = subprocess.Popen(
				args,
				cwd=cwd,
				stdin=subprocess.DEVNULL,
				stdout=logFile or subprocess.DEVNULL,
				stderr=subprocess.STDOUT if logFile is not None else subprocess.DEVNULL,
				creationflags=creationFlags,
			)
		except OSError as error:
			if logFile is not None:
				logFile.close()
			raise ProviderError(E_LOCAL, _("Não foi possível iniciar {name}: {detail}").format(
				name=os.path.basename(args[0]),
				detail=error,
			))
		finally:
			if logFile is not None:
				try:
					logFile.close()
				except OSError:
					pass
		if process.poll() is not None:
			raise ProviderError(
				E_LOCAL,
				_("O runtime local encerrou ao iniciar. Detalhes no log: {path}").format(path=logPath)
				+ "\n"
				+ _logTail(logPath),
			)
		return process

	def processingMode(self) -> str:
		"""Configured processing: auto (CPU), cpu or gpu.  Unknown = auto."""
		value = str(_get(self._localConf(), "processing", "auto") or "auto").strip().lower()
		return value if value in {"auto", "cpu", "gpu"} else "auto"

	def gpuRuntimeInstalled(self) -> bool:
		vulkan = catalog.getAsset("llama-vulkan")
		return bool(vulkan is not None and self.installed(vulkan))

	def _llamaCandidates(self) -> list[tuple[str, str, int]]:
		"""(backend, exe, gpuLayers) in preference order for the chosen mode.

		Measured on an Intel integrated GPU, Vulkan was no faster than CPU,
		so auto and cpu never try it; only an explicit GPU choice does, and
		even then CPU stays as the automatic fallback.
		"""
		candidates: list[tuple[str, str, int]] = []
		if self.processingMode() == "gpu":
			vulkan = catalog.getAsset("llama-vulkan")
			if vulkan is not None and not self._vulkanFailed and self.installed(vulkan):
				exe = findExecutable(self.targetPath(vulkan), "llama-server.exe")
				if exe is not None:
					candidates.append(("vulkan", exe, 999))
			if not candidates and not self._vulkanFailed:
				logger.warning(
					"GPU processing chosen but the Vulkan runtime is not downloaded; "
					"using CPU. Download it in the model manager (Baixar e gerenciar modelos)."
				)
		cpu = catalog.getAsset("llama-cpu")
		exe = findExecutable(os.path.join(self.runtimeDir, "llama"), "llama-server.exe")
		if exe is not None:
			candidates.append(("cpu", exe, 0))
		elif cpu is not None and not candidates:
			raise self._missing([cpu])
		return candidates

	def _startLlamaIfNeeded(self, modelId: str, modelPath: str, mmproj: str) -> None:
		self._waitStopping()
		with self._lock:
			server = self._llama
			if server is not None and server.alive() and server.modelId == modelId:
				return
			self._stopLlama()
			candidates = self._llamaCandidates()
			if not candidates:
				raise self._missing([catalog.getAsset("llama-cpu")])
			lastError: ProviderError | None = None
			for backend, exe, gpu in candidates:
				port = freePort()
				logPath = os.path.join(self.logsDir, "llama-server.log")
				args = [
					exe,
					"-m",
					modelPath,
					"--host",
					"127.0.0.1",
					"--port",
					str(port),
					"--ctx-size",
					"8192",  # embedded default, see core/config.py EMBEDDED
					"--threads",
					str(self._threads()),
					"--n-gpu-layers",
					str(gpu),
					"--jinja",
					"--no-webui",
					"--parallel",
					"1",
				]
				if mmproj:
					args.extend(["--mmproj", mmproj])
				try:
					process = self._spawn(args, os.path.dirname(exe), logPath)
				except ProviderError as error:
					lastError = error
					if backend == "vulkan":
						logger.warning("llama Vulkan backend failed to start; falling back to CPU")
						self._vulkanFailed = True
						continue
					raise
				self._llama = _Server("llama", process, port, modelId, exe, logPath)
				self._llama.backend = backend
				self._llama.modelPath = modelPath
				self._llama.mmproj = mmproj
				self._lastLlama = (modelId, modelPath, mmproj)
				logger.info(
					"llama-server started on port %s (%s, backend=%s, gpuLayers=%s)",
					port,
					modelId,
					backend,
					gpu,
				)
				return
			if lastError is not None:
				raise lastError

	def _startWhisper(self, asset: Asset, language: str) -> _Server:
		exe = findExecutable(os.path.join(self.runtimeDir, "whisper"), "whisper-server.exe")
		if exe is None:
			raise self._missing([catalog.getAsset("whisper-cpu")])
		port = freePort()
		logPath = os.path.join(self.logsDir, "whisper-server.log")
		args = [
			exe,
			"-m",
			self.assetPath(asset),
			"--host",
			"127.0.0.1",
			"--port",
			str(port),
			"-l",
			language,
			"-t",
			str(self._threads()),
			"-nt",
		]
		process = self._spawn(args, os.path.dirname(exe), logPath)
		server = _Server("whisper", process, port, asset.id, exe, logPath)
		server.language = language
		self._whisper = server
		logger.info("whisper-server started on port %s (%s, %s)", port, asset.id, language)
		return server

	def _waitHttp(self, url: str, server: _Server, timeout: int, cancel=None) -> None:
		deadline = time.monotonic() + timeout
		while time.monotonic() < deadline:
			if cancel is not None and cancel.is_set():
				raise ProviderError(E_CANCELLED, "cancelled")
			if not server.alive():
				self._stopLlama()
				raise ProviderError(
					E_LOCAL,
					_("O servidor local de texto encerrou durante a inicialização.")
					+ "\n"
					+ _logTail(server.logPath),
				)
			try:
				with urllib.request.urlopen(url, timeout=2) as response:
					if 200 <= int(getattr(response, "status", 200)) < 300:
						return
			except (urllib.error.URLError, OSError, ValueError):
				pass
			time.sleep(0.3)
		self._stopLlama()
		raise ProviderError(
			E_LOCAL,
			_("O modelo local demorou mais de {seconds} segundos para carregar.").format(seconds=timeout),
		)

	def _waitPort(self, server: _Server, timeout: int, cancel=None) -> None:
		deadline = time.monotonic() + timeout
		while time.monotonic() < deadline:
			if cancel is not None and cancel.is_set():
				raise ProviderError(E_CANCELLED, "cancelled")
			if not server.alive():
				self._stopWhisper()
				raise ProviderError(
					E_LOCAL,
					_("O servidor local de transcrição encerrou durante a inicialização.")
					+ "\n"
					+ _logTail(server.logPath),
				)
			try:
				with socket.create_connection(("127.0.0.1", server.port), timeout=1):
					return
			except OSError:
				time.sleep(0.2)
		self._stopWhisper()
		raise ProviderError(
			E_LOCAL,
			_("O modelo de transcrição demorou mais de {seconds} segundos para carregar.").format(
				seconds=timeout
			),
		)

	def _stopServer(self, server: _Server | None) -> None:
		if server is None:
			return
		process = server.process
		if process is not None:
			try:
				if process.poll() is None:
					process.terminate()
					try:
						process.wait(timeout=5)
					except subprocess.TimeoutExpired:
						process.kill()
						try:
							process.wait(timeout=3)
						except subprocess.TimeoutExpired:
							pass
			except OSError:
				logger.debug("could not stop %s", server.kind, exc_info=True)

	def _stopLlama(self) -> None:
		server = self._llama
		self._llama = None
		self._stopServer(server)

	def _stopWhisper(self) -> None:
		server = self._whisper
		self._whisper = None
		self._stopServer(server)

	# -- cancellation ----------------------------------------------------

	def requestStarted(self, kind: str) -> int:
		"""Marks a request as talking to ``kind``; returns its generation."""
		with self._activeLock:
			self._activeRequests[kind] = self._activeRequests.get(kind, 0) + 1
			return self._requestGeneration.get(kind, 0)

	def requestFinished(self, kind: str) -> None:
		with self._activeLock:
			self._activeRequests[kind] = max(0, self._activeRequests.get(kind, 0) - 1)

	def requestGeneration(self, kind: str) -> int:
		with self._activeLock:
			return self._requestGeneration.get(kind, 0)

	def activeRequestKinds(self) -> list[str]:
		"""Server kinds with a request in flight right now."""
		with self._activeLock:
			return [kind for kind, count in self._activeRequests.items() if count > 0]

	def stopForCancel(self, kind: str) -> bool:
		"""Stops one server to really interrupt the inference it is running.

		Closing the HTTP connection is not enough: llama.cpp/whisper.cpp keep
		computing (prompt processing especially) after the client goes away,
		which left the CPU at 90%+ after a "cancelled" task.  Terminating the
		process frees the CPU in well under a second on Windows, and the next
		task restarts the server on demand (``waitLlamaReady``/``ensureWhisper``).

		Only the affected server is stopped, and only if it is actually
		running; an idle warm server is left alone by the caller checking
		``activeRequestKinds``/its own in-flight state first.  Termination is
		sent immediately and reaped on a background thread, so the NVDA UI
		thread never waits on it.  Returns True if a server was stopped.
		"""
		with self._lock:
			server = self._llama if kind == "llama" else self._whisper
			if kind == "llama":
				self._llama = None
			else:
				self._whisper = None
		with self._activeLock:
			self._requestGeneration[kind] = self._requestGeneration.get(kind, 0) + 1
		if server is None or not server.alive():
			return False
		logger.info(
			"cancel: stopping %s-server (pid=%s) to interrupt inference and free the CPU",
			kind,
			getattr(server.process, "pid", "?"),
		)
		threading.Thread(
			target=self._reapStopped,
			args=(server,),
			name=f"accesscription-cancel-{kind}",
			daemon=True,
		).start()
		return True

	def _reapStopped(self, server: _Server) -> None:
		"""Terminates a detached server, escalating to kill if it lingers."""
		process = server.process
		if process is None:
			return
		try:
			if process.poll() is None:
				process.terminate()
				try:
					process.wait(timeout=3)
				except subprocess.TimeoutExpired:
					logger.warning("%s-server did not terminate; killing it", server.kind)
					process.kill()
					try:
						process.wait(timeout=3)
					except subprocess.TimeoutExpired:
						pass
		except OSError:
			logger.debug("could not stop %s", server.kind, exc_info=True)
		logger.info("cancel: %s-server stopped", server.kind)

	def _waitStopping(self, cancel=None) -> None:
		"""Waits (worker threads only) for an in-progress stopAll.

		A task started while the models are being stopped must not race
		the dying servers: it waits for the stop to finish and then
		restarts the runtime on demand, as usual.  A cancelled caller
		never waits and never restarts anything.
		"""
		while self._stopping.is_set():
			if cancel is not None and cancel.is_set():
				raise ProviderError(E_CANCELLED, "cancelled")
			self._stopping.wait(0.1)

	def stopAll(self, wait: bool = True) -> bool:
		"""Stops both servers; True if any was running (manual stop).

		The servers are detached under the lock and terminated outside
		it: termination waits up to 5s (plus 3s after kill) per server,
		and holding ``_lock`` through that froze every ``status()`` call
		on the NVDA thread -- pressing "stop the models" again, or
		opening settings, hung NVDA until the processes died.  With
		``wait=False`` termination is reaped on a background thread
		(add-on unload must not hang NVDA either).
		"""
		with self._lock:
			llama, self._llama = self._llama, None
			whisper, self._whisper = self._whisper, None
		wasRunning = bool(
			(llama is not None and llama.alive())
			or (whisper is not None and whisper.alive())
		)
		servers = [server for server in (llama, whisper) if server is not None]
		if not servers:
			return wasRunning
		self._stopping.set()
		try:
			if wait:
				for server in servers:
					self._stopServer(server)
			else:
				for server in servers:
					threading.Thread(
						target=self._reapStopped,
						args=(server,),
						name=f"accesscription-stop-{server.kind}",
						daemon=True,
					).start()
		finally:
			if wait:
				self._stopping.clear()
			else:
				threading.Thread(
					target=self._clearStoppingWhenDead,
					args=(servers,),
					name="accesscription-stop-wait",
					daemon=True,
				).start()
		return wasRunning

	def _clearStoppingWhenDead(self, servers) -> None:
		for server in servers:
			process = server.process
			if process is not None:
				try:
					process.wait(timeout=10)
				except Exception:
					pass
		self._stopping.clear()

	def reset(self) -> None:
		"""Stops servers so the next task picks up changed settings.

		Called from the NVDA thread when settings are applied, so the
		stop itself runs on a background thread; a task started in the
		meantime waits for it in ``_waitStopping`` and restarts the
		runtime with the new settings.
		"""
		self._vulkanFailed = False
		threading.Thread(
			target=self.stopAll, name="accesscription-runtime-reset", daemon=True
		).start()

	def status(self) -> dict:
		# No lock: reading the two references is atomic under the GIL,
		# and status() is called from the NVDA thread, which must never
		# wait behind a model load or a stop holding _lock.
		llama = self._llama
		whisper = self._whisper
		return {
			"llama": bool(llama is not None and llama.alive()),
			"llamaPort": llama.port if llama is not None and llama.alive() else 0,
			"llamaModel": llama.modelId if llama is not None else "",
			"llamaBackend": llama.backend if llama is not None else "",
			"processingMode": self.processingMode(),
			"gpuRuntimeInstalled": self.gpuRuntimeInstalled(),
			"whisper": bool(whisper is not None and whisper.alive()),
			"whisperPort": whisper.port if whisper is not None and whisper.alive() else 0,
			"whisperModel": whisper.modelId if whisper is not None else "",
			"whisperLanguage": whisper.language if whisper is not None else "",
		}

	# -- idle shutdown ---------------------------------------------------

	def _touch(self) -> None:
		self._lastUsed = time.monotonic()

	def _ensureReaper(self) -> None:
		if self._reaper is not None and self._reaper.is_alive():
			return
		self._stopEvent.clear()
		self._reaper = threading.Thread(
			target=self._reapLoop,
			name="accesscription-runtime-reaper",
			daemon=True,
		)
		self._reaper.start()

	def _reapLoop(self) -> None:
		while not self._stopEvent.wait(30):
			try:
				minutes = 10  # embedded default; old ini values are ignored
				if minutes <= 0:
					continue
				if self._llama is None and self._whisper is None:
					continue
				if time.monotonic() - self._lastUsed >= max(5, minutes) * 60:
					logger.info("stopping idle local runtime")
					self.stopAll()
			except Exception:
				logger.debug("runtime reaper failed", exc_info=True)

	def shutdown(self) -> None:
		self._stopEvent.set()
		self.stopAll(wait=False)
		reaper = self._reaper
		if reaper is not None and reaper.is_alive() and reaper is not threading.current_thread():
			reaper.join(timeout=1)
		self._reaper = None
