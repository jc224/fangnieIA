import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

GUINEA_PREFIX = "+224"


def normalize_phone(value: object) -> object:
    if not isinstance(value, str):
        return value
    digits = re.sub(r"[\s.\-()]", "", value)
    if re.fullmatch(r"\d{9}", digits):
        return GUINEA_PREFIX + digits
    return digits


Phone = Annotated[
    str,
    BeforeValidator(normalize_phone),
    StringConstraints(pattern=r"^\+[1-9][0-9]{7,14}$"),
]


class CodeRequest(BaseModel):
    phone: Phone


class CodeVerification(BaseModel):
    phone: Phone
    code: str = Field(pattern=r"^[0-9]{6}$")


class Me(BaseModel):
    user_id: UUID
    user_name: str
    phone: str
    is_superadmin: bool
    tenant_id: UUID
    tenant_name: str
    role: Literal["owner", "member"]
    csrf_token: str
