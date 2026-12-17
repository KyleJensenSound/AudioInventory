"""A self-signed HTTPS certificate, made with the Python standard library only.

Browsers allow the camera only on secure (https://) pages, so the web server also speaks
HTTPS on its port. There is no certificate authority on a local network, so the server
signs its own certificate: devices show a one-time "not private" warning that the user
accepts, after which live barcode scanning works.

This contains a small RSA key generator, a DER (ASN.1) encoder and an X.509 builder.
The key never leaves this computer and protects nothing but the local connection.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

KEY_BITS = 2048
VALID_DAYS = 397          # Apple platforms refuse server certificates valid for longer

# ------------------------------------------------------------------ RSA

_SMALL_PRIMES = [p for p in range(3, 2000) if all(p % q for q in range(2, int(p ** 0.5) + 1))]


def _probable_prime(n: int, rounds: int = 40) -> bool:
    if n < 2:
        return False
    for p in _SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(rounds):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits: int, e: int) -> int:
    while True:
        n = secrets.randbits(bits) | (3 << (bits - 2)) | 1   # top two bits set: n*m has 2*bits bits
        if (n - 1) % e and _probable_prime(n):
            return n


def rsa_key(bits: int = KEY_BITS) -> dict:
    e = 65537
    while True:
        p, q = _prime(bits // 2, e), _prime(bits // 2, e)
        if p != q:
            break
    if p < q:
        p, q = q, p
    n = p * q
    d = pow(e, -1, (p - 1) * (q - 1))
    return {"n": n, "e": e, "d": d, "p": p, "q": q,
            "dp": d % (p - 1), "dq": d % (q - 1), "qinv": pow(q, -1, p)}


def _sign(key: dict, data: bytes) -> bytes:
    """RSASSA-PKCS1-v1_5 with SHA-256."""
    k = (key["n"].bit_length() + 7) // 8
    t = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(data).digest()
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    m = int.from_bytes(em, "big")
    m1, m2 = pow(m, key["dp"], key["p"]), pow(m, key["dq"], key["q"])   # CRT
    s = m2 + key["q"] * ((key["qinv"] * (m1 - m2)) % key["p"])
    return s.to_bytes(k, "big")

# ------------------------------------------------------------------ DER


def _len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _len(len(body)) + body


def _int(v: int) -> bytes:
    b = v.to_bytes(v.bit_length() // 8 + 1, "big")   # leading 0 keeps it positive
    return _tlv(0x02, b)


def _seq(*items: bytes) -> bytes:
    return _tlv(0x30, b"".join(items))


def _set(*items: bytes) -> bytes:
    return _tlv(0x31, b"".join(items))


def _oid(dotted: str) -> bytes:
    parts = [int(x) for x in dotted.split(".")]
    body = bytes([parts[0] * 40 + parts[1]])
    for v in parts[2:]:
        chunk = [v & 0x7F]
        v >>= 7
        while v:
            chunk.insert(0, 0x80 | (v & 0x7F))
            v >>= 7
        body += bytes(chunk)
    return _tlv(0x06, body)


def _bits(b: bytes) -> bytes:
    return _tlv(0x03, b"\x00" + b)


def _octets(b: bytes) -> bytes:
    return _tlv(0x04, b)


def _utf8(s: str) -> bytes:
    return _tlv(0x0C, s.encode("utf-8"))


def _time(t: datetime) -> bytes:
    if t.year < 2050:
        return _tlv(0x17, t.strftime("%y%m%d%H%M%SZ").encode())
    return _tlv(0x18, t.strftime("%Y%m%d%H%M%SZ").encode())


NULL = b"\x05\x00"
SHA256_RSA = _seq(_oid("1.2.840.113549.1.1.11"), NULL)


def _name(cn: str) -> bytes:
    return _seq(_set(_seq(_oid("2.5.4.10"), _utf8("Audio Inventory"))),
                _set(_seq(_oid("2.5.4.3"), _utf8(cn))))


def _ext(oid: str, value: bytes, critical: bool = False) -> bytes:
    return _seq(_oid(oid), *([b"\x01\x01\xff"] if critical else []), _octets(value))


def make_certificate(dns_names: list[str], ips: list[str], key: dict | None = None) -> tuple[bytes, bytes]:
    """Return (certificate PEM, private key PEM)."""
    key = key or rsa_key()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    san = b"".join([_tlv(0x82, n.encode("ascii")) for n in dns_names] +
                   [_tlv(0x87, ipaddress.ip_address(ip).packed) for ip in ips])
    spki = _seq(_seq(_oid("1.2.840.113549.1.1.1"), NULL), _bits(_seq(_int(key["n"]), _int(key["e"]))))
    ski = hashlib.sha1(_seq(_int(key["n"]), _int(key["e"]))).digest()
    tbs = _seq(
        _tlv(0xA0, _int(2)),                                   # version 3
        _int(secrets.randbits(63) | 1),                        # serial number
        SHA256_RSA,
        _name(dns_names[0]),                                   # issuer = subject (self-signed)
        _seq(_time(now - timedelta(days=1)), _time(now + timedelta(days=VALID_DAYS))),
        _name(dns_names[0]),
        spki,
        _tlv(0xA3, _seq(
            _ext("2.5.29.19", _seq(), critical=True),                         # basicConstraints: not a CA
            _ext("2.5.29.15", _tlv(0x03, b"\x05\xa0"), critical=True),        # digitalSignature, keyEncipherment
            _ext("2.5.29.37", _seq(_oid("1.3.6.1.5.5.7.3.1"))),               # serverAuth
            _ext("2.5.29.14", _octets(ski)),                                  # subjectKeyIdentifier
            _ext("2.5.29.17", _seq(san)),                                     # subjectAltName
        )),
    )
    cert = _seq(tbs, SHA256_RSA, _bits(_sign(key, tbs)))
    pkcs1 = _seq(*[_int(v) for v in (0, key["n"], key["e"], key["d"], key["p"], key["q"],
                                     key["dp"], key["dq"], key["qinv"])])
    return _pem("CERTIFICATE", cert), _pem("RSA PRIVATE KEY", pkcs1)


def _pem(label: str, der: bytes) -> bytes:
    b64 = base64.b64encode(der).decode()
    lines = [b64[i:i + 64] for i in range(0, len(b64), 64)]
    return (f"-----BEGIN {label}-----\n" + "\n".join(lines) + f"\n-----END {label}-----\n").encode()

# ------------------------------------------------------------------ cached on disk


def ensure_certificate(folder: str, dns_names: list[str], ips: list[str]) -> tuple[str, str]:
    """Certificate and key files in `folder`, made again only when they no longer cover
    these names and addresses or are close to expiry (each new one means a new browser warning)."""
    os.makedirs(folder, exist_ok=True)
    cert, key, info = (os.path.join(folder, n) for n in ("web-cert.pem", "web-key.pem", "web-cert.json"))
    want_ips = [ip for ip in ips if _is_ip(ip)]
    try:
        with open(info, encoding="utf-8") as f:
            meta = json.load(f)
        fresh = datetime.fromisoformat(meta["expires"]) - datetime.now(timezone.utc) > timedelta(days=30)
        covered = set(n.lower() for n in dns_names) <= set(meta["dns"]) and set(want_ips) <= set(meta["ips"])
        if fresh and covered and os.path.exists(cert) and os.path.exists(key):
            return cert, key
        # keep earlier names/addresses so a laptop moving between networks doesn't keep re-issuing
        dns_names = list(dict.fromkeys([*dns_names, *meta.get("dns", [])]))[:20]
        want_ips = list(dict.fromkeys([*want_ips, *meta.get("ips", [])]))[:20]
    except (OSError, ValueError, KeyError):
        pass
    cert_pem, key_pem = make_certificate([n.lower() for n in dns_names], want_ips)
    fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key_pem)
    with open(cert, "wb") as f:
        f.write(cert_pem)
    expires = datetime.now(timezone.utc) + timedelta(days=VALID_DAYS)
    with open(info, "w", encoding="utf-8") as f:
        json.dump({"dns": [n.lower() for n in dns_names], "ips": want_ips, "expires": expires.isoformat()}, f)
    return cert, key


def _is_ip(s: str) -> bool:
    try:
        ipaddress.ip_address(s)
        return True
    except ValueError:
        return False
