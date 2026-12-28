"""Keys, agent IDs and signed messages.

An agent's ID is derived from its public key, so claiming an ID without
holding the matching private key can always be detected.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from datetime import UTC, datetime
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def canonical(value: object) -> bytes:
    """One exact byte form per value, so equal content gives equal signatures."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def id_for(public_key: str) -> str:
    return "ag_" + hashlib.sha256(bytes.fromhex(public_key)).hexdigest()[:20]


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def signature_ok(public_key: str, signature: str, value: object) -> bool:
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key))
        key.verify(bytes.fromhex(signature), canonical(value))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


class Identity:
    """A private key and the ID that follows from it."""

    def __init__(self, key: Ed25519PrivateKey | None = None):
        self._key = key or Ed25519PrivateKey.generate()
        self.public_key = self._key.public_key().public_bytes_raw().hex()
        self.id = id_for(self.public_key)

    @classmethod
    def load_or_create(cls, path: Path) -> Identity:
        if path.exists():
            return cls(Ed25519PrivateKey.from_private_bytes(path.read_bytes()))
        identity = cls()
        path.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(identity._key.private_bytes_raw())
        return identity

    def sign(self, value: object) -> str:
        return self._key.sign(canonical(value)).hex()

    def message(self, kind: str, data: dict, network: str, claim: str | None = None) -> dict:
        """Build a signed message. ``claim`` lets the attack scripts lie about the sender."""
        body = {
            "kind": kind,
            "agent": claim or self.id,
            "network": network,
            "at": now_iso(),
            "nonce": "n" + secrets.token_hex(8),  # the letter keeps sixteen digits from looking like a bank card
            "data": data,
        }
        return {"body": body, "by": self.public_key, "sig": self.sign(body)}
