import React,{useEffect,useState} from 'react';
import {useMutation,useQueryClient} from '@tanstack/react-query';
import {Plus,RefreshCw} from 'lucide-react';
import {PageHead,Panel,Button,Field,Status,Loading,ErrorNotice,InlineNote,useToast} from '@arc/ui';
import {moneyMicros,moneyMinor,dateTime,paymentDestination,parseUsdMinor} from '@arc/client';
import {api,useScope,useApi} from '../../../app/platform';
import {DataTable} from '../../analytics/components/Table';
import {WalletStatistics} from '../components/WalletStatistics';

export function Billing(){
 const s=useScope(),cache=useQueryClient(),toast=useToast();
 const [environment,setEnvironment]=useState<'test'|'live'>('live'),[month,setMonth]=useState(new Date().toISOString().slice(0,7));
 const [amount,setAmount]=useState('10.00'),[tab,setTab]=useState('transactions');
 const path=`/workspaces/${s.wid}`,prefix=`arc:wallet-topup:${s.wid}:`;
 const q=useApi(['billing',s.wid,environment,month],`${path}/billing?environment=${environment}&month=${month}`,true,15_000);
 const d=q.data,limits=d?.prices?.wallet,minor=parseUsdMinor(amount,limits?.maximum_minor??100_000);
 const valid=minor!==null&&minor>=(limits?.minimum_minor??100);
 // Keep one idempotency key per amount until the server confirms a terminal state.
 useEffect(()=>{if(!d?.payments)return;for(const p of d.payments){if(p.kind==='wallet_topup'&&['paid','failed','expired','review_required'].includes(p.state)){
  const key=prefix+p.amount_minor;
  try{const attempt=JSON.parse(sessionStorage.getItem(key)||'null');if(attempt?.paymentId===p.id)sessionStorage.removeItem(key);}catch{/* no stored attempt */}
 }}},[d?.payments,prefix]);
 const checkout=useMutation({mutationFn:async(value:number)=>{
   const key=prefix+value;let attempt:{key:string;paymentId?:string};
   try{attempt=JSON.parse(sessionStorage.getItem(key)||'null')||{key:crypto.randomUUID()};}catch{attempt={key:crypto.randomUUID()};}
   sessionStorage.setItem(key,JSON.stringify(attempt));
   const result=await api.request(path+'/wallet/topups',{method:'POST',json:{amount_minor:value,currency:'usd'},headers:{'Idempotency-Key':attempt.key}});
   if(result.url){sessionStorage.setItem(key,JSON.stringify({...attempt,paymentId:result.payment_id}));window.location.assign(paymentDestination(result.url));}
   else{sessionStorage.removeItem(key);toast(result.state==='paid'?'Your previous deposit is already confirmed. Select Add funds again for a new payment.':result.state==='expired'?'The previous payment session expired. Select Add funds again.':'Payment needs review. See payment history.');}
   return result;
 },onSuccess:()=>{void cache.invalidateQueries({queryKey:['billing',s.wid]});void cache.invalidateQueries({queryKey:['wallet',s.wid]});}});
 return <><PageHead eyebrow="BILLING & USAGE" title="Wallet & billing" description="Add USD funds, view actual service charges and track your workspace spending." action={<Button variant="secondary" onClick={()=>void q.refetch()}><RefreshCw size={14}/>Refresh</Button>}/>
 <div className="filter-row"><Field label="Environment"><select value={environment} onChange={e=>{setEnvironment(e.target.value as 'test'|'live');setTab('transactions');}}><option value="live">Live USD</option><option value="test">Sandbox · no cash value</option></select></Field>
 <Field label="Usage month (UTC)"><input type="month" min="2020-01" max={new Date().toISOString().slice(0,7)} value={month} onChange={e=>{if(e.target.value)setMonth(e.target.value);}}/></Field></div>
 {q.isPending?<Loading label="Loading wallet and usage"/>:q.error?<ErrorNotice error={q.error} retry={()=>void q.refetch()}/>:d&&<>
 {!d.prices_approved&&<InlineNote tone="warning">Preview service rates. Live top-ups are not enabled until pricing and payment configuration are approved.</InlineNote>}
 {environment==='live'&&d.wallet_summary?.ready&&<Panel title="Add funds"><form className="panel-body stack" onSubmit={e=>{e.preventDefault();if(valid&&minor!==null)checkout.mutate(minor);}}>
 <p>Choose an amount or enter your own. A verified $10 payment adds exactly $10 to this wallet. Service usage is deducted from the same balance.</p>
 <div className="row-actions">{[10,25,50,100].filter(v=>v*100>=(limits?.minimum_minor??100)&&v*100<=(limits?.maximum_minor??100000)).map(v=><Button key={v} variant="secondary" type="button" onClick={()=>setAmount(v.toFixed(2))}>{moneyMinor(v*100,'usd')}</Button>)}</div>
 <Field label="Amount to add (USD)" hint={'Allowed: '+moneyMinor(limits?.minimum_minor??100,'usd')+' – '+moneyMinor(limits?.maximum_minor??100000,'usd')}><input inputMode="decimal" value={amount} onChange={e=>setAmount(e.target.value)} required/></Field>
 <div className="key-value"><span>Wallet deposit after verified payment</span><strong>{valid&&minor!==null?moneyMinor(minor,'usd'):'—'}</strong></div>
 {checkout.error&&<ErrorNotice error={checkout.error}/>}
 <Button disabled={!valid||!d.wallet_topup_available} busy={checkout.isPending}><Plus size={14}/>Add funds with Stripe</Button>
 {!d.wallet_topup_available&&<p className="small muted">Top-ups are currently unavailable. No payment will be initiated.</p>}
 <small className="muted">Wallet funds are added only after confirmed payment. A return from Checkout is not payment confirmation. This development release does not configure taxes.</small>
 </form></Panel>}
 <WalletStatistics stats={d.wallet_summary}/>
 {d.wallet_summary.ready&&<>
 {d.storage_unsettled_microusd>0&&<InlineNote tone="warning">{moneyMicros(d.storage_unsettled_microusd)} of storage usage is awaiting settlement. New uploads are restricted until the balance is sufficient.</InlineNote>}
 <div className="tabs" role="tablist" aria-label="Wallet history">{['transactions',...(environment==='live'?['payments','invoices']:[])].map(name=><button key={name} role="tab" aria-selected={tab===name} onClick={()=>setTab(name)}>{name[0].toUpperCase()+name.slice(1)}</button>)}</div>
 <Panel>{tab==='transactions'&&<DataTable data={d.ledger} columns={[
 {accessorKey:'description',header:'Transaction'},{accessorKey:'amount_microusd',header:'Amount (USD)',cell:({getValue}:any)=>moneyMicros(getValue())},{accessorKey:'created_at',header:'Time',cell:({getValue}:any)=>dateTime(getValue())}]} empty="No wallet transactions in this month."/>}
 {tab==='payments'&&<DataTable data={d.payments.filter((p:any)=>p.kind==='wallet_topup')} columns={[{accessorKey:'id',header:'Reference'},{accessorKey:'amount_minor',header:'Deposit',cell:({row}:any)=>moneyMinor(row.original.amount_minor,row.original.currency)},{accessorKey:'state',header:'Status',cell:({getValue}:any)=><Status value={getValue()}/>},{accessorKey:'created_at',header:'Time',cell:({getValue}:any)=>dateTime(getValue())}]} empty="No wallet payments yet."/>}
 {tab==='invoices'&&<DataTable data={d.invoices} columns={[{accessorKey:'id',header:'Invoice'},{accessorKey:'amount_paid_minor',header:'Paid',cell:({row}:any)=>moneyMinor(row.original.amount_paid_minor,row.original.currency)},{accessorKey:'status',header:'Status'},{id:'link',header:'Document',cell:({row}:any)=>row.original.hosted_url?<a href={row.original.hosted_url} target="_blank" rel="noreferrer">Open invoice</a>:'—'}]} empty="Invoices appear after verified provider events."/>}</Panel>
 <Panel title="Product rates (USD)"><div className="panel-body stack">{d.prices.monetary_rates.map((r:any)=><div className="key-value" key={r.service+":"+r.unit}><span>{r.service} · {r.unit}</span><strong>{r.rate_microusd!==undefined?moneyMicros(r.rate_microusd):moneyMicros(r.base_microusd)+' base + '+moneyMicros(r.per_kib_microusd)+'/KiB'}</strong></div>)}<small className="muted">Rate version: {d.prices.version}. Estimates and planning quotes are not charges.</small></div></Panel>
 </>}</>}
 </>;
}
