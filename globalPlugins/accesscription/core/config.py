# -*- coding: UTF-8 -*-
"""NVDA configuration spec and access helpers.

Local-first: everything runs on this computer unless the user turns on
online models (``online.enabled``, off by default) and picks "online"
for a function.  API keys never live here; they are DPAPI-encrypted in
``secrets.dat`` (see core/secrets.py).  Old entries from earlier
versions (providers, privacy mode, fallback) are simply ignored.

The confspec still declares every key so old nvda.ini values keep loading
(cleanup, dictate mode, whisper model, log level debug, history on/off...).
Technical tuning is no longer exposed in the settings UI: the EMBEDDED values
below are what the code actually uses, regardless of stale values in the ini
file (for example an old idleShutdownMinutes=1 or threads=8).
"""

from __future__ import annotations

from .i18n import _

__all__ = [
	"CONFIG_SECTION",
	"EMBEDDED",
	"confspec",
	"initConfig",
	"conf",
	"taskConf",
	"promptsConf",
	"describeConf",
	"getValue",
	"setValue",
	"resetDefaults",
	"STARTER_VOCABULARY",
	"effectiveVocabulary",
]

CONFIG_SECTION = "accesscription"
CONFIG_VERSION = 1

#: Starter dictation vocabulary (1.4.0): a few short proper names the
#: recogniser tends to mis-hear ("ditado" coming out as "editado").
#: Used only while the saved field is empty; anything the user typed
#: is kept untouched.  Edit it in settings, Dictation group,
#: comma-separated.
STARTER_VOCABULARY = (
	"ditado, AccessCription, NVDA, Laís, Freight Fate, "
	"AccessWeather, Groq, Gemini"
)


def effectiveVocabulary(saved) -> str:
	"""Saved vocabulary, or the starter list while the field is empty."""
	text = str(saved or "").strip()
	return text if text else STARTER_VOCABULARY

#: Sensible defaults embedded in code (not shown in the settings UI).
#: CPU threads are automatic: max(1, cpu_count - 1), see runtime/manager.py.
EMBEDDED = {
	"idleShutdownMinutes": 10,
	"requestTimeout": 180,
	"maxTokens": 2048,
	"historyRetentionDays": 90,
	"historyMaxArtifacts": 500,
	"historyMaxThreads": 200,
	"describeDetail": "normal",
	"describeScope": "auto",
	"describeIncludeTree": "auto",
	"describeMaxImageSide": 1024,
	"describeScreenMaxImageSide": 1568,
	"localContext": 8192,
	"localGpuLayers": 999,  # only in GPU processing mode; CPU fallback in manager
	"promptProfile": "auto",
}

confspec = {
	"configVersion": "integer(default=1)",
	"language": 'option("auto", "pt", "pt_BR", "en", "es", "fr", "de", "it", default="auto")',
	"speakResults": "boolean(default=True)",
	"showResultPanel": "boolean(default=True)",
	"copyResultToClipboard": "boolean(default=False)",
	"progressBeep": "boolean(default=True)",
	# What's-new window on update; lastSeenVersion is bookkeeping, not a
	# user setting, and is deliberately absent from DEFAULTS below so
	# restoring defaults never makes the window pop up again.
	"showWhatsNew": "boolean(default=True)",
	"lastSeenVersion": 'string(default="")',
	"streamSpeech": "boolean(default=True)",
	"history": "boolean(default=True)",
	"historyRetentionDays": "integer(default=90, min=0, max=3650)",
	"historyMaxArtifacts": "integer(default=500, min=10, max=10000)",
	"historyMaxThreads": "integer(default=200, min=10, max=10000)",
	"saveDictations": "boolean(default=True)",
	"storeImages": "boolean(default=False)",
	"idleShutdownMinutes": "integer(default=10, min=0, max=240)",
	"logLevel": 'option("debug", "info", "warning", "error", default="info")',
	"requestTimeout": "integer(default=180, min=10, max=900)",
	"maxTokens": "integer(default=2048, min=0, max=32768)",
	"tasks": {
		"describe": {
			"scope": 'option("auto", "focus", "navigator", "window", "screen", "clipboard", default="auto")',
			"detail": 'option("short", "normal", "detailed", default="normal")',
			"includeAccessibilityTree": 'option("auto", "always", "never", default="auto")',
		},
		"dictate": {
			"language": 'string(default="pt")',
			"mode": 'option("review", "insert", "clipboard", default="review")',
			"punctuation": "boolean(default=True)",
			"cleanup": 'option("off", "punctuation", "full", default="off")',
			# Legacy (1.0.7-1.0.8) dictation style, ignored since
			# 1.0.9: style lives in the rewrite modes now.  Kept in
			# the spec so an old saved value never breaks loading.
			"style": 'option("spoken", "casual", "formal", "technical", "relaxed", default="spoken")',
			"translateTarget": 'string(default="en")',
		},
		"translate": {
			"sourceLanguage": 'string(default="auto")',
			"targetLanguage": 'string(default="pt")',
		},
		"rewrite": {
			# Last rewrite mode chosen in the dialog; pre-1.0.9
			# presets stay valid and map onto modes when read.
			"preset": 'option("correct", "formal", "casual", "summarized", "detailed", "technical", "relaxed", "custom", "improve", "summarize", "informal", "bullets", "reply", "translate", default="correct")',
			"preview": "boolean(default=True)",
		},
		"ask": {
		},
	},
	"prompts": {
		"outputLanguage": 'option("auto", "pt-BR", "pt-PT", "en", "es", "fr", "de", "it", default="auto")',
		"promptProfile": 'option("auto", "full", "compact", default="auto")',
		"showFinalPrompt": "boolean(default=False)",
		"personalInstructions": "string(default=\"\")",
	},
	"audio": {
		"device": 'string(default="default")',
		"punctuationCommands": "boolean(default=True)",
		"vocabulary_pt": 'string(default="' + "ditado, AccessCription, NVDA, Laís, Freight Fate, AccessWeather, Groq, Gemini" + '")',
	},
	"local": {
		"textModel": 'string(default="")',  # "" = automatic: best installed
		"whisperModel": 'string(default="")',  # "" = automatic: best installed
		"threads": "integer(default=0, min=0, max=64)",
		"gpuLayers": "integer(default=0, min=0, max=200)",
		# auto = CPU (measured safe default); gpu = try Vulkan, fall back to CPU.
		"processing": 'option("auto", "cpu", "gpu", default="auto")',
		"context": "integer(default=8192, min=1024, max=65536)",
	},
	"describe": {
		"maxImageSide": "integer(default=1024, min=512, max=4096)",
	},
	# Online models (1.0.0): master switch off by default, so the
	# add-on stays 100% offline until the user opts in.  Per function,
	# "local" or "online": dictate -> Groq, translate -> Microsoft
	# Translator (no key), describe/rewrite -> Gemini,
	# cleanup and rewrite -> Groq text model (same key as dictation).
	# Groq text and Gemini models are fixed defaults since 1.2.0;
	# the model keys below only keep old saved values loading.
	# Keys are NOT stored here; see core/secrets.py.
	"online": {
		"enabled": "boolean(default=False)",
		# Extra attempts after a temporary online failure (5xx,
		# timeout, network) before the local fallback (1.5.0);
		# 0 = fall back at once.  The wait between attempts is a
		# fixed five seconds (core/online.py).
		"retries": "integer(default=2, min=0, max=5)",
		"dictate": 'option("local", "online", default="local")',
		"translate": 'option("local", "online", default="local")',
		"describe": 'option("local", "online", default="local")',
		"rewrite": 'option("local", "online", default="local")',
		"cleanup": 'option("local", "online", default="local")',
		"geminiModel": 'string(default="gemini-3.5-flash-lite")',
		"groqModel": 'string(default="whisper-large-v3")',
		"groqTextModel": 'string(default="qwen/qwen3.8-27b")',  # legacy: fixed since 1.2.0, saved value ignored
	},
}


def initConfig() -> None:
	"""Registers the add-on section in NVDA's configuration."""
	import config

	config.conf.spec[CONFIG_SECTION] = confspec


def conf():
	import config

	return config.conf[CONFIG_SECTION]


def taskConf(task: str):
	return conf()["tasks"][task]


def promptsConf():
	return conf()["prompts"]


def describeConf():
	return conf()["describe"]


#: Flat defaults used by ``resetDefaults`` and by dialogs that need to restore
#: one value.  Paths are tuples so nested sections are addressed explicitly.
DEFAULTS = {
	("language",): "auto",
	("speakResults",): True,
	("showResultPanel",): True,
	("copyResultToClipboard",): False,
	("progressBeep",): True,
	("showWhatsNew",): True,
	("streamSpeech",): True,
	("history",): True,
	("historyRetentionDays",): 90,
	("historyMaxArtifacts",): 500,
	("historyMaxThreads",): 200,
	("saveDictations",): True,
	("storeImages",): False,
	("idleShutdownMinutes",): 10,
	("logLevel",): "info",
	("requestTimeout",): 180,
	("maxTokens",): 2048,
	("tasks", "describe", "scope"): "auto",
	("tasks", "describe", "detail"): "normal",
	("tasks", "describe", "includeAccessibilityTree"): "auto",
	("tasks", "dictate", "language"): "pt",
	("tasks", "dictate", "mode"): "review",
	("tasks", "dictate", "punctuation"): True,
	("tasks", "dictate", "cleanup"): "off",
	("tasks", "dictate", "translateTarget"): "en",
	("tasks", "translate", "sourceLanguage"): "auto",
	("tasks", "translate", "targetLanguage"): "pt",
	("tasks", "rewrite", "preset"): "correct",
	("tasks", "rewrite", "preview"): True,
	("prompts", "outputLanguage"): "auto",
	("prompts", "promptProfile"): "auto",
	("prompts", "showFinalPrompt"): False,
	("prompts", "personalInstructions"): "",
	("audio", "device"): "default",
	("audio", "punctuationCommands"): True,
	("audio", "vocabulary_pt"): STARTER_VOCABULARY,
	("local", "textModel"): "",
	("local", "whisperModel"): "",
	("local", "threads"): 0,
	("local", "gpuLayers"): 0,
	("local", "processing"): "auto",
	("local", "context"): 8192,
	("describe", "maxImageSide"): 1024,
	# Restoring defaults turns online models back off.  Saved API keys
	# are deliberately kept: they are credentials, not settings.
	("online", "enabled"): False,
	("online", "retries"): 2,
	("online", "dictate"): "local",
	("online", "translate"): "local",
	("online", "describe"): "local",
	("online", "rewrite"): "local",
	("online", "cleanup"): "local",
	("online", "geminiModel"): "gemini-3.5-flash-lite",
	("online", "groqModel"): "whisper-large-v3",
	("online", "groqTextModel"): "qwen/qwen3.8-27b",
}


def getValue(path, default=None):
	"""Reads a value by tuple path without raising when a section is missing."""
	section = conf()
	for part in path[:-1]:
		try:
			section = section[part]
		except (KeyError, TypeError):
			return default
	try:
		return section[path[-1]]
	except (KeyError, TypeError):
		return default


def setValue(path, value) -> None:
	section = conf()
	for part in path[:-1]:
		section = section[part]
	section[path[-1]] = value


def resetDefaults() -> None:
	"""Restores every option that Phase 0 exposes in the settings dialog."""
	for path, value in DEFAULTS.items():
		try:
			setValue(path, value)
		except (KeyError, TypeError):
			# An old configuration may lack a newer subsection; the config spec
			# will create it on the next load.
			pass
