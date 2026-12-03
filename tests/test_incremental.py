import os, sqlite3, tempfile, json
from pathlib import Path
os.environ.setdefault('DATA_DIR',tempfile.mkdtemp(prefix='foundry-incremental-'))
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
    if lines and len(lines)>1:
        response=client.post('/api/auth/line',json={'product_line':'PA'})
        assert response.status_code==200,response.text

def create_project(client,line,name):
    response=client.post('/api/projects',json={'product_line':line,'name':name,'direction':'SIP 广播、扬声器'})
    assert response.status_code==200,response.text
    return response.json()

def test_legacy_schema_migrates_without_guessing_line(tmp_path,monkeypatch):
    previous_root,previous_files=db.ROOT,db.FILES
    root=tmp_path/'legacy';root.mkdir();(root/'files').mkdir()
    conn=sqlite3.connect(root/'platform.db')
    conn.execute('CREATE TABLE projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,direction TEXT NOT NULL,constraints TEXT NOT NULL,created_at TEXT NOT NULL)')
    conn.execute('INSERT INTO projects VALUES(?,?,?,?,?)',('old-project','历史广播项目','旧产品资料','','2024-01-01'))
    conn.commit();conn.close()
    try:
        monkeypatch.setattr(db,'ROOT',root);monkeypatch.setattr(db,'FILES',root/'files')
        db.init()
        with db.connect() as c:
            row=c.execute('SELECT * FROM projects WHERE id=?',('old-project',)).fetchone()
            assert row['name']=='历史广播项目' and row['product_line'] is None and row['product_id'] is None
            assert c.execute('SELECT 1 FROM migrations WHERE version=7').fetchone()
        db.init()  # repeat startup must not overwrite old data
    finally:
        monkeypatch.setattr(db,'ROOT',previous_root);monkeypatch.setattr(db,'FILES',previous_files)

def test_line_scope_products_and_legacy_classification():
    with TestClient(app) as admin:
        login(admin)
        admin_id=admin.get('/api/me').json()['id']
        old_id=db.uid()
        with db.connect() as c:
            c.execute('INSERT INTO projects(id,name,direction,constraints,created_at) VALUES(?,?,?,?,?)',(old_id,'未归类旧项目','历史资料','',db.now()))
            c.execute('INSERT INTO members VALUES(?,?,?)',(old_id,admin_id,'owner'))
            db.add(old_id,'knowledge',{'title':'旧资料','content':'原文保留'},'admin',c)
        assert old_id not in [p['id'] for p in admin.get('/api/projects').json()]
        assert admin.get('/api/projects/'+old_id).status_code==404
        assert old_id in [p['id'] for p in admin.get('/api/admin/accounts').json()['unclassified_projects']]
        assert admin.post('/api/admin/projects/'+old_id+'/classify',json={'product_line':'PA'}).status_code==200
        assert admin.get('/api/projects/'+old_id).json()['records'][0]['data']['content']=='原文保留'
        updated=admin.post('/api/admin/accounts/'+admin_id,json={'role':'product','roles':['product','engineering'],
            'product_lines':['PA','PBX'],'project_ids':[],'product_ids':[],'active':True})
        assert updated.status_code==200,updated.text
        assert admin.get('/api/me').status_code==401
        login(admin);admin.headers.update({'X-Product-Line':'PA'})
        pa=create_project(admin,'PA','PA 广播终端')
        pa_product=pa['product_id']
        admin.headers.pop('X-Product-Line')
        assert admin.post('/api/auth/line',json={'product_line':'PBX'}).status_code==200
        admin.headers.update({'X-Product-Line':'PBX'})
        pbx=create_project(admin,'PBX','PBX 电话终端')
        pbx_file=admin.post('/api/projects/'+pbx['id']+'/files',files={'file':('pbx.txt',b'PBX private file')}).json()
        job=admin.post('/api/projects/'+pbx['id']+'/search',json={'mode':'demo'}).json()['job_id']
        assert [p['id'] for p in admin.get('/api/projects').json()]==[pbx['id']]
        assert [p['id'] for p in admin.get('/api/products').json()]==[pbx['product_id']]
        admin.headers.pop('X-Product-Line')
        assert admin.post('/api/auth/line',json={'product_line':'PA'}).status_code==200
        admin.headers.update({'X-Product-Line':'PA'})
        assert [p['id'] for p in admin.get('/api/projects').json() if p['id']!=old_id]==[pa['id']]
        assert admin.get('/api/projects/'+pbx['id']).status_code==404
        assert admin.get(pbx_file['url']).status_code==404
        assert admin.get('/api/jobs/'+job).status_code==404
        assert admin.get('/api/products/'+pbx['product_id']).status_code==404
        assert admin.get('/api/products/'+pa_product).status_code==200
        only_pa=admin.post('/api/admin/accounts',json={'name':'pa-only','password':'pa-password','role':'product','roles':['product'],
            'product_lines':['PA'],'project_ids':[pa['id']],'product_ids':[pa_product]})
        assert only_pa.status_code==200,only_pa.text
        no_line=admin.post('/api/admin/accounts',json={'name':'no-line','password':'no-line-password','role':'sales','roles':['sales'],'product_lines':[]})
        assert no_line.status_code==200,no_line.text
        with TestClient(app) as pa_user:
            login(pa_user,'pa-only','pa-password')
            assert pa_user.get('/api/projects/'+pa['id']).status_code==200
            assert pa_user.get('/api/projects/'+pbx['id']).status_code==404
            assert pa_user.get(pbx_file['url']).status_code==404
            assert pa_user.get('/api/jobs/'+job).status_code==404
            assert pa_user.get('/api/company-products').status_code==200
            assert all(row['project_id']!=pbx['id'] for row in pa_user.get('/api/assets').json())
            assert pa_user.get('/api/projects',headers={'X-Product-Line':'PBX'}).status_code==403
        with TestClient(app) as blocked:
            login(blocked,'no-line','no-line-password')
            assert blocked.get('/api/me').json()['product_lines']==[]
            assert blocked.get('/api/projects').status_code==403
        admin.headers.pop('X-Product-Line')
        assert admin.get('/api/projects').status_code==200  # direct navigation stays on server-selected line

def test_existing_product_archive_iteration_and_formal_release():
    with TestClient(app) as c:
        login(c)
        product=c.post('/api/products',json={'product_line':'PA','name':'旧款广播终端','model':'A100','status':'on_sale','owner':'产品团队'}).json()['product']
        pid=product['id']
        history=c.post('/api/products/'+pid+'/versions/historical',json={'hardware_version':'HW1','firmware_version':'FW1','released_at':'2024-03-10'}).json()
        assert history['kind']=='historical_unverified'
        firmware=c.post('/api/products/'+pid+'/files',files={'file':('firmware.bin',b'firmware data')},data={'category':'固件','version_id':history['id']})
        assert firmware.status_code==200,firmware.text
        assert c.get(firmware.json()['url']).content==b'firmware data'
        review=c.post('/api/products/'+pid+'/files/'+firmware.json()['id']+'/reviews',json={
            'discipline':'研发','conclusion':'通过','comment':'固件文件已核对'})
        assert review.status_code==200,review.text
        assert c.get('/api/products/'+pid).json()['file_reviews'][0]['file_id']==firmware.json()['id']
        feedback=c.post('/api/products/'+pid+'/feedback',json={'version_id':history['id'],'source':'售后工单','quote':'走廊音量不够清晰','issue':'核对扬声器'}).json()
        assert feedback['status']=='submitted'
        detail=c.get('/api/products/'+pid).json()
        assert not detail['projects'] and detail['versions'][0]['snapshot']=={'status':'历史资料登记，未推断 PRD 或评审'}
        project=c.post('/api/projects',json={'product_line':'PA','product_id':pid,'project_type':'iteration',
            'source_version_id':history['id'],'name':'A100 清晰度迭代','direction':'网络广播、扬声器'}).json()
        root='/api/projects/'+project['id']
        assert project['product_id']==pid and project['project_type']=='iteration'
        assert c.post(root+'/release',json={'hardware_version':'HW2','firmware_version':'FW2','released_at':'2026-11-30','change_note':'清晰度改进'}).status_code==422
        for track,status in [('software','completed'),('hardware','in_progress'),('structure','blocked')]:
            event=c.post(root+'/stages',json={'stage':'development','track':track,'status':status,'owner':'研发',
                'plan_start':'2026-11-01','plan_end':'2026-11-20','blocker':'结构待核实' if track=='structure' else '',
                'reason':'并行进度记录'});
            assert event.status_code==200,event.text
        timeline=c.get(root+'/timeline').json()
        tracks={s['track']:s['status'] for s in timeline['stages'] if s['stage']=='development'}
        assert tracks=={'software':'completed','hardware':'in_progress','structure':'blocked'}
        assert len(next(s for s in timeline['stages'] if s['stage']=='development' and s['track']=='software')['history'])==1
        comp=c.post(root+'/competitors',json={'brand':'演示','model':'X1','provenance':'demo'}).json()
        base=c.post(root+'/baselines',json={'competitor_id':comp['id'],'reason':'迭代参考竞品'}).json()
        tone=db.add(project['id'],'product_tone',{'baseline_id':base['id'],'status':'confirmed'},'admin')
        need=db.add(project['id'],'need',{'title':'清晰广播','description':'学校走廊播报','feedback_ids':[],
            'allocation':{'software':'音频处理','hardware':'扬声器选型','interface':'控制接口','acceptance':'试听验收'},
            'status':'confirmed','baseline_id':base['id'],'tone_id':tone['id']},'admin')
        plan=db.add(project['id'],'proposal',{'baseline_id':base['id'],'tone_id':tone['id'],'features':[{'name':'广播','need_ids':[need['id']]}]},'admin')
        db.add(project['id'],'selection',{'proposal_id':plan['id']},'admin')
        prd=db.add(project['id'],'prd',{'content':'已评审 PRD','proposal_id':plan['id'],'need_ids':[need['id']]},'admin')
        design=c.post(root+'/files',files={'file':('drawing.step',b'professional design')},data={'metadata':json.dumps({'purpose':'design','proposal_id':plan['id'],'prd_id':prd['id'],'need_ids':[need['id']],'hardware_feature_indexes':[0]})})
        assert design.status_code==200,design.text
        design_id=design.json()['record']['id']
        assert c.post(root+'/reviews',json={'target_id':design_id,'discipline':'研发','conclusion':'通过','comment':'设计文件评审通过'}).status_code==200
        validation=c.post(root+'/validations',json={'target_id':design_id,'result':'样机测试通过','status':'通过'}).json()
        decision_data=[('scope','scope_approval',[need['id']]),('solution_prd','technical_feasibility',[plan['id']]),
                       ('solution_prd','prd_approval',[prd['id']]),('testing','verification',[validation['id']]),
                       ('release_readiness','release_approval',[prd['id']])]
        for stage,decision,outputs in decision_data:
            response=c.post(root+'/stages',json={'stage':stage,'status':'completed','owner':'负责人','reason':'人工确认',
                'decision':decision,'output_ids':outputs})
            assert response.status_code==200,response.text
        release=c.post(root+'/release',json={'hardware_version':'HW2','firmware_version':'FW2','released_at':'2026-11-30',
            'previous_id':history['id'],'change_note':'改善走廊清晰度'})
        assert release.status_code==200,release.text
        snapshot=release.json()['snapshot']
        assert snapshot['prd_id']==prd['id'] and design_id in snapshot['design_record_ids']
        versions=c.get('/api/products/'+pid).json()['versions']
        assert [v['kind'] for v in versions]==['historical_unverified','formal']
        assert versions[1]['previous_id']==history['id'] and versions[0]['snapshot']['status']=='历史资料登记，未推断 PRD 或评审'
        assert c.delete(root).status_code==409

def test_single_line_accounts_and_role_decisions():
    with TestClient(app) as admin:
        login(admin)
        project=create_project(admin,'PA','权限协作验证')
        pid=project['id'];product_id=project['product_id']
        for name,role in [('pa-sales','sales'),('pa-market','marketing'),('pa-engineer','engineering'),('pa-support','support'),('pa-product','product')]:
            response=admin.post('/api/admin/accounts',json={'name':name,'password':'role-password',
                'role':role,'roles':[role],'product_lines':['PA'],'project_ids':[pid],'product_ids':[product_id]})
            assert response.status_code==200,response.text
        pbx=admin.post('/api/admin/accounts',json={'name':'pbx-only','password':'role-password','role':'product',
            'roles':['product'],'product_lines':['PBX']})
        assert pbx.status_code==200,pbx.text
        with TestClient(app) as pbx_user:
            login(pbx_user,'pbx-only','role-password')
            assert pbx_user.get('/api/me').json()['line_scope']=='PBX'
            assert pbx_user.get('/api/projects/'+pid).status_code==404
            assert pbx_user.get('/api/products/'+product_id).status_code==404
        with TestClient(app) as sales:
            login(sales,'pa-sales','role-password')
            assert sales.get('/api/me').json()['line_scope']=='PA'
            assert sales.post('/api/projects/'+pid+'/feedback',json={'quote':'安装时声音偏小','source':'客户沟通'}).status_code==200
            assert sales.post('/api/projects/'+pid+'/stages',json={'stage':'scope','status':'completed','owner':'销售',
                'reason':'尝试越权批准','decision':'scope_approval','output_ids':[pid]}).status_code==403
        with TestClient(app) as market:
            login(market,'pa-market','role-password')
            assert market.post('/api/projects/'+pid+'/competitors',json={'brand':'竞品','model':'A1'}).status_code==200
        with TestClient(app) as engineer:
            login(engineer,'pa-engineer','role-password')
            result=engineer.post('/api/projects/'+pid+'/stages',json={'stage':'development','track':'hardware',
                'status':'in_progress','owner':'研发','reason':'测试硬件模块'})
            assert result.status_code==200,result.text
            assert engineer.post('/api/projects/'+pid+'/stages',json={'stage':'solution_prd','status':'completed',
                'owner':'研发','reason':'错误阶段','decision':'verification','output_ids':[pid]}).status_code==422
        with TestClient(app) as support:
            login(support,'pa-support','role-password')
            assert support.post('/api/projects/'+pid+'/feedback',json={'quote':'售后反馈音量问题','source':'工单'}).status_code==200
        with TestClient(app) as product_user:
            login(product_user,'pa-product','role-password')
            assert product_user.post('/api/projects/'+pid+'/stages',json={'stage':'development','track':'hardware',
                'status':'in_progress','owner':'产品','reason':'尝试确认研发进度'}).status_code==403

def test_product_translation_requires_archive_access_and_uses_cache(monkeypatch):
    from backend import adapters
    calls=[]
    monkeypatch.setattr(adapters,'config',lambda:{'model':'ready','model_data_allowed':True})
    def fake_model(task,context,schema):
        calls.append(context['texts'])
        return {'translations':['Archived speaker']}
    monkeypatch.setattr(adapters,'model_json',fake_model)
    with TestClient(app) as admin:
        login(admin)
        product=admin.post('/api/products',json={'product_line':'PA','name':'归档扬声器','owner':'产品组'}).json()['product']
        url='/api/products/'+product['id']+'/translate'
        for _ in range(2):
            response=admin.post(url,json={'texts':['归档扬声器']})
            assert response.status_code==200,response.text
            assert response.json()['translations']['归档扬声器']=='Archived speaker'
        assert calls==[['归档扬声器']]
        created=admin.post('/api/admin/accounts',json={'name':'pbx-translator','password':'role-password','role':'product',
            'roles':['product'],'product_lines':['PBX']})
        assert created.status_code==200,created.text
        with TestClient(app) as other:
            login(other,'pbx-translator','role-password')
            assert other.post(url,json={'texts':['归档扬声器']}).status_code==404
