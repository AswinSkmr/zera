import pytest
from cryptography.exceptions import InvalidTag

from app.crypto import decrypt, encrypt


def test_round_trip():
    blob = encrypt("Test Patient", "users.full_name:1")
    assert b"Test Patient" not in blob
    assert decrypt(blob, "users.full_name:1") == "Test Patient"


def test_wrong_row_is_rejected():
    blob = encrypt("Test Patient", "users.full_name:1")
    with pytest.raises(InvalidTag):
        decrypt(blob, "users.full_name:2")