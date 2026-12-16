"""Single-product dispatch and Excel results use project and test-role boundaries."""
import io
import base64
import json
import os
import tempfile
import time
import pytest
import httpx

os.environ.setdefault('DATA_DIR',tempfile.mkdtemp(prefix='foundry-test-execution-'))
os.environ['BOOTSTRAP_PASSWORD']='test-password-123'
os.environ['BOOTSTRAP_PRODUCT_LINES']='PA'
os.environ['BOOTSTRAP_BUSINESS_ROLES']='product,engineering'
os.environ['COOKIE_SECURE']='false'

from fastapi.testclient import TestClient
from openpyxl import Workbook
from backend.main import app
from backend import db,test_execution


@pytest.fixture(autouse=True)
def isolated_database(tmp_path,monkeypatch):
    previous_root,previous_files=db.ROOT,db.FILES
    db.ROOT=tmp_path
    db.FILES=tmp_path/'files'
    db.FILES.mkdir()
    monkeypatch.setenv('DATA_DIR',str(tmp_path))
    monkeypatch.setenv('BOOTSTRAP_PASSWORD','test-password-123')
    monkeypatch.setenv('BOOTSTRAP_PRODUCT_LINES','PA')
    monkeypatch.setenv('BOOTSTRAP_BUSINESS_ROLES','product,engineering')
    try:
        yield
    finally:
        db.ROOT,db.FILES=previous_root,previous_files


def workbook(statuses,model='IPS-M1-D2W'):
    book=Workbook();sheet=book.active;sheet.title='测试结果'
    sheet.append(['设备测试报告'])
    sheet.append(['设备名称',None,model+' - 192.168.100.17','型号',model])
    sheet.append(['软件版本',None,'s1.0.2','硬件版本','Ver1.1'])
    sheet.append(['测试时间'])
    sheet.append(['序号','测试项','测试步骤','预期结果','实际结果','备注'])
    for index,status in enumerate(statuses,1):
        sheet.append([index,f'功能点 {index}','执行测试步骤','预期通过',status,'现场备注' if status!='通过' else ''])
        if index==1:sheet.append([None,None,'续行步骤','续行预期',None,'续行备注'])
    blob=io.BytesIO();book.save(blob);return blob.getvalue()


def prepare(admin):
    admin.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
    project=admin.post('/api/projects',json={'product_line':'PA','name':'Excel 测试产品项目','direction':'网络广播、扬声器'}).json()
    pid=project['id']
    with db.connect() as c:c.execute('UPDATE products SET model=? WHERE id=?',('IPS-M1-D2W',project['product_id']))
    baseline=db.add(pid,'baseline',{'competitor_id':'synthetic','reason':'测试资料'},'admin')
    tone=db.add(pid,'product_tone',{'baseline_id':baseline['id'],'status':'confirmed'},'admin')
    needs=[db.add(pid,'need',{'title':f'功能 {index}','status':'confirmed','tone_id':tone['id'],
                             'allocation':{'acceptance':'现场验证通过'}},'admin') for index in (1,2,3)]
    plan=db.add(pid,'proposal',{'baseline_id':baseline['id'],'tone_id':tone['id'],'need_ids':[row['id'] for row in needs],
                'features':[{'name':f'功能点 {index}','need_ids':[needs[index-1]['id']],
                             'our_behavior':'设备完成目标功能','risks':'现场环境待核对'} for index in (1,2,3)]},'admin')
    db.add(pid,'selection',{'proposal_id':plan['id']},'admin')
    db.add(pid,'work_item',{'kind':'test_handoff','software_version':'FW1','hardware_version':'HW1','structure_version':'ST1','scope':'完整功能范围','excluded_scope':'无'},'admin')
    tester_name='excel-tester-'+pid[:8]
    created=admin.post('/api/admin/accounts',json={'name':tester_name,'password':'test-password-123',
        'role':'test','roles':['test'],'product_lines':['PA'],'project_ids':[pid]})
    assert created.status_code==200,created.text
    return pid,tester_name


def test_parse_supplied_excel_layout_and_continuation():
    report=test_execution.parse_report(workbook(['通过','待审核',None]))
    assert report['metadata']['型号']=='IPS-M1-D2W'
    assert [row['outcome'] for row in report['points']]==['passed','pending','not_run']
    assert '续行步骤' in report['points'][0]['steps'] and '续行备注' in report['points'][0]['notes']


def test_external_platform_json_contract(monkeypatch):
    captured=[]
    report=workbook(['通过'])
    def handler(request):
        captured.append(request)
        return httpx.Response(200,json={'filename':'设备测试结果.xlsx','excel_base64':base64.b64encode(report).decode()})
    original_client=httpx.Client
    monkeypatch.setenv('TEST_PLATFORM_URL','https://test-platform.example.test/execute')
    monkeypatch.setenv('TEST_PLATFORM_API_KEY','synthetic-test-key')
    monkeypatch.setattr(test_execution.httpx,'Client',lambda **options:original_client(transport=httpx.MockTransport(handler),**options))
    filename,blob=test_execution.send_to_platform({'id':'run-1','data':{'device':{'model':'IPS-M1-D2W'},
        'features':[{'name':'广播功能'}],'points':[{'id':'TP-001'}],'proposal_id':'proposal-1','prd_id':'prd-1'}})
    assert filename=='设备测试结果.xlsx' and blob==report
    payload=json.loads(captured[0].content)
    assert payload['request_id']=='run-1' and payload['test_plan'][0]['id']=='TP-001'
    assert captured[0].headers['authorization']=='Bearer synthetic-test-key'


def test_test_run_excel_import_generates_issues_and_keeps_source_file():
    with TestClient(app) as admin:
        pid,tester_name=prepare(admin);root=f'/api/projects/{pid}'
        with TestClient(app) as tester:
            tester.post('/api/auth/login',json={'name':tester_name,'password':'test-password-123'})
            context=tester.get(root+'/test-runs/context')
            assert context.status_code==200,context.text
            assert context.json()['device']['model']=='IPS-M1-D2W' and len(context.json()['features'])==3
            planned=tester.post(root+'/test-runs',json={'mode':'demo'})
            assert planned.status_code==200,planned.text
            run=planned.json();assert len(run['data']['points'])==3
            blob=workbook(['通过','待审核',None])
            imported=tester.post(root+'/test-runs/'+run['id']+'/results',files={'file':('结果.xlsx',blob)})
            assert imported.status_code==200,imported.text
            summary=imported.json()['data']
            assert summary['status']=='failed' and summary['counts']=={'passed':1,'failed':0,'pending':1,'blocked':0,'not_run':1}
            assert len(summary['issue_ids'])==2 and len(summary['point_result_ids'])==3
            assert tester.get('/api/files/'+summary['file_id']).content==blob
            listed=tester.get(root+'/test-runs').json()
            assert listed[0]['result']['id']==imported.json()['id']
            issues=[row for row in tester.get(root+'/work-items').json() if row['data'].get('kind')=='issue']
            assert len(issues)==2 and all(row['data']['result_id'] for row in issues)
            manual=tester.post(root+'/work-items',json={'kind':'issue','title':'人工发现断网异常','detail':'断网后未恢复',
                'source':'测试人员现场发现','owner':tester_name})
            assert manual.status_code==200,manual.text
            assert tester.post(root+'/test-runs/'+run['id']+'/results',files={'file':('重复.xlsx',blob)}).status_code==409
            next_run=tester.post(root+'/test-runs',json={'mode':'demo'}).json()
            wrong=tester.post(root+'/test-runs/'+next_run['id']+'/results',files={'file':('错误设备.xlsx',workbook(['通过']*3,'OTHER'))})
            assert wrong.status_code==422
            success=tester.post(root+'/test-runs/'+next_run['id']+'/results',files={'file':('复测.xlsx',workbook(['通过']*3))})
            assert success.status_code==200,success.text
            assert success.json()['data']['status']=='passed' and success.json()['data']['counts']['passed']==3


def test_dispatch_and_pilot_upload_require_test_role_and_preserve_evidence(monkeypatch):
    with TestClient(app) as admin:
        pid,tester_name=prepare(admin);root=f'/api/projects/{pid}'
        assert admin.post(root+'/test-runs',json={'mode':'demo'}).status_code==403
        with TestClient(app) as tester:
            tester.post('/api/auth/login',json={'name':tester_name,'password':'test-password-123'})
            demo=tester.post(root+'/test-runs',json={'mode':'demo'}).json()
            monkeypatch.setenv('TEST_PLATFORM_URL','https://test-platform.example.test/execute')
            assert tester.post(root+'/test-runs/'+demo['id']+'/send',json={}).status_code==422
            with db.connect() as c:c.execute('UPDATE products SET model=? WHERE id=(SELECT product_id FROM projects WHERE id=?)',('',pid))
            assert tester.post(root+'/test-runs',json={'mode':'live'}).status_code==422
            with db.connect() as c:c.execute('UPDATE products SET model=? WHERE id=(SELECT product_id FROM projects WHERE id=?)',('IPS-M1-D2W',pid))
            monkeypatch.setattr(test_execution.adapters,'model_json',lambda task,data,schema:{'points':[
                {'feature_index':index,'title':f'功能点 {index+1}','steps':'执行测试步骤','expected':'应符合预期'}
                for index in range(3)]})
            run=tester.post(root+'/test-runs',json={'mode':'live'}).json()
            monkeypatch.setattr(test_execution,'send_to_platform',lambda payload:('平台返回.xlsx',workbook(['通过']*3)))
            dispatched=tester.post(root+'/test-runs/'+run['id']+'/send',json={})
            assert dispatched.status_code==200,dispatched.text
            for _ in range(100):
                task=tester.get('/api/jobs/'+dispatched.json()['job_id']).json()
                if task['status'] in ('completed','failed'):break
                time.sleep(.05)
            assert task['status']=='completed',task
            assert task['result']['data']['status']=='passed'
            assert tester.post(root+'/work-items',json={'kind':'pilot','title':'客户试点','detail':'现场反馈',
                'source':'测试人员','owner':tester_name}).status_code==422
            pilot=tester.post(root+'/pilots/upload',files={'file':('试点反馈.txt',b'Customer feedback')},
                data={'customer':'学校客户','scenario':'走廊广播试点','summary':'语音清晰，待现场复核','run_id':run['id']})
            assert pilot.status_code==200,pilot.text
            assert tester.get('/api/files/'+pilot.json()['file_id']).content==b'Customer feedback'
            assert pilot.json()['data']['run_id']==run['id']
