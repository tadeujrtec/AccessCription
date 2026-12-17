# -*- coding: UTF-8 -*-
"""Managed local runtime: llama.cpp for text/vision and whisper.cpp for speech.

The package is pure standard library plus the add-on's own modules, so the
catalog, the downloader and the process manager can be tested outside NVDA.
"""

from __future__ import annotations

__all__ = ["catalog"]
