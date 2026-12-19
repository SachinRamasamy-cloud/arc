"""Customer-only allocation workflow. No external calls, usage events or payment writes."""
from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy import select
from foundation.clock import now
from foundation.database.dependencies import db_session
from foundation.errors.public import PublicError
from modules.authorization.public import actor, project_access
from modules.audit.application.use_cases import audit
from modules.infrastructure_twin.public import BlueprintRevision
from modules.infrastructure_twin.domain.engine import Blueprint
from modules.infrastructure_twin.domain.planning import (
    Kind, ResourceSpec, AllocationRequest, BlueprintAllocationRequest, BudgetRequest)
from modules.infrastructure_twin.application import allocations as service

router = APIRouter(prefix='/api/console/v1',tags=['infrastructure-allocations'])

def scope(pid,environment,request,db,permission='read',write=False):
    if environment not in ('test','live'):
        raise PublicError('INVALID_INPUT')
    user=actor(request,db)
    project,_,_=project_access(db,pid,user,permission)
    if write:
        # Reservation and budget changes need both build and finance rights.
        project_access(db,pid,user,'build')
        project_access(db,pid,user,'finance')
        request.app.state.limiter.check([('infra:mutate:'+project.workspace_id,30)])
    return user,project

@router.get('/projects/{pid}/infrastructure/allocations')
def list_allocations(pid:str, request:Request, environment:str='test',
                     limit:int=Query(50,ge=1,le=100), offset:int=Query(0,ge=0,le=24000),
                     kind:Kind|None=None, active_only:bool=False, db=Depends(db_session)):
    _,project=scope(pid,environment,request,db)
    return service.inventory(db,project,environment,limit,offset,kind,active_only)

@router.get('/projects/{pid}/infrastructure/forecast')
def cost_forecast(pid:str, request:Request, environment:str='test',
                  hours:int=Query(24,ge=1,le=168),db=Depends(db_session)):
    _,project=scope(pid,environment,request,db,'finance')
    return service.forecast(db,project,environment,now(),hours)

@router.put('/projects/{pid}/infrastructure/budget')
def update_budget(pid:str,body:BudgetRequest,request:Request,environment:str='test',db=Depends(db_session)):
    user,project=scope(pid,environment,request,db,'finance',True)
    result=service.set_budget(db,project,environment,body)
    audit(db,user.id,'infrastructure.planning_budget_updated',pid,project.workspace_id,reason=str(result['version']))
    db.commit()
    return result

@router.post('/projects/{pid}/infrastructure/allocations',status_code=201)
def create_allocation(pid:str,body:AllocationRequest,request:Request,environment:str='test',db=Depends(db_session)):
    user,project=scope(pid,environment,request,db,'build',True)
    result,created=service.allocate(db,project,environment,body.key,body.items)
    if created:
        audit(db,user.id,'infrastructure.allocation_reserved',result['id'],project.workspace_id)
    db.commit()
    return result

@router.post('/projects/{pid}/infrastructure/allocations/from-blueprint',status_code=201)
def allocate_blueprint(pid:str,body:BlueprintAllocationRequest,request:Request,environment:str='test',db=Depends(db_session)):
    user,project=scope(pid,environment,request,db,'build',True)
    row=db.scalar(select(BlueprintRevision).where(
        BlueprintRevision.workspace_id==project.workspace_id,BlueprintRevision.project_id==pid,
        BlueprintRevision.environment==environment,BlueprintRevision.revision==body.revision))
    if row is None:
        raise PublicError('NOT_FOUND')
    graph=Blueprint.model_validate(row.graph)
    if any(r.hourly_microusd is None for r in graph.resources):
        raise PublicError('INVALID_INPUT',fields=[{'field':'graph','message':'Enter a quote for every resource and save a new blueprint revision.'}])
    # A blueprint is an estimate, not a provider-ready specification.
    try:
        items=[ResourceSpec(kind=r.kind,label=r.label,units=r.replicas,hourly_microusd=r.hourly_microusd,
            profile='blueprint '+r.id) for r in graph.resources]
    except ValueError:
        raise PublicError('INVALID_INPUT') from None
    result,created=service.allocate(db,project,environment,body.key,items,body.revision)
    if created:
        audit(db,user.id,'infrastructure.blueprint_reserved',result['id'],project.workspace_id,reason=str(body.revision))
    db.commit()
    return result

@router.post('/projects/{pid}/infrastructure/allocations/{item_id}/release')
def release_allocation(pid:str,item_id:str,request:Request,environment:str='test',db=Depends(db_session)):
    user,project=scope(pid,environment,request,db,'build',True)
    result,changed=service.release(db,project,environment,item_id)
    if changed:
        audit(db,user.id,'infrastructure.allocation_released',item_id,project.workspace_id)
    db.commit()
    return result
