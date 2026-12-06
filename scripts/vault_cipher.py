#!/usr/bin/env python3
"""
scripts/vault_cipher.py
Standalone CLI cipher utility for DARKVAULT NEXT_UPDATE.vault targets file.
Uses multi-round rolling XOR + byte permutation + Base64 envelope.
"""
import base64
import sys
import os

DEFAULT_SALT = b"DARKVAULT_VAULT_KEY_9981"

def cipher_bytes(data: bytes, key: bytes, encrypt: bool = True) -> bytes:
    key_len = len(key)
    # Round 1: Rolling XOR with key and position offset
    res = bytearray(len(data))
    for i, b in enumerate(data):
        k = key[i % key_len] ^ (i & 0xFF)
        res[i] = b ^ k

    # Round 2: Permutation / Reversal block shift
    if encrypt:
        # Reverse blocks of 16 bytes
        block_size = 16
        padded_len = ((len(res) + block_size - 1) // block_size) * block_size
        res.extend(b'\x00' * (padded_len - len(res)))
        shifted = bytearray(len(res))
        for b_idx in range(0, len(res), block_size):
            chunk = res[b_idx:b_idx+block_size]
            # byte swap within chunk
            shifted[b_idx:b_idx+block_size] = bytes(reversed(chunk))
        res = shifted
    else:
        block_size = 16
        shifted = bytearray(len(res))
        for b_idx in range(0, len(res), block_size):
            chunk = res[b_idx:b_idx+block_size]
            shifted[b_idx:b_idx+block_size] = bytes(reversed(chunk))
        res = shifted.rstrip(b'\x00')

    return bytes(res)


def encrypt_text(plaintext: str, passphrase: str = "DARKVAULT_VAULT_999") -> str:
    key = passphrase.encode('utf-8') + DEFAULT_SALT
    raw = plaintext.encode('utf-8')
    processed = cipher_bytes(raw, key, encrypt=True)
    return base64.b64encode(processed).decode('utf-8')


def decrypt_text(ciphertext: str, passphrase: str = "DARKVAULT_VAULT_999") -> str:
    key = passphrase.encode('utf-8') + DEFAULT_SALT
    raw = base64.b64decode(ciphertext.encode('utf-8'))
    processed = cipher_bytes(raw, key, encrypt=False)
    return processed.decode('utf-8', errors='replace')


def main():
    import argparse
    parser = argparse.ArgumentParser(description="DARKVAULT Vault Cipher Tool")
    parser.add_argument("--encrypt", action="store_true", help="Encrypt input file")
    parser.add_argument("--decrypt", action="store_true", help="Decrypt input file")
    parser.add_argument("--input", required=True, help="Input file path")
    parser.add_argument("--output", required=True, help="Output file path")
    parser.add_argument("--passphrase", default="DARKVAULT_VAULT_999", help="Cipher passphrase")
    args = parser.parse_args()

    if args.encrypt:
        with open(args.input, "r", encoding="utf-8") as f:
            content = f.read()
        enc = encrypt_text(content, args.passphrase)
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(enc)
        print(f"[SUCCESS] Encrypted {args.input} -> {args.output}")
    elif args.decrypt:
        with open(args.input, "r", encoding="utf-8") as f:
            content = f.read().strip()
        dec = decrypt_text(content, args.passphrase)
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(dec)
        print(f"[SUCCESS] Decrypted {args.input} -> {args.output}")
    else:
        print("Specify either --encrypt or --decrypt")
        sys.exit(1)

if __name__ == "__main__":
    main()
