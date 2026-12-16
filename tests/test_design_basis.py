import io,json
from docx import Document
from test_handoffs import client,project
from backend import db

def approval(pid,prd):
    with db.connect() as c:
        for decision in ('scope_approval','prd_approval'):
            c.execute('INSERT INTO stage_events (id,project_id,stage,track,status,owner,blocker,reason,output_ids,decision,author,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                      (db.uid(),pid,'scope' if decision=='scope_approval' else 'solution_prd','main','completed','admin','','批准具体版本',json.dumps([prd]),decision,'admin',db.now()))

def test_engineering_automatically_uses_approved_prd(client):
    c=client;pid=project(c);root='/api/projects/'+pid
    old=db.add(pid,'need',{'title':'同名需求','status':'confirmed'},'admin')
    current=db.add(pid,'need',{'title':'同名需求','status':'confirmed','supersedes':old['id']},'admin')
    distinct=db.add(pid,'need',{'title':'同名需求','status':'confirmed','description':'完全不同的约束'},'admin')
    prd=db.add(pid,'prd',{'content':'已经批准的版本'},'admin');approval(pid,prd['id'])
    draft=db.add(pid,'prd',{'content':'尚未批准的新版本','previous_id':prd['id']},'admin')
    proposal=db.add(pid,'proposal',{'name':'待审核方案'},'admin')
    basis=c.get(root+'/design-basis').json()
    assert {r['id'] for r in basis['needs']}=={current['id'],distinct['id']}
    assert basis['approved_prd']['id']==prd['id']
    task={'kind':'engineering_task','title':'软件开发','detail':'按当前基线研发','source':'研发安排','owner':'admin','target_version':'V2','track':'software','prd_id':draft['id']}
    saved=c.post(root+'/work-items',json=task);assert saved.status_code==200,saved.text
    assert saved.json()['data']['prd_id']==prd['id'] and saved.json()['data']['source_ids']==[prd['id']]
    assert c.post(root+'/work-items',json=task|{'source_ids':[proposal['id']]}).status_code==422
    assert c.post(root+'/work-items',json=task|{'need_ids':[old['id']]}).status_code==422
    other=project(c);foreign=db.add(other,'prd',{'content':'其他项目'},'admin')
    assert c.post(root+'/work-items',json=task|{'source_ids':[foreign['id']]}).status_code==422
    approval(pid,draft['id'])
    updated=c.post(root+'/work-items',json=task|{'previous_id':saved.json()['id']});assert updated.status_code==200,updated.text
    assert updated.json()['data']['prd_id']==draft['id']
    assert db.record(saved.json()['id'],pid)['data']['prd_id']==prd['id']

def test_prd_uploads_are_versions_and_keep_review_state(client):
    c=client;pid=project(c);root='/api/projects/'+pid
    base=db.add(pid,'baseline',{},'admin');tone=db.add(pid,'product_tone',{'baseline_id':base['id'],'status':'confirmed'},'admin')
    need=db.add(pid,'need',{'title':'已确认需求','status':'confirmed','tone_id':tone['id']},'admin')
    plan=db.add(pid,'proposal',{'baseline_id':base['id'],'tone_id':tone['id'],'features':[{'need_ids':[need['id']]}]},'admin');db.add(pid,'selection',{'proposal_id':plan['id']},'admin')
    def upload(text):
        doc=Document();doc.add_paragraph(text);blob=io.BytesIO();doc.save(blob)
        r=c.post(root+'/prd/import',files={'file':('PRD.docx',blob.getvalue())});assert r.status_code==200,r.text
        return r.json()
    first=upload('第一版需求文档')
    save=c.post(root+'/prd',json={'content':'第一版需求文档','candidate_id':first['id'],'note':'核对导入内容'});assert save.status_code==200,save.text
    approval(pid,save.json()['id'])
    second=upload('第二版需求文档')
    assert second['data']['asset_id']==first['data']['asset_id']
    assert second['data']['previous_upload_id']==first['id'] and second['data']['file_version']==2
    files=c.get(root+'/prd/files').json();assert [r['review_status'] for r in files]==['已批准','待合并']
    assert all(r['file_id'] and r['author']=='admin' for r in files)
    save2=c.post(root+'/prd',json={'content':'第二版需求文档','candidate_id':second['id'],'base_id':save.json()['id'],'note':'更新文档'});assert save2.status_code==200,save2.text
    assert save2.json()['data']['version']==2 and save2.json()['data']['document_id']==save.json()['data']['document_id']
