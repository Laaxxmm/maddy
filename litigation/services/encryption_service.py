"""
Fernet-based symmetric encryption for storing sensitive credentials.

The master key is auto-generated on first run and stored at encryption/master.key.
IMPORTANT: Back up this file. Losing it makes all stored credentials unrecoverable.
"""

import os
import stat
from pathlib import Path
from cryptography.fernet import Fernet
from litigation import config


def _get_or_create_key() -> bytes:
    """Load existing Fernet key or generate a new one."""
    key_path: Path = config.MASTER_KEY_PATH
    if key_path.exists():
        return key_path.read_bytes()

    key = Fernet.generate_key()
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_bytes(key)

    # Restrict file permissions to owner-read only (works on Windows for basic protection)
    try:
        os.chmod(str(key_path), stat.S_IRUSR | stat.S_IWUSR)
    except Exception:
        pass  # chmod may not work fully on all Windows configs

    return key


_fernet = None


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        _fernet = Fernet(_get_or_create_key())
    return _fernet


def encrypt(plaintext: str) -> str:
    """Encrypt a plaintext string and return a base64-encoded ciphertext string."""
    if not plaintext:
        return ""
    token = _get_fernet().encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8")


def decrypt(ciphertext: str) -> str:
    """Decrypt a ciphertext string and return the original plaintext."""
    if not ciphertext:
        return ""
    plaintext = _get_fernet().decrypt(ciphertext.encode("utf-8"))
    return plaintext.decode("utf-8")
