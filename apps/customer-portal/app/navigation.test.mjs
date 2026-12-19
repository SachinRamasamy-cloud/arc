import test from 'node:test';
import assert from 'node:assert/strict';
import {allDestinations,findGroup,searchDestinations,docsDestination} from './navigation.ts';

test('every portal destination is unique and docs is directly findable',()=>{
 const items=allDestinations();
 assert.equal(new Set(items.map(i=>i.id)).size,items.length);
 assert.equal(searchDestinations('openapi',items)[0].id,'docs');
 assert.equal(searchDestinations('invoice',items)[0].id,'billing');
 assert.equal(searchDestinations('invite',items)[0].id,'team');
 assert.equal(searchDestinations('R2',items)[0].id,'files');
});
test('workspace browsing does not require a project and protected operations do',()=>{
 const map=Object.fromEntries(allDestinations().map(i=>[i.id,i]));
 for(const id of ['overview','services','team','billing','docs','hourly-spend']) assert.equal(map[id].project,false,id);
 for(const id of ['studio','playground','keys','executions','nodes','databases','object-storage','infra-inventory','applications','deploy-requests','gpu-nodes','cache','networks','load-balancers','infra-workers','infra-cost']) assert.equal(map[id].project,true,id);
 assert.equal(map.team.permission,'read');
 assert.equal(findGroup('team'),'Settings');
 assert.equal(docsDestination.id,'docs');
 assert.equal(findGroup('nodes'),'Infrastructure');
 assert.equal(findGroup('hourly-spend'),'Billing & Usage');
 assert.equal(map['hourly-spend'].permission,'finance');
 assert.equal(searchDestinations('GPU',allDestinations())[0].id,'nodes');
});
test('navigation search remains bounded and returns no irrelevant items',()=>{
 const items=allDestinations();
 assert.deepEqual(searchDestinations('definitely-unknown',items),[]);
 assert.ok(searchDestinations('',items).length <= 9);
 assert.ok(searchDestinations('bill',items).every(i=>i.label.toLowerCase().includes('bill')||i.aliases?.some(a=>a.toLowerCase().includes('bill'))));
});


test('architecture planning routes are project scoped and grouped',()=>{
 const items=allDestinations();
 for(const id of ['twin','twin-simulate','twin-optimize','twin-history']){
  const item=items.find(i=>i.id===id);
  assert.equal(item?.project,true);assert.equal(item?.permission,'build');assert.equal(findGroup(id),'Architecture');
 }
 assert.equal(searchDestinations('blueprint',items)[0].id,'twin');
});


test('allocation destinations expose only project-scoped inventory and finance-only cost',()=>{
 const items=allDestinations();
 assert.equal(findGroup('deploy-requests'),'Applications');
 assert.equal(findGroup('infra-inventory'),'Infrastructure');
 assert.equal(items.find(i=>i.id==='infra-cost').permission,'finance');
 assert.equal(searchDestinations('reservation exposure',items)[0].id,'infra-cost');
});
