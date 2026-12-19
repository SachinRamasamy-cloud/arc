import React,{useState} from 'react';
import {Server,Database,HardDrive,Network,Boxes,Clock,Plus,RefreshCw,ArrowUpRight,ShieldCheck,History} from 'lucide-react';
import {useNavigate} from '@tanstack/react-router';
import {useMutation,useQueryClient} from '@tanstack/react-query';
import {allowed,dateTime} from '@arc/client';
import {PageHead,Panel,Button,Field,InlineNote,Badge,Loading,ErrorNotice,Modal,Empty} from '@arc/ui';
import {api,useApi,useScope,projectPath,workspacePath} from '../../../app/platform';

type Kind='compute'|'gpu'|'database'|'cache'|'object-storage'|'load-balancer'|'worker'|'application'|'network';
type Spec={kind:Kind;label:string;units:number;hourly_microusd:number;provider:string;region:string;profile:string};
type Item={id:string;batch_id:string;kind:Kind;spec:Spec;units:number;hourly_microusd:number;quote_source:string;quote_version:string;blueprint_revision:number|null;created_at:number;released_at:number|null;state:'reserved'|'released';provisioning_state:'not_provisioned';billable:false};
type Forecast={budget:{hourly_cap_microusd:number|null;version:number};active_units:number;reserved_hourly_microusd:number;continuous_30day_microusd:number;actual_arc_infrastructure_charge_microusd:number;provider_spend:null;planned_exposure_microusd_seconds:string|number;as_of:number;buckets:{start:number;end:number;partial:boolean;planned_microusd_seconds:number}[]};
type Revision={revision:number;created_at:number;graph:{resources:{id:string;label:string;kind:Kind;replicas:number;hourly_microusd:number|null}[]}};
type Mode=Kind|'all'|'forecast'|'deploy';
const labels:Record<Kind,string>={compute:'Compute Nodes',gpu:'GPU Nodes',database:'Databases',cache:'Cache', 'object-storage':'Object Storage','load-balancer':'Load Balancers',worker:'Workers',application:'Applications',network:'Private Networks'};
const profiles:Record<Kind,string>={compute:'2 vCPU / 4 GiB / Ubuntu',gpu:'GPU model / VRAM / CPU',database:'PostgreSQL / 20 GiB',cache:'Redis / 1 GiB','object-storage':'Private bucket / estimated capacity','load-balancer':'HTTPS / target count',worker:'Runtime / CPU / memory',application:'Container image / runtime port',network:'Private CIDR / region'};
const kinds=Object.keys(labels) as Kind[];
const usd=(n:number|null|undefined)=>n==null?'Not set':new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',minimumFractionDigits:2,maximumFractionDigits:6}).format(n/1e6);
function micros(value:string,max=100){if(!/^\d+(?:\.\d{1,6})?$/.test(value.trim()))return null;const n=Number(value);return Number.isFinite(n)&&n>=0&&n<=max?Math.round(n*1e6):null;}
function icon(kind:Kind){return kind==='database'||kind==='cache'?Database:kind==='object-storage'?HardDrive:kind==='network'||kind==='load-balancer'?Network:kind==='application'?Boxes:Server;}
const blank=(kind:Kind)=>({kind,label:'',units:'1',rate:'',provider:'unassigned',region:'unassigned',profile:'unspecified'});
type Review={key:string;items?:Spec[];revision?:number;total:number};

export function AllocationPage({mode}:{mode:Mode}){
 const scope=useScope(),navigate=useNavigate(),cache=useQueryClient();
 const base='/projects/'+scope.pid+'/infrastructure', suffix='?environment='+scope.environment;
 const prefix=['infra-allocations',scope.pid,scope.environment];
 const canFinance=allowed(scope.role,'finance'),canWrite=canFinance&&allowed(scope.role,'build');
 const [offset,setOffset]=useState(0),[showReleased,setShowReleased]=useState(false),[search,setSearch]=useState('');
 const [hours,setHours]=useState(24),[budgetInput,setBudgetInput]=useState(''),[budgetVersion,setBudgetVersion]=useState<number|null>(null);
 const [form,setForm]=useState(()=>blank(kinds.includes(mode as Kind)?mode as Kind:'compute'));
 const [formOpen,setFormOpen]=useState(false),[review,setReview]=useState<Review|null>(null),[releaseId,setReleaseId]=useState<string|null>(null);
 const [selectedRevision,setSelectedRevision]=useState(''),[notice,setNotice]=useState('');
 const isInventory=mode!=='forecast'&&mode!=='deploy';
 const inv=useApi([...prefix,'inventory',mode,offset,showReleased],base+'/allocations'+suffix+'&limit=50&offset='+offset+(mode!=='all'&&isInventory?'&kind='+mode:'')+'&active_only='+(!showReleased),isInventory);
 const fc=useApi([...prefix,'forecast',hours],base+'/forecast'+suffix+'&hours='+hours,canFinance);
 const history=useApi(['infrastructure-blueprints',scope.pid,scope.environment],base+'/blueprints'+suffix,mode==='deploy');
 const forecast=fc.data as Forecast|undefined;
 const items=(inv.data?.items||[]) as Item[];
 const revisions=(history.data?.items||[]) as Revision[];
 const selected=revisions.find(r=>String(r.revision)===selectedRevision);
 const selectedTotal=selected&&selected.graph.resources.every(r=>r.hourly_microusd!==null)?selected.graph.resources.reduce((a,r)=>a+r.replicas*(r.hourly_microusd??0),0):null;
 const refresh=()=>{void cache.invalidateQueries({queryKey:prefix});};
 const allocation=useMutation({mutationFn:(r:Review)=>api.request<{id:string;items:Item[]}>(base+'/allocations'+(r.revision?'/from-blueprint':'')+suffix,{method:'POST',json:r.revision?{key:r.key,revision:r.revision,confirmed:true}:{key:r.key,items:r.items,confirmed:true}}),
   onSuccess:d=>{setNotice('Reservation recorded: '+d.items.length+' resource line(s). No provider actions or charges.');setReview(null);setFormOpen(false);setOffset(0);refresh();}});
 const budget=useMutation({mutationFn:(body:{hourly_cap_microusd:number;expected_version:number})=>api.request(base+'/budget'+suffix,{method:'PUT',json:body}),
   onSuccess:()=>{setBudgetVersion(null);setBudgetInput('');setNotice('Planning budget updated.');refresh();}});
 const release=useMutation({mutationFn:(id:string)=>api.request(base+'/allocations/'+id+'/release'+suffix,{method:'POST'}),
   onSuccess:()=>{setReleaseId(null);setNotice('Reservation released; no provider action was performed.');setOffset(0);refresh();}});
 const busy=allocation.isPending||budget.isPending||release.isPending;
 const rate=micros(form.rate),units=Number(form.units);
 const formValid=!!form.label.trim()&&Number.isSafeInteger(units)&&units>=1&&units<=32&&rate!==null&&!!form.provider.trim()&&!!form.region.trim()&&!!form.profile.trim();
 const preview=rate===null||!formValid?null:rate*units;
 const budgetAmount=micros(budgetInput,100000);
 const remaining=forecast?.budget.hourly_cap_microusd==null?null:forecast.budget.hourly_cap_microusd-forecast.reserved_hourly_microusd;
 const heading=mode==='forecast'?'Infrastructure Cost & Budget':mode==='deploy'?'Deployment Requests':mode==='all'?'Resource Inventory':labels[mode];
 function beginReview(){if(!formValid||rate===null)return;allocation.reset();setReview({key:crypto.randomUUID(),items:[{kind:form.kind,label:form.label.trim(),units,hourly_microusd:rate,provider:form.provider.trim(),region:form.region.trim(),profile:form.profile.trim()}],total:rate*units});}
 function startForm(){setForm(blank(kinds.includes(mode as Kind)?mode as Kind:'compute'));setFormOpen(true);setNotice('');allocation.reset();}
 function goForecast(){void navigate({to:projectPath(scope.wid,scope.pid,scope.environment,'infra-cost') as any});}
 const matched=items.filter(i=>[i.spec.label,i.kind,i.spec.profile,i.spec.provider,i.id].join(' ').toLowerCase().includes(search.toLowerCase()));
 return <>
   <PageHead eyebrow={mode==='forecast'?'FINOPS':mode==='deploy'?'APPLICATIONS':'INFRASTRUCTURE'} title={heading} description={mode==='forecast'?'Quote snapshots, reservation exposure and budget headroom.':mode==='deploy'?'Reserve an immutable architecture revision as one transaction.':'Create and manage persistent resource reservations for this project.'} action={<div className="row-actions"><Button variant="secondary" onClick={()=>{refresh();if(mode==='deploy')void history.refetch();}}><RefreshCw size={15}/> Refresh</Button>{isInventory&&canWrite&&<Button onClick={startForm}><Plus size={15}/> Create reservation</Button>}</div>}/>
   <InlineNote tone="warning">Allocation mode · No cloud resources are provisioned. No IPs, endpoints, credentials, live usage or charges are generated. Prices are user-entered USD quotes, not synchronized provider rates. Test and live are separate planning scopes.</InlineNote>
   {notice&&<div role="status" className="inline-note">{notice}</div>}
   {canFinance&&fc.error&&<ErrorNotice error={fc.error} retry={()=>void fc.refetch()}/>}
   {canFinance&&fc.isPending&&<Loading label="Loading planning budget"/>}
   {forecast&&<div className="arc-allocation-kpis">
     <Panel><div className="arc-infra-stat"><Server size={18}/><span>Reserved units</span><strong>{forecast.active_units}</strong><small>Logical capacity only</small></div></Panel>
     <Panel><div className="arc-infra-stat"><Clock size={18}/><span>Reserved hourly quote</span><strong>{usd(forecast.reserved_hourly_microusd)}</strong><small>Current reservation snapshot</small></div></Panel>
     <Panel><div className="arc-infra-stat"><ShieldCheck size={18}/><span>Budget remaining / hr</span><strong>{usd(remaining)}</strong><small>{forecast.budget.version?'Cap '+usd(forecast.budget.hourly_cap_microusd):'Set a cap before allocating'}</small></div></Panel>
     <Panel><div className="arc-infra-stat"><span>30-day continuous estimate</span><strong>{usd(forecast.continuous_30day_microusd)}</strong><small>720 hours · not an invoice</small></div></Panel>
   </div>}
   {mode!=='forecast'&&canFinance&&remaining===null&&<InlineNote tone="warning">Set the project planning budget before creating a reservation. <button type="button" className="text-button" onClick={goForecast}>Configure budget <ArrowUpRight size={13}/></button></InlineNote>}
   {isInventory&&<Panel title="Resource reservations">
     <div className="panel-body stack">
       <div className="arc-allocation-toolbar"><input aria-label="Filter this page" placeholder="Filter this page by name or type" value={search} onChange={e=>setSearch(e.target.value)}/><label className="arc-check"><input type="checkbox" checked={showReleased} onChange={e=>{setShowReleased(e.target.checked);setOffset(0);}}/> Include released</label></div>
       {inv.isPending&&<Loading label="Loading reservations"/>}
       {inv.error&&<ErrorNotice error={inv.error} retry={()=>void inv.refetch()}/>}
       {inv.isSuccess&&items.length===0&&<Empty title="No reservations" description="Create a planning reservation to define the resource, quantity and rate. No external infrastructure is created." action={canWrite?<Button onClick={startForm}>Create reservation</Button>:undefined}/>}
       {items.length>0&&<div className="arc-infra-table-wrap"><table className="arc-infra-table arc-inventory-table"><thead><tr><th>Resource</th><th>Provider / region</th><th>Units</th><th>Quote / hr</th><th>State</th><th>Created</th><th>Action</th></tr></thead><tbody>{matched.map(i=>{const Icon=icon(i.kind);return <tr key={i.id}><td><div className="arc-resource-cell"><Icon size={18}/><div><strong>{i.spec.label}</strong><small>{labels[i.kind]} · {i.spec.profile}</small><small>{i.id}</small></div></div></td><td>{i.spec.provider}<small className="arc-cell-note">{i.spec.region}</small></td><td>{i.units}</td><td>{usd(i.units*i.hourly_microusd)}<small className="arc-cell-note">Snapshot {i.quote_version.slice(0,8)}</small></td><td><Badge tone={i.state==='released'?'neutral':'warning'}>{i.state==='released'?'Released':'Reserved'}</Badge><small className="arc-cell-note">Not provisioned</small></td><td>{dateTime(i.created_at)}</td><td>{canWrite&&i.state==='reserved'?<Button variant="secondary" disabled={busy} onClick={()=>{release.reset();setReleaseId(i.id);}}>Release</Button>:<span className="muted">—</span>}</td></tr>;})}</tbody></table></div>}
       {items.length>0&&matched.length===0&&<p className="muted">No matching reservations on this page.</p>}
       <div className="row-actions"><Button variant="secondary" disabled={offset===0} onClick={()=>setOffset(v=>Math.max(0,v-50))}>Previous</Button><span className="muted small">Page {offset/50+1}</span><Button variant="secondary" disabled={inv.data?.next_offset==null} onClick={()=>setOffset(inv.data.next_offset)}>Next</Button></div>
     </div>
   </Panel>}
   {mode==='deploy'&&<Panel title="Reserve architecture revision"><div className="panel-body stack">
     <p>Select a saved blueprint. This creates a durable allocation batch for its modeled resources; it does not start a deployment worker.</p>
     {history.isPending&&<Loading label="Loading saved revisions"/>}{history.error&&<ErrorNotice error={history.error} retry={()=>void history.refetch()}/>}
     <Field label="Saved revision"><select value={selectedRevision} onChange={e=>setSelectedRevision(e.target.value)}><option value="">Choose a saved revision</option>{revisions.map(v=><option value={v.revision} key={v.revision}>Revision {v.revision} · {dateTime(v.created_at)}</option>)}</select></Field>
     {selected&&<><div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Resource</th><th>Type</th><th>Units</th><th>Quote / hr</th></tr></thead><tbody>{selected.graph.resources.map(r=><tr key={r.id}><td>{r.label}</td><td>{r.kind}</td><td>{r.replicas}</td><td>{usd(r.hourly_microusd===null?null:r.hourly_microusd*r.replicas)}</td></tr>)}</tbody></table></div><strong>Batch hourly quote: {usd(selectedTotal)}</strong></>}
     <div className="row-actions"><Button variant="secondary" onClick={()=>void navigate({to:projectPath(scope.wid,scope.pid,scope.environment,'twin') as any})}><Network size={15}/> Open Canvas</Button><Button disabled={!canWrite||!selected||selectedTotal===null||remaining===null||selectedTotal>remaining||busy} onClick={()=>{if(selected&&selectedTotal!==null){allocation.reset();setReview({key:crypto.randomUUID(),revision:selected.revision,total:selectedTotal});}}}>Review allocation</Button></div>
     <p className="small muted">The same revision cannot have two active allocation batches. Release its existing resources before reserving it again.</p>
     <Button variant="ghost" onClick={()=>void navigate({to:projectPath(scope.wid,scope.pid,scope.environment,'infra-inventory') as any})}><History size={15}/> View recorded allocations</Button>
   </div></Panel>}
   {mode==='forecast'&&forecast&&<>
     <Panel title="Planning cap"><div className="panel-body stack"><p>Applies to the selected project and environment. It is separate from ARC credit spending limits.</p><div className="arc-infra-form"><Field label="Maximum reserved USD / hour"><input disabled={!canWrite||busy} inputMode="decimal" placeholder={forecast.budget.hourly_cap_microusd===null?'Set hourly cap':String(forecast.budget.hourly_cap_microusd/1e6)} value={budgetInput} onChange={e=>{if(budgetVersion===null)setBudgetVersion(forecast.budget.version);setBudgetInput(e.target.value);}}/></Field></div><div className="row-actions"><Button disabled={!canWrite||busy||budgetAmount===null||budgetVersion===null||budgetAmount<forecast.reserved_hourly_microusd} onClick={()=>{if(budgetAmount!==null&&budgetVersion!==null)budget.mutate({hourly_cap_microusd:budgetAmount,expected_version:budgetVersion});}}>Save planning budget</Button><Button variant="secondary" disabled={busy} onClick={()=>{setBudgetInput('');setBudgetVersion(null);budget.reset();refresh();}}>Reset</Button></div>{budget.error&&<ErrorNotice error={budget.error}/>}</div></Panel>
     <div className="arc-infra-section"><Panel title="Reservation exposure history" action={<select aria-label="Reporting window" value={hours} onChange={e=>setHours(Number(e.target.value))}><option value={24}>24 hours</option><option value={48}>48 hours</option><option value={168}>7 days</option></select>}><div className="panel-body stack">
       <p>Historical what-if exposure: quote × elapsed reservation time, stopping at release. It is not usage, an invoice or actual cash spend.</p><div className="arc-infra-grid"><div className="arc-infra-stat"><span>Modeled window exposure</span><strong>{usd(Number(forecast.planned_exposure_microusd_seconds)/3600)}</strong></div><div className="arc-infra-stat"><span>ARC infrastructure charges recorded</span><strong>{usd(forecast.actual_arc_infrastructure_charge_microusd)}</strong><small>Provider spend: unknown</small></div></div>
       <div className="arc-hourly-chart" role="img" aria-label="Modeled hourly reservation exposure, details in the table">{forecast.buckets.map(b=><div key={b.start} className={'arc-hourly-bar'+(b.partial?' partial':'')} title={dateTime(b.start)+' · '+usd(b.planned_microusd_seconds/3600)}><span style={{height:(100*b.planned_microusd_seconds/Math.max(1,...forecast.buckets.map(x=>x.planned_microusd_seconds)))+'%'}}/></div>)}</div>
       <div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Hour (UTC)</th><th>Modeled exposure</th></tr></thead><tbody>{[...forecast.buckets].reverse().map(b=><tr key={b.start}><td>{new Date(b.start*1000).toISOString().slice(0,16).replace('T',' ')}{b.partial?' · partial':''}</td><td>{usd(b.planned_microusd_seconds/3600)}</td></tr>)}</tbody></table></div>
       <Button variant="secondary" onClick={()=>void navigate({to:workspacePath(scope.wid,'hourly-spend') as any})}>Open actual ARC usage</Button>
     </div></Panel></div>
   </>}
   <Modal open={formOpen&&!review} onClose={()=>{if(!busy)setFormOpen(false);}} title="Create resource reservation" description="Define the allocation request and enter an all-in hourly quote. Do not enter passwords, tokens or connection strings.">
    <div className="stack">
     <div className="arc-infra-form"><Field label="Resource type"><select disabled={mode!=='all'} value={form.kind} onChange={e=>setForm(v=>({...v,kind:e.target.value as Kind}))}>{kinds.map(k=><option key={k} value={k}>{labels[k]}</option>)}</select></Field><Field label="Resource name"><input value={form.label} maxLength={80} onChange={e=>setForm(v=>({...v,label:e.target.value}))}/></Field><Field label="Units"><input type="number" min={1} max={32} step={1} value={form.units} onChange={e=>setForm(v=>({...v,units:e.target.value}))}/></Field><Field label="Quoted USD per unit / hour"><input inputMode="decimal" placeholder="0.125" value={form.rate} onChange={e=>setForm(v=>({...v,rate:e.target.value}))}/></Field><Field label="Provider (planning label)"><input value={form.provider} maxLength={80} onChange={e=>setForm(v=>({...v,provider:e.target.value}))}/></Field><Field label="Region (planning label)"><input value={form.region} maxLength={80} onChange={e=>setForm(v=>({...v,region:e.target.value}))}/></Field></div>
     <Field label="Configuration profile" hint={profiles[form.kind]}><input maxLength={120} value={form.profile} onChange={e=>setForm(v=>({...v,profile:e.target.value}))}/></Field>
     <p>Hourly total: <strong>{usd(preview)}</strong> · 30 days: {usd(preview===null?null:preview*720)}</p>
     <Button disabled={!canWrite||!formValid||remaining===null||preview===null||preview>remaining||busy} onClick={beginReview}>Review reservation</Button>
    </div>
   </Modal>
   <Modal open={review!==null} onClose={()=>{if(!busy){setReview(null);allocation.reset();refresh();}}} title="Confirm logical allocation" description="This reserves only planning budget. No funds are held, no cloud resources are created and no provider is contacted.">
     {review&&<div className="stack"><p>Requested quote: <strong>{usd(review.total)} / hour</strong></p><p>30-day continuous estimate: {usd(review.total*720)}</p><p className="small muted">If the request fails, retry from this confirmation using the same request key. Before starting a new request, refresh the inventory to check whether the earlier request was recorded.</p>{allocation.error&&<ErrorNotice error={allocation.error}/>}<div className="row-actions"><Button variant="secondary" disabled={busy} onClick={()=>{setReview(null);allocation.reset();refresh();}}>Back</Button><Button disabled={busy||!canWrite} busy={allocation.isPending} onClick={()=>allocation.mutate(review)}>{allocation.error?'Retry same request':'Confirm reservation'}</Button></div></div>}
   </Modal>
   <Modal open={releaseId!==null} onClose={()=>{if(!busy)setReleaseId(null);}} title="Release reservation" description="Remove this line from the planning budget. The immutable quote and release timestamp remain in history. No external infrastructure is stopped or deleted.">{release.error&&<ErrorNotice error={release.error}/>}<div className="row-actions"><Button variant="secondary" disabled={busy} onClick={()=>setReleaseId(null)}>Cancel</Button><Button variant="danger" disabled={busy||!canWrite} busy={release.isPending} onClick={()=>{if(releaseId)release.mutate(releaseId);}}>Release reservation</Button></div></Modal>
 </>;
}
