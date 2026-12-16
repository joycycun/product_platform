import io
import pytest
from openpyxl import Workbook
from fastapi.testclient import TestClient
from backend import db, release_preparation
from backend.main import app

@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'ROOT',tmp_path);monkeypatch.setattr(db,'FILES',tmp_path/'files');db.FILES.mkdir()
    monkeypatch.setenv('BOOTSTRAP_USER','admin');monkeypatch.setenv('BOOTSTRAP_PASSWORD','test-password-123')
    monkeypatch.setenv('BOOTSTRAP_PRODUCT_LINES','PA');monkeypatch.setenv('BOOTSTRAP_BUSINESS_ROLES','product,engineering')

def excel():
    w=Workbook();s=w.active;s.append(['发布清单']);s.append(['资料名称','负责部门','负责人','要求','截止日期'])
    s.append(['规格书','研发部','engineer','PDF 版本','']);s.append(['安装说明','','engineer','交付文件',''])
    b=io.BytesIO();w.save(b);return b.getvalue()

def test_excel_department_continuation():
    rows=release_preparation.parse_excel(excel())
    assert len(rows)==2 and rows[1]['department']=='研发部' and rows[0]['row']==3

def test_upload_completion_is_assignee_only_and_preserves_versions():
    with TestClient(app) as admin:
        admin.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        p=admin.post('/api/projects',json={'product_line':'PA','name':'发布并行准备','direction':'网络音频'}).json();pid=p['id'];root=f'/api/projects/{pid}/release-checklist'
        a=admin.post('/api/admin/accounts',json={'name':'engineer','password':'test-password-123','role':'engineering','roles':['engineering'],'product_lines':['PA'],'project_ids':[pid]})
        assert a.status_code==200,a.text
        result=admin.post(root+'/import',files={'file':('发布.xlsx',excel())});assert result.status_code==200,result.text
        data=result.json();item=data['items'][0];uid=next(m['id'] for m in data['members'] if m['name']=='engineer')
        config={'department_role':'engineering','assignee_id':uid,'due_date':'2026-12-20'}
        assigned=admin.post(root+'/'+item['id']+'/assign',json=config);assert assigned.status_code==200,assigned.text
        assert not admin.get(root).json()['items'][0]['completed']
        assert admin.post(root+'/'+item['id']+'/upload',files={'file':('bad.txt',b'admin')}).status_code==403
        with TestClient(app) as engineer:
            engineer.post('/api/auth/login',json={'name':'engineer','password':'test-password-123'})
            assert engineer.post(root+'/import',files={'file':('x.xlsx',excel())}).status_code==403
            assert engineer.post(root+'/'+item['id']+'/assign',json=config).status_code==403
            upload=engineer.post(root+'/'+item['id']+'/upload',files={'file':('规格书.pdf',b'example evidence')})
            assert upload.status_code==200,upload.text
            assert upload.json()['items'][0]['completed'] and not upload.json()['items'][1]['completed']
            file_id=upload.json()['items'][0]['files'][0]['data']['file_id']
            assert engineer.get('/api/files/'+file_id).content==b'example evidence'
        update=admin.post(root+'/'+item['id']+'/assign',json=config|{'base_id':assigned.json()['id'],'due_date':'2026-12-21'})
        assert update.status_code==200 and admin.get(root).json()['items'][0]['completed']
        assert admin.post(root+'/import',files={'file':('again.xlsx',excel())}).status_code==409
        assert admin.get(root+'/'+data['checklist']['id']+'/history').status_code==200
