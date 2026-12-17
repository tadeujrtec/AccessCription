# -*- coding: UTF-8 -*-
"""Translation helper that also works outside NVDA (unit tests).

NVDA's ``addonHandler.initTranslation()`` installs a gettext function as the
builtin ``_``.  The modules of this add-on can therefore use this wrapper: when
NVDA has installed the translation, it is used; otherwise the original string
is returned unchanged.
"""

from __future__ import annotations

import builtins

__all__ = ["_", "ngettext"]


def _(message: str) -> str:
	translator = getattr(builtins, "_", None)
	if translator is None:
		return message
	try:
		return translator(message)
	except Exception:
		return message


def ngettext(singular: str, plural: str, n: int) -> str:
	translator = getattr(builtins, "ngettext", None)
	if translator is None:
		return singular if n == 1 else plural
	try:
		return translator(singular, plural, n)
	except Exception:
		return singular if n == 1 else plural
