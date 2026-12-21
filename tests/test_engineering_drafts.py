from test_handoffs import client, project
from test_design_basis import approval
from backend import adapters, db, engineering_drafts as drafts


def setup_plan(c):
    pid = project(c)
    baseline = db.add(pid, 'baseline', {})
    tone = db.add(pid, 'product_tone', {'baseline_id': baseline['id'], 'status': 'confirmed'})
    needs = [db.add(pid, 'need', {'title':title, 'status':'confirmed', 'tone_id':tone['id']}) for title in ('播放', '音量')]
    features = [{'name':n['data']['title'], 'need_ids':[n['id']]} for n in needs]
    plan = db.add(pid, 'proposal', {'features':features,'tone_id':tone['id'],'baseline_id':baseline['id']})
    db.add(pid, 'selection', {'proposal_id':plan['id']})
    prd = db.add(pid, 'prd', {'proposal_id':plan['id'], 'need_ids':[n['id'] for n in needs],
                               'content':'# 播放\n支持 SIP 播放\n## 音量\n音量可调'})
    approval(pid,prd['id'])
    return pid, '/api/projects/'+pid+'/engineering-drafts'


def test_model_source_validation(client, monkeypatch):
    pid,root = setup_plan(client)
    def fake(prompt, context, schema):
        assert len(context['features'])==2 and context['prd'][1]['title']=='音量'
        return {'tasks':[dict(feature_index=i, title='软件控制',track='software',priority='P1',detail='要求达到88W',
                    deliverables='程序',acceptance='验证播放',dependencies='无',specifications='88W',sections=[i]) for i in (0,1)]}
    monkeypatch.setattr(adapters,'model_json',fake)
    r=client.post(root+'/generate',json={'mode':'live'})
    assert r.status_code==200,r.text
    data=client.get(root).json()['drafts']
    assert len(data)==2 and all(d['data']['specifications']=='待确认' and '88W' not in d['data']['detail'] for d in data)
    def missing(*args):
        return {'tasks':fake(*args)['tasks'][:1]}
    monkeypatch.setattr(adapters,'model_json',missing)
    assert client.post(root+'/generate',json={}).status_code==422
    assert len(client.get(root).json()['drafts'])==2
    assert not db.rows(pid,'work_item')


def test_edit_merge_regenerate_and_assign(client):
    c=client
    pid,root=setup_plan(c)
    generate=lambda:c.post(root+'/generate',json={'mode':'demo'})
    assert generate().status_code==200
    state=c.get(root).json()
    rows=state['drafts']
    assert len(rows)==6 and {r['data']['track'] for r in rows}=={'software','hardware','structure'}
    t,v=[r for r in rows if r['data']['track']=='software']
    fields={k:t['data'][k] for k in drafts.Task.model_fields}
    edit={'action':'edit','revisions':{t['id']:1},'task':fields|{'title':'人工修订','priority':'P0','track':'hardware'}}
    assert c.post(root+'/change',json=edit).status_code==200
    assert c.post(root+'/change',json=edit).status_code==409
    merge={'action':'merge','revisions':{t['id']:2,v['id']:1}}
    assert c.post(root+'/change',json=merge).status_code==200
    assert generate().status_code==200
    latest=c.get(root).json()['drafts']
    assert len(latest)==11
    merged=next(r for r in latest if r['id']==t['id'])
    assert merged['data']['title']=='人工修订' and set(merged['data']['sections'])=={0,1}
    assert any(t['id'] in r['matches'] for r in latest[:6])
    assign={'action':'assign','revisions':{t['id']:3},'target_version':'v2','owner_id':'invalid'}
    assert c.post(root+'/change',json=assign).status_code==422
    assign['owner_id']=state['members'][0]['id']
    res=c.post(root+'/change',json=assign)
    assert res.status_code==200,res.text
    assert c.post(root+'/change',json=assign).status_code==409
    item=db.rows(pid,'work_item')[0]
    assert item['data']['priority']=='P0' and len(item['data']['need_ids'])==2 and item['data']['owner']=='admin'
    task={'kind':'engineering_task','title':'手动更新','detail':'开发进行中','source':'研发任务','owner':'admin',
          'previous_id':item['id'],'target_version':'v2','track':'hardware','status':'in_progress'}
    saved=c.post('/api/projects/'+pid+'/work-items',json=task).json()
    assert saved['data']['proposal_id']==item['data']['proposal_id']
    assert generate().status_code==200
    assert db.latest(pid,'work_item')==saved
    similar=next(r for r in c.get(root).json()['drafts'] if saved['id'] in r['matches'])
    assign['revisions']={similar['id']:similar['revision']}
    assert c.post(root+'/change',json=assign).status_code==409
    new=db.add(pid,'prd',db.latest(pid,'prd')['data'])
    approval(pid,new['id'])
    assert c.post(root+'/change',json=assign|{'confirm_similar':True}).status_code==409


def test_access_and_prerequisites(client):
    c=client
    empty=project(c)
    assert c.post('/api/projects/'+empty+'/engineering-drafts/generate',json={'mode':'demo'}).status_code==422
    pid,root=setup_plan(c)
    result=c.post('/api/admin/accounts',json={'name':'dev-one','password':'test-password-123','role':'engineering',
        'roles':['engineering'],'product_lines':['PA'],'project_ids':[pid]})
    assert result.status_code==200,result.text
    c.post('/api/auth/login',json={'name':'dev-one','password':'test-password-123'})
    assert c.get(root).json()=={'can_manage':False}
    assert c.post(root+'/generate',json={'mode':'demo'}).status_code==403
    with db.connect() as conn:
        conn.execute("INSERT INTO project_approvers SELECT ?,'technical_feasibility',id FROM users WHERE name='dev-one'",(pid,))
    assert c.post(root+'/generate',json={'mode':'demo'}).status_code==200
    assert c.get('/api/projects/'+empty+'/engineering-drafts').status_code in (403,404)

def test_model_failure_keeps_diagnostic(client, monkeypatch):
    import httpx
    import pytest
    pid, _ = setup_plan(client)
    prd = db.latest(pid,'prd')
    plan = db.record(prd['data']['proposal_id'],pid,'proposal')
    def timeout(*args):
        raise httpx.ReadTimeout('timed out')
    monkeypatch.setattr(adapters,'model_json',timeout)
    with pytest.raises(httpx.ReadTimeout):
        drafts.generate(pid,'PA',plan,prd,'live')
    monkeypatch.setattr(adapters,'model_json',lambda *args: {'tasks':[]})
    with pytest.raises(ValueError, match='格式校验失败'):
        drafts.generate(pid,'PA',plan,prd,'live')

def test_generate_disconnect_returns_actionable_error(client, monkeypatch):
    import httpx
    pid, root = setup_plan(client)
    def disconnected(*args):
        raise httpx.RemoteProtocolError('Server disconnected without sending a response.')
    monkeypatch.setattr(adapters,'model_json',disconnected)
    response=client.post(root+'/generate',json={'mode':'live'})
    assert response.status_code==502
    assert '断开连接' in response.json()['detail']
    assert client.get(root).json()['drafts']==[]
