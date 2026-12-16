import json
from pathlib import Path
from fastapi.testclient import TestClient
from backend import db
from backend.main import app,trace
from backend.release_preparation import state
from backend.test_execution import parse_report
from scripts.seed_full_lifecycle import seed

def test_two_demo_projects_are_complete_isolated_and_idempotent(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'ROOT',tmp_path);monkeypatch.setattr(db,'FILES',tmp_path/'files');db.FILES.mkdir()
    for k,v in {'BOOTSTRAP_USER':'admin','BOOTSTRAP_PASSWORD':'test-password-123','BOOTSTRAP_PRODUCT_LINES':'PA,PBX','BOOTSTRAP_BUSINESS_ROLES':'product,engineering,marketing,sales,support','COOKIE_SECURE':'false'}.items():monkeypatch.setenv(k,v)
    with TestClient(app) as client:
        client.post('/api/auth/login',json={'name':'admin','password':'test-password-123'})
        with db.connect() as c:roles_before=c.execute('select * from account_roles').fetchall()
        projects=seed('admin');assert len(projects)==2
        assert all(p['status']=='already_exists' for p in seed('admin'))
        for p in projects:
            pid=p['project_id'];client.post('/api/auth/line',json={'product_line':p['line']})
            assert client.get('/api/projects/'+pid).status_code==200
            assert trace(pid)['proposal_id']
            assert len(db.rows(pid,'need'))==4
            assert len(db.rows(pid,'test_run'))==2
            result=db.rows(pid,'test_run_result');assert [r['data']['status'] for r in result]==['failed','passed']
            assert all(i['completed'] for i in state(pid)['items'])
            assert len(db.rows(pid,'software_profile'))==(1 if p['line']=='PBX' else 0)
            with db.connect() as c:
                version=c.execute('select * from release_versions where project_id=?',(pid,)).fetchone()
                assert version['kind']=='demo' and json.loads(version['snapshot'])['final_file_ids']
                files=c.execute('select * from files where project_id=?',(pid,)).fetchall()
                for f in files:
                    assert (db.ROOT/f['path']).is_file()
                    assert client.get('/api/files/'+f['id']).status_code==200
                assert len(parse_report((db.ROOT/next(f['path'] for f in files if '第2轮' in f['name'])).read_bytes())['points'])==4
        with db.connect() as c:
            assert c.execute("select count(*) from release_versions where kind='formal'").fetchone()[0]==0
            assert c.execute('select * from account_roles').fetchall()==roles_before
            assert c.execute('select count(*) from projects').fetchone()[0]==2
