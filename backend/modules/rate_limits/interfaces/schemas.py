from typing import Literal,Any
from pydantic import BaseModel,EmailStr,Field,ConfigDict,field_validator
from foundation.http.schemas import Body

class Limits(Body):
    rpm:int=Field(ge=1,le=600)
    concurrency:int=Field(ge=1,le=10)
    monthly_cap_milli:int|None=Field(default=None,ge=0,le=10_000_000,description='Deprecated compatibility field')
    monthly_cap_microusd:int|None=Field(default=None,strict=True,ge=0,le=1_000_000_000)
    retention_hours:int=Field(ge=1,le=168)

