import pytest

from libreflow.typer import needs_leading_space


@pytest.mark.parametrize("text, expected", [
    ("Next sentence.", True),
    ("and then", True),
    (", and then", False),
    (". Done", False),
    ("?", False),
    ("। পরের বাক্য", False),
    ("", False),
])
def test_space_when_continuing(text, expected):
    assert needs_leading_space(True, text) is expected


def test_no_space_for_a_fresh_dictation():
    assert needs_leading_space(False, "Hello there.") is False
