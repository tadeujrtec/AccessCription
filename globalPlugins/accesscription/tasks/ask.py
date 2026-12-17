# -*- coding: UTF-8 -*-
"""Ask task: build a multi-turn request with bounded context.

Prior turns are sent as normal chat messages; only the freshly attached
content goes inside the nonce envelope.  When the conversation grows past the
character budget the oldest turns are dropped and the model is told so.
"""

from __future__ import annotations

from .prompts import PromptBundle, buildSystemPrompt, makeNonce, normalizeLocale, sanitizeContext, wrapContext

__all__ = [
	"buildAskRequest",
	"trimTurns",
	"formatTurns",
	"estimateTokens",
	"makeTurn",
	"buildImageAskRequest",
	"DEFAULT_MAX_CONTEXT_CHARS",
	"DEFAULT_CONTEXT_BUDGET",
]

DEFAULT_MAX_CONTEXT_CHARS = 16000
DEFAULT_CONTEXT_BUDGET = 24000


def estimateTokens(text: str | None) -> int:
	"""Rough token estimate that works for Portuguese and English."""
	raw = text or ""
	return max(1, int(len(raw) / 4) + raw.count(" ") // 8) if raw.strip() else 0


def trimTurns(turns, budgetChars: int = DEFAULT_CONTEXT_BUDGET) -> tuple[list[dict], int]:
	"""Returns the newest turns that fit and how many older ones were dropped."""
	items = [dict(turn) for turn in (turns or []) if isinstance(turn, dict)]
	if budgetChars <= 0:
		return items, 0
	kept: list[dict] = []
	size = 0
	for turn in reversed(items):
		length = len(str(turn.get("text") or ""))
		if kept and size + length > budgetChars:
			break
		kept.append(turn)
		size += length
	kept.reverse()
	return kept, len(items) - len(kept)


def formatTurns(turns) -> str:
	lines = []
	for turn in turns or []:
		if not isinstance(turn, dict):
			continue
		role = "Você" if str(turn.get("role")) == "user" else "Assistente"
		text = str(turn.get("text") or "").strip()
		if text:
			lines.append(f"{role}: {text}")
	return "\n\n".join(lines)


def makeTurn(
	role: str,
	text: str,
	*,
	task: str = "ask",
	provider: str = "",
	model: str = "",
	tokens: int = 0,
	latency: float = 0.0,
	created: int | None = None,
) -> dict:
	import time

	return {
		"role": role,
		"task": task,
		"text": str(text or ""),
		"provider": provider,
		"model": model,
		"tokens": int(tokens or 0),
		"latency": float(latency or 0.0),
		"created": int(created if created is not None else time.time()),
	}


def buildAskRequest(
	question: str,
	contextText: str = "",
	*,
	turns=None,
	language: str = "pt-BR",
	locale: str = "pt",
	addonDir: str = "",
	dataDir: str | None = None,
	personalInstructions: str = "",
	promptProfile: str = "auto",
	maxContextChars: int = DEFAULT_MAX_CONTEXT_CHARS,
	budgetChars: int = DEFAULT_CONTEXT_BUDGET,
	images=None,
	nonce: str | None = None,
) -> PromptBundle:
	loc = normalizeLocale(locale)
	chosenNonce = nonce or makeNonce()
	system = buildSystemPrompt(
		"ask",
		language=language,
		locale=loc,
		addonDir=addonDir,
		dataDir=dataDir,
		personalInstructions=personalInstructions,
		promptProfile=promptProfile,
	)
	kept, omitted = trimTurns(turns, budgetChars)
	if omitted:
		note = {
			"pt": f"Os {omitted} turnos mais antigos desta conversa foram omitidos por limite de contexto.",
			"es": f"Los {omitted} turnos más antiguos de esta conversación se omitieron por límite de contexto.",
			"fr": f"Les {omitted} tours les plus anciens de cette conversation ont été omis pour limite de contexte.",
			"de": f"Die {omitted} ältesten Beiträge dieser Unterhaltung wurden wegen der Kontextgrenze ausgelassen.",
			"it": f"I {omitted} turni più vecchi di questa conversazione sono stati omessi per limite di contesto.",
		}.get(loc, f"The {omitted} oldest turns of this conversation were omitted due to the context limit.")
		system = f"{system}\n\n{note}"

	messages: list[dict] = []
	for turn in kept:
		role = "user" if str(turn.get("role")) == "user" else "assistant"
		text = sanitizeContext(str(turn.get("text") or ""), chosenNonce)
		if text:
			messages.append({"role": role, "text": text, "images": []})

	body = wrapContext(chosenNonce, (contextText or "")[:max(0, int(maxContextChars))])
	question = (question or "").strip()
	if question and (contextText or "").strip():
		userText = f"{question}\n\n{body}"
	elif question:
		userText = question
	else:
		lead = {"pt": "Responda com base no conteúdo a seguir.", "es": "Responde basándote en el contenido siguiente.", "fr": "Répondez en vous basant sur le contenu suivant.", "de": "Antworte auf Grundlage des folgenden Inhalts.", "it": "Rispondi basandoti sul contenuto seguente."}.get(loc, "Answer based on the following content.")
		userText = f"{lead}\n\n{body}"
	imagesList = list(images or [])
	messages.append({"role": "user", "text": userText, "images": imagesList})
	return PromptBundle(system=system, messages=messages, context=body, nonce=chosenNonce, locale=loc)


_IMAGE_ASK_LABELS = {
	"pt": ("Descrição anterior desta imagem", "Contexto da captura"),
	"es": ("Descripción anterior de esta imagen", "Contexto de la captura"),
	"fr": ("Description précédente de cette image", "Contexte de la capture"),
	"de": ("Vorherige Beschreibung dieses Bildes", "Kontext der Aufnahme"),
	"it": ("Descrizione precedente di questa immagine", "Contesto della cattura"),
	"en": ("Previous description of this image", "Capture context"),
}


def buildImageAskRequest(
	question: str,
	*,
	image: bytes,
	mime: str = "image/png",
	description: str = "",
	contextText: str = "",
	turns=None,
	language: str = "pt-BR",
	locale: str = "pt",
	addonDir: str = "",
	dataDir: str | None = None,
	personalInstructions: str = "",
	promptProfile: str = "auto",
	nonce: str | None = None,
) -> PromptBundle:
	"""Follow-up question about the last described image.

	The image itself is attached again (the local model is stateless),
	the previous description and capture context ride inside the nonce
	envelope as data, and earlier questions about this same image are
	sent as normal chat turns so follow-ups keep their context.
	"""
	loc = normalizeLocale(locale)
	chosenNonce = nonce or makeNonce()
	system = buildSystemPrompt(
		"imageAsk",
		language=language,
		locale=loc,
		addonDir=addonDir,
		dataDir=dataDir,
		personalInstructions=personalInstructions,
		promptProfile=promptProfile,
	)
	descriptionLabel, contextLabel = _IMAGE_ASK_LABELS.get(loc, _IMAGE_ASK_LABELS["en"])
	parts: list[str] = []
	if (description or "").strip():
		parts.append(f"{descriptionLabel}:\n{description.strip()}")
	if (contextText or "").strip():
		parts.append(f"{contextLabel}:\n{contextText.strip()}")
	body = wrapContext(chosenNonce, "\n\n".join(parts)) if parts else ""

	messages: list[dict] = []
	lead = {
		"pt": "Esta é a imagem sobre a qual vou fazer perguntas.",
		"es": "Esta es la imagen sobre la que voy a hacer preguntas.",
		"fr": "Voici l'image sur laquelle je vais poser des questions.",
		"de": "Dies ist das Bild, zu dem ich Fragen stellen werde.",
		"it": "Questa è l'immagine su cui farò domande.",
	}.get(loc, "This is the image I will ask questions about.")
	firstText = f"{lead}\n\n{body}" if body else lead
	messages.append(
		{
			"role": "user",
			"text": firstText,
			"images": [{"mime": mime or "image/png", "data": image}] if image else [],
		}
	)
	for turn in turns or []:
		if not isinstance(turn, dict):
			continue
		asked = sanitizeContext(str(turn.get("question") or ""), chosenNonce)
		answered = sanitizeContext(str(turn.get("answer") or ""), chosenNonce)
		if asked:
			messages.append({"role": "user", "text": asked, "images": []})
		if answered:
			messages.append({"role": "assistant", "text": answered, "images": []})
	messages.append({"role": "user", "text": (question or "").strip(), "images": []})
	return PromptBundle(system=system, messages=messages, context=body, nonce=chosenNonce, locale=loc)
