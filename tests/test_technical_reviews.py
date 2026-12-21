from test_handoffs import client,project
from backend import db

def test_manual_review_independent_and_versioned(client):
    pid=project(client)
    root='/api/projects/'+pid+'/technical-reviews'
    body=dict(title='接口兼容性评估',detail='核对现有接口兼容能力',track='software')
    r=client.post(root,json=body)
    assert r.status_code==200,r.text
    first=r.json()
    assert not db.rows(pid,'work_item')
    response=client.post(root,json=body|{'previous_id':first['id'],'detail':'补充兼容性要求'})
    assert response.status_code==200,response.text
    assert len(client.get(root).json()['items'])==1
    assert len(db.rows(pid,'technical_review'))==2
    assert client.post(root,json=body|{'previous_id':first['id']}).status_code==409

def test_assigned_task_appears_without_duplicate_task(client):
    pid=project(client)
    task=db.add(pid,'work_item',{'kind':'engineering_task','title':'软件实现','detail':'实现功能','owner':'admin','track':'software','prd_id':'version','proposal_id':'plan'})
    r=client.get('/api/projects/'+pid+'/technical-reviews')
    assert r.status_code==200
    item=r.json()['items'][0]
    assert item['data']['task_id']==task['id']
    assert item['data']['prd_id']=='version'
    assert len(db.rows(pid,'work_item'))==1

def test_supplement_preserves_task_and_submitted_conclusion(client):
    pid=project(client)
    root='/api/projects/'+pid+'/technical-reviews'
    task=db.add(pid,'work_item',dict(kind='engineering_task',title='终端适配',detail='验证终端',track='software',owner='admin'))
    automatic=client.get(root).json()['items'][0]
    data=dict(title='接口补充',detail='核对接口',owner_id=automatic['data']['owner_id'],track='software',task_id=task['id'])
    item=client.post(root,json=data).json()
    assert {r['id'] for r in client.get(root).json()['items']}=={item['id'],automatic['id']}
    response=client.post(root,json=data|dict(previous_id=item['id'],submitted=True,feasibility='可行',recommendation='复用',risks='无',dependencies='无',questions='无',conclusion='可行'))
    assert response.status_code==200,response.text
    assert client.post(root,json=data|dict(previous_id=response.json()['id'])).status_code==409
