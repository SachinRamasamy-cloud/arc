import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveScope} from './scope.ts';
const projects=[{id:'a'},{id:'b'},{id:'archived',archived:true}];
test('workspace pages preserve selected live project',()=>{assert.deepEqual(resolveScope(projects,undefined,undefined,{pid:'b',environment:'live'}),{pid:'b',environment:'live',invalid:false});});
test('explicit route overrides stored context',()=>{assert.deepEqual(resolveScope(projects,'a','test',{pid:'b',environment:'live'}),{pid:'a',environment:'test',invalid:false});});
test('unavailable explicit route never silently falls back',()=>{for(const id of ['missing','archived'])assert.equal(resolveScope(projects,id,'live',null).invalid,true);assert.equal(resolveScope(projects,'a','invalid',null).invalid,true);assert.equal(resolveScope(projects,'missing','live',null).pid,'');});
test('no saved scope falls back only to eligible project and test',()=>{assert.deepEqual(resolveScope(projects,undefined,undefined,{pid:'missing',environment:'live'}),{pid:'a',environment:'test',invalid:false});assert.equal(resolveScope([],undefined,undefined,null).pid,'');});
