import {BookOpen, Box, CheckCircle2, Code2, Headphones, LayoutGrid, PenLine, Rocket} from 'lucide-react';
import type {NavPage} from './navigation';

const icons=[LayoutGrid,Box,PenLine,Code2,CheckCircle2,Rocket,Headphones,BookOpen];
const descriptions:Record<number,{english:string;summary:string;hint:string;stage:string}>={
  1:{english:'PRODUCT PORTFOLIO',summary:'统一查看产品档案、项目与版本，以及它们在生命周期中的位置。',hint:'从产品档案进入项目、历史资料与正式版本。',stage:'产品与项目'},
  2:{english:'PRODUCT DESIGN',summary:'从竞品与客户需求出发，形成有依据的功能方案和 PRD。',hint:'先确认需求和基准，再推进功能方案与 PRD。',stage:'需求与方案'},
  3:{english:'ENGINEERING',summary:'分配研发任务，跟踪评估、设计文件、评审和样机集成。',hint:'让设计资料与研发任务、样机版本对应。',stage:'研发与设计'},
  4:{english:'QUALITY ASSURANCE',summary:'按已确认的需求执行测试，记录结果、问题与复测。',hint:'每项测试结果都关联用例、样机与证据。',stage:'测试与问题'},
  5:{english:'RELEASE',summary:'整理交付资料，完成评审，锁定并发布正式版本。',hint:'资料齐备、评审通过和正式发布分别记录。',stage:'准备与发布'},
  6:{english:'IN MARKET',summary:'收集在售反馈，管理问题和版本改进，发起下一轮迭代。',hint:'把真实使用反馈带回产品设计。',stage:'反馈与迭代'},
  7:{english:'KNOWLEDGE BASE',summary:'沉淀已有产品资料与可复用部件，核对来源并控制 AI 使用。',hint:'引用准确的资料版本，让产品决策可追溯。',stage:'资料与部件'},
};

export function NavigationIcon({index,size=19}:{index:number;size?:number}){
  const Icon=icons[index]||LayoutGrid;
  return <Icon size={size} strokeWidth={1.8} aria-hidden="true"/>;
}

export function ModuleIntro({index,title,line,project,pages,activeTab,onNavigate}:{index:number;title:string;line:string;project:string;pages:NavPage[];activeTab:number;onNavigate:(id:number)=>void}){
  const copy=descriptions[index];
  if(!copy)return null;
  return <div className="module-intro">
    <div className="module-overview"><div><span className="module-kicker">模块概览 · {copy.english}</span><h2>{title} · 工作流</h2><p>{copy.summary}</p></div><span className="module-line">{line} 产品线</span></div>
    <section className="module-flow-card" aria-label={title+'业务流程'}><div className="module-flow-heading"><div><h2>业务流程</h2><p>{copy.hint}</p></div><span className="flow-count">{pages.length} 个工作区</span></div>
      <div className="subnav" aria-label="二级菜单">{pages.map(page=><button key={page.id} className={activeTab===page.id?'active':'secondary'} onClick={()=>onNavigate(page.id)} aria-current={activeTab===page.id?'page':undefined}>{page.label}</button>)}</div>
    </section>
    <div className="module-current"><span className="module-current-icon"><NavigationIcon index={index} size={18}/></span><div><small>当前工作区</small><strong>{pages.find(page=>page.id===activeTab)?.label||copy.stage}</strong></div><span className="module-current-project">{project||'选择项目后查看实际记录'}</span></div>
  </div>
}

export function JourneyCards({groups,onNavigate}:{groups:{index:number;label:string;pages:NavPage[]}[];onNavigate:(id:number)=>void}){
  return <div className="journey-cards">{groups.filter(group=>group.index>=2).map((group,index)=><button key={group.label} className={'journey-card'+(index===0?' current':'')} onClick={()=>onNavigate(group.pages[0].id)}>
    <span className="journey-icon"><NavigationIcon index={group.index}/></span><strong>{group.label}</strong><small>{descriptions[group.index]?.stage}</small><span className="journey-action">查看流程</span>
  </button>)}</div>
}
