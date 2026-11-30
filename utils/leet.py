"""LEET encoding shared with Challenge-DNSMaster so flags look like the challenge's.

`leet_encode(key, plain, userid)` maps each character of `plain` to a variant picked
by the XTEA-encrypted user id, then appends the remaining hex value. Same key and
user id therefore always produce the same flag.
"""

DELTA = 0x9E3779B9

LEET_TABLE: dict[str, str] = {
    "0": "0O",
    "1": "1lI",
    "2": "2Z",
    "3": "3",
    "4": "4A",
    "5": "5S",
    "6": "6b",
    "7": "7",
    "8": "8B",
    "9": "9",
    "a": "aA@4",
    "b": "bB6",
    "c": "cC",
    "d": "dD",
    "e": "eE3",
    "f": "fF",
    "g": "gG",
    "h": "hH",
    "i": "iI1l",
    "j": "jJ",
    "k": "kK",
    "l": "lL1I",
    "m": "mM",
    "n": "nN",
    "o": "oO0",
    "p": "pP",
    "q": "qQ",
    "r": "rR",
    "s": "sS5",
    "t": "tT",
    "u": "uU",
    "v": "vV",
    "w": "wW",
    "x": "xX",
    "y": "yY",
    "z": "zZ2",
    "A": "Aa@4",
    "B": "Bb8",
    "C": "Cc",
    "D": "Dd",
    "E": "Ee3",
    "F": "Ff",
    "G": "Gg",
    "H": "Hh",
    "I": "Ii1l",
    "J": "Jj",
    "K": "Kk",
    "L": "Ll1I",
    "M": "Mm",
    "N": "Nn",
    "O": "Oo0",
    "P": "Pp",
    "Q": "Qq",
    "R": "Rr",
    "S": "Ss5",
    "T": "Tt",
    "U": "Uu",
    "V": "Vv",
    "W": "Ww",
    "X": "Xx",
    "Y": "Yy",
    "Z": "Zz2",
    "_": "_-",
    "-": "-_",
    "!": "!1l",
}


def _to_u32(data: bytes) -> list[int]:
    v = [0] * ((len(data) + 3) // 4)
    for i, byte in enumerate(data):
        v[i >> 2] |= byte << ((i & 3) << 3)
    return v


def _to_bytes(v: list[int]) -> bytes:
    out = bytearray(len(v) << 2)
    for i in range(len(out)):
        out[i] = (v[i >> 2] >> ((i & 3) << 3)) & 0xFF
    return bytes(out)


def _fix_key(key: list[int]) -> list[int]:
    fixed = list(key)
    while len(fixed) < 4:
        fixed.append(0)
    return fixed[:4]


def _mx(total: int, y: int, z: int, p: int, e: int, key: list[int]) -> int:
    return (((z >> 5) ^ (y << 2)) + ((y >> 3) ^ (z << 4))) ^ (
        (total ^ y) + (key[(p & 3) ^ e] ^ z)
    )


def _encrypt(v: list[int], key: list[int]) -> list[int]:
    n = len(v) - 1
    if n < 1:
        return list(v)

    k = _fix_key(key)
    z = v[n]
    total = 0
    rounds = 6 + 52 // len(v)

    while rounds > 0:
        total = (total + DELTA) & 0xFFFFFFFF
        e = (total >> 2) & 3
        for p in range(n):
            y = v[p + 1]
            v[p] = (v[p] + _mx(total, y, z, p, e, k)) & 0xFFFFFFFF
            z = v[p]
        y = v[0]
        v[n] = (v[n] + _mx(total, y, z, n, e, k)) & 0xFFFFFFFF
        z = v[n]
        rounds -= 1

    return v


def _encrypt_raw(data: bytes, key: str) -> bytes:
    return _to_bytes(_encrypt(_to_u32(data), _to_u32(key.encode("utf-8"))))


def leet_encode(key: str, plain: str, userid: int) -> str:
    cipher = _encrypt_raw(userid.to_bytes(8, "little"), key)
    value = int.from_bytes(cipher[:8], "little")

    out: list[str] = []
    for ch in plain:
        variants = LEET_TABLE.get(ch)
        if not variants:
            out.append(ch)
            continue
        out.append(variants[value % len(variants)])
        value //= len(variants)

    out.append(f"{value:x}")
    return "".join(out)


def encode_flag(template, key, user_id):
    """Apply LEET to the body of a `flag{...}` template, keeping the prefix."""
    if key and "{" in template and template.endswith("}"):
        prefix, body = template.split("{", 1)
        return f"{prefix}{{{leet_encode(key, body[:-1], user_id)}}}"
    return template
