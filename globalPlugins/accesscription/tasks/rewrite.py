# -*- coding: UTF-8 -*-
"""Rewrite task: preset instructions and post-processing.

The LLM call itself lives in ``plugin.py``; this module only builds the prompt
and cleans the answer, so it can be tested outside NVDA.
"""

from __future__ import annotations

import re

from .prompts import PromptBundle, buildTaskRequest, normalizeLocale

__all__ = [
	"PRESET_ORDER",
	"PRESET_LABELS",
	"MODE_ORDER",
	"MODE_LABELS",
	"presetInstruction",
	"modeInstruction",
	"buildRewriteRequest",
	"postProcess",
	"resolvePreset",
	"resolveMode",
]

PRESET_ORDER = ("improve", "summarize", "formal", "informal", "bullets", "reply", "translate")

#: Rewrite modes chosen in the dialog before rewriting (1.0.9).
#: Style lives here now, not in dictation: dictation only corrects.
MODE_ORDER = (
	"correct", "formal", "casual", "summarized", "detailed",
	"technical", "relaxed", "custom",
)

#: Saved presets from before 1.0.9 map onto the closest mode.
_LEGACY_MODE = {
	"improve": "correct",
	"summarize": "summarized",
	"informal": "casual",
	"bullets": "detailed",
	"reply": "casual",
	"translate": "correct",
}

MODE_LABELS = {
	"pt": {"correct": "Corrigir", "formal": "Formal", "casual": "Casual",
		"summarized": "Resumida", "detailed": "Detalhada",
		"technical": "Técnica", "relaxed": "Descontraída",
		"custom": "Instrução livre"},
	"es": {"correct": "Corregir", "formal": "Formal", "casual": "Casual",
		"summarized": "Resumida", "detailed": "Detallada",
		"technical": "Técnica", "relaxed": "Desenfadada",
		"custom": "Instrucción libre"},
	"fr": {"correct": "Corriger", "formal": "Formel", "casual": "Décontracté",
		"summarized": "Résumé", "detailed": "Détaillé",
		"technical": "Technique", "relaxed": "Léger",
		"custom": "Instruction libre"},
	"de": {"correct": "Korrigieren", "formal": "Formell", "casual": "Locker",
		"summarized": "Zusammengefasst", "detailed": "Ausführlich",
		"technical": "Technisch", "relaxed": "Entspannt",
		"custom": "Freie Anweisung"},
	"it": {"correct": "Correggi", "formal": "Formale", "casual": "Casual",
		"summarized": "Riassunta", "detailed": "Dettagliata",
		"technical": "Tecnica", "relaxed": "Rilassata",
		"custom": "Istruzione libera"},
	"en": {"correct": "Correct", "formal": "Formal", "casual": "Casual",
		"summarized": "Summarised", "detailed": "Detailed",
		"technical": "Technical", "relaxed": "Relaxed",
		"custom": "Free instruction"},
}

_MODE_INSTRUCTIONS = {
	"pt": {
		"correct": "Corrija ortografia, gramática, pontuação e concordância, mantendo o tom, o idioma, o sentido e um tamanho aproximado. Não resuma nem acrescente conteúdo.",
		"formal": "Reescreva em tom formal e educado, com frases completas e vocabulário cuidado, mantendo o sentido e o idioma.",
		"casual": "Reescreva em tom casual e natural, como uma mensagem para um amigo, sem gírias forçadas, mantendo o sentido e o idioma.",
		"summarized": "Resuma para cerca de 30% do tamanho original, preservando os pontos principais, os nomes e os números.",
		"detailed": "Reescreva de forma mais detalhada e completa, explicando melhor cada ponto, sem inventar fatos novos.",
		"technical": "Reescreva em tom técnico e preciso, com termos exatos e frases diretas, mantendo o sentido e o idioma.",
		"relaxed": "Reescreva em tom descontraído e leve, mantendo o bom humor, o sentido e o idioma.",
	},
	"es": {
		"correct": "Corrige ortografía, gramática, puntuación y concordancia, manteniendo el tono, el idioma, el sentido y una longitud aproximada. No resumas ni añadas contenido.",
		"formal": "Reescribe en tono formal y educado, con frases completas y vocabulario cuidado, manteniendo el sentido y el idioma.",
		"casual": "Reescribe en tono casual y natural, como un mensaje a un amigo, sin jerga forzada, manteniendo el sentido y el idioma.",
		"summarized": "Resume a cerca del 30 % de la longitud original, conservando los puntos principales, los nombres y los números.",
		"detailed": "Reescribe de forma más detallada y completa, explicando mejor cada punto, sin inventar hechos nuevos.",
		"technical": "Reescribe en tono técnico y preciso, con términos exactos y frases directas, manteniendo el sentido y el idioma.",
		"relaxed": "Reescribe en tono desenfadado y ligero, manteniendo el buen humor, el sentido y el idioma.",
	},
	"fr": {
		"correct": "Corrigez l'orthographe, la grammaire, la ponctuation et les accords, en gardant le ton, la langue, le sens et une longueur approximative. Ne résumez pas et n'ajoutez aucun contenu.",
		"formal": "Réécrivez sur un ton formel et poli, avec des phrases complètes et un vocabulaire soigné, en gardant le sens et la langue.",
		"casual": "Réécrivez sur un ton décontracté et naturel, comme un message à un ami, sans argot forcé, en gardant le sens et la langue.",
		"summarized": "Résumez à environ 30 % de la longueur d'origine, en conservant les points principaux, les noms et les nombres.",
		"detailed": "Réécrivez de façon plus détaillée et complète, en expliquant mieux chaque point, sans inventer de faits nouveaux.",
		"technical": "Réécrivez sur un ton technique et précis, avec des termes exacts et des phrases directes, en gardant le sens et la langue.",
		"relaxed": "Réécrivez sur un ton léger et détendu, en gardant la bonne humeur, le sens et la langue.",
	},
	"de": {
		"correct": "Korrigiere Rechtschreibung, Grammatik, Zeichensetzung und Übereinstimmung und behalte Ton, Sprache, Bedeutung und ungefähre Länge bei. Fasse nicht zusammen und füge nichts hinzu.",
		"formal": "Schreibe in formellem, höflichem Ton um, mit vollständigen Sätzen und sorgfältiger Wortwahl, und behalte Bedeutung und Sprache bei.",
		"casual": "Schreibe in lockerem, natürlichem Ton um, wie eine Nachricht an einen Freund, ohne gezwungenen Slang, und behalte Bedeutung und Sprache bei.",
		"summarized": "Fasse auf etwa 30 % der ursprünglichen Länge zusammen und behalte die Hauptpunkte, Namen und Zahlen.",
		"detailed": "Schreibe ausführlicher und vollständiger um und erkläre jeden Punkt besser, ohne neue Fakten zu erfinden.",
		"technical": "Schreibe in technischem, präzisem Ton um, mit exakten Begriffen und direkten Sätzen, und behalte Bedeutung und Sprache bei.",
		"relaxed": "Schreibe in entspanntem, leichtem Ton um und behalte die gute Laune, die Bedeutung und die Sprache bei.",
	},
	"it": {
		"correct": "Correggi ortografia, grammatica, punteggiatura e concordanza, mantenendo tono, lingua, senso e lunghezza approssimativa. Non riassumere e non aggiungere contenuti.",
		"formal": "Riscrivi in tono formale ed educato, con frasi complete e vocabolario curato, mantenendo senso e lingua.",
		"casual": "Riscrivi in tono casual e naturale, come un messaggio a un amico, senza gergo forzato, mantenendo senso e lingua.",
		"summarized": "Riassumi a circa il 30% della lunghezza originale, conservando i punti principali, i nomi e i numeri.",
		"detailed": "Riscrivi in modo più dettagliato e completo, spiegando meglio ogni punto, senza inventare fatti nuovi.",
		"technical": "Riscrivi in tono tecnico e preciso, con termini esatti e frasi dirette, mantenendo senso e lingua.",
		"relaxed": "Riscrivi in tono rilassato e leggero, mantenendo il buon umore, il senso e la lingua.",
	},
	"en": {
		"correct": "Fix spelling, grammar, punctuation and agreement, keeping the tone, language, meaning and approximate length. Do not summarise or add content.",
		"formal": "Rewrite in a formal, polite tone, with complete sentences and careful vocabulary, keeping the meaning and language.",
		"casual": "Rewrite in a casual, natural tone, like a message to a friend, without forced slang, keeping the meaning and language.",
		"summarized": "Summarise to about 30% of the original length, keeping the main points, names and numbers.",
		"detailed": "Rewrite in more detail and more completely, explaining each point better, without inventing new facts.",
		"technical": "Rewrite in a technical, precise tone, with exact terms and direct sentences, keeping the meaning and language.",
		"relaxed": "Rewrite in a relaxed, light tone, keeping the good humour, meaning and language.",
	},
}


PRESET_LABELS = {
	"pt": {
		"improve": "Melhorar",
		"summarize": "Resumir",
		"formal": "Formal",
		"informal": "Informal",
		"bullets": "Tópicos",
		"reply": "Responder",
		"translate": "Traduzir",
	},
	"es": {
		"improve": "Mejorar",
		"summarize": "Resumir",
		"formal": "Formal",
		"informal": "Informal",
		"bullets": "Viñetas",
		"reply": "Responder",
		"translate": "Traducir",
	},
	"fr": {
		"improve": "Améliorer",
		"summarize": "Résumer",
		"formal": "Formel",
		"informal": "Informel",
		"bullets": "Puces",
		"reply": "Répondre",
		"translate": "Traduire",
	},
	"de": {
		"improve": "Verbessern",
		"summarize": "Zusammenfassen",
		"formal": "Formell",
		"informal": "Informell",
		"bullets": "Aufzählung",
		"reply": "Antworten",
		"translate": "Übersetzen",
	},
	"it": {
		"improve": "Migliora",
		"summarize": "Riassumi",
		"formal": "Formale",
		"informal": "Informale",
		"bullets": "Elenco puntato",
		"reply": "Rispondi",
		"translate": "Traduci",
	},
	"en": {
		"improve": "Improve",
		"summarize": "Summarise",
		"formal": "Formal",
		"informal": "Informal",
		"bullets": "Bullets",
		"reply": "Reply",
		"translate": "Translate",
	},
}

_INSTRUCTIONS = {
	"pt": {
		"improve": "Melhore a clareza e a fluidez, mantendo o tom, o idioma e um tamanho aproximado.",
		"summarize": "Resuma para cerca de 30% do tamanho original, preservando os pontos principais e os nomes.",
		"formal": "Deixe o texto formal e profissional, sem soar rígido.",
		"informal": "Deixe o texto informal e natural, como uma conversa.",
		"bullets": "Converta o conteúdo em uma lista de tópicos curtos, um por linha, começando com hífen.",
		"reply": "Escreva uma resposta adequada ao texto, como se o usuário fosse enviá-la.",
		"translate": "Traduza o texto para {targetLanguage}, preservando nomes, números e formatação.",
	},
	"es": {
		"improve": "Mejora la claridad y la fluidez, manteniendo el tono, el idioma y una longitud aproximada.",
		"summarize": "Resume a cerca del 30 % de la longitud original, conservando los puntos principales y los nombres.",
		"formal": "Haz el texto formal y profesional, sin sonar rígido.",
		"informal": "Haz el texto informal y natural, como una conversación.",
		"bullets": "Convierte el contenido en una lista breve de viñetas, una por línea, empezando con guion.",
		"reply": "Escribe una respuesta adecuada al texto, como si el usuario fuera a enviarla.",
		"translate": "Traduce el texto a {targetLanguage}, conservando nombres, números y formato.",
	},
	"fr": {
		"improve": "Améliorez la clarté et la fluidité, en gardant le ton, la langue et une longueur approximative.",
		"summarize": "Résumez à environ 30 % de la longueur d'origine, en conservant les points principaux et les noms.",
		"formal": "Rendez le texte formel et professionnel, sans paraître rigide.",
		"informal": "Rendez le texte informel et naturel, comme une conversation.",
		"bullets": "Convertissez le contenu en une courte liste à puces, une par ligne, commençant par un tiret.",
		"reply": "Écrivez une réponse adaptée au texte, comme si l'utilisateur allait l'envoyer.",
		"translate": "Traduisez le texte en {targetLanguage}, en conservant noms, nombres et mise en forme.",
	},
	"de": {
		"improve": "Verbessere Klarheit und Fluss, behalte Ton, Sprache und ungefähre Länge bei.",
		"summarize": "Fasse auf etwa 30 % der ursprünglichen Länge zusammen und behalte die Hauptpunkte und Namen.",
		"formal": "Mache den Text formell und professionell, ohne steif zu klingen.",
		"informal": "Mache den Text informell und natürlich, wie ein Gespräch.",
		"bullets": "Verwandle den Inhalt in eine kurze Aufzählung, ein Punkt pro Zeile, beginnend mit Bindestrich.",
		"reply": "Schreibe eine passende Antwort auf den Text, als würde der Nutzer sie senden.",
		"translate": "Übersetze den Text nach {targetLanguage} und behalte Namen, Zahlen und Formatierung.",
	},
	"it": {
		"improve": "Migliora chiarezza e fluidità, mantenendo tono, lingua e lunghezza approssimativa.",
		"summarize": "Riassumi a circa il 30% della lunghezza originale, conservando i punti principali e i nomi.",
		"formal": "Rendi il testo formale e professionale, senza sembrare rigido.",
		"informal": "Rendi il testo informale e naturale, come una conversazione.",
		"bullets": "Converti il contenuto in un breve elenco puntato, uno per riga, iniziando con un trattino.",
		"reply": "Scrivi una risposta adeguata al testo, come se l'utente dovesse inviarla.",
		"translate": "Traduci il testo in {targetLanguage}, conservando nomi, numeri e formattazione.",
	},
	"en": {
		"improve": "Improve clarity and flow while keeping the tone, language and approximate length.",
		"summarize": "Summarise to about 30% of the original length, keeping the main points and names.",
		"formal": "Make the text formal and professional without sounding stiff.",
		"informal": "Make the text informal and natural, like a conversation.",
		"bullets": "Turn the content into a short bullet list, one item per line, starting with a hyphen.",
		"reply": "Write a suitable reply to the text, as if the user were going to send it.",
		"translate": "Translate the text to {targetLanguage}, preserving names, numbers and formatting.",
	},
}

_PREAMBLE = re.compile(
	r"^\s*(aqui est[áa]|segue|here is|here's|voici|hier ist|ecco|aquí está)\b[^\n]{0,80}:\s*",
	re.IGNORECASE,
)
# Chatty first paragraph from a weak model, e.g. "Olá! Vou corrigir o
# seu texto ... Aqui está a versão corrigida:" (seen 1.0.8, allam-2-7b).
_CHAT_PREAMBLE = re.compile(
	r"^\s*(?:ol[áa]|oi|hello|hi|hola|bonjour|hallo|ciao)?[!,. ]*"
	r"(?:vou corrigir|vou reescrever|corrigi|reescrevi|i (?:will|'ll) (?:correct|rewrite)|"
	r"here is the (?:corrected|rewritten)|aqui est[áa] a vers[ãa]o|"
	r"voy a corregir|je vais corriger|ich korrigiere|correggo|"
	r"vers[ãa]o corrigida|texto corrigido|corrected (?:text|version)|"
	r"versi[óo]n corregida|version corrig[ée]e|korrigierte (?:fassung|version)|"
	r"versione corretta)"
	r"[^\n]{0,300}:\s*(?:\n+|$)",
	re.IGNORECASE,
)
# Context wrapper tags echoed back by a weak model.
_CONTEXT_TAGS = re.compile(
	r"</?\s*(?:contexto|context|contexte|kontext|contesto)-[0-9a-f]+\s*>",
	re.IGNORECASE,
)
_FENCE = re.compile(r"^\s*```[A-Za-z0-9_-]*\s*\n(.*?)\n```\s*$", re.DOTALL)
_WRAPPED = re.compile(r'^\s*(["\u201c\u2018\'])(.*)\1\s*$', re.DOTALL)


def resolvePreset(preset: str | None) -> str:
	value = (preset or "").strip().lower()
	return value if value in PRESET_ORDER else "improve"


def resolveMode(mode: str | None) -> str:
	"""Normalises a rewrite mode, mapping pre-1.0.9 presets."""
	value = (mode or "").strip().lower()
	if value in MODE_ORDER:
		return value
	return _LEGACY_MODE.get(value, "correct")


def presetInstruction(preset: str, locale: str = "pt", targetLanguage: str = "") -> str:
	loc = normalizeLocale(locale)
	preset = resolvePreset(preset)
	table = _INSTRUCTIONS.get(loc, _INSTRUCTIONS["en"])
	instruction = table.get(preset, table["improve"])
	return instruction.replace("{targetLanguage}", targetLanguage or ({"pt": "português", "es": "español", "fr": "français", "de": "Deutsch", "it": "italiano"}.get(loc, "English")))


def modeInstruction(mode: str, locale: str = "pt", instruction: str = "") -> str:
	"""Instruction for a rewrite mode; custom uses the user's words."""
	loc = normalizeLocale(locale)
	mode = resolveMode(mode)
	if mode == "custom":
		return (instruction or "").strip() or _MODE_INSTRUCTIONS.get(loc, _MODE_INSTRUCTIONS["en"])["correct"]
	table = _MODE_INSTRUCTIONS.get(loc, _MODE_INSTRUCTIONS["en"])
	return table.get(mode, table["correct"])


def buildRewriteRequest(
	text: str,
	*,
	preset: str = "improve",
	mode: str | None = None,
	instruction: str = "",
	language: str = "pt-BR",
	locale: str = "pt",
	addonDir: str = "",
	dataDir: str | None = None,
	personalInstructions: str = "",
	promptProfile: str = "auto",
	targetLanguage: str = "",
	nonce: str | None = None,
) -> PromptBundle:
	loc = normalizeLocale(locale)
	resolvedMode = resolveMode(mode) if mode is not None else resolveMode(preset)
	bundle = buildTaskRequest(
		"rewrite",
		text,
		language=language,
		locale=loc,
		addonDir=addonDir,
		dataDir=dataDir,
		personalInstructions=personalInstructions,
		promptProfile=promptProfile,
		extraVariables={
			"preset": resolvedMode,
			"mode": resolvedMode,
			"targetLanguage": targetLanguage or ({"pt": "português", "es": "español", "fr": "français", "de": "Deutsch", "it": "italiano"}.get(loc, "English")),
		},
		nonce=nonce,
	)
	if mode is not None:
		rule = modeInstruction(resolvedMode, loc, instruction)
	else:
		rule = presetInstruction(preset, loc, targetLanguage)
	onlyText = {
		"pt": "Responda apenas com o texto reescrito, sem introdução, sem preâmbulo, sem aspas, sem explicações e sem marcações.",
		"es": "Responde solo con el texto reescrito, sin introducción, sin preámbulo, sin comillas, sin explicaciones y sin marcas.",
		"fr": "Répondez uniquement avec le texte réécrit, sans introduction, sans préambule, sans guillemets, sans explications et sans balises.",
		"de": "Antworte nur mit dem umgeschriebenen Text, ohne Einleitung, ohne Vorspann, ohne Anführungszeichen, ohne Erklärungen und ohne Markierungen.",
		"it": "Rispondi solo con il testo riscritto, senza introduzione, senza preambolo, senza virgolette, senza spiegazioni e senza marcature.",
	}.get(loc, "Answer only with the rewritten text, without an introduction, preamble, quotes, explanations or tags.")
	label = {"pt": "Instrução de reescrita:", "es": "Instrucción de reescritura:", "fr": "Instruction de réécriture :", "de": "Anweisung zum Umschreiben:", "it": "Istruzione di riscrittura:"}.get(loc, "Rewrite instruction:")
	bundle.system = f"{bundle.system}\n\n{label}\n{rule}\n{onlyText}"
	return bundle


def postProcess(text: str) -> str:
	"""Removes quotes, fences, chatty preambles and echoed context tags."""
	out = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
	if not out:
		return ""
	fence = _FENCE.match(out)
	if fence:
		out = fence.group(1).strip()
	out = _CONTEXT_TAGS.sub("", out).strip()
	out = _CHAT_PREAMBLE.sub("", out, count=1).strip()
	out = _CONTEXT_TAGS.sub("", out).strip()
	out = _PREAMBLE.sub("", out, count=1).strip()
	out = _CONTEXT_TAGS.sub("", out).strip()
	wrapped = _WRAPPED.match(out)
	if wrapped and "\n" not in wrapped.group(2):
		out = wrapped.group(2).strip()
	return out.strip()
