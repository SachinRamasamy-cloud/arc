"""Read-only monetary projections. Never infer USD from unmarked legacy balances."""
from sqlalchemy import select,func
from modules.wallets.public import Wallet,Ledger
from modules.wallets.domain.money import to_microusd
from modules.metering.public import UsageEvent
from modules.projects.public import Project
from modules.object_storage.public import StorageBucket, StorageChargeDay

def monetary_rates(settings):
    return [
        {'service':'processing','unit':'job step','base_microusd':to_microusd(settings.processing_base_milli),
         'per_kib_microusd':to_microusd(settings.processing_kib_milli)},
        {'service':'records','unit':'1,000 successful API operations','rate_microusd':to_microusd(settings.records_per_1000_milli)},
        {'service':'storage','unit':'GB-month','rate_microusd':to_microusd(settings.storage_gb_month_milli)},
        {'service':'events','unit':'event delivery','rate_microusd':0},
        {'service':'object_storage','unit':'GB-month (independent bucket)','rate_microusd':settings.object_storage_storage_rate_microusd},
        {'service':'object_storage','unit':'million Class A operations','rate_microusd':settings.object_storage_class_a_rate_microusd},
        {'service':'object_storage','unit':'million Class B operations','rate_microusd':settings.object_storage_class_b_rate_microusd},
    ]

def wallet_statistics(db,wid,environment,start,end):
    value=db.scalar(select(Wallet).where(Wallet.workspace_id==wid,Wallet.environment==environment))
    if not value or value.currency!='usd':
        return {'ready':False,'currency':'USD','environment':environment}
    def usd(value): return to_microusd(int(value or 0))
    deposits=[Ledger.workspace_id==wid,Ledger.environment==environment,Ledger.kind=='grant',Ledger.reference.like('wallet-topup:%')]
    all_deposits=db.scalar(select(func.coalesce(func.sum(Ledger.amount_milli),0)).where(*deposits))
    monthly_deposits=db.scalar(select(func.coalesce(func.sum(Ledger.amount_milli),0)).where(*deposits,Ledger.created_at>=start,Ledger.created_at<end))
    filters=[UsageEvent.workspace_id==wid,UsageEvent.environment==environment,UsageEvent.occurred_at>=start,UsageEvent.occurred_at<end]
    # Use actual wallet deductions rather than the gross amount of any historical allowance.
    sums=db.execute(select(func.coalesce(func.sum(UsageEvent.prepaid_milli),0),func.count(UsageEvent.id)).where(*filters)).one()
    service_rows=db.execute(select(UsageEvent.service,UsageEvent.unit,func.sum(UsageEvent.quantity),func.sum(UsageEvent.prepaid_milli),func.count(UsageEvent.id)).where(*filters).group_by(UsageEvent.service,UsageEvent.unit)).all()
    day=(UsageEvent.occurred_at-UsageEvent.occurred_at%86400).label('day')
    daily_rows=db.execute(select(day,func.sum(UsageEvent.prepaid_milli),func.count(UsageEvent.id)).where(*filters).group_by(day)).all()
    by_day={int(d):(usd(a),int(n)) for d,a,n in daily_rows}
    project_rows=db.execute(select(UsageEvent.project_id,Project.name,func.sum(UsageEvent.prepaid_milli),func.count(UsageEvent.id)).outerjoin(Project,(Project.id==UsageEvent.project_id)&(Project.workspace_id==wid)).where(*filters).group_by(UsageEvent.project_id,Project.name)).all()
    arrears=db.scalar(select(func.coalesce(func.sum(StorageChargeDay.charge_quanta),0)).join(StorageBucket,StorageBucket.id==StorageChargeDay.bucket_id).where(StorageBucket.workspace_id==wid,StorageBucket.environment==environment,StorageChargeDay.settled_at.is_(None)))
    return {'object_storage_unsettled_microusd':usd(arrears),'ready':True,'currency':'USD','environment':environment,'period_start':start,'period_end':end,
        'balance_microusd':usd(value.balance_milli),'reserved_microusd':usd(value.held_milli),
        'available_microusd':usd(value.balance_milli-value.held_milli),'lifetime_spend_microusd':usd(value.spent_milli),
        'lifetime_deposits_microusd':usd(all_deposits),'period_deposits_microusd':usd(monthly_deposits),
        'period_spend_microusd':usd(sums[0]),'usage_events':int(sums[1]),'frozen':value.frozen,
        'services':[{'service':r[0],'unit':r[1],'quantity':int(r[2]),'amount_microusd':usd(r[3]),'events':int(r[4])} for r in sorted(service_rows,key=lambda r:(-int(r[3] or 0),r[0],r[1]))],
        'daily':[{'day':d,'amount_microusd':by_day.get(d,(0,0))[0],'events':by_day.get(d,(0,0))[1]} for d in range(start,end,86400)],
        'projects':[{'project_id':r[0],'name':r[1] or ('Archived project' if r[0] else 'Workspace storage'),'amount_microusd':usd(r[2]),'events':int(r[3])} for r in sorted(project_rows,key=lambda r:(-int(r[2] or 0),str(r[0])))]}
