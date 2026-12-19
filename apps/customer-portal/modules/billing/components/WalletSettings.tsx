import React,{useState} from 'react';
import {Button,Field,Loading,ErrorNotice} from '@arc/ui';
import {useApi,useScope,workspacePath} from '../../../app/platform';
import {WalletStatistics} from './WalletStatistics';
export function WalletSettings(){
 const s=useScope(),[environment,setEnvironment]=useState<'test'|'live'>('live'),[month,setMonth]=useState(new Date().toISOString().slice(0,7));
 const q=useApi(['wallet',s.wid,environment,month],`/workspaces/${s.wid}/wallet?environment=${environment}&month=${month}`,true,30_000);
 return <section className="stack" aria-label="Wallet and usage settings"><div className="flow-between"><h2>Wallet & usage statistics</h2><a className="button button-secondary" href={workspacePath(s.wid,'billing')}>Manage wallet</a></div>
 <div className="filter-row"><Field label="Environment"><select value={environment} onChange={e=>setEnvironment(e.target.value as 'test'|'live')}><option value="live">Live USD</option><option value="test">Sandbox</option></select></Field>
 <Field label="Usage month (UTC)"><input type="month" min="2020-01" max={new Date().toISOString().slice(0,7)} value={month} onChange={e=>{if(e.target.value)setMonth(e.target.value);}}/></Field>
 <Button variant="secondary" onClick={()=>void q.refetch()}>Refresh</Button></div>
 {q.isPending?<Loading label="Loading wallet statistics"/>:q.error?<ErrorNotice error={q.error} retry={()=>void q.refetch()}/>:<WalletStatistics stats={q.data.wallet}/>}
 </section>;
}
