"""Traceable operational records for project phases and products in service."""
import json
from datetime import date
from fastapi import Depends, HTTPException
from pydantic import Field
from typing import Literal
from . import db, schemas as s, accounts, adapters

PROJECT_ROLES={
    'market_feedback':('product','marketing'),
    'support_feedback':('product','support'),
    'raw_requirement':('product','sales','marketing','support'),
    'engineering_task':('engineering',),
    'technical_assessment':('engineering',),
    'prototype_integration':('engineering',),
    'test_plan':('engineering','test'),
    'test_result':('engineering','support','test'),
    'issue':('product','engineering','support','test'),
    'pilot':('product','sales','support','test'),
    'release_preparation':('product','sales','marketing','engineering','support','release'),
    'delivery_material':('product','sales','marketing','support','release'),
    'test_handoff':('engineering',),
    'test_handoff_review':('test',),
    'test_case':('test',),
    'test_conclusion':('test',),
    'release_check':('product','release'),
    'release_review':('product','release'),
    'component_candidate':('product',),
    'component_assessment':('engineering',),
}
PRODUCT_ROLES={
    'known_issue':('product','engineering','support'),
    'support_feedback':('product','sales','support'),
    'improvement_request':('product','sales','marketing','support'),
}
Status=Literal['open','in_progress','blocked','pending_review','returned','completed','closed']

class ProjectItem(s.Strict):
    kind:Literal[tuple(PROJECT_ROLES)]
    title:str=Field(min_length=2,max_length=200)
    detail:str=Field(min_length=2,max_length=8000)
    source:str=Field(min_length=2,max_length=500)
    owner:str=Field(min_length=1,max_length=120)
    status:Status='open'
    due_date:str=''
    track:Literal['general','software','hardware','structure']='general'
    source_ids:list[str]=Field(default_factory=list,max_length=30)
    version_id:str=''
    previous_id:str=''
    need_ids:list[str]=Field(default_factory=list,max_length=50)
    prototype_id:str=''
    case_id:str=''
    result_id:str=''
    steps:str=Field(default='',max_length=4000)
    expected:str=Field(default='',max_length=4000)
    outcome:Literal['','passed','failed','blocked','not_run']=''
    severity:Literal['','low','medium','high','critical']=''
    fix_version:str=Field(default='',max_length=120)
    retest_result_id:str=''
    software_version:str=Field(default='',max_length=120)
    hardware_version:str=Field(default='',max_length=120)
    structure_version:str=Field(default='',max_length=120)
    batch:str=Field(default='',max_length=120)
    scope:str=Field(default='',max_length=3000)
    excluded_scope:str=Field(default='',max_length=3000)
    risk_decision:str=Field(default='',max_length=3000)
    catalog_id:str=''
    product_index:int=Field(default=0,ge=0)
    component_index:int=Field(default=0,ge=0)
    adoption:Literal['','candidate','adopted','replaced','rejected']=''
    target_version:str=Field(default='',max_length=120)
    assignee_id:str=''

class ProductItem(s.Strict):
    kind:Literal[tuple(PRODUCT_ROLES)]
    title:str=Field(min_length=2,max_length=200)
    detail:str=Field(min_length=2,max_length=8000)
    source:str=Field(min_length=2,max_length=500)
    owner:str=Field(min_length=1,max_length=120)
    status:Status='open'
    due_date:str=''
    version_id:str=''
    previous_id:str=''
    customer:str=Field(default='',max_length=200)
    scenario:str=Field(default='',max_length=2000)
    serial_number:str=Field(default='',max_length=200)
    impact:str=Field(default='',max_length=2000)
    category:Literal['','consultation','defect','improvement']=''
    priority:Literal['','low','medium','high','critical']=''
    target_version:str=Field(default='',max_length=120)
    feedback_ids:list[str]=Field(default_factory=list,max_length=100)
    resolution:str=Field(default='',max_length=4000)
    file_ids:list[str]=Field(default_factory=list,max_length=30)

class DraftCase(s.Strict):
    need_id:str
    title:str=Field(min_length=2,max_length=200)
    steps:str=Field(min_length=2,max_length=4000)
    expected:str=Field(min_length=2,max_length=4000)
class DraftCases(s.Strict):
    cases:list[DraftCase]=Field(default_factory=list,max_length=30)

def checked_due(value):
    if value:
        try:return date.fromisoformat(value).isoformat()
        except ValueError:raise ValueError('计划日期须为 YYYY-MM-DD')
    return ''

def current(rows):
    superseded={row['data'].get('previous_id') for row in rows}
    return [row for row in rows if row['id'] not in superseded]

def history_for(row,rows):
    index={item['id']:item for item in rows};history=[];seen=set();previous=row['data'].get('previous_id')
    while previous and previous not in seen and previous in index:
        seen.add(previous);item=index[previous];history.append(item);previous=item['data'].get('previous_id')
    return history

def register(app,user,access,product_access):
    @app.post('/api/projects/{pid}/test-cases/draft')
    def draft_cases(pid:str,b:s.Generation,u=Depends(user)):
        access(pid,u,roles=['test'])
        from . import main
        prd=db.latest(pid,'prd')
        if not prd:raise ValueError('请先保存 PRD 基线')
        needs=[r for r in main.current_needs(pid) if r['data'].get('status')=='confirmed']
        if not needs:raise ValueError('请先确认项目需求')
        context=main.agent_context(pid,u)
        if b.mode=='live':
            result=adapters.model_json('仅根据已确认需求与当前 PRD 草拟测试用例。每条用例必须引用输入 need_id，写出可执行步骤及可验证预期；草稿须由测试人员确认后执行。',
                {'needs':needs,'prd':prd,'project_context':context},DraftCases)['cases']
        else:
            result=[{'need_id':r['id'],'title':'验收：'+r['data']['title'],'steps':'按需求场景搭建样机并执行操作；具体条件待测试人员细化',
                     'expected':r['data'].get('acceptance_method') or r['data'].get('allocation',{}).get('acceptance','达到需求验收标准')} for r in needs[:12]]
        if any(item['need_id'] not in {r['id'] for r in needs} for item in result):raise ValueError('AI 用例引用了未确认需求')
        saved=[]
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            for item in result:
                saved.append(db.add(pid,'work_item',{'kind':'test_case','title':item['title'],'detail':'AI 草拟用例，待测试人员确认',
                    'source':'当前 PRD 与已确认需求','owner':u['name'],'status':'pending_review','need_ids':[item['need_id']],
                    'steps':item['steps'],'expected':item['expected'],'source_ids':[prd['id']],'provenance':'model' if b.mode=='live' else 'demo'},u['name'],c))
        return {'cases':saved,'status':'pending_review'}
    @app.get('/api/projects/{pid}/work-items')
    def project_items(pid:str,u=Depends(user)):
        access(pid,u)
        rows=current(db.rows(pid,'work_item'))
        if set(u['roles'])=={'contractor'}:
            return [r for r in rows if r['data'].get('kind')=='engineering_task' and r['data'].get('track')=='structure'
                    and r['data'].get('assignee_id')==u['id']]
        return rows

    @app.post('/api/projects/{pid}/work-items')
    def save_project_item(pid:str,b:ProjectItem,u=Depends(user)):
        allowed=PROJECT_ROLES[b.kind]
        contractor=set(u['roles'])=={'contractor'}
        if contractor:
            access(pid,u,roles=['contractor'])
            if b.kind!='engineering_task' or not b.previous_id:raise HTTPException(403,'外包人员只能更新被分配的结构任务')
            previous=db.record(b.previous_id,pid,'work_item')['data']
            if (previous.get('assignee_id')!=u['id'] or previous.get('track')!='structure' or
                b.status not in ('in_progress','pending_review','blocked') or
                any(getattr(b,key)!=previous.get(key,getattr(b,key)) for key in type(b).model_fields
                    if key not in ('detail','status','previous_id'))):
                raise HTTPException(403,'外包人员不能更改任务归属、范围或审批结论')
        else:
            access(pid,u,roles=[*allowed,*(['owner'] if 'product' in allowed else [])])
        if b.kind in ('test_handoff_review','test_conclusion','release_review'):
            accounts.designated(pid,b.kind,u['id'])
        checked_due(b.due_date)
        with db.connect() as c:
            project=c.execute('SELECT product_id FROM projects WHERE id=?',(pid,)).fetchone()
            if not project:raise HTTPException(404,'项目不存在')
            if b.version_id and not c.execute('SELECT 1 FROM release_versions WHERE id=? AND product_id=?',(b.version_id,project['product_id'])).fetchone():
                raise ValueError('关联版本不属于当前项目产品')
            for source_id in b.source_ids:
                if not c.execute('SELECT 1 FROM records WHERE id=? AND project_id=?',(source_id,pid)).fetchone():
                    raise ValueError('来源记录不属于当前项目')
            def linked(record_id,kind,subkind=''):
                row=c.execute('SELECT kind,data FROM records WHERE id=? AND project_id=?',(record_id,pid)).fetchone()
                if not row or row['kind']!=kind:raise ValueError('关联对象不存在或不属于当前项目')
                data=json.loads(row['data'])
                if subkind and data.get('kind')!=subkind:raise ValueError('关联对象类型不符')
                return data
            for need_id in b.need_ids:
                if linked(need_id,'need').get('status')!='confirmed':raise ValueError('测试或任务只能关联已确认需求')
            if b.kind=='engineering_task':
                if not b.need_ids or not b.target_version:raise ValueError('研发任务须关联已确认需求和目标版本')
                approved={r['decision'] for r in c.execute("SELECT decision FROM stage_events WHERE project_id=? AND status='completed'",(pid,))}
                if not {'scope_approval','prd_approval'}<=approved:raise ValueError('研发任务须基于已确认的需求范围和 PRD 基线')
                if b.assignee_id and not c.execute('''SELECT 1 FROM members m JOIN project_role_grants g ON g.project_id=m.project_id AND g.user_id=m.user_id
                    WHERE m.project_id=? AND m.user_id=? AND g.role='contractor' ''',(pid,b.assignee_id)).fetchone():
                    raise ValueError('外包任务负责人不属于当前项目')
            if b.kind=='prototype_integration' and not (b.batch and b.software_version and b.hardware_version and b.structure_version):
                raise ValueError('样机须填写批次和软件、硬件、结构版本')
            if b.kind=='test_handoff':
                linked(b.prototype_id,'work_item','prototype_integration')
                if not b.scope:raise ValueError('测试移交须明确功能范围')
            if b.kind=='test_handoff_review':
                if not b.source_ids or not any(linked(rid,'work_item').get('kind')=='test_handoff' for rid in b.source_ids):
                    raise ValueError('移交审核须引用测试移交包')
            if b.kind=='test_plan' and b.status=='completed':
                if not b.prototype_id or not b.scope:raise ValueError('完成测试计划须指定样机和测试范围')
                linked(b.prototype_id,'work_item','prototype_integration')
                reviews=[r for r in db.rows(pid,'work_item') if r['data'].get('kind')=='test_handoff_review' and r['data'].get('status')=='completed']
                if not any(b.prototype_id==linked(rid,'work_item','test_handoff').get('prototype_id') for review in reviews for rid in review['data'].get('source_ids',[])):
                    raise ValueError('测试计划须基于已审核的研发移交包')
            if b.kind=='test_case':
                if not b.need_ids or not b.steps or not b.expected:raise ValueError('用例须关联已确认需求、步骤和预期结果')
            if b.kind=='pilot' and b.case_id:
                linked(b.case_id,'work_item','test_case')
            if b.kind=='test_result':
                if linked(b.case_id,'work_item','test_case').get('status')!='completed':raise ValueError('测试用例须经测试人员确认')
                linked(b.prototype_id,'work_item','prototype_integration')
                if not b.outcome:raise ValueError('测试结果须填写执行结论')
                reviews=[r for r in db.rows(pid,'work_item') if r['data'].get('kind')=='test_handoff_review' and r['data'].get('status')=='completed']
                if not any(b.prototype_id==linked(rid,'work_item','test_handoff').get('prototype_id') for review in reviews for rid in review['data'].get('source_ids',[]) if c.execute('SELECT 1 FROM records WHERE id=? AND project_id=?',(rid,pid)).fetchone()):
                    raise ValueError('测试结果须基于已审核的研发移交包')
            if b.kind=='issue':
                if b.result_id and linked(b.result_id,'work_item','test_result').get('outcome')!='failed':raise ValueError('测试问题须关联失败结果')
                if b.status=='closed':
                    if not b.fix_version or not b.retest_result_id:raise ValueError('关闭问题须填写修复版本和复测结果')
                    if linked(b.retest_result_id,'work_item','test_result').get('outcome')!='passed':raise ValueError('关闭问题须通过复测')
            if b.kind=='test_conclusion':
                if not any(linked(rid,'work_item').get('kind')=='test_result' for rid in b.source_ids):raise ValueError('测试结论须引用执行结果')
            if b.kind=='release_review':
                if not b.risk_decision:raise ValueError('发布评审须明确未解决问题的风险决定')
                linked(b.result_id,'work_item','test_conclusion')
            if b.kind=='release_check' and b.status=='completed' and not b.source_ids:
                raise ValueError('发布检查完成须引用资料版本或测试结论')
            if b.kind in ('component_candidate','component_assessment'):
                from . import main, knowledge_control
                control=knowledge_control.latest(b.catalog_id)
                if b.kind=='component_candidate' and control and control['status'] in ('expired','disabled'):
                    raise ValueError('已过期或停用的资料不能新选为候选部件')
                catalogs={row['id']:row for row in main.authorized_catalogs(u)}
                item=catalogs.get(b.catalog_id)
                products=item['data'].get('products',[]) if item else []
                if b.product_index>=len(products) or b.component_index>=len(products[b.product_index].get('components',[])):
                    raise ValueError('候选部件版本不在授权知识目录内')
                if b.kind=='component_assessment' and b.adoption not in ('adopted','replaced','rejected'):
                    raise ValueError('研发须明确部件采用、替换或弃用')
                if b.kind=='component_assessment':
                    candidates=[linked(rid,'work_item') for rid in b.source_ids if c.execute(
                        "SELECT 1 FROM records WHERE id=? AND project_id=? AND kind='work_item'",(rid,pid)).fetchone()]
                    if not any(candidate.get('kind')=='component_candidate' and
                        (candidate.get('catalog_id'),candidate.get('product_index'),candidate.get('component_index'))==
                        (b.catalog_id,b.product_index,b.component_index) for candidate in candidates):
                        raise ValueError('部件评估须引用同一候选部件版本')
            if b.previous_id:
                previous=c.execute('SELECT data FROM records WHERE id=? AND project_id=? AND kind=?',(b.previous_id,pid,'work_item')).fetchone()
                if not previous or json.loads(previous['data']).get('kind')!=b.kind:raise ValueError('上一记录不属于相同项目和分类')
                if b.previous_id not in {row['id'] for row in current(db.rows(pid,'work_item'))}:raise HTTPException(409,'记录已有更新版本')
        extra={}
        if b.kind=='test_conclusion':
            latest=current(db.rows(pid,'work_item'))
            cases=[row for row in latest if row['data'].get('kind')=='test_case' and row['data'].get('status')=='completed']
            results=[row for row in latest if row['data'].get('kind')=='test_result']
            latest_results={}
            for row in results:latest_results[row['data'].get('case_id')]=row['data'].get('outcome')
            unresolved=[row for row in latest if row['data'].get('kind')=='issue' and row['data'].get('status')!='closed']
            if b.status=='completed' and unresolved and not b.risk_decision:
                raise ValueError('存在未关闭问题，须记录影响与风险处理决定')
            extra['coverage']={'confirmed_cases':len(cases),'executed_cases':sum(latest_results.get(row['id']) in ('passed','failed','blocked') for row in cases),
                               'passed_cases':sum(latest_results.get(row['id'])=='passed' for row in cases),'unresolved_issues':len(unresolved)}
        return db.add(pid,'work_item',b.model_dump()|extra|{'decision':'progress_record','source_line':u['line_scope']},u['name'])

    @app.get('/api/products/{product_id}/work-items')
    def product_items(product_id:str,u=Depends(user)):
        product_access(product_id,u)
        with db.connect() as c:
            rows=[dict(row)|{'data':json.loads(row['data'])} for row in c.execute('SELECT * FROM product_work_items WHERE product_id=? ORDER BY rowid',(product_id,))]
        return [row|{'history':history_for(row,rows)} for row in current(rows)]

    @app.post('/api/products/{product_id}/work-items')
    def save_product_item(product_id:str,b:ProductItem,u=Depends(user)):
        product_access(product_id,u,write=True,roles=PRODUCT_ROLES[b.kind])
        checked_due(b.due_date)
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if b.version_id and not c.execute('SELECT 1 FROM release_versions WHERE id=? AND product_id=?',(b.version_id,product_id)).fetchone():
                raise ValueError('关联版本不属于当前产品')
            if b.kind=='support_feedback':
                if not b.version_id or not b.category or not b.customer or not b.scenario:
                    raise ValueError('在售反馈须关联版本、客户、场景和分类')
                version=c.execute('SELECT kind FROM release_versions WHERE id=? AND product_id=?',(b.version_id,product_id)).fetchone()
                if not version or version['kind']!='formal':raise ValueError('在售反馈须关联正式发布版本')
            for feedback_id in b.feedback_ids:
                feedback=c.execute('SELECT data FROM product_work_items WHERE id=? AND product_id=? AND kind=?',(feedback_id,product_id,'support_feedback')).fetchone()
                if not feedback:raise ValueError('关联反馈不属于当前产品')
            for file_id in b.file_ids:
                if not c.execute('SELECT 1 FROM product_files WHERE id=? AND product_id=?',(file_id,product_id)).fetchone():
                    raise ValueError('附件版本不属于当前产品')
            if b.kind=='improvement_request' and not b.feedback_ids:
                raise ValueError('版本改进需求须关联客户原始反馈')
            if b.previous_id:
                previous=c.execute('SELECT data FROM product_work_items WHERE id=? AND product_id=?',(b.previous_id,product_id)).fetchone()
                if not previous or json.loads(previous['data']).get('kind')!=b.kind:raise ValueError('上一记录不属于相同产品和分类')
                newer=c.execute('SELECT 1 FROM product_work_items WHERE product_id=? AND json_extract(data,\'$.previous_id\')=?',(product_id,b.previous_id)).fetchone()
                if newer:raise HTTPException(409,'记录已有更新版本')
            row={'id':db.uid(),'product_id':product_id,'kind':b.kind,'data':b.model_dump()|{'decision':'progress_record','source_line':u['line_scope']},
                 'created_at':db.now(),'author':u['name']}
            c.execute('INSERT INTO product_work_items VALUES(?,?,?,?,?,?)',
                      (row['id'],product_id,b.kind,json.dumps(row['data'],ensure_ascii=False),row['created_at'],row['author']))
        return row
