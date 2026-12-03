import {useState} from 'react';

export default function ProjectDelete({project,request,onDeleted}:{project:{id:string;name:string};request:(path:string,body?:any,method?:string)=>Promise<any>;onDeleted:()=>Promise<void>}){
 const [typed,Typed]=useState(''),[busy,Busy]=useState(false),[error,ErrorText]=useState('');
 return <details className="project-delete" key={project.id}>
  <summary>删除整个项目</summary>
  <p>这会永久删除该项目的需求、方案、PRD、评审、反馈、任务、上传文件及其他项目中指向它的资料引用。删除后无法恢复。</p>
  <label>输入项目名称以确认删除<input value={typed} onChange={e=>Typed(e.target.value)} autoComplete="off"/></label>
  {error&&<p className="error" role="alert">{error}</p>}
  <button className="danger" disabled={busy||typed!==project.name} onClick={async()=>{Busy(true);ErrorText('');try{await request('/projects/'+project.id,undefined,'DELETE');await onDeleted()}catch(e:any){ErrorText(e.message)}finally{Busy(false)}}}>永久删除项目</button>
 </details>
}
