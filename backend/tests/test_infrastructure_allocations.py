from conftest import call, account
from sqlalchemy import select, func
from modules.wallets.public import Ledger
from modules.metering.public import UsageEvent

def test_allocation_budget_replay_release_and_isolation(owner):
    client=owner['client']; base='/api/console/v1/projects/'+owner['pid']+'/infrastructure'
    def post(path,body): return call(client,'post',base+path,json=body)
    def put(body): return call(client,'put',base+'/budget',json=body)
    item={'kind':'compute','label':'Backend','units':2,'hourly_microusd':125000}
    body={'key':'request-000000001','items':[item],'confirmed':True}
    with owner['db'].session() as db:
        ledger_before=db.scalar(select(func.count()).select_from(Ledger))
        usage_before=db.scalar(select(func.count()).select_from(UsageEvent))
    assert post('/allocations',body).status_code==402
    assert put({'hourly_cap_microusd':300000,'expected_version':0}).status_code==200
    response=post('/allocations',body)
    assert response.status_code==201,response.text
    line=response.json()['items'][0]
    assert line['state']=='reserved' and not line['billable'] and line['provisioning_state']=='not_provisioned'
    assert post('/allocations',body).json()['items'][0]['id']==line['id']
    assert post('/allocations',{**body,'items':[{**item,'units':1}]}).status_code==409
    assert post('/allocations',{**body,'key':'request-000000002'}).status_code==402
    assert put({'hourly_cap_microusd':100000,'expected_version':1}).status_code==402
    assert put({'hourly_cap_microusd':400000,'expected_version':0}).status_code==409
    f=client.get(base+'/forecast').json()
    assert f['reserved_hourly_microusd']==250000 and f['continuous_30day_microusd']==180000000
    assert f['actual_arc_infrastructure_charge_microusd']==0 and f['provider_spend'] is None
    assert client.get(base+'/allocations?environment=live').json()['items']==[]
    outsider,_=account(owner,email='outside-infra@example.com')
    assert outsider.get(base+'/allocations').status_code==404
    developer,_=account(owner,email='dev-infra@example.com',role='developer',wid=owner['wid'])
    assert call(developer,'post',base+'/allocations',json=body).status_code==403
    assert developer.get(base+'/forecast').status_code==403
    assert post('/allocations/'+line['id']+'/release?environment=live',None).status_code==404
    released=post('/allocations/'+line['id']+'/release',None).json()
    assert released['state']=='released'
    assert post('/allocations/'+line['id']+'/release',None).json()['released_at']==released['released_at']
    assert client.get(base+'/forecast').json()['reserved_hourly_microusd']==0
    with owner['db'].session() as db:
        assert db.scalar(select(func.count()).select_from(Ledger))==ledger_before
        assert db.scalar(select(func.count()).select_from(UsageEvent))==usage_before
