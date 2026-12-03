"""The grouped pages persist real records and retain object boundaries."""
import os, tempfile
os.environ.setdefault('DATA_DIR',tempfile.mkdtemp(prefix='foundry-navigation-'))
os.environ['BOOTSTRAP_PASSWORD']='test-password-123'
os.environ['BOOTSTRAP_PRODUCT_LINES']='PA'
os.environ['BOOTSTRAP_BUSINESS_ROLES']='product,engineering'
os.environ['COOKIE_SECURE']='false'
from fastapi.testclient import TestClient
from backend.main import app
from backend import db

def login(client,name='admin',password='test-password-123'):
    response=client.post('/api/auth/login',json={'name':name,'password':password})
    assert response.status_code==200,response.text
    lines=client.get('/api/me').json()['product_lines']
    if len(lines)>1:assert client.post('/api/auth/line',json={'product_line':'PA'}).status_code==200

def test_project_phase_records_keep_history_and_role_boundaries():
    with TestClient(app) as admin:
        login(admin)
        project=admin.post('/api/projects',json={'product_line':'PA','name':'导航记录验证','direction':'IP 广播、扬声器'}).json()
        assert project.get('id'),project
        pid=project['id'];root='/api/projects/'+pid
        created=admin.post(root+'/work-items',json={'kind':'test_plan','title':'走廊音量测试','detail':'在三种环境噪声下测量','source':'研发计划','owner':'研发',
            'status':'open','due_date':'2026-12-20','track':'general'})
        assert created.status_code==200,created.text
        first=created.json();assert first['data']['kind']=='test_plan'
        revised=admin.post(root+'/work-items',json={'kind':'test_plan','title':'走廊音量测试','detail':'增加高噪声环境','source':'评审修改','owner':'研发',
            'status':'in_progress','due_date':'2026-12-22','track':'general','previous_id':first['id'],'source_ids':[first['id']]})
        assert revised.status_code==200,revised.text
        current=admin.get(root+'/work-items').json()
        assert len(current)==1 and current[0]['data']['previous_id']==first['id']
        assert len([r for r in admin.get(root).json()['records'] if r['kind']=='work_item'])==2
        stale=admin.post(root+'/work-items',json={'kind':'test_plan','title':'走廊音量测试','detail':'旧版覆盖尝试','source':'研发计划','owner':'研发','previous_id':first['id']})
        assert stale.status_code==409
        bad=admin.post(root+'/work-items',json={'kind':'test_result','title':'不存在的来源','detail':'尝试跨项目关联','source':'测试','owner':'研发','source_ids':['missing']})
        assert bad.status_code==422
        account=admin.post('/api/admin/accounts',json={'name':'phase-sales','password':'role-password','role':'sales','roles':['sales'],
            'product_lines':['PA'],'project_ids':[pid]})
        assert account.status_code==200,account.text
        with TestClient(app) as sales:
            login(sales,'phase-sales','role-password')
            assert sales.get(root).json()['business_roles']==['sales']
            allowed=sales.post(root+'/work-items',json={'kind':'raw_requirement','title':'客户要求静音时段','detail':'学校夜间静音','source':'客户访谈','owner':'销售'})
            assert allowed.status_code==200,allowed.text
            denied=sales.post(root+'/work-items',json={'kind':'test_result','title':'擅自测试确认','detail':'未经研发验证','source':'销售','owner':'销售'})
            assert denied.status_code==403

def test_product_service_records_stay_in_line_and_version():
    with TestClient(app) as admin:
        login(admin)
        product=admin.post('/api/products',json={'product_line':'PA','name':'在售广播产品','owner':'产品组'}).json()['product']
        pid=product['id'];root='/api/products/'+pid
        version=admin.post(root+'/versions/historical',json={'hardware_version':'HW1','firmware_version':'FW1'}).json()['id']
        first=admin.post(root+'/work-items',json={'kind':'known_issue','title':'走廊回声','detail':'现场安装反馈需复现','source':'售后工单','owner':'售后',
            'version_id':version})
        assert first.status_code==200,first.text
        update=admin.post(root+'/work-items',json={'kind':'known_issue','title':'走廊回声','detail':'复现后待声学调整','source':'售后工单','owner':'售后',
            'status':'in_progress','version_id':version,'previous_id':first.json()['id']})
        assert update.status_code==200,update.text
        product_items=admin.get(root+'/work-items').json()
        assert product_items[0]['data']['previous_id']==first.json()['id']
        assert product_items[0]['history'][0]['id']==first.json()['id']
        feedback=admin.post(root+'/feedback',json={'source':'售后回访','quote':'高噪声环境下广播不清晰','issue':'迭代时核对音量余量'})
        assert feedback.status_code==200,feedback.text
        iteration=admin.post('/api/projects',json={'product_line':'PA','product_id':pid,'project_type':'iteration',
            'source_version_id':version,'name':'走廊广播迭代','direction':'网络音频、扬声器'})
        assert iteration.status_code==200,iteration.text
        context=admin.get('/api/projects/'+iteration.json()['id']+'/agent-context').json()['inherited_product_context']
        assert context['source_version_id']==version
        assert any(row['id']==feedback.json()['id'] for row in context['feedback'])
        assert [row['id'] for row in context['work_items'] if row['kind']=='known_issue']==[update.json()['id']]
        wrong=admin.post(root+'/work-items',json={'kind':'known_issue','title':'错误版本','detail':'版本不属于产品','source':'测试','owner':'售后','version_id':'wrong'})
        assert wrong.status_code==422
        foreign=admin.post('/api/admin/accounts',json={'name':'phase-pbx','password':'role-password','role':'support','roles':['support'],
            'product_lines':['PBX']})
        assert foreign.status_code==200,foreign.text
        with TestClient(app) as pbx:
            login(pbx,'phase-pbx','role-password')
            assert pbx.get(root+'/work-items').status_code==404
            assert pbx.post(root+'/work-items',json={'kind':'known_issue','title':'跨线写入','detail':'禁止跨线','source':'测试','owner':'售后'}).status_code==404
