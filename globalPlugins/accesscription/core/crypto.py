# -*- coding: UTF-8 -*-
"""Windows Data Protection API (DPAPI) codec used to encrypt the history.

The data is bound to the Windows user account.  The entropy value below must
not change: it is what lets existing history files keep opening.
"""

from __future__ import annotations

import sys

__all__ = ["PlainCodec", "defaultCodec"]

_ENTROPY = b"AccessCription-secrets-v1"
_DESCRIPTION = "AccessCription"


class _DPAPI:
	"""Minimal ctypes wrapper around CryptProtectData / CryptUnprotectData."""

	def __init__(self):
		import ctypes
		from ctypes import wintypes

		class DATA_BLOB(ctypes.Structure):
			_fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

		self._ctypes = ctypes
		self._BLOB = DATA_BLOB
		crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
		kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
		P = ctypes.POINTER(DATA_BLOB)
		self._protect = crypt32.CryptProtectData
		self._protect.argtypes = [P, wintypes.LPCWSTR, P, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, P]
		self._protect.restype = wintypes.BOOL
		self._unprotect = crypt32.CryptUnprotectData
		self._unprotect.argtypes = [P, ctypes.c_void_p, P, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, P]
		self._unprotect.restype = wintypes.BOOL
		self._localFree = kernel32.LocalFree
		self._localFree.argtypes = [ctypes.c_void_p]
		self._localFree.restype = ctypes.c_void_p

	def _blob(self, data: bytes):
		ctypes = self._ctypes
		buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
		blob = self._BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)))
		return blob, buf  # keep buf alive

	def _call(self, func, data: bytes, *extra):
		ctypes = self._ctypes
		inBlob, _keep1 = self._blob(data)
		entropy, _keep2 = self._blob(_ENTROPY)
		out = self._BLOB()
		CRYPTPROTECT_UI_FORBIDDEN = 0x1
		ok = func(
			ctypes.byref(inBlob), *extra, ctypes.byref(entropy), None, None,
			CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out),
		)
		if not ok:
			raise OSError(ctypes.get_last_error(), "DPAPI call failed")
		try:
			return ctypes.string_at(out.pbData, out.cbData)
		finally:
			self._localFree(ctypes.cast(out.pbData, ctypes.c_void_p))

	def protect(self, data: bytes) -> bytes:
		return self._call(self._protect, data, _DESCRIPTION)

	def unprotect(self, data: bytes) -> bytes:
		return self._call(self._unprotect, data, None)


class PlainCodec:
	"""Only for unit tests and non-Windows systems. Never selected on Windows."""

	def protect(self, data: bytes) -> bytes:
		return data

	def unprotect(self, data: bytes) -> bytes:
		return data


def _defaultCodec():
	if sys.platform == "win32":
		return _DPAPI()
	return PlainCodec()


def defaultCodec():
	"""The codec used for the encrypted history."""
	return _defaultCodec()
