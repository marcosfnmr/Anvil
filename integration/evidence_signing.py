"""Detached Ed25519 signatures for offline Anvil evidence bundles."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

SIGNATURE_FORMAT = "anvil-evidence-signature"
SIGNATURE_SCHEMA_VERSION = 1
MAX_SIGNATURE_SIDECAR_BYTES = 16 * 1024
_DOMAIN = b"ANVIL-EVIDENCE-MANIFEST-SHA256\x00"


class EvidenceSignatureError(ValueError):
    """Invalid, untrusted, or mismatched evidence signature."""


def _public_bytes(key: Ed25519PublicKey) -> bytes:
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def key_id(key: Ed25519PublicKey) -> str:
    return hashlib.sha256(_public_bytes(key)).hexdigest()


def load_private_key(path: str | Path, password: bytes | None = None) -> Ed25519PrivateKey:
    try:
        key = serialization.load_pem_private_key(Path(path).read_bytes(), password=password)
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm) as error:
        raise EvidenceSignatureError(f"could not load Ed25519 private key: {error}") from error
    if not isinstance(key, Ed25519PrivateKey):
        raise EvidenceSignatureError("private key must be Ed25519")
    return key


def load_public_key(path: str | Path) -> Ed25519PublicKey:
    try:
        key = serialization.load_pem_public_key(Path(path).read_bytes())
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm) as error:
        raise EvidenceSignatureError(f"could not load trusted Ed25519 public key: {error}") from error
    if not isinstance(key, Ed25519PublicKey):
        raise EvidenceSignatureError("trusted key must be Ed25519")
    return key


def sign_manifest_sha256(manifest_sha256: str, private_key: Ed25519PrivateKey) -> dict[str, Any]:
    if (not isinstance(manifest_sha256, str) or len(manifest_sha256) != 64
            or any(char not in "0123456789abcdef" for char in manifest_sha256)):
        raise EvidenceSignatureError("manifest SHA-256 must be 64 lowercase hexadecimal characters")
    public_key = private_key.public_key()
    message = _DOMAIN + bytes.fromhex(manifest_sha256)
    return {
        "format": SIGNATURE_FORMAT,
        "schema_version": SIGNATURE_SCHEMA_VERSION,
        "algorithm": "Ed25519",
        "key_id": key_id(public_key),
        "manifest_sha256": manifest_sha256,
        "signature": base64.b64encode(private_key.sign(message)).decode("ascii"),
    }


def verify_manifest_signature(
    signature: Any,
    *,
    manifest_sha256: str,
    trusted_public_key: Ed25519PublicKey,
) -> dict[str, Any]:
    if not isinstance(signature, dict):
        raise EvidenceSignatureError("signature sidecar must be a JSON object")
    required = {"format", "schema_version", "algorithm", "key_id", "manifest_sha256", "signature"}
    if set(signature) != required:
        raise EvidenceSignatureError("signature sidecar fields are missing or unknown")
    if (signature["format"] != SIGNATURE_FORMAT
            or type(signature["schema_version"]) is not int
            or signature["schema_version"] != SIGNATURE_SCHEMA_VERSION):
        raise EvidenceSignatureError("unsupported signature format")
    if signature["algorithm"] != "Ed25519":
        raise EvidenceSignatureError("unsupported signature algorithm")
    trusted_id = key_id(trusted_public_key)
    if signature["key_id"] != trusted_id:
        raise EvidenceSignatureError("signature key does not match the trusted public key")
    if signature["manifest_sha256"] != manifest_sha256:
        raise EvidenceSignatureError("signature manifest hash does not match the evidence bundle")
    try:
        encoded = signature["signature"]
        if not isinstance(encoded, str):
            raise ValueError("signature must be base64 text")
        raw_signature = base64.b64decode(encoded, validate=True)
        if base64.b64encode(raw_signature).decode("ascii") != encoded:
            raise ValueError("signature is not canonical base64")
        trusted_public_key.verify(raw_signature, _DOMAIN + bytes.fromhex(manifest_sha256))
    except (ValueError, TypeError, InvalidSignature) as error:
        raise EvidenceSignatureError("Ed25519 signature verification failed") from error
    return {"valid": True, "algorithm": "Ed25519", "key_id": trusted_id,
            "manifest_sha256": manifest_sha256}


def read_signature_file(path: str | Path) -> dict[str, Any]:
    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for name, item in pairs:
            if name in value:
                raise ValueError("duplicate JSON object key")
            value[name] = item
        return value

    try:
        with Path(path).open("rb") as source:
            raw = source.read(MAX_SIGNATURE_SIDECAR_BYTES + 1)
        if len(raw) > MAX_SIGNATURE_SIDECAR_BYTES:
            raise ValueError("signature sidecar exceeds the size limit")
        result = json.loads(raw.decode("utf-8"), object_pairs_hook=reject_duplicate_keys)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise EvidenceSignatureError(f"could not read signature sidecar: {error}") from error
    if not isinstance(result, dict):
        raise EvidenceSignatureError("signature sidecar must be a JSON object")
    return result
