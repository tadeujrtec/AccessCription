# -*- coding: UTF-8 -*-
"""Recording through MCI (WaveAudio) on the default input device.

MCI is used instead of ``waveIn`` because it is a handful of commands, works
with the Windows default device and writes a plain 16 kHz mono 16-bit WAV.
The class is importable everywhere; ``start`` raises ``E-AUDIO`` on systems
without ``winmm`` (such as the unit-test runner on Linux).
"""

from __future__ import annotations

import os
import tempfile
import threading
import time

from ..core.errors import E_AUDIO, ProviderError
from ..core.logging import getLogger
from . import wav

__all__ = ["Recorder", "MCI_AVAILABLE"]

logger = getLogger("audio.recorder")

SAMPLE_RATE = 16000
CHANNELS = 1
BITS = 16
MAX_SECONDS = 300

#: (samples per second, channels, bits).  16 kHz mono is what we want, but some
#: microphones only accept their own format, so the rest are fallbacks that are
#: converted after recording.
FORMATS = (
	(16000, 1, 16),
	(44100, 1, 16),
	(44100, 2, 16),
	(48000, 2, 16),
	(22050, 1, 16),
	(11025, 1, 16),
)


def _winmm():
	try:
		import ctypes
		from ctypes import wintypes

		winmm = ctypes.WinDLL("winmm", use_last_error=True)
		winmm.mciSendStringW.argtypes = [
			wintypes.LPCWSTR,
			wintypes.LPWSTR,
			wintypes.UINT,
			wintypes.HWND,
		]
		winmm.mciSendStringW.restype = wintypes.UINT
		winmm.mciGetErrorStringW.argtypes = [wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
		winmm.mciGetErrorStringW.restype = wintypes.BOOL
		return winmm
	except Exception:
		return None


MCI_AVAILABLE = _winmm() is not None


def _errorText(winmm, code: int) -> str:
	try:
		import ctypes

		buffer = ctypes.create_unicode_buffer(512)
		winmm.mciGetErrorStringW(code, buffer, len(buffer))
		text = buffer.value.strip()
		return text or f"MCI error {code}"
	except Exception:
		return f"MCI error {code}"


class Recorder:
	"""Starts and stops a WAV recording to a temporary file."""

	_counter = 0
	_counterLock = threading.Lock()

	def __init__(self, maxSeconds: int = MAX_SECONDS):
		self.maxSeconds = max(1, int(maxSeconds or MAX_SECONDS))
		self._alias = ""
		self._started = 0.0
		self._active = False
		self._lock = threading.RLock()
		self._winmm = None
		self._format = (SAMPLE_RATE, CHANNELS, BITS)
		#: Level statistics of the last stopped recording (before
		#: gain), for no-speech detection by the caller (1.6.0).
		self.lastStats: dict | None = None

	@classmethod
	def _nextAlias(cls) -> str:
		with cls._counterLock:
			cls._counter += 1
			return f"accesscription_rec_{cls._counter}"

	def _send(self, command: str) -> str:
		winmm = self._winmm
		if winmm is None:
			raise ProviderError(E_AUDIO, "winmm is not available")
		import ctypes

		buffer = ctypes.create_unicode_buffer(1024)
		code = winmm.mciSendStringW(command, buffer, len(buffer), None)
		if code != 0:
			raise ProviderError(E_AUDIO, f"{command}: {_errorText(winmm, code)}")
		return buffer.value.strip()

	@property
	def active(self) -> bool:
		with self._lock:
			return self._active

	@property
	def elapsed(self) -> float:
		with self._lock:
			return time.monotonic() - self._started if self._active else 0.0

	def start(self) -> None:
		with self._lock:
			if self._active:
				return
			winmm = _winmm()
			if winmm is None:
				raise ProviderError(E_AUDIO, "MCI (winmm) is not available on this system")
			self._winmm = winmm
			failures = []
			found = False
			for rate, channels, bits in FORMATS:
				align = channels * bits // 8
				base = f"bitspersample {bits} channels {channels} samplespersec {rate}"
				# First a fully consistent PCM description (alignment and byte rate
				# included, so the WAV header is right), then the short form for
				# drivers that dislike the long one.
				variants = (
					f"time format milliseconds format tag pcm {base} alignment {align} bytespersec {rate * align}",
					f"time format milliseconds {base}",
				)
				for variant in variants:
					self._alias = self._nextAlias()
					try:
						self._send(f"open new type waveaudio alias {self._alias}")
						self._send(f"set {self._alias} {variant}")
						self._send(f"record {self._alias}")
					except ProviderError as error:
						self._closeQuietly()
						failures.append(f"{rate} Hz/{channels} canal(is)/{bits} bits: {error.detail}")
						logger.warning("recording format rejected: %s", failures[-1])
						continue
					except Exception as error:
						self._closeQuietly()
						raise ProviderError(E_AUDIO, str(error))
					self._format = (rate, channels, bits)
					found = True
					break
				if found:
					break
			if not found:
				self._alias = ""
				raise ProviderError(E_AUDIO, "; ".join(failures[-2:]))
			self._started = time.monotonic()
			self._active = True
			logger.info("recording started alias=%s format=%s", self._alias, self._format)

	def _closeQuietly(self) -> None:
		try:
			if self._winmm is not None and self._alias:
				self._send(f"close {self._alias}")
		except Exception:
			pass
		self._active = False
		self._alias = ""

	def stop(self) -> bytes:
		"""Stops, saves and returns the WAV bytes. Raises ``E-AUDIO`` on failure."""
		with self._lock:
			if not self._active:
				raise ProviderError(E_AUDIO, "no recording is in progress")
			alias = self._alias
			elapsed = time.monotonic() - self._started
			handle, path = tempfile.mkstemp(prefix="accesscription-", suffix=".wav")
			os.close(handle)
			try:
				os.remove(path)
			except OSError:
				pass
			try:
				self._send(f"stop {alias}")
				self._send(f'save {alias} "{path.replace(chr(34), chr(39))}"')
			except ProviderError:
				self._closeQuietly()
				raise
			finally:
				try:
					self._send(f"close {alias}")
				except Exception:
					pass
				self._active = False
				self._alias = ""
			try:
				with open(path, "rb") as handle:
					data = handle.read()
			except OSError as error:
				raise ProviderError(E_AUDIO, f"could not read the recording: {error}")
			finally:
				try:
					os.remove(path)
				except OSError:
					pass
			if not wav.isWav(data) or len(data) < 44:
				raise ProviderError(E_AUDIO, "the recording is empty or not a WAV file")
			try:
				data, stats = wav.prepareForSpeech(data)
			except Exception as error:
				raise ProviderError(E_AUDIO, f"could not process the recording: {error}")
			self.lastStats = stats
			logger.info(
				"recording stopped seconds=%.1f captured_as=%s peak=%.0f%% gain=%.1fx bytes=%s",
				elapsed,
				self._format,
				stats["peakPercent"],
				stats["gain"],
				len(data),
			)
			if stats["peak"] < 600:
				logger.warning("the recording is almost silent (peak %.1f%%): check the microphone level", stats["peakPercent"])
			return data

	def cancel(self) -> None:
		with self._lock:
			self._closeQuietly()
