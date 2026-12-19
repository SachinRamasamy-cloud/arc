"""Transactional reservations against a planning cap. Never debit a wallet."""
from sqlalchemy import select, update, func
from foundation.clock import now
from foundation.errors.public import PublicError
from modules.projects.public import Project
from modules.infrastructure_twin.infrastructure.persistence.allocations import InfrastructureBudget, AllocationBatch, AllocationItem
from modules.infrastructure_twin.domain.planning import MAX_BATCHES, fingerprint, enforce_budget, planned_window

def scoped(model, project, environment):
    return select(model).where(model.workspace_id==project.workspace_id,
        model.project_id==project.id,model.environment==environment)

def lock_project(db, project):
    locked=db.execute(update(Project).where(Project.id==project.id,
        Project.workspace_id==project.workspace_id,Project.archived.is_(False)).values(name=Project.name))
    if locked.rowcount!=1:
        raise PublicError('CONFLICT')

def budget_row(db, project, environment):
    return db.scalar(scoped(InfrastructureBudget,project,environment))

def line_query(project, environment):
    return select(AllocationItem,AllocationBatch).join(AllocationBatch,AllocationItem.batch_id==AllocationBatch.id).where(
        AllocationBatch.workspace_id==project.workspace_id,AllocationBatch.project_id==project.id,
        AllocationBatch.environment==environment)

def active_totals(db, project, environment):
    hourly,units=db.execute(select(func.coalesce(func.sum(AllocationItem.units*AllocationItem.hourly_microusd),0),
        func.coalesce(func.sum(AllocationItem.units),0)).join(AllocationBatch,AllocationItem.batch_id==AllocationBatch.id).where(
        AllocationBatch.workspace_id==project.workspace_id,AllocationBatch.project_id==project.id,
        AllocationBatch.environment==environment,AllocationItem.released_at.is_(None))).one()
    return int(hourly),int(units)

def budget_view(row):
    return {'hourly_cap_microusd':row.hourly_cap_microusd if row else None,'version':row.version if row else 0}

def set_budget(db,project,environment,body):
    lock_project(db,project)
    row=budget_row(db,project,environment)
    if body.expected_version!=(row.version if row else 0):
        raise PublicError('CONFLICT')
    hourly,_=active_totals(db,project,environment)
    if body.hourly_cap_microusd<hourly:
        raise PublicError('BUDGET_EXCEEDED')
    if row is None:
        row=InfrastructureBudget(workspace_id=project.workspace_id,project_id=project.id,
            environment=environment,hourly_cap_microusd=body.hourly_cap_microusd,version=1)
        db.add(row)
    else:
        row.hourly_cap_microusd=body.hourly_cap_microusd
        row.version+=1
        row.updated_at=now()
    db.flush()
    return budget_view(row)

def line_view(item,batch):
    return {'id':item.id,'batch_id':batch.id,'kind':item.kind,'spec':item.spec,
        'units':item.units,'hourly_microusd':item.hourly_microusd,'quote_source':'blueprint_quote' if batch.blueprint_revision is not None else 'user_entered',
        'quote_version':batch.fingerprint,'blueprint_revision':batch.blueprint_revision,
        'created_at':batch.created_at,'released_at':item.released_at,
        'state':'released' if item.released_at is not None else 'reserved',
        'provisioning_state':'not_provisioned','billable':False}

def batch_view(db,batch):
    lines=db.scalars(select(AllocationItem).where(AllocationItem.batch_id==batch.id).order_by(AllocationItem.ordinal)).all()
    return {'id':batch.id,'items':[line_view(item,batch) for item in lines],'provider_actions':False}

def allocate(db,project,environment,key,items,blueprint_revision=None):
    lock_project(db,project)
    digest=fingerprint(items,blueprint_revision)
    prior=db.scalar(scoped(AllocationBatch,project,environment).where(AllocationBatch.request_key==key))
    if prior:
        if prior.fingerprint!=digest:
            raise PublicError('CONFLICT')
        return batch_view(db,prior),False
    count=db.scalar(select(func.count()).select_from(scoped(AllocationBatch,project,environment).subquery()))
    if count>=MAX_BATCHES:
        raise PublicError('POLICY_LIMIT')
    if blueprint_revision is not None:
        existing=db.scalar(scoped(AllocationBatch,project,environment).where(
            AllocationBatch.blueprint_revision==blueprint_revision).join(AllocationItem,AllocationItem.batch_id==AllocationBatch.id)
            .where(AllocationItem.released_at.is_(None)).limit(1))
        if existing:
            raise PublicError('CONFLICT')
    cap=budget_row(db,project,environment)
    hourly,units=active_totals(db,project,environment)
    try:
        enforce_budget(hourly,units,items,cap.hourly_cap_microusd if cap else None)
    except ValueError as exc:
        raise PublicError({'budget_required':'BUDGET_EXCEEDED','budget_exceeded':'BUDGET_EXCEEDED','capacity':'POLICY_LIMIT'}[str(exc)]) from None
    batch=AllocationBatch(workspace_id=project.workspace_id,project_id=project.id,environment=environment,
        request_key=key,fingerprint=digest,blueprint_revision=blueprint_revision)
    db.add(batch);db.flush()
    for ordinal,item in enumerate(items):
        db.add(AllocationItem(batch_id=batch.id,ordinal=ordinal,kind=item.kind,spec=item.model_dump(),
            units=item.units,hourly_microusd=item.hourly_microusd))
    db.flush()
    return batch_view(db,batch),True

def release(db,project,environment,item_id):
    lock_project(db,project)
    pair=db.execute(line_query(project,environment).where(AllocationItem.id==item_id)).one_or_none()
    if pair is None:
        raise PublicError('NOT_FOUND')
    item,batch=pair
    changed=item.released_at is None
    if changed:
        item.released_at=max(now(),batch.created_at)
        db.flush()
    return line_view(item,batch),changed

def inventory(db,project,environment,limit=100,offset=0,kind=None,active_only=False):
    q=line_query(project,environment)
    if kind:
        q=q.where(AllocationItem.kind==kind)
    if active_only:
        q=q.where(AllocationItem.released_at.is_(None))
    rows=db.execute(q.order_by(AllocationBatch.created_at.desc(),AllocationItem.id.desc()).offset(offset).limit(limit+1)).all()
    return {'items':[line_view(i,b) for i,b in rows[:limit]],'next_offset':offset+limit if len(rows)>limit else None}

def forecast(db,project,environment,at,hours=24):
    hourly,units=active_totals(db,project,environment)
    cap=budget_view(budget_row(db,project,environment))
    end=at-at%3600+3600
    start=end-hours*3600
    rows=db.execute(line_query(project,environment).where(AllocationBatch.created_at<=at,
        (AllocationItem.released_at.is_(None))|(AllocationItem.released_at>start))).all()
    intervals=[(batch.created_at,item.released_at,item.units,item.hourly_microusd) for item,batch in rows]
    # Integer microdollar-seconds avoid rounding independently per resource.
    buckets=[{'start':t,'end':t+3600,'partial':t+3600>at,
              'planned_microusd_seconds':planned_window(intervals,t,min(at,t+3600))}
             for t in range(start,end,3600)]
    return {'budget':cap,'active_units':units,'reserved_hourly_microusd':hourly,
        'continuous_30day_microusd':hourly*720,'actual_arc_infrastructure_charge_microusd':0,
        'provider_spend':None,'currency':'USD','basis':'planning_quotes','as_of':at,
        'planned_exposure_microusd_seconds':str(sum(b['planned_microusd_seconds'] for b in buckets)),
        'buckets':buckets}
