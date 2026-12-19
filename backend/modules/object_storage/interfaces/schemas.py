from typing import Literal
from pydantic import Field, field_validator
from foundation.http.schemas import Body

class BucketCreate(Body):
    name: str = Field(min_length=3, max_length=63, pattern=r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")

class KeyCreate(Body):
    label: str = Field(min_length=1, max_length=80)
    permission: Literal["read", "read_write"] = "read_write"

class ConfirmDelete(Body):
    name: str = Field(min_length=3, max_length=63)

class ObjectDelete(Body):
    key: str = Field(min_length=1, max_length=1024)
    confirmed: Literal[True]

class ReviewedDay(Body):
    day: int = Field(strict=True, ge=0)
    byte_seconds: str = Field(pattern=r"^(0|[1-9][0-9]{0,37})$")
    class_a: int = Field(strict=True, ge=0, le=2**53-1)
    class_b: int = Field(strict=True, ge=0, le=2**53-1)
    evidence: str = Field(min_length=8, max_length=160)
    confirmed: Literal[True]

    @field_validator("day")
    @classmethod
    def utc_day(cls, value):
        if value % 86400:
            raise ValueError("UTC day boundary required")
        return value

class BrowserOrigins(Body):
    origins: list[str] = Field(max_length=20)

    @field_validator("origins")
    @classmethod
    def validate_origins(cls, values):
        from urllib.parse import urlsplit
        for value in values:
            try:
                u = urlsplit(value)
                if (len(value) > 255 or u.scheme not in ("http", "https") or not u.hostname
                    or u.username or u.password or u.path or u.query or u.fragment
                    or "*" in value or any(c.isspace() for c in value)):
                    raise ValueError("explicit HTTP(S) origin required")
                _ = u.port
            except ValueError:
                raise ValueError("explicit HTTP(S) origin required") from None
        return list(dict.fromkeys(values))

class ExpiryRule(Body):
    prefix: str = Field(default="", max_length=1024)
    days: int | None = Field(default=None, strict=True, ge=1, le=36500)
    confirmed: Literal[True]
