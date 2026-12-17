# -*- coding: UTF-8 -*-
"""Temporarily lift NVDA's screen curtain while capturing the screen.

With the curtain on, a screen capture is all black, so describing the
screen, a window or the focus would describe nothing.  This is
internal and automatic (no setting, by the user's decision): when the
curtain is on, it is disabled only for the capture itself and
re-enabled immediately afterwards, restoring the exact previous state
(temporary until NVDA restarts, or permanent in the configuration),
even when the capture fails.  Clipboard/file description never goes
through here.

NVDA 2026.1 (the add-on minimum) moved the curtain out of the vision
framework into the ``screenCurtain`` package:
``screenCurtain.screenCurtain`` is the singleton, with ``enabled``,
``disable(persist=False)`` (leave the configuration untouched) and
``enable(persist=...)``; ``settings["enabled"]`` is the persisted
(permanent) flag, so enabled-but-not-persisted is the temporary mode.
The legacy vision-provider API is kept as a fallback for safety.

If the curtain state cannot be detected or lifted safely,
``ScreenCurtainError`` is raised so the caller can warn clearly
instead of describing a black screen.  A restore failure after a
successful capture raises with ``kind="restore"`` so the caller can
tell the user to re-enable the curtain manually.
"""

from __future__ import annotations

import contextlib
import time

from ..core.logging import getLogger

__all__ = ["ScreenCurtainError", "temporarilyDisabled"]

logger = getLogger("imaging.screencurtain")

#: Brief pause after lifting the curtain so the desktop has repainted
#: before the capture blit; without it the capture can still be black.
SETTLE_SECONDS = 0.15


class ScreenCurtainError(Exception):
	"""The curtain could not be handled safely.

	``kind`` is "detect" (state unknown), "disable" (could not lift
	it) or "restore" (captured, but re-enabling failed).
	"""

	def __init__(self, kind: str, detail: str = ""):
		super().__init__(detail or kind)
		self.kind = kind
		self.detail = detail


class _NewCurtain:
	"""Adapter over NVDA 2026.1+ ``screenCurtain.screenCurtain``."""

	def __init__(self, curtain):
		self._curtain = curtain

	@property
	def enabled(self) -> bool:
		return bool(self._curtain.enabled)

	@property
	def persisted(self) -> bool:
		try:
			return bool(self._curtain.settings["enabled"])
		except Exception:
			return False

	def disable(self) -> None:
		# persist=False: the configuration (permanent mode) is left
		# exactly as it was; only the live state changes.
		self._curtain.disable(persist=False)

	def enable(self, persisted: bool) -> None:
		self._curtain.enable(persist=bool(persisted))


class _LegacyCurtain:
	"""Adapter over the pre-2026.1 vision-provider screen curtain."""

	def __init__(self):
		from visionEnhancementProviders.screenCurtain import ScreenCurtainProvider
		import vision

		self._handler = vision.handler
		providerId = ScreenCurtainProvider.getSettings().getId()
		self._info = self._handler.getProviderInfo(providerId)
		if self._info is None:
			raise ScreenCurtainError("detect", "screen curtain provider not found")

	@property
	def enabled(self) -> bool:
		return bool(self._handler.getProviderInstance(self._info))

	@property
	def persisted(self) -> bool:
		try:
			import config

			return bool(config.conf["vision"]["screenCurtain"]["enabled"])
		except Exception:
			return False

	def disable(self) -> None:
		self._handler.terminateProvider(self._info, saveSettings=False)

	def enable(self, persisted: bool) -> None:
		# temporary=True leaves the configuration untouched, matching
		# a curtain that was only on until NVDA restarts.
		self._handler.initializeProvider(self._info, temporary=not persisted)


def _resolveCurtain():
	"""The live curtain adapter, or raises ScreenCurtainError("detect")."""
	try:
		import screenCurtain

		curtain = getattr(screenCurtain, "screenCurtain", None)
		if curtain is not None:
			return _NewCurtain(curtain)
		logger.warning("screen curtain: screenCurtain package present but not initialised")
	except ImportError:
		pass
	except Exception as error:
		raise ScreenCurtainError("detect", str(error)) from error
	try:
		return _LegacyCurtain()
	except ScreenCurtainError:
		raise
	except Exception as error:
		raise ScreenCurtainError("detect", str(error)) from error


@contextlib.contextmanager
def temporarilyDisabled(curtain=None, settleSeconds: float = SETTLE_SECONDS):
	"""Yields True when the curtain was on and was lifted for capture.

	Restores the exact previous state on exit, even on error.  Raises
	``ScreenCurtainError`` when the state cannot be detected, the
	curtain cannot be lifted, or it cannot be re-enabled afterwards.
	``curtain`` is injectable for tests outside NVDA.
	"""
	if curtain is None:
		curtain = _resolveCurtain()
	try:
		wasEnabled = bool(curtain.enabled)
	except Exception as error:
		logger.warning("screen curtain: could not detect state: %s", error)
		raise ScreenCurtainError("detect", str(error)) from error
	if not wasEnabled:
		logger.debug("screen curtain: off, capturing normally")
		yield False
		return
	persisted = bool(curtain.persisted)
	logger.info(
		"screen curtain: on (%s), lifting it for the capture",
		"permanent" if persisted else "temporary",
	)
	try:
		curtain.disable()
		if curtain.enabled:
			raise ScreenCurtainError("disable", "curtain still enabled after disable")
	except ScreenCurtainError:
		_restoreQuietly(curtain, persisted)
		raise
	except Exception as error:
		logger.warning("screen curtain: could not disable: %s", error)
		_restoreQuietly(curtain, persisted)
		raise ScreenCurtainError("disable", str(error)) from error
	if settleSeconds:
		time.sleep(settleSeconds)
	try:
		yield True
	finally:
		try:
			curtain.enable(persisted)
			if not curtain.enabled:
				raise ScreenCurtainError("restore", "curtain still disabled after enable")
			logger.info(
				"screen curtain: restored (%s)",
				"permanent" if persisted else "temporary",
			)
		except ScreenCurtainError:
			logger.error("screen curtain: could not restore after capture")
			raise
		except Exception as error:
			logger.error("screen curtain: could not restore after capture: %s", error)
			raise ScreenCurtainError("restore", str(error)) from error


def _restoreQuietly(curtain, persisted: bool) -> None:
	"""Best-effort re-enable after a failed disable attempt."""
	try:
		if not curtain.enabled:
			curtain.enable(persisted)
			logger.info("screen curtain: restored after failed disable")
	except Exception:
		logger.error("screen curtain: restore after failed disable also failed", exc_info=True)
