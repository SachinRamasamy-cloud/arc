"""Planning-only allocation rules. Monetary values are integer USD microdollars."""
import hashlib
import json
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Kind = Literal['compute','gpu','database','cache','object-storage','load-balancer','worker','application','network']
MAX_HOURLY = 100_000_000_000
MAX_ACTIVE_UNITS = 768
MAX_BATCHES = 1000

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

class ResourceSpec(Strict):
    kind: Kind
    label: str = Field(min_length=1, max_length=80, pattern=r'^[^\s].*[^\s]$|^\S$')
    units: int = Field(ge=1, le=32)
    hourly_microusd: int = Field(ge=0, le=100_000_000)
    provider: str = Field(default='unassigned', max_length=80, pattern=r'^[a-zA-Z0-9][a-zA-Z0-9 ._-]*$')
    region: str = Field(default='unassigned', max_length=80, pattern=r'^[a-zA-Z0-9][a-zA-Z0-9 ._-]*$')
    profile: str = Field(default='unspecified', max_length=120, pattern=r'^[a-zA-Z0-9][a-zA-Z0-9 ._:+/-]*$')

class AllocationRequest(Strict):
    key: str = Field(min_length=16,max_length=80,pattern=r'^[a-zA-Z0-9_-]+$')
    items: list[ResourceSpec] = Field(min_length=1,max_length=24)
    confirmed: Literal[True]

class BlueprintAllocationRequest(Strict):
    key: str = Field(min_length=16,max_length=80,pattern=r'^[a-zA-Z0-9_-]+$')
    revision: int = Field(ge=1,le=100)
    confirmed: Literal[True]

class BudgetRequest(Strict):
    hourly_cap_microusd: int = Field(ge=0,le=MAX_HOURLY)
    expected_version: int = Field(ge=0,le=2_000_000_000)

def quote_total(items):
    return sum(item.units*item.hourly_microusd for item in items)

def fingerprint(items, blueprint_revision=None):
    payload={'items':[i.model_dump() for i in items], 'blueprint_revision':blueprint_revision}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def enforce_budget(active_hourly, active_units, items, cap):
    if cap is None:
        raise ValueError('budget_required')
    if active_units+sum(i.units for i in items)>MAX_ACTIVE_UNITS:
        raise ValueError('capacity')
    if active_hourly+quote_total(items)>cap:
        raise ValueError('budget_exceeded')

def planned_window(rows, start, end):
    """Exact aggregate in microdollar-seconds; round only on presentation.
    Each row is (created_at, released_at, units, hourly_microusd). No usage claim.
    """
    if end < start:
        raise ValueError('invalid window')
    return sum(max(0,min(end,released if released is not None else end)-max(start,created))*units*rate
               for created,released,units,rate in rows)
