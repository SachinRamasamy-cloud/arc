export type Rates = {service:string;unit:string;rate_milli?:number;base_milli?:number;per_kib_milli?:number}[];
export type Workload={steps:number;kib:number;recordOps:number;storageGB:number};
export function estimateHourly(rates:Rates, workload:Workload){
 const {steps,kib,recordOps,storageGB}=workload;
 if(![steps,kib,recordOps,storageGB].every(n=>Number.isFinite(n)&&n>=0&&n<=1e9)||![steps,kib,recordOps].every(Number.isSafeInteger))return null;
 const processing=rates.find(r=>r.service==='processing'&&r.unit==='job step');
 const records=rates.find(r=>r.service==='records'&&r.unit==='1,000 successful API operations');
 const storage=rates.find(r=>r.service==='storage'&&r.unit==='GB-month');
 const values=[processing?.base_milli,processing?.per_kib_milli,records?.rate_milli,storage?.rate_milli];
 if(!values.every(v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0))return null;
 const [base,kibRate,recordRate,storageRate]=values as number[];
 const processingMilli=steps*(base+Math.max(1,kib)*kibRate);
 const recordsMilli=recordOps*recordRate/1000;
 const storageMilli=storageGB*storageRate/(30*24);
 const totalMilli=processingMilli+recordsMilli+storageMilli;
 if(!Number.isFinite(totalMilli)||totalMilli>Number.MAX_SAFE_INTEGER)return null;
 return {processingMilli,recordsMilli,storageMilli,totalMilli};
}
export function estimateQuoteHourly(count:number,unitHourly:number){
 if(!Number.isSafeInteger(count)||count<1||count>100000||!Number.isFinite(unitHourly)||unitHourly<0||unitHourly>1000000)return null;
 return count*unitHourly;
}
