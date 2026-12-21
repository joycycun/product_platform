from fastapi import Depends, HTTPException
from pydantic import Field
from typing import Literal
from . import db, schemas as s, work_items, engineering_drafts

class Review(s.Strict):
    title:str=Field(min_length=2,max_length=200)
    detail:str=Field(min_length=2,max_length=8000)
    track:Literal['software','hardware','structure']
    owner_id:str=''
    task_id:str=''
    previous_id:str=''
    feasibility:str=''
    recommendation:str=''
    risks:str=''
    dependencies:str=''
    questions:str=''
    conclusion:str=''
    submitted:bool=False

def register(app,user,access):
    def state(pid,u):
        access(pid,u,roles=['owner','product','engineering'])
        tasks=work_items.current(db.rows(pid,'work_item'))
        tasks=[r for r in tasks if r['data'].get('kind')=='engineering_task']
        history=db.rows(pid,'technical_review')
        old={r['data'].get('previous_id') for r in history}
        items=[r for r in history if r['id'] not in old]
        by_id={r['id']:r for r in history}
        linked=set()
        for item in items:
            root=item
            while root['data'].get('previous_id') in by_id:
                root=by_id[root['data']['previous_id']]
            automatic=root['data'].get('previous_id','').startswith('task:')
            item['data']['automatic']=automatic
            if automatic:linked.add(item['data']['task_id'])
        for task in tasks:
            if task['id'] in linked:continue
            d=task['data']
            with db.connect() as c:
                owner=c.execute('SELECT id FROM users WHERE name=?',(d.get('owner',''),)).fetchone()
            items.append({'id':'task:'+task['id'],'author':task['author'],'data':{
                'title':d['title'],'detail':d['detail'],'track':d.get('track','software'),
                'owner_id':d.get('engineer_id') or d.get('assignee_id') or (owner[0] if owner else ''),
                'task_id':task['id'],'prd_id':d.get('prd_id',''),'proposal_id':d.get('proposal_id',''),
                'submitted':False,'automatic':True}})
        return items,tasks
    @app.get('/api/projects/{pid}/technical-reviews')
    def listing(pid:str,u=Depends(user)):
        items,tasks=state(pid,u)
        try:
            access(pid,u,roles=['owner','product'])
            manager=True
        except HTTPException:
            manager=False
        with db.connect() as c:owners=engineering_drafts.engineers(c,pid)
        return {'manager':manager,'user_id':u['id'],'owners':owners,
                'tasks':tasks if manager else [],
                'items':[r for r in items if manager or r['data']['owner_id']==u['id']]}
    @app.post('/api/projects/{pid}/technical-reviews')
    def save(pid:str,b:Review,u=Depends(user)):
        access(pid,u,write=True)
        items,tasks=state(pid,u)
        try:
            access(pid,u,roles=['owner','product'])
            manager=True
        except HTTPException:
            manager=False
        previous=next((r for r in items if r['id']==b.previous_id),None)
        if b.previous_id and not previous:raise HTTPException(409,'评估已更新，请刷新')
        if previous and previous['data'].get('submitted'):
            raise HTTPException(409,'已提交的评估只读，请新增补充评估')
        if previous and previous['data'].get('automatic') and b.task_id!=previous['data']['task_id']:
            raise ValueError('任务评估必须保留原任务关联')
        if not manager and (not previous or previous['data']['owner_id']!=u['id']):
            raise HTTPException(403,'只能填写自己的技术评估')
        if not manager and any(getattr(b,k)!=previous['data'].get(k,'') for k in ('title','detail','track','owner_id','task_id')):
            raise HTTPException(403,'负责人不能修改评估分配')
        with db.connect() as c:owners=engineering_drafts.engineers(c,pid)
        if b.owner_id and b.owner_id not in {r['id'] for r in owners}:raise ValueError('请选择当前项目研发负责人')
        if b.submitted and (u['id']!=b.owner_id or not all(getattr(b,k).strip() for k in ('feasibility','recommendation','risks','dependencies','questions','conclusion'))):
            raise ValueError('负责人须填写全部评估内容，无相关问题时填写无')
        task=next((r for r in tasks if r['id']==b.task_id),None)
        if b.task_id and not task:raise ValueError('关联任务不存在或已更新')
        data=b.model_dump()
        if task:
            data.update({k:task['data'].get(k,'') for k in ('prd_id','proposal_id')})
        if previous and previous['data'].get('automatic'):
            for key in ('title','detail','track'):
                if data[key]!=previous['data'][key]:raise ValueError('任务内容请在研发任务中更新')
        for key in ('feasibility','recommendation','risks','dependencies','questions','conclusion'):
            if u['id']!=b.owner_id and data[key]!=(previous['data'].get(key,'') if previous else ''):
                raise HTTPException(403,'仅负责人可填写评估')
            if previous and previous['data'].get('owner_id')!=b.owner_id:
                data[key]=''
        if b.submitted and (not previous or previous['data'].get('owner_id')!=u['id']):
            raise HTTPException(403,'请先分配评估，再由负责人提交')
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if b.previous_id and c.execute("SELECT 1 FROM records WHERE project_id=? AND kind='technical_review' AND json_extract(data,'$.previous_id')=?",(pid,b.previous_id)).fetchone():
                raise HTTPException(409,'评估已更新，请刷新')
            return db.add(pid,'technical_review',data,u['name'],c)
