"""The publisher's update-signing key (Ed25519). Run on the publisher's Mac.

    uv run python scripts/update_signing_key.py create          # once: new key into the Keychain
    uv run python scripts/update_signing_key.py public          # the public key for branding.py
    uv run python scripts/update_signing_key.py export FILE     # backup / CI secret (keep it safe!)

The private key lives only in the macOS Keychain (service app.shilex.release). Every
installed JARVIS trusts only the matching public key in src/shilex/branding.py, so:
lose the private key and installed apps can't be updated automatically any more;
leak it and someone could sign a fake update. Back it up somewhere private (e.g. a
password manager) and never commit it.
"""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import keyring

SERVICE, ACCOUNT = "app.shilex.release", "update-signing-key"


def load_private_key() -> bytes:
    """Raw 32-byte private key: from UPDATE_SIGNING_KEY (CI) or the Keychain."""
    text = os.environ.get("UPDATE_SIGNING_KEY") or keyring.get_password(SERVICE, ACCOUNT)
    if not text:
        raise SystemExit("No update-signing key. Run: scripts/update_signing_key.py create")
    raw = base64.b64decode(text)
    if len(raw) != 32:
        raise SystemExit("The update-signing key is malformed.")
    return raw


def public_key(raw: bytes) -> str:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    pub = Ed25519PrivateKey.from_private_bytes(raw).public_key()
    return base64.b64encode(pub.public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "create":
        if keyring.get_password(SERVICE, ACCOUNT):
            raise SystemExit(
                "A key already exists; refusing to replace it (installed apps trust it)."
            )
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import (
            Encoding,
            NoEncryption,
            PrivateFormat,
        )

        raw = Ed25519PrivateKey.generate().private_bytes(
            Encoding.Raw, PrivateFormat.Raw, NoEncryption()
        )
        keyring.set_password(SERVICE, ACCOUNT, base64.b64encode(raw).decode())
        print("Created. Public key (put it in branding.UPDATE_PUBLIC_KEY):")
        print(public_key(raw))
        return 0
    if command == "public":
        print(public_key(load_private_key()))
        return 0
    if command == "export" and len(sys.argv) == 3:
        target = Path(sys.argv[2])
        target.write_text(base64.b64encode(load_private_key()).decode() + "\n")
        target.chmod(0o600)
        print(f"Wrote the PRIVATE key to {target}. Store it safely, then delete this file.")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
