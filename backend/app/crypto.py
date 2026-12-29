import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

_aes = AESGCM(base64.b64decode(os.environ["FIELD_KEY"]))
VERSION = b"\x01"  # lets you change keys later


def encrypt(text: str, context: str) -> bytes:
    nonce = os.urandom(12)
    return VERSION + nonce + _aes.encrypt(nonce, text.encode(), context.encode())


def decrypt(blob: bytes, context: str) -> str:
    if blob[:1] != VERSION:
        raise ValueError("Unknown key version")
    return _aes.decrypt(blob[1:13], blob[13:], context.encode()).decode()