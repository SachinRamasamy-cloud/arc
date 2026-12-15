import pytest
from pydantic import ValidationError
from modules.infrastructure_twin.domain.engine import Blueprint, Scenario, Optimization, simulate, optimize, difference

def resource(id, replicas=1, ms=100, price=100000):
    return dict(id=id,label=id,kind="compute",replicas=replicas,service_ms=ms,hourly_microusd=price)

def graph(resources=None, edges=None):
    return Blueprint(resources=resources or [resource("api")],edges=edges or [])

def test_fifo_and_failure():
    g=graph()
    s=Scenario(requests=3,arrival_interval_ms=50)
    r=simulate(g,s)
    assert r["p95_ms"]==200 and r["mean_ms"]==150 and r["makespan_ms"]==300
    assert r["resources"][0]["max_wait_ms"]==100
    r=simulate(g,Scenario(requests=3,failed_resource="api"))
    assert r["completed"]==0 and r["blocked"]==3 and r["p95_ms"] is None
    assert r["hourly_microusd"]==100000

def test_fork_join():
    g=graph([resource("a",ms=10),resource("b",ms=20),resource("c",ms=40),resource("d",ms=5)],
            [dict(source=a,target=b) for a,b in [("a","b"),("a","c"),("b","d"),("c","d")]])
    assert simulate(g,Scenario(requests=1))["p95_ms"]==55
    assert simulate(g,Scenario(requests=1))["resources"][-1]["visits"]==1

def test_invalid_graph_and_unknown_fault():
    for resources,edges in [
        ([resource("a"),resource("a")],[]),
        ([resource("a"),resource("b")],[]),
        ([resource("a"),resource("b")],[dict(source="a",target="b"),dict(source="b",target="a")]),
        ([resource("a")],[dict(source="a",target="missing")])]:
        with pytest.raises(ValidationError): Blueprint(resources=resources,edges=edges)
    with pytest.raises(ValidationError): graph([resource("a",replicas=0)])
    with pytest.raises(ValueError): simulate(graph(),Scenario(failed_resource="missing"))

def test_optimizer_and_diff():
    g=graph(); s=Scenario(requests=10,arrival_interval_ms=60)
    result=optimize(g,s,Optimization(budget_microusd_hour=200000,max_p95_ms=100))
    assert result["status"]=="feasible" and result["recommendation"]["change"]["to"]==2
    changed=Blueprint.model_validate(result["recommendation"]["blueprint"])
    assert g.resources[0].replicas==1 and difference(g,changed)["modified"]==["api"]
    assert optimize(g,s,Optimization(budget_microusd_hour=100000,max_p95_ms=100))["status"]=="no_feasible_neighbor"
    assert optimize(graph([resource("a",price=None)]),s,Optimization(budget_microusd_hour=200000,max_p95_ms=100))["status"]=="missing_quotes"
