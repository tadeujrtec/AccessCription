# -*- coding: UTF-8 -*-
"""Small provider interface used by the tasks and the router."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

__all__ = ["ChatProvider"]


@runtime_checkable
class ChatProvider(Protocol):
	name: str
	model: str

	def chat(self, messages, systemPrompt: str = "", onDelta=None) -> str:
		...  # pragma: no cover

	def listModels(self) -> list[str]:
		...  # pragma: no cover

	def cancel(self) -> None:
		...  # pragma: no cover
