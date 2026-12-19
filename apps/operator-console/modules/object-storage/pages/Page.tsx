import React,{useState} from 'react';
import {useMutation,useQueryClient} from '@tanstack/react-query';
import {Panel,Field,Button,Status,ErrorNotice,InlineNote} from '@arc/ui';
import {moneyMicros} from '@arc/client';
import {api} from '../../../app/platform';
export function ObjectStoragePage({d}:{d:any}){
 const cache=useQueryClient(),[bucket,setBucket]=useState(''),[day,setDay]=useState(''),[byteSeconds,setBytes]=useState(''),[a,setA]=useState('0'),[b,setB]=useState('0'),[evidence,setEvidence]=useState(''),[confirmed,setConfirmed]=useState(false);
 const submit=useMutation({mutationFn:()=>api.request('/object-storage/buckets/'+bucket+'/reviewed-usage',{method:'POST',json:{day:Date.parse(day+'T00:00:00Z')/1000,byte_seconds:byteSeconds,class_a:Number(a),class_b:Number(b),evidence,confirmed:true}}),onSuccess:()=>{setConfirmed(false);void cache.invalidateQueries({queryKey:['operator']});}});
 return <><Panel title="Provider buckets"><div className="panel-body stack">{d.items.map((r:any)=><div className="key-value" key={r.id}><button className="text-button" onClick={()=>{setBucket(r.id);setConfirmed(false);}}>{r.name} · {r.bucket}</button><Status value={r.state}/><strong>{moneyMicros(r.settled_microusd)}</strong><small>Unpaid {moneyMicros(r.unsettled_microusd)}</small></div>)}</div></Panel>
 <Panel title="Reviewed daily usage"><form className="panel-body stack" onSubmit={e=>{e.preventDefault();if(confirmed)submit.mutate();}}><InlineNote tone="warning">Use independently reconciled billable quantities, not estimates from sampled analytics. The same bucket and UTC day cannot be charged twice. Do not submit until the full day has closed.</InlineNote>
 <Field label="Bucket"><select value={bucket} onChange={e=>{setBucket(e.target.value);setConfirmed(false);}} required><option value="">Select bucket</option>{d.items.map((r:any)=><option value={r.id} key={r.id}>{r.name} · {r.bucket}</option>)}</select></Field>
 <Field label="UTC day"><input type="date" value={day} onChange={e=>{setDay(e.target.value);setConfirmed(false);}} required/></Field>
 <Field label="Verified storage byte-seconds"><input inputMode="numeric" pattern="0|[1-9][0-9]{0,37}" value={byteSeconds} onChange={e=>{setBytes(e.target.value);setConfirmed(false);}} required/></Field>
 <Field label="Class A billable requests"><input type="number" min="0" step="1" value={a} onChange={e=>{setA(e.target.value);setConfirmed(false);}} required/></Field>
 <Field label="Class B billable requests"><input type="number" min="0" step="1" value={b} onChange={e=>{setB(e.target.value);setConfirmed(false);}} required/></Field>
 <Field label="Reconciliation evidence reference"><input value={evidence} minLength={8} maxLength={160} onChange={e=>{setEvidence(e.target.value);setConfirmed(false);}} required/></Field>
 <label><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> I verified the bucket, day, quantities and evidence.</label>
 {submit.error&&<ErrorNotice error={submit.error}/>}
 {submit.data&&<p role="status">Reviewed charge {moneyMicros(submit.data.amount_microusd)} — {submit.data.state}</p>}
 <Button busy={submit.isPending} disabled={!confirmed||!bucket}>Record and settle</Button></form></Panel></>;
}
