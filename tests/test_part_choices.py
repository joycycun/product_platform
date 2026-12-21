import time
from test_handoffs import client
from test_engineering_drafts import setup_plan
from test_design_basis import approval
from backend import db,adapters,company_directory as directory

def seed(pid):
    with db.connect() as c:
        for i,part_model in enumerate(['SP-A1','SP-A1','SP-B2','','SP-X']):
            model=directory.model_row(c,'PA','已有扬声器','P'+str(i))
            part=directory.component_row(c,model['id'],'project',pid,'扬声器',part_model)
            doc=directory.document_row(c,model['id'],part['id'],'project',pid,'test',db.uid(),'原始资料','3','原件.pdf','','')
            c.execute('INSERT INTO company_facts VALUES(?,?,?,?,?,?,?,?,?,?,?)',(db.uid(),doc['id'],part['id'],'specification','额定功率','5W','额定功率 5W',2,'verified' if i!=4 else 'pending','admin',db.now()))
            c.execute('INSERT INTO knowledge_reviews VALUES(?,?,?,?,?,?,?,?,?)',(db.uid(),doc['id'],'verified',1,'["product","engineering"]','admin','核对通过','admin',db.now()))

def wait(c,root):
    for _ in range(120):
        tasks=c.get(root).json()['tasks']
        if tasks and tasks[0]['job'] and tasks[0]['job']['status'] in ('completed','failed'):
            return tasks[0]
        time.sleep(.05)
    raise AssertionError('component analysis not finished')

def test_parts_automatic_history_and_owner(client,monkeypatch):
    pid,_=setup_plan(client)
    seed(pid)
    root='/api/projects/'+pid
    path=root+'/part-choices'
    owner=client.post('/api/admin/accounts',json=dict(name='parts-dev',password='password-test',role='engineering',product_lines=['PA'],project_ids=[pid]))
    assert owner.status_code==200
    pick=dict(part=0,feature=0,evidence=0,risks=[0],missing=[1],requirement='杜撰规格 99W')
    def fake(prompt,data,schema):
        assert data['prd'] and len(data['parts'])==3 and not any(p['model']=='SP-X' for p in data['parts'])
        return {'picks':[pick,pick|{'part':1}]}
    monkeypatch.setattr(adapters,'model_json',fake)
    task=dict(kind='engineering_task',track='hardware',title='扬声器开发',detail='扬声器播放联调',source='研发安排',target_version='V1',owner='parts-dev')
    saved=client.post(root+'/work-items',json=task).json()
    first=wait(client,path)
    assert first['job']['status']=='completed',first
    assert len(first['choices'])==2
    ai,local=first['choices']
    assert ai['part']['model']=='SP-A1' and ai['part']['facts'][0]['value']=='5W'
    assert '99W' not in str(ai)
    assert local['part']['pending'] and not local['part']['facts']
    url=path+'/'+ai['id']+'/decision'
    decision=dict(result='adopt',reason='已确认适配',revision=first['analysis']['revision'])
    assert client.post(url,json=decision).status_code==403
    client.post('/api/auth/login',json={'name':'parts-dev','password':'password-test'})
    assert client.post(url,json=decision).status_code==200
    assert client.post(path+'/'+local['id']+'/decision',json=decision).status_code==422
    updated=client.post(root+'/work-items',json=task|dict(previous_id=saved['id'],detail='增加功率限制')).json()
    assert client.get(path).json()['tasks'][0]['stale']
    assert client.post(url,json=decision).status_code==409
    def retry():
        response=client.post(path+'/analyze',json={'task_id':updated['id'],'mode':'live'})
        assert response.status_code==200,response.text
        return wait(client,path)
    pick['risks']=[2]
    again=retry()
    assert again['choices'][0]['change']=='changed'
    assert again['choices'][0]['decisions'][0]['reason']=='已确认适配'
    assert again['choices'][0]['id']==ai['id']
    prd=db.add(pid,'prd',db.latest(pid,'prd')['data'])
    approval(pid,prd['id'])
    assert client.get(path).json()['tasks'][0]['stale']
    monkeypatch.setattr(adapters,'model_json',lambda *args:dict(picks=[pick|{'part':2}]))
    third=retry()
    assert {r['part']['model']:r['change'] for r in third['choices']}=={'SP-A1':'invalid','SP-B2':'added','SP-X':'same'}
    monkeypatch.setattr(adapters,'model_json',lambda *args:dict(picks=[pick|{'part':99}]))
    failed=retry()
    assert failed['job']['status']=='failed'
    assert failed['choices']==third['choices']

def test_draft_assignment_triggers_scoped_match_and_revocation(client):
    pid,path=setup_plan(client)
    seed(pid)
    with db.connect() as c:
        c.execute("UPDATE company_components SET name='播放' WHERE model='SP-A1'")
    assert client.post(path+'/generate',json={'mode':'demo'}).status_code==200
    state=client.get(path).json()
    draft=next(r for r in state['drafts'] if '播放' in r['data']['title'])
    response=client.post(path+'/change',json=dict(action='assign',owner_id=state['members'][0]['id'],
        target_version='v1',revisions={draft['id']:draft['revision']}))
    assert response.status_code==200,response.text
    url='/api/projects/'+pid+'/part-choices'
    t=wait(client,url)
    assert t['task_id']==response.json()['task_id']
    assert t['analysis']['mode']=='demo'
    choice=t['choices'][0]
    with db.connect() as c:
        c.execute("UPDATE knowledge_reviews SET status='disabled' WHERE source_id=?",(choice['part']['doc_id'],))
    assert client.get(url).json()['tasks'][0]['choices']==[]
    assert client.post(url+'/'+choice['id']+'/decision',json=dict(result='adopt',reason='已核对',revision=t['analysis']['revision'])).status_code==409
