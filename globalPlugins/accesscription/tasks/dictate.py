# -*- coding: UTF-8 -*-
"""Dictation post-processing: spoken punctuation, tidy-up and cleanup prompts.

Audio capture and transcription live in ``audio`` and the provider; this file
is pure Python so the rules can be unit tested.
"""

from __future__ import annotations

import re
import unicodedata

from ..core.text import normalizeWhitespace, truncate
from .prompts import PromptBundle, buildTaskRequest, makeNonce, normalizeLocale

__all__ = [
	"SPOKEN_PUNCTUATION",
	"applySpokenPunctuation",
	"fixAddresses",
	"tidyPunctuation",
	"needsPunctuationSafetyNet",
	"applyPunctuationSafetyNet",
	"cleanTranscript",
	"buildCleanupRequest",
	"buildVocabularyPrompt",
	"buildTranscriptionPrompt",
	"stripTranscriptionPromptEcho",
	"TRANSCRIPTION_STYLE_EXAMPLES",
	"resolveCleanup",
	"MAX_VOCABULARY_CHARS",
]

MAX_VOCABULARY_CHARS = 600

SPOKEN_PUNCTUATION = {
	"pt": {
		"ponto de interrogação": "?",
		"ponto de interrogacao": "?",
		"ponto de exclamação": "!",
		"ponto de exclamacao": "!",
		"ponto e vírgula": ";",
		"ponto e virgula": ";",
		"dois pontos": ":",
		"ponto final": ".",
		"reticências": "…",
		"reticencias": "…",
		"novo parágrafo": "\n\n",
		"novo paragrafo": "\n\n",
		"nova linha": "\n",
		"abre parênteses": "(",
		"abre parenteses": "(",
		"fecha parênteses": ")",
		"fecha parenteses": ")",
		"abre aspas": "“",
		"fecha aspas": "”",
		"travessão": "—",
		"travessao": "—",
		"vírgula": ",",
		"virgula": ",",
		"parágrafo": "\n\n",
		"paragrafo": "\n\n",
		"hífen": "-",
		"hifen": "-",
		"sublinhado": "_",
		"por cento": "%",
		"cifrão": "R$",
		"cifrao": "R$",
		"e comercial": "&",
		"arroba": "@",
		"asterisco": "*",
		"barra": "/",
		"barra invertida": "\\",
	},
	"es": {
		"signo de interrogación": "?",
		"signo de exclamación": "!",
		"punto y coma": ";",
		"dos puntos": ":",
		"punto final": ".",
		"puntos suspensivos": "…",
		"nuevo párrafo": "\n\n",
		"nueva línea": "\n",
		"abrir paréntesis": "(",
		"cerrar paréntesis": ")",
		"abrir comillas": "“",
		"cerrar comillas": "”",
		"guión largo": "—",
		"coma": ",",
		"párrafo": "\n\n",
		"guión": "-",
		"guión bajo": "_",
		"por ciento": "%",
		"arroba": "@",
		"asterisco": "*",
		"barra": "/",
	},
	"fr": {
		"point d'interrogation": "?",
		"point d'exclamation": "!",
		"point-virgule": ";",
		"deux points": ":",
		"point final": ".",
		"points de suspension": "…",
		"nouveau paragraphe": "\n\n",
		"nouvelle ligne": "\n",
		"ouvrir la parenthèse": "(",
		"fermer la parenthèse": ")",
		"ouvrir les guillemets": "“",
		"fermer les guillemets": "”",
		"tiret long": "—",
		"virgule": ",",
		"paragraphe": "\n\n",
		"tiret": "-",
		"trait de soulignement": "_",
		"pour cent": "%",
		"arobase": "@",
		"astérisque": "*",
		"barre oblique": "/",
	},
	"de": {
		"Fragezeichen": "?",
		"Ausrufezeichen": "!",
		"Semikolon": ";",
		"Doppelpunkt": ":",
		"Punkt": ".",
		"Auslassungspunkte": "…",
		"neuer Absatz": "\n\n",
		"neue Zeile": "\n",
		"Klammer auf": "(",
		"Klammer zu": ")",
		"Anführungszeichen auf": "“",
		"Anführungszeichen zu": "”",
		"Gedankenstrich": "—",
		"Komma": ",",
		"Absatz": "\n\n",
		"Bindestrich": "-",
		"Unterstrich": "_",
		"Prozent": "%",
		"At-Zeichen": "@",
		"Sternchen": "*",
		"Schrägstrich": "/",
	},
	"it": {
		"punto interrogativo": "?",
		"punto esclamativo": "!",
		"punto e virgola": ";",
		"due punti": ":",
		"punto finale": ".",
		"punti di sospensione": "…",
		"nuovo paragrafo": "\n\n",
		"nuova riga": "\n",
		"apri parentesi": "(",
		"chiudi parentesi": ")",
		"apri virgolette": "“",
		"chiudi virgolette": "”",
		"trattino lungo": "—",
		"virgola": ",",
		"paragrafo": "\n\n",
		"trattino": "-",
		"trattino basso": "_",
		"per cento": "%",
		"chiocciola": "@",
		"asterisco": "*",
		"barra": "/",
	},
	"en": {
		"question mark": "?",
		"exclamation point": "!",
		"exclamation mark": "!",
		"semicolon": ";",
		"full stop": ".",
		"period": ".",
		"comma": ",",
		"colon": ":",
		"new paragraph": "\n\n",
		"new line": "\n",
		"open parenthesis": "(",
		"close parenthesis": ")",
		"open quote": "“",
		"close quote": "”",
		"dash": "—",
		"hyphen": "-",
		"underscore": "_",
		"percent sign": "%",
		"at sign": "@",
		"ampersand": "&",
		"asterisk": "*",
		"slash": "/",
		"backslash": "\\",
	},
}

_CAPITAL = re.compile(r"(^|[.!?…]\s+|\n+)([a-zà-öø-ÿ])", re.UNICODE)
_SPACE_BEFORE = re.compile(r"[ \t]+([,.;:!?…])")
_SPACE_AFTER = re.compile(r"([,;!?])(?=[^\s\d])")
_DOT_SPACE = re.compile(r"(?<!\d)\.(?=[A-Za-zÀ-ÿ])")
_END_OK = tuple(".!?…:;\"'”’)»]")

_FULL_RULES = {
	"pt": (
		"Além da pontuação, remova hesitações e repetições óbvias do ditado, "
		"corrija palavras claramente transcritas erradas e mantenha o significado. "
		"Não resuma, não traduza e não acrescente conteúdo."
	),
	"es": (
		"Además de la puntuación, elimina vacilaciones y repeticiones evidentes del dictado, "
		"corrige las palabras claramente mal transcritas y mantén el significado. "
		"No resumas, no traduzcas y no añadas contenido."
	),
	"fr": (
		"En plus de la ponctuation, supprimez les hésitations et répétitions évidentes de la dictée, "
		"corrigez les mots clairement mal transcrits et gardez le sens. "
		"Ne résumez pas, ne traduisez pas et n'ajoutez aucun contenu."
	),
	"de": (
		"Entferne zusätzlich zur Zeichensetzung offensichtliche Zögerlaute und Wiederholungen aus dem Diktat, "
		"korrigiere klar falsch transkribierte Wörter und behalte die Bedeutung. "
		"Fasse nicht zusammen, übersetze nicht und füge nichts hinzu."
	),
	"it": (
		"Oltre alla punteggiatura, rimuovi esitazioni e ripetizioni evidenti della dettatura, "
		"correggi le parole chiaramente trascritte male e mantieni il significato. "
		"Non riassumere, non tradurre e non aggiungere contenuti."
	),
	"en": (
		"In addition to punctuation, remove obvious hesitation and repeated words, "
		"fix clearly mis-transcribed words and keep the meaning. "
		"Do not summarise, translate or add content."
	),
}

# Online cleanup always fixes clear transcription errors, even at the
# "punctuation" level: a large text model can tell "editado" from
# "ditado" by context, which the small local model often cannot.
_ONLINE_RULES = {
	"pt": "Corrija também palavras claramente transcritas erradas pelo contexto, hesitações e repetições óbvias. Não resuma, não traduza, não acrescente conteúdo e preserve nomes, números, e-mails e sites como estão.",
	"es": "Corrige también las palabras claramente mal transcritas por el contexto, las vacilaciones y las repeticiones evidentes. No resumas, no traduzcas, no añadas contenido y conserva nombres, números, correos y sitios tal como están.",
	"fr": "Corrigez aussi les mots clairement mal transcrits d'après le contexte, les hésitations et les répétitions évidentes. Ne résumez pas, ne traduisez pas, n'ajoutez aucun contenu et conservez noms, nombres, e-mails et sites tels quels.",
	"de": "Korrigiere auch klar falsch transkribierte Wörter aus dem Zusammenhang, Zögerlaute und offensichtliche Wiederholungen. Fasse nicht zusammen, übersetze nicht, füge nichts hinzu und bewahre Namen, Zahlen, E-Mails und Websites unverändert.",
	"it": "Correggi anche le parole chiaramente trascritte male dal contesto, le esitazioni e le ripetizioni evidenti. Non riassumere, non tradurre, non aggiungere contenuti e conserva nomi, numeri, e-mail e siti così come sono.",
	"en": "Also fix words clearly mis-transcribed from context, hesitations and obvious repetitions. Do not summarise, translate or add content, and preserve names, numbers, e-mails and websites as they are.",
}


def _phrasePattern(phrase: str) -> str:
	parts = [re.escape(part) for part in phrase.split()]
	return r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)"


def applySpokenPunctuation(text: str, locale: str = "pt", enabled: bool = True) -> str:
	if not text or not enabled:
		return text or ""
	loc = normalizeLocale(locale)
	table = SPOKEN_PUNCTUATION.get(loc) or SPOKEN_PUNCTUATION["en"]
	phrases = sorted(table, key=len, reverse=True)
	pattern = re.compile("|".join(_phrasePattern(phrase) for phrase in phrases), re.IGNORECASE)
	lookup = {phrase.lower(): value for phrase, value in table.items()}

	def replace(match: re.Match) -> str:
		word = match.group(0)
		value = lookup.get(re.sub(r"\s+", " ", word).lower())
		return value if value is not None else word

	return pattern.sub(replace, text)


# --- E-mail / site dictation (1.0.6) -------------------------------------
# Whisper writes a dictated address as separate capitalised fragments
# ("Tadeu. Junior. Tecladista. Gmail. Com") or with spaces around the
# separators ("tadeu ponto junior arroba gmail ponto com").  The rules
# below are deliberately conservative: they only join a sequence when
# it ends in a known mail provider + TLD, a known TLD with at least
# three labels, or carries an explicit @ / www / scheme.  Ordinary
# sentences with the word "ponto" are never touched.

_TLDS = {
	"com", "net", "org", "info", "biz", "io", "dev", "app", "me",
	"br", "pt", "es", "fr", "de", "it", "uk", "eu", "co", "gov",
	"edu", "mil", "tv", "cc", "online", "site", "tech", "store",
}
# Second-level labels that only make sense glued to a TLD (com.br...).
_SECOND_LEVEL = {"com", "net", "org", "gov", "edu", "mil", "co", "ac", "jus", "leg"}
_MAIL_PROVIDERS = {
	"gmail", "hotmail", "outlook", "icloud", "yahoo", "live", "msn",
	"protonmail", "proton", "aol", "uol", "bol", "terra", "ig",
	"gmx", "zoho", "yandex", "mail", "email", "inbox",
}
# Spoken separator words per locale ("dot" and friends).  They are NOT
# in SPOKEN_PUNCTUATION: "ponto de ônibus" must stay a bus stop.
_DOT_WORDS = {
	"pt": ("ponto",), "en": ("dot",), "es": ("punto",),
	"fr": ("point",), "de": ("punkt",), "it": ("punto",),
}
_AT_WORDS = {
	"pt": ("arroba",), "en": ("at sign", "at"), "es": ("arroba",),
	"fr": ("arobase",), "de": ("at-zeichen", "at"), "it": ("chiocciola",),
}
_LABEL = r"[A-Za-zÀ-ÿ0-9]+(?:[-_][A-Za-zÀ-ÿ0-9]+)*"
# A label sequence separated by ". ", " . " or a spoken dot word.
def _sequencePattern(loc: str) -> re.Pattern:
	dot = "|".join(re.escape(w) for w in _DOT_WORDS.get(loc, ("dot",)))
	sep = rf"(?:\s*\.\s+|\s+(?:{dot})\s+|\s*\.\s*(?=[A-Za-zÀ-ÿ0-9]))"
	return re.compile(rf"(?<!\w)({_LABEL}(?:{sep}{_LABEL}){{1,7}})(?!\w)", re.IGNORECASE)


def _splitLabels(sequence: str, loc: str) -> list[str]:
	dot = "|".join(re.escape(w) for w in _DOT_WORDS.get(loc, ("dot",)))
	parts = re.split(rf"\s*\.\s*|\s+(?:{dot})\s+", sequence, flags=re.IGNORECASE)
	return [part for part in parts if part]


def _joinSequence(labels: list[str]) -> str | None:
	"""Joined address for a label sequence, or None to leave it alone."""
	if len(labels) < 2:
		return None
	lower = [label.lower() for label in labels]
	# provider + TLD at the end: the labels before it are the mailbox,
	# even when the @ was never spoken ("... Tecladista. Gmail. Com").
	if (
		len(labels) >= 3
		and lower[0] != "www"
		and lower[-2] in _MAIL_PROVIDERS
		and lower[-1] in _TLDS
	):
		return ".".join(lower[:-2]) + "@" + lower[-2] + "." + lower[-1]
	# www / scheme host, or three-plus labels ending in a known TLD
	# (jrtek.ddns.net, exemplo.com.br).  Two labels alone are too
	# ambiguous ("chegou. Com" style fragments stay untouched).
	if lower[-1] in _TLDS and (len(labels) >= 3 or lower[0] == "www"):
		# A second-level ending (com.br) needs a real name before it.
		if lower[-2] in _SECOND_LEVEL and len(labels) < 3:
			return None
		# Sentence-like sequences (long capitalised words that are not
		# the final labels) are only joined for known endings above;
		# here require every label to look address-like.
		if all(len(label) <= 20 for label in labels):
			return ".".join(lower)
	return None


def _formatPhoneDigits(digits: str) -> str | None:
	"""Brazilian phone from bare digits, or None if it is not one.

	11 digits with a mobile 9, or 10 digits landline, both with a
	plausible area code.  Used only where the context already says
	phone (a www.<digits>.com.br mangling, a spoken groups pattern),
	never for a bare number in running text, which could be a
	document or an order number.
	"""
	if len(digits) == 11 and digits[2] == "9" and digits[0] != "0":
		return f"({digits[:2]}) {digits[2:7]}-{digits[7:]}"
	if len(digits) == 10 and digits[0] != "0" and digits[2] in "2345":
		return f"({digits[:2]}) {digits[2:6]}-{digits[6:]}"
	return None


def _fixMangledAddresses(text: str) -> str:
	"""Undoes www./scheme manglings Whisper adds to dictated addresses.

	Seen in real dictation (1.0.7): the style example's www site made
	Whisper glue "www." onto e-mails and even a phone number, and
	produce "www.https://jrtek.ddns.net".  Conservative repairs only:
	- "www.https://host" / "www.http://host" -> "https://host"
	- "www.<phone>.com.br" (or .com/.net) -> the formatted phone
	- "www.<local>@provider" -> "<local>@provider"
	- "www.<local>.<provider>.com[.br]" -> "<local>@<provider>.com"
	An address that is already well formed is left untouched.
	"""
	out = re.sub(
		r"(?<!\w)www\.(https?://)",
		r"\1",
		text,
		flags=re.IGNORECASE,
	)
	out = re.sub(
		r"(?<!\w)www\s+(https?://)",
		r"\1",
		out,
		flags=re.IGNORECASE,
	)

	def phoneSite(match: re.Match) -> str:
		formatted = _formatPhoneDigits(match.group(1))
		return formatted if formatted is not None else match.group(0)

	out = re.sub(
		r"(?<!\w)www\.(\d{10,11})\.(?:com\.br|com|net|org)(?!\w)",
		phoneSite,
		out,
		flags=re.IGNORECASE,
	)
	out = re.sub(
		r"(?<!\w)www\.([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})(?!\w)",
		lambda m: m.group(1).lower(),
		out,
		flags=re.IGNORECASE,
	)

	def providerSite(match: re.Match) -> str:
		local = match.group(1).lower()
		provider = match.group(2).lower()
		tld = match.group(3).lower()
		return f"{local}@{provider}.{tld}"

	providers = "|".join(sorted(_MAIL_PROVIDERS))
	out = re.sub(
		rf"(?<!\w)www\.({_LABEL}(?:\.{_LABEL})*)\.({providers})\.(com|net|org)(?:\.br)?(?!\w)",
		providerSite,
		out,
		flags=re.IGNORECASE,
	)
	return out


def fixAddresses(text: str, locale: str = "pt") -> str:
	"""Joins dictated e-mails/sites; leaves ordinary text untouched."""
	if not text:
		return text or ""
	loc = normalizeLocale(locale)
	out = _fixMangledAddresses(text)
	# Explicit @ with spaces around it, separators already spoken:
	# "tadeu.junior @ gmail . com", "tadeu @ gmail ponto com".
	dot = "|".join(re.escape(w) for w in _DOT_WORDS.get(loc, ("dot",)))
	at = "|".join(re.escape(w) for w in _AT_WORDS.get(loc, ("at",)))
	emailPattern = re.compile(
		rf"(?<!\w)({_LABEL}(?:(?:\s*\.\s*|\s+(?:{dot})\s+){_LABEL})*)"
		rf"\s*(?:@|\s+(?:{at})\s+)\s*"
		rf"({_LABEL}(?:(?:\s*\.\s*|\s+(?:{dot})\s+){_LABEL})+)(?!\w)",
		re.IGNORECASE,
	)

	def joinEmail(match: re.Match) -> str:
		local = ".".join(_splitLabels(match.group(1), loc)).lower()
		domainLabels = [label.lower() for label in _splitLabels(match.group(2), loc)]
		if domainLabels[-1] not in _TLDS:
			return match.group(0)
		return local + "@" + ".".join(domainLabels)

	out = emailPattern.sub(joinEmail, out)
	# Scheme with spaces: "https : / / www . exemplo . com".
	out = re.sub(
		r"\b(https?)\s*:\s*/\s*/\s*",
		lambda m: m.group(1).lower() + "://",
		out,
		flags=re.IGNORECASE,
	)
	# Bare label sequences (no @ spoken).
	def joinSequence(match: re.Match) -> str:
		labels = _splitLabels(match.group(1), loc)
		joined = _joinSequence(labels)
		return joined if joined is not None else match.group(0)

	out = _sequencePattern(loc).sub(joinSequence, out)
	# Phone: DDD + mobile in spoken groups, "11 98765 4321" /
	# "11 9 8765 4321" -> "(11) 98765-4321".  Digit groups only.
	out = re.sub(
		r"(?<!\d)(\d{2})\s+(9)\s*(\d{4})\s+(\d{4})(?!\d)",
		r"(\1) \2\3-\4",
		out,
	)
	out = re.sub(
		r"(?<!\d)(\d{2})\s+(9\d{4})\s+(\d{4})(?!\d)",
		r"(\1) \2-\3",
		out,
	)
	# Landline in groups: "22 3333 4444" -> "(22) 3333-4444".  The
	# first subscriber digit 2-5 keeps years and times out of it.
	out = re.sub(
		r"(?<!\d)([1-9]\d)\s+([2-5]\d{3})\s+(\d{4})(?!\d)",
		r"(\1) \2-\3",
		out,
	)
	# Country code spoken as "+55" or "mais 55" before a formatted
	# number: keep it, glued to the number it belongs to.
	out = re.sub(
		r"(?<!\w)(?:\+|mais\s+)55\s+(\(\d{2}\)\s)",
		r"+55 \1",
		out,
		flags=re.IGNORECASE,
	)
	return out


_ADDRESS_PROTECT = re.compile(
	r"(?:https?://)?(?:www\.)?[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
	r"|https?://[^\s]+"
	r"|www\.[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:/[^\s]*)?"
	r"|[A-Za-z0-9-]+\.[A-Za-z0-9-]+\.(?:com\.br|net|org|io|dev|app|br|pt|es|fr|de|it|uk|eu)\b"
)

def tidyPunctuation(text: str) -> str:
	out = normalizeWhitespace(text or "")
	if not out:
		return ""
	# Protect addresses/URLs: tidy rules would otherwise insert spaces
	# after their dots and capitalise their labels.
	protected: list[str] = []

	def stash(match: re.Match) -> str:
		protected.append(match.group(0).lower() if "@" in match.group(0) or "www." in match.group(0).lower() else match.group(0))
		return f"\ue000{len(protected) - 1}\ue001"

	out = _ADDRESS_PROTECT.sub(stash, out)
	out = _SPACE_BEFORE.sub(r"\1", out)
	out = _SPACE_AFTER.sub(r"\1 ", out)
	out = _DOT_SPACE.sub(". ", out)
	out = re.sub(r"[ \t]{2,}", " ", out)
	out = _CAPITAL.sub(lambda match: match.group(1) + match.group(2).upper(), out)
	out = out.strip()
	# No final full stop glued to an address that ends the dictation.
	if out and not out.endswith(_END_OK) and not out.endswith("\ue001"):
		out += "."
	for index, value in enumerate(protected):
		out = out.replace(f"\ue000{index}\ue001", value)
	return out


#: A raw transcript longer than this many words with no punctuation at
#: all means Whisper ignored the style example (seen intermittently on
#: Groq, 1.0.4).  Only then does the safety net below kick in.
PUNCTUATION_SAFETY_NET_MIN_WORDS = 13

_SENTENCE_PUNCTUATION = set(".,;:!?…¡¿")
_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def needsPunctuationSafetyNet(text: str) -> bool:
	"""True for a long raw transcript with no punctuation whatsoever.

	Clear criterion: more than 12 words and not a single sentence
	punctuation mark (``. , ; : ! ? …``, plus ``¡ ¿``).  Short
	transcripts and anything already punctuated never qualify.
	"""
	value = text or ""
	if any(char in _SENTENCE_PUNCTUATION for char in value):
		return False
	return len(_WORD.findall(value)) >= PUNCTUATION_SAFETY_NET_MIN_WORDS


def applyPunctuationSafetyNet(text: str) -> tuple[str, bool]:
	"""Minimal deterministic formatting for an unpunctuated transcript.

	Returns ``(text, applied)``.  This is formatting, not cleanup: it
	only capitalises the first letter and adds the final full stop.
	It deliberately invents no commas or sentence breaks in the
	middle, because where they belong cannot be known locally; real
	punctuation remains the model's job (style example) or the
	optional model cleanup's.  It therefore applies even with
	dictation cleanup off, like the existing tidy-up always has.
	"""
	value = normalizeWhitespace(text or "")
	if not needsPunctuationSafetyNet(value):
		return value, False
	for index, char in enumerate(value):
		if char.isalpha():
			value = value[:index] + char.upper() + value[index + 1:]
			break
	if value and not value.endswith(_END_OK):
		value += "."
	return value, True


def cleanTranscript(text: str, locale: str = "pt", spokenPunctuation: bool = True) -> str:
	processed = applySpokenPunctuation(text, locale, spokenPunctuation)
	processed = fixAddresses(processed, locale)
	processed, _applied = applyPunctuationSafetyNet(processed)
	return tidyPunctuation(processed)


def resolveCleanup(level: str | None) -> str:
	value = (level or "off").strip().lower()
	return value if value in {"off", "punctuation", "full"} else "off"


def buildCleanupRequest(
	transcript: str,
	level: str = "punctuation",
	*,
	language: str = "pt-BR",
	locale: str = "pt",
	addonDir: str = "",
	dataDir: str | None = None,
	promptProfile: str = "auto",
	nonce: str | None = None,
	online: bool = False,
) -> PromptBundle | None:
	# Dictation only corrects (1.0.9): writing style moved to the
	# rewrite modes.  Levels: off, punctuation only, full.
	level = resolveCleanup(level)
	if level == "off" or not (transcript or "").strip():
		return None
	loc = normalizeLocale(locale)
	bundle = buildTaskRequest(
		"cleanup",
		transcript,
		language=language,
		locale=loc,
		addonDir=addonDir,
		dataDir=dataDir,
		promptProfile=promptProfile,
		nonce=nonce or makeNonce(),
	)
	rules = []
	if online:
		rules.append(_ONLINE_RULES.get(loc, _ONLINE_RULES["en"]))
	elif level == "full":
		rules.append(_FULL_RULES.get(loc, _FULL_RULES["en"]))
	if rules:
		label = {"pt": "Regra adicional:", "es": "Regla adicional:", "fr": "Règle supplémentaire :", "de": "Zusätzliche Regel:", "it": "Regola aggiuntiva:"}.get(loc, "Additional rule:")
		bundle.system = f"{bundle.system}\n\n{label}\n" + "\n".join(rules)
	return bundle


def buildVocabularyPrompt(terms) -> str:
	"""A short ``initial_prompt`` that biases Whisper towards user vocabulary."""
	cleaned: list[str] = []
	for term in terms or []:
		value = str(term or "").strip()
		if value and value not in cleaned:
			cleaned.append(value)
	joined = ", ".join(cleaned)
	return truncate(joined, MAX_VOCABULARY_CHARS, "")


#: Correctly punctuated and capitalised examples used as Whisper's
#: ``initial_prompt``.  Whisper tends to continue in the style of the
#: prompt; without one, Groq's large model returned long Portuguese
#: dictations with no punctuation and no initial capital (observed in
#: the user's log, 1.0.3).  Each example is three varied sentences
#: (commas, full stops, a question and an exclamation) because a
#: single short sentence was sometimes ignored on long dictations
#: (1.0.4).  The examples are deliberately ordinary
#: sentences, different in each language, so an echo is recognisable
#: and can be stripped (see ``stripTranscriptionPromptEcho``).
TRANSCRIPTION_STYLE_EXAMPLES = {
	"pt": (
		"Hoje o dia começou bem, com café, pão quente e uma boa conversa. "
		"Depois do almoço, terminei o trabalho, organizei as mensagens e descansei um pouco. "
		"Você já viu as novidades? Sim, vi agora há pouco e gostei muito! Meu e-mail é nome.sobrenome@exemplo.com e o site é exemplo.com.br."
	),
	"en": (
		"Today started well, with coffee, warm bread and a good conversation. "
		"After lunch, I finished the work, sorted the messages and rested for a while. "
		"Have you seen the news yet? Yes, I saw it just now and I liked it a lot! My email is name.surname@example.com and the site is example.com."
	),
	"es": (
		"Hoy el día empezó bien, con café, pan caliente y una buena conversación. "
		"Después del almuerzo, terminé el trabajo, organicé los mensajes y descansé un poco. "
		"¿Ya viste las novedades? ¡Sí, las vi hace un momento y me gustaron mucho! Mi correo es nombre.apellido@ejemplo.com y el sitio es ejemplo.com."
	),
	"fr": (
		"Aujourd'hui, la journée a bien commencé, avec un café, du pain chaud et une bonne conversation. "
		"Après le déjeuner, j'ai terminé le travail, rangé les messages et je me suis reposé un peu. "
		"As-tu déjà vu les nouveautés ? Oui, je viens de les voir et je les ai beaucoup aimées ! Mon e-mail est nom.prenom@exemple.fr et le site est exemple.fr."
	),
	"de": (
		"Heute hat der Tag gut begonnen, mit Kaffee, warmem Brot und einem guten Gespräch. "
		"Nach dem Mittagessen habe ich die Arbeit beendet, die Nachrichten geordnet und mich etwas ausgeruht. "
		"Hast du die Neuigkeiten schon gesehen? Ja, ich habe sie gerade gesehen und sie haben mir sehr gefallen! Meine E-Mail ist name.nachname@beispiel.de und die Seite ist beispiel.de."
	),
	"it": (
		"Oggi la giornata è iniziata bene, con un caffè, pane caldo e una buona conversazione. "
		"Dopo pranzo, ho finito il lavoro, sistemato i messaggi e mi sono riposato un po'. "
		"Hai già visto le novità? Sì, le ho viste poco fa e mi sono piaciute molto! La mia e-mail è nome.cognome@esempio.it e il sito è esempio.it."
	),
}

_VOCABULARY_LABELS = {
	"pt": "Nomes e termos",
	"en": "Names and terms",
	"es": "Nombres y términos",
	"fr": "Noms et termes",
	"de": "Namen und Begriffe",
	"it": "Nomi e termini",
}


def _transcriptionLocale(language: str = "", locale: str = "") -> str:
	"""Dictation language if chosen, else the interface locale."""
	value = (language or "").strip().lower()
	if value and value != "auto":
		return normalizeLocale(value)
	return normalizeLocale(locale)


def _vocabularySegment(vocabulary: str, loc: str) -> str:
	terms = (vocabulary or "").strip().strip(",;").strip()
	if not terms:
		return ""
	return f"{_VOCABULARY_LABELS[loc]}: {terms}."


def buildTranscriptionPrompt(
	language: str = "", vocabulary: str = "", locale: str = ""
) -> str:
	"""Whisper ``initial_prompt``: vocabulary, then a style example.

	The example goes last, closest to the audio, so its punctuation and
	capitalisation are what the model continues.  Applies to Groq and
	to the local Whisper, which share the same prompt mechanism.
	"""
	loc = _transcriptionLocale(language, locale)
	parts = []
	segment = _vocabularySegment(vocabulary, loc)
	if segment:
		parts.append(segment)
	parts.append(TRANSCRIPTION_STYLE_EXAMPLES[loc])
	return " ".join(parts)


def _echoTokens(text: str) -> list[str]:
	"""Normalised word tokens for echo comparison (no accents/case/punct)."""
	decomposed = unicodedata.normalize("NFKD", text or "")
	plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
	return re.findall(r"[a-z0-9]+", plain.lower())


def _stripEchoPrefix(text: str, echo: str) -> str | None:
	"""Removes ``echo`` from the start of ``text``, or None if absent.

	Comparison is token based, so punctuation/capitalisation differences
	in the echo do not matter; the remainder keeps its original form.
	"""
	echoTokens = _echoTokens(echo)
	if not echoTokens:
		return None
	# Walk the transcript token by token, remembering where each ends.
	position = 0
	for index, expected in enumerate(echoTokens):
		match = re.search(r"[^\W_]+", text[position:], re.UNICODE)
		if not match:
			return None
		token = _echoTokens(match.group(0))
		if token != [expected]:
			return None
		position += match.end()
	rest = text[position:].lstrip(" \t\r\n,;:.!?…—-'’")
	return rest.strip()


def stripTranscriptionPromptEcho(
	text: str, language: str = "", vocabulary: str = "", locale: str = ""
) -> str:
	"""Strips an echoed style example/vocabulary from a transcript.

	Whisper can echo its ``initial_prompt`` on silent or very short
	audio.  Only an echo at the very start is removed: the whole
	prompt, the vocabulary segment, the full example, or a single
	example sentence.  Returns "" when the transcript was only echo.
	"""
	out = (text or "").strip()
	if not out:
		return ""
	loc = _transcriptionLocale(language, locale)
	example = TRANSCRIPTION_STYLE_EXAMPLES[loc]
	segment = _vocabularySegment(vocabulary, loc)
	candidates = [
		buildTranscriptionPrompt(language, vocabulary, locale),
		segment,
		example,
	]
	# Individual example sentences, longest first.
	candidates.extend(
		sentence.strip()
		for sentence in re.split(r"(?<=[.!?])\s+", example)
		if sentence.strip()
	)
	changed = True
	while changed and out:
		changed = False
		for candidate in candidates:
			if not candidate:
				continue
			rest = _stripEchoPrefix(out, candidate)
			if rest is not None:
				out = rest
				changed = True
				break
	return out
