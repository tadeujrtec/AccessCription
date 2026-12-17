# -*- coding: UTF-8 -*-
"""Pure decision logic for how a text result reaches the user."""

from __future__ import annotations

__all__ = ["resultDelivery", "speechPlan"]


def resultDelivery(speak: bool, show: bool, copy: bool) -> dict:
    """Returns {speak, show, copy}; never lets a result vanish.

    If the user turned speaking and the result window off and did not ask
    to copy, copying is forced on so the text is not lost.
    """
    speak, show, copy = bool(speak), bool(show), bool(copy)
    if not speak and not show and not copy:
        copy = True
    return {"speak": speak, "show": show, "copy": copy}

def speechPlan(speak: bool, stream: bool) -> str:
    """How a finished result is spoken: "stream", "full" or "none".

    Streaming speaks sentence by sentence while the model generates.
    With speaking on but streaming off, the complete result must be
    spoken once at the end; otherwise the user hears nothing at all
    (the 0.4.8 describe bug with a saved streamSpeech=False).
    """
    if not speak:
        return "none"
    return "stream" if stream else "full"
