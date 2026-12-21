"""Project-scoped design evidence and immutable PRD approvals."""
import json
from fastapi import Depends,HTTPException
from . import db

def active(rows):
    replaced={r['data'].get(k) for r in rows for k in ('supersedes','previous_id')}
    return list({r['id']:r for r in rows if r['id'] not in replaced}.values())

def approved_prd(pid,c):
    prds={r['id']:r for r in db.rows(pid,'prd')}
    events=c.execute("SELECT output_ids FROM stage_events WHERE project_id=? AND decision='prd_approval' AND status='completed' ORDER BY rowid DESC",(pid,))
    for event in events:
        for rid in reversed(json.loads(event['output_ids'])):
            if rid in prds:return prds[rid]
    return None

def register(app,user,access):
    @app.get('/api/projects/{pid}/design-basis')
    def basis(pid:str,u=Depends(user)):
        access(pid,u)
        if set(u['roles'])=={'contractor'}:raise HTTPException(403,'无权查看完整设计依据')
        rows=db.rows(pid);tone=db.latest(pid,'product_tone')
        needs=[r for r in active([r for r in rows if r['kind']=='need']) if r['data'].get('status')=='confirmed' and (not tone or r['data'].get('tone_id')==tone['id'])]
        baselines=[r for kind in ('baseline','product_tone') if (r:=db.latest(pid,kind))]
        with db.connect() as c:prd=approved_prd(pid,c)
        versions=[r for r in rows if r['kind']=='prd']
        from . import engineering_drafts
        with db.connect() as c:engineers=engineering_drafts.engineers(c,pid)
        return {'engineers':engineers,'needs':needs,'baselines':baselines,'approved_prd':prd,'prd_version':next((i+1 for i,r in enumerate(versions) if prd and r['id']==prd['id']),None)}

    @app.get('/api/projects/{pid}/prd/files')
    def prd_files(pid:str,u=Depends(user)):
        access(pid,u)
        if set(u['roles'])=={'contractor'}:raise HTTPException(403,'无权查看完整 PRD')
        rows=db.rows(pid);prds=[r for r in rows if r['kind']=='prd']
        with db.connect() as c:
            approved={rid for e in c.execute("SELECT output_ids FROM stage_events WHERE project_id=? AND decision='prd_approval' AND status='completed'",(pid,)) for rid in json.loads(e['output_ids'])}
            files={r['record_id']:dict(r) for r in c.execute('SELECT * FROM files WHERE project_id=?',(pid,))}
        result=[]
        for r in rows:
            if r['kind']!='prd_candidate' or r['data'].get('provenance')!='uploaded_docx':continue
            saved=[p for p in prds if p['data'].get('candidate_id')==r['id']]
            targets={r['id'],*(p['id'] for p in saved)}
            review=next((v['data']['conclusion'] for v in reversed(rows) if v['kind']=='review' and v['data'].get('target_id') in targets),None)
            result.append({'id':r['id'],'filename':r['data']['filename'],'version':r['data'].get('file_version',len(result)+1),
                           'author':r['author'],'created_at':r['created_at'],'file_id':files.get(r['id'],{}).get('id'),
                           'review_status':review or ('已批准' if approved&targets else '待评审' if saved else '待合并'),
                           'saved_versions':[i+1 for i,p in enumerate(prds) if p in saved]})
        return result
