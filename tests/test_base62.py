"""Unit tests for base62 encode/decode. Pure functions — no services needed."""

import pytest

from app.shortcode import ALPHABET, code_for_id, decode, encode


def test_zero():
    assert encode(0) == "0"
    assert decode("0") == 0


@pytest.mark.parametrize("n", [1, 61, 62, 63, 3843, 1_000_000, 9_999_999_999])
def test_roundtrip(n):
    assert decode(encode(n)) == n


def test_known_values():
    assert encode(61) == "z"
    assert encode(62) == "10"
    assert encode(62 * 62) == "100"


def test_encode_is_dense_and_unique():
    codes = {encode(i) for i in range(5000)}
    assert len(codes) == 5000  # no collisions


def test_negative_rejected():
    with pytest.raises(ValueError):
        encode(-1)


def test_invalid_char_rejected():
    with pytest.raises(ValueError):
        decode("abc$")


def test_empty_rejected():
    with pytest.raises(ValueError):
        decode("")


def test_alphabet_is_62_unique_chars():
    assert len(ALPHABET) == 62
    assert len(set(ALPHABET)) == 62


def test_code_for_id_applies_offset():
    # Offset means small ids don't produce 1-char codes.
    assert len(code_for_id(1)) >= 3
    # Still a bijection over ids.
    assert code_for_id(1) != code_for_id(2)
