import React from 'react';
import {Panel,InlineNote} from '@arc/ui';
import {moneyMicros} from '@arc/client';
export type WalletStats={ready:boolean;currency:'USD';environment:'test'|'live';balance_microusd:number;available_microusd:number;reserved_microusd:number;period_deposits_microusd:number;lifetime_deposits_microusd:number;period_spend_microusd:number;lifetime_spend_microusd:number;usage_events:number;frozen:boolean;object_storage_unsettled_microusd?:number;services:{service:string;unit:string;quantity:number;amount_microusd:number;events:number}[];daily:{day:number;amount_microusd:number;events:number}[];projects:{project_id:string|null;name:string;amount_microusd:number;events:number}[]};
const names:Record<string,string>={processing:'Data processing',records:'Application data',storage:'Processing file storage',object_storage:'Object Storage',events:'Execution events'};
export function WalletStatistics({stats}:{stats:WalletStats}){
 if(!stats.ready)return <InlineNote tone="warning">This historical wallet needs reconciliation before it can be displayed or used as USD. Existing records have not been converted automatically.</InlineNote>;
 const dayLabel=(t:number)=>new Date(t*1000).toISOString().slice(0,10);
 const max=Math.max(1,...stats.daily.map(d=>d.amount_microusd));
 return <div className="stack">
 {stats.environment==='test'&&<InlineNote>Sandbox balance and usage are simulated USD amounts with no cash value. Live funds are separate.</InlineNote>}
 {(stats.object_storage_unsettled_microusd??0)>0&&<InlineNote tone="warning">Object Storage has {moneyMicros(stats.object_storage_unsettled_microusd)} in reviewed unpaid charges. New direct access is restricted until settlement.</InlineNote>}
 {stats.frozen&&<InlineNote tone="warning">Paid operations are paused pending a financial review.</InlineNote>}
 <div className="stat-grid">
 {([['Available balance',stats.available_microusd,'Current balance after reservations'],['Reserved',stats.reserved_microusd,'Held for admitted operations'],['Spend in selected month',stats.period_spend_microusd,'Settled wallet deductions'],['Deposits in selected month',stats.period_deposits_microusd,'Verified top-ups only']] as const).map(([label,value,hint])=><Panel key={label}><div className="stat-body"><span>{label}</span><strong>{moneyMicros(value)}</strong><small>{hint}</small></div></Panel>)}
 </div>
 <Panel title="Wallet totals"><div className="panel-body stack">
 <div className="key-value"><span>Current total balance</span><strong>{moneyMicros(stats.balance_microusd)}</strong></div>
 <div className="key-value"><span>Lifetime verified deposits</span><strong>{moneyMicros(stats.lifetime_deposits_microusd)}</strong></div>
 <div className="key-value"><span>Lifetime settled spend</span><strong>{moneyMicros(stats.lifetime_spend_microusd)}</strong></div>
 <div className="key-value"><span>Usage events in selected month</span><strong>{stats.usage_events.toLocaleString()}</strong></div>
 </div></Panel>
 <Panel title="Usage by product"><div className="panel-body stack">
 {stats.services.length===0?<p className="muted small">No settled usage in this month.</p>:stats.services.map(r=><div key={r.service+':'+r.unit} className="stack">
 <div className="key-value"><span>{names[r.service]||r.service}</span><strong>{moneyMicros(r.amount_microusd)}</strong></div>
 <progress aria-label={(names[r.service]||r.service)+' share of spend'} max={Math.max(1,stats.period_spend_microusd)} value={r.amount_microusd} style={{width:'100%'}}/>
 <small className="muted">{r.quantity.toLocaleString()} {r.unit} · {r.events.toLocaleString()} settlement events</small></div>)}
 </div></Panel>
 <Panel title="Daily spend (UTC)"><div className="panel-body stack">
 <div className="arc-hourly-chart" role="img" aria-label={'Daily settled spend totaling '+moneyMicros(stats.period_spend_microusd)}>{stats.daily.map(d=><div className="arc-hourly-bar" key={d.day} title={dayLabel(d.day)+' · '+moneyMicros(d.amount_microusd)}><span style={{height:100*d.amount_microusd/max+'%'}}/></div>)}</div>
 <details><summary>View daily values</summary><div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Date (UTC)</th><th>Settled spend</th><th>Usage events</th></tr></thead><tbody>{stats.daily.map(d=><tr key={d.day}><td>{dayLabel(d.day)}</td><td>{moneyMicros(d.amount_microusd)}</td><td>{d.events}</td></tr>)}</tbody></table></div></details>
 </div></Panel>
 <Panel title="Spend by project"><div className="panel-body"><div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Project</th><th>Spend</th><th>Usage events</th></tr></thead><tbody>{stats.projects.map(r=><tr key={r.project_id||'workspace-storage'}><td>{r.name}</td><td>{moneyMicros(r.amount_microusd)}</td><td>{r.events}</td></tr>)}</tbody></table></div>{!stats.projects.length&&<p className="small muted">No project charges in this month.</p>}</div></Panel>
 <p className="small muted">Reporting uses settled wallet deductions in the selected UTC calendar month. Balance and reservations are current, not historical month-end snapshots. Infrastructure planning quotes are not actual charges.</p>
 </div>;
}
