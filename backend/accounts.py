"""Administrator controlled roles, product lines, and object grants."""
from typing import Literal
from fastapi import Depends, HTTPException
from pydantic import Field
from . import db, schemas as s

BusinessRole=Literal['product','sales','marketing','engineering','support','test','release','contractor']
ProductLine=Literal['PA','PBX']
APPROVALS={'scope_approval','technical_feasibility','prd_approval','verification','release_approval',
           'test_handoff_review','test_conclusion','release_review','formal_release'}

def designated(project_id,decision,user_id):
    with db.connect() as c:
        reviewers={row['user_id'] for row in c.execute('SELECT user_id FROM project_approvers WHERE project_id=? AND decision=?',(project_id,decision))}
    if reviewers and user_id not in reviewers:raise HTTPException(403,'此项目已指定其他审核或发布人员')

class AccountConfig(s.Strict):
    role:BusinessRole='sales'  # accepts the previous single-role API
    roles:list[BusinessRole]=Field(default_factory=list,max_length=8)
    product_lines:list[ProductLine]=Field(default_factory=list,max_length=2)
    project_ids:list[str]=Field(default_factory=list,max_length=500)
    product_ids:list[str]=Field(default_factory=list,max_length=500)
    active:bool=True
    password:str=Field(default='',max_length=200)
class AccountCreate(AccountConfig):
    name:str=Field(min_length=2,max_length=80)

def register(app,user,password_hash):
    def admin(u=Depends(user)):
        if u.get('account_role')!='admin':raise HTTPException(403,'仅管理员可配置账户')
        return u
    def save(c,uid,b,u,is_admin=False):
        if b.password and len(b.password)<8:raise ValueError('新密码至少 8 位')
        if is_admin and uid==u['id'] and not b.active:raise ValueError('不能停用当前管理员账户')
        roles=list(dict.fromkeys(b.roles or [b.role]));lines=set(b.product_lines)
        for pid in b.project_ids:
            row=c.execute('SELECT product_line FROM projects WHERE id=?',(pid,)).fetchone()
            if not row or row['product_line'] not in lines:raise ValueError('项目未归类或不在账户获授权产品线内')
        for product_id in b.product_ids:
            row=c.execute('SELECT line FROM products WHERE id=?',(product_id,)).fetchone()
            if not row or row['line'] not in lines:raise ValueError('产品不在账户获授权产品线内')
        primary='admin' if is_admin else roles[0]
        c.execute('INSERT INTO account_settings VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET role=excluded.role,active=excluded.active',(uid,primary,int(b.active)))
        c.execute('DELETE FROM account_roles WHERE user_id=?',(uid,))
        c.executemany('INSERT INTO account_roles VALUES(?,?)',[(uid,role) for role in roles])
        c.execute('DELETE FROM line_grants WHERE user_id=?',(uid,))
        c.executemany('INSERT INTO line_grants VALUES(?,?)',[(uid,line) for line in lines])
        c.execute('DELETE FROM project_role_grants WHERE user_id=?',(uid,))
        c.execute("DELETE FROM members WHERE user_id=? AND role<>'owner'",(uid,))
        for pid in set(b.project_ids):
            c.execute('INSERT INTO members VALUES(?,?,?) ON CONFLICT(project_id,user_id) DO NOTHING',(pid,uid,primary))
            c.executemany('INSERT INTO project_role_grants VALUES(?,?,?)',[(pid,uid,role) for role in roles])
        c.execute("DELETE FROM product_members WHERE user_id=? AND role<>'owner'",(uid,))
        c.executemany('INSERT INTO product_members VALUES(?,?,?) ON CONFLICT(product_id,user_id) DO NOTHING',[(product_id,uid,'member') for product_id in set(b.product_ids)])
        if b.password:c.execute('UPDATE users SET password=? WHERE id=?',(password_hash(b.password),uid))
        c.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
        c.execute('INSERT INTO admin_audit VALUES(?,?,?,?,?)',(db.uid(),u['name'],'配置账户权限',uid,db.now()))
        return {'id':uid}
    @app.get('/api/admin/accounts')
    def listing(u=Depends(admin)):
        with db.connect() as c:
            accounts=[dict(r) for r in c.execute("SELECT u.id,u.name,COALESCE(a.role,'member') role,COALESCE(a.active,1) active FROM users u LEFT JOIN account_settings a ON a.user_id=u.id")]
            for account in accounts:
                uid=account['id']
                account['roles']=[r['role'] for r in c.execute('SELECT role FROM account_roles WHERE user_id=?',(uid,))]
                account['product_lines']=[r['line'] for r in c.execute('SELECT line FROM line_grants WHERE user_id=?',(uid,))]
                account['project_ids']=[r['project_id'] for r in c.execute('SELECT project_id FROM members WHERE user_id=?',(uid,))]
                account['product_ids']=[r['product_id'] for r in c.execute('SELECT product_id FROM product_members WHERE user_id=?',(uid,))]
            projects=[dict(r) for r in c.execute('SELECT id,name,product_line FROM projects WHERE product_line IS NOT NULL')]
            products=[dict(r) for r in c.execute('SELECT id,name,line FROM products')]
            unclassified=[dict(r) for r in c.execute('SELECT id,name FROM projects WHERE product_line IS NULL')]
            return {'accounts':accounts,'projects':projects,'products':products,'unclassified_projects':unclassified}

    class ReviewerConfig(s.Strict):
        decision:str
        user_ids:list[str]=Field(default_factory=list,max_length=30)

    @app.get('/api/admin/projects/{pid}/approvers')
    def approvers(pid:str,u=Depends(admin)):
        with db.connect() as c:
            if not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone():raise HTTPException(404,'项目不存在')
            return {decision:[r['user_id'] for r in c.execute('SELECT user_id FROM project_approvers WHERE project_id=? AND decision=?',(pid,decision))] for decision in sorted(APPROVALS)}

    @app.post('/api/admin/projects/{pid}/approvers')
    def save_approvers(pid:str,b:ReviewerConfig,u=Depends(admin)):
        if b.decision not in APPROVALS:raise ValueError('未知审批类型')
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            project=c.execute('SELECT product_line FROM projects WHERE id=?',(pid,)).fetchone()
            if not project:raise HTTPException(404,'项目不存在')
            for user_id in b.user_ids:
                if not c.execute('''SELECT 1 FROM members m JOIN line_grants g ON g.user_id=m.user_id AND g.line=?
                    WHERE m.project_id=? AND m.user_id=?''',(project['product_line'],pid,user_id)).fetchone():
                    raise ValueError('审批人须是获授权的项目成员')
            c.execute('DELETE FROM project_approvers WHERE project_id=? AND decision=?',(pid,b.decision))
            c.executemany('INSERT INTO project_approvers VALUES(?,?,?)',[(pid,b.decision,user_id) for user_id in dict.fromkeys(b.user_ids)])
            c.execute('INSERT INTO admin_audit VALUES(?,?,?,?,?)',(db.uid(),u['name'],'配置项目审批人',pid,db.now()))
        return {'project_id':pid,'decision':b.decision,'user_ids':b.user_ids}
    @app.post('/api/admin/accounts')
    def create(b:AccountCreate,u=Depends(admin)):
        if len(b.password)<8:raise ValueError('初始密码至少 8 位')
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT id FROM users WHERE name=?',(b.name,)).fetchone():raise HTTPException(409,'账户已存在')
            uid=db.uid();c.execute('INSERT INTO users VALUES(?,?,?)',(uid,b.name,password_hash(b.password)))
            return save(c,uid,b,u)
    @app.post('/api/admin/accounts/{uid}')
    def update(uid:str,b:AccountConfig,u=Depends(admin)):
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT role FROM account_settings WHERE user_id=?',(uid,)).fetchone()
            if not row:raise HTTPException(404,'账户不存在')
            return save(c,uid,b,u,is_admin=row['role']=='admin')
    @app.post('/api/admin/projects/{pid}/classify')
    def classify(pid:str,b:dict,u=Depends(admin)):
        line=b.get('product_line');product_id=b.get('product_id') or None
        if line not in ('PA','PBX'):raise ValueError('请选择 PA 或 PBX 产品线')
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT product_line FROM projects WHERE id=?',(pid,)).fetchone()
            if not row:raise HTTPException(404,'项目不存在')
            if row['product_line'] and row['product_line']!=line:raise HTTPException(409,'已归类项目不能直接改到另一产品线')
            if product_id:
                product=c.execute('SELECT line FROM products WHERE id=?',(product_id,)).fetchone()
                if not product or product['line']!=line:raise ValueError('产品与项目产品线不一致')
            c.execute('UPDATE projects SET product_line=?,product_id=? WHERE id=?',(line,product_id,pid))
            c.execute('INSERT INTO admin_audit VALUES(?,?,?,?,?)',(db.uid(),u['name'],'归类旧项目：'+line,pid,db.now()))
        return {'project_id':pid,'product_line':line,'product_id':product_id,'status':'classified'}
