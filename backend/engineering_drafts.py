"""Reviewable engineering suggestions, isolated from actual project work until assignment."""
import json
import re
from typing import Literal

import httpx
from fastapi import Depends, HTTPException
from pydantic import Field, ValidationError

from . import adapters, db, design_basis, pbx, schemas as s, work_items


class Task(s.Strict):
    title: str = Field(min_length=2, max_length=200)
    detail: str = Field(min_length=2, max_length=8000)
    track: Literal['software', 'hardware', 'structure']
    priority: Literal['P0', 'P1', 'P2', 'P3']
    deliverables: str = Field(min_length=1, max_length=2000)
    acceptance: str = Field(min_length=1, max_length=3000)
    dependencies: str = Field(min_length=1, max_length=2000)
    specifications: str = Field(min_length=1, max_length=2000)
    sections: list[int] = Field(max_length=100)


class Suggestion(Task):
    feature_index: int = Field(ge=0)


class Suggestions(s.Strict):
    tasks: list[Suggestion] = Field(min_length=1, max_length=250)


class Change(s.Strict):
    action: Literal['edit', 'merge', 'dismiss', 'assign']
    revisions: dict[str, int] = Field(min_length=1, max_length=100)
    task: Task | None = None
    owner_id: str = ''
    target_version: str = Field(default='', max_length=120)
    confirm_similar: bool = False


def managers(c, pid, u):
    membership = c.execute('SELECT role FROM members WHERE project_id=? AND user_id=?', (pid,u['id'])).fetchone()
    if not membership or membership['role'] == 'viewer':
        return False
    roles = {r[0] for r in c.execute('SELECT role FROM project_role_grants WHERE project_id=? AND user_id=?', (pid,u['id']))}
    roles.add('product' if membership['role']=='owner' else membership['role'])
    roles &= {r[0] for r in c.execute('''SELECT role FROM account_roles WHERE user_id=? AND user_id IN
        (SELECT user_id FROM account_settings WHERE active=1)''', (u['id'],))}
    if 'product' in roles:
        return True
    leads = {r[0] for r in c.execute("SELECT user_id FROM project_approvers WHERE project_id=? AND decision='technical_feasibility'", (pid,))}
    return 'engineering' in roles and (u['id'] in leads if leads else membership['role']=='owner')


def engineers(c, pid):
    return [dict(r) for r in c.execute("""SELECT DISTINCT u.id,u.name FROM users u
        JOIN members m ON u.id=m.user_id JOIN projects p ON p.id=m.project_id
        JOIN account_settings a ON a.user_id=u.id AND a.active=1
        JOIN account_roles b ON b.user_id=u.id AND b.role='engineering'
        JOIN line_grants l ON l.user_id=u.id AND l.line=p.product_line
        LEFT JOIN project_role_grants g ON g.project_id=p.id AND g.user_id=u.id AND g.role='engineering'
        WHERE p.id=? AND m.role!='viewer' AND (m.role='engineering' OR g.role IS NOT NULL)
        ORDER BY u.name""", (pid,))]


def chapters(content):
    result = []
    for block in re.split(r'(?m)(?=^#{1,6}[ \t]+)', content.strip()):
        if block.strip():
            result.append({'index': len(result), 'title': block.splitlines()[0].strip('# ')[:100] or 'PRD',
                           'text': block.strip()})
    return result


def basis(pid, c, trace, require_scope=True):
    snapshot = trace(pid)
    prd = design_basis.approved_prd(pid, c)
    if not prd or require_scope and not c.execute("""SELECT 1 FROM stage_events WHERE project_id=? AND
            decision='scope_approval' AND status='completed'""", (pid,)).fetchone():
        raise ValueError('请先确认需求范围并批准 PRD 版本')
    if prd['data'].get('proposal_id') != snapshot['proposal_id'] or set(prd['data'].get('need_ids', [])) != set(snapshot['need_ids']):
        raise ValueError('已批准的 PRD 与当前方案或需求不一致，请重新评审')
    plan = db.record(snapshot['proposal_id'], pid, 'proposal')
    return plan, prd


def generate(pid, line, plan, prd, mode):
    sections = chapters(prd['data']['content'])
    features = plan['data']['features']
    needs = {r['id']:r['data'] for r in db.rows(pid,'need') if r['id'] in prd['data']['need_ids']}
    reuse = line == 'PBX' and not pbx.hardware_change(pid)
    if mode == 'live':
        prompt = """逐项分析功能方案中的每一个功能。对每项分别评估软件、硬件、结构工作，只提出有依据的可执行任务，
每项功能至少一条，引用输入的零起始 feature_index 和相关 PRD 章节的 index 列表 sections。没有对应章节时用空列表。
用中文写明任务名、工作内容、具体交付物、可检验的验收要点、依赖的任务名称或前置条件。优先级 P0 至 P3，P0 最高。
规格只允许逐字引用依据中已明确的原文，单独写入 specifications；未注明、矛盾或不确定的一律写待确认。
不得自行确定任何阈值、尺寸、材料、性能指标或版本。不得在其他字段中补写参数。不得生成设计文件。
PBX 复用模式只提软件与兼容性验证任务。结构任务由设计人员在专业工具中完成并上传。"""
        context = {'line':line, 'reuse_hardware':reuse, 'document':plan['data'].get('document',''),
                   'features':[{'feature_index':i, **f} for i,f in enumerate(features)],
                   'needs':{key:{k:v.get(k) for k in ('title','description','allocation')} for key,v in needs.items()},
                   'prd':sections}
        try:
            output = adapters.model_json(prompt, context, Suggestions)
            suggestions = Suggestions.model_validate(output).tasks
        except ValidationError as exc:
            fields = '、'.join('.'.join(map(str,item['loc']))+' ('+item['type']+')' for item in exc.errors()[:8])
            raise ValueError('模型已返回内容，但研发任务格式校验失败：'+fields) from exc
        except json.JSONDecodeError as exc:
            raise ValueError('模型已返回内容，但不是有效的 JSON 任务数据') from exc
        except (KeyError, IndexError) as exc:
            raise ValueError('模型服务响应缺少有效的消息内容，请检查模型接口兼容性') from exc
    else:
        templates = [('software','软件实现','实现功能流程、接口和异常处理','软件包、接口说明与自测记录','验证正常流程、异常恢复及接口联调','需求和接口约定'),
                     ('hardware','硬件适配','核对供电、接口和已有硬件适配性','适配清单及验证报告','验证接口和供电兼容性并记录结果','接口约定'),
                     ('structure','结构验证','核对安装、装配和维护空间','结构评审记录及人工上传的图纸','核对装配干涉和安装可行性','硬件布局确认')]
        suggestions = []
        for i,f in enumerate(features):
            name = f.get('name') or f'功能 {i+1}'
            refs = [s['index'] for s in sections if name in s['text']]
            for track,label,detail,delivery,check,dependency in templates[:1 if reuse else 3]:
                suggestions.append(Suggestion(feature_index=i,track=track,title=f'{name[:175]} · {label}',
                    detail=f'{name}：{detail}',priority='P2',deliverables=delivery,acceptance=check,
                    dependencies=dependency,specifications='待确认',sections=refs[:100]))
    if {t.feature_index for t in suggestions} != set(range(len(features))):
        raise ValueError('生成结果未完整覆盖当前功能，请重新生成')
    result = []
    for t in suggestions:
        f = features[t.feature_index]
        if reuse and t.track != 'software':
            raise ValueError('PBX 当前复用硬件，请重新生成软件任务')
        if any(n < 0 or n >= len(sections) for n in t.sections):
            raise ValueError('生成结果引用了不存在的 PRD 章节，请重新生成')
        fields = t.model_dump(exclude={'feature_index'})
        evidence = [sections[n]['text'] for n in t.sections] + [f.get('our_behavior','')]
        confirmed = [sentence for text in evidence for sentence in re.split(r'[。；;\n]',text)
                     if not re.search(r'待确认|待定|待核实|待验证|未确定|未知|未明确|建议|可能|TBD',sentence,re.I)]
        spec = t.specifications
        if not any(spec in text for text in confirmed):
            fields['specifications'] = '待确认'
        # Measurements in other fields need the same grounding as specifications.
        for key in ('title','detail','deliverables','acceptance','dependencies'):
            fields[key] = re.sub(r'(?i)\d+(?:\.\d+)?\s*(?:[kmg]?hz|[km]?w|[mμ]?a|[mμ]?v|mm|cm|ms|db[a-z]?|%|℃|°c|秒|毫秒|毫米|瓦|伏|赫兹)',
                                 lambda m:m[0] if any(re.search(r'(?<![.\d])'+re.escape(m[0]),text) for text in confirmed) else '待确认',fields[key])
        if any(len(fields[k]) > limit for k,limit in (('title',200),('detail',8000),('deliverables',2000),('acceptance',3000),('dependencies',2000))):
            raise ValueError('模型生成的任务内容过长，请重试')
        result.append(fields | {'features':[t.feature_index], 'proposal_id':plan['id'], 'prd_id':prd['id'],
                                'mode':mode, 'edited':False, 'merged_from':[]})
    return result


def persisted(c, pid):
    return [dict(row) | {'data':json.loads(row['data'])} for row in c.execute(
        "SELECT * FROM engineering_drafts WHERE project_id=? AND state='draft' ORDER BY rowid DESC", (pid,))]


def related(a,b,plan):
    if a['title'].strip().casefold() == b['title'].strip().casefold():
        return True
    if a['track'] != b.get('track'):
        return False
    if a['proposal_id'] == b.get('proposal_id') and set(a['features']) & set(b.get('features',[])):
        return True
    needs = {nid for i in a['features'] for nid in plan['data']['features'][i]['need_ids']}
    return bool(needs & set(b.get('need_ids',[])))


def assign(c,pid,u,row,body,trace):
    plan,prd = basis(pid,c,trace)
    d = row['data']
    if d['prd_id'] != prd['id'] or d['proposal_id'] != plan['id']:
        raise HTTPException(409,'草案依据已变更，请基于最新批准版本重新生成')
    if pbx.is_pbx(pid) and not pbx.hardware_change(pid) and d['track']!='software':
        raise ValueError('PBX 当前复用硬件，请先确认硬件变更范围')
    owner = next((x for x in engineers(c,pid) if x['id']==body.owner_id),None)
    if not owner or not body.target_version or body.target_version=='待确认':
        raise ValueError('请选择项目研发成员并填写目标版本')
    existing = work_items.current(db.rows(pid,'work_item'))
    if not body.confirm_similar and any(t['data'].get('kind')=='engineering_task' and
            related(d,t['data'],plan) for t in existing):
        raise HTTPException(409,'已有相似任务，请核对差异后确认另建')
    need_ids = list(dict.fromkeys(n for i in d['features'] for n in plan['data']['features'][i]['need_ids']))
    task = work_items.ProjectItem(kind='engineering_task',title=d['title'],detail=d['detail'],track=d['track'],
        source='功能方案与已批准 PRD',owner=owner['name'],status='open',target_version=body.target_version,
        need_ids=need_ids,prd_id=prd['id'],source_ids=[prd['id']])
    extra = {key:d[key] for key in ('features','proposal_id','sections','priority','acceptance','dependencies',
                                      'deliverables','specifications','merged_from')}
    extra.update(draft_id=row['id'],engineer_id=owner['id'],decision='progress_record',
                 source_line=u['line_scope'],provenance=d['mode'])
    return db.add(pid,'work_item',task.model_dump() | extra,u['name'],c)


PARSE_JOB='解析已批准 PRD 并生成研发草案'


def schedule(pid,rid,mode,u,access):
    from . import main
    return main.submit(pid,PARSE_JOB,{'prd_id':rid,'mode':mode},
        lambda:build(pid,u,mode,access,main.trace,expected=rid),u['id'],reuse=True)


def check_manager(c,pid,u,access):
    access(pid,u,write=True)
    if not managers(c,pid,u):
        raise HTTPException(403,'仅项目产品经理或研发负责人可管理研发草案')

def build(pid,u,mode,access,trace,expected=None):
    with db.connect() as c:
        check_manager(c,pid,u,access)
        plan,prd = basis(pid,c,trace,require_scope=False)
        if expected and prd['id']!=expected:
            raise ValueError('已批准 PRD 版本发生变化，请刷新后重试')
    tasks = generate(pid,u['line_scope'],plan,prd,mode)
    batch = db.uid()
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        check_manager(c,pid,u,access)
        active,approved = basis(pid,c,trace,require_scope=False)
        if active['id']!=plan['id'] or approved['id']!=prd['id']:
            raise HTTPException(409,'生成期间设计依据发生变化，请重新生成')
        for task in tasks:
            task['generated_at']=db.now()
            c.execute("INSERT INTO engineering_drafts VALUES(?,?,?,1,'draft',?,?,?)",
                      (db.uid(),pid,batch,json.dumps(task,ensure_ascii=False),u['name'],db.now()))
    return {'batch':batch,'count':len(tasks)}

def register(app,user,access,trace):
    @app.get('/api/projects/{pid}/engineering-drafts')
    def listing(pid:str,u=Depends(user)):
        access(pid,u)
        with db.connect() as c:
            if not managers(c,pid,u):
                return {'can_manage':False}
            drafts = persisted(c,pid)
            items = [r for r in work_items.current(db.rows(pid,'work_item')) if r['data'].get('kind')=='engineering_task']
            plans = {r['id']:r for r in db.rows(pid,'proposal')}
            for row in drafts:
                d = row['data']
                plan = plans.get(d['proposal_id'])
                if not plan:
                    row['matches'] = []
                    continue
                row['matches'] = [t['id'] for t in items if related(d,t['data'],plan)]
                row['matches'] += [t['id'] for t in drafts if t['id']!=row['id'] and
                    (t['batch']!=row['batch'] or t['data']['title']==d['title']) and related(d,t['data'],plan)]
            docs = {r['id']:[part['title'] for part in chapters(r['data']['content'])]
                    for r in db.rows(pid,'prd') if any(t['data']['prd_id']==r['id'] for t in drafts)}
            return {'can_manage':True,'drafts':drafts,'members':engineers(c,pid),'chapters':docs}

    @app.post('/api/projects/{pid}/engineering-drafts/generate')
    def create(pid:str,b:s.Generation,u=Depends(user)):
        try:
            return build(pid,u,b.mode,access,trace)
        except httpx.TimeoutException as exc:
            raise HTTPException(504,'模型服务响应超时，未生成新任务；已保存的草案保留，请稍后重试') from exc
        except httpx.RemoteProtocolError as exc:
            raise HTTPException(502,'模型服务在返回响应前断开连接，未生成新任务；已保存的草案保留，请检查模型服务或网关后重试') from exc
        except httpx.HTTPStatusError as exc:
            raise HTTPException(502,f'模型服务返回 HTTP {exc.response.status_code}，未生成新任务') from exc
        except httpx.RequestError as exc:
            raise HTTPException(502,f'模型服务连接失败（{type(exc).__name__}），未生成新任务，请稍后重试') from exc

    @app.post('/api/projects/{pid}/prd/{rid}/parse')
    def parse(pid:str,rid:str,b:s.Generation,u=Depends(user)):
        with db.connect() as c:
            check_manager(c,pid,u,access)
            _,approved=basis(pid,c,trace,require_scope=False)
            if approved['id']!=rid:raise HTTPException(409,'只能解析当前批准版本')
        return schedule(pid,rid,b.mode,u,access)

    @app.post('/api/projects/{pid}/engineering-drafts/change')
    def change(pid:str,b:Change,u=Depends(user)):
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            check_manager(c,pid,u,access)
            by_id = {r['id']:r for r in persisted(c,pid)}
            if any(key not in by_id or by_id[key]['revision']!=rev for key,rev in b.revisions.items()):
                raise HTTPException(409,'草案已变动，请刷新后再操作')
            rows = [by_id[key] for key in b.revisions]
            primary = rows[0]
            data = primary['data']
            if (b.action=='merge') != (len(rows)>1):
                raise ValueError('合并时请至少选择两条草案，其他操作每次处理一条')
            state = 'draft'
            if b.action=='edit':
                if not b.task:
                    raise ValueError('请填写草案内容')
                sections = chapters(db.record(data['prd_id'],pid,'prd')['data']['content'])
                if any(i<0 or i>=len(sections) for i in b.task.sections):
                    raise ValueError('请选择来源 PRD 中的章节')
                data.update(b.task.model_dump(),edited=True)
            elif b.action=='merge':
                if any((r['data']['prd_id'],r['data']['proposal_id'])!=(data['prd_id'],data['proposal_id']) for r in rows):
                    raise ValueError('请选择基于同一方案和 PRD 版本的草案')
                for field in ('features','sections'):
                    data[field]=list(dict.fromkeys(i for r in rows for i in r['data'][field]))
                for field in ('detail','dependencies','acceptance','deliverables','specifications'):
                    data[field]='\n'.join(dict.fromkeys(r['data'][field] for r in rows))
                data['priority']=min(r['data']['priority'] for r in rows)
                data['merged_from'] += [key for r in rows[1:] for key in [r['id'],*r['data']['merged_from']]]
                if any(r['data']['mode']=='demo' for r in rows):
                    data['mode']='demo'
                data['edited']=True
                try:
                    Task.model_validate({k:data[k] for k in Task.model_fields})
                except ValidationError as exc:
                    raise ValueError('合并后内容过长，请先精简草案') from exc
                for r in rows[1:]:
                    c.execute("UPDATE engineering_drafts SET state='merged',revision=revision+1 WHERE id=?",(r['id'],))
            elif b.action=='assign':
                task=assign(c,pid,u,primary,b,trace)
                data['task_id']=task['id']
                state='assigned'
            else:
                state='dismissed'
            c.execute("""UPDATE engineering_drafts SET data=?,revision=revision+1,state=?,author=?,updated_at=?
                         WHERE project_id=? AND id=?""",
                      (json.dumps(data,ensure_ascii=False),state,u['name'],db.now(),pid,primary['id']))
        if state=='assigned':
            from . import part_choices
            part_choices.assigned(pid,task,u)
        return {'id':primary['id'],'state':state,'task_id':data.get('task_id')}
