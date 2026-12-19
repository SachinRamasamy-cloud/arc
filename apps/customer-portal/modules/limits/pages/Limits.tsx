import React,{useEffect,useState} from 'react';
import {PageHead,Panel,Button,Field,Loading,ErrorNotice,InlineNote} from '@arc/ui';
import {moneyMicros,parseUsdMicros} from '@arc/client';
import {useScope,useApi,useAction} from '../../../app/platform';
export function Limits(){
 const s=useScope(),q=useApi(['limits',s.pid],`/projects/${s.pid}/limits`);
 const [form,setForm]=useState<any>(null),[error,setError]=useState('');
 useEffect(()=>{if(q.data){const c=q.data.configured;setForm({rpm:c.rpm,concurrency:c.concurrency,monthly_cap_usd:String(c.monthly_cap_microusd/1_000_000),retention_hours:c.retention_hours});}},[q.data]);
 const save=useAction(`/projects/${s.pid}/limits`,'PATCH','Limits saved. New admissions use the updated policy.');
 return <><PageHead eyebrow="PROTECT" title="Limits & budgets" description="Set a direct USD spending limit for this project."/>
 {q.error?<ErrorNotice error={q.error}/>:q.isLoading?<Loading/>:null}
 {form&&q.data&&<div className="settings-layout"><Panel title="Project policy"><form className="panel-body stack" onSubmit={e=>{
 e.preventDefault();const cap=parseUsdMicros(form.monthly_cap_usd,q.data.ceiling.monthly_cap_microusd);
 if(cap===null){setError('Enter a valid USD amount with up to four decimal places.');return;}
 setError('');save.mutate({body:{rpm:form.rpm,concurrency:form.concurrency,retention_hours:form.retention_hours,monthly_cap_microusd:cap}});
 }}>
 {([['rpm','Requests per minute',1],['concurrency','Concurrent jobs',1],['retention_hours','Output retention · hours',1]] as const).map(([key,label,min])=><Field key={key} label={label} hint={'Platform maximum: '+q.data.ceiling[key]}><input type="number" min={min} max={q.data.ceiling[key]} value={form[key]} onChange={e=>setForm({...form,[key]:Number(e.target.value)})} required/></Field>)}
 <Field label="Monthly spending cap (USD)" hint={'Platform maximum: '+moneyMicros(q.data.ceiling.monthly_cap_microusd)} error={error||undefined}><input inputMode="decimal" value={form.monthly_cap_usd} onChange={e=>setForm({...form,monthly_cap_usd:e.target.value})} required/></Field>
 {save.error&&<ErrorNotice error={save.error}/>}<Button busy={save.isPending}>Save policy</Button></form></Panel>
 <Panel title="How enforcement works"><div className="panel-body stack"><p>Workspace wallet funds, project spending limits and credential restrictions apply together.</p><InlineNote>Monthly project budgets reset by {q.data.reset}. A budget is a ceiling, not a deposit.</InlineNote><p className="muted">Reserved operations remain accounted for. Storage retention is separately metered.</p><div className="key-value"><span>Maximum file</span><strong>{q.data.file_limit_bytes.toLocaleString()} bytes</strong></div><div className="key-value"><span>Workspace storage quota</span><strong>{q.data.workspace_storage_bytes.toLocaleString()} bytes</strong></div></div></Panel></div>}</>;
}
