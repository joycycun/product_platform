import {useEffect,useState} from 'react';
type Account={id:string;name:string;role:string;roles:string[];product_lines:string[];project_ids:string[];product_ids:string[];active:boolean};
type Named={id:string;name:string;product_line?:string;line?:string};
const roleNames:{[key:string]:string}={product:'产品',sales:'销售',marketing:'市场',engineering:'研发',support:'技术支持／售后',test:'测试',release:'发布',contractor:'结构外包'};
export default function Accounts({request,currentUserId,onSessionRevoked}:{request:(path:string,body?:any)=>Promise<any>;currentUserId?:string;onSessionRevoked?:()=>void}){
 const [accounts,A]=useState<Account[]>([]),[projects,P]=useState<Named[]>([]),[products,Products]=useState<Named[]>([]),[unclassified,Unclassified]=useState<Named[]>([]);
 const [id,Id]=useState(''),[name,Name]=useState(''),[password,Password]=useState(''),[roles,Roles]=useState<string[]>(['sales']),[lines,Lines]=useState<string[]>([]),[projectIds,ProjectIds]=useState<string[]>([]),[productIds,ProductIds]=useState<string[]>([]),[active,Active]=useState(true),[busy,Busy]=useState(false),[error,ErrorText]=useState(''),[notice,Notice]=useState('');
 const [classifications,Classifications]=useState<Record<string,string>>({});
 const [approverProject,ApproverProject]=useState(''),[approverDecision,ApproverDecision]=useState('formal_release'),[approverMap,ApproverMap]=useState<Record<string,string[]>>({}),[approverIds,ApproverIds]=useState<string[]>([]);
 async function load(){const result=await request('/admin/accounts');A(result.accounts);P(result.projects);Products(result.products||[]);Unclassified(result.unclassified_projects||[])}
 useEffect(()=>{load().catch(e=>ErrorText(e.message))},[]);
 useEffect(()=>{if(approverProject)request('/admin/projects/'+approverProject+'/approvers').then(ApproverMap).catch(e=>ErrorText(e.message))},[approverProject]);
 useEffect(()=>{ApproverIds(approverMap[approverDecision]||[])},[approverMap,approverDecision]);
 function reset(){Id('');Name('');Password('');Roles(['sales']);Lines([]);ProjectIds([]);ProductIds([]);Active(true)}
 function edit(a:Account){Id(a.id);Name(a.name);Password('');Roles(a.roles?.length?a.roles:[a.role].filter(x=>x!=='admin'));Lines(a.product_lines||[]);ProjectIds(a.project_ids||[]);ProductIds(a.product_ids||[]);Active(Boolean(a.active));ErrorText('');Notice('')}
 function toggle(value:string,list:string[],set:(next:string[])=>void){set(list.includes(value)?list.filter(x=>x!==value):[...list,value])}
 async function save(e:React.FormEvent){e.preventDefault();Busy(true);ErrorText('');Notice('');try{
  if(!roles.length)throw Error('请至少选择一个业务角色');
  await request('/admin/accounts'+(id?'/'+id:''),{...(!id?{name}:{}),role:roles[0],roles,product_lines:lines,project_ids:projectIds,product_ids:productIds,active,password});
  if(id&&id===currentUserId){onSessionRevoked?.();return}
  await load();reset();Notice('账户配置已保存；该账户须重新登录。');
 }catch(e:any){ErrorText(e.message)}finally{Busy(false)}}
 return <><p>管理员配置业务角色、PA/PBX 产品线及具体项目或产品授权。旧项目须先由管理员明确归类，平台不会根据名称猜测产品线。</p>
 {error&&<p className="error" role="alert">{error}</p>}{notice&&<p className="notice" role="status">{notice}</p>}
 {!!unclassified.length&&<article><h3>待归类的旧项目</h3>{unclassified.map(project=><div className="account-row" key={project.id}><strong>{project.name}</strong><select aria-label={'归类 '+project.name} value={classifications[project.id]||''} onChange={e=>Classifications({...classifications,[project.id]:e.target.value})}><option value="">选择产品线</option><option value="PA">PA</option><option value="PBX">PBX</option></select><button disabled={busy||!classifications[project.id]} onClick={async()=>{Busy(true);ErrorText('');try{await request('/admin/projects/'+project.id+'/classify',{product_line:classifications[project.id]});await load();Notice('项目已归类；请检查成员的产品线授权。')}catch(e:any){ErrorText(e.message)}finally{Busy(false)}}}>确认归类</button></div>)}</article>}
 <div className="grid"><article><h3>{id?'编辑账户':'添加账户'}</h3><form onSubmit={save}>
 <label>登录账户<input required minLength={2} maxLength={80} value={name} disabled={!!id} onChange={e=>Name(e.target.value)}/></label>
 <label>{id?'重置密码（留空保留原密码）':'初始密码（至少 8 位）'}<input type="password" required={!id} minLength={8} value={password} onChange={e=>Password(e.target.value)}/></label>
 <fieldset><legend>业务角色（可多选）</legend>{Object.entries(roleNames).map(([key,label])=><label className="check" key={key}><input type="checkbox" checked={roles.includes(key)} onChange={()=>toggle(key,roles,Roles)}/>{label}</label>)}</fieldset>
 <fieldset><legend>可访问产品线</legend>{['PA','PBX'].map(line=><label className="check" key={line}><input type="checkbox" checked={lines.includes(line)} onChange={()=>{toggle(line,lines,Lines);ProjectIds(projectIds.filter(pid=>projects.find(p=>p.id===pid)?.product_line!==line));ProductIds(productIds.filter(pid=>products.find(p=>p.id===pid)?.line!==line))}}/>{line}</label>)}</fieldset>
 <fieldset><legend>可访问项目</legend>{projects.filter(p=>lines.includes(p.product_line||'')).map(p=><label className="check" key={p.id}><input type="checkbox" checked={projectIds.includes(p.id)} onChange={()=>toggle(p.id,projectIds,ProjectIds)}/>{p.name} · {p.product_line}</label>)}</fieldset>
 <fieldset><legend>可访问产品档案</legend>{products.filter(p=>lines.includes(p.line||'')).map(p=><label className="check" key={p.id}><input type="checkbox" checked={productIds.includes(p.id)} onChange={()=>toggle(p.id,productIds,ProductIds)}/>{p.name} · {p.line}</label>)}</fieldset>
 <label className="check"><input type="checkbox" checked={active} onChange={e=>Active(e.target.checked)}/>启用账户</label>
 <button disabled={busy}>{id?'保存配置':'创建账户'}</button>{id&&<button type="button" className="secondary" onClick={reset}>取消编辑</button>}
 </form></article><article><h3>已有账户 · {accounts.length}</h3>{accounts.map(a=><div className="account-row" key={a.id}><div><strong>{a.name}</strong><p>{a.role==='admin'?'管理员 · ':''}{(a.roles||[]).map(r=>roleNames[r]||r).join('、')||'未配置业务角色'} · {a.active?'启用':'停用'}</p><small>{a.product_lines?.join('、')||'无产品线'} · {a.project_ids?.length||0} 个项目 · {a.product_ids?.length||0} 个产品</small></div><button disabled={busy} onClick={()=>edit(a)}>配置</button></div>)}</article></div>
 <article><h3>项目指定评审人与发布人员</h3><p>未指定时按项目角色执行；设置后仅名单内且同时具备对应业务角色的成员可以确认。</p><label>项目<select value={approverProject} onChange={e=>ApproverProject(e.target.value)}><option value="">选择项目</option>{projects.map(p=><option value={p.id} key={p.id}>{p.name} · {p.product_line}</option>)}</select></label>{approverProject&&<form onSubmit={async e=>{e.preventDefault();try{await request('/admin/projects/'+approverProject+'/approvers',{decision:approverDecision,user_ids:approverIds});ApproverMap({...approverMap,[approverDecision]:approverIds});Notice('指定审批人已保存')}catch(ex:any){ErrorText(ex.message)}}}><label>审批节点<select value={approverDecision} onChange={e=>ApproverDecision(e.target.value)}>{[['scope_approval','需求范围'],['technical_feasibility','技术可行'],['prd_approval','PRD 基线'],['test_handoff_review','研发移交'],['test_conclusion','测试结论'],['verification','验证'],['release_review','发布评审'],['release_approval','发布批准'],['formal_release','正式发布']].map(([key,label])=><option value={key} key={key}>{label}</option>)}</select></label><fieldset><legend>指定人员</legend>{accounts.filter(a=>a.active&&a.project_ids.includes(approverProject)).map(a=><label className="check" key={a.id}><input type="checkbox" checked={approverIds.includes(a.id)} onChange={()=>toggle(a.id,approverIds,ApproverIds)}/>{a.name} · {(a.roles||[]).map(r=>roleNames[r]||r).join('、')}</label>)}</fieldset><button>保存指定人员</button></form>}</article>
 </>
}
