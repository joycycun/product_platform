from test_handoffs import client, project
from backend import db

def test_existing_archive_and_admin_delete(client):
    c=client;c.post('/api/auth/line',json={'product_line':'PA'})
    saved=c.post('/api/products',json={'product_line':'PA','name':'已有产品档案','model':'OLD-1','owner':'admin','status':'on_sale'})
    assert saved.status_code==200,saved.text
    pid=saved.json()['product']['id'];root='/api/products/'+pid
    assert saved.json()['projects']==[]
    f=c.post(root+'/files',files={'file':('spec.txt',b'existing product specifications')},data={'category':'规格书'})
    assert f.status_code==200,f.text
    iteration=c.post('/api/projects',json={'product_line':'PA','product_id':pid,'project_type':'iteration','name':'新版迭代','direction':'广播、接口'})
    assert iteration.status_code==200,iteration.text
    other=project(c)
    assert c.get(root+'/deletion-preview').json()['projects']==1
    assert c.request('DELETE',root,json={'confirm_name':'wrong'}).status_code==422
    account=c.post('/api/admin/accounts',json={'name':'normal-product','password':'test-password-123','role':'product','roles':['product'],'product_lines':['PA'],'project_ids':[iteration.json()['id']]})
    assert account.status_code==200,account.text
    c.post('/api/auth/login',json={'name':'normal-product','password':'test-password-123'})
    assert c.request('DELETE',root,json={'confirm_name':'已有产品档案'}).status_code==403
    c.post('/api/auth/login',json={'name':'admin','password':'test-password-123'});c.post('/api/auth/line',json={'product_line':'PBX'})
    assert c.request('DELETE',root,json={'confirm_name':'已有产品档案'}).status_code==404
    c.post('/api/auth/line',json={'product_line':'PA'})
    result=c.request('DELETE',root,json={'confirm_name':'已有产品档案'})
    assert result.status_code==200,result.text
    assert c.get(root).status_code==404
    assert c.get('/api/projects/'+other).status_code==200
    with db.connect() as conn:
        for table in ('product_files','product_members','product_jobs','product_feedback','release_versions','projects'):
            assert conn.execute('SELECT count(*) FROM '+table+' WHERE product_id=?',(pid,)).fetchone()[0]==0
        assert conn.execute('SELECT count(*) FROM admin_audit WHERE target_id=?',(pid,)).fetchone()[0]==1
