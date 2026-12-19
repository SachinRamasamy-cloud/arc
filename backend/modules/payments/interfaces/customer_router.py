"""HTTP adapter only: validate identity and delegate financial operations."""
from fastapi import APIRouter,Request,Depends,Header
from modules.payments.interfaces.schemas import Checkout, WalletTopup
from foundation.errors.public import PublicError
from modules.wallets.application.use_cases import wallet
from modules.payments.public import Payment
from foundation.database.dependencies import db_session
from modules.authorization.public import current_user,workspace_access,require_live
from modules.payments.application.checkout import create_checkout
router=APIRouter(prefix='/api/console/v1',tags=['customer'])
@router.post('/workspaces/{wid}/billing/checkout')
def checkout(wid:str,body:Checkout,request:Request,idempotency_key:str=Header(alias='Idempotency-Key'),db=Depends(db_session)):
    user,session=current_user(request,db)
    workspace,_=workspace_access(db,wid,user,'finance')
    settings=request.app.state.settings
    require_live(settings,user,session)
    if not settings.legacy_billing_enabled or wallet(db,wid,'live').currency=='usd': raise PublicError('CONFLICT')
    return create_checkout(db,settings,request.app.state.stripe,workspace,body.kind,idempotency_key)

@router.post('/workspaces/{wid}/billing/portal')
def billing_portal(wid:str,request:Request,db=Depends(db_session)):
    user,session=current_user(request,db)
    workspace,_=workspace_access(db,wid,user,'finance')
    require_live(request.app.state.settings,user,session)
    return {'url':request.app.state.stripe.portal(workspace)['url']}


@router.post('/workspaces/{wid}/wallet/topups')
def topup(wid:str,body:WalletTopup,request:Request,idempotency_key:str=Header(alias='Idempotency-Key'),db=Depends(db_session)):
    user,session=current_user(request,db)
    workspace,_=workspace_access(db,wid,user,'finance')
    settings=request.app.state.settings
    require_live(settings,user,session)
    return create_checkout(db,settings,request.app.state.stripe,workspace,'wallet_topup',idempotency_key,body.amount_minor)

@router.get('/workspaces/{wid}/wallet/topups/{payment_id}')
def topup_status(wid:str,payment_id:str,request:Request,db=Depends(db_session)):
    user,_=current_user(request,db)
    workspace_access(db,wid,user,'finance')
    payment=db.get(Payment,payment_id)
    if not payment or payment.workspace_id!=wid or payment.kind!='wallet_topup': raise PublicError('NOT_FOUND')
    return {'payment_id':payment.id,'state':payment.state,'amount_minor':payment.amount_minor,'currency':payment.currency}
