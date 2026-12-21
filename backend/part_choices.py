"""Task-scoped reuse suggestions. Model selections are indexes into authorized evidence."""
import json
import re
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import Field, ValidationError
from . import adapters, company_directory as directory, db, design_basis, engineering_drafts, schemas as s

JOB='分析研发任务候选部件'
TOPICS=('电源与功耗','接口与协议','安装与尺寸','性能与容量','软件版本兼容性','环境适应性','供货与生命周期')

class Pick(s.Strict):
    part:int=Field(ge=0)
    feature:int=Field(ge=0)
    evidence:int=Field(ge=0)
    requirement:str=Field(default='',max_length=300)
    missing:list[int]=Field(default_factory=list,max_length=7)
    risks:list[int]=Field(default_factory=list,max_length=7)

class Picks(s.Strict):
    picks:list[Pick]=Field(max_length=50)

class Analysis(s.Strict):
    task_id:str
    mode:Literal['live','demo']='live'

class Decision(s.Strict):
    revision:str
    result:Literal['adopt','defer','request']
    reason:str=Field(min_length=1,max_length=2000)

def tasks(pid):
    rows=[r for r in db.rows(pid,'work_item') if r['data'].get('kind')=='engineering_task']
    index={r['id']:r for r in rows}
    with db.connect() as c:
        people=engineering_drafts.engineers(c,pid)
    names={e['name']:e['id'] for e in people}
    result={}
    for r in design_basis.active(rows):
        d=r['data']
        owner=d.get('engineer_id') or names.get(d.get('owner'))
        if d.get('assignee_id') or owner not in names.values():continue
        root=r
        while root['data'].get('previous_id') in index:
            root=index[root['data']['previous_id']]
        result[root['id']]=dict(r,owner_id=owner,root=root['id'])
    return result

def catalog(u,history=False):
    from .main import access,product_access
    pool=[]
    with db.connect() as c:
        directory.sync_legacy(c)
        for product in c.execute('SELECT * FROM company_models WHERE line=? ORDER BY rowid',(u['line_scope'],)):
            detail=directory.detail_data(c,product,u,access,product_access)
            docs=detail['documents']
            replaced={doc['previous_id'] for doc in docs if doc['previous_id']}
            for part in detail['components']:
                model=part['model'].strip()
                if not any(ch.isalnum() for ch in model) or model.casefold() in ('unknown','tbd','n/a','none','na','null','无','不详') or re.search('待确认|待核实|未知|未提供|未注明|待定|未指定',model):continue
                attached=False
                for doc in docs:
                    facts=[f for f in doc['facts'] if f['component_id'] in part['source_ids']]
                    if not facts and doc['component_id'] not in part['source_ids']:continue
                    attached=True
                    ctl=doc['control']
                    if ctl['status'] in ('disabled','expired'):continue
                    obsolete=doc['id'] in replaced or doc['source_id'] in replaced
                    if obsolete and not history:continue
                    if ctl['allowed_roles'] and not set(ctl['allowed_roles']).intersection(u['roles']):continue
                    verified=[{k:f[k] for k in ('id','kind','name','value','quote','page')} for f in facts if f['status']=='verified']
                    if ctl['status']!='verified':verified=[]
                    pool.append(dict(model=model,name=part['name'],component_id=part['id'],product=product['name'],
                        product_model=product['model'],product_id=product['id'],doc_id=doc['id'],version=doc['version'],
                        title=doc['filename'],url=doc['download_url'],facts=verified,
                        pending=not verified or len(verified)!=len(facts),ai=bool(verified and ctl['ai_allowed']),obsolete=obsolete))
                if not attached and not any(f['component_id'] in part['source_ids'] for f in c.execute('SELECT component_id FROM company_facts WHERE component_id IS NOT NULL UNION SELECT component_id FROM company_documents WHERE component_id IS NOT NULL')):
                    pool.append(dict(model=model,name=part['name'],component_id=part['id'],product=product['name'],
                        product_model=product['model'],product_id=product['id'],doc_id='',version='',title='部件档案',
                        url='',facts=[],pending=True,ai=False,obsolete=False))
    return pool

def basis(pid):
    with db.connect() as c:prd=design_basis.approved_prd(pid,c)
    if not prd or not prd['data'].get('proposal_id'):raise ValueError('请先批准与功能方案关联的 PRD')
    return prd,db.record(prd['data']['proposal_id'],pid,'proposal')

def recommend(task,prd,plan,pool,mode):
    d=task['data']
    features=[f for i,f in enumerate(plan['data'].get('features',[])) if
        (plan['id']==d.get('proposal_id') and i in d.get('features',[])) or set(f.get('need_ids',[]))&set(d.get('need_ids',[]))]
    features=features or plan['data'].get('features') or [{'name':d['title']}]
    focus=' '.join([d['title'],d['detail']]+[f.get('name','') for f in features])
    def score(p):
        return sum(len(t) for t in [p['model'],p['name']] if t and t.casefold() in focus.casefold())
    result={}
    def add(p,i,j,missing,risks,method,requirement=''):
        key=p['model'].casefold()
        if key in result:return
        texts=(d['detail'],features[i].get('our_behavior',''),prd['data']['content'],plan['data'].get('document',''))
        if len(requirement)<4 or not any(requirement in text for text in texts):
            requirement=features[i].get('our_behavior') or d['detail']
        result[key]=dict(p,requirement=requirement[:300],feature=features[i]['name'],proof=j,method=method,
            missing=[TOPICS[n] for n in sorted(set(missing))],risks=[TOPICS[n] for n in sorted(set(risks))])
    eligible=sorted([p for p in pool if p['ai']],key=score,reverse=True)
    if mode=='live' and eligible:
        prompt=('针对本任务分析关联功能方案和 PRD，推荐可复用部件。只选有明确用途与原文依据的部件，'
                '不匹配返回空 picks。part、feature、evidence 分别为 parts、features 和所选部件 facts 的零起始下标。'
                'requirement 逐字摘录本任务、功能或 PRD 中支持本次匹配的具体要求，最多 300 字。'
                'missing 和 risks 分别列缺失信息、潜在不匹配的 topics 下标。不得输出任何新型号、参数或推测值。')
        for start in range(0,len(eligible),20):
            group=eligible[start:start+20]
            context=dict(task={k:d.get(k) for k in ('title','detail','track','acceptance','dependencies','target_version')},
                features=features,proposal=plan['data'].get('document',''),prd=prd['data']['content'],topics=TOPICS,
                parts=[{k:p[k] for k in ('name','model','product','product_model','facts')} for p in group])
            try:
                picks=Picks.model_validate(adapters.model_json(prompt,context,Picks)).picks
            except ValidationError as e:raise ValueError('推荐格式不完整，请重新分析') from e
            for pick in picks:
                if (pick.part>=len(group) or pick.feature>=len(features) or pick.evidence>=len(group[pick.part]['facts'])
                    or any(n not in range(len(TOPICS)) for n in pick.missing+pick.risks)):
                    raise ValueError('推荐引用的部件或依据无效，请重新分析')
                add(group[pick.part],pick.feature,pick.evidence,pick.missing,pick.risks,'ai',pick.requirement)
    # Pending evidence is never sent to the model or treated as a verified specification.
    for p in sorted(pool,key=lambda r:(r['ai'],score(r)),reverse=True):
        if score(p) and (mode=='demo' or not p['ai']):
            i=next((i for i,f in enumerate(features) if p['name'] in f['name'] or p['model'] in f['name']),None)
            if i is None:
                i=len(features)
                features=[*features,{'name':d['title']}]
            add(p,i,None,[],[],'local')
    return result

def analyze(pid,u,task,prd,plan,mode):
    from .main import access
    access(pid,u,roles=['owner','product','engineering'])
    pool=catalog(u)
    results=recommend(task,prd,plan,pool,mode)
    root=task['root']
    if results:
        available=catalog(u)
        if any(not any(all(p[k]==v for k,v in source.items()) for source in available) for p in results.values()):
            raise ValueError('分析期间部件资料已变化，请重新分析')
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        access(pid,u,roles=['owner','product','engineering'])
        active=tasks(pid).get(root)
        if not active or active['id']!=task['id'] or basis(pid)[0]['id']!=prd['id']:
            raise ValueError('任务或 PRD 已更新，请重新分析')
        if mode=='demo' and c.execute("SELECT 1 FROM part_analyses WHERE project_id=? AND root=? AND mode='live'",(pid,root)).fetchone():
            raise ValueError('已有真实分析，请切换真实模式')
        old={r['model_key']:r for r in c.execute('SELECT * FROM part_choices WHERE project_id=? AND root=?',(pid,root))}
        for key,p in results.items():
            raw=json.dumps(p,ensure_ascii=False)
            row=old.pop(key,None)
            if not row:
                c.execute("INSERT INTO part_choices VALUES(?,?,?,?,?,'added',NULL,'[]')",(db.uid(),pid,root,key,raw))
            else:
                change='added' if row['change']=='invalid' else 'changed' if row['snapshot']!=raw else 'same'
                c.execute('UPDATE part_choices SET previous=snapshot,snapshot=?,change=? WHERE id=?',(raw,change,row['id']))
        for row in old.values():
            c.execute("UPDATE part_choices SET change='invalid' WHERE id=?",(row['id'],))
        c.execute('INSERT OR REPLACE INTO part_analyses VALUES(?,?,?,?,?,?,?,?)',
                  (pid,root,task['id'],prd['id'],plan['id'],db.uid(),db.now(),mode))
    return {'count':len(results)}

def enqueue(pid,u,task,mode):
    from .main import submit
    prd,plan=basis(pid)
    return submit(pid,JOB,dict(task=task['id'],prd=prd['id'],root=task['root'],mode=mode),
        lambda:analyze(pid,u,task,prd,plan,mode),u['id'],active_only=True)

def assigned(pid,row,u):
    if row['data'].get('kind')!='engineering_task' or row['data'].get('assignee_id'):return
    t=next((t for t in tasks(pid).values() if t['id']==row['id']),None)
    if not t:return
    with db.connect() as c:
        before=c.execute('SELECT json_extract(data,"$.owner") FROM records WHERE id=?',(row['data'].get('previous_id',''),)).fetchone()
    if before and before[0]==row['data']['owner']:return
    try:return enqueue(pid,u,t,'demo' if row['data'].get('provenance')=='demo' else 'live')
    except ValueError:
        # Legacy tasks may predate the approved plan link.
        return None

def register(app,user,access):
    def allowed(pid,u):
        access(pid,u,roles=['owner','product','engineering'])
        try:
            access(pid,u,roles=['owner','product'])
            manager=True
        except HTTPException:manager=False
        return manager,{k:t for k,t in tasks(pid).items() if manager or t['owner_id']==u['id']}

    @app.get('/api/projects/{pid}/part-choices')
    def listing(pid:str,u=Depends(user)):
        manager,visible=allowed(pid,u)
        pool=catalog(u,history=True) if visible else []
        docs={(p['doc_id'],p['component_id']):p for p in pool}
        out=[]
        with db.connect() as c:
            prd=design_basis.approved_prd(pid,c)
            for root,t in visible.items():
                a=c.execute('SELECT * FROM part_analyses WHERE project_id=? AND root=?',(pid,root)).fetchone()
                job=c.execute("""SELECT status,error FROM jobs WHERE project_id=? AND kind=?
                    AND json_extract(input,'$.root')=? ORDER BY rowid DESC LIMIT 1""",(pid,JOB,root)).fetchone()
                stale=bool(a and (a['task_id']!=t['id'] or not prd or a['prd_id']!=prd['id']))
                choices=[]
                for row in c.execute('SELECT * FROM part_choices WHERE project_id=? AND root=?',(pid,root)):
                    snap=json.loads(row['snapshot'])
                    now=docs.get((snap['doc_id'],snap['component_id']))
                    if not now:continue
                    if any(f not in now['facts'] for f in snap['facts']):
                        snap=dict(snap,facts=[],proof=None,pending=True,method='withdrawn')
                    before=json.loads(row['previous'] or 'null')
                    if before:
                        old=docs.get((before['doc_id'],before['component_id']))
                        if not old or any(f not in old['facts'] for f in before['facts']):before=None
                    changed=snap['method']=='withdrawn' or any(now[k]!=snap[k] for k in now)
                    choices.append(dict(id=row['id'],part=snap,change=row['change'],outdated=changed,
                        previous=before if row['change']=='changed' else None,decisions=json.loads(row['decisions'])))
                out.append(dict(task_id=t['id'],title=t['data']['title'],track=t['data']['track'],owner=t['data']['owner'],
                    mine=t['owner_id']==u['id'],analysis=dict(a) if a else None,stale=stale,choices=choices,job=dict(job) if job else None))
        return dict(manager=manager,tasks=out,eligible=sum(p['ai'] and not p['obsolete'] for p in pool))

    @app.post('/api/projects/{pid}/part-choices/analyze')
    def retry(pid:str,b:Analysis,u=Depends(user)):
        _,visible=allowed(pid,u)
        target=next((t for t in visible.values() if t['id']==b.task_id),None)
        if not target:raise HTTPException(404,'请选择当前任务版本')
        return enqueue(pid,u,target,b.mode)

    @app.post('/api/projects/{pid}/part-choices/{rid}/decision')
    def decide(pid:str,rid:str,b:Decision,u=Depends(user)):
        access(pid,u,write=True,roles=['engineering'])
        if not b.reason.strip():raise ValueError('请填写评估原因')
        pool=catalog(u)
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM part_choices WHERE id=? AND project_id=?',(rid,pid)).fetchone()
            if not row:raise HTTPException(404,'候选不存在')
            t=tasks(pid).get(row['root'])
            if not t or t['owner_id']!=u['id']:raise HTTPException(403,'仅当前任务负责人可评估')
            a=c.execute('SELECT * FROM part_analyses WHERE project_id=? AND root=?',(pid,row['root'])).fetchone()
            snap=json.loads(row['snapshot'])
            if (row['change']=='invalid' or a['revision']!=b.revision or a['task_id']!=t['id'] or a['prd_id']!=basis(pid)[0]['id']
                or not any(all(snap[k]==v for k,v in p.items()) for p in pool)):
                raise HTTPException(409,'任务、PRD 或资料已变化，请重新分析')
            if b.result=='adopt' and not snap['facts']:raise ValueError('资料尚未核对，请先补充并核对部件依据')
            history=json.loads(row['decisions'])
            history.append(dict(result=b.result,reason=b.reason.strip(),author=u['name'],created_at=db.now(),
                task_id=t['id'],prd_id=a['prd_id'],proposal_id=a['plan_id'],revision=a['revision'],document_id=snap['doc_id'],version=snap['version']))
            c.execute('UPDATE part_choices SET decisions=? WHERE id=?',(json.dumps(history,ensure_ascii=False),rid))
        return {'saved':True}
