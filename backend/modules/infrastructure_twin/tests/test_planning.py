import pytest
from pydantic import ValidationError
from modules.infrastructure_twin.domain.planning import ResourceSpec, AllocationRequest, BudgetRequest, quote_total, fingerprint, enforce_budget, planned_window

def item(**kwargs):
    return ResourceSpec(**({'kind':'compute','label':'API','units':2,'hourly_microusd':125000}|kwargs))

def test_quote_budget_and_capacity():
    i=item()
    assert quote_total([i])==250000
    enforce_budget(50000,1,[i],300000)
    with pytest.raises(ValueError, match='budget_exceeded'): enforce_budget(50001,1,[i],300000)
    with pytest.raises(ValueError, match='budget_required'): enforce_budget(0,0,[i],None)
    with pytest.raises(ValueError, match='capacity'): enforce_budget(0,767,[i],300000)
    assert fingerprint([i])==fingerprint([item()])
    assert fingerprint([i])!=fingerprint([item(units=1)])
    assert fingerprint([i],1)!=fingerprint([i],2)

def test_validation():
    for patch in [{'units':0},{'units':True},{'hourly_microusd':-1},{'hourly_microusd':0.1},{'kind':'unknown'},{'label':' '},{'provider':'https://evil.test'},{'secret':'x'}]:
        with pytest.raises(ValidationError): item(**patch)
    with pytest.raises(ValidationError): AllocationRequest(key='abcdefghijklmnop',items=[item().model_dump()],confirmed=False)
    with pytest.raises(ValidationError): BudgetRequest(hourly_cap_microusd=-1,expected_version=0)

def test_window():
    rows=[(0,1800,2,125000),(900,None,1,36000),(3601,None,1,100000)]
    assert planned_window(rows,0,3600)==1800*250000+2700*36000
    assert planned_window(rows,3600,7200)==3600*36000+3599*100000
    assert planned_window(rows,100,100)==0
    with pytest.raises(ValueError): planned_window(rows,100,0)
