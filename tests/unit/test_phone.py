import pytest
from pydantic import ValidationError

from app.schemas.auth import CodeRequest


def test_local_number_gets_the_guinea_prefix() -> None:
    assert CodeRequest(phone="620 00-00.01").phone == "+224620000001"


@pytest.mark.parametrize("phone", ["", "12345", "00224620000001", "+224abc"])
def test_invalid_number_is_refused(phone: str) -> None:
    with pytest.raises(ValidationError):
        CodeRequest(phone=phone)
