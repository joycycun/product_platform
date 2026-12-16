"""Administrator-only, transactional deletion of a product and its owned data."""
import json
import os
import shutil
from pathlib import Path
from fastapi import Depends, HTTPException
from . import db, schemas as s

class Confirmation(s.Strict):
    confirm_name:str

def register(app,user,product_access):
    def authorize(pid,u):
        if u.get('account_role')!='admin':raise HTTPException(403,'仅管理员可删除整个产品档案')
        return product_access(pid,u)

    def scope(c,pid):
        projects=[r['id'] for r in c.execute('SELECT id FROM projects WHERE product_id=?',(pid,))]
        clauses=[("scope_type='product' AND scope_id=?",[pid])]+[("scope_type='project' AND scope_id=?",[p]) for p in projects]
        docs=[]
        for clause,args in clauses:docs.extend(c.execute('SELECT * FROM company_documents WHERE '+clause,args).fetchall())
        files=list(c.execute('SELECT path FROM product_files WHERE product_id=?',(pid,)))
        for p in projects:files.extend(c.execute('SELECT path FROM files WHERE project_id=?',(p,)).fetchall())
        return projects,clauses,docs,files

    @app.get('/api/products/{pid}/deletion-preview')
    def preview(pid:str,u=Depends(user)):
        product=authorize(pid,u)
        with db.connect() as c:
            projects,_,docs,files=scope(c,pid)
            return {'name':product['name'],'projects':len(projects),'files':len(files),'documents':len(docs),
                    'versions':c.execute('SELECT count(*) FROM release_versions WHERE product_id=?',(pid,)).fetchone()[0]}

    @app.delete('/api/products/{pid}')
    def delete(pid:str,b:Confirmation,u=Depends(user)):
        product=authorize(pid,u)
        if b.confirm_name!=product['name']:raise ValueError('请输入完整产品名称确认删除')
        staging=db.ROOT/('.delete-product-'+db.uid());moved=[]
        try:
            with db.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                projects,clauses,docs,files=scope(c,pid)
                if c.execute("SELECT 1 FROM product_jobs WHERE product_id=? AND status IN ('queued','running')",(pid,)).fetchone() or any(c.execute("SELECT 1 FROM jobs WHERE project_id=? AND status IN ('queued','running')",(p,)).fetchone() for p in projects):
                    raise HTTPException(409,'产品资料仍在处理，请等待任务结束后删除')
                ids={r['id'] for r in docs}
                models={r['model_id'] for r in docs}
                for clause,args in clauses:
                    for table in ('company_notes','company_components'):
                        models.update(r['model_id'] for r in c.execute('SELECT model_id FROM '+table+' WHERE '+clause,args))
                models.update(r['id'] for r in c.execute("SELECT id FROM company_models WHERE line=? AND model_key=lower(replace(?,' ',''))",(product['line'],product['model'])))
                # Other products' project history must never be silently destroyed.
                for r in c.execute('SELECT project_id,data FROM records'):
                    if r['project_id'] in projects:continue
                    d=json.loads(r['data'])
                    if d.get('source_product_id')==pid or d.get('product_id')==pid or d.get('source_project_id') in projects or d.get('document_id') in ids:
                        raise HTTPException(409,'其他项目仍引用此产品资料，请先处理引用后再删除')
                paths={r['path'] for r in [*files,*docs] if r['path']}
                for path in paths:
                    stored=Path(path);original=(stored if stored.is_absolute() else db.ROOT/stored).resolve()
                    if not original.is_relative_to(db.FILES.resolve()):raise ValueError('文件路径超出存储目录，无法安全删除')
                    if original.exists():
                        staging.mkdir(exist_ok=True);target=staging/db.uid();os.replace(original,target);moved.append((original,target))
                sources=ids|{r['id'] for r in c.execute('SELECT id FROM product_files WHERE product_id=?',(pid,))}|{r['id'] for r in c.execute('SELECT id FROM product_catalogs WHERE product_id=?',(pid,))}
                for p in projects:sources.update(r['id'] for r in c.execute('SELECT id FROM records WHERE project_id=?',(p,)))
                for source in sources:c.execute('DELETE FROM knowledge_reviews WHERE source_id=?',(source,))
                for did in ids:c.execute('DELETE FROM company_facts WHERE document_id=?',(did,))
                for clause,args in clauses:
                    for table in ('company_documents','company_notes','company_components'):c.execute('DELETE FROM '+table+' WHERE '+clause,args)
                for p in projects:
                    for table in ('jobs','events','matches','files','record_archives','records','members','project_role_grants','stage_events','translation_cache','project_approvers'):
                        c.execute('DELETE FROM '+table+' WHERE project_id=?',(p,))
                c.execute('DELETE FROM projects WHERE product_id=?',(pid,))
                for table in ('release_versions','product_files','product_feedback','product_catalogs','product_jobs','product_file_reviews','product_translation_cache','product_work_items','product_members'):
                    c.execute('DELETE FROM '+table+' WHERE product_id=?',(pid,))
                c.execute('DELETE FROM products WHERE id=?',(pid,))
                for model_id in models:c.execute("""DELETE FROM company_models WHERE id=? AND id NOT IN (SELECT model_id FROM company_documents)
                    AND id NOT IN (SELECT model_id FROM company_notes) AND id NOT IN (SELECT model_id FROM company_components)
                    AND NOT EXISTS(SELECT 1 FROM products p WHERE p.line=company_models.line AND lower(replace(p.model,' ',''))=company_models.model_key)""",(model_id,))
                c.execute('INSERT INTO admin_audit VALUES(?,?,?,?,?)',(db.uid(),u['name'],'删除产品档案及关联项目',pid,db.now()))
        except Exception:
            for original,target in reversed(moved):os.replace(target,original)
            if staging.exists():staging.rmdir()
            raise
        if staging.exists():shutil.rmtree(staging)
        return {'status':'deleted','deleted_product_id':pid,'deleted_project_ids':projects}
