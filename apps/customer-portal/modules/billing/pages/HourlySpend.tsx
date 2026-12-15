import React,{useState} from 'react';
import {RefreshCw} from 'lucide-react';
import {PageHead,Panel,Field,Button,Loading,ErrorNotice,InlineNote} from '@arc/ui';
import {useApi,useScope,projectPath} from '../../../app/platform';
import {useNavigate} from '@tanstack/react-router';
import {estimateHourly,type Workload,type Rates} from '../lib/hourly';

type Bucket={start:number;end:number;gross_milli:number;included_milli:number;prepaid_milli:number;events:number;partial:boolean;services:{service:string;price_version:string;gross_milli:number;included_milli:number;prepaid_milli:number;events:number}[]};
type Price={version:string;approved:boolean;currency:string;rates:Rates;credit_pack:{amount_minor:number;credits_milli:number}};
const credit=(milli:number)=>new Intl.NumberFormat('en',{maximumFractionDigits:6}).format(milli/1000);
const hour=(t:number)=>new Date(t*1000).toISOString().slice(0,16).replace('T',' ')+' UTC';

function CurrentRateEstimate({prices,environment}:{prices:Price;environment:'test'|'live'}){
 const [input,setInput]=useState<Record<keyof Workload,string>>({steps:'0',kib:'1',recordOps:'0',storageGB:'0'});
 const workload=Object.fromEntries(Object.entries(input).map(([key,value])=>[key,value.trim()===''?NaN:Number(value)])) as Workload;
 const estimate=estimateHourly(prices.rates,workload);
 const fields:[keyof Workload,string,string][]=[['steps','Processing steps / hour','1'],['kib','Billed KiB per step','1'],['recordOps','Successful record operations / hour','1'],['storageGB','Average verified storage (GB)','any']];
 return <Panel title="Current-rate estimate"><div className="panel-body stack">
  <p>Estimate one hour of future activity using configured rate version <code>{prices.version}</code>. This is not an invoice or a reservation.</p>
  {!prices.approved&&<InlineNote tone="warning">Rates are preview-only and are not approved for live billing.</InlineNote>}
  <div className="arc-infra-form">{fields.map(([key,label,step])=><Field key={key} label={label}><input type="number" min="0" max="1000000000" step={step} value={input[key]} onChange={e=>setInput(v=>({...v,[key]:e.target.value}))}/></Field>)}</div>
  {!estimate?<p role="status" className="muted">Enter valid quantities. All three configured rates must be available.</p>:<>
   <div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Service</th><th>Estimated credits / hour</th></tr></thead><tbody>
    <tr><td>Processing</td><td>{credit(estimate.processingMilli)}</td></tr><tr><td>Application Records</td><td>{credit(estimate.recordsMilli)}</td></tr><tr><td>Verified file retention</td><td>{credit(estimate.storageMilli)}</td></tr><tr><th>Total</th><th>{credit(estimate.totalMilli)}</th></tr>
   </tbody></table></div>
   {environment==='live'&&prices.approved&&['usd','inr','eur'].includes(prices.currency.toLowerCase())&&prices.credit_pack.credits_milli>0&&<p className="small muted">Illustrative credit-pack equivalent: {((estimate.totalMilli/prices.credit_pack.credits_milli)*prices.credit_pack.amount_minor/100).toLocaleString('en',{maximumFractionDigits:6})} {prices.currency.toUpperCase()} / hour. Actual cash spend depends on allowance, prepaid balance and purchase terms.</p>}
  </>}
  <p className="small muted">Records and storage use cumulative settlement rounding; the estimate shows unrounded allocation. Compute nodes, managed SQL databases and general object storage have no configured prices and are excluded.</p>
 </div></Panel>;
}

export function HourlySpend(){
 const scope=useScope(),navigate=useNavigate(),[hours,setHours]=useState(24),[environment,setEnvironment]=useState<'test'|'live'>(scope.environment);
 const report=useApi(['hourly-usage',scope.wid,environment,hours],`/workspaces/${scope.wid}/usage/hourly?environment=${environment}&hours=${hours}`,true,30_000);
 const d=report.data as {buckets:Bucket[];prices:Price;as_of:number}|undefined;
 const buckets=d?.buckets||[];
 const total=buckets.reduce((a,b)=>a+b.gross_milli,0),prepaid=buckets.reduce((a,b)=>a+b.prepaid_milli,0);
 const max=Math.max(1,...buckets.map(b=>b.gross_milli));
 const current=buckets.at(-1);
 return <>
  <PageHead eyebrow="BILLING & USAGE" title="Hourly Spend" description="Settled workspace usage by UTC hour, with a separate estimate at current configured rates." action={<Button variant="secondary" onClick={()=>void report.refetch()}><RefreshCw size={15}/> Refresh</Button>}/>
  <div className="filter-row"><Field label="Environment"><select value={environment} onChange={e=>setEnvironment(e.target.value as 'test'|'live')}><option value="test">Test</option><option value="live">Live</option></select></Field><Field label="Reporting window"><select value={hours} onChange={e=>setHours(Number(e.target.value))}><option value={24}>Last 24 hour buckets</option><option value={48}>Last 48 hour buckets</option><option value={168}>Last 7 days (hourly)</option></select></Field><span className="muted">{environment==='test'?'Test · no cash value':'Live · credits'}</span></div>
  {scope.pid&&<div className="row-actions"><Button variant="secondary" onClick={()=>void navigate({to:projectPath(scope.wid,scope.pid,environment,'infra-cost') as any})}>Infrastructure Cost & Budget</Button><span className="small muted">Planning reservations are separate from settled usage.</span></div>}
  <InlineNote>Settled usage is grouped by recorded settlement time, not execution duration. Storage settlements may include earlier retention. The current hour is partial; zero settled usage does not mean no unbilled activity.</InlineNote>
  {report.isPending&&<Loading label="Loading hourly usage"/>}
  {report.error&&<ErrorNotice error={report.error} retry={()=>void report.refetch()}/>}
  {d&&<>
   <div className="arc-infra-grid">
    <Panel><div className="arc-infra-stat"><span>Settled in current hour</span><strong>{credit(current?.gross_milli||0)} credits</strong><small>Partial UTC hour</small></div></Panel>
    <Panel><div className="arc-infra-stat"><span>Total settled in window</span><strong>{credit(total)} credits</strong><small>{credit(total-prepaid)} included · {credit(prepaid)} prepaid</small></div></Panel>
   </div>
   <Panel title="Hourly settlement history"><div className="panel-body stack"><p className="small muted">As of {hour(d.as_of)} · all projects in this workspace</p>
    <div className="arc-hourly-chart" role="img" aria-label={`Hourly settled usage, ${credit(total)} credits in total. Values in table below.`}>{buckets.map(b=><div key={b.start} className={'arc-hourly-bar'+(b.partial?' partial':'')} title={hour(b.start)+' · '+credit(b.gross_milli)+' credits'}><span style={{height:(100*b.gross_milli/max)+'%'}}/></div>)}</div>
    <div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Hour (UTC)</th><th>Usage credits</th><th>Included</th><th>Prepaid</th><th>Events</th></tr></thead><tbody>{[...buckets].reverse().map(b=><tr key={b.start}><td>{hour(b.start)}{b.partial?' · partial':''}</td><td>{credit(b.gross_milli)}</td><td>{credit(b.included_milli)}</td><td>{credit(b.prepaid_milli)}</td><td>{b.events}</td></tr>)}</tbody></table></div>
   </div></Panel>
   <div className="arc-infra-section"><Panel title="Settled service and price-version breakdown"><div className="panel-body"><div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Hour</th><th>Service</th><th>Price version</th><th>Credits</th></tr></thead><tbody>{[...buckets].reverse().flatMap(b=>b.services.map(s=><tr key={b.start+':'+s.service+':'+s.price_version}><td>{hour(b.start)}</td><td>{s.service}</td><td>{s.price_version}</td><td>{credit(s.gross_milli)}</td></tr>))}</tbody></table></div>{total===0&&<p className="small muted">No nonzero settled charges in this window.</p>}</div></Panel></div>
   <div className="arc-infra-section"><CurrentRateEstimate prices={d.prices} environment={environment}/></div>
  </>}
 </>;
}
