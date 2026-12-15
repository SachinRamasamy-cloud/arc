import React,{useState} from 'react';
import {Server,Database,HardDrive,ArrowUpRight,BookOpen} from 'lucide-react';
import {useNavigate} from '@tanstack/react-router';
import {PageHead,Panel,Button,Field,InlineNote,Badge} from '@arc/ui';
import {allowed} from '@arc/client';
import {useScope,projectPath,workspacePath} from '../../../app/platform';
import {estimateQuoteHourly} from '../../billing/lib/hourly';

type Kind='nodes'|'databases'|'object-storage';
const definitions={
 nodes:{title:'Compute Nodes',description:'Plan CPU and GPU compute resources for your applications.',icon:Server,plural:'nodes',features:['Instance specifications and region','CPU/GPU selection and resource limits','Start, stop and terminate lifecycle','Provider status and hourly usage metering'],existing:'Managed processing is already available through the API. It is not an individually provisioned virtual machine.',destination:'playground',permission:'build',link:'Open API Playground'},
 databases:{title:'Databases',description:'Plan isolated managed database instances for your applications.',icon:Database,plural:'instances',features:['Database engine, version and region','Compute and storage capacity','Private networking and credentials','Backups, recovery and usage metering'],existing:'Application Records provides encrypted project-scoped JSON CRUD. It is not a managed SQL instance.',destination:'data',permission:'build',link:'Open Application Records'},
 'object-storage':{title:'Object Storage',description:'Plan general-purpose buckets for application files and objects.',icon:HardDrive,plural:'buckets',features:['Private buckets and object keys','Scoped access policies and signed URLs','Storage capacity and lifecycle rules','Storage, requests and egress metering'],existing:'Processing Files supports verified uploads, expiry and authorized downloads. General-purpose buckets are not yet available.',destination:'files',permission:'files',link:'Open Processing Files'},
} as const;

export function InfrastructurePage({kind}:{kind:Kind}){
 const scope=useScope(),navigate=useNavigate(),d=definitions[kind],Icon=d.icon;
 const [count,setCount]=useState('1'),[rate,setRate]=useState(''),[currency,setCurrency]=useState('USD');
 const result=rate.trim()&&count.trim()?estimateQuoteHourly(Number(count),Number(rate)):null;
 const formatted=(n:number)=>new Intl.NumberFormat('en',{style:'currency',currency,maximumFractionDigits:6}).format(n);
 const canOpen=allowed(scope.role,d.permission);
 return <>
  <PageHead eyebrow="INFRASTRUCTURE" title={d.title} description={d.description} action={<Badge tone="neutral">Planned</Badge>}/>
  <InlineNote tone="warning">Provider integration and resource provisioning are not configured. This page does not create infrastructure, charge credits, or display a live inventory.</InlineNote>
  <div className="arc-infra-grid">
   <Panel><div className="arc-infra-stat"><Icon size={22}/><span>Provisioning</span><strong>Not enabled</strong><small>Requires a configured provider and approved pricing</small></div></Panel>
   <Panel><div className="arc-infra-stat"><span>Current provider rate</span><strong>Not configured</strong><small>No live rate or resource spend is available for this service</small></div></Panel>
  </div>
  <Panel title="Available today"><div className="panel-body stack"><p>{d.existing}</p>
   {canOpen&&<div><Button variant="secondary" onClick={()=>void navigate({to:(scope.pid?projectPath(scope.wid,scope.pid,scope.environment,d.destination):workspacePath(scope.wid,'projects')) as any})}>{scope.pid?d.link:'Choose project'} <ArrowUpRight size={14}/></Button></div>}
  </div></Panel>
  <div className="arc-infra-section"><h2>Resource quote planner</h2><Panel><div className="panel-body stack"><p className="muted">Enter an independently obtained hourly quote. This is a local estimate, not ARC pricing or a purchase.</p>
   <div className="arc-infra-form">
    <Field label={`Number of ${d.plural}`}><input type="number" min="1" max="100000" step="1" value={count} onChange={e=>setCount(e.target.value)}/></Field>
    <Field label="Currency"><select value={currency} onChange={e=>setCurrency(e.target.value)}><option value="USD">USD</option><option value="INR">INR</option><option value="EUR">EUR</option></select></Field>
    <Field label="Quoted total rate per resource / hour"><input type="number" min="0" step="any" placeholder="Enter provider quote" value={rate} onChange={e=>setRate(e.target.value)}/></Field>
   </div>
   {rate.trim()&&result===null&&<p role="alert" className="error-text">Enter a valid non-negative rate and whole resource count.</p>}
   <div className="arc-infra-grid"><div className="arc-infra-stat"><span>Estimated hourly total</span><strong>{typeof result==='number'?formatted(result):'—'}</strong></div><div className="arc-infra-stat"><span>30-day continuous estimate</span><strong>{typeof result==='number'?formatted(result*720):'—'}</strong></div></div>
   <p className="small muted">Assumes continuous operation and an all-in hourly quote. Additional storage, request fees, egress, taxes and discounts are excluded unless included in your quote.</p>
  </div></Panel></div>
  <div className="arc-infra-section"><h2>Required for availability</h2><Panel><div className="panel-body"><ul className="arc-infra-list">{d.features.map(f=><li key={f}>{f}</li>)}</ul></div></Panel></div>
  <div className="arc-infra-section"><Button variant="secondary" onClick={()=>void navigate({to:workspacePath(scope.wid,'docs') as any})}><BookOpen size={15}/> Developer documentation</Button>{allowed(scope.role,'finance')&&<Button variant="ghost" onClick={()=>void navigate({to:workspacePath(scope.wid,'hourly-spend') as any})}>Hourly Spend</Button>}</div>
 </>;
}
