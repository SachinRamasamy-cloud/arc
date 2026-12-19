export type ProjectRef={id:string;archived?:boolean};
export type SavedScope={pid:string;environment:'test'|'live'};
export function resolveScope(projects:ProjectRef[],explicitId:string|undefined,explicitEnvironment:string|undefined,saved:SavedScope|null){
 const eligible=projects.filter(p=>!p.archived);
 const invalid=Boolean(explicitId&&(!eligible.some(p=>p.id===explicitId)||!['test','live'].includes(explicitEnvironment||'')));
 const project=explicitId?eligible.find(p=>p.id===explicitId):eligible.find(p=>p.id===saved?.pid)||eligible[0];
 const environment=explicitEnvironment==='live'?'live':explicitEnvironment==='test'?'test':project?.id===saved?.pid&&saved?.environment==='live'?'live':'test';
 return {pid:invalid?'':project?.id||'',environment,invalid} as const;
}
export function readScope(key:string):SavedScope|null{
 try {const value=JSON.parse(sessionStorage.getItem(key)||'null');return value&&typeof value.pid==='string'&&['test','live'].includes(value.environment)?value:null;}catch{return null;}
}
export function saveScope(key:string,value:SavedScope){try{sessionStorage.setItem(key,JSON.stringify(value));}catch{/* explicit routes still preserve scope */}}
