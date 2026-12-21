"""Delivery versions replace the integration workspace without rewriting history."""
import json
import pytest
from fastapi.testclient import TestClient
from backend import db, handoffs
from backend.main import app

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'ROOT',tmp_path)
    monkeypatch.setattr(db,'FILES',tmp_path/'files');db.FILES.mkdir()
    for key,value in {'BOOTSTRAP_USER':'admin','BOOTSTRAP_PASSWORD':'test-password-123','BOOTSTRAP_PRODUCT_LINES':'PA,PBX','BOOTSTRAP_BUSINESS_ROLES':'product,engineering,test','COOKIE_SECURE':'false'}.items():monkeypatch.setenv(key,value)
    with TestClient(app) as c:
        assert c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'}).status_code==200
        yield c

def project(c):
    assert c.post('/api/auth/line',json={'product_line':'PA'}).status_code==200
    r=c.post('/api/projects',json={'product_line':'PA','name':'测试移交验证','direction':'广播、扬声器'})
    assert r.status_code==200,r.text
    return r.json()['id']

DELIVERY=dict(kind='test_handoff',title='交付测试版本',detail='核对版本和功能范围',owner='admin',source='研发登记',software_version='FW1',hardware_version='HW1',structure_version='ST1',scope='广播功能',excluded_scope='无')

def test_delivery_fields_permissions_and_retired_stage(client):
    c=client;pid=project(c);root='/api/projects/'+pid
    for field in ('software_version','hardware_version','structure_version','scope','excluded_scope'):
        assert c.post(root+'/work-items',json=DELIVERY|{field:' '}).status_code==422
    saved=c.post(root+'/work-items',json=DELIVERY);assert saved.status_code==200,saved.text
    assert saved.json()['data']['device_id']==saved.json()['data']['batch']==''
    updated=c.post(root+'/work-items',json=DELIVERY|{'previous_id':saved.json()['id'],'software_version':'FW2','device_id':'DEVICE-01','batch':'P1'})
    assert updated.status_code==200,updated.text
    assert db.record(saved.json()['id'],pid,'work_item')['data']['software_version']=='FW1'
    assert handoffs.latest(pid)['device_id']=='DEVICE-01'
    assert c.post(root+'/work-items',json=DELIVERY|{'kind':'prototype_integration'}).status_code==422
    assert c.post(root+'/stages',json={'stage':'prototype','status':'completed','owner':'admin','reason':'旧阶段不再使用'}).status_code==422
    assert not any(s['stage']=='prototype' for s in c.get(root+'/timeline').json()['stages'])
    other=project(c);foreign=db.add(other,'work_item',{'kind':'prototype_integration','software_version':'foreign'},'admin')
    assert c.post(root+'/work-items',json=DELIVERY|{'prototype_id':foreign['id']}).status_code==422
    account=c.post('/api/admin/accounts',json={'name':'handoff-tester','password':'test-password-123','role':'test','roles':['test'],'product_lines':['PA'],'project_ids':[pid]})
    assert account.status_code==200,account.text
    c.post('/api/auth/login',json={'name':'handoff-tester','password':'test-password-123'})
    assert c.get(root+'/work-items').status_code==200
    assert c.post(root+'/work-items',json=DELIVERY).status_code==403
    assert c.get('/api/projects/'+other+'/work-items').status_code in (403,404)
    c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
    c.post('/api/auth/line',json={'product_line':'PBX'})
    assert c.get(root+'/work-items').status_code in (403,404)


def test_legacy_resolution_and_frozen_test_snapshot(client):
    c=client;pid=project(c);root='/api/projects/'+pid
    old=db.add(pid,'work_item',{'kind':'prototype_integration','title':'旧集成','software_version':'old-FW','hardware_version':'old-HW','structure_version':'old-ST','batch':'old-batch'},'admin')
    delivery=db.add(pid,'work_item',{'kind':'test_handoff','title':'旧移交','prototype_id':old['id'],'scope':'广播','excluded_scope':'旧问题待复测'},'admin')
    db.add(pid,'work_item',{'kind':'prototype_integration','software_version':'unrelated-FW','hardware_version':'unrelated-HW'},'admin')
    event_id=db.uid()
    with db.connect() as conn:
        conn.execute('INSERT INTO stage_events (id,project_id,stage,track,status,owner,blocker,reason,output_ids,decision,author,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                     (event_id,pid,'prototype','main','completed','admin','','历史集成依据',json.dumps([old['id']]),'','admin',db.now()))
    timeline=c.get(root+'/timeline').json()
    assert timeline['historical_integration_events'][0]['id']==event_id
    assert not any(s['stage']=='prototype' for s in timeline['stages'])
    listed=c.get(root+'/work-items').json();resolved=next(r['data'] for r in listed if r['id']==delivery['id'])
    assert resolved['software_version']=='old-FW' and resolved['batch']=='old-batch'
    assert 'software_version' not in db.record(delivery['id'],pid,'work_item')['data']
    baseline=db.add(pid,'baseline',{'competitor_id':'synthetic','reason':'测试资料'},'admin')
    tone=db.add(pid,'product_tone',{'baseline_id':baseline['id'],'status':'confirmed'},'admin')
    need=db.add(pid,'need',{'title':'广播功能','status':'confirmed','tone_id':tone['id'],'allocation':{'acceptance':'音频清晰'}},'admin')
    proposal=db.add(pid,'proposal',{'baseline_id':baseline['id'],'tone_id':tone['id'],'need_ids':[need['id']],'features':[{'name':'广播功能','need_ids':[need['id']],'our_behavior':'播放广播'}]},'admin')
    db.add(pid,'selection',{'proposal_id':proposal['id']},'admin')
    run=c.post(root+'/test-runs',json={'mode':'demo'});assert run.status_code==200,run.text
    snapshot=run.json()['data']['device']['handoff']
    assert snapshot['id']==delivery['id'] and snapshot['software_version']=='old-FW'
    assert snapshot['known_issues']=='旧问题待复测'
    newer=c.post(root+'/work-items',json=DELIVERY|{'previous_id':delivery['id'],'software_version':'new-FW'})
    assert newer.status_code==200,newer.text
    assert c.get(root+'/test-runs/context').json()['device']['handoff']['software_version']=='new-FW'
    assert c.get(root+'/test-runs').json()[0]['data']['device']['handoff']==snapshot
    assert db.record(old['id'],pid,'work_item')['data']['software_version']=='old-FW'

def test_review_current_submission_only(client):
    pid=project(client)
    url='/api/projects/'+pid+'/work-items'
    handoff=client.post(url,json=DELIVERY).json()
    review=dict(kind='test_handoff_review',title='测试接收',source='人工核对',owner='admin',detail='补充说明',status='returned',source_ids=[handoff['id']])
    assert client.post(url,json=review).status_code==422
    submitted=client.post(url,json=DELIVERY|dict(status='pending_review',previous_id=handoff['id'])).json()
    assert client.post(url,json=review).status_code==422
    assert client.post(url,json=review|dict(source_ids=[submitted['id']])).status_code==200
