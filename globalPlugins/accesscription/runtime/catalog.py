# -*- coding: UTF-8 -*-
"""Pinned downloads for the managed local runtime.

Every entry has an immutable URL plus SHA-256 and size.  The add-on never
downloads a "latest" build at run time: a release is part of the catalog and
is verified before use.  Binary archives are extracted under ``runtime/``;
models are stored under ``models/`` in the add-on data folder.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.i18n import _

__all__ = [
	"Asset",
	"ASSETS",
	"ASSET_BY_ID",
	"KIND_LLAMA",
	"KIND_WHISPER",
	"KIND_TEXT",
	"KIND_VISION",
	"KIND_STT",
	"MODEL_KINDS",
	"LLAMA_VERSION",
	"WHISPER_VERSION",
	"DEFAULT_TEXT_MODEL",
	"DEFAULT_VISION_MODEL",
	"DEFAULT_STT_MODEL",
	"RECOMMENDED_IDS",
	"MINIMAL_IDS",
	"getAsset",
	"assetsOfKind",
	"findModel",
	"humanSize",
	"requiredAssets",
]

KIND_LLAMA = "llama"
KIND_WHISPER = "whisper"
KIND_TEXT = "text"
KIND_VISION = "vision"
KIND_STT = "stt"

MODEL_KINDS = frozenset({KIND_TEXT, KIND_VISION, KIND_STT})

LLAMA_VERSION = "b13171"
WHISPER_VERSION = "b5907"

DEFAULT_TEXT_MODEL = "qwen2.5-vl-3b"
DEFAULT_VISION_MODEL = "qwen2.5-vl-3b"
DEFAULT_STT_MODEL = "whisper-base"


@dataclass(frozen=True)
class Asset:
	id: str
	kind: str
	name: str
	url: str
	sha256: str
	size: int
	#: Path relative to the add-on data folder.
	path: str
	#: ``"zip"`` for binary archives; empty for plain models.
	archive: str = ""
	#: Relative folder where a binary archive is extracted.
	target: str = ""
	#: Other assets that must be installed with this one (for example mmproj).
	requires: tuple[str, ...] = ()
	license: str = ""
	notes: str = ""

	@property
	def fileName(self) -> str:
		return self.path.replace("\\", "/").rsplit("/", 1)[-1]

	@property
	def isBinary(self) -> bool:
		return bool(self.archive)

	@property
	def isModel(self) -> bool:
		return self.kind in MODEL_KINDS


def _hf(repo: str, fileName: str) -> str:
	return f"https://huggingface.co/{repo}/resolve/main/{fileName}?download=true"


def _gh(repo: str, tag: str, fileName: str) -> str:
	return f"https://github.com/{repo}/releases/download/{tag}/{fileName}"


ASSETS: tuple[Asset, ...] = (
	Asset(
		id="llama-cpu",
		kind=KIND_LLAMA,
		name="llama.cpp (CPU, x64)",
		url=_gh("ggml-org/llama.cpp", LLAMA_VERSION, f"llama-{LLAMA_VERSION}-bin-win-cpu-x64.zip"),
		sha256="5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef",
		size=25741203,
		path=f"downloads/llama-{LLAMA_VERSION}-bin-win-cpu-x64.zip",
		archive="zip",
		target="runtime/llama",
		license="MIT",
		notes="Servidor de texto e visão compatível com a API da OpenAI.",
	),
	Asset(
		id="llama-vulkan",
		kind=KIND_LLAMA,
		name="llama.cpp (Vulkan/GPU, x64)",
		url=_gh("ggml-org/llama.cpp", LLAMA_VERSION, f"llama-{LLAMA_VERSION}-bin-win-vulkan-x64.zip"),
		sha256="71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd",
		size=39010051,
		path=f"downloads/llama-{LLAMA_VERSION}-bin-win-vulkan-x64.zip",
		archive="zip",
		target="runtime/llama-vulkan",
		license="MIT",
		notes="Tentativa de aceleração por GPU (Vulkan). Se não houver GPU Vulkan utilizável, o AccessCription volta sozinho para o runtime CPU.",
	),
	Asset(
		id="whisper-cpu",
		kind=KIND_WHISPER,
		name="whisper.cpp (CPU, x64)",
		url=_gh("ggml-org/whisper.cpp", WHISPER_VERSION, "whisper-bin-x64.zip"),
		sha256="ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b",
		size=9168428,
		path="downloads/whisper-bin-x64.zip",
		archive="zip",
		target="runtime/whisper",
		license="MIT",
		notes="Servidor local de transcrição de fala (Whisper).",
	),
	Asset(
		id="qwen2.5-vl-3b",
		kind=KIND_VISION,
		name="Qwen2.5-VL 3B (Q4_K_M)",
		url=_hf(
			"lmstudio-community/Qwen2.5-VL-3B-Instruct-GGUF",
			"Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf",
		),
		sha256="05bdb16fe7d58999e9e1d73317f5d1960362dfd514f87932eb8f4548fa35dfd7",
		size=1929901056,
		path="models/qwen2.5-vl-3b-instruct-q4_k_m.gguf",
		requires=("qwen2.5-vl-3b-mmproj",),
		license="Apache-2.0",
		notes="Modelo padrão: descreve imagens e também conversa por texto.",
	),
	Asset(
		id="qwen2.5-vl-3b-mmproj",
		kind=KIND_VISION,
		name=_("Qwen2.5-VL 3B — projetor de visão"),
		url=_hf(
			"lmstudio-community/Qwen2.5-VL-3B-Instruct-GGUF",
			"mmproj-model-f16.gguf",
		),
		sha256="b9160fe9d814d1fadf68395677468534778b39ac33c2e7561b7b218626e60d5e",
		size=1338428128,
		path="models/qwen2.5-vl-3b-mmproj-f16.gguf",
		license="Apache-2.0",
		notes="Necessário para o modelo de visão enxergar a tela.",
	),
	Asset(
		id="qwen2.5-3b-text",
		kind=KIND_TEXT,
		name=_("Qwen2.5 3B Instruct (Q4_K_M, só texto)"),
		url=_hf(
			"Qwen/Qwen2.5-3B-Instruct-GGUF",
			"qwen2.5-3b-instruct-q4_k_m.gguf",
		),
		sha256="626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d",
		size=2104932768,
		path="models/qwen2.5-3b-instruct-q4_k_m.gguf",
		license="Apache-2.0",
		notes="Alternativa menor para reescrever e perguntar, sem visão.",
	),
	Asset(
		id="whisper-tiny",
		kind=KIND_STT,
		name=_("Whisper Tiny (multilíngue)"),
		url=_hf("ggerganov/whisper.cpp", "ggml-tiny.bin"),
		sha256="be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21",
		size=77691713,
		path="models/ggml-tiny.bin",
		license="MIT",
		notes="Muito rápido e leve; precisão menor.",
	),
	Asset(
		id="whisper-base",
		kind=KIND_STT,
		name=_("Whisper Base (multilíngue)"),
		url=_hf("ggerganov/whisper.cpp", "ggml-base.bin"),
		sha256="60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe",
		size=147951465,
		path="models/ggml-base.bin",
		license="MIT",
		notes="Equilíbrio recomendado entre velocidade e precisão.",
	),
	Asset(
		id="whisper-small",
		kind=KIND_STT,
		name=_("Whisper Small (multilíngue)"),
		url=_hf("ggerganov/whisper.cpp", "ggml-small.bin"),
		sha256="1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b",
		size=487601967,
		path="models/ggml-small.bin",
		license="MIT",
		notes="Mais preciso, porém mais lento em CPU.",
	),
)

ASSET_BY_ID = {asset.id: asset for asset in ASSETS}

#: First-run setup: vision + speech + CPU binaries (~3.4 GB).
#: The Vulkan runtime is optional, only for the explicit GPU processing choice.
RECOMMENDED_IDS: tuple[str, ...] = (
	"llama-cpu",
	"whisper-cpu",
	"qwen2.5-vl-3b",
	"qwen2.5-vl-3b-mmproj",
	"whisper-base",
)

#: Text-only setup, without screen description (~2.4 GB).
MINIMAL_IDS: tuple[str, ...] = (
	"llama-cpu",
	"whisper-cpu",
	"qwen2.5-3b-text",
	"whisper-base",
)

_ALIASES = {
	"qwen2.5-vl-3b": ("qwen2.5-vl-3b-instruct-q4_k_m", "qwen2.5-vl-3b-instruct-q4_k_m.gguf"),
	"qwen2.5-vl-3b-mmproj": ("mmproj-model-f16", "mmproj-model-f16.gguf"),
	"qwen2.5-3b-text": (
		"qwen2.5-3b",
		"qwen2.5-3b-instruct",
		"qwen2.5-3b-instruct-q4_k_m",
		"qwen2.5-3b-instruct-q4_k_m.gguf",
	),
	"whisper-tiny": ("tiny", "ggml-tiny", "ggml-tiny.bin"),
	"whisper-base": ("base", "ggml-base", "ggml-base.bin"),
	"whisper-small": ("small", "ggml-small", "ggml-small.bin"),
}


def getAsset(assetId: str) -> Asset | None:
	return ASSET_BY_ID.get(str(assetId or "").strip())


def assetsOfKind(kind: str) -> tuple[Asset, ...]:
	return tuple(asset for asset in ASSETS if asset.kind == kind)


def findModel(value: str) -> Asset | None:
	"""Finds a model asset by id, file name or a friendly alias."""
	text = str(value or "").strip()
	if not text:
		return None
	lower = text.lower()
	asset = ASSET_BY_ID.get(text)
	if asset is not None:
		return asset
	for candidate in ASSETS:
		if candidate.kind not in MODEL_KINDS:
			continue
		if candidate.fileName.lower() == lower:
			return candidate
		stem = candidate.fileName.rsplit(".", 1)[0].lower()
		if stem == lower:
			return candidate
		names = _ALIASES.get(candidate.id, ())
		if lower in {name.lower() for name in names}:
			return candidate
	return None


def requiredAssets(asset: Asset) -> tuple[Asset, ...]:
	result = [asset]
	for requiredId in asset.requires:
		required = getAsset(requiredId)
		if required is not None:
			result.append(required)
	return tuple(result)


def humanSize(size: int) -> str:
	value = float(max(0, int(size or 0)))
	for unit in ("B", "KB", "MB", "GB", "TB"):
		if value < 1024 or unit == "TB":
			if unit == "B":
				return f"{int(value)} {unit}"
			return f"{value:.1f} {unit}".replace(".", ",")
		value /= 1024
	return f"{value:.1f} GB"
