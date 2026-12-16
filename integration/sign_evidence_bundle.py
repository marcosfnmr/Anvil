#!/usr/bin/env python3
"""Create and verify detached Ed25519 signatures for Anvil evidence ZIPs."""

from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from integration.evidence_signing import (  # noqa: E402
    EvidenceSignatureError,
    load_private_key,
    load_public_key,
    key_id,
    read_signature_file,
    sign_manifest_sha256,
    verify_manifest_signature,
)
from integration.verify_evidence_bundle import verify_file  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.exceptions import UnsupportedAlgorithm  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402


def _manifest_sha256(bundle: Path) -> str:
    with zipfile.ZipFile(bundle, "r") as archive:
        return hashlib.sha256(archive.read("manifest.json")).hexdigest()


def _write_new(path: Path, data: bytes, *, private: bool = False) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    mode = 0o600 if private else 0o644
    descriptor = os.open(path, flags, mode)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    except Exception:
        try:
            path.unlink()
        except OSError:
            pass
        raise


def generate_keypair(private_path: Path, public_path: Path) -> dict[str, str]:
    if private_path.resolve() == public_path.resolve():
        raise EvidenceSignatureError("private and public key paths must differ")
    passphrase = getpass.getpass("Protect the private key with a passphrase: ").encode("utf-8")
    confirmation = getpass.getpass("Repeat passphrase: ").encode("utf-8")
    if len(passphrase) < 12 or passphrase != confirmation:
        raise EvidenceSignatureError("passphrases must match and contain at least 12 characters")
    private_key = Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(passphrase),
    )
    public_key = private_key.public_key()
    public_pem = public_key.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    created_private = False
    try:
        _write_new(private_path, private_pem, private=True)
        created_private = True
        _write_new(public_path, public_pem)
    except Exception:
        if created_private:
            try:
                private_path.unlink()
            except OSError:
                pass
        raise
    return {"private_key": str(private_path), "public_key": str(public_path),
            "key_id": key_id(public_key)}


def _load_signing_key(path: Path):
    try:
        data = path.read_bytes()
    except OSError as error:
        raise EvidenceSignatureError(f"could not read Ed25519 private key: {error}") from error
    try:
        key = serialization.load_pem_private_key(data, password=None)
    except TypeError as error:
        if "encrypted" not in str(error).casefold():
            raise EvidenceSignatureError(f"could not load Ed25519 private key: {error}") from error
        passphrase = getpass.getpass("Private key passphrase: ").encode("utf-8")
        key = load_private_key(path, password=passphrase)
    except (ValueError, UnsupportedAlgorithm) as error:
        raise EvidenceSignatureError(f"could not load Ed25519 private key: {error}") from error
    if not isinstance(key, Ed25519PrivateKey):
        raise EvidenceSignatureError("private key must be Ed25519")
    return key


def sign_bundle(bundle: Path, private_key_path: Path, signature_path: Path) -> dict[str, str]:
    checked = verify_file(bundle)
    if checked.get("valid") is not True:
        raise EvidenceSignatureError(f"refusing to sign an invalid evidence bundle: {checked.get('error')}")
    private_key = _load_signing_key(private_key_path)
    signature = sign_manifest_sha256(str(checked["manifest_sha256"]), private_key)
    payload = (json.dumps(signature, sort_keys=True, indent=2) + "\n").encode("utf-8")
    _write_new(signature_path, payload)
    return {"signature": str(signature_path), "key_id": signature["key_id"],
            "manifest_sha256": signature["manifest_sha256"]}


def verify_bundle(bundle: Path, signature_path: Path, trusted_public_key_path: Path) -> dict[str, object]:
    integrity = verify_file(bundle)
    if integrity.get("valid") is not True:
        raise EvidenceSignatureError(f"evidence bundle integrity check failed: {integrity.get('error')}")
    trusted_key = load_public_key(trusted_public_key_path)
    signature = read_signature_file(signature_path)
    result = verify_manifest_signature(
        signature,
        manifest_sha256=str(integrity["manifest_sha256"]),
        trusted_public_key=trusted_key,
    )
    return {**result, "checked_files": integrity["checked_files"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    keygen = commands.add_parser("keygen", help="create an encrypted Ed25519 keypair")
    keygen.add_argument("--private-key", required=True, type=Path)
    keygen.add_argument("--public-key", required=True, type=Path)
    sign = commands.add_parser("sign", help="sign the manifest of a valid evidence ZIP")
    sign.add_argument("bundle", type=Path)
    sign.add_argument("--private-key", required=True, type=Path)
    sign.add_argument("--signature", type=Path, help="new detached JSON sidecar (default: BUNDLE.sig.json)")
    verify = commands.add_parser("verify", help="verify a ZIP and its signature using a trusted key")
    verify.add_argument("bundle", type=Path)
    verify.add_argument("--signature", type=Path, help="detached JSON sidecar (default: BUNDLE.sig.json)")
    verify.add_argument("--trusted-public-key", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "keygen":
            result = generate_keypair(args.private_key, args.public_key)
        elif args.command == "sign":
            signature_path = args.signature or Path(str(args.bundle) + ".sig.json")
            result = sign_bundle(args.bundle, args.private_key, signature_path)
        else:
            signature_path = args.signature or Path(str(args.bundle) + ".sig.json")
            result = verify_bundle(args.bundle, signature_path, args.trusted_public_key)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (EvidenceSignatureError, OSError, zipfile.BadZipFile) as error:
        print(json.dumps({"valid": False, "error": str(error)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
