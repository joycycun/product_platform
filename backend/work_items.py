"""Traceable operational records for project phases and products in service."""
import json
from datetime import date
from fastapi import Depends, HTTPException
from pydantic import Field
from typing import Literal
from . import db, schemas as s, accounts, adapters, pbx, handoffs, design_basis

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
    'pilot':('test',),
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
    software_area:Literal['','frontend','backend','app','integration','deployment']=''
    source_ids:list[str]=Field(default_factory=list,max_length=30)
    version_id:str=''
    previous_id:str=''
    need_ids:list[str]=Field(default_factory=list,max_length=50)
    prd_id:str=''
    prototype_id:str=''
    handoff_id:str=''
    device_id:str=Field(default='',max_length=120)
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
        history=db.rows(pid,'work_item')
        rows=current(history)
        if set(u['roles'])=={'contractor'}:
            return [r for r in rows if r['data'].get('kind')=='engineering_task' and r['data'].get('track')=='structure'
                    and r['data'].get('assignee_id')==u['id']]
        return [r|{'data':handoffs.resolved(r['data'],history)} if r['data'].get('kind')=='test_handoff' else r for r in rows]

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
            active_need_ids={r['id'] for r in design_basis.active(db.rows(pid,'need'))}
            for need_id in b.need_ids:
                if need_id not in active_need_ids:raise ValueError('请选择需求的当前版本')
                if linked(need_id,'need').get('status')!='confirmed':raise ValueError('测试或任务只能关联已确认需求')
            if b.kind=='engineering_task':
                if not b.target_version:raise ValueError('研发任务须填写目标版本')
                approved={r['decision'] for r in c.execute("SELECT decision FROM stage_events WHERE project_id=? AND status='completed'",(pid,))}
                if not {'scope_approval','prd_approval'}<=approved:raise ValueError('研发任务须基于已确认的需求范围和 PRD 基线')
                origin=linked(b.previous_id,'work_item','engineering_task') if b.previous_id else {}
                if origin.get('draft_id'):
                    prd=db.record(origin['prd_id'],pid,'prd')
                else:
                    prd=db.record(b.prd_id,pid,'prd') if contractor and b.prd_id else design_basis.approved_prd(pid,c)
                if not prd:raise ValueError('请先在产品设计阶段批准具体 PRD 版本')
                for rid in b.source_ids:
                    source=db.record(rid,pid)
                    if contractor:continue
                    if source['kind']=='prd':continue
                    if source['kind']!='company_reference':raise ValueError('任务依据仅可选择已确认需求及知识库引用资料')
                    from . import company_directory,knowledge_control
                    doc=c.execute('SELECT * FROM company_documents WHERE id=?',(source['data'].get('document_id'),)).fetchone()
                    control=knowledge_control.latest(doc['id']) if doc else None
                    if not control or control['status']!='verified' or not set(control['allowed_roles'])&set(u['roles']):raise ValueError('知识库资料版本须已核对且允许当前角色复用')
                    if not doc or not company_directory.visible_scope(doc['scope_type'],doc['scope_id'],u,access,product_access) or not knowledge_control.visible(doc['id'],u['roles']):
                        raise HTTPException(403,'无权引用此知识库资料版本')
                # The server selects the approved version, never a caller-supplied draft.
                b=b.model_copy(update={'prd_id':prd['id'],'source_ids':list(dict.fromkeys([prd['id']]+[rid for rid in b.source_ids if db.record(rid,pid)['kind']=='company_reference']))})
                if b.assignee_id and not c.execute('''SELECT 1 FROM members m JOIN project_role_grants g ON g.project_id=m.project_id AND g.user_id=m.user_id
                    WHERE m.project_id=? AND m.user_id=? AND g.role='contractor' ''',(pid,b.assignee_id)).fetchone():
                    raise ValueError('外包任务负责人不属于当前项目')
            if b.kind=='prototype_integration':
                raise ValueError('样机与系统集成工作区已合并，请在测试移交登记交付版本')
            if b.kind=='test_handoff':
                if b.prototype_id:
                    legacy=linked(b.prototype_id,'work_item','prototype_integration')
                    b=b.model_copy(update={key:getattr(b,key) or legacy.get(key,'') for key in handoffs.VERSION_FIELDS})
                if not b.software_version.strip():raise ValueError('测试移交须填写交付软件版本')
                if not (pbx.is_pbx(pid) and not pbx.hardware_change(pid)) and not (b.hardware_version.strip() and b.structure_version.strip()):
                    raise ValueError('测试移交须填写交付硬件和结构版本；复用时注明复用版本')
                if not b.scope.strip():raise ValueError('测试移交须明确功能范围')
                if not b.excluded_scope.strip():raise ValueError('测试移交须记录已知问题；没有已知问题时请明确填写“无”')
            def reviewed_handoff():
                if b.handoff_id:
                    linked(b.handoff_id,'work_item','test_handoff')
                    candidates={b.handoff_id}
                elif b.prototype_id:
                    linked(b.prototype_id,'work_item','prototype_integration')
                    candidates={r['id'] for r in db.rows(pid,'work_item') if r['data'].get('kind')=='test_handoff' and r['data'].get('prototype_id')==b.prototype_id}
                else:raise ValueError('请选择已审核的测试移交记录')
                reviews=current(db.rows(pid,'work_item'))
                candidates &= {r['id'] for r in reviews if r['data'].get('kind')=='test_handoff'}
                decision=next((r for r in reversed(reviews) if r['data'].get('kind')=='test_handoff_review' and candidates.intersection(r['data'].get('source_ids',[]))),None)
                if not decision or decision['data'].get('status')!='completed':
                    raise ValueError('测试须基于已审核的研发移交记录')
            if b.kind=='test_handoff_review':
                handoffs_ready={r['id'] for r in current(db.rows(pid,'work_item')) if r['data'].get('kind')=='test_handoff' and r['data'].get('status') in ('pending_review','completed')}
                if len(handoffs_ready.intersection(b.source_ids))!=1 or len(b.source_ids)!=1:
                    raise ValueError('请选择一条已提交的当前测试移交记录')
                if any(r['data'].get('kind')=='test_handoff_review' and b.source_ids[0] in r['data'].get('source_ids',[]) and r['id']!=b.previous_id for r in current(db.rows(pid,'work_item'))):
                    raise HTTPException(409,'该版本已有审核结果，请刷新查看')
            if b.kind=='test_plan' and b.status=='completed':
                if not b.scope:raise ValueError('完成测试计划须指定测试范围')
                reviewed_handoff()
            if b.kind=='test_case':
                if not b.need_ids or not b.steps or not b.expected:raise ValueError('用例须关联已确认需求、步骤和预期结果')
            if b.kind=='pilot' and b.case_id:
                linked(b.case_id,'work_item','test_case')
            if b.kind=='pilot' and not any(c.execute("SELECT 1 FROM records WHERE id=? AND project_id=? AND kind='pilot_file'",(rid,pid)).fetchone() or
                (source:=c.execute("SELECT data FROM records WHERE id=? AND project_id=? AND kind='upload'",(rid,pid)).fetchone())
                and json.loads(source['data']).get('purpose')=='test' for rid in b.source_ids):
                raise ValueError('客户试点及反馈须由测试人员上传试点文件')
            if b.kind=='test_result':
                if linked(b.case_id,'work_item','test_case').get('status')!='completed':raise ValueError('测试用例须经测试人员确认')
                if not b.outcome:raise ValueError('测试结果须填写执行结论')
                reviewed_handoff()
            if b.kind=='issue':
                if b.result_id and linked(b.result_id,'work_item','test_result').get('outcome')!='failed':raise ValueError('测试问题须关联失败结果')
                if b.status=='closed':
                    if not b.fix_version or not b.retest_result_id:raise ValueError('关闭问题须填写修复版本和复测结果')
                    if linked(b.retest_result_id,'work_item','test_result').get('outcome')!='passed':raise ValueError('关闭问题须通过复测')
            if b.kind=='test_conclusion':
                if not any((c.execute("SELECT 1 FROM records WHERE id=? AND project_id=? AND kind='test_run_result'",(rid,pid)).fetchone() or
                    (c.execute("SELECT data FROM records WHERE id=? AND project_id=? AND kind='work_item'",(rid,pid)).fetchone() and
                     linked(rid,'work_item').get('kind')=='test_result')) for rid in b.source_ids):
                    raise ValueError('测试结论须引用执行结果')
            if b.kind=='release_review':
                if not b.risk_decision:raise ValueError('发布评审须明确未解决问题的风险决定')
                if b.result_id not in {r['id'] for r in current(db.rows(pid,'work_item')) if r['data'].get('kind')=='test_conclusion' and r['data'].get('status')=='completed'}:
                    raise ValueError('请选择已确认的当前测试结论')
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
        if b.kind=='engineering_task' and origin.get('draft_id'):
            extra={k:origin[k] for k in ('draft_id','proposal_id','features','sections','priority','deliverables',
                                        'acceptance','dependencies','specifications','merged_from','provenance') if k in origin}
            if origin.get('owner')==b.owner:extra['engineer_id']=origin.get('engineer_id','')
        if b.kind=='test_conclusion':
            latest=current(db.rows(pid,'work_item'))
            cases=[row for row in latest if row['data'].get('kind')=='test_case' and row['data'].get('status')=='completed']
            results=[row for row in latest if row['data'].get('kind')=='test_result']
            latest_results={}
            for row in results:latest_results[row['data'].get('case_id')]=row['data'].get('outcome')
            unresolved=[row for row in latest if row['data'].get('kind')=='issue' and row['data'].get('status')!='closed']
            if b.status=='completed' and unresolved and not b.risk_decision:
                raise ValueError('存在未关闭问题，须记录影响与风险处理决定')
            run_result=next((row for row in reversed(db.rows(pid,'test_run_result')) if row['id'] in b.source_ids),None)
            if run_result:
                counts=run_result['data']['counts']
                extra['coverage']={'confirmed_cases':run_result['data']['total'],'executed_cases':sum(counts.get(kind,0) for kind in ('passed','failed','pending','blocked')),
                                   'passed_cases':counts.get('passed',0),'unresolved_issues':len(unresolved)}
                extra['outcome']=run_result['data']['status']
            else:
                extra['coverage']={'confirmed_cases':len(cases),'executed_cases':sum(latest_results.get(row['id']) in ('passed','failed','blocked') for row in cases),
                                   'passed_cases':sum(latest_results.get(row['id'])=='passed' for row in cases),'unresolved_issues':len(unresolved)}
        row=db.add(pid,'work_item',b.model_dump()|extra|{'decision':'progress_record','source_line':u['line_scope']},u['name'])
        if b.kind=='engineering_task' and not contractor:
            from . import part_choices
            part_choices.assigned(pid,row,u)
        return row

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
