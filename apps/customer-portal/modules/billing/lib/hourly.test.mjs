import test from 'node:test';
import assert from 'node:assert/strict';
import {estimateHourly,estimateQuoteHourly} from './hourly.ts';
const rates=[{service:'processing',unit:'job step',base_milli:500,per_kib_milli:100},{service:'records',unit:'1,000 successful API operations',rate_milli:200},{service:'storage',unit:'GB-month',rate_milli:720}];
test('current-rate calculation does not round monthly meters per hour',()=>{
 assert.deepEqual(estimateHourly(rates,{steps:10,kib:2,recordOps:1000,storageGB:5}),{processingMilli:7000,recordsMilli:200,storageMilli:5,totalMilli:7205});
 assert.equal(estimateHourly(rates,{steps:1,kib:0,recordOps:1,storageGB:0})?.totalMilli,600.2);
});
test('missing rates and invalid quantities fail closed',()=>{
 const workload={steps:0,kib:0,recordOps:0,storageGB:0};
 assert.equal(estimateHourly([],workload),null);
 assert.equal(estimateHourly(rates,{...workload,steps:-1}),null);
 assert.equal(estimateHourly(rates,{...workload,recordOps:1.1}),null);
 assert.equal(estimateHourly(rates,{...workload,kib:NaN}),null);
 assert.equal(estimateHourly(rates,workload)?.totalMilli,0);
});
test('provider quote is an independent estimate',()=>{assert.equal(estimateQuoteHourly(2,.25),.5);assert.equal(estimateQuoteHourly(1.5,.25),null);assert.equal(estimateQuoteHourly(1,-1),null);});
