"""Short-code generation via base62 encoding of an auto-incrementing ID.

WHY BASE62-OF-AUTOINCREMENT (the design decision):
    We take the database's monotonically increasing primary key and base62-encode
    it. Because the ID is globally unique by construction, the resulting code is
    unique too — there is never a collision, so there is never a retry loop and
    never a second round-trip to the database to check "is this code taken?".
    Codes are also the shortest possible for a given ID count (dense encoding).

    Trade-off: sequential IDs make codes *enumerable* (code N+1 follows code N),
    which leaks approximate creation order and total volume, and lets someone
    walk the keyspace. We mitigate by offsetting the counter (BASE62_OFFSET) so
    codes don't start at "0"/"1", but this is NOT unguessable. If unguessability
    matters, encode `id XOR secret` or run the ID through a keyed permutation
    (e.g. Feistel/`optimus`) before encoding — still collision-free, no lookups.

THE ALTERNATIVE (random hash + collision retry), shown for discussion:

    import secrets
    def random_code(length: int = 7) -> str:
        return "".join(secrets.choice(ALPHABET) for _ in range(length))

    # Usage would be a loop:
    #   for _ in range(MAX_RETRIES):
    #       code = random_code()
    #       if not await exists_in_db(code):   # <-- extra DB round-trip each try
    #           return code
    #   raise RuntimeError("could not allocate a unique code")
    #
    # Pros: codes are unguessable and reveal nothing about volume/order.
    # Cons: every create needs at least one existence check (an extra DB/Redis
    #       hit), and as the keyspace fills the birthday-paradox collision rate
    #       climbs, adding retries and tail latency. You must also handle the
    #       insert-time unique-constraint race even after the check passes.
    #
    # We prefer base62(id) here because this project's headline concern is
    # correctness-under-concurrency and clean throughput; the counter approach is
    # collision-free with zero pre-insert lookups. For a URL shortener where link
    # enumeration is a real threat, the keyed-permutation variant above gives the
    # best of both.
"""

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BASE = len(ALPHABET)  # 62
_INDEX = {char: i for i, char in enumerate(ALPHABET)}

# Offset applied to the raw DB id before encoding so the first links don't get
# trivially short codes like "0" or "1". Purely cosmetic / mild obfuscation.
BASE62_OFFSET = 1_000_000


def encode(number: int) -> str:
    """Encode a non-negative integer to a base62 string."""
    if number < 0:
        raise ValueError("cannot encode a negative number")
    if number == 0:
        return ALPHABET[0]
    digits: list[str] = []
    while number > 0:
        number, rem = divmod(number, BASE)
        digits.append(ALPHABET[rem])
    return "".join(reversed(digits))


def decode(code: str) -> int:
    """Decode a base62 string back to its integer value."""
    if not code:
        raise ValueError("cannot decode an empty string")
    number = 0
    for char in code:
        if char not in _INDEX:
            raise ValueError(f"invalid base62 character: {char!r}")
        number = number * BASE + _INDEX[char]
    return number


def code_for_id(db_id: int) -> str:
    """Map a database primary key to its public short code (with offset)."""
    return encode(db_id + BASE62_OFFSET)
