# certgen_pure.py — Génération de certificats 100% Python (secours quand
# openssl est indisponible). Un seul rôle : produire le DER/X509 et la clé RSA.
import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import config

# ------------------------------------------------------------------ DER / X509
def _der_len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b

def _der(tag, body):
    return bytes([tag]) + _der_len(len(body)) + body

def _der_seq(*parts):
    return _der(0x30, b"".join(parts))

def _der_set(*parts):
    return _der(0x31, b"".join(parts))

def _der_int(n):
    b = n.to_bytes((n.bit_length() + 7) // 8 or 1, "big")
    if b[0] & 0x80:
        b = b"\x00" + b
    return _der(0x02, b)

def _der_bool_true():
    return _der(0x01, b"\xFF")

def _der_null():
    return _der(0x05, b"")

def _der_bitstring(data):
    return _der(0x03, b"\x00" + data)

def _der_oid(dotted):
    parts = [int(x) for x in dotted.split(".")]
    body = bytes([parts[0] * 40 + parts[1]])
    for p in parts[2:]:
        chunk = [p & 0x7F]
        p >>= 7
        while p:
            chunk.append((p & 0x7F) | 0x80)
            p >>= 7
        body += bytes(reversed(chunk))
    return _der(0x06, body)

def _der_utf8(text):
    return _der(0x0C, text.encode("utf-8"))

def _der_utc(dt):
    return _der(0x17, dt.strftime("%y%m%d%H%M%SZ").encode())

def _der_name(cn):
    atv = _der_seq(_der_oid("2.5.4.3"), _der_utf8(cn))
    return _der_seq(_der_set(atv))

# ------------------------------------------------------------------ RSA
def _is_probable_prime(n, rounds=24):
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n == p:
            return True
        if n % p == 0:
            return False
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):
        a = secrets.randbelow(n - 2) + 2
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True

def _gen_prime(bits):
    while True:
        n = secrets.randbits(bits) | (1 << (bits - 1)) | 1
        if _is_probable_prime(n):
            return n

def gen_rsa(bits=2048):
    p = _gen_prime(bits // 2)
    q = _gen_prime(bits // 2)
    while p == q:
        q = _gen_prime(bits // 2)
    n = p * q
    e = 65537
    phi = (p - 1) * (q - 1)
    d = pow(e, -1, phi)
    return n, e, d, p, q, d % (p - 1), d % (q - 1), pow(q, -1, p)

def _rsa_sign_pkcs1(digest, d, n):
    """Signature RSA PKCS#1 v1.5 (standard X509 attendu par certutil/openssl).
    Sans ce pad, la signature est du « RSA brut » (pow(hash,d,n)) que certutil
    rejette à l'ajout au magasin racine (« signature ne correspond pas à la
    clé publique »). Le pad = 0x00 0x01 + (0xFF...) + DigestInfo(OID sha256,
    hash), puis pow(EM, d, n)."""
    digest_info = _der_seq(
        _der_seq(_der_oid("2.16.840.1.101.1.4.3.2"), _der_null()),  # SHA-256 + NULL
        _der(0x04, digest)                                    # OCTET STRING (hash)
    )
    k = (n.bit_length() + 7) // 8
    # PKCS#1 v1.5 : 0x00 || 0x01 || (0xFF…) || 0x00 || DigestInfo  → k octets.
    em = (b"\x00\x01" + b"\xFF" * (k - 3 - len(digest_info))
          + b"\x00" + digest_info)
    return pow(int.from_bytes(em, "big"), d, n)

def make_cert(years=5):
    """Certificat auto-signé v3 avec SAN, signé SHA256-with-RSA (PKCS#1 v1.5)."""
    n, e, d, p, q, dp, dq, qinv = gen_rsa()
    now = datetime.now(timezone.utc)
    not_before = now - timedelta(hours=1)
    not_after = now + timedelta(days=365 * years)

    spki = _der_seq(
        _der_seq(_der_oid("1.2.840.113549.1.1.1"), _der_null()),  # rsaEncryption + NULL
        _der_bitstring(_der_seq(_der_int(n), _der_int(e)))      # RSA public key
    )
    name = _der_name(config.CERT_CN)
    validity = _der_seq(_der_utc(not_before), _der_utc(not_after))

    # extensions : basicConstraints(CA), keyUsage, extendedKeyUsage, SAN
    bc_ext = _der_seq(_der_oid("2.5.29.19"),
                      _der(0x04, _der_seq(_der_bool_true())))
    # keyUsage : BIT STRING (encodage DER correct) — digitalSignature +
    # keyEncipherment + keyCertSign (0xA4) : valide à la fois comme racine CA
    # et comme certificat serveur TLS (exigé par OpenSSL 3.x). Pas d'encipherOnly
    # (qui exige keyAgreement et serait atypique).
    ku_ext = _der_seq(_der_oid("2.5.29.15"), _der_bool_true(),
                      _der(0x04, _der_bitstring(b"\xa4")))
    eku_ext = _der_seq(_der_oid("2.5.29.37"),
                       _der(0x04, _der_seq(
                           _der_oid("1.3.6.1.5.5.7.3.1"),   # serverAuth
                           _der_oid("1.3.6.1.5.5.7.3.2"))))  # clientAuth
    gnames = b"".join(_der(0x82, s.encode("ascii")) for s in config.CERT_SANS)
    san_ext = _der_seq(_der_oid("2.5.29.17"), _der(0x04, _der_seq(gnames)))

    extensions = _der(0xA3, _der_seq(bc_ext, ku_ext, eku_ext, san_ext))

    alg = _der_seq(_der_oid("1.2.840.113549.1.1.11"), _der_null())  # sha256WithRSA + NULL
    serial = secrets.randbelow(2 ** 64)
    version = _der(0xA0, _der_int(2))  # v3 (0-indexed: 0=v1,1=v2,2=v3)
    tbs = _der_seq(version, _der_int(serial), alg, name, validity,
                   name, spki, extensions)

    digest = hashlib.sha256(tbs).digest()
    sig = _rsa_sign_pkcs1(digest, d, n)
    # signatureValue : BIT STRING contenant les octets bruts de la signature
    # (PAS un DER INTEGER encapsulé — c'est ce que certutil/openssl attendent).
    k = (n.bit_length() + 7) // 8
    cert_der = _der_seq(tbs, alg, _der_bitstring(sig.to_bytes(k, "big")))

    # clé privée PKCS#1
    pkcs1 = _der_seq(_der_int(0), _der_int(n), _der_int(e), _der_int(d),
                     _der_int(p), _der_int(q), _der_int(dp), _der_int(dq),
                     _der_int(qinv))
    return cert_der, pkcs1

def _pem(tag, der_bytes):
    b64 = base64.b64encode(der_bytes).decode("ascii")
    lines = [b64[i:i + 64] for i in range(0, len(b64), 64)]
    return (f"-----BEGIN {tag}-----\n" + "\n".join(lines) + "\n"
            + f"-----END {tag}-----\n")