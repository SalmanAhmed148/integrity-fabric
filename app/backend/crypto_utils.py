"""
crypto_utils.py - Evidence-at-rest encryption for Integrity Fabric

WHY THIS EXISTS:
The blockchain gives you INTEGRITY (tamper-evidence) - not CONFIDENTIALITY.
Before this module, IPFS stored evidence files as plain, readable bytes.
The private swarm key only keeps outsiders off the IPFS network; anyone
who already has network access (or just the CID) could `ipfs cat` the raw
evidence content directly. That's a real confidentiality gap, separate
from - and not fixed by - the blockchain's tamper-detection guarantee.

WHAT THIS MODULE DOES:
Encrypts each evidence file with AES-256-GCM BEFORE it is uploaded to
IPFS, so the IPFS CID only ever points to ciphertext. The two guarantees
stay cleanly separated:

  - INTEGRITY  (on-chain):  SHA-256 hash of the ORIGINAL PLAINTEXT file.
                             This is what tamper-detection/verify compares
                             against, and is unaffected by this change.
  - CONFIDENTIALITY (IPFS): The CID points to an AES-256-GCM ENCRYPTED
                             blob. Reading it requires EVIDENCE_ENCRYPTION_KEY,
                             which never leaves your .env / the process
                             environment and is never itself stored on
                             IPFS or on-chain.

BONUS: AES-GCM is authenticated encryption. If ciphertext is corrupted or
tampered with in IPFS, decrypt_file() will raise instead of silently
returning garbage - a second, independent tamper check at the storage
layer, on top of the on-chain SHA-256 hash comparison.

On-disk / in-IPFS format: [12-byte nonce] || [ciphertext] || [16-byte GCM tag]
"""

import os
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12   # bytes - standard/recommended nonce size for AES-GCM
KEY_SIZE = 32     # bytes = AES-256


class EncryptionKeyError(Exception):
    """Raised for missing/malformed encryption keys."""
    pass


def generate_key() -> bytes:
    """Generate a new random 256-bit key."""
    return AESGCM.generate_key(bit_length=256)


def key_to_hex(key: bytes) -> str:
    """Encode a raw key as a hex string, for storing in .env."""
    return key.hex()


def key_from_hex(hex_str: str) -> bytes:
    """Decode a hex-encoded key from .env back into raw bytes."""
    try:
        key = bytes.fromhex(hex_str.strip())
    except ValueError as e:
        raise EncryptionKeyError(f"EVIDENCE_ENCRYPTION_KEY is not valid hex: {e}")

    if len(key) != KEY_SIZE:
        raise EncryptionKeyError(
            f"Encryption key must be {KEY_SIZE} bytes ({KEY_SIZE * 2} hex characters), "
            f"got {len(key)} bytes. Check EVIDENCE_ENCRYPTION_KEY in .env."
        )
    return key


def load_key_from_env(var_name: str = 'EVIDENCE_ENCRYPTION_KEY') -> bytes:
    """
    Load and decode the evidence encryption key from the environment.

    Raises EncryptionKeyError with a clear, actionable message if the key
    is missing or malformed - this is a fatal, stop-the-operation error by
    design: silently falling back to "no encryption" would defeat the
    entire point of this module.
    """
    hex_key = os.getenv(var_name)
    if not hex_key:
        raise EncryptionKeyError(
            f"{var_name} is not set. Generate one with:\n"
            f"  python -c \"from crypto_utils import generate_key, key_to_hex; "
            f"print(key_to_hex(generate_key()))\"\n"
            f"and add it to your .env file, or re-run setup_network.sh "
            f"(it now generates one automatically)."
        )
    return key_from_hex(hex_key)


def encrypt_file(input_path: str, output_path: str, key: bytes) -> dict:
    """
    Encrypt a file with AES-256-GCM.

    Args:
        input_path: path to the plaintext file to encrypt
        output_path: where to write the encrypted blob
        key: 32-byte AES-256 key

    Returns:
        dict with size metadata
    """
    input_path = Path(input_path)
    output_path = Path(output_path)

    if len(key) != KEY_SIZE:
        raise EncryptionKeyError(f"Key must be {KEY_SIZE} bytes, got {len(key)}.")
    if not input_path.exists():
        raise FileNotFoundError(f"File to encrypt not found: {input_path}")

    plaintext = input_path.read_bytes()
    nonce = os.urandom(NONCE_SIZE)
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data=None)

    output_path.write_bytes(nonce + ciphertext)

    return {
        'input_path': str(input_path),
        'output_path': str(output_path),
        'plaintext_size': len(plaintext),
        'encrypted_size': NONCE_SIZE + len(ciphertext),
    }


def decrypt_file(input_path: str, output_path: str, key: bytes) -> dict:
    """
    Decrypt a file produced by encrypt_file().

    Raises ValueError if the file is too short, or if AES-GCM
    authentication fails (wrong key, OR the ciphertext was tampered with /
    corrupted - GCM cannot tell these apart, and doesn't need to: either
    way, the content is not trustworthy).
    """
    input_path = Path(input_path)
    output_path = Path(output_path)

    if len(key) != KEY_SIZE:
        raise EncryptionKeyError(f"Key must be {KEY_SIZE} bytes, got {len(key)}.")
    if not input_path.exists():
        raise FileNotFoundError(f"Encrypted file not found: {input_path}")

    blob = input_path.read_bytes()
    if len(blob) < NONCE_SIZE:
        raise ValueError(f"Encrypted file too short to contain a nonce: {input_path}")

    nonce, ciphertext = blob[:NONCE_SIZE], blob[NONCE_SIZE:]
    aesgcm = AESGCM(key)
    try:
        plaintext = aesgcm.decrypt(nonce, ciphertext, associated_data=None)
    except Exception as e:
        raise ValueError(
            f"Decryption failed for {input_path.name} - wrong "
            f"EVIDENCE_ENCRYPTION_KEY, or the stored file was tampered "
            f"with/corrupted. ({e})"
        )

    output_path.write_bytes(plaintext)

    return {
        'input_path': str(input_path),
        'output_path': str(output_path),
        'plaintext_size': len(plaintext),
    }


if __name__ == "__main__":
    # Quick self-test / key generation helper when run directly
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == 'genkey':
        key = generate_key()
        print(key_to_hex(key))
        sys.exit(0)

    print("crypto_utils.py - evidence-at-rest encryption for Integrity Fabric")
    print()
    print("Usage:")
    print("  python crypto_utils.py genkey     Generate a new hex-encoded AES-256 key")
    print()
    print("Running self-test...")

    test_key = generate_key()
    test_input = Path("/tmp/_crypto_utils_selftest.txt")
    test_enc = Path("/tmp/_crypto_utils_selftest.enc")
    test_dec = Path("/tmp/_crypto_utils_selftest.dec")

    test_input.write_text("Integrity Fabric self-test payload - AES-256-GCM round trip.")

    encrypt_file(str(test_input), str(test_enc), test_key)
    decrypt_file(str(test_enc), str(test_dec), test_key)

    original = test_input.read_bytes()
    roundtrip = test_dec.read_bytes()

    assert original == roundtrip, "Round-trip mismatch!"

    # Confirm tampering is detected
    tampered = bytearray(test_enc.read_bytes())
    tampered[-1] ^= 0xFF
    test_enc.write_bytes(bytes(tampered))
    try:
        decrypt_file(str(test_enc), str(test_dec), test_key)
        print("✗ FAILED: tampering was not detected!")
        sys.exit(1)
    except ValueError:
        print("✓ Tampering correctly detected and rejected")

    for p in (test_input, test_enc, test_dec):
        p.unlink(missing_ok=True)

    print("✓ Round-trip encryption/decryption self-test passed")
