"""rate_limits-owned customer HTTP handlers; no duplicate route implementations."""
from fastapi import APIRouter, Request, Depends
from modules.rate_limits.interfaces.schemas import Limits
from foundation.database.dependencies import db_session
from modules.authorization.public import project_access, actor, project_view
from modules.audit.application.use_cases import audit
from foundation.errors.public import PublicError
from modules.wallets.domain.money import from_microusd

router=APIRouter(prefix='/api/console/v1',tags=['customer'])

@router.get('/projects/{pid}/limits')
def limits(pid:str,request:Request,db=Depends(db_session)):
    project,_,_=project_access(db,pid,actor(request,db))
    return {'configured':project_view(project),'ceiling':{'rpm':600,'concurrency':10,'monthly_cap_milli':10_000_000,'monthly_cap_microusd':1_000_000_000,'retention_hours':168},'reset':'Calendar month, UTC','file_limit_bytes':request.app.state.settings.max_file_bytes,'workspace_storage_bytes':request.app.state.settings.storage_quota_bytes}


@router.patch('/projects/{pid}/limits')
def save_limits(pid:str,body:Limits,request:Request,db=Depends(db_session)):
    user=actor(request,db);project,_,_=project_access(db,pid,user,'security')
    values=body.model_dump(exclude={'monthly_cap_milli','monthly_cap_microusd'})
    if (body.monthly_cap_milli is None)==(body.monthly_cap_microusd is None): raise PublicError('INVALID_INPUT')
    if body.monthly_cap_microusd is not None:
        try: values['monthly_cap_milli']=from_microusd(body.monthly_cap_microusd)
        except ValueError: raise PublicError('INVALID_INPUT')
    else: values['monthly_cap_milli']=body.monthly_cap_milli
    for key,value in values.items(): setattr(project,key,value)
    audit(db,user.id,'project.limits_updated',pid,project.workspace_id);db.commit();return project_view(project)

