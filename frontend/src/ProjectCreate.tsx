import {useState} from 'react';
const split=(value:string)=>Array.from(new Set(value.split(/[、,，;；]/).map(x=>x.trim()).filter(Boolean)));
export default function ProjectCreate({request,onCreated,line}:{request:(path:string,body?:any)=>Promise<any>;onCreated:(id:string)=>void;line:string}){
 const [name,Name]=useState(''),[technical,Technical]=useState(''),[components,Components]=useState(''),[constraints,Constraints]=useState(''),[scenario,Scenario]=useState(''),[market,Market]=useState(''),[start,Start]=useState(''),[end,End]=useState(''),[model,Model]=useState(''),[owner,Owner]=useState(''),[busy,Busy]=useState(false),[error,ErrorText]=useState('');
 const tech=split(technical),parts=split(components);
 return <form onSubmit={async e=>{e.preventDefault();ErrorText('');Busy(true);try{const p=await request('/projects',{product_line:line,name,product_name:name,product_model:model,target_scenario:scenario,target_market:market,plan_start:start,plan_end:end,owner,direction:[...tech,...parts].join('、'),technical_keywords:tech,component_keywords:parts,constraints,project_type:'new'});onCreated(p.id)}catch(e:any){ErrorText(e.message)}finally{Busy(false)}}}>
 <label>项目名称<input required minLength={2} value={name} onChange={e=>Name(e.target.value)}/></label>
 <label>暂定型号<input value={model} onChange={e=>Model(e.target.value)}/></label>
 <label>目标场景<input value={scenario} onChange={e=>Scenario(e.target.value)}/></label>
 <label>目标市场<input value={market} onChange={e=>Market(e.target.value)}/></label><div className="grid"><label>计划开始<input type="date" value={start} onChange={e=>Start(e.target.value)}/></label><label>计划完成<input type="date" value={end} onChange={e=>End(e.target.value)}/></label></div>
 <label>负责人<input value={owner} onChange={e=>Owner(e.target.value)}/></label>
 <label>主要技术方向关键词（用、分隔）<input required value={technical} onChange={e=>Technical(e.target.value)} placeholder="SIP广播、网络音频、声学告警"/></label>
 <label>产品涵盖部件关键词（用、分隔）<input required value={components} onChange={e=>Components(e.target.value)} placeholder="扬声器、警示灯、主控板"/></label>
 <p>识别的技术方向：{tech.join('、')||'待填写'}；产品部件：{parts.join('、')||'待填写'}</p>
 <label>技术 / 成本 / 时间约束<textarea value={constraints} onChange={e=>Constraints(e.target.value)}/></label>
 {error&&<p className="error" role="alert">{error}</p>}<button disabled={busy||!tech.length||!parts.length}>创建项目</button>
 </form>
}
