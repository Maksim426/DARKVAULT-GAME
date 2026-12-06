#!/usr/bin/env python3
"""
Standalone multi-layer cipher CLI for DARKVAULT NEXT_UPDATE.vault.

Pipeline (encrypt):
  1. UTF-8 encode + zlib compression (level 9)
  2. Key derivation via PBKDF2-HMAC-SHA256 (100,000 iterations) with per-file 16-byte random nonce
  3. Layer A: Keyed 256-byte substitution box (Fisher-Yates S-box)
  4. Layer B: Keyed Vigenere modular byte shift (+ subkey[i] mod 256)
  5. Layer C: 3-round rolling XOR with SHA-256 counter keystream + bit rotation
  6. Layer D: Keyed byte permutation over 32-byte blocks
  7. Integrity: HMAC-SHA256 (32 bytes) over magic + nonce + ciphertext
  8. Envelope: Wrapped Base64 ASCII text (contains NO key and NO algorithm description)

Usage:
  python3 scripts/vault_cipher.py encrypt --input goals.txt --output NEXT_UPDATE.vault --key "YOUR_KEY"
  python3 scripts/vault_cipher.py decrypt --input NEXT_UPDATE.vault --key "YOUR_KEY"
  python3 scripts/vault_cipher.py decrypt --input NEXT_UPDATE.vault --output goals.txt --key "YOUR_KEY"
  VAULT_KEY="YOUR_KEY" python3 scripts/vault_cipher.py decrypt --input NEXT_UPDATE.vault
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import os
import sys
import textwrap
import zlib

MAGIC = b"DV\x02\x00"
NONCE_SIZE = 16
TAG_SIZE = 32
BLOCK_SIZE = 32
PBKDF2_ITERS = 100_000
XOR_ROUNDS = 3


def _derive_master_key(passphrase: str, nonce: bytes) -> bytes:
    if not passphrase:
        raise ValueError("Passphrase must be non-empty.")
    return hashlib.pbkdf2_hmac(
        "sha256",
        passphrase.encode("utf-8"),
        b"DARKVAULT_V2_KDF" + nonce,
        PBKDF2_ITERS,
        dklen=64,
    )


def _keystream(seed: bytes, label: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(seed + label + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def _build_sbox(seed: bytes) -> tuple[list[int], list[int]]:
    sbox = list(range(256))
    rnd = _keystream(seed, b"SBOX", 256 * 2)
    for i in range(255, 0, -1):
        j = int.from_bytes(rnd[(255 - i) * 2 : (255 - i) * 2 + 2], "big") % (i + 1)
        sbox[i], sbox[j] = sbox[j], sbox[i]
    inv = [0] * 256
    for idx, val in enumerate(sbox):
        inv[val] = idx
    return sbox, inv


def _block_perm(seed: bytes, block_idx: int, size: int) -> list[int]:
    perm = list(range(size))
    rnd = _keystream(seed, b"PERM" + block_idx.to_bytes(4, "big"), size * 2)
    for i in range(size - 1, 0, -1):
        j = int.from_bytes(rnd[(size - 1 - i) * 2 : (size - 1 - i) * 2 + 2], "big") % (i + 1)
        perm[i], perm[j] = perm[j], perm[i]
    return perm


def _rotl8(val: int, bits: int) -> int:
    bits &= 7
    return ((val << bits) | (val >> (8 - bits))) & 0xFF


def _rotr8(val: int, bits: int) -> int:
    bits &= 7
    return ((val >> bits) | (val << (8 - bits))) & 0xFF


def encrypt_text(plaintext: str, passphrase: str) -> str:
    """Encrypt UTF-8 plaintext into wrapped Base64 ciphertext without storing the key."""
    nonce = os.urandom(NONCE_SIZE)
    master = _derive_master_key(passphrase, nonce)
    enc_key, mac_key = master[:32], master[32:]

    compressed = zlib.compress(plaintext.encode("utf-8"), level=9)
    buf = bytearray(compressed)
    n = len(buf)

    # Layer A: Keyed S-box substitution
    sbox, _ = _build_sbox(enc_key)
    for i in range(n):
        buf[i] = sbox[buf[i]]

    # Layer B: Keyed Vigenere byte shift
    vig = _keystream(enc_key, b"VIG", n)
    for i in range(n):
        buf[i] = (buf[i] + vig[i]) & 0xFF

    # Layer C: 3-round rolling XOR + bit rotation
    for r in range(XOR_ROUNDS):
        ks = _keystream(enc_key, b"XOR" + bytes([r]), n)
        rot = ((ks[0] if n else 1) + r * 2 + 1) % 7 + 1
        prev = ks[-1] if n else 0
        for i in range(n):
            mixed = _rotl8(buf[i] ^ ks[i] ^ prev, rot)
            buf[i] = mixed
            prev = mixed

    # Layer D: Keyed byte permutation per 32-byte block
    permuted = bytearray(n)
    for b_idx, start in enumerate(range(0, n, BLOCK_SIZE)):
        chunk = buf[start : start + BLOCK_SIZE]
        perm = _block_perm(enc_key, b_idx, len(chunk))
        for dst_i, src_i in enumerate(perm):
            permuted[start + dst_i] = chunk[src_i]

    body = MAGIC + nonce + bytes(permuted)
    tag = hmac.new(mac_key, body, hashlib.sha256).digest()
    encoded = base64.b64encode(body + tag).decode("ascii")
    return "\n".join(textwrap.wrap(encoded, 76)) + "\n"


def decrypt_text(envelope: str, passphrase: str) -> str:
    """Verify HMAC-SHA256 tag and decrypt wrapped Base64 ciphertext back to UTF-8."""
    compact = "".join(envelope.split())
    try:
        raw = base64.b64decode(compact.encode("ascii"), validate=True)
    except Exception as exc:
        raise ValueError("Invalid Base64 envelope.") from exc

    min_len = len(MAGIC) + NONCE_SIZE + TAG_SIZE
    if len(raw) < min_len or raw[: len(MAGIC)] != MAGIC:
        raise ValueError("Unrecognized or corrupted vault file.")

    body = raw[:-TAG_SIZE]
    tag = raw[-TAG_SIZE:]
    nonce = body[len(MAGIC) : len(MAGIC) + NONCE_SIZE]
    cipher = body[len(MAGIC) + NONCE_SIZE :]

    master = _derive_master_key(passphrase, nonce)
    enc_key, mac_key = master[:32], master[32:]

    expected_tag = hmac.new(mac_key, body, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Authentication failed: wrong key or corrupted file.")

    n = len(cipher)

    # Inverse Layer D: un-permute each 32-byte block
    buf = bytearray(n)
    for b_idx, start in enumerate(range(0, n, BLOCK_SIZE)):
        chunk = cipher[start : start + BLOCK_SIZE]
        perm = _block_perm(enc_key, b_idx, len(chunk))
        for dst_i, src_i in enumerate(perm):
            buf[start + src_i] = chunk[dst_i]

    # Inverse Layer C: reverse 3-round rolling XOR + bit rotation
    for r in range(XOR_ROUNDS - 1, -1, -1):
        ks = _keystream(enc_key, b"XOR" + bytes([r]), n)
        rot = ((ks[0] if n else 1) + r * 2 + 1) % 7 + 1
        prev = ks[-1] if n else 0
        for i in range(n):
            cur = buf[i]
            buf[i] = _rotr8(cur, rot) ^ ks[i] ^ prev
            prev = cur

    # Inverse Layer B: reverse Vigenere shift
    vig = _keystream(enc_key, b"VIG", n)
    for i in range(n):
        buf[i] = (buf[i] - vig[i]) & 0xFF

    # Inverse Layer A: inverse S-box substitution
    _, inv_sbox = _build_sbox(enc_key)
    for i in range(n):
        buf[i] = inv_sbox[buf[i]]

    try:
        return zlib.decompress(bytes(buf)).decode("utf-8")
    except Exception as exc:
        raise ValueError("Decompression failed after decryption.") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DARKVAULT NEXT_UPDATE.vault multi-layer cipher CLI")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_enc = sub.add_parser("encrypt", help="Encrypt a UTF-8 plaintext file into a .vault file")
    p_enc.add_argument("--input", required=True, help="Path to plaintext file")
    p_enc.add_argument("--output", required=True, help="Path to output .vault file")
    p_enc.add_argument("--key", default=None, help="Passphrase (or set VAULT_KEY env var)")

    p_dec = sub.add_parser("decrypt", help="Decrypt a .vault file")
    p_dec.add_argument("--input", required=True, help="Path to .vault file")
    p_dec.add_argument("--output", default=None, help="Optional path to save plaintext (stdout if omitted)")
    p_dec.add_argument("--key", default=None, help="Passphrase (or set VAULT_KEY env var)")

    args = parser.parse_args(argv)
    key = args.key if args.key is not None else os.environ.get("VAULT_KEY", "")
    if not key:
        print("[ERROR] Passphrase required via --key or VAULT_KEY environment variable.", file=sys.stderr)
        return 2

    try:
        if args.mode == "encrypt":
            with open(args.input, "r", encoding="utf-8") as fh:
                plain = fh.read()
            sealed = encrypt_text(plain, key)
            with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(sealed)
            print(f"[OK] Encrypted {args.input} -> {args.output} ({len(sealed)} bytes)")
            return 0

        with open(args.input, "r", encoding="utf-8") as fh:
            env = fh.read()
        plain = decrypt_text(env, key)
        if args.output:
            with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(plain)
            print(f"[OK] Decrypted {args.input} -> {args.output} ({len(plain)} chars)")
        else:
            sys.stdout.write(plain)
        return 0
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
