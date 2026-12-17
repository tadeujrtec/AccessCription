# -*- coding: UTF-8 -*-
"""AccessCription: AI descriptions, dictation, rewriting and questions for NVDA.

This package deliberately does not import NVDA or wx here.  The pure modules
(``core.text``, ``tasks.prompts``, ``providers.openai_compat`` and the tests)
can then be imported outside NVDA.  ``GlobalPlugin`` is resolved lazily when
NVDA loads the add-on.
"""

from __future__ import annotations

__all__ = ["GlobalPlugin"]


def __getattr__(name: str):
	if name != "GlobalPlugin":
		raise AttributeError(name)
	from .plugin import GlobalPlugin

	globals()["GlobalPlugin"] = GlobalPlugin
	return GlobalPlugin
