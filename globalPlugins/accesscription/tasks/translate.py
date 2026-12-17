# -*- coding: UTF-8 -*-
"""Local translation with the existing Qwen model.

Pure Python: builds the strict translation request; the LLM call lives in
plugin.py, like rewrite.  Source may be "auto" (the model detects it);
dictated text gets one extra rule so the translation comes out punctuated.
"""

from __future__ import annotations

from .prompts import PromptBundle, buildTaskRequest, languageDisplayName, makeNonce, normalizeLocale

__all__ = [
	"LANGUAGES",
	"languageOptions",
	"resolveLanguage",
	"buildTranslateRequest",
]

#: (code, name in pt, name in en, es, fr, de, it).  Qwen handles all of these well.
LANGUAGES = (
	("pt", "Português", "Portuguese", "Portugués", "Portugais", "Portugiesisch", "Portoghese"),
	("en", "Inglês", "English", "Inglés", "Anglais", "Englisch", "Inglese"),
	("es", "Espanhol", "Spanish", "Español", "Espagnol", "Spanisch", "Spagnolo"),
	("fr", "Francês", "French", "Francés", "Français", "Französisch", "Francese"),
	("de", "Alemão", "German", "Alemán", "Allemand", "Deutsch", "Tedesco"),
	("it", "Italiano", "Italian", "Italiano", "Italien", "Italienisch", "Italiano"),
	("ja", "Japonês", "Japanese", "Japonés", "Japonais", "Japanisch", "Giapponese"),
	("zh", "Chinês", "Chinese", "Chino", "Chinois", "Chinesisch", "Cinese"),
	("ko", "Coreano", "Korean", "Coreano", "Coréen", "Koreanisch", "Coreano"),
	("ru", "Russo", "Russian", "Ruso", "Russe", "Russisch", "Russo"),
	("ar", "Árabe", "Arabic", "Árabe", "Arabe", "Arabisch", "Arabo"),
	("nl", "Holandês", "Dutch", "Neerlandés", "Néerlandais", "Niederländisch", "Olandese"),
)

_CODES = {row[0] for row in LANGUAGES}
_LOCALE_INDEX = {"pt": 1, "en": 2, "es": 3, "fr": 4, "de": 5, "it": 6}

_DICTATED_RULE = {
	"pt": (
		"O texto veio de um ditado por voz: traduza o sentido, pontue e "
		"capitalise corretamente no idioma de destino e remova hesitações óbvias."
	),
	"en": (
		"The text came from voice dictation: translate the meaning, punctuate "
		"and capitalise correctly in the target language and remove obvious hesitations."
	),
	"es": (
		"El texto viene de un dictado por voz: traduce el sentido, puntúa y "
		"usa las mayúsculas correctamente en el idioma de destino y elimina las vacilaciones evidentes."
	),
	"fr": (
		"Le texte vient d'une dictée vocale : traduisez le sens, ponctuez et "
		"mettez les majuscules correctement dans la langue cible et supprimez les hésitations évidentes."
	),
	"de": (
		"Der Text stammt aus einem Sprachdiktat: übersetze den Sinn, setze "
		"Zeichensetzung und Großschreibung in der Zielsprache korrekt und entferne offensichtliche Zögerlaute."
	),
	"it": (
		"Il testo proviene da una dettatura vocale: traduci il senso, punteggia e "
		"usa correttamente le maiuscole nella lingua di destinazione e rimuovi le esitazioni evidenti."
	),
}


def resolveLanguage(value: str | None, *, allowAuto: bool = False, default: str = "en") -> str:
	code = str(value or "").strip().lower().split("-")[0]
	if allowAuto and code in {"", "auto"}:
		return "auto"
	return code if code in _CODES else default


def languageOptions(locale: str = "pt", *, includeAuto: bool = False) -> tuple[list[str], list[str]]:
	"""(values, labels) for a settings combobox."""
	loc = normalizeLocale(locale)
	values: list[str] = []
	labels: list[str] = []
	if includeAuto:
		values.append("auto")
		labels.append({"pt": "Automático", "es": "Automático", "fr": "Automatique", "de": "Automatisch", "it": "Automatico"}.get(loc, "Automatic"))
	index = _LOCALE_INDEX.get(loc, 2)
	for row in LANGUAGES:
		values.append(row[0])
		labels.append(row[index])
	return values, labels


def _sourceName(source: str, locale: str) -> str:
	if source == "auto":
		return {
			"pt": "idioma detectado automaticamente no texto",
			"es": "idioma detectado automáticamente en el texto",
			"fr": "langue détectée automatiquement dans le texte",
			"de": "automatisch im Text erkannte Sprache",
			"it": "lingua rilevata automaticamente nel testo",
		}.get(normalizeLocale(locale), "the language automatically detected in the text")
	return languageDisplayName(source, locale)


def buildTranslateRequest(
	text: str,
	*,
	sourceLanguage: str = "auto",
	targetLanguage: str = "pt",
	dictated: bool = False,
	locale: str = "pt",
	addonDir: str = "",
	dataDir: str | None = None,
	promptProfile: str = "auto",
	nonce: str | None = None,
) -> PromptBundle | None:
	if not (text or "").strip():
		return None
	loc = normalizeLocale(locale)
	source = resolveLanguage(sourceLanguage, allowAuto=True, default="auto")
	target = resolveLanguage(targetLanguage, default="pt")
	bundle = buildTaskRequest(
		"translate",
		text,
		language=target,
		locale=loc,
		addonDir=addonDir,
		dataDir=dataDir,
		promptProfile=promptProfile,
		extraVariables={
			"sourceLanguage": _sourceName(source, loc),
			"targetLanguage": languageDisplayName(target, loc),
		},
		nonce=nonce or makeNonce(),
	)
	# The small local model tends to answer in the language of these
	# instructions (or of the source text) when the source is automatic.
	# Repeat the target, in both instruction languages, as the last word.
	targetPt = languageDisplayName(target, "pt")
	targetEn = languageDisplayName(target, "en")
	bundle.system = (
		f"{bundle.system}\n\n"
		f"Regra obrigatória: a saída deve estar somente em {targetPt} "
		f"({targetEn}). Nunca responda no idioma do texto de origem nem "
		f"no idioma destas instruções se ele for diferente de {targetPt}. "
		f"Mandatory rule: the output must be only in {targetEn}. "
		f"Never answer in the source language or in the language of these "
		f"instructions if it differs from {targetEn}."
	)
	if dictated:
		label = {"pt": "Regra adicional:", "es": "Regla adicional:", "fr": "Règle supplémentaire :", "de": "Zusätzliche Regel:", "it": "Regola aggiuntiva:"}.get(loc, "Additional rule:")
		bundle.system = f"{bundle.system}\n\n{label}\n{_DICTATED_RULE.get(loc, _DICTATED_RULE["en"])}"
	return bundle
