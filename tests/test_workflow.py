import os, tempfile, time, json, threading
os.environ['DATA_DIR']=tempfile.mkdtemp(prefix='foundry-tests-')
os.environ['BOOTSTRAP_PASSWORD']='test-password-123'
os.environ['BOOTSTRAP_PRODUCT_LINES']='PA'
os.environ['BOOTSTRAP_BUSINESS_ROLES']='product,engineering'
os.environ['COOKIE_SECURE']='false'  # TestClient uses HTTP; production HTTPS cookie policy is unchanged.
from fastapi.testclient import TestClient
from backend.main import app
from backend import db
import pytest

def upload_prd(c,root):
    from io import BytesIO
    from docx import Document
    document=Document()
    document.add_paragraph('人工上传 PRD。客户反馈与设计参考。广播结束后自动恢复音乐。')
    buffer=BytesIO();document.save(buffer)
    response=c.post(root+'/prd/import',files={'file':('PRD.docx',buffer.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
    assert response.status_code==200,response.text
    return response.json()

@pytest.fixture(autouse=True)
def reset_bootstrap_grants():
    # Other tests may grant the bootstrap admin two product lines. Keep the
    # preexisting workflow fixtures on their original single-line scope.
    db.init()
    with db.connect() as c:
        admin=c.execute("SELECT id FROM users WHERE name='admin'").fetchone()
        if admin:
            c.execute('DELETE FROM line_grants WHERE user_id=?',(admin['id'],))
            c.execute('INSERT INTO line_grants VALUES(?,?)',(admin['id'],'PA'))
            c.execute('DELETE FROM account_roles WHERE user_id=?',(admin['id'],))
            c.execute('INSERT INTO account_roles VALUES(?,?)',(admin['id'],'product'))
            c.execute('INSERT INTO account_roles VALUES(?,?)',(admin['id'],'engineering'))

def create_test_member(admin,name,password,project_id,role='viewer'):
    result=admin.post('/api/admin/accounts',json={'name':name,'password':password,'role':'sales','roles':['sales'],
        'product_lines':['PA'],'project_ids':[project_id]})
    assert result.status_code==200,result.text
    if role!='sales':
        change=admin.post('/api/projects/'+project_id+'/members',json={'name':name,'role':role})
        assert change.status_code==200,change.text
    return result.json()['id']

def test_delete_entire_project_removes_data_files_and_references():
    from backend.main import submit
    import pytest
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'待删除项目','direction':'网络音频、扬声器'}).json()['id']
        other=c.post('/api/projects',json={'product_line':'PA','name':'保留项目','direction':'学校广播设备'}).json()['id']
        root='/api/projects/'+pid
        source=c.post(root+'/knowledge',json={'title':'内部资料','content':'扬声器模块规格','source_system':'test','external_id':'speaker','source_version':'1'}).json()
        reference=c.post('/api/projects/'+other+'/references',json={'source_project_id':pid,'source_record_id':source['id'],'conditions':'仅作核对'}).json()
        attached=c.post(root+'/files',files={'file':('delete-me.txt',b'private project attachment')}).json()
        retained=c.post('/api/projects/'+other+'/files',files={'file':('keep-me.txt',b'other project attachment')}).json()
        with db.connect() as conn:
            path=db.ROOT/conn.execute('SELECT path FROM files WHERE id=?',(attached['id'],)).fetchone()['path']
            conn.execute('INSERT INTO translation_cache VALUES(?,?,?)',(pid,'sample-hash','private translation'))
        assert path.is_file()
        create_test_member(c,'delete-viewer','viewer-password',pid)
        with TestClient(app) as viewer:
            viewer.post('/api/auth/login',json={'name':'delete-viewer','password':'viewer-password'})
            assert viewer.delete(root).status_code==403
        started=threading.Event();release=threading.Event();attempted=threading.Event()
        def delayed_write():
            started.set();release.wait(5)
            try:db.add(pid,'knowledge',{'title':'迟到的任务'},'system')
            finally:attempted.set()
        scheduled=submit(pid,'删除时运行的任务',{},delayed_write)
        assert started.wait(2)
        deleted=c.delete(root)
        release.set();assert attempted.wait(2)
        assert deleted.status_code==200 and deleted.json()['status']=='deleted'
        assert not path.exists()
        assert c.get('/api/projects').json()[0]['id']==other
        assert c.get(root).status_code==404
        assert c.get(attached['url']).status_code==404
        assert c.get('/api/jobs/'+scheduled['job_id']).status_code==404
        assert c.get(retained['url']).status_code==200
        assert reference['id'] not in [r['id'] for r in c.get('/api/projects/'+other).json()['records']]
        with db.connect() as conn:
            for table in ('projects','members','records','matches','events','jobs','files','record_archives','translation_cache'):
                assert conn.execute(f'SELECT COUNT(*) FROM {table} WHERE '+('id=?' if table=='projects' else 'project_id=?'),(pid,)).fetchone()[0]==0
        with pytest.raises(ValueError,match='项目已删除'):db.add(pid,'knowledge',{'title':'不能复活'},'system')

def test_project_delete_refuses_file_outside_managed_storage():
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'外部文件保护','direction':'网络音频、扬声器'}).json()['id']
        uploaded=c.post('/api/projects/'+pid+'/files',files={'file':('owned.txt',b'owned')}).json()
        external=db.ROOT/'outside-managed-storage.txt';external.write_text('unrelated file')
        with db.connect() as conn:
            original=conn.execute('SELECT path FROM files WHERE id=?',(uploaded['id'],)).fetchone()['path']
            conn.execute('UPDATE files SET path=? WHERE id=?',(str(external),uploaded['id']))
        response=c.delete('/api/projects/'+pid)
        assert response.status_code==422
        assert c.get('/api/projects/'+pid).status_code==200
        assert external.read_text()=='unrelated file'
        with db.connect() as conn:conn.execute('UPDATE files SET path=? WHERE id=?',(original,uploaded['id']))
        assert c.delete('/api/projects/'+pid).status_code==200
        external.unlink()

def tone_body(baseline_id):
    return dict(baseline_id=baseline_id,target_users='学校用户',core_value='可靠广播',positioning='标准价位',design_principles='清晰易用',differentiation='快速部署',constraints='兼容现有设备',out_of_scope='不做监控',rationale='客户反馈与公司能力',confirmed=True,generation_mode='demo')

def test_complete_workflow():
    with TestClient(app) as c:
        def post(url,data=None,code=200):
            r=c.post(url,json={} if data is None else data)
            assert r.status_code==code,r.text
            return r.json()
        def job(x):
            for _ in range(240):
                r=c.get('/api/jobs/'+x['job_id']).json()
                if r['status']=='completed':return r['result']
                assert r['status']!='failed',r
                time.sleep(.1)
            assert False,'job timeout'
        post('/api/auth/login',{'name':'admin','password':'test-password-123'})
        pid=post('/api/projects',{'product_line':'PA','name':'测试学校终端','direction':'学校走廊带屏 SIP 终端'})['id']
        root='/api/projects/'+pid
        profile=post(root+'/profiles',{'industry':'教育'})
        comp=job(post(root+'/search',{'mode':'demo'}))[0]
        base=post(root+'/baselines',{'competitor_id':comp['id'],'reason':'演示业务链，事实待核实'})
        post(root+'/needs/generate',{'mode':'demo'},422)
        tone=post(root+'/product-tones',tone_body(base['id']))
        initial_needs=job(tone['next_job'])
        assert initial_needs and all(n['data']['feedback_ids']==[] for n in initial_needs)
        assert all(n['data']['allocation']['software'] and n['data']['allocation']['hardware'] for n in initial_needs)
        assert post(root+'/needs/ensure')['status']=='ready'
        post(root+'/mock-sales')
        post(root+'/mock-sales')
        assert len(c.get(root).json()['matches'])==1
        feedback=post(root+'/feedback',{'quote':'紧急广播时，希望警示灯更醒目','source':'测试访谈（非真实）','provenance':'demo'})
        need=job(feedback['next_job'])[0]
        post(root+'/proposals/generate',{'mode':'demo'},422)
        for initial in initial_needs:
            fields={k:initial['data'][k] for k in ('title','description','feedback_ids','allocation')}
            post(root+'/needs/'+initial['id'],fields|{'status':'confirmed','priority':'high','target_version':'V1','acceptance_method':'现场测试'})
        data={k:need['data'][k] for k in ('title','description','feedback_ids','allocation','status')}
        data.update(status='confirmed',priority='high',target_version='V1',acceptance_method='现场测试')
        confirmed=post(root+'/needs/'+need['id'],data)
        assert 'next_job' not in confirmed
        proposals=job(post(root+'/proposals/generate',{'mode':'demo'}))
        assert len(proposals)==1
        assert all(n['id'] in {nid for feature in proposals[0]['data']['features'] for nid in feature['need_ids']} for n in db.rows(pid,'need') if n['data'].get('status')=='confirmed' and n['id'] not in {r['data'].get('supersedes') for r in db.rows(pid,'need')})
        assert '完整产品功能方案' in proposals[0]['data']['document']
        repeat=post(root+'/proposals/generate',{'mode':'demo'})
        assert repeat['status']=='ready' and len(repeat['proposals'])==1
        selected=proposals[0]
        post(root+'/reviews',{'target_id':selected['id'],'discipline':'工程','conclusion':'通过','comment':'测试方案通过，工程文件另行评审'})
        selection=post(root+'/proposals/'+selected['id']+'/select')
        assert 'next_job' not in selection
        candidate=upload_prd(c,root)
        assert '"profile_id"' not in candidate['data']['content']
        assert '"competitor_id"' not in candidate['data']['content']
        assert '客户反馈与设计参考' in candidate['data']['content']
        prd=post(root+'/prd',{'candidate_id':candidate['id'],'content':candidate['data']['content']+'\n人工优先内容','note':'人工校订'})
        doc=c.get(root+'/prd/'+prd['id']+'/docx')
        assert doc.status_code==200 and doc.content[:2]==b'PK'
        imported=c.post(root+'/prd/import',files={'file':('PRD.docx',doc.content,'application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
        assert imported.status_code==200,imported.text
        assert '人工优先内容' in imported.json()['data']['content']
        diff=c.get(root+'/prd/'+candidate['id']+'/diff').json()
        assert '-人工优先内容' in diff['diff']
        post(root+'/prd',{'content':'冲突覆盖','note':'测试冲突'},409)
        assert db.latest(pid,'prd')['id']==prd['id']
        feature_index=next(i for i,f in enumerate(selected['data']['features']) if confirmed['id'] in f['need_ids'])
        meta=dict(purpose='design',note='专业工具设计首版',need_ids=[confirmed['id']],proposal_id=selected['id'],hardware_feature_indexes=[feature_index],prd_id=prd['id'])
        uploaded=c.post(root+'/files',files={'file':('terminal.step',b'ISO-10303-21; test original')},data={'metadata':json.dumps(meta)})
        assert uploaded.status_code==200,uploaded.text
        first=uploaded.json();rid=first['record']['id']
        assert first['record']['data']['preview_status']=='unsupported_download_original'
        post(root+'/reviews',{'target_id':rid,'discipline':'结构','conclusion':'通过','comment':'首版文件评审通过'})
        new=c.post(root+'/files',files={'file':('terminal.step',b'ISO-10303-21; revised')},data={'metadata':json.dumps(meta|{'previous_id':rid,'note':'设计人员调整尺寸'})})
        assert new.status_code==200,new.text
        versions=c.get(root+'/files/'+rid+'/versions').json()
        assert [v['data']['version'] for v in versions]==[1,2]
        assert versions[0]['reviews'] and not versions[1]['reviews']
        assert c.get(first['url']).content==b'ISO-10303-21; test original'
        assert c.post(root+'/files',files={'file':('terminal.step',b'conflict')},data={'metadata':json.dumps(meta|{'previous_id':rid})}).status_code==409
        changed_tone=post(root+'/product-tones',tone_body(base['id'])|{'core_value':'更清晰的广播体验'})
        assert changed_tone['data']['previous_id']==tone['id']
        post(root+'/proposals/'+selected['id']+'/select',code=422)
        post(root+'/prd/generate',{'mode':'demo'},410)
        assert db.record(prd['id'],pid)['data']['tone_id']==tone['id']
        post(root+'/baselines',{'competitor_id':comp['id'],'reason':'更新参考资料'})
        assert db.record(prd['id'],pid)['data']['baseline_id']==base['id']
        post(root+'/needs/generate',{'mode':'demo'},422)
        files=[first,new.json()]
        for f in files:assert c.get(f['url']).status_code==200
        with db.connect() as conn:
            row=conn.execute('SELECT path FROM files WHERE id=?',(files[0]['id'],)).fetchone()
            assert not row['path'].startswith('/')
            conn.execute('UPDATE files SET path=? WHERE id=?',('/previous-host/data/'+row['path'],files[0]['id']))
        assert c.get(files[0]['url']).status_code==200
        create_test_member(c,'viewer','viewer-password',pid)
        with TestClient(app) as other:
            other.post('/api/auth/login',json={'name':'viewer','password':'viewer-password'})
            assert other.post(root+'/profiles',json={}).status_code==403
            assert other.get(files[0]['url']).status_code==200
        with TestClient(app) as anonymous:
            assert anonymous.get(root).status_code==401
            assert anonymous.get(files[0]['url']).status_code==401

def test_missing_configuration(monkeypatch):
    from backend import adapters
    monkeypatch.delenv('TAVILY_API_KEY',raising=False)
    monkeypatch.delenv('MODEL_API_KEY',raising=False)
    import pytest
    with pytest.raises(ValueError,match='未配置'):adapters.search('SIP terminal','live')
    assert adapters.config()['model']=='unconfigured'

def test_existing_confirmed_tone_without_needs_is_recovered():
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'旧项目自动补拆解','direction':'学校音频广播设备'}).json()['id'];root='/api/projects/'+pid
        comp=c.post(root+'/competitors',json={'brand':'演示品牌','model':'DEMO-1000','provenance':'demo'}).json()
        base=c.post(root+'/baselines',json={'competitor_id':comp['id'],'reason':'旧版项目基准'}).json()
        tone=db.add(pid,'product_tone',tone_body(base['id'])|{'status':'confirmed'},'admin')
        scheduled=c.post(root+'/needs/ensure',json={}).json()
        for _ in range(100):
            task=c.get('/api/jobs/'+scheduled['job_id']).json()
            if task['status'] in ('completed','failed'):break
            time.sleep(.05)
        assert task['status']=='completed',task
        assert all(n['data']['tone_id']==tone['id'] for n in task['result'])
        assert c.post(root+'/needs/ensure',json={}).json()['status']=='ready'

def test_tone_deduplication_and_archived_need_versions():
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'版本移除测试','direction':'学校音频广播设备'}).json()['id'];root='/api/projects/'+pid
        comp=c.post(root+'/competitors',json={'brand':'演示品牌','model':'DEMO-1000','provenance':'demo'}).json()
        base=c.post(root+'/baselines',json={'competitor_id':comp['id'],'reason':'测试基准版本'}).json()
        base_again=c.post(root+'/baselines',json={'competitor_id':comp['id'],'reason':'测试基准版本'}).json()
        assert base_again['id']==base['id'] and base_again['unchanged'] is True
        first=c.post(root+'/product-tones',json=tone_body(base['id'])).json()
        same=c.post(root+'/product-tones',json=tone_body(base['id'])).json()
        assert same['id']==first['id'] and same['unchanged'] is True
        newer=c.post(root+'/product-tones',json=tone_body(base['id'])|{'core_value':'清晰可靠的广播'}).json()
        need_data={'title':'人工补充需求','description':'产品经理确认的紧急广播需求','allocation':{'software':'广播配置与状态显示','hardware':'警示灯与扬声器','interface':'广播控制接口','acceptance':'现场播放与告警验收'}}
        need=c.post(root+'/needs',json=need_data).json()
        assert need['data']['provenance']=='manual' and need['data']['tone_id']==newer['id']
        revised=c.post(root+'/needs/'+need['id'],json=need_data|{'status':'pending'}).json()
        assert revised['data']['supersedes']==need['id']
        assert c.delete(root+'/needs/'+revised['id']).status_code==200
        visible=c.get(root).json()['records']
        assert not any(r['id'] in (need['id'],revised['id']) for r in visible)
        assert db.record(need['id'],pid,'need')['id']==need['id']  # Historical references remain resolvable.
        assert c.delete(root+'/product-tones/'+newer['id']).status_code==200
        assert db.latest(pid,'product_tone')['id']==first['id']
        assert c.delete(root+'/product-tones/'+newer['id']).status_code==422
        assert c.delete(root+'/baselines/'+base['id']).status_code==200
        assert db.latest(pid,'baseline') is None

def test_removed_last_need_is_not_automatically_recreated():
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'需求删除保留测试','direction':'学校广播设备'}).json()['id'];root='/api/projects/'+pid
        comp=c.post(root+'/competitors',json={'brand':'测试品牌','model':'T-100','provenance':'demo'}).json()
        base=c.post(root+'/baselines',json={'competitor_id':comp['id'],'reason':'测试产品基准'}).json()
        db.add(pid,'product_tone',tone_body(base['id'])|{'status':'confirmed'},'admin')
        need_data={'title':'人工需求','description':'现场可靠广播','allocation':{'software':'配置广播','hardware':'安装扬声器','interface':'状态上报','acceptance':'现场声音验收'}}
        need=c.post(root+'/needs',json=need_data).json()
        assert c.delete(root+'/needs/'+need['id']).status_code==200
        assert c.post(root+'/needs/ensure',json={}).json()['status']=='empty'

def test_authorized_project_translation_uses_cache(monkeypatch):
    from backend import adapters
    calls=[]
    monkeypatch.setattr(adapters,'config',lambda:{'model':'ready','model_data_allowed':True})
    def fake_translate(task,context,schema):
        calls.append(context['texts'])
        return {'translations':['English result '+str(i) for i,_ in enumerate(context['texts'])]}
    monkeypatch.setattr(adapters,'model_json',fake_translate)
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'翻译权限测试','direction':'学校广播设备'}).json()['id']
        url='/api/projects/'+pid+'/translate'
        first=c.post(url,json={'texts':['学校广播需求','扬声器功能']})
        assert first.status_code==200 and first.json()['translations']['学校广播需求']=='English result 0'
        assert c.post(url,json={'texts':['学校广播需求','扬声器功能']}).json()==first.json()
        assert calls==[['学校广播需求','扬声器功能']]
        assert c.post('/api/projects/no-such-project/translate',json={'texts':['私有资料']}).status_code==404
        other=c.post('/api/projects',json={'product_line':'PA','name':'未授权翻译项目','direction':'企业广播设备'}).json()['id']
        create_test_member(c,'translation-viewer','translation-viewer-password',pid)
        with TestClient(app) as viewer:
            viewer.post('/api/auth/login',json={'name':'translation-viewer','password':'translation-viewer-password'})
            assert viewer.post('/api/projects/'+other+'/translate',json={'texts':['私有项目资料']}).status_code==404
    with TestClient(app) as anonymous:
        assert anonymous.post(url,json={'texts':['学校广播需求']}).status_code==401

def test_catalog_evidence_and_authorized_directory():
    from backend import catalog
    source='A100 广播终端包含 8W 扬声器。扬声器额定功率 8W，频率响应 300Hz-8kHz。'
    product={'name':'A100 广播终端','model':'A100','quote':'A100 广播终端包含 8W 扬声器',
             'components':[{'name':'扬声器','model':'','quote':'8W 扬声器','attributes':[
                 {'name':'额定功率','value':'8W','kind':'specification','quote':'扬声器额定功率 8W'},
                 {'name':'频率响应','value':'300Hz-8kHz','kind':'performance','quote':'频率响应 300Hz-8kHz'}]}]}
    assert catalog.validated_products(source,{'products':[product]})[0]['components'][0]['attributes'][0]['value']=='8W'
    import pytest
    with pytest.raises(ValueError,match='引句'):
        catalog.validated_products(source,{'products':[product|{'quote':'不存在的型号规格'}]})
    merged=catalog.merge_products([[product],[product]])
    assert len(merged)==1 and len(merged[0]['components'])==1
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'已有产品目录','direction':'广播设备复用'}).json()['id']
        record=db.add(pid,'product_catalog',{'source_id':'source-1','products':[product],'source_title':'A100.pdf'},'admin')
        items=c.get('/api/company-products?q=A100').json()
        assert any(r['id']==record['id'] for r in items)
        proposal={'features':[{'name':'广播'}],'component_recommendations':[{'feature_index':0,'catalog_id':record['id'],'product_index':0,'component_index':0,'reason':'与广播需求匹配','fit':'candidate','gaps':''}]}
        snapshot=catalog.validated_recommendations(proposal,[record])[0]
        assert snapshot['component_name']=='扬声器' and snapshot['attributes'][0]['value']=='8W'
        context=catalog.recommendation_context([record],'广播扬声器功率')
        assert context[0]['components'][0]['attributes'][0]['value']=='8W'
        with pytest.raises(ValueError,match='无权限'):
            catalog.validated_recommendations(proposal,[])
        private_pid=c.post('/api/projects',json={'product_line':'PA','name':'其他产品目录','direction':'其他广播设备'}).json()['id']
        private=db.add(private_pid,'product_catalog',{'source_id':'private-source','products':[product]},'admin')
        create_test_member(c,'catalog-viewer','catalog-viewer-password',pid)
        with TestClient(app) as viewer:
            viewer.post('/api/auth/login',json={'name':'catalog-viewer','password':'catalog-viewer-password'})
            visible={r['id'] for r in viewer.get('/api/company-products').json()}
            assert record['id'] in visible and private['id'] not in visible

def test_uploaded_product_file_auto_extracts_and_recommends(monkeypatch):
    from backend import adapters
    source='A100 广播终端包含扬声器。扬声器额定功率 8W，频率响应 300Hz-8kHz。'
    product={'name':'A100 广播终端','model':'A100','quote':'A100 广播终端包含扬声器',
             'components':[{'name':'扬声器','model':'','quote':'广播终端包含扬声器','attributes':[
                 {'name':'额定功率','value':'8W','kind':'specification','quote':'扬声器额定功率 8W'},
                 {'name':'频率响应','value':'300Hz-8kHz','kind':'performance','quote':'频率响应 300Hz-8kHz'}]}]}
    monkeypatch.setattr(adapters,'config',lambda:{'model':'ready','model_data_allowed':True})
    monkeypatch.setattr(adapters,'model_json',lambda task,context,schema:{'products':[product]})
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'部件推荐集成测试','direction':'学校广播设备'}).json()['id'];root='/api/projects/'+pid
        uploaded=c.post(root+'/files',files={'file':('A100.txt',source.encode())},data={'metadata':json.dumps({'purpose':'knowledge','note':'公司已有产品手册'})})
        assert uploaded.status_code==200,uploaded.text
        task=uploaded.json()['next_job']
        for _ in range(100):
            state=c.get('/api/jobs/'+task['job_id']).json()
            if state['status'] in ('completed','failed'):break
            time.sleep(.05)
        assert state['status']=='completed',state
        catalog_row=state['result']
        assert catalog_row['data']['products'][0]['components'][0]['attributes'][0]['value']=='8W'
        assert any(r['id']==catalog_row['id'] for r in c.get('/api/company-products').json())
        approval=c.post('/api/knowledge/'+catalog_row['id']+'/controls',json={'status':'verified','ai_allowed':True,
            'allowed_roles':['product'],'owner':'产品负责人','reason':'原文与规格已核对'})
        assert approval.status_code==200,approval.text
        directory=c.get('/api/company-directory').json()
        model=next(item for item in directory if item['model']=='A100')
        detail=c.get('/api/company-directory/'+model['id']).json()
        document=next(item for item in detail['documents'] if item['source_id']==catalog_row['id'])
        for fact in document['facts']:
            reviewed=c.post(f"/api/company-directory/{model['id']}/facts/{fact['id']}/review",json={'status':'verified'})
            assert reviewed.status_code==200,reviewed.text
        control=c.post('/api/knowledge/'+document['id']+'/controls',json={'status':'verified','ai_allowed':True,
            'allowed_roles':['product'],'owner':'产品负责人','reason':'逐项核对原文与规格'})
        assert control.status_code==200,control.text
        comp=c.post(root+'/competitors',json={'brand':'测试品牌','model':'B100','provenance':'demo'}).json()
        base=c.post(root+'/baselines',json={'competitor_id':comp['id'],'reason':'用于测试的参考产品'}).json()
        tone=db.add(pid,'product_tone',tone_body(base['id'])|{'status':'confirmed'},'admin')
        need=db.add(pid,'need',{'title':'广播需求','description':'现场广播清晰','feedback_ids':[],
            'allocation':{'software':'广播控制','hardware':'扬声器','interface':'状态接口','acceptance':'现场验收'},
            'status':'confirmed','baseline_id':base['id'],'tone_id':tone['id']},'admin')
        feature={'name':'广播功能','need_ids':[need['id']],'relationship':'新增','premier_behavior':'待核实','our_behavior':'复用扬声器','rationale':'公司现有部件','risks':'需核对功率'}
        rec={'feature_index':0,'catalog_id':document['id'],'product_index':0,'component_index':0,'reason':'广播需要扬声器','fit':'candidate','gaps':'需核对声压'}
        monkeypatch.setattr(adapters,'proposals',lambda *args,**kwargs:[{'name':'完整方案','document':'# 完整方案\n'+('覆盖广播需求及软硬件协同。'*12),'features':[feature],'component_recommendations':[rec]}])
        scheduled=c.post(root+'/proposals/generate',json={'mode':'live'}).json()
        for _ in range(100):
            state=c.get('/api/jobs/'+scheduled['job_id']).json()
            if state['status'] in ('completed','failed'):break
            time.sleep(.05)
        assert state['status']=='completed',state
        recommendation=state['result'][0]['data']['component_recommendations'][0]
        assert recommendation['component_name']=='扬声器' and recommendation['attributes'][0]['value']=='8W'
        assert recommendation['source_project_id']==pid

def test_bootstrap_password_follows_env_on_restart(monkeypatch):
    original=os.environ['BOOTSTRAP_PASSWORD']
    with monkeypatch.context() as patch:
        patch.setenv('BOOTSTRAP_PASSWORD','rotated-test-password-456')
        with TestClient(app) as c:
            assert c.post('/api/auth/login',json={'name':'admin','password':'rotated-test-password-456'}).status_code==200
            assert c.post('/api/auth/login',json={'name':'admin','password':original}).status_code==401
    with TestClient(app) as c:
        assert c.post('/api/auth/login',json={'name':'admin','password':original}).status_code==200

def test_keyword_project_and_uploaded_customer_feedback(monkeypatch):
    from backend import adapters
    monkeypatch.setattr(adapters,'config',lambda:{'model':'ready','model_data_allowed':True})
    monkeypatch.setattr(adapters,'model_json',lambda task,context,schema:{'findings':[{'quote':'走廊广播声音不够清晰','scenario':'学校走廊','design_reference':'新产品可核对扬声器与声学结构'}]})
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        response=c.post('/api/projects',json={'product_line':'PA','name':'关键词项目','direction':'SIP广播、扬声器','technical_keywords':['SIP广播','网络音频'],'component_keywords':['扬声器','警示灯']})
        assert response.status_code==200,response.text
        project=response.json();pid=project['id'];root='/api/projects/'+pid
        assert project['direction']=='SIP广播、网络音频、扬声器、警示灯'
        assert project['component_keywords']==['扬声器','警示灯']
        uploaded=c.post(root+'/feedback/files',files={'file':('feedback.txt','客户说：走廊广播声音不够清晰。'.encode())},data={'product_name':'旧广播终端'})
        assert uploaded.status_code==200,uploaded.text
        result=uploaded.json();jid=result['next_job']['job_id']
        for _ in range(100):
            task=c.get('/api/jobs/'+jid).json()
            if task['status'] in ('completed','failed'):break
            time.sleep(.05)
        assert task['status']=='completed',task
        extracted=task['result']['feedbacks'][0]
        assert extracted['data']['product_name']=='旧广播终端'
        assert extracted['data']['provenance']=='model'
        assert extracted['data']['design_reference']=='新产品可核对扬声器与声学结构'
        bad=c.post(root+'/feedback',json={'quote':'这不是文件原话','source':'测试','source_record_id':result['source']['id']})
        assert bad.status_code==422

def test_proposal_generation_requires_one_complete_document(monkeypatch):
    from backend import adapters
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'方案去重','direction':'网络广播、扬声器'}).json()['id'];root='/api/projects/'+pid
        comp=c.post(root+'/competitors',json={'brand':'演示品牌','model':'DEMO-1000','provenance':'demo'}).json()
        base=c.post(root+'/baselines',json={'competitor_id':comp['id'],'reason':'方案去重测试'}).json()
        tone=db.add(pid,'product_tone',tone_body(base['id'])|{'status':'confirmed'},'admin')
        need=db.add(pid,'need',{'title':'清晰广播','description':'走廊播报清晰','feedback_ids':[],
            'allocation':{'software':'广播控制','hardware':'扬声器选型','interface':'控制接口','acceptance':'试听验收'},
            'status':'confirmed','tone_id':tone['id'],'baseline_id':base['id']},'admin')
        def feature(behavior):
            return {'name':'清晰广播','need_ids':[need['id']],'relationship':'新增','premier_behavior':'待核实',
                'our_behavior':behavior,'rationale':'确认需求','risks':'工程核对'}
        monkeypatch.setattr(adapters,'proposals',lambda *args:[
            {'name':'候选 A','document':'# 方案\n'+('覆盖广播需求。'*20),'features':[feature('采用单组扬声器清晰广播')]},
            {'name':'候选 B','document':'# 方案\n'+('覆盖广播需求。'*20),'features':[feature('采用双扬声器分区广播')]}])
        scheduled=c.post(root+'/proposals/generate',json={'mode':'demo'}).json()
        for _ in range(100):
            task=c.get('/api/jobs/'+scheduled['job_id']).json()
            if task['status'] in ('completed','failed'):break
            time.sleep(.05)
        assert task['status']=='failed',task
        assert not db.rows(pid,'proposal')
        monkeypatch.setattr(adapters,'proposals',lambda *args:[{'name':'完整方案','document':'# 完整方案\n'+('覆盖清晰广播需求及软硬件协同。'*12),'features':[feature('统一广播能力')]}])
        scheduled=c.post(root+'/proposals/generate',json={'mode':'demo'}).json()
        for _ in range(100):
            task=c.get('/api/jobs/'+scheduled['job_id']).json()
            if task['status'] in ('completed','failed'):break
            time.sleep(.05)
        assert task['status']=='completed',task
        assert len(task['result'])==1
        assert c.post(root+'/proposals/generate',json={'mode':'demo'}).json()['status']=='ready'

def test_new_feedback_reopens_needs_and_requires_new_plan_and_prd():
    with TestClient(app) as c:
        def post(path,data=None,code=200):
            response=c.post(path,json={} if data is None else data)
            assert response.status_code==code,response.text
            return response.json()
        def job(value):
            for _ in range(100):
                task=c.get('/api/jobs/'+value['job_id']).json()
                if task['status']=='completed':return task['result']
                assert task['status']!='failed',task
                time.sleep(.05)
            assert False,'job timeout'
        post('/api/auth/login',{'name':'admin','password':'test-password-123'})
        pid=post('/api/projects',{'product_line':'PA','name':'反馈更新流程','direction':'SIP广播、扬声器'})['id'];root='/api/projects/'+pid
        comp=post(root+'/competitors',{'brand':'演示品牌','model':'DEMO-1000','provenance':'demo'})
        base=post(root+'/baselines',{'competitor_id':comp['id'],'reason':'用于流程验证'})
        tone=post(root+'/product-tones',tone_body(base['id'])|{'generation_mode':'demo'})
        needs=job(tone['next_job'])
        def confirm(need):
            data={k:need['data'][k] for k in ('title','description','feedback_ids','allocation')}
            return post(root+'/needs/'+need['id'],data|{'status':'confirmed','priority':'high','target_version':'V1','acceptance_method':'现场验证'})
        current=[confirm(n) for n in needs]
        first=job(post(root+'/proposals/generate',{'mode':'demo'}))[0]
        post(root+'/reviews',{'target_id':first['id'],'discipline':'产品','conclusion':'通过','comment':'已评审全部需求'})
        selected=post(root+'/proposals/'+first['id']+'/select')
        assert 'next_job' not in selected
        candidate=upload_prd(c,root)
        saved=post(root+'/prd',{'candidate_id':candidate['id'],'content':candidate['data']['content'],'note':'初版确认'})
        feedback=post(root+'/feedback',{'quote':'客户希望广播结束后自动恢复音乐','source':'测试访谈','provenance':'demo'})
        post(root+'/proposals/'+first['id']+'/select',code=422)
        post(root+'/prd/generate',{'mode':'demo'},410)
        post(root+'/prd',{'base_id':saved['id'],'candidate_id':candidate['id'],'content':candidate['data']['content'],'note':'旧草稿'},422)
        pending=job(feedback['next_job'])
        assert any(feedback['id'] in n['data']['feedback_ids'] for n in pending)
        stage=c.get(root+'/timeline').json()['stages']
        assert next(s for s in stage if s['stage']=='solution_prd')['status']=='returned'
        for need in pending:confirm(need)
        new=job(post(root+'/proposals/generate',{'mode':'demo'}))[0]
        assert new['id']!=first['id'] and feedback['id'] in new['data']['feedback_ids']
        assert all(n['data']['title'] in new['data']['document'] for n in current)
        post(root+'/reviews',{'target_id':new['id'],'discipline':'产品','conclusion':'通过','comment':'新增反馈已纳入完整方案'})
        updated=post(root+'/proposals/'+new['id']+'/select')
        assert 'next_job' not in updated
        refreshed=upload_prd(c,root)
        assert '自动恢复音乐' in refreshed['data']['content']
        assert db.record(saved['id'],pid)['data']['proposal_id']==first['id']
        manual=post(root+'/needs',{'title':'断电恢复','description':'恢复供电后继续广播','feedback_ids':[],
            'allocation':{'software':'状态恢复','hardware':'供电监测','interface':'状态回报','acceptance':'断电重启测试'}})
        post(root+'/prd/generate',{'mode':'demo'},410)
        confirm(manual)
        post(root+'/proposals/'+new['id']+'/select',code=422)
        third=job(post(root+'/proposals/generate',{'mode':'demo'}))[0]
        assert '断电恢复' in third['data']['document']
        assert len(third['data']['need_ids'])==len(new['data']['need_ids'])+1

def test_company_directory_groups_legacy_sources_and_respects_project_access():
    product={'name':'A100 广播终端','model':'A100','quote':'A100 广播终端包含扬声器',
        'components':[{'name':'扬声器','model':'SP-8','quote':'广播终端包含扬声器','attributes':[
            {'name':'功率','value':'8W','kind':'specification','quote':'扬声器功率 8W'}]}]}
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        first=c.post('/api/projects',json={'product_line':'PA','name':'资料项目甲','direction':'网络广播'}).json()['id']
        second=c.post('/api/projects',json={'product_line':'PA','name':'资料项目乙','direction':'网络广播'}).json()['id']
        db.add(first,'product_catalog',{'source_id':'source-a','source_title':'A100-甲.pdf','source_version':'1','products':[product]},'admin')
        db.add(second,'product_catalog',{'source_id':'source-b','source_title':'A100-乙.pdf','source_version':'2','products':[product]},'admin')
        one=[m for m in c.get('/api/company-directory').json() if m['model']=='A100']
        assert len(one)==1 and one[0]['document_count']>=2
        detail=c.get('/api/company-directory/'+one[0]['id']).json()
        current=[d for d in detail['documents'] if d['scope_id'] in (first,second)]
        assert len(current)==2 and all(d['facts'][0]['status']=='pending' for d in current)
        assert len([m for m in c.get('/api/company-directory').json() if m['model']=='A100'])==1
        create_test_member(c,'knowledge-scoped-viewer','viewer-password',first)
        with TestClient(app) as viewer:
            viewer.post('/api/auth/login',json={'name':'knowledge-scoped-viewer','password':'viewer-password'})
            scoped=viewer.get('/api/company-directory/'+one[0]['id']).json()
            assert all(d['scope_type']=='product' or d['scope_id']==first for d in scoped['documents'])
            assert any(d['scope_id']==first for d in scoped['documents'])
            assert viewer.post('/api/company-directory/'+one[0]['id']+'/facts/'+scoped['documents'][0]['facts'][0]['id']+'/review',json={'status':'verified'}).status_code in (403,404)

def test_company_directory_component_datasheet_review_and_reference(monkeypatch):
    from backend import adapters, company_directory
    from backend.main import access, product_access
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject,NameObject,StreamObject
    import io
    writer=PdfWriter();page=writer.add_blank_page(width=612,height=792)
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
    stream=StreamObject();stream._data=b'BT /F1 12 Tf 72 720 Td (SP-8 rated power 8W) Tj ET';page[NameObject('/Contents')]=writer._add_object(stream)
    buffer=io.BytesIO();writer.write(buffer)
    monkeypatch.setattr(adapters,'config',lambda:{'model':'ready','model_data_allowed':True})
    monkeypatch.setattr(adapters,'model_json',lambda task,context,schema:{'facts':[
        {'kind':'specification','name':'额定功率','value':'8W','quote':'SP-8 rated power 8W'}]})
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'新型号资料','direction':'音频广播'}).json()['id']
        model=c.post('/api/company-directory',json={'project_id':pid,'name':'A200 广播终端','model':'A200','summary':'支持网络广播'}).json()
        mid=model['id']
        part=c.post(f'/api/company-directory/{mid}/components',json={'project_id':pid,'name':'扬声器','model':'SP-8','info':'待核对的声学模块'}).json()
        uploaded=c.post(f'/api/company-directory/{mid}/documents',files={'file':('SP-8.pdf',buffer.getvalue(),'application/pdf')},data={'project_id':pid,'component_id':part['id']})
        assert uploaded.status_code==200,uploaded.text
        doc=uploaded.json()['document'];jid=uploaded.json()['next_job']['job_id']
        for _ in range(100):
            task=c.get('/api/jobs/'+jid).json()
            if task['status'] in ('completed','failed'):break
            time.sleep(.05)
        assert task['status']=='completed',task
        detail=c.get('/api/company-directory/'+mid).json()
        assert len(detail['components'])==1 and len(detail['documents'])==1
        fact=detail['documents'][0]['facts'][0]
        assert fact['status']=='pending' and fact['page']==1 and fact['quote']=='SP-8 rated power 8W'
        assert c.post(f'/api/company-directory/{mid}/references',json={'project_id':pid,'document_id':doc['id'],'component_id':part['id'],'conditions':'已核对后用于选型'}).status_code==422
        with db.connect() as conn:
            admin=conn.execute("SELECT id FROM users WHERE name='admin'").fetchone()['id']
        user={'id':admin,'roles':['product','engineering'],'line_scope':'PA'}
        assert doc['id'] not in {row['id'] for row in company_directory.authorized_catalogs(user,access,product_access)}
        assert doc['id'] not in {row['document_id'] for row in c.get('/api/company-directory-search',params={'q':'8W'}).json()}
        assert c.post(f"/api/company-directory/{mid}/facts/{fact['id']}/review",json={'status':'verified'}).status_code==200
        control=c.post('/api/knowledge/'+doc['id']+'/controls',json={'status':'verified','ai_allowed':False,'allowed_roles':['product'],
            'owner':'资料责任人','reason':'已核对原文功率'})
        assert control.status_code==200,control.text
        highlights=f"/api/company-directory/{mid}/documents/{doc['id']}/highlights"
        assert c.post(highlights).status_code==403
        referenced=c.post(f'/api/company-directory/{mid}/references',json={'project_id':pid,'document_id':doc['id'],
            'component_id':part['id'],'conditions':'已核对后用于选型'})
        assert referenced.status_code==200,referenced.text
        assert referenced.json()['data']['document_version']=='1'
        assert referenced.json()['data']['component_id']==part['id']
        assert doc['id'] not in {row['id'] for row in company_directory.authorized_catalogs(user,access,product_access)}
        searched=c.get('/api/company-directory-search',params={'q':'8W'}).json()
        assert next(row for row in searched if row['document_id']==doc['id'])['facts'][0]['page']==1
        assert doc['id'] not in {row['document_id'] for row in company_directory.approved_facts(user,access,product_access,for_ai=True)}
        assert c.post('/api/knowledge/'+doc['id']+'/controls',json={'status':'verified','ai_allowed':True,'allowed_roles':['product'],
            'owner':'资料责任人','reason':'允许已核对规格用于 AI'}).status_code==200
        assert doc['id'] in {row['document_id'] for row in company_directory.approved_facts(user,access,product_access,for_ai=True)}
        eligible=company_directory.authorized_catalogs(user,access,product_access)
        approved=next(row for row in eligible if row['id']==doc['id'])
        assert approved['data']['products'][0]['components'][0]['attributes'][0]['value']=='8W'
        calls=[]
        def summarize(task,context,schema):
            calls.append(context)
            assert [f['id'] for f in context['facts']]==[fact['id']]
            return {'points':[{'text':'额定功率为 8W','fact_ids':[fact['id']]}]}
        with monkeypatch.context() as summary_mock:
            summary_mock.setattr(adapters,'model_json',summarize)
            first=c.post(highlights)
            assert first.status_code==200 and first.json()['points'][0]['text']=='额定功率为 8W'
            assert c.post(highlights).json()==first.json() and len(calls)==1
            review_path=f"/api/company-directory/{mid}/facts/{fact['id']}/review"
            assert c.post(review_path,json={'status':'rejected'}).status_code==200
            assert c.post(highlights).json()=={'points':[]}
        assert c.get('/api/company-documents/'+doc['id']).content.startswith(b'%PDF')
        updated=c.post(f'/api/company-directory/{mid}/documents',files={'file':('SP-8-v2.txt',b'SP-8 rated power 8W. Version two.')},
            data={'project_id':pid,'component_id':part['id'],'previous_id':doc['id']})
        assert updated.status_code==200,updated.text
        assert updated.json()['document']['version']=='2'
        assert len(c.get('/api/company-directory/'+mid).json()['documents'])==2

def test_company_directory_links_archived_files_after_model_assignment(monkeypatch):
    from backend import adapters
    monkeypatch.setattr(adapters,'config',lambda:{'model':'unconfigured','model_data_allowed':False})
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        created=c.post('/api/products',json={'product_line':'PA','name':'历史待补型设备','model':'',
            'status':'on_sale','owner':'资料责任人'}).json()
        product_id=created['product']['id']
        uploaded=c.post('/api/products/'+product_id+'/files',files={'file':('old-datasheet.txt',b'Archived product datasheet.')},
            data={'category':'规格书'})
        assert uploaded.status_code==200,uploaded.text
        before=[m for m in c.get('/api/company-directory').json() if m['name']=='历史待补型设备']
        assert not before
        assigned=c.post('/api/products/'+product_id+'/model',json={'model':'HIST-200','reason':'核对历史产品档案'})
        assert assigned.status_code==200,assigned.text
        cards=[m for m in c.get('/api/company-directory').json() if m['model']=='HIST-200']
        assert len(cards)==1 and cards[0]['document_count']==1
        detail=c.get('/api/company-directory/'+cards[0]['id']).json()
        document=detail['documents'][0]
        assert document['source_type']=='product_file' and document['source_id']==uploaded.json()['id']
        assert c.get(document['download_url']).content==b'Archived product datasheet.'

def test_audio_search_accepts_official_model_pages_only():
    from backend.adapters import official_audio_product
    algo={'title':'8180 SIP Audio Alerter | Algo','url':'https://www.algosolutions.com/product/8180-sip-audio-alerter','content':'SIP speaker'}
    zenitel={'title':'ZIPS-H | IP Horn Speaker','url':'https://www.zenitel.com/product/zips-h-ip-horn-speaker','content':'IP speaker'}
    article={'title':'Best IP speakers 2026','url':'https://example.com/blog/best-ip-speakers-2026','content':'Algo 8180'}
    category={'title':'Network speakers | Axis','url':'https://www.axis.com/products/network-speakers','content':'Audio product category'}
    support={'title':'AXIS C7050 Network Speaker','url':'https://www.axis.com/products/axis-c7050-mk-ii/support','content':'speaker support'}
    assert official_audio_product(algo)['model']=='8180'
    assert official_audio_product(zenitel)['model']=='ZIPS-H'
    assert official_audio_product(article) is None
    assert official_audio_product(category) is None
    assert official_audio_product(support) is None

def test_select_premier_analyzes_product_page(monkeypatch):
    from backend import adapters
    page='8180 IP Audio Alerter is a SIP speaker for paging. ' * 8
    monkeypatch.setattr(adapters,'extract_product_page',lambda url:page)
    def analysis(task,context,schema):
        assert 'source_text' in context and context['source_text']==page
        return dict(premier_summary='网页描述 SIP 音频警示产品，更多规格待核实',target_users='学校广播场景用户',
            core_value='清晰的广播和状态提示',positioning='价格和细分定位待确认',design_principles='方便理解和维护',
            differentiation='结合项目需求评估差异',constraints='规格和兼容性需核实',out_of_scope='未经核实的功能不纳入',
            rationale='基于官网原文与项目目标提出草稿',facts=[dict(text='官网描述为 SIP speaker',quote='8180 IP Audio Alerter is a SIP speaker for paging.')],
            unknowns=['功率和价格待核实'])
    monkeypatch.setattr(adapters,'model_json',analysis)
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'Premier 选择测试','direction':'学校 SIP 音频广播终端'}).json()['id']
        root='/api/projects/'+pid
        comp=c.post(root+'/competitors',json={'brand':'Algo','model':'8180','url':'https://www.algosolutions.com/product/8180-sip-audio-alerter'}).json()
        queued=c.post(root+'/competitors/'+comp['id']+'/premier',json={'mode':'live'}).json()
        for _ in range(100):
            result=c.get('/api/jobs/'+queued['job_id']).json()
            if result['status'] in ('completed','failed'):break
            time.sleep(.05)
        assert result['status']=='completed',result
        selected=result['result']
        assert selected['baseline']['data']['competitor_id']==comp['id']
        assert selected['baseline']['data']['facts'][0]['source_id']==selected['source']['id']
        assert selected['candidate']['data']['baseline_id']==selected['baseline']['id']
        assert selected['candidate']['data']['core_value']=='清晰的广播和状态提示'

def test_cad_generation_removed():
    with TestClient(app) as c:
        assert not any('/cad' in path for path in c.get('/openapi.json').json()['paths'])
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        status=c.get('/api/status').json()
        assert status['cad_generation'] is False and status['cad_chat_editing'] is False
        assert status['model_training_required'] is False

def test_sales_contract(monkeypatch):
    monkeypatch.setenv('SALES_TOKEN','test-sales-secret')
    monkeypatch.setenv('SALES_SOURCE_LINE','PA')
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        p=c.post('/api/projects',json={'product_line':'PA','name':'销售契约测试','direction':'测试客户画像'}).json()
        root='/api/projects/'+p['id']
        profile=c.post(root+'/profiles',json={'industry':'教育'}).json()
        event=dict(event_id='evt-sales-contract',project_id=p['id'],profile_version=profile['id'],source_system='company-sales',external_customer_id='customer-123',customer_name='契约测试摘要',updated_at='2026-11-09T10:00:00+00:00')
        url='/api/integrations/sales/matches';headers={'Authorization':'Bearer test-sales-secret'}
        assert c.post(url,json=event).status_code==401
        assert c.post(url,json=event,headers=headers).json()['status']=='accepted'
        assert c.post(url,json=event,headers=headers).json()['status']=='duplicate'
        assert c.post(url,json=event|{'event_id':'evt-withdraw','action':'withdraw','updated_at':'2026-11-09T11:00:00+00:00'},headers=headers).status_code==200
        assert c.get(root).json()['matches'][0]['action']=='withdraw'
        c.post(root+'/profiles',json={'industry':'医疗'})
        assert c.post(url,json=event|{'event_id':'evt-stale'},headers=headers).status_code==409
        other=c.post('/api/projects',json={'product_line':'PA','name':'无权项目','direction':'客户资料不可泄漏'}).json()
        create_test_member(c,'isolated','isolated-password',p['id'],'sales')
        with TestClient(app) as stranger:
            stranger.post('/api/auth/login',json={'name':'isolated','password':'isolated-password'})
            assert stranger.get('/api/projects/'+other['id']).status_code==404
            assert all(a['project_id']!=other['id'] for a in stranger.get('/api/assets').json())

def test_admin_account_configuration():
    with TestClient(app) as admin:
        login=admin.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        assert login.json()['account_role']=='admin'
        assert admin.get('/api/me').json()['account_role']=='admin'
        project=admin.post('/api/projects',json={'product_line':'PA','name':'账户权限验证','direction':'验证销售与市场项目授权'}).json()
        second=admin.post('/api/projects',json={'product_line':'PA','name':'未分配项目','direction':'验证跨项目权限隔离'}).json()
        config={'role':'sales','product_lines':['PA'],'project_ids':[project['id']],'active':True,'password':'initial-password'}
        created=admin.post('/api/admin/accounts',json={'name':'configured-sales',**config})
        assert created.status_code==200,created.text
        uid=created.json()['id']
        assert admin.post('/api/admin/accounts',json={'name':'configured-sales',**config}).status_code==409
        listing=admin.get('/api/admin/accounts').json()
        assert 'password' not in str(listing)
        assert any(p['id']==project['id'] for p in listing['projects'])
        with TestClient(app) as sales:
            assert sales.post('/api/auth/login',json={'name':'configured-sales','password':'initial-password'}).status_code==200
            assert sales.get('/api/admin/accounts').status_code==403
            assert sales.post('/api/admin/accounts',json={'name':'escalated-user',**config}).status_code==403
            assert sales.post('/api/admin/accounts/'+uid,json=config).status_code==403
            assert sales.get('/api/projects/'+project['id']).status_code==200
            assert sales.get('/api/projects/'+second['id']).status_code==404
            assert sales.post('/api/projects/'+project['id']+'/feedback',json={'quote':'销售客户原话测试','source':'权限验证'}).status_code==200
            assert sales.post('/api/projects/'+project['id']+'/profiles',json={}).status_code==403
            assert sales.post('/api/projects',json={'product_line':'PA','name':'越权创建','direction':'不允许自行成为负责人'}).status_code==403
            assert admin.post('/api/admin/accounts/'+uid,json=config|{'role':'marketing','project_ids':[second['id']],'password':'new-password'}).status_code==200
            assert sales.get('/api/me').status_code==401
            assert sales.post('/api/auth/login',json={'name':'configured-sales','password':'initial-password'}).status_code==401
            assert sales.post('/api/auth/login',json={'name':'configured-sales','password':'new-password'}).json()['account_role']=='marketing'
            assert sales.get('/api/projects/'+project['id']).status_code==404
            assert sales.get('/api/projects/'+second['id']).json()['role']=='marketing'
            assert sales.post('/api/projects/'+second['id']+'/feedback',json={'quote':'市场场景反馈测试','source':'权限验证'}).status_code==200
            assert sales.post('/api/projects/'+second['id']+'/profiles',json={}).status_code==403
            assert admin.post('/api/admin/accounts/'+uid,json=config|{'active':False,'password':''}).status_code==200
            assert sales.get('/api/me').status_code==401
            assert sales.post('/api/auth/login',json={'name':'configured-sales','password':'new-password'}).status_code==401
        assert admin.post('/api/admin/accounts/'+login.json()['id'],json=config|{'password':''}).status_code==200
        admin.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        assert admin.post('/api/admin/accounts',json={'name':'bad-project-user',**config,'project_ids':['missing']}).status_code==422
        assert admin.post('/api/admin/accounts',json={'name':'bad-role-user',**config,'role':'admin'}).status_code==422
        with TestClient(app) as anonymous:assert anonymous.get('/api/admin/accounts').status_code==401

def test_existing_short_password_login():
    from backend.main import password_hash
    with TestClient(app) as c:
        with db.connect() as conn:
            conn.execute('INSERT INTO users VALUES(?,?,?)',(db.uid(),'legacy-short',password_hash('short')))
        assert c.post('/api/auth/login',json={'name':'legacy-short','password':'short'}).status_code==200
        assert c.post('/api/auth/login',json={'name':'legacy-short','password':'wrong'}).status_code==401
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        assert c.post('/api/admin/accounts',json={'name':'short-new','role':'sales','password':'short'}).status_code==422

def test_admin_password_recovery():
    from scripts.reset_admin_password import reset
    import pytest
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        with pytest.raises(ValueError):reset('short')
        assert c.get('/api/me').status_code==200
        try:
            reset('recovery-password-123')
            assert c.get('/api/me').status_code==401
            assert c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'}).status_code==401
            assert c.post('/api/auth/login',json={'name':'admin','password':'recovery-password-123'}).json()['account_role']=='admin'
        finally:reset('test-password-123')


def test_knowledge_permissions_and_assistant(monkeypatch):
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'知识权限','direction':'知识资料复用测试'}).json()['id'];root='/api/projects/'+pid
        body=dict(title='公司模块',content='公司支持警示灯模块',source_system='catalog',external_id='module',source_version='1',locator='内部产品说明')
        first=c.post(root+'/knowledge',json=body).json()
        assert c.post(root+'/knowledge',json=body).json()['id']==first['id']
        assert c.post(root+'/knowledge',json=body|{'content':'同版不一致'}).status_code==409
        second=c.post(root+'/knowledge',json=body|{'content':'增加接口定义','source_version':'2'}).json()
        assert second['data']['previous_id']==first['id']
        assert second['id'] not in [r['id'] for r in c.get(root+'/agent-context').json()['records']]
        assert c.post('/api/knowledge/'+second['id']+'/controls',json={'status':'verified','ai_allowed':True,
            'allowed_roles':['product'],'owner':'资料责任人','reason':'新版内容已核对'}).status_code==200
        other=c.post('/api/projects',json={'product_line':'PA','name':'引用资料项目','direction':'跨项目资料引用'}).json()['id']
        ref=c.post('/api/projects/'+other+'/references',json={'source_project_id':pid,'source_record_id':second['id'],'conditions':'仅作设计参考'}).json()
        before=c.get('/api/projects/'+other+'/agent-context').json()
        assert before['records'][0]['source']['id']==second['id']
        textfile=c.post(root+'/files',files={'file':('capabilities.md','模块能力与工程约束'.encode())}).json()
        file_knowledge=next(r for r in c.get(root).json()['records'] if r['kind']=='knowledge' and r['data'].get('upload_id')==textfile['record']['id'])
        assert c.post('/api/knowledge/'+file_knowledge['id']+'/controls',json={'status':'verified','ai_allowed':True,
            'allowed_roles':['product'],'owner':'资料责任人','reason':'文件正文已核对'}).status_code==200
        context=c.get(root+'/agent-context').json()
        assert second['id'] in [r['id'] for r in context['records']]
        assert first['id'] not in [r['id'] for r in context['records']]
        assert any(r['data'].get('upload_id')==textfile['record']['id'] for r in context['records'])
        assert c.get(textfile['url']+'?inline=true').headers['content-type'].startswith('text/plain')
        response=c.post(root+'/assistant',json={'mode':'demo','query':'项目有什么公司资料？','tool':'question'}).json()
        assert response['provenance']=='demo' and response['citations']
        captured=[]
        def model(task,context,schema):
            captured.append(context)
            return {'answer':'有引用依据的回答','citations':[second['id']]}
        monkeypatch.setattr('backend.adapters.model_json',model)
        answer=c.post(root+'/assistant',json={'mode':'live','query':'有哪些模块？'})
        assert answer.status_code==200 and second['id'] in answer.json()['citations']
        assert any(second['id'] in [r['id'] for r in request['records']] for request in captured if 'records' in request)
        monkeypatch.setattr('backend.adapters.model_json',lambda *args:{'answer':'无效引用','citations':['unauthorized-id']})
        assert c.post(root+'/assistant',json={'mode':'live','query':'问题'}).status_code==422
        with db.connect() as conn:conn.execute('DELETE FROM members WHERE project_id=?',(pid,))
        assert ref['id'] not in [r['id'] for r in c.get('/api/projects/'+other+'/agent-context').json()['records']]
        assert c.get(textfile['url']).status_code==404
        assert all(r['project_id']!=pid for r in c.get('/api/assets').json())


def test_file_links_and_preview():
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'上传权限验证','direction':'预览和文件关联'}).json()['id'];root='/api/projects/'+pid
        assert c.post(root+'/files',files={'file':('model.step',b'file')},data={'metadata':'bad json'}).status_code==422
        assert c.post(root+'/files',files={'file':('model.step',b'file')},data={'metadata':json.dumps({'hardware_feature_indexes':[0]})}).status_code==422
        assert c.post(root+'/files',files={'file':('model.step',b'file')},data={'metadata':json.dumps({'need_ids':['foreign-id']})}).status_code==422
        assert c.post(root+'/files',files={'file':('empty.step',b'')}).status_code==422
        assert c.post(root+'/files',files={'file':('payload.exe',b'anything')}).status_code==422
        original=c.post(root+'/files',files={'file':('drawing.step',b'professional file')}).json()
        preview=c.post(root+'/files',files={'file':('preview.svg',b'<svg xmlns="http://www.w3.org/2000/svg"/>')},data={'metadata':json.dumps({'preview_of_id':original['record']['id']})}).json()
        r=c.get(preview['url']+'?inline=true')
        assert 'sandbox' in r.headers['content-security-policy'] and 'inline' in r.headers['content-disposition']
        assert c.get(original['url']+'?inline=true').headers['content-disposition'].startswith('attachment')
        create_test_member(c,'file-viewer','file-viewer-password',pid)
        c.post('/api/auth/login',json={'name':'file-viewer','password':'file-viewer-password'})
        assert c.get(preview['url']).status_code==200
        assert c.post(root+'/files',files={'file':('note.txt',b'note')}).status_code==403
        assert c.post(root+'/product-tones',json=tone_body('missing')).status_code==403


def test_file_version_concurrency():
    from concurrent.futures import ThreadPoolExecutor
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=c.post('/api/projects',json={'product_line':'PA','name':'并发上传测试','direction':'文件不可变版本'}).json()['id'];root='/api/projects/'+pid
        first=c.post(root+'/files',files={'file':('notes.txt',b'original')}).json()
        def update(value):return c.post(root+'/files',files={'file':('notes.txt',value)},data={'metadata':json.dumps({'previous_id':first['record']['id'],'note':'上传新版本'})})
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(update,[b'first',b'second']))
        assert sorted(r.status_code for r in results)==[200,409]
        assert len(c.get(root+'/files/'+first['record']['id']+'/versions').json())==2
