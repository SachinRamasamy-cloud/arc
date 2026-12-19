"""USD wallet integration regression: payment, settlement, and reporting."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qs

import httpx
from sqlalchemy import select, func

from arc.models import Ledger, Project, now
from arc.payments import StripeGateway
from arc.schemas import Run
from arc.services import admit, settle
from conftest import call
from modules.metering.application.accounting import bill_record_operation


def test_usd_wallet_payment_usage_and_statistics(owner, monkeypatch):
    settings=owner['settings']
    settings.legacy_billing_enabled=False
    settings.live_enabled=True
    settings.pricing_approved=True
    settings.stripe_secret_key='sk_test_fixture'
    settings.stripe_webhook_secret='whsec_wallet'
    monkeypatch.setattr('modules.payments.interfaces.customer_router.require_live',lambda *args:None)
    client=owner['client']
    r=call(client,'post','/api/console/v1/workspaces',json={'name':'USD wallet workspace'})
    assert r.status_code==201,r.text
    wid=r.json()['id']
    prefix='/api/console/v1/workspaces/'+wid
    r=call(client,'post',prefix+'/projects',json={'name':'USD project'})
    assert r.status_code==201,r.text
    pid=r.json()['id']
    def stripe_response(request):
        if request.url.path=='/v1/customers':
            return httpx.Response(200,json={'id':'cus_wallet'})
        assert request.url.path=='/v1/checkout/sessions'
        body=parse_qs(request.content.decode())
        assert body['line_items[0][price_data][unit_amount]']==['1000']
        assert body['line_items[0][price_data][currency]']==['usd']
        assert '/w/'+wid+'/billing' in body['success_url'][0]
        return httpx.Response(200,json={'id':'cs_wallet','url':'https://checkout.stripe.com/test'})
    owner['app'].state.stripe=StripeGateway(settings,httpx.MockTransport(stripe_response))
    def summary(env='live'):
        r=client.get(prefix+'/wallet',params={'environment':env})
        assert r.status_code==200,r.text
        return r.json()['wallet']
    def topup(amount):
        return call(client,'post',prefix+'/wallet/topups',json={'amount_minor':amount},headers={'Idempotency-Key':'wallet-deposit'})
    assert summary()['available_microusd']==0
    response=topup(1000)
    assert response.status_code==200,response.text
    payment_id=response.json()['payment_id']
    assert topup(1000).json()['payment_id']==payment_id
    assert topup(2000).status_code==409
    assert summary()['available_microusd']==0
    event={'id':'evt_wallet','type':'checkout.session.completed','livemode':False,'data':{'object':{
        'id':'cs_wallet','client_reference_id':payment_id,'payment_status':'paid',
        'amount_subtotal':1000,'amount_total':1000,'currency':'usd','mode':'payment',
        'customer':'cus_wallet','payment_intent':'pi_wallet',
        'metadata':{'workspace_id':wid,'payment_id':payment_id}}}}
    def webhook(valid=True):
        raw=json.dumps(event,separators=(',',':')).encode()
        stamp=int(time.time())
        signature=hmac.new(b'whsec_wallet',str(stamp).encode()+b'.'+raw,hashlib.sha256).hexdigest()
        return client.post('/api/payments/stripe/webhook',content=raw,headers={'Stripe-Signature':f't={stamp},v1={signature}' if valid else 'wrong'})
    assert webhook(False).status_code==422
    event['data']['object']['amount_total']=999
    assert webhook().status_code==422
    assert summary()['available_microusd']==0
    event['data']['object']['amount_total']=1000
    assert webhook().status_code==200
    assert webhook().status_code==200
    event['id']='evt_wallet_retry'
    assert webhook().status_code==200
    assert summary()['available_microusd']==10_000_000
    assert summary()['lifetime_deposits_microusd']==10_000_000
    assert summary('test')['available_microusd']==10_000_000
    with owner['db'].session() as db:
        assert db.scalar(select(func.count(Ledger.id)).where(Ledger.reference=='wallet-topup:'+payment_id))==1
        project=db.get(Project,pid)
        job,_=admit(db,settings,owner['app'].state.limiter,project,'live',Run(data=[{'id':1}],max_cost_microusd=1_000_000),'usd-job',owner['user_id'])
        charge=job.reserved_milli
        assert job.reserved_allowance_milli==0 and job.reserved_paid_milli==charge
        db.commit()
        jid=job.id
    assert summary()['reserved_microusd']==charge*100
    with owner['db'].session() as db:
        from arc.models import Job
        job=db.get(Job,jid)
        settle(db,settings,job,charge,True)
        settle(db,settings,job,charge,True)
        job.state='succeeded';job.completed_at=now()
        project=db.get(Project,pid)
        bill_record_operation(db,settings,project,'live','wallet-record-test','create')
        bill_record_operation(db,settings,project,'live','wallet-record-test','create')
        db.commit()
    s=summary()
    expected=(charge+(settings.records_per_1000_milli+999)//1000)*100
    assert s['reserved_microusd']==0
    assert s['period_spend_microusd']==expected
    assert s['available_microusd']==10_000_000-expected
    assert sum(r['amount_microusd'] for r in s['daily'])==expected
    assert sum(r['amount_microusd'] for r in s['services'])==expected
    assert sum(r['amount_microusd'] for r in s['projects'])==expected
