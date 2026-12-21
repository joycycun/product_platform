import json
import time

from test_handoffs import client
from test_engineering_drafts import setup_plan
from backend import db, adapters


def wait(c, jid):
    for _ in range(200):
        result=c.get('/api/jobs/'+jid).json()
        if result['status'] in ('completed','failed'):
            return result
        time.sleep(0.02)
    raise AssertionError('PRD job not completed')


def decision(text, base='', candidate='', mode='demo'):
    return dict(stage='solution_prd',decision='prd_approval',owner='产品经理',reason='批准并进入研发',
                status='completed',prd=dict(content=text,candidate_id=candidate,base_id=base,mode=mode))


def new_candidate(pid):
    previous=db.latest(pid,'prd')
    plan=db.latest(pid,'proposal')
    content={k:plan['data'][k] for k in ('tone_id','baseline_id')}
    content.update(proposal_id=plan['id'],need_ids=sorted(previous['data']['need_ids']),content='新候选稿')
    return db.add(pid,'prd_candidate',content)


def test_approve_editor_over_old_version_then_parse(client):
    c=client
    pid,_=setup_plan(c)
    root='/api/projects/'+pid
    old=db.latest(pid,'prd')
    candidate=new_candidate(pid)
    with db.connect() as conn:
        conn.execute("DELETE FROM stage_events WHERE project_id=? AND decision='scope_approval'",(pid,))
    payload=decision('# 音量\n审核后修改的内容',old['id'],candidate['id'])
    response=c.post(root+'/stages',json=payload)
    assert response.status_code==200,response.text
    saved=response.json()['prd']
    assert saved['data']['version']==2 and saved['data']['content']==payload['prd']['content']
    assert saved['data']['previous_id']==old['id'] and saved['data']['candidate_id']==candidate['id']
    assert wait(c,response.json()['job_id'])['status']=='completed'
    assert c.get(root+'/design-basis').json()['approved_prd']['id']==saved['id']
    assert c.get(root+'/prd/'+saved['id']+'/docx').status_code==200
    analysis=c.get(root).json()['prd_analysis']
    assert analysis['prd_id']==saved['id'] and not analysis['scope_approved'] and analysis['count']==6
    state=c.get(root+'/engineering-drafts').json()
    assert all(r['data']['prd_id']==saved['id'] for r in state['drafts'])
    assign={'action':'assign','revisions':{state['drafts'][0]['id']:1},'target_version':'v3','owner_id':state['members'][0]['id']}
    assert c.post(root+'/engineering-drafts/change',json=assign).status_code==422
    assert c.post(root+'/stages',json=payload).status_code==409
    repeat=c.post(root+'/stages',json=decision(saved['data']['content'],saved['id'],saved['id']))
    assert repeat.json()['job_id']==response.json()['job_id']
    assert len(db.rows(pid,'prd'))==2
    assert c.post(root+'/prd/'+old['id']+'/parse',json={'mode':'demo'}).status_code==409
    assert c.post(root+'/prd/'+saved['id']+'/parse',json={'mode':'demo'}).json()['job_id']==response.json()['job_id']


def test_first_approval_failure_does_not_lose_prd(client, monkeypatch):
    pid,_=setup_plan(client)
    root='/api/projects/'+pid
    candidate=new_candidate(pid)
    with db.connect() as c:
        c.execute("DELETE FROM stage_events WHERE project_id=? AND decision='prd_approval'",(pid,))
        c.execute("DELETE FROM records WHERE project_id=? AND kind='prd'",(pid,))
    bad=decision('正文')
    del bad['prd']
    bad['output_ids']=[candidate['id']]
    assert client.post(root+'/stages',json=bad).status_code==422
    assert not db.rows(pid,'prd')
    def fail(*args):raise ValueError('模拟模型不可用')
    monkeypatch.setattr(adapters,'model_json',fail)
    res=client.post(root+'/stages',json=decision('首版正文',candidate=candidate['id'],mode='live'))
    assert res.status_code==200,res.text
    assert wait(client,res.json()['job_id'])['status']=='failed'
    prd=db.latest(pid,'prd')
    assert prd['data']['version']==1 and prd['data']['content']=='首版正文'
    assert client.get(root).json()['prd_analysis']['error']=='模拟模型不可用'
    retry=client.post(root+'/prd/'+prd['id']+'/parse',json={'mode':'demo'})
    assert wait(client,retry.json()['job_id'])['status']=='completed'
    with db.connect() as c:
        events=c.execute("SELECT output_ids FROM stage_events WHERE project_id=? AND decision='prd_approval'",(pid,)).fetchall()
    assert len(events)==1 and prd['id'] in json.loads(events[0]['output_ids'])
