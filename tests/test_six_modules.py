"""Six-module handoffs are versioned and checked at the API boundary."""
import os, tempfile
import json
os.environ.setdefault('DATA_DIR',tempfile.mkdtemp(prefix='foundry-six-'))
os.environ['BOOTSTRAP_PASSWORD']='test-password-123'
os.environ['BOOTSTRAP_PRODUCT_LINES']='PA'
os.environ['BOOTSTRAP_BUSINESS_ROLES']='product,engineering'
os.environ['COOKIE_SECURE']='false'
from fastapi.testclient import TestClient
from backend.main import app
from backend import db

def login(client,name='admin',password='test-password-123'):
    result=client.post('/api/auth/login',json={'name':name,'password':password})
    assert result.status_code==200,result.text
    if len(client.get('/api/me').json()['product_lines'])>1:
        assert client.post('/api/auth/line',json={'product_line':'PA'}).status_code==200

def create_item(client,pid,kind,**extra):
    payload={'kind':kind,'title':kind+' 验证','detail':'记录原因和处理依据','source':'测试资料','owner':'负责人'}|extra
    result=client.post('/api/projects/'+pid+'/work-items',json=payload)
    return result

def test_test_handoff_case_result_retest_and_designated_reviewer():
    with TestClient(app) as admin:
        login(admin)
        project=admin.post('/api/projects',json={'product_line':'PA','name':'六模块测试项目','direction':'学校广播、扬声器',
            'target_market':'中国','plan_start':'2026-12-01','plan_end':'2027-01-15'}).json()
        pid=project['id']
        assert project['target_market']=='中国' and project['plan_end']=='2027-01-15'
        reviewer=admin.post('/api/admin/accounts',json={'name':'six-test-reviewer','password':'test-password-123',
            'role':'test','roles':['test'],'product_lines':['PA'],'project_ids':[pid]}).json()['id']
        other=admin.post('/api/admin/accounts',json={'name':'six-test-other','password':'test-password-123',
            'role':'test','roles':['test'],'product_lines':['PA'],'project_ids':[pid]}).json()['id']
        assert admin.post('/api/admin/projects/'+pid+'/approvers',json={'decision':'test_conclusion','user_ids':[reviewer]}).status_code==200
        need=db.add(pid,'need',{'title':'广播清晰度','status':'confirmed'},'admin')
        prototype=create_item(admin,pid,'prototype_integration',batch='P1',software_version='FW2',hardware_version='HW2',structure_version='ST1')
        assert prototype.status_code==200,prototype.text
        prototype_id=prototype.json()['id']
        handoff=create_item(admin,pid,'test_handoff',prototype_id=prototype_id,scope='广播清晰度',status='pending_review')
        assert handoff.status_code==200,handoff.text
        with TestClient(app) as other_user:
            login(other_user,'six-test-other')
            denied=create_item(other_user,pid,'test_conclusion',source_ids=[handoff.json()['id']],status='completed')
            assert denied.status_code==403
        with TestClient(app) as tester:
            login(tester,'six-test-reviewer')
            case=create_item(tester,pid,'test_case',need_ids=[need['id']],steps='连接扬声器并播放语音',expected='走廊可清晰听见',status='completed')
            assert case.status_code==200,case.text
            case_id=case.json()['id']
            premature=create_item(tester,pid,'test_result',case_id=case_id,prototype_id=prototype_id,outcome='failed')
            assert premature.status_code==422
            approved=create_item(tester,pid,'test_handoff_review',source_ids=[handoff.json()['id']],status='completed')
            assert approved.status_code==200,approved.text
            failed=create_item(tester,pid,'test_result',case_id=case_id,prototype_id=prototype_id,outcome='failed')
            assert failed.status_code==200,failed.text
            issue=create_item(tester,pid,'issue',result_id=failed.json()['id'],status='open',severity='high')
            assert issue.status_code==200,issue.text
            without_retest=create_item(tester,pid,'issue',result_id=failed.json()['id'],status='closed',previous_id=issue.json()['id'])
            assert without_retest.status_code==422
            passed=create_item(tester,pid,'test_result',case_id=case_id,prototype_id=prototype_id,outcome='passed')
            closed=create_item(tester,pid,'issue',result_id=failed.json()['id'],status='closed',fix_version='FW2.1',
                retest_result_id=passed.json()['id'],previous_id=issue.json()['id'])
            assert closed.status_code==200,closed.text
            conclusion=create_item(tester,pid,'test_conclusion',status='completed',source_ids=[failed.json()['id'],passed.json()['id']],risk_decision='已复测通过')
            assert conclusion.status_code==200,conclusion.text
            assert conclusion.json()['data']['coverage']=={'confirmed_cases':1,'executed_cases':1,'passed_cases':1,'unresolved_issues':0}
            assert len([r for r in admin.get('/api/projects/'+pid+'/work-items').json() if r['data']['kind']=='issue'])==1

def test_knowledge_ai_review_product_reference_and_iteration_inputs():
    with TestClient(app) as admin:
        login(admin)
        product=admin.post('/api/products',json={'product_line':'PA','name':'现有走廊扬声器','owner':'产品组','target_market':'欧洲'}).json()['product']
        pid=product['id']
        project=admin.post('/api/projects',json={'product_line':'PA','name':'走廊扬声器升级','direction':'IP音频、扬声器'}).json()
        root='/api/projects/'+project['id']
        baseline=admin.post(root+'/reference-baselines',json={'product_id':pid,'reason':'沿用现有设备安装方式',
            'retained':'外壳尺寸','changed':'音频处理'}).json()
        assert baseline['data']['source_type']=='company_product' and baseline['data']['source_product_id']==pid
        knowledge=admin.post(root+'/knowledge',json={'title':'现有部件规格','content':'扬声器额定功率 8W','source_system':'internal',
            'external_id':'speaker','source_version':'1'}).json()
        assert knowledge['id'] not in [r['id'] for r in admin.get(root+'/agent-context').json()['records']]
        invalid=admin.post('/api/knowledge/'+knowledge['id']+'/controls',json={'status':'pending','ai_allowed':True,
            'allowed_roles':['product'],'owner':'产品组','reason':'尚未核对'})
        assert invalid.status_code==422
        approved=admin.post('/api/knowledge/'+knowledge['id']+'/controls',json={'status':'verified','ai_allowed':True,
            'allowed_roles':['product'],'owner':'产品组','reason':'已核对原文'})
        assert approved.status_code==200,approved.text
        assert knowledge['id'] in [r['id'] for r in admin.get(root+'/agent-context').json()['records']]
        citation=db.add(project['id'],'reference',{'source_project_id':project['id'],
            'source_record_id':knowledge['id'],'conditions':'仅供设计参考'},'admin')
        disabled=admin.post('/api/knowledge/'+knowledge['id']+'/controls',json={'status':'disabled','ai_allowed':False,
            'allowed_roles':['product'],'owner':'产品组','reason':'资料版本停用'})
        assert disabled.status_code==200
        assert citation['id'] in {item['record_id'] for item in disabled.json()['affected_references']}
        assert knowledge['id'] not in [r['id'] for r in admin.get(root+'/agent-context').json()['records']]
        with db.connect() as c:
            version=db.uid()
            c.execute('INSERT INTO release_versions(id,product_id,project_id,kind,hardware_version,firmware_version,released_at,previous_id,change_note,snapshot,created_at,author) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                (version,pid,None,'formal','HW1','FW1','2026-11-01',None,'现有发布','{}',db.now(),'测试'))
        service='/api/products/'+pid+'/work-items'
        feedback=admin.post(service,json={'kind':'support_feedback','title':'走廊回声','detail':'客户现场回声','source':'售后工单','owner':'售后',
            'version_id':version,'customer':'学校 A','scenario':'走廊广播','category':'defect'})
        assert feedback.status_code==200,feedback.text
        improvement=admin.post(service,json={'kind':'improvement_request','title':'降低回声','detail':'改善音频处理','source':'售后分析',
            'owner':'产品组','feedback_ids':[feedback.json()['id']],'target_version':'FW2','priority':'high'})
        assert improvement.status_code==200,improvement.text
        iteration=admin.post('/api/projects',json={'product_line':'PA','name':'回声改善迭代','direction':'音频处理、扬声器',
            'product_id':pid,'project_type':'iteration','source_version_id':version,'source_work_item_ids':[improvement.json()['id']]})
        assert iteration.status_code==200,iteration.text
        inherited=db.rows(iteration.json()['id'],'iteration_input')
        assert inherited[0]['data']['source_work_item_id']==improvement.json()['id']
        assert inherited[0]['data']['source_version_id']==version

def test_new_product_release_keeps_scope_structure_files_and_review_order():
    with TestClient(app) as admin:
        login(admin)
        project=admin.post('/api/projects',json={'product_line':'PA','name':'正式发布验证项目','direction':'广播终端、扬声器'}).json()
        pid=project['id'];root='/api/projects/'+pid
        comp=admin.post(root+'/competitors',json={'brand':'样例厂商','model':'S1','provenance':'demo'}).json()
        baseline=admin.post(root+'/baselines',json={'competitor_id':comp['id'],'reason':'设计方向参考'}).json()
        tone=db.add(pid,'product_tone',{'baseline_id':baseline['id'],'status':'confirmed'},'admin')
        need=db.add(pid,'need',{'title':'走廊广播','description':'走廊语音清晰','status':'confirmed','baseline_id':baseline['id'],
            'tone_id':tone['id'],'allocation':{'hardware':'扬声器'}},'admin')
        proposal=db.add(pid,'proposal',{'baseline_id':baseline['id'],'tone_id':tone['id'],'features':[{'name':'广播',
            'need_ids':[need['id']]}]},'admin')
        db.add(pid,'selection',{'proposal_id':proposal['id']},'admin')
        prd=db.add(pid,'prd',{'content':'已确认的 PRD','proposal_id':proposal['id'],'need_ids':[need['id']]},'admin')
        design=admin.post(root+'/files',files={'file':('speaker.step',b'professional CAD')},data={'metadata':json.dumps({
            'purpose':'design','proposal_id':proposal['id'],'prd_id':prd['id'],'need_ids':[need['id']],
            'hardware_feature_indexes':[0]})})
        assert design.status_code==200,design.text
        design_record=design.json()['record']['id'];file_id=design.json()['id']
        assert admin.post(root+'/reviews',json={'target_id':design_record,'discipline':'研发','conclusion':'通过',
            'comment':'已在专业工具核对设计'}).status_code==200
        validation=admin.post(root+'/validations',json={'target_id':design_record,'result':'样机验证通过','status':'通过'}).json()
        for stage,decision,outputs in [('scope','scope_approval',[need['id']]),('solution_prd','technical_feasibility',[proposal['id']]),
            ('solution_prd','prd_approval',[prd['id']]),('testing','verification',[validation['id']]),
            ('release_readiness','release_approval',[prd['id']])]:
            response=admin.post(root+'/stages',json={'stage':stage,'status':'completed','owner':'负责人',
                'reason':'人工核对后批准','decision':decision,'output_ids':outputs})
            assert response.status_code==200,response.text
        result=db.add(pid,'work_item',{'kind':'test_result','status':'completed','title':'样机验收结果'},'tester')
        conclusion=db.add(pid,'work_item',{'kind':'test_conclusion','status':'completed','title':'测试结论',
            'source_ids':[result['id']]},'tester')
        db.add(pid,'work_item',{'kind':'release_check','status':'completed','title':'资料齐备',
            'source_ids':[design_record]},'publisher')
        db.add(pid,'work_item',{'kind':'release_review','status':'completed','title':'发布评审',
            'result_id':conclusion['id'],'risk_decision':'无遗留高风险'},'publisher')
        base={'hardware_version':'HW2','firmware_version':'FW2','structure_version':'ST1','release_scope':'external',
            'target_market':'欧洲','plan_release_at':'2026-12-15','released_at':'2026-12-16',
            'final_file_ids':[file_id],'change_note':'完成广播终端发布'}
        assert admin.post(root+'/release',json=base|{'structure_version':''}).status_code==422
        released=admin.post(root+'/release',json=base)
        assert released.status_code==200,released.text
        snapshot=released.json()['snapshot']
        assert snapshot['final_file_ids']==[file_id] and snapshot['structure_version']=='ST1'
        versions=admin.get('/api/products/'+project['product_id']).json()['versions']
        assert versions[-1]['release_scope']=='external' and versions[-1]['plan_release_at']=='2026-12-15'
        assert versions[-1]['final_files'][0]['id']==file_id
        admin.post('/api/admin/accounts',json={'name':'six-product-member','password':'test-password-123',
            'role':'support','roles':['support'],'product_lines':['PA'],'product_ids':[project['product_id']]})
        with TestClient(app) as member:
            login(member,'six-product-member')
            assert member.get(root).status_code in (403,404)
            assert member.get('/api/products/'+project['product_id']).json()['versions'][-1]['final_files'][0]['id']==file_id
            assert member.get('/api/files/'+file_id).status_code==200

def test_contractor_only_sees_assigned_structure_task_and_its_files():
    with TestClient(app) as admin:
        login(admin)
        pid=admin.post('/api/projects',json={'product_line':'PA','name':'结构协作权限验证','direction':'外壳、扬声器'}).json()['id']
        root='/api/projects/'+pid
        contractor=admin.post('/api/admin/accounts',json={'name':'six-structure-contractor','password':'test-password-123',
            'role':'contractor','roles':['contractor'],'product_lines':['PA'],'project_ids':[pid]}).json()['id']
        need=db.add(pid,'need',{'title':'外壳安装','status':'confirmed'},'admin')
        with db.connect() as c:
            for decision in ('scope_approval','prd_approval'):
                c.execute('INSERT INTO stage_events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (db.uid(),pid,'scope' if decision=='scope_approval' else 'solution_prd','main','completed',
                    'admin',None,None,None,'','人工批准','[]',decision,'admin',db.now()))
        task=create_item(admin,pid,'engineering_task',track='structure',need_ids=[need['id']],target_version='ST2',
            assignee_id=contractor,status='open')
        assert task.status_code==200,task.text
        other=admin.post(root+'/files',files={'file':('internal.step',b'internal')},
            data={'metadata':json.dumps({'purpose':'design','note':'内部结构资料'})})
        assert other.status_code==200,other.text
        other_file=other.json()['id'];other_record=other.json()['record']['id']
        with TestClient(app) as worker:
            login(worker,'six-structure-contractor')
            view=worker.get(root).json()
            assert set(view['project'])=={'id','name','product_line','project_type'}
            assert view['matches']==view['jobs']==view['members']==[]
            assert {r['id'] for r in view['records']}=={task.json()['id']}
            assert worker.get('/api/files/'+other_file).status_code==404
            assert worker.get(root+'/files/'+other_record+'/versions').status_code==404
            assert worker.get(root+'/timeline').status_code==403
            assert worker.get(root+'/participants').status_code==403
            denied=worker.post(root+'/files',files={'file':('wrong.step',b'wrong')},
                data={'metadata':json.dumps({'purpose':'design','task_id':other_record,'note':'越权上传'})})
            assert denied.status_code==403
            delivery=worker.post(root+'/files',files={'file':('housing.step',b'CAD produced by designer')},
                data={'metadata':json.dumps({'purpose':'design','task_id':task.json()['id'],'note':'结构交付文件'})})
            assert delivery.status_code==200,delivery.text
            assert worker.get('/api/files/'+delivery.json()['id']).status_code==200
            assert worker.get(root+'/files/'+delivery.json()['record']['id']+'/versions').status_code==200
            original=task.json()['data'];original.pop('decision',None);original.pop('source_line',None)
            changed=worker.post(root+'/work-items',json=original|{'previous_id':task.json()['id'],'detail':'结构文件已上传','status':'pending_review'})
            assert changed.status_code==200,changed.text
            assert worker.get('/api/files/'+delivery.json()['id']).status_code==200
            illegal=worker.post(root+'/work-items',json=original|{'previous_id':changed.json()['id'],'title':'篡改任务范围','status':'in_progress'})
            assert illegal.status_code==403
            visible=worker.get(root).json()['records']
            assert delivery.json()['record']['id'] in {r['id'] for r in visible}
