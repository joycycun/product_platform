import {useState} from 'react';
import {RecordContent,StructuredEditor} from './BusinessUI';

type Row={id:string;kind:string;data:any;created_at:string};

export default function ProposalWorkspace({pid,rows,mode,role,roles,request,refresh}:{pid:string;rows:Row[];mode:string;role:string;roles?:string[];request:(path:string,body?:any)=>Promise<any>;refresh:()=>Promise<any>}){
 const [busy,Busy]=useState(false),[error,ErrorText]=useState('');
 const tone=rows.filter(r=>r.kind==='product_tone').at(-1);
 const allNeeds=rows.filter(r=>r.kind==='need');
 const superseded=new Set(allNeeds.map(r=>r.data.supersedes).filter(Boolean));
 const needs=allNeeds.filter(r=>!superseded.has(r.id)&&r.data.tone_id===tone?.id);
 const confirmed=needs.filter(r=>r.data.status==='confirmed');
 const feedback=rows.filter(r=>r.kind==='feedback');
 const processed=new Set(needs.flatMap(r=>r.data.feedback_ids||[]));
 const missingFeedback=feedback.filter(r=>!processed.has(r.id));
 const ready=confirmed.length>0&&needs.every(r=>['confirmed','deferred','rejected'].includes(r.data.status))&&!missingFeedback.length;
 const allPlans=rows.filter(r=>r.kind==='proposal');
 const replaced=new Set(allPlans.map(r=>r.data.supersedes).filter(Boolean));
 const needIds=confirmed.map(r=>r.id).sort().join(',');
 const feedbackIds=feedback.map(r=>r.id).sort().join(',');
 const current=allPlans.filter(r=>ready&&!replaced.has(r.id)&&r.data.tone_id===tone?.id&&
   (r.data.need_ids||r.data.features?.flatMap((f:any)=>f.need_ids)||[]).slice().sort().join(',')===needIds&&
   (r.data.feedback_ids?r.data.feedback_ids.slice().sort().join(',')===feedbackIds:!feedback.some(f=>f.created_at>r.created_at)));
 const plan=current.at(-1);
 const historical=allPlans.filter(r=>r.id!==plan?.id);
 const selection=rows.filter(r=>r.kind==='selection').at(-1);
 const canProduct=roles?roles.includes('product'):['owner','product'].includes(role);
 const canReview=roles?roles.some(r=>['product','engineering'].includes(r)):['owner','product','engineering'].includes(role);
 const reviews=rows.filter(r=>r.kind==='review'&&r.data.target_id===plan?.id);
 async function run(action:()=>Promise<any>){Busy(true);ErrorText('');try{let result=await action();if(result?.job_id){for(;;){await new Promise(resolve=>setTimeout(resolve,800));const job=await request('/jobs/'+result.job_id);if(job.status==='failed')throw Error(job.error);if(job.status==='completed'){result=job.result;break}}}await refresh();return result}catch(e:any){ErrorText(e.message)}finally{Busy(false)}}
 function download(){if(!plan)return;const blob=new Blob([plan.data.document||''],{type:'text/markdown;charset=utf-8'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=(plan.data.name||'完整功能方案').replace(/[\\/:*?"<>|]/g,'_')+'.md';a.click();URL.revokeObjectURL(url)}
 return <div className="proposal-workspace"><p>全部需求确认后生成一份完整功能方案。文档整合所有需求、软硬件拆解、公司部件建议与验收内容，供产品经理和研发共同评审。</p>
 {error&&<p className="error" role="alert">{error}</p>}
 <div className="toolbar">{canProduct&&<button disabled={busy||!ready} onClick={()=>run(()=>request(`/projects/${pid}/proposals/generate`,{mode}))}>{plan?'更新完整功能方案':'生成完整功能方案'}</button>}<span>{confirmed.length} / {needs.length} 条需求已确认</span>{!!missingFeedback.length&&<span className="badge">{missingFeedback.length} 条反馈待进入需求</span>}</div>
 {!ready&&<p className="notice">请先在需求与拆解中处理新增反馈，并确认、暂缓或不采用全部待定需求。</p>}
 {!plan&&!!historical.length&&<p className="notice">当前需求或反馈已变化。请生成新版完整方案并重新评审；历史方案保留供追溯。</p>}
 {plan&&<article className="proposal-document-card"><div className="proposal-document-heading"><div><span className="badge">完整方案 · {plan.created_at.slice(0,10)}</span><h2>{plan.data.name}</h2><p>覆盖 {confirmed.length} 条已确认需求 · {plan.data.features?.length||0} 个功能组 · {plan.data.component_recommendations?.length||0} 项公司部件建议</p></div><div className="toolbar"><button className="secondary" onClick={download}>下载 Markdown</button>{selection?.data.proposal_id===plan.id&&<span className="badge">最终方案</span>}</div></div>
 <RecordContent row={plan} records={rows}/>
 {canReview&&<div className="proposal-actions"><details><summary>修订完整文档</summary><p>修订会创建新版本，原文档和评审记录继续保留。功能与需求关联保持当前版本。</p><StructuredEditor value={{name:plan.data.name,document:plan.data.document||'',features:plan.data.features}} onSave={v=>run(()=>request(`/projects/${pid}/proposals/${plan.id}/revise`,v))}/></details><details><summary>提交评审</summary><StructuredEditor value={{target_id:plan.id,discipline:'产品与工程',conclusion:'待评估',comment:''}} label="提交评审" onSave={v=>run(()=>request(`/projects/${pid}/reviews`,v))}/></details></div>}
 {reviews.map(r=><p key={r.id} className="proposal-review">{r.data.discipline} · {r.data.conclusion}：{r.data.comment}</p>)}
 {canProduct&&<button disabled={busy||selection?.data.proposal_id===plan.id} onClick={()=>run(()=>request(`/projects/${pid}/proposals/${plan.id}/select`,{}))}>{selection?.data.proposal_id===plan.id?'已确认最终方案':'确认最终方案并生成 PRD'}</button>}</article>}
 {!!historical.length&&<details className="proposal-history"><summary>历史方案版本 · {historical.length}</summary>{historical.slice().reverse().map(r=><details key={r.id}><summary>{r.data.name} · {r.created_at.slice(0,10)}</summary><RecordContent row={r} records={rows}/></details>)}</details>}
 </div>
}
