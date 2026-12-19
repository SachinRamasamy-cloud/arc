/** Route IDs remain stable; navigation labels and grouping are presentation. */
export type Destination={id:string;label:string;icon:string;permission:string;project:boolean;aliases?:string[]};
export type NavigationGroup={label:string;icon:string;items:Destination[]};
const item=(id:string,label:string,permission:string,project:boolean,aliases:string[]=[]):Destination=>({id,label,icon:id,permission,project,aliases});
export const quickLinks:Destination[]=[item('overview','Dashboard','read',false,['home','overview'])];
export const docsDestination=item('docs','Documentation','read',false,['API reference','OpenAPI','tutorial','quickstart']);
export const navigationGroups:NavigationGroup[]=[
 {label:'Overview',icon:'overview',items:[...quickLinks,item('projects','Projects','read',false,['create project'])]},
 {label:'Applications',icon:'services',items:[item('applications','Applications','read',true,['backend','container']),item('deploy-requests','Deployment Requests','read',true,['reserve architecture','deployment'])]},
 {label:'Infrastructure',icon:'nodes',items:[
  item('infra-inventory','Resource Inventory','read',true,['allocations','reservations']),
  item('nodes','Compute Nodes','read',true,['VM','GPU','server','compute']),
  item('databases','Databases','read',true,['PostgreSQL','SQL','managed database']),
  item('object-storage','Object Storage','read',true,['buckets','S3','blob storage']),
  item('gpu-nodes','GPU Nodes','read',true,['accelerator']),
  item('cache','Cache','read',true,['Redis']),
  item('networks','Private Networks','read',true,['VPC']),
  item('load-balancers','Load Balancers','read',true,['routing']),
  item('infra-workers','Workers','read',true,['background compute']),
  item('files','Processing Files','files',true,['R2','uploads','downloads']),
  item('data','Application Records','build',true,['JSON records','collections'])]},
 {label:'Architecture',icon:'twin',items:[
  item('twin','Infrastructure Canvas','build',true,['architecture','blueprint','graph']),
  item('twin-simulate','Simulator & Failure Lab','build',true,['simulation','chaos','capacity']),
  item('twin-optimize','Capacity Optimizer','build',true,['optimization','replicas','cost']),
  item('twin-history','Architecture Versions','build',true,['history','rollback','restore'])]},
 {label:'Developer Services',icon:'services',items:[
  item('services','API Catalog','read',false,['catalog','products','user management','authentication','realtime','scheduling']),
  item('playground','API Playground','build',true,['test API','validate JSON','CSV']),
  item('studio','Workflows','build',true,['visual studio','workflow graph']),
  item('keys','API Keys','keys',true,['credentials','secrets']),
  item('connect','Integrations','build',true,['SDK','base URL','code'])]},
 {label:'Operations',icon:'executions',items:[
  item('executions','Executions','build',true,['jobs','processing','runs']),
  item('logs','Request Logs','build',true,['debug','errors']),
  item('webhooks','Webhooks & Events','build',true,['SSE','streams']),
  item('analytics','Analytics','read',true,['performance','usage metrics'])]},
 {label:'Billing & Usage',icon:'billing',items:[
  item('infra-cost','Infrastructure Cost & Budget','finance',true,['resource quote','planning cap','reservation exposure']),
  item('hourly-spend','Hourly Spend','finance',false,['hourly cost','rates','spending']),
  item('billing','Usage & Billing','finance',false,['Stripe','wallet','top up','funds','payments','invoices','usage statistics']),
  item('limits','Limits & Budgets','security',true,['rate limits','quotas','spending cap'])]},
 {label:'Security',icon:'security',items:[
  item('security','Access Control','security',false,['MFA','2FA','access policies']),
  item('audit','Audit Logs','security',false,['activity history']),
  item('privacy','Data & Privacy','privacy',false,['retention','delete','encryption'])]},
 {label:'Settings',icon:'settings',items:[
  item('team','Team','read',false,['members','invite','roles']),
  item('notifications','Notifications','read',false,['alerts','email']),
  item('settings','Settings','read',false,['preferences','account'])]},
 {label:'Resources',icon:'docs',items:[docsDestination,item('support','Support','read',false,['contact','help','tickets'])]}
];
export function allDestinations():Destination[]{return navigationGroups.flatMap(g=>g.items);}
export function findGroup(section:string):string|undefined{return navigationGroups.find(g=>g.items.some(i=>i.id===section))?.label;}
export function searchDestinations(query:string,available:Destination[]):Destination[]{
 const term=query.trim().toLowerCase();if(!term)return available.slice(0,9);
 return available.filter(i=>[i.label,i.id,...(i.aliases||[])].some(v=>v.toLowerCase().includes(term))).slice(0,15);
}
