"""Deterministic discrete-event planning model, never a provider controller."""
from collections import defaultdict
from copy import deepcopy
import heapq
import math
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Literal

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Resource(StrictModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")
    label: str = Field(min_length=1, max_length=80)
    kind: Literal["compute", "gpu", "database", "cache", "object-storage", "load-balancer", "worker"]
    replicas: int = Field(ge=1, le=32)
    service_ms: int = Field(ge=1, le=60000)
    hourly_microusd: int | None = Field(default=None, ge=0, le=100000000)
    x: int = Field(default=0, ge=-10000, le=10000)
    y: int = Field(default=0, ge=-10000, le=10000)

class Edge(StrictModel):
    source: str = Field(max_length=40)
    target: str = Field(max_length=40)

class Blueprint(StrictModel):
    resources: list[Resource] = Field(min_length=1, max_length=24)
    edges: list[Edge] = Field(max_length=128)

    @model_validator(mode="after")
    def validate_graph(self):
        ids = {r.id for r in self.resources}
        if len(ids) != len(self.resources):
            raise ValueError("Resource IDs must be unique")
        pairs = {(e.source, e.target) for e in self.edges}
        if len(pairs) != len(self.edges) or any(a not in ids or b not in ids or a == b for a,b in pairs):
            raise ValueError("Invalid or duplicate dependency")
        order, roots, _, _ = topology(self)
        if len(order) != len(ids) or len(roots) != 1:
            raise ValueError("A blueprint needs one entry and an acyclic connected graph")
        return self

class Scenario(StrictModel):
    requests: int = Field(default=200, ge=1, le=1000)
    arrival_interval_ms: int = Field(default=50, ge=1, le=60000)
    failed_resource: str | None = Field(default=None, max_length=40)
    lost_replicas: int = Field(default=1, ge=1, le=32)

class Optimization(StrictModel):
    budget_microusd_hour: int = Field(ge=0, le=100000000000)
    max_p95_ms: int = Field(ge=1, le=3600000)

def topology(graph):
    children, parents = defaultdict(list), defaultdict(list)
    for e in graph.edges:
        children[e.source].append(e.target)
        parents[e.target].append(e.source)
    counts = {r.id: len(parents[r.id]) for r in graph.resources}
    roots = sorted(k for k,v in counts.items() if v == 0)
    queue = roots[:]
    order = []
    while queue:
        k = heapq.heappop(queue)
        order.append(k)
        for child in sorted(children[k]):
            counts[child] -= 1
            if counts[child] == 0:
                heapq.heappush(queue, child)
    return order, roots, children, parents

def hourly_cost(graph):
    if any(r.hourly_microusd is None for r in graph.resources):
        return None
    return sum(r.replicas * r.hourly_microusd for r in graph.resources)

def simulate(graph: Blueprint, scenario: Scenario):
    """Every request visits every DAG node once. Fan-out joins wait for all parents.
    FIFO resource queues, fixed service times, evenly spaced arrivals; loss lasts
    the entire experiment. No retry, network latency or provider availability claim.
    """
    order, roots, children, parents = topology(graph)
    resources = {r.id:r for r in graph.resources}
    if scenario.failed_resource is not None and scenario.failed_resource not in resources:
        raise ValueError("Unknown failed resource")
    capacity = {r.id:max(0, r.replicas-(scenario.lost_replicas if r.id==scenario.failed_resource else 0)) for r in graph.resources}
    stats = {k:{"resource":k,"healthy_replicas":n,"visits":0,"wait_ms":0,"max_wait_ms":0,"busy_ms":0} for k,n in capacity.items()}
    cost = hourly_cost(graph)
    if not all(capacity.values()):
        return dict(model="deterministic-dag-v1",requests=scenario.requests,completed=0,
                    blocked=scenario.requests,p95_ms=None,mean_ms=None,makespan_ms=0,
                    hourly_microusd=cost,resources=list(stats.values()))
    servers = {k:[0]*n for k,n in capacity.items()}
    events = [(i*scenario.arrival_interval_ms,i,roots[0]) for i in range(scenario.requests)]
    heapq.heapify(events)
    joins = {}
    finishes = [0]*scenario.requests
    while events:
        ready, job, k = heapq.heappop(events)
        free = heapq.heappop(servers[k])
        start = max(free,ready)
        end = start + resources[k].service_ms
        heapq.heappush(servers[k],end)
        s = stats[k]; wait = start-ready
        s["visits"] += 1; s["wait_ms"] += wait
        s["max_wait_ms"] = max(s["max_wait_ms"],wait)
        s["busy_ms"] += resources[k].service_ms
        finishes[job] = max(finishes[job],end)
        for child in children[k]:
            count,last = joins.get((job,child),(0,0))
            count += 1; last = max(last,end)
            if count == len(parents[child]):
                joins.pop((job,child),None)
                heapq.heappush(events,(last,job,child))
            else:
                joins[job,child] = (count,last)
    latencies = sorted(end-i*scenario.arrival_interval_ms for i,end in enumerate(finishes))
    makespan = max(finishes)
    for s in stats.values():
        s["utilization"] = round(s["busy_ms"]/(makespan*s["healthy_replicas"]),6)
    return dict(model="deterministic-dag-v1",requests=scenario.requests,completed=scenario.requests,
                blocked=0,p95_ms=latencies[math.ceil(len(latencies)*.95)-1],
                mean_ms=round(sum(latencies)/len(latencies),3),makespan_ms=makespan,
                hourly_microusd=cost,resources=[stats[k] for k in order])

def optimize(graph: Blueprint, scenario: Scenario, constraints: Optimization):
    """Bounded neighborhood search: baseline and +/- one replica per resource.
    Not a global optimizer. Missing quotes fail closed.
    """
    if hourly_cost(graph) is None:
        return {"status":"missing_quotes","evaluated":0,"recommendation":None}
    variants = [(graph,None)]
    for i,r in enumerate(graph.resources):
        for delta in (-1,1):
            if 1 <= r.replicas+delta <= 32:
                candidate = graph.model_copy(deep=True)
                candidate.resources[i].replicas += delta
                variants.append((candidate,{"resource":r.id,"from":r.replicas,"to":r.replicas+delta}))
    feasible = []
    for candidate,change in variants:
        result = simulate(candidate,scenario)
        if result["completed"]==scenario.requests and result["p95_ms"] is not None and result["p95_ms"]<=constraints.max_p95_ms and result["hourly_microusd"]<=constraints.budget_microusd_hour:
            feasible.append((result["hourly_microusd"],result["p95_ms"],change is not None,candidate,change,result))
    if not feasible:
        return {"status":"no_feasible_neighbor","evaluated":len(variants),"recommendation":None}
    _,_,_,candidate,change,result = min(feasible,key=lambda x:x[:3])
    return {"status":"feasible","evaluated":len(variants),"recommendation":{"change":change,"blueprint":candidate.model_dump(),"result":result}}

def difference(before: Blueprint, after: Blueprint):
    old = {r.id:r.model_dump(exclude={"x","y"}) for r in before.resources}
    new = {r.id:r.model_dump(exclude={"x","y"}) for r in after.resources}
    a = {(e.source,e.target) for e in before.edges}
    b = {(e.source,e.target) for e in after.edges}
    return {"added":sorted(new.keys()-old.keys()),"removed":sorted(old.keys()-new.keys()),
            "modified":sorted(k for k in old.keys()&new.keys() if old[k]!=new[k]),
            "edges_added":sorted(b-a),"edges_removed":sorted(a-b),
            "before_hourly_microusd":hourly_cost(before),"after_hourly_microusd":hourly_cost(after)}
