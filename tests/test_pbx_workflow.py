import json
import pytest
from fastapi.testclient import TestClient
from backend import db,adapters
from backend.main import app,trace

@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'ROOT',tmp_path);monkeypatch.setattr(db,'FILES',tmp_path/'files');db.FILES.mkdir()
    for key,value in {'BOOTSTRAP_USER':'admin','BOOTSTRAP_PASSWORD':'test-password-123','BOOTSTRAP_PRODUCT_LINES':'PA,PBX','BOOTSTRAP_BUSINESS_ROLES':'product,engineering','COOKIE_SECURE':'false'}.items():monkeypatch.setenv(key,value)

PROFILE={'clients':['web','android','server'],'user_roles':'管理员与普通用户分权','deployment':'复用现有 PBX 服务器','compatibility':'Chrome 与 Android 待验证','integrations':'SIP 与 REST API','hardware_strategy':'reuse','hardware_baseline':'既有平台版本 V1，规格待核对','upgrade_rollback':'备份配置，灰度升级，失败恢复旧版'}
def project(c,line):
    c.post('/api/auth/line',json={'product_line':line})
    r=c.post('/api/projects',json={'product_line':line,'name':line+' 功能改版','direction':'界面、通信、软件'})
    assert r.status_code==200,r.text
    return r.json()['id']

def test_pbx_handoff_and_hardware_change_leave_pa_unchanged():
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pa=project(c,'PA');pa_root='/api/projects/'+pa
        assert c.get(pa_root+'/software-design').status_code==404
        assert len([r for r in c.get(pa_root+'/timeline').json()['stages'] if r['stage']=='development'])==3
        build={'kind':'test_handoff','title':'构建部署验证','detail':'软件在测试环境部署','source':'研发构建记录','owner':'admin','scope':'软件权限与接口','excluded_scope':'无','software_version':'2.0'}
        assert c.post(pa_root+'/work-items',json=build).status_code==422
        pid=project(c,'PBX');root='/api/projects/'+pid
        assert len([r for r in c.get(root+'/timeline').json()['stages'] if r['stage']=='development'])==1
        saved=c.post(root+'/software-design/profile',json=PROFILE);assert saved.status_code==200,saved.text
        repeated=c.post(root+'/software-design/profile',json=PROFILE|{'previous_id':saved.json()['id']})
        assert repeated.json()['id']==saved.json()['id'] and len(db.rows(pid,'feedback'))==1
        assert c.post(root+'/work-items',json=build).status_code==200
        context=c.get(root+'/agent-context').json();assert 'PBX 软件优先' in context['product_line_guidance']
        needs=adapters.needs([],{},'demo',context);assert '默认复用' in needs[0]['allocation']['hardware']
        changed=c.post(root+'/software-design/profile',json=PROFILE|{'previous_id':saved.json()['id'],'hardware_strategy':'change'})
        assert changed.status_code==200,changed.text
        assert c.post(root+'/work-items',json=build).status_code==422
        assert len([r for r in c.get(root+'/timeline').json()['stages'] if r['stage']=='development'])==3
        assert len(db.rows(pid,'feedback'))==2
        assert c.get(pa_root+'/software-design').status_code in (403,404)

def test_pbx_software_release_without_new_hardware_and_change_invalidates_plan():
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        pid=project(c,'PBX');root='/api/projects/'+pid
        profile=c.post(root+'/software-design/profile',json=PROFILE).json()
        comp=c.post(root+'/competitors',json={'brand':'演示厂商','model':'PBX demo'}).json()
        baseline=c.post(root+'/baselines',json={'competitor_id':comp['id'],'reason':'软件能力参考'}).json()
        tone=db.add(pid,'product_tone',{'baseline_id':baseline['id'],'status':'confirmed','generation_mode':'demo'},'admin')
        need=db.add(pid,'need',{'title':'用户权限','description':'按角色限制配置','status':'confirmed','baseline_id':baseline['id'],'tone_id':tone['id'],'feedback_ids':[r['id'] for r in db.rows(pid,'feedback')],'allocation':{'hardware':'复用既有平台'}},'admin')
        plan=db.add(pid,'proposal',{'baseline_id':baseline['id'],'tone_id':tone['id'],'features':[{'name':'角色权限','need_ids':[need['id']]}]},'admin')
        db.add(pid,'selection',{'proposal_id':plan['id']},'admin')
        prd=db.add(pid,'prd',{'content':'软件 PRD','proposal_id':plan['id'],'need_ids':[need['id']]},'admin')
        uploaded=c.post(root+'/files',files={'file':('ui-design.txt',b'UI and API specification')},data={'metadata':json.dumps({'purpose':'design','proposal_id':plan['id'],'prd_id':prd['id'],'need_ids':[need['id']],'hardware_feature_indexes':[0]})})
        assert uploaded.status_code==200,uploaded.text
        rid=uploaded.json()['record']['id'];fid=uploaded.json()['id']
        c.post(root+'/reviews',json={'target_id':rid,'discipline':'研发','conclusion':'通过','comment':'核对软件设计'})
        validation=c.post(root+'/validations',json={'target_id':rid,'result':'权限和兼容性验证通过','status':'通过'}).json()
        for stage,decision,ids in [('scope','scope_approval',[need['id']]),('solution_prd','technical_feasibility',[plan['id']]),('solution_prd','prd_approval',[prd['id']]),('testing','verification',[validation['id']]),('release_readiness','release_approval',[prd['id']])]:
            r=c.post(root+'/stages',json={'stage':stage,'status':'completed','owner':'admin','reason':'人工核对后批准','decision':decision,'output_ids':ids});assert r.status_code==200,r.text
        conclusion=db.add(pid,'work_item',{'kind':'test_conclusion','status':'completed'},'tester')
        db.add(pid,'work_item',{'kind':'release_check','status':'completed'},'publisher')
        db.add(pid,'work_item',{'kind':'release_review','status':'completed','result_id':conclusion['id'],'risk_decision':'无遗留风险'},'publisher')
        released=c.post(root+'/release',json={'firmware_version':'2.0.0','release_scope':'external','released_at':'2026-12-09','final_file_ids':[fid],'change_note':'发布 Web 和 App 软件'})
        assert released.status_code==200,released.text
        assert released.json()['snapshot']['software_profile_id']==profile['id']
        changed=c.post(root+'/software-design/profile',json=PROFILE|{'previous_id':profile['id'],'compatibility':'新增 iOS 兼容范围'})
        assert changed.status_code==200,changed.text
        with pytest.raises(ValueError):trace(pid)

def test_pbx_search_filter_excludes_blog_and_allows_software_product():
    assert adapters.official_pbx_url('https://www.yeastar.com/linkus-uc-clients/')=='Yeastar'
    assert adapters.official_pbx_url('https://www.yeastar.com/blog/cloud-pbx/') is None
    assert adapters.official_pbx_url('https://untrusted.example/product/pbx/') is None
