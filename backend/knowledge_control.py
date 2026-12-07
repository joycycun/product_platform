"""Independent human verification and AI permission for exact knowledge versions."""
import json
from typing import Literal
from fastapi import Depends, HTTPException
from pydantic import Field
from . import db, schemas as s

ROLES={'product','sales','marketing','engineering','support','test','release'}

class Review(s.Strict):
    status:Literal['pending','verified','expired','disabled']
    ai_allowed:bool=False
    allowed_roles:list[str]=Field(default_factory=list,max_length=7)
    owner:str=Field(min_length=1,max_length=120)
    reason:str=Field(min_length=2,max_length=2000)

def latest(source_id):
    with db.connect() as c:
        row=c.execute('SELECT * FROM knowledge_reviews WHERE source_id=? ORDER BY rowid DESC LIMIT 1',(source_id,)).fetchone()
    return dict(row)|{'allowed_roles':json.loads(row['allowed_roles']),'ai_allowed':bool(row['ai_allowed'])} if row else None

def ai_permitted(source_id,roles):
    review=latest(source_id)
    return bool(review and review['status']=='verified' and review['ai_allowed'] and set(review['allowed_roles'])&set(roles))

def visible(source_id,roles):
    review=latest(source_id)
    if not review:return True
    if set(roles)&{'product','engineering'}:
        return True  # Source custodians can inspect and restore exact versions.
    if review['status'] in ('expired','disabled'):
        return False
    return bool(set(review['allowed_roles'])&set(roles))

def affected_references(source_id,u):
    """Show authorized project records that explicitly cite this exact source version."""
    with db.connect() as c:
        rows=c.execute('''SELECT r.id,r.project_id,r.kind,r.data,p.name project_name FROM records r
            JOIN projects p ON p.id=r.project_id JOIN members m ON m.project_id=p.id
            WHERE m.user_id=? AND p.product_line=? ORDER BY r.rowid DESC''',(u['id'],u['line_scope'])).fetchall()
    result=[]
    for row in rows:
        data=json.loads(row['data'])
        cited=source_id in (data.get('source_record_id'),data.get('catalog_id'),data.get('source_id'),data.get('source_file_id'),data.get('document_id'))
        cited=cited or source_id in data.get('source_ids',[])
        if cited:
            result.append({'record_id':row['id'],'project_id':row['project_id'],'project_name':row['project_name'],
                           'kind':row['kind'],'title':data.get('title') or data.get('name') or row['kind']})
    return result[:100]

def register(app,user,access,product_access):
    def source(source_id,u):
        with db.connect() as c:
            project=c.execute("SELECT project_id,kind FROM records WHERE id=? AND kind IN ('knowledge','product_catalog')",(source_id,)).fetchone()
            product=c.execute('SELECT product_id FROM product_catalogs WHERE id=?',(source_id,)).fetchone()
            document=c.execute('SELECT scope_type,scope_id FROM company_documents WHERE id=?',(source_id,)).fetchone()
        if project:
            access(project['project_id'],u)
            return {'project_id':project['project_id'],'kind':project['kind']}
        if product:
            product_access(product['product_id'],u)
            return {'product_id':product['product_id'],'kind':'product_catalog'}
        if document:
            if document['scope_type']=='project':
                access(document['scope_id'],u)
                return {'project_id':document['scope_id'],'kind':'company_document'}
            product_access(document['scope_id'],u)
            return {'product_id':document['scope_id'],'kind':'company_document'}
        raise HTTPException(404,'资料版本不存在或无权访问')

    @app.get('/api/knowledge/{source_id}/controls')
    def get_control(source_id:str,u=Depends(user)):
        source(source_id,u)
        history=[]
        with db.connect() as c:
            for row in c.execute('SELECT * FROM knowledge_reviews WHERE source_id=? ORDER BY rowid DESC',(source_id,)):
                history.append(dict(row)|{'allowed_roles':json.loads(row['allowed_roles']),'ai_allowed':bool(row['ai_allowed'])})
        return {'source_id':source_id,'current':history[0] if history else {'status':'pending','ai_allowed':False,'allowed_roles':[],
                'owner':'','reason':'新资料待人工核对'},'history':history,'affected_references':affected_references(source_id,u)}

    @app.post('/api/knowledge/{source_id}/controls')
    def save_control(source_id:str,b:Review,u=Depends(user)):
        target=source(source_id,u)
        if target.get('project_id'):
            access(target['project_id'],u,roles=['owner','product','engineering'])
        else:
            product_access(target['product_id'],u,write=True,roles=('product','engineering'))
        if not set(b.allowed_roles)<=ROLES:raise ValueError('资料查看角色无效')
        if b.ai_allowed and b.status!='verified':raise ValueError('仅已核对资料可允许 AI 使用')
        row={'id':db.uid(),'source_id':source_id,'status':b.status,'ai_allowed':int(b.ai_allowed),
             'allowed_roles':json.dumps(list(dict.fromkeys(b.allowed_roles))),'owner':b.owner,
             'reason':b.reason,'reviewer':u['name'],'created_at':db.now()}
        with db.connect() as c:
            c.execute('INSERT INTO knowledge_reviews VALUES(?,?,?,?,?,?,?,?,?)',tuple(row.values()))
        return row|{'allowed_roles':json.loads(row['allowed_roles']),'ai_allowed':bool(row['ai_allowed']),
                    'affected_references':affected_references(source_id,u)}
