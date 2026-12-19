from typing import Literal,Any
from pydantic import BaseModel,EmailStr,Field,ConfigDict,field_validator
from foundation.http.schemas import Body

class Checkout(Body): kind:Literal['credits','subscription']='credits'


class WalletTopup(Body):
    amount_minor:int=Field(strict=True,ge=1,le=10_000_000)
    currency:Literal['usd']='usd'
