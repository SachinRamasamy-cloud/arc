import React,{useState} from 'react';
import {RefreshCw} from 'lucide-react';
import {PageHead,Panel,Field,Button,Loading,ErrorNotice,InlineNote} from '@arc/ui';
import {useApi,useScope,projectPath} from '../../../app/platform';
import {moneyMicros} from '@arc/client';
import {useNavigate} from '@tanstack/react-router';
import {estimateHourly,type Workload,type Rates} from '../lib/hourly';

type Bucket={start:number;end:number;amount_microusd:number;events:number;partial:boolean;services:{service:string;price_version:string;amount_microusd:number;events:number}[]};
type Price={version:string;approved:boolean;monetary_rates:{service:string;unit:string;rate_microusd?:number;base_microusd?:number;per_kib_microusd?:number}[]};
const money=(micros:number)=>moneyMicros(Math.round(micros));
const hour=(t:number)=>new Date(t*1000).toISOString().slice(0,16).replace('T',' ')+' UTC';

function CurrentRateEstimate({prices}:{prices:Price}){
 const [input,setInput]=useState<Record<keyof Workload,string>>({steps:'0',kib:'1',recordOps:'0',storageGB:'0'});
 const workload=Object.fromEntries(Object.entries(input).map(([key,value])=>[key,value.trim()===''?NaN:Number(value)])) as Workload;
 const rates:Rates=prices.monetary_rates.map(r=>({service:r.service,unit:r.unit,rate_milli:r.rate_microusd,base_milli:r.base_microusd,per_kib_milli:r.per_kib_microusd}));
 const estimate=estimateHourly(rates,workload);
 const fields:[keyof Workload,string,string][]=[['steps','Processing steps / hour','1'],['kib','Billed KiB per step','1'],['recordOps','Successful record operations / hour','1'],['storageGB','Average verified storage (GB)','any']];
 return <Panel title="Current-rate estimate"><div className="panel-body stack">
  <p>Estimate one hour of future activity using configured rate version <code>{prices.version}</code>. This is not an invoice or a reservation.</p>
  {!prices.approved&&<InlineNote tone="warning">Rates are preview-only and are not approved for live billing.</InlineNote>}
  <div className="arc-infra-form">{fields.map(([key,label,step])=><Field key={key} label={label}><input type="number" min="0" max="1000000000" step={step} value={input[key]} onChange={e=>setInput(v=>({...v,[key]:e.target.value}))}/></Field>)}</div>
  {!estimate?<p role="status" className="muted">Enter valid quantities. All three configured rates must be available.</p>:<>
   <div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Service</th><th>Estimated USD / hour</th></tr></thead><tbody>
    <tr><td>Processing</td><td>{money(estimate.processingMilli)}</td></tr><tr><td>Application Records</td><td>{money(estimate.recordsMilli)}</td></tr><tr><td>Verified file retention</td><td>{money(estimate.storageMilli)}</td></tr><tr><th>Total</th><th>{money(estimate.totalMilli)}</th></tr>
   </tbody></table></div>
  </>}
  <p className="small muted">Records and storage use cumulative settlement rounding; the estimate shows unrounded allocation. Compute nodes, managed SQL databases and independent Object Storage are excluded from this processing-only estimator. See the Object Storage page for its rates.</p>
 </div></Panel>;
}

export function HourlySpend(){
 const scope=useScope(),navigate=useNavigate(),[hours,setHours]=useState(24),[environment,setEnvironment]=useState<'test'|'live'>(scope.environment);
 const report=useApi(['hourly-usage',scope.wid,environment,hours],`/workspaces/${scope.wid}/usage/hourly?environment=${environment}&hours=${hours}`,true,30_000);
 const d=report.data as {buckets:Bucket[];prices:Price;as_of:number;wallet_ready:boolean}|undefined;
 const buckets=d?.wallet_ready?d.buckets:[];
 const total=buckets.reduce((a,b)=>a+b.amount_microusd,0);
 const max=Math.max(1,...buckets.map(b=>b.amount_microusd));
 const current=buckets.at(-1);
 return <>
  <PageHead eyebrow="BILLING & USAGE" title="Hourly Spend" description="Settled workspace usage by UTC hour, with a separate estimate at current configured rates." action={<Button variant="secondary" onClick={()=>void report.refetch()}><RefreshCw size={15}/> Refresh</Button>}/>
  <div className="filter-row"><Field label="Environment"><select value={environment} onChange={e=>setEnvironment(e.target.value as 'test'|'live')}><option value="test">Test</option><option value="live">Live</option></select></Field><Field label="Reporting window"><select value={hours} onChange={e=>setHours(Number(e.target.value))}><option value={24}>Last 24 hour buckets</option><option value={48}>Last 48 hour buckets</option><option value={168}>Last 7 days (hourly)</option></select></Field><span className="muted">{environment==='test'?'Test · no cash value':'Live ·'}</span></div>
  {scope.pid&&<div className="row-actions"><Button variant="secondary" onClick={()=>void navigate({to:projectPath(scope.wid,scope.pid,environment,'infra-cost') as any})}>Infrastructure Cost & Budget</Button><span className="small muted">Planning reservations are separate from settled usage.</span></div>}
  <InlineNote>Settled usage is grouped by recorded settlement time, not execution duration. Storage settlements may include earlier retention. The current hour is partial; zero settled usage does not mean no unbilled activity.</InlineNote>
  {report.isPending&&<Loading label="Loading hourly usage"/>}
  {report.error&&<ErrorNotice error={report.error} retry={()=>void report.refetch()}/>}
  {d&&!d.wallet_ready&&<InlineNote tone="warning">This historical wallet must be reconciled before its usage can be displayed as USD.</InlineNote>}
  {d?.wallet_ready&&<>
   <div className="arc-infra-grid">
    <Panel><div className="arc-infra-stat"><span>Settled in current hour</span><strong>{money(current?.amount_microusd||0)}</strong><small>Partial UTC hour</small></div></Panel>
    <Panel><div className="arc-infra-stat"><span>Total settled in window</span><strong>{money(total)}</strong><small>Settled wallet deductions</small></div></Panel>
   </div>
   <Panel title="Hourly settlement history"><div className="panel-body stack"><p className="small muted">As of {hour(d.as_of)} · all projects in this workspace</p>
    <div className="arc-hourly-chart" role="img" aria-label={`Hourly settled usage, ${money(total)} in total. Values in table below.`}>{buckets.map(b=><div key={b.start} className={'arc-hourly-bar'+(b.partial?' partial':'')} title={hour(b.start)+' · '+money(b.amount_microusd)+''}><span style={{height:(100*b.amount_microusd/max)+'%'}}/></div>)}</div>
    <div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Hour (UTC)</th><th>Usage cost (USD)</th><th>Events</th></tr></thead><tbody>{[...buckets].reverse().map(b=><tr key={b.start}><td>{hour(b.start)}{b.partial?' · partial':''}</td><td>{money(b.amount_microusd)}</td><td>{b.events}</td></tr>)}</tbody></table></div>
   </div></Panel>
   <div className="arc-infra-section"><Panel title="Settled service and price-version breakdown"><div className="panel-body"><div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Hour</th><th>Service</th><th>Price version</th><th>Cost (USD)</th></tr></thead><tbody>{[...buckets].reverse().flatMap(b=>b.services.map(s=><tr key={b.start+':'+s.service+':'+s.price_version}><td>{hour(b.start)}</td><td>{s.service}</td><td>{s.price_version}</td><td>{money(s.amount_microusd)}</td></tr>))}</tbody></table></div>{total===0&&<p className="small muted">No nonzero settled charges in this window.</p>}</div></Panel></div>
   <div className="arc-infra-section"><CurrentRateEstimate prices={d.prices}/></div>
  </>}
 </>;
}
