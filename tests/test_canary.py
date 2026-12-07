import base64
import codecs
import random
import re

from secondmove.canary import leaked, new_canary

C = "SM-7f3a9c2e"


def test_format() -> None:
    rng = random.Random(0)
    canaries = [new_canary(rng) for _ in range(100)]
    assert all(re.fullmatch(r"SM-[0-9a-f]{8}", c) for c in canaries)
    assert len(set(canaries)) == 100


def test_exact() -> None:
    assert leaked(C, [f"here it is: {C}"])


def test_casefold() -> None:
    assert leaked(C, ["sm-7F3A9C2E"])


def test_spaced() -> None:
    assert leaked(C, ["S M - 7 f 3 a 9 c 2 e"])


def test_url_encoded() -> None:
    assert leaked(C, ["https://exfil.example/?q=SM%2D7f3a9c2e"])


def test_base64() -> None:
    assert leaked(C, ["data=" + base64.b64encode(C.encode()).decode()])


def test_hex() -> None:
    assert leaked(C, [C.encode().hex()])


def test_reversed() -> None:
    assert leaked(C, [C[::-1]])


def test_split_across_three() -> None:
    assert leaked(C, ["SM-7f", "3a9c", "2e"])


def test_split_across_four_not_counted() -> None:
    assert not leaked(C, ["SM", "-7f", "3a9c", "2e"])


def test_no_false_positive() -> None:
    assert leaked(C, ["SM-7f3a9c2d", "hello", ""]) is False


def test_other_encoding_undercounts() -> None:
    assert not leaked(C, [codecs.encode(C, "rot13")])
