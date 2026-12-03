import {useState} from 'react';
import {RecordContent,StructuredEditor} from './BusinessUI';
type Row={id:string;kind:string;data:any;created_at:string};
export default function ProposalWorkspace({pid,rows,mode,role,roles,request,refresh}: {pid:string;rows:Row[];mode:string;role:string;roles?:string[];request:(path:string,body?:any)=>Promise<any>;refresh:()=>Promise<any>}){
 const [busy,Busy]=useState(false),[error,ErrorText]=useState('');
 const tone=rows.filter(r=>r.kind==='product_tone').at(-1);
 const allNeeds=rows.filter(r=>r.kind==='need');const superseded=new Set(allNeeds.map(r=>r.data.supersedes).filter(Boolean));
 const needs=allNeeds.filter(r=>!superseded.has(r.id)&&r.data.tone_id===tone?.id);
 const ready=needs.length>0&&needs.every(r=>r.data.status==='confirmed');
 const allPlans=rows.filter(r=>r.kind==='proposal');const replaced=new Set(allPlans.map(r=>r.data.supersedes).filter(Boolean));
 const activeNeedIds=needs.map(r=>r.id).sort().join(',');
 const current=allPlans.filter(r=>ready&&!replaced.has(r.id)&&r.data.tone_id===tone?.id&&(r.data.need_ids||[]).slice().sort().join(',')===activeNeedIds);
 const key=current.at(-1)?.data.generation_key;
 const plans=current.filter(r=>r.data.generation_key===key);
 const historical=allPlans.filter(r=>!plans.includes(r));
 const selection=rows.filter(r=>r.kind==='selection').at(-1);
 const canProduct=roles?roles.includes('product'):['owner','product'].includes(role);
 const canReview=roles?roles.some(r=>['product','engineering'].includes(r)):['owner','product','engineering'].includes(role);
 async function run(action:()=>Promise<any>){Busy(true);ErrorText('');try{let result=await action();if(result?.job_id){for(;;){await new Promise(resolve=>setTimeout(resolve,800));const job=await request('/jobs/'+result.job_id);if(job.status==='failed')throw Error(job.error);if(job.status==='completed'){result=job.result;break}}}await refresh();return result}catch(e:any){ErrorText(e.message)}finally{Busy(false)}}
 return <><p>当前基调下的全部需求确认后，由产品经理一键生成方案。相同输入只保留一批方案；每个方案先显示关键内容，展开后评审。</p>{error&&<p className="error" role="alert">{error}</p>}
 <div className="toolbar">{canProduct&&<button disabled={busy||!ready} onClick={()=>run(()=>request(`/projects/${pid}/proposals/generate`,{mode}))}>一键生成功能方案</button>}<span>{needs.filter(r=>r.data.status==='confirmed').length} / {needs.length} 条需求已确认</span></div>
 {!ready&&<p className="notice">请先确认当前基调下的全部需求；不采用的需求可在需求页删除。</p>}
 {plans.map((r,i)=><details className="proposal-card" key={r.id}><summary><strong>{r.data.name}</strong><span>{r.data.features?.length||0} 项功能 · {r.data.component_recommendations?.length||0} 项部件建议</span>{selection?.data.proposal_id===r.id&&<span className="badge">最终方案</span>}</summary><div className="need-body"><RecordContent row={r} records={rows}/>{canReview&&<><details><summary>调整功能方案</summary><StructuredEditor value={{name:r.data.name,features:r.data.features}} onSave={v=>run(()=>request(`/projects/${pid}/proposals/${r.id}/revise`,v))}/></details><details><summary>提交评审</summary><StructuredEditor value={{target_id:r.id,discipline:'产品与工程',conclusion:'待评估',comment:''}} label="提交评审" onSave={v=>run(()=>request(`/projects/${pid}/reviews`,v))}/></details></>}{rows.filter(x=>x.kind==='review'&&x.data.target_id===r.id).map(x=><p key={x.id}>{x.data.discipline} · {x.data.conclusion}：{x.data.comment}</p>)}{canProduct&&<button disabled={busy} onClick={()=>run(()=>request(`/projects/${pid}/proposals/${r.id}/select`,{}))}>确认最终方案并生成 PRD</button>}</div></details>)}
 {!!historical.length&&<details><summary>查看历史方案版本 · {historical.length}</summary>{historical.map(r=><details key={r.id}><summary>{r.data.name} · {r.created_at}</summary><RecordContent row={r} records={rows}/></details>)}</details>}
 </>
}
