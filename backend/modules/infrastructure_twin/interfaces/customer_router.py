"""Customer planning APIs. No provider mutations or billing side effects."""
from fastapi import APIRouter, Depends, Request
from pydantic import Field
from sqlalchemy import select, update
from foundation.database.dependencies import db_session
from foundation.errors.public import PublicError
from modules.authorization.public import actor, project_access
from modules.projects.public import Project
from modules.audit.application.use_cases import audit
from modules.infrastructure_twin.public import BlueprintRevision
from modules.infrastructure_twin.domain.engine import (
    StrictModel, Blueprint, Scenario, Optimization, simulate, optimize, difference
)

router = APIRouter(prefix="/api/console/v1", tags=["infrastructure-twin"])

class SaveBody(StrictModel):
    graph: Blueprint
    expected_revision: int = Field(ge=0, le=100)

class ExperimentBody(StrictModel):
    graph: Blueprint
    scenario: Scenario

class OptimizeBody(ExperimentBody):
    constraints: Optimization

def scope(pid, environment, request, db, permission):
    if environment not in ("test", "live"):
        raise PublicError("INVALID_INPUT")
    user = actor(request, db)
    project, _, _ = project_access(db, pid, user, permission)
    return user, project

def query(project, environment):
    return select(BlueprintRevision).where(
        BlueprintRevision.workspace_id==project.workspace_id,
        BlueprintRevision.project_id==project.id,
        BlueprintRevision.environment==environment)

def view(row):
    return {"revision":row.revision,"graph":row.graph,"created_at":row.created_at}

@router.get("/projects/{pid}/infrastructure/blueprints")
def list_blueprints(pid:str, request:Request, environment:str="test", db=Depends(db_session)):
    _, project = scope(pid,environment,request,db,"read")
    rows = db.scalars(query(project,environment).order_by(BlueprintRevision.revision.desc()).limit(100)).all()
    return {"items":[view(r) for r in rows]}

@router.post("/projects/{pid}/infrastructure/blueprints", status_code=201)
def save_blueprint(pid:str, body:SaveBody, request:Request, environment:str="test", db=Depends(db_session)):
    user, project = scope(pid,environment,request,db,"build")
    request.app.state.limiter.check([("twin:save:"+project.workspace_id,20)])
    # Serialize revision creation per project in both PostgreSQL and SQLite.
    locked = db.execute(update(Project).where(Project.id==pid,Project.workspace_id==project.workspace_id,
                       Project.archived.is_(False)).values(name=Project.name))
    if locked.rowcount != 1:
        raise PublicError("CONFLICT")
    previous = db.scalar(query(project,environment).order_by(BlueprintRevision.revision.desc()).limit(1))
    current = previous.revision if previous else 0
    if current != body.expected_revision:
        raise PublicError("STALE_DRAFT")
    if current >= 100:
        raise PublicError("POLICY_LIMIT")
    row = BlueprintRevision(workspace_id=project.workspace_id,project_id=pid,
        environment=environment,revision=current+1,graph=body.graph.model_dump())
    db.add(row); db.flush()
    changes = difference(Blueprint.model_validate(previous.graph),body.graph) if previous else None
    audit(db,user.id,"infrastructure.blueprint_saved",row.id,project.workspace_id,reason=str(row.revision))
    db.commit()
    return {**view(row),"changes":changes}

@router.post("/projects/{pid}/infrastructure/simulate")
def run_simulation(pid:str, body:ExperimentBody, request:Request, environment:str="test", db=Depends(db_session)):
    _, project = scope(pid,environment,request,db,"build")
    request.app.state.limiter.check([("twin:experiment:"+project.workspace_id,10)])
    try:
        return simulate(body.graph,body.scenario)
    except ValueError:
        raise PublicError("INVALID_INPUT")

@router.post("/projects/{pid}/infrastructure/optimize")
def run_optimization(pid:str, body:OptimizeBody, request:Request, environment:str="test", db=Depends(db_session)):
    _, project = scope(pid,environment,request,db,"build")
    request.app.state.limiter.check([("twin:experiment:"+project.workspace_id,10),("twin:optimize:"+project.workspace_id,2)])
    if body.scenario.requests>500:
        raise PublicError("POLICY_LIMIT")
    try:
        return optimize(body.graph,body.scenario,body.constraints)
    except ValueError:
        raise PublicError("INVALID_INPUT")
