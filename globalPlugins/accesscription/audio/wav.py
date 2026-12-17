# -*- coding: UTF-8 -*-
"""Small WAV inspection helpers (standard library only)."""

from __future__ import annotations

import io
import sys
import wave
from array import array

__all__ = [
	"isWav",
	"pcmInfo",
	"durationSeconds",
	"toMono16k",
	"prepareForSpeech",
	"splitWav",
	"CHUNK_SECONDS",
	"noSpeechReason",
]


def isWav(data: bytes | bytearray | memoryview | None) -> bool:
	raw = bytes(data or b"")
	return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"


def pcmInfo(data: bytes | bytearray | memoryview | None) -> dict | None:
	if not isWav(data):
		return None
	try:
		with wave.open(io.BytesIO(bytes(data)), "rb") as handle:
			frames = handle.getnframes()
			rate = handle.getframerate() or 0
			return {
				"channels": handle.getnchannels(),
				"rate": rate,
				"bits": handle.getsampwidth() * 8,
				"frames": frames,
				"duration": (frames / rate) if rate else 0.0,
			}
	except (wave.Error, EOFError, OSError, ValueError):
		return None


def durationSeconds(data: bytes | bytearray | memoryview | None) -> float:
	info = pcmInfo(data)
	return float(info["duration"]) if info else 0.0


TARGET_RATE = 16000


def toMono16k(data: bytes | bytearray | memoryview) -> bytes:
	"""Returns the WAV as 16 kHz, mono, 16-bit PCM.

	Some microphones refuse 16 kHz, so the recorder may capture in another
	format.  ``audioop`` is gone in Python 3.13, hence the plain-Python code:
	channels are averaged and the rate is changed by averaging (down) or linear
	interpolation (up), which is good enough for speech recognition.
	"""
	raw = bytes(data)
	with wave.open(io.BytesIO(raw), "rb") as handle:
		channels = handle.getnchannels()
		width = handle.getsampwidth()
		rate = handle.getframerate()
		frames = handle.readframes(handle.getnframes())
	if width not in (1, 2) or channels < 1 or rate < 1:
		raise ValueError(f"unsupported WAV format: {channels} ch, {width * 8} bit, {rate} Hz")
	if channels == 1 and width == 2 and rate == TARGET_RATE:
		return raw
	if width == 1:
		samples = array("h", [(value - 128) << 8 for value in frames])
	else:
		samples = array("h")
		samples.frombytes(frames[: len(frames) - len(frames) % 2])
		if sys.byteorder == "big":
			samples.byteswap()
	if channels > 1:
		count = len(samples) // channels
		samples = array(
			"h",
			[sum(samples[i * channels : (i + 1) * channels]) // channels for i in range(count)],
		)
	if rate != TARGET_RATE and len(samples):
		samples = _resample(samples, rate, TARGET_RATE)
	if sys.byteorder == "big":
		samples.byteswap()
	buffer = io.BytesIO()
	with wave.open(buffer, "wb") as out:
		out.setnchannels(1)
		out.setsampwidth(2)
		out.setframerate(TARGET_RATE)
		out.writeframes(samples.tobytes())
	return buffer.getvalue()


def _resample(samples: array, source: int, target: int) -> array:
	count = len(samples)
	ratio = source / target
	output = max(1, int(count / ratio))
	result = array("h")
	if source > target:
		for i in range(output):
			start = int(i * ratio)
			end = min(count, max(start + 1, int((i + 1) * ratio)))
			chunk = samples[start:end]
			result.append(sum(chunk) // len(chunk))
		return result
	last = count - 1
	for i in range(output):
		position = i * ratio
		index = int(position)
		if index >= last:
			result.append(samples[last])
			continue
		fraction = position - index
		result.append(int(samples[index] + (samples[index + 1] - samples[index]) * fraction))
	return result


def _decode(data) -> tuple[array, int]:
	"""Reads a PCM WAV and returns (mono 16-bit samples, sample rate).

	Only the format fields that matter are trusted: MCI can write headers whose
	block-align or byte-rate disagree with the real data.
	"""
	with wave.open(io.BytesIO(bytes(data)), "rb") as handle:
		channels = handle.getnchannels()
		width = handle.getsampwidth()
		rate = handle.getframerate()
		frames = handle.readframes(handle.getnframes())
	if width not in (1, 2) or channels < 1 or rate < 1:
		raise ValueError(f"unsupported WAV format: {channels} ch, {width * 8} bit, {rate} Hz")
	if width == 1:
		samples = array("h", [(value - 128) << 8 for value in frames])
	else:
		samples = array("h")
		samples.frombytes(frames[: len(frames) - len(frames) % 2])
		if sys.byteorder == "big":
			samples.byteswap()
	if channels > 1:
		count = len(samples) // channels
		samples = array(
			"h",
			[sum(samples[i * channels : (i + 1) * channels]) // channels for i in range(count)],
		)
	return samples, rate


def _encode(samples: array) -> bytes:
	if sys.byteorder == "big":
		samples = array("h", samples)
		samples.byteswap()
	buffer = io.BytesIO()
	with wave.open(buffer, "wb") as out:
		out.setnchannels(1)
		out.setsampwidth(2)
		out.setframerate(TARGET_RATE)
		out.writeframes(samples.tobytes())
	return buffer.getvalue()


def prepareForSpeech(data) -> tuple[bytes, dict]:
	"""Turns a recording into clean 16 kHz mono 16-bit PCM for speech recognition.

	The header is always rewritten, the rate is converted when needed and a
	quiet recording is amplified (never more than 8x, never into clipping).
	Returns the WAV bytes and a few numbers for the log.
	"""
	samples, rate = _decode(data)
	captured = len(samples) / rate if rate else 0.0
	if rate != TARGET_RATE and len(samples):
		samples = _resample(samples, rate, TARGET_RATE)
	peak = max((abs(value) for value in samples), default=0)
	# Level statistics before any gain, so silence detection (1.6.0)
	# sees the recording as captured, not amplified room noise.
	rms = (sum(value * value for value in samples) / len(samples)) ** 0.5 if samples else 0.0
	gain = 1.0
	if 0 < peak < 12000:
		gain = min(8.0, 26000 / peak)
		samples = array("h", [max(-32768, min(32767, int(value * gain))) for value in samples])
	stats = {
		"seconds": captured,
		"capturedRate": rate,
		"peak": peak,
		"peakPercent": 100.0 * peak / 32768,
		"rms": rms,
		"gain": gain,
	}
	return _encode(samples), stats


#: Conservative no-speech thresholds (1.6.0).  Real quiet speech on
#: the user's microphone peaks at thousands (31%+ in his logs, and
#: the recorder only warns below a peak of 600), so these only catch
#: true silence / an accidental tap, never soft speech: anything
#: borderline still goes to transcription, and an empty/echoed
#: transcript is reported as no audio by the caller.
MIN_SPEECH_SECONDS = 0.3
SILENCE_PEAK = 300
SILENCE_RMS = 40
SILENCE_RMS_PEAK = 800


def noSpeechReason(stats: dict | None) -> str | None:
	"""Why a recording holds no speech: "too-short", "silence" or None.

	``stats`` is the dict from ``prepareForSpeech`` (levels before
	gain).  Unknown stats return None: transcribe rather than guess.
	"""
	if not stats:
		return None
	try:
		seconds = float(stats.get("seconds") or 0)
		peak = float(stats.get("peak") or 0)
		rms = float(stats.get("rms") or 0)
	except (TypeError, ValueError):
		return None
	if seconds < MIN_SPEECH_SECONDS:
		return "too-short"
	if peak < SILENCE_PEAK:
		return "silence"
	if rms < SILENCE_RMS and peak < SILENCE_RMS_PEAK:
		return "silence"
	return None


#: Long dictations are transcribed in pieces of about this many
#: seconds.  A single 40-second Groq request came back truncated
#: mid-sentence in real use (1.0.7 log: 40.8 s of audio, transcript
#: stopping at "...E aí"); Whisper's own window is 30 s, so pieces
#: under that, cut at the quietest nearby moment, transcribe whole.
CHUNK_SECONDS = 28.0
CHUNK_SEARCH_SECONDS = 4.0


def splitWav(
	data,
	maxSeconds: float = CHUNK_SECONDS,
	searchSeconds: float = CHUNK_SEARCH_SECONDS,
) -> list[bytes]:
	"""Splits a WAV into pieces of at most ~``maxSeconds`` each.

	Cuts land on the quietest 120 ms window near each boundary, so a
	word is not sliced in half when there is a pause to cut in.
	Short or unreadable audio returns as a single piece, unchanged.
	"""
	raw = bytes(data or b"")
	if not raw or not isWav(raw):
		return [raw] if raw else []
	try:
		samples, rate = _decode(raw)
	except Exception:
		return [raw]
	if rate != TARGET_RATE and len(samples):
		samples = _resample(samples, rate, TARGET_RATE)
		rate = TARGET_RATE
	totalSeconds = len(samples) / rate if rate else 0.0
	if totalSeconds <= maxSeconds + searchSeconds:
		return [raw] if rate == TARGET_RATE and _isMono16k(raw) else [_encode(samples)]
	pieces: list[bytes] = []
	start = 0
	window = max(1, int(rate * 0.12))
	while len(samples) - start > int((maxSeconds + searchSeconds) * rate):
		nominal = start + int(maxSeconds * rate)
		low = max(start + int(rate), nominal - int(searchSeconds * rate))
		high = min(len(samples) - window, nominal + int(searchSeconds * rate))
		cut = nominal
		quietest = None
		position = low
		while position <= high:
			chunk = samples[position : position + window]
			energy = sum(value * value for value in chunk)
			if quietest is None or energy < quietest:
				quietest = energy
				cut = position + window // 2
			position += window
		pieces.append(_encode(samples[start:cut]))
		start = cut
	pieces.append(_encode(samples[start:]))
	return [piece for piece in pieces if piece]


def _isMono16k(data: bytes) -> bool:
	info = pcmInfo(data)
	return bool(
		info
		and info["channels"] == 1
		and info["rate"] == TARGET_RATE
		and info["bits"] == 16
	)
