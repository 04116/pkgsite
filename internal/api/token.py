"""Python port of internal/api/token.go.

Page-token obfuscation using AES (single-block ECB-like for integers and
GCM for strings) keyed off ``K_SERVICE``. Tokens carry a Unix timestamp so
they can be expired after ``tokenExpiry``.
"""
from __future__ import annotations

import datetime
import hashlib
import os
import struct
import threading
from typing import Optional, Tuple

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


tokenExpiry = datetime.timedelta(hours=48)
maxOffset = 1_000_000
_aes_block_size = 16


_cipher_key: Optional[bytes] = None
_cipher_lock = threading.Lock()


def tokenCipher() -> Tuple[Optional[bytes], Optional[BaseException]]:
    """Return (aes_key, err) derived from ``K_SERVICE`` (cached on first call).

    On GCP, ``K_SERVICE`` is set automatically by Cloud Run / App Engine.
    For local development the Python port falls back to a fixed key
    derived from ``"pkgsite-py"`` so the v1beta API's pagination tokens
    still encrypt and decrypt — this matches the Go binary's behaviour
    when ``K_SERVICE`` is exported manually before ``go run``.
    """
    global _cipher_key
    with _cipher_lock:
        if _cipher_key is not None:
            return _cipher_key, None
        service = (os.environ.get("K_SERVICE", "")
                   or os.environ.get("GO_DISCOVERY_SERVICE", "")
                   or "pkgsite-py")
        _cipher_key = hashlib.sha256(service.encode()).digest()
        return _cipher_key, None


def _ecb_block(key: bytes, src: bytes, *, encrypt: bool) -> bytes:
    """Encrypt or decrypt a single AES block using ECB."""
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    op = cipher.encryptor() if encrypt else cipher.decryptor()
    return op.update(src) + op.finalize()


def encodePageToken(n: int) -> Tuple[str, Optional[BaseException]]:
    return encodePageToken1(n, datetime.datetime.now(datetime.timezone.utc))


def encodePageToken1(n: int, t: datetime.datetime) -> Tuple[str, Optional[BaseException]]:
    src = bytearray(_aes_block_size)
    struct.pack_into(">Q", src, 0, int(t.timestamp()))
    struct.pack_into(">Q", src, 8, n & 0xFFFFFFFFFFFFFFFF)
    key, err = tokenCipher()
    if err is not None:
        return "", err
    dst = _ecb_block(key, bytes(src), encrypt=True)
    return dst.hex(), None


def decodePageToken(token: str) -> int:
    """Decrypt a page token; raises ``RuntimeError`` on any validation failure."""
    try:
        src = bytes.fromhex(token)
    except ValueError as e:
        raise RuntimeError(str(e)) from e
    if len(src) != _aes_block_size:
        raise RuntimeError("invalid length")
    key, err = tokenCipher()
    if err is not None:
        raise RuntimeError(str(err))
    dst = _ecb_block(key, src, encrypt=False)
    timestamp = struct.unpack(">Q", dst[:8])[0]
    n = struct.unpack(">Q", dst[8:])[0]
    token_time = datetime.datetime.fromtimestamp(timestamp, tz=datetime.timezone.utc)
    now = datetime.datetime.now(datetime.timezone.utc)
    age = now - token_time
    if age > tokenExpiry:
        raise RuntimeError("expired")
    if age < -datetime.timedelta(minutes=1):
        raise RuntimeError("from the future")
    if n > maxOffset:
        raise RuntimeError("offset too large")
    in_ = int(n)
    if in_ < 0:
        raise RuntimeError("negative offset")
    return in_


def encodeStringPageToken(s: str) -> Tuple[str, Optional[BaseException]]:
    return encodeStringPageToken1(s, datetime.datetime.now(datetime.timezone.utc))


def encodeStringPageToken1(s: str, t: datetime.datetime) -> Tuple[str, Optional[BaseException]]:
    key, err = tokenCipher()
    if err is not None:
        return "", err
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    plaintext = bytearray(8 + len(s.encode()))
    struct.pack_into(">Q", plaintext, 0, int(t.timestamp()))
    plaintext[8:] = s.encode()
    ciphertext = aesgcm.encrypt(nonce, bytes(plaintext), associated_data=None)
    return (nonce + ciphertext).hex(), None


def decodeStringPageToken(token: str) -> str:
    """Decrypt a string page token; raises ``RuntimeError`` on validation failure."""
    try:
        src = bytes.fromhex(token)
    except ValueError as e:
        raise RuntimeError(str(e)) from e
    key, err = tokenCipher()
    if err is not None:
        raise RuntimeError(str(err))
    aesgcm = AESGCM(key)
    nonce_size = 12
    if len(src) < nonce_size:
        raise RuntimeError("token too short")
    nonce = src[:nonce_size]
    ciphertext = src[nonce_size:]
    try:
        plaintext = aesgcm.decrypt(nonce, ciphertext, associated_data=None)
    except Exception as e:  # noqa: BLE001 - mirror Go's generic error
        raise RuntimeError(str(e)) from e
    if len(plaintext) < 8:
        raise RuntimeError("invalid plaintext")
    timestamp = struct.unpack(">Q", plaintext[:8])[0]
    s = plaintext[8:].decode()
    token_time = datetime.datetime.fromtimestamp(timestamp, tz=datetime.timezone.utc)
    now = datetime.datetime.now(datetime.timezone.utc)
    age = now - token_time
    if age > tokenExpiry:
        raise RuntimeError("expired")
    if age < -datetime.timedelta(minutes=1):
        raise RuntimeError("from the future")
    return s


def _reset_cipher_for_test() -> None:
    """Reset the cached AES key so tests can switch ``K_SERVICE`` values."""
    global _cipher_key
    with _cipher_lock:
        _cipher_key = None
