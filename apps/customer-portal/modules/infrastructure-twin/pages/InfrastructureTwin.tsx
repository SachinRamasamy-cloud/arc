import React,{useState,useEffect,useMemo} from 'react';
import {ReactFlow,Background,Controls,MiniMap,Handle,Position,applyNodeChanges, type Node,type Edge,type NodeChange,type Connection,type NodeProps} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {useMutation,useQueryClient} from '@tanstack/react-query';
import {PageHead,Panel,Button,Field,InlineNote,ErrorNotice,Loading,Badge,CodeBlock} from '@arc/ui';
import {api,useScope,useApi,projectPath} from '../../../app/platform';
import {useNavigate} from '@tanstack/react-router';
import {allowed} from '@arc/client';
import {Server,Database,HardDrive,Network,Workflow,Boxes,Plus} from 'lucide-react';

type Kind='compute'|'gpu'|'database'|'cache'|'object-storage'|'load-balancer'|'worker';
type Resource={id:string;label:string;kind:Kind;replicas:number;service_ms:number;hourly_microusd:number|null;x:number;y:number};
type Dependency={source:string;target:string};
type Blueprint={resources:Resource[];edges:Dependency[]};
type Revision={revision:number;graph:Blueprint;created_at:number};
type Scenario={requests:number;arrival_interval_ms:number;failed_resource:string|null;lost_replicas:number};
type Result={model:string;requests:number;completed:number;blocked:number;p95_ms:number|null;mean_ms:number|null;makespan_ms:number;hourly_microusd:number|null;resources:{resource:string;healthy_replicas:number;visits:number;max_wait_ms:number;utilization?:number}[]};
type Optimized={status:string;evaluated:number;recommendation:null|{change:null|{resource:string;from:number;to:number};blueprint:Blueprint;result:Result}};
type Mode='design'|'simulation'|'optimization'|'history';
const kinds:Kind[]=['compute','gpu','database','cache','object-storage','load-balancer','worker'];
const example:Blueprint={resources:[
 {id:'api',label:'Application API',kind:'compute',replicas:2,service_ms:50,hourly_microusd:120000,x:30,y:100},
 {id:'db',label:'PostgreSQL',kind:'database',replicas:1,service_ms:25,hourly_microusd:80000,x:300,y:30},
 {id:'cache',label:'Redis',kind:'cache',replicas:1,service_ms:5,hourly_microusd:30000,x:300,y:200}
],edges:[{source:'api',target:'db'},{source:'api',target:'cache'}]};
const price=(n:number|null|undefined)=>n==null?'Unknown':new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:6}).format(n/1e6);
type ResourceNode=Node<{resource:Resource}>;
function ResourceCard({data,selected}:NodeProps<ResourceNode>){
 const r=data.resource;
 return <div className={'arc-twin-node'+(selected?' selected':'')}><Handle type="target" position={Position.Left}/><small>{r.kind}</small><strong>{r.label}</strong><span>{r.replicas} replicas · {r.service_ms} ms</span><span>{price(r.hourly_microusd)} / replica hr</span><Handle type="source" position={Position.Right}/></div>;
}
const nodeTypes={resource:ResourceCard};
function Results({result}:{result:Result}){
 return <Panel title="Modeled results"><div className="panel-body stack">
  <div className="arc-infra-grid"><div className="arc-infra-stat"><span>Completed</span><strong>{result.completed}/{result.requests}</strong><small>{result.blocked} blocked</small></div><div className="arc-infra-stat"><span>p95 latency</span><strong>{result.p95_ms==null?'Unavailable':result.p95_ms+' ms'}</strong><small>Mean: {result.mean_ms??'—'} ms</small></div><div className="arc-infra-stat"><span>Configured hourly cost</span><strong>{price(result.hourly_microusd)}</strong><small>Entered quotes · provisioned replicas</small></div><div className="arc-infra-stat"><span>Experiment makespan</span><strong>{(result.makespan_ms/1000).toFixed(3)} s</strong><small>Includes final queue drain</small></div></div>
  <div className="arc-infra-table-wrap"><table className="arc-infra-table"><thead><tr><th>Resource</th><th>Healthy replicas</th><th>Visits</th><th>Max wait</th><th>Utilization</th></tr></thead><tbody>{result.resources.map(r=><tr key={r.resource}><td>{r.resource}</td><td>{r.healthy_replicas}</td><td>{r.visits}</td><td>{r.max_wait_ms} ms</td><td>{r.utilization==null?'—':(r.utilization*100).toFixed(1)+'%'}</td></tr>)}</tbody></table></div>
  <p className="small muted">Deterministic queue model. These are estimates, not measured latency, availability or provider charges.</p>
 </div></Panel>;
}
export function InfrastructureTwin({mode}:{mode:Mode}){
 const scope=useScope(),navigate=useNavigate(),cache=useQueryClient(),base='/projects/'+scope.pid+'/infrastructure',suffix='?environment='+scope.environment;
 const key=['infrastructure-blueprints',scope.pid,scope.environment];
 const history=useApi(key,base+'/blueprints'+suffix);
 const versions=(history.data?.items||[]) as Revision[];
 const [graph,setGraph]=useState<Blueprint>(example),[revision,setRevision]=useState(0),[initialized,setInitialized]=useState(false);
 const [selected,setSelected]=useState('api'),[kind,setKind]=useState<Kind>('compute');
 const [scenario,setScenario]=useState<Scenario>({requests:200,arrival_interval_ms:50,failed_resource:null,lost_replicas:1});
 const [budget,setBudget]=useState(400000),[target,setTarget]=useState(100);
 const [importText,setImportText]=useState(''),[localError,setLocalError]=useState('');
 const [dirty,setDirty]=useState(false);
 useEffect(()=>{if(history.isSuccess&&!initialized){const latest=versions[0];if(latest){setGraph(latest.graph);setRevision(latest.revision);setSelected(latest.graph.resources[0].id);}setInitialized(true);}},[history.isSuccess,initialized,versions]);
 useEffect(()=>{if(!dirty)return;const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue='';};window.addEventListener('beforeunload',warn);return()=>window.removeEventListener('beforeunload',warn);},[dirty]);
 const save=useMutation({mutationFn:()=>api.request<Revision & {changes:unknown}>(base+'/blueprints'+suffix,{method:'POST',json:{graph,expected_revision:revision}}),onSuccess:(d:Revision)=>{setRevision(d.revision);setDirty(false);void cache.invalidateQueries({queryKey:key});}});
 const simulation=useMutation({mutationFn:async()=>await api.request(base+'/simulate'+suffix,{method:'POST',json:{graph,scenario}}) as Result});
 const optimizer=useMutation({mutationFn:async()=>await api.request(base+'/optimize'+suffix,{method:'POST',json:{graph,scenario,constraints:{budget_microusd_hour:budget,max_p95_ms:target}}}) as Optimized});
 const busy=save.isPending||simulation.isPending||optimizer.isPending;
 function edit(next:Blueprint){setGraph(next);setDirty(true);save.reset();simulation.reset();optimizer.reset();}
 function updateResource(id:string,patch:Partial<Resource>){edit({...graph,resources:graph.resources.map(r=>r.id===id?{...r,...patch}:r)});}
 function loadGraph(next:Blueprint){edit(next);setSelected(next.resources[0]?.id||'');setScenario(s=>({...s,failed_resource:null}));}
 const nodes=useMemo<ResourceNode[]>(()=>graph.resources.map(r=>({id:r.id,type:'resource',position:{x:r.x,y:r.y},data:{resource:r},selected:r.id===selected})),[graph,selected]);
 const edges:Edge[]=graph.edges.map(e=>({id:e.source+'>'+e.target,source:e.source,target:e.target}));
 function changeNodes(changes:NodeChange<ResourceNode>[]){
  if(busy)return;
  const next=applyNodeChanges(changes.filter(c=>c.type==='position'||c.type==='select'),nodes);
  const selection=changes.find(c=>c.type==='select'&&c.selected);
  if(selection&&'id'in selection)setSelected(selection.id);
  if(changes.some(c=>c.type==='position'))edit({...graph,resources:graph.resources.map(r=>{const n=next.find(n=>n.id===r.id);return n?{...r,x:Math.max(-10000,Math.min(10000,Math.round(n.position.x))),y:Math.max(-10000,Math.min(10000,Math.round(n.position.y)))}:r;})});
 }
 function connect(c:Connection){if(busy||!c.source||!c.target||c.source===c.target||graph.edges.some(e=>e.source===c.source&&e.target===c.target)||graph.edges.length>=128)return;edit({...graph,edges:[...graph.edges,{source:c.source,target:c.target}]});}
 function add(resourceKind=kind){if(graph.resources.length>=24)return;let n=1;while(graph.resources.some(r=>r.id===resourceKind+'-'+n))n++;const id=resourceKind+'-'+n;edit({...graph,resources:[...graph.resources,{id,label:resourceKind+' '+n,kind:resourceKind,replicas:1,service_ms:50,hourly_microusd:null,x:30+(graph.resources.length%3)*270,y:100+Math.floor(graph.resources.length/3)*150}]});setSelected(id);}
 function remove(){if(graph.resources.length<=1)return;const remaining=graph.resources.filter(r=>r.id!==selected);loadGraph({resources:remaining,edges:graph.edges.filter(e=>e.source!==selected&&e.target!==selected)});}
 function importBlueprint(){
  try{const candidate=JSON.parse(importText) as Blueprint;
   if(!Array.isArray(candidate.resources)||!Array.isArray(candidate.edges)||candidate.resources.length<1||candidate.resources.length>24||candidate.edges.length>128)throw Error();
   const ids=new Set<string>();for(const r of candidate.resources){if(!r||typeof r.id!=='string'||!r.id.match(/^[a-z][a-z0-9-]{0,39}$/)||ids.has(r.id)||typeof r.label!=='string'||!kinds.includes(r.kind)||![r.replicas,r.service_ms,r.x,r.y].every(Number.isSafeInteger)||r.replicas<1||r.replicas>32||r.service_ms<1||r.service_ms>60000||Math.abs(r.x)>10000||Math.abs(r.y)>10000||(r.hourly_microusd!==null&&(!Number.isSafeInteger(r.hourly_microusd)||r.hourly_microusd<0||r.hourly_microusd>100000000)))throw Error();ids.add(r.id);}
   for(const e of candidate.edges)if(!e||!ids.has(e.source)||!ids.has(e.target))throw Error();
   loadGraph(candidate);setLocalError('');
  }catch{setLocalError('Invalid blueprint structure. Use the exported JSON schema; server validation checks graph connectivity and cycles.');}
 }
 function download(){const url=URL.createObjectURL(new Blob([JSON.stringify(graph,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='arc-blueprint.json';a.click();URL.revokeObjectURL(url);}
 const current=graph.resources.find(r=>r.id===selected);
 if(history.isPending)return <Loading label="Loading infrastructure revisions"/>;
 if(history.error)return <ErrorNotice error={history.error} retry={()=>void history.refetch()}/>;
 const heading={design:'Infrastructure Canvas',simulation:'Simulator & Failure Lab',optimization:'Capacity Optimizer',history:'Architecture Versions'}[mode];
 return <>
  <PageHead eyebrow="INFRASTRUCTURE TWIN" title={heading} description="One versioned resource graph for architecture planning, queue simulation and cost-aware recommendations." action={<Badge tone="neutral">Planning only</Badge>}/>
  <InlineNote>Sample graphs and entered hourly quotes are hypothetical. No resources are created, stopped, billed or modified by this tool. Live mode here is an isolated planning scope.</InlineNote>
  <div className="filter-row"><span className="muted">Revision {revision||'unsaved'} · {scope.environment} {dirty?'· unsaved edits — save before leaving Architecture':''}</span><Button variant="secondary" disabled={busy} onClick={download}>Export blueprint</Button><Button disabled={busy||!initialized||revision>=100||!dirty&&revision>0} busy={save.isPending} onClick={()=>save.mutate()}>Save new revision</Button>{allowed(scope.role,'finance')&&<Button variant="secondary" disabled={busy||dirty||revision===0} onClick={()=>void navigate({to:projectPath(scope.wid,scope.pid,scope.environment,'deploy-requests') as any})}>Review allocation</Button>}</div>
  {save.error&&<ErrorNotice error={save.error}/>}
  {save.data&&<InlineNote>Revision {save.data.revision} saved. {save.data.changes?'Configuration diff recorded.':'Initial snapshot.'}</InlineNote>}
  {mode==='history'&&Boolean(save.data?.changes)&&<CodeBlock language="json" code={JSON.stringify(save.data?.changes,null,2)}/>}
  {mode==='design'&&<>
   <div className="arc-twin-palette" aria-label="Resource palette">{kinds.map(k=>{const Icon=k==='database'||k==='cache'?Database:k==='object-storage'?HardDrive:k==='load-balancer'?Network:k==='worker'?Workflow:k==='gpu'?Boxes:Server;return <button className="arc-twin-tool" type="button" key={k} disabled={busy||graph.resources.length>=24} onClick={()=>add(k)}><Icon size={17}/><span>{k.replaceAll('-',' ')}</span><Plus size={13}/></button>;})}</div>
   <div className="arc-twin-layout">
    <Panel title="Resource graph"><div className="arc-twin-canvas"><ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} onNodesChange={changeNodes} onConnect={connect} onNodeClick={(_,n)=>setSelected(n.id)} nodesDraggable={!busy} nodesConnectable={!busy} deleteKeyCode={null} fitView colorMode="dark"><Background/><Controls/><MiniMap pannable zoomable nodeColor="#52525b" maskColor="rgba(9,9,11,.6)"/></ReactFlow></div><div className="panel-body stack"><Field label="Resource type"><select value={kind} onChange={e=>setKind(e.target.value as Kind)}>{kinds.map(k=><option key={k}>{k}</option>)}</select></Field><Button variant="secondary" disabled={busy||graph.resources.length>=24} onClick={()=>add()}>Add resource</Button><p className="small muted">Connect each dependency by dragging from a source handle to a target handle. Graph must have one entry and no cycles.</p></div></Panel>
    <Panel title="Resource configuration"><div className="panel-body stack">{current&&<>
     <Field label="Label"><input disabled={busy} maxLength={80} value={current.label} onChange={e=>updateResource(current.id,{label:e.target.value})}/></Field>
     <Field label="Replicas"><input disabled={busy} type="number" min={1} max={32} value={current.replicas} onChange={e=>updateResource(current.id,{replicas:Number(e.target.value)})}/></Field>
     <Field label="Modeled service time (ms)"><input disabled={busy} type="number" min={1} max={60000} value={current.service_ms} onChange={e=>updateResource(current.id,{service_ms:Number(e.target.value)})}/></Field>
     <Field label="Quoted USD / replica hour"><input disabled={busy} type="number" min="0" max="100" step="0.000001" value={current.hourly_microusd==null?'':current.hourly_microusd/1e6} onChange={e=>updateResource(current.id,{hourly_microusd:e.target.value===''?null:Math.round(Number(e.target.value)*1e6)})}/></Field>
     <Button variant="danger" disabled={busy||graph.resources.length<=1} onClick={remove}>Remove resource</Button>
    </>}<h3>Dependencies</h3>{graph.edges.map(e=><div className="row-actions" key={e.source+'>'+e.target}><span>{e.source} → {e.target}</span><Button variant="ghost" disabled={busy} onClick={()=>edit({...graph,edges:graph.edges.filter(x=>x!==e)})}>Remove</Button></div>)}</div></Panel>
   </div>
   <Panel title="Import blueprint"><div className="panel-body stack"><Field label="Blueprint JSON"><textarea rows={5} maxLength={64000} value={importText} onChange={e=>setImportText(e.target.value)}/></Field>{localError&&<p role="alert">{localError}</p>}<Button variant="secondary" disabled={busy} onClick={importBlueprint}>Load into draft</Button></div></Panel>
  </>}
  {mode==='history'&&<Panel title="Immutable revisions"><div className="panel-body stack">{versions.length===0&&<p>No saved blueprints yet. Save a graph from the canvas.</p>}{versions.map(v=><div key={v.revision} className="key-value"><div><strong>Revision {v.revision}</strong><p className="small muted">{v.graph.resources.length} resources · {new Date(v.created_at*1000).toISOString()}</p></div><Button variant="secondary" disabled={busy} onClick={()=>loadGraph(v.graph)}>Load as draft</Button></div>)}<p className="small muted">Restoring an older configuration requires saving it as a new revision. Existing history is never overwritten.</p><CodeBlock language="json" code={JSON.stringify(graph,null,2)}/></div></Panel>}
  {(mode==='simulation'||mode==='optimization')&&<>
   <Panel title="Experiment scenario"><div className="panel-body stack"><p>{graph.resources.length} resources · {graph.edges.length} dependencies · {revision?'Saved revision '+revision:'Hypothetical sample'}{dirty?' with draft changes':''}</p><div className="arc-infra-form">
    <Field label="Requests"><input disabled={busy} type="number" min="1" max={mode==='optimization'?500:1000} value={scenario.requests} onChange={e=>{setScenario(s=>({...s,requests:Number(e.target.value)}));simulation.reset();optimizer.reset();}}/></Field>
    <Field label="Arrival interval (ms)"><input disabled={busy} type="number" min="1" max="60000" value={scenario.arrival_interval_ms} onChange={e=>{setScenario(s=>({...s,arrival_interval_ms:Number(e.target.value)}));simulation.reset();optimizer.reset();}}/></Field>
    <Field label="Simulated failure"><select disabled={busy} value={scenario.failed_resource||''} onChange={e=>{setScenario(s=>({...s,failed_resource:e.target.value||null}));simulation.reset();optimizer.reset();}}><option value="">None</option>{graph.resources.map(r=><option key={r.id} value={r.id}>{r.label}</option>)}</select></Field>
    <Field label="Lost replicas (entire experiment)"><input disabled={busy} type="number" min="1" max="32" value={scenario.lost_replicas} onChange={e=>{setScenario(s=>({...s,lost_replicas:Number(e.target.value)}));simulation.reset();optimizer.reset();}}/></Field>
    {mode==='optimization'&&<><Field label="Maximum hourly budget (USD)"><input disabled={busy} type="number" min="0" step="0.000001" value={budget/1e6} onChange={e=>{setBudget(Math.round(Number(e.target.value)*1e6));optimizer.reset();}}/></Field><Field label="Maximum p95 (ms)"><input disabled={busy} type="number" min="1" value={target} onChange={e=>{setTarget(Number(e.target.value));optimizer.reset();}}/></Field></>}
   </div><Button disabled={busy} busy={mode==='simulation'?simulation.isPending:optimizer.isPending} onClick={()=>mode==='simulation'?simulation.mutate():optimizer.mutate()}>{mode==='simulation'?'Run simulation':'Evaluate replica changes'}</Button>
   <p className="small muted">Each request visits all graph resources once. Forks execute independently and joins await all parents. Fixed service times, FIFO queues, no network delay or retries.</p></div></Panel>
   {(simulation.error||optimizer.error)&&<ErrorNotice error={simulation.error||optimizer.error}/>}
   {simulation.data&&<Results result={simulation.data}/>}
   {optimizer.data&&<><Panel title="Recommendation"><div className="panel-body stack"><p>{optimizer.data.evaluated} candidates evaluated. {optimizer.data.status==='missing_quotes'?'Enter a quote for every resource.':optimizer.data.status==='no_feasible_neighbor'?'No candidate satisfies both constraints in this bounded search.':optimizer.data.recommendation?.change?'Change '+optimizer.data.recommendation.change.resource+' replicas from '+optimizer.data.recommendation.change.from+' to '+optimizer.data.recommendation.change.to+'.':'The baseline is preferred.'}</p>
    <p className="small muted">Search covers baseline and a single replica increase/decrease at one resource. It does not prove global optimality.</p>
    {optimizer.data.recommendation&&<Button disabled={busy} variant="secondary" onClick={()=>loadGraph(optimizer.data!.recommendation!.blueprint)}>Apply to draft only</Button>}</div></Panel>{optimizer.data.recommendation&&<Results result={optimizer.data.recommendation.result}/>}</>}
  </>}
 </>;
}
