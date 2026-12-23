"""One company knowledge card per authorized product model, with versioned evidence."""
import unicodedata
import hashlib, io, json, re, shutil
from pathlib import Path
from fastapi import Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import Field
from typing import Literal
from . import db, schemas as s, file_assets, adapters, catalog, knowledge_control

def model_key(name,model):
    value=(model or name).casefold().strip()
    return re.sub(r'[^\w\u3400-\u9fff]+','',value) or 'unknown'

def model_row(c,line,name,model):
    key=model_key(name,model)
    row=c.execute('SELECT * FROM company_models WHERE line=? AND model_key=?',(line,key)).fetchone()
    if row:return dict(row)
    item={'id':db.uid(),'line':line,'model_key':key,'name':name.strip(),'model':model.strip(),'created_at':db.now()}
    c.execute('INSERT INTO company_models VALUES(?,?,?,?,?,?)',tuple(item.values()))
    return item

def component_key(name, model):
    def normalize(value):
        return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())
    return normalize(name), normalize(model)


def component_removed(c, cid):
    return bool(cid and c.execute('SELECT 1 FROM removed_components WHERE component_id=?',(cid,)).fetchone())


def component_row(c,model_id,scope_type,scope_id,name,model,info=''):
    if not c.in_transaction:c.execute('BEGIN IMMEDIATE')
    rows=c.execute('SELECT * FROM company_components WHERE model_id=? AND scope_type=? AND scope_id=?',(model_id,scope_type,scope_id)).fetchall()
    key=component_key(name,model)
    for row in rows:
        if component_key(row['name'],row['model'])==key:return dict(row)
    item={'id':db.uid(),'model_id':model_id,'scope_type':scope_type,'scope_id':scope_id,
          'name':name.strip(),'model':model.strip(),'info':info.strip(),'created_at':db.now()}
    c.execute('INSERT INTO company_components VALUES(?,?,?,?,?,?,?,?)',tuple(item.values()))
    return item

def document_row(c,model_id,component_id,scope_type,scope_id,source_type,source_id,title,version,filename,path,mime,author='',previous_id=''):
    row=c.execute('SELECT * FROM company_documents WHERE model_id=? AND source_type=? AND source_id=?',(model_id,source_type,source_id)).fetchone()
    if row:return dict(row)
    item={'id':db.uid(),'model_id':model_id,'component_id':component_id,'scope_type':scope_type,'scope_id':scope_id,
          'source_type':source_type,'source_id':source_id,'title':title,'version':str(version or '1'),
          'filename':filename or title,'path':path or '', 'mime':mime or 'application/octet-stream',
          'previous_id':previous_id,'created_at':db.now(),'author':author or '历史资料'}
    c.execute('INSERT INTO company_documents VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',tuple(item.values()))
    return item

def quote_page(quote,pages):
    if not quote:return None
    return next((page for page,text in pages if quote in text),None)

def pages_for_file(path,ext):
    try:
        stored=Path(path)
        if not stored.is_absolute():stored=db.ROOT/stored
        if stored.is_file():return file_assets.extract_pages(ext,stored.read_bytes())
    except (OSError,ValueError):pass
    return []

def store_catalog_facts(c,document,product,pages,scope_type,scope_id):
    if c.execute('SELECT 1 FROM company_facts WHERE document_id=? LIMIT 1',(document['id'],)).fetchone():return
    facts=[(None,'product','产品依据',product['quote'],product['quote'])]
    for part in product.get('components',[]):
        component=component_row(c,document['model_id'],scope_type,scope_id,part['name'],part.get('model',''))
        facts.append((component['id'],'component','部件依据',part['quote'],part['quote']))
        for attribute in part.get('attributes',[]):
            facts.append((component['id'],attribute['kind'],attribute['name'],attribute['value'],attribute['quote']))
    for component_id,kind,name,value,quote in facts:
        c.execute('INSERT INTO company_facts VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                  (db.uid(),document['id'],component_id,kind,name,value,quote,quote_page(quote,pages),'pending','',db.now()))

def sync_legacy(c):
    """Idempotent association; original rows and files remain in their existing tables."""
    for product in c.execute('SELECT * FROM products WHERE line IN (\'PA\',\'PBX\')').fetchall():
        if not product['model'].strip():continue
        model=model_row(c,product['line'],product['name'],product['model'])
        if product['target_scenario'] and not c.execute("SELECT 1 FROM company_notes WHERE model_id=? AND scope_type='product' AND scope_id=?",(model['id'],product['id'])).fetchone():
            c.execute('INSERT INTO company_notes VALUES(?,?,?,?,?,?,?,?)',
                      (db.uid(),model['id'],None,'product',product['id'],product['target_scenario'],product['created_at'],product['owner']))
        for file in c.execute('SELECT * FROM product_files WHERE product_id=?',(product['id'],)).fetchall():
            document_row(c,model['id'],None,'product',product['id'],'product_file',file['id'],file['category'],
                         file['file_version'],file['name'],file['path'],file['mime'],file['uploader'],file['previous_id'] or '')
    for row in c.execute('''SELECT pc.*,p.line,p.name archive_name,p.model archive_model,pf.name filename,pf.path,pf.mime
        FROM product_catalogs pc JOIN products p ON p.id=pc.product_id
        LEFT JOIN product_files pf ON pf.id=pc.source_file_id''').fetchall():
        data=json.loads(row['data'])
        for product in data.get('products',[]):
            model=model_row(c,row['line'],product['name'],product.get('model',''))
            existing=c.execute("SELECT * FROM company_documents WHERE model_id=? AND source_type='product_file' AND source_id=?",(model['id'],row['source_file_id'])).fetchone()
            document=dict(existing) if existing else document_row(c,model['id'],None,'product',row['product_id'],'legacy_product_catalog',row['id'],
                data.get('source_title') or row['filename'] or '历史产品资料','1',row['filename'] or '',row['path'] or '',row['mime'] or '', '历史解析')
            pages=pages_for_file(document['path'],Path(document['filename']).suffix.lower())
            store_catalog_facts(c,document,product,pages,'product',row['product_id'])
    for row in c.execute('''SELECT r.*,p.product_line FROM records r JOIN projects p ON p.id=r.project_id
        WHERE r.kind='product_catalog' AND p.product_line IN ('PA','PBX')''').fetchall():
        data=json.loads(row['data']);upload_id=data.get('upload_id','')
        file=c.execute('SELECT * FROM files WHERE project_id=? AND record_id=? ORDER BY rowid DESC LIMIT 1',(row['project_id'],upload_id)).fetchone() if upload_id else None
        for product in data.get('products',[]):
            model=model_row(c,row['product_line'],product['name'],product.get('model',''))
            document=document_row(c,model['id'],None,'project',row['project_id'],'legacy_project_catalog',row['id'],
                data.get('source_title') or '历史项目产品资料',data.get('source_version','1'),
                file['name'] if file else '',file['path'] if file else '',file['mime'] if file else '',row['author'])
            pages=pages_for_file(document['path'],Path(document['filename']).suffix.lower())
            store_catalog_facts(c,document,product,pages,'project',row['project_id'])

def visible_scope(scope_type,scope_id,u,access,product_access,write=False):
    if set(u['roles'])=={'contractor'}:return False
    try:
        if scope_type=='project':access(scope_id,u,write=write,roles=['owner','product','engineering'] if write else None)
        elif scope_type=='product':product_access(scope_id,u,write=write,roles=('product','engineering') if write else None)
        else:return False
        return True
    except (HTTPException,ValueError):return False

def visible_model(c,row,u,access,product_access):
    scopes={(r['scope_type'],r['scope_id']) for r in c.execute('SELECT scope_type,scope_id FROM company_documents WHERE model_id=?',(row['id'],))}
    scopes.update((r['scope_type'],r['scope_id']) for r in c.execute('SELECT scope_type,scope_id FROM company_notes WHERE model_id=?',(row['id'],)))
    scopes.update((r['scope_type'],r['scope_id']) for r in c.execute('SELECT scope_type,scope_id FROM company_components WHERE model_id=?',(row['id'],)))
    for product in c.execute('SELECT id,name,model FROM products WHERE line=?',(row['line'],)):
        if product['model'].strip() and model_key(product['name'],product['model'])==row['model_key']:scopes.add(('product',product['id']))
    return any(visible_scope(kind,sid,u,access,product_access) for kind,sid in scopes)

def detail_data(c,model,u,access,product_access):
    docs=[];components=[];notes=[];groups={}
    removed={r[0] for r in c.execute('SELECT component_id FROM removed_components JOIN company_components ON id=component_id WHERE model_id=?',(model['id'],))}
    for r in c.execute('SELECT * FROM company_documents WHERE model_id=? ORDER BY rowid DESC',(model['id'],)):
        if not visible_scope(r['scope_type'],r['scope_id'],u,access,product_access) or not knowledge_control.visible(r['id'],u['roles']):continue
        if r['component_id'] in removed:continue
        doc=dict(r);review=knowledge_control.latest(r['id'])
        doc['control']=review or {'status':'pending','ai_allowed':False,'allowed_roles':[]}
        doc['can_summarize']=knowledge_control.ai_permitted(r['id'],u['roles'])
        doc['can_write']=visible_scope(r['scope_type'],r['scope_id'],u,access,product_access,True)
        doc['download_url']='/api/company-documents/'+r['id'] if r['path'] else ''
        doc['facts']=[dict(f) for f in c.execute('SELECT * FROM company_facts WHERE document_id=? ORDER BY rowid',(r['id'],)) if f['component_id'] not in removed]
        docs.append(doc)
    for r in c.execute('SELECT * FROM company_components WHERE model_id=? ORDER BY rowid',(model['id'],)):
        if visible_scope(r['scope_type'],r['scope_id'],u,access,product_access):
            if r['id'] in removed:continue
            key=component_key(r['name'],r['model'])
            if key not in groups:groups[key]=dict(r)|{'source_ids':[r['id']],
                'can_write':visible_scope(r['scope_type'],r['scope_id'],u,access,product_access,True)}
            else:groups[key]['source_ids'].append(r['id'])
            writable=visible_scope(r['scope_type'],r['scope_id'],u,access,product_access,True)
            groups[key]['can_delete']=groups[key].get('can_delete',True) and u.get('account_role')=='admin' and writable
    components=list(groups.values())
    for r in c.execute('SELECT * FROM company_notes WHERE model_id=? ORDER BY rowid DESC',(model['id'],)):
        if r['component_id'] not in removed and visible_scope(r['scope_type'],r['scope_id'],u,access,product_access):notes.append(dict(r))
    product_links=[]
    for product in c.execute('SELECT id,name,model FROM products WHERE line=?',(model['line'],)):
        if product['model'].strip() and model_key(product['name'],product['model'])==model['model_key'] and visible_scope('product',product['id'],u,access,product_access):
            product_links.append(dict(product))
    return dict(model)|{'documents':docs,'components':components,'notes':notes,'product_links':product_links,
                        'summary':next((n['summary'] for n in notes if not n['component_id']),''),
                        'verified_fact_count':sum(1 for d in docs for f in d['facts'] if f['status']=='verified')}

def authorized_catalogs(u,access,product_access):
    """Only individually verified facts from verified, AI permitted exact file versions."""
    line=u['line_scope'];result=[]
    with db.connect() as c:
        sync_legacy(c)
        for model in c.execute('SELECT * FROM company_models WHERE line=?',(line,)):
            detail=detail_data(c,model,u,access,product_access)
            for doc in detail['documents']:
                if not knowledge_control.ai_permitted(doc['id'],u['roles']):continue
                product={'name':model['name'],'model':model['model'],'quote':'已核对资料','components':[]}
                for part in detail['components']:
                    facts=[f for f in doc['facts'] if f['component_id'] in part['source_ids'] and f['status']=='verified']
                    if not facts:continue
                    base=next((f for f in facts if f['kind']=='component'),None)
                    attrs=[{'kind':f['kind'],'name':f['name'],'value':f['value'],'quote':f['quote']} for f in facts if f['kind'] in ('specification','performance')]
                    product['components'].append({'name':part['name'],'model':part['model'],'quote':base['quote'] if base else facts[0]['quote'],'attributes':attrs})
                if product['components']:
                    result.append({'id':doc['id'],'project_id':doc['scope_id'] if doc['scope_type']=='project' else '',
                                   'product_id':doc['scope_id'] if doc['scope_type']=='product' else '',
                                   'data':{'products':[product],'source_id':doc['id'],'source_title':doc['title'],'source_version':doc['version']}})
    return result

def approved_facts(u,access,product_access,q='',for_ai=False):
    """Human search needs verification; model use additionally needs AI consent."""
    line=u['line_scope'];result=[];needle=q.strip().casefold()
    with db.connect() as c:
        sync_legacy(c)
        for model in c.execute('SELECT * FROM company_models WHERE line=? ORDER BY rowid DESC',(line,)):
            if not visible_model(c,model,u,access,product_access):continue
            detail=detail_data(c,model,u,access,product_access)
            parts={part_id:part for part in detail['components'] for part_id in part['source_ids']}
            for doc in detail['documents']:
                review=doc['control']
                if review['status']!='verified' or not set(review['allowed_roles'])&set(u['roles']):continue
                if for_ai and not review['ai_allowed']:continue
                facts=[]
                for fact in doc['facts']:
                    if fact['status']!='verified':continue
                    part=parts.get(fact['component_id'])
                    haystack=' '.join(str(value or '') for value in (model['name'],model['model'],part['name'] if part else '',
                        part['model'] if part else '',doc['title'],fact['name'],fact['value'],fact['quote'])).casefold()
                    if needle and needle not in haystack:continue
                    facts.append({'id':fact['id'],'kind':fact['kind'],'name':fact['name'],'value':fact['value'],
                        'quote':fact['quote'],'page':fact['page'],'component_id':fact['component_id'],
                        'component_name':part['name'] if part else '', 'component_model':part['model'] if part else ''})
                if facts:result.append({'model_id':model['id'],'product_name':model['name'],'product_model':model['model'],
                    'document_id':doc['id'],'document_title':doc['title'],'document_version':doc['version'],
                    'filename':doc['filename'],'download_url':doc['download_url'],'facts':facts})
                if len(result)>=100:return result
    return result

class ModelCreate(s.Strict):
    project_id:str
    name:str=Field(min_length=2,max_length=200)
    model:str=Field(min_length=1,max_length=120)
    summary:str=Field(default='',max_length=2000)
class ComponentCreate(s.Strict):
    project_id:str=''
    product_id:str=''
    name:str=Field(min_length=2,max_length=200)
    model:str=Field(default='',max_length=120)
    info:str=Field(default='',max_length=3000)
class PerformancePoint(s.Strict):
    text:str=Field(min_length=2,max_length=350)
    fact_ids:list[str]=Field(min_length=1)

class PerformanceSummary(s.Strict):
    points:list[PerformancePoint]=Field(min_length=1,max_length=10)

def summary_facts(did):
    with db.connect() as c:
        return [dict(row) for row in c.execute(
            "SELECT id,kind,name,value FROM company_facts WHERE document_id=? AND status='verified' AND (component_id IS NULL OR component_id NOT IN (SELECT component_id FROM removed_components)) ORDER BY id",(did,))]

class FactReview(s.Strict):
    status:Literal['pending','verified','rejected']
class ReferenceCreate(s.Strict):
    project_id:str
    document_id:str
    component_id:str=''
    conditions:str=Field(min_length=2,max_length=1000)

def register(app,user,access,product_access,require_line):
    def get_model(mid,u):
        with db.connect() as c:
            model=c.execute('SELECT * FROM company_models WHERE id=?',(mid,)).fetchone()
            if not model or model['line']!=require_line(u) or not visible_model(c,model,u,access,product_access):
                raise HTTPException(404,'产品型号不存在或无访问权限')
        return dict(model)
    def get_document(did,u,write=False):
        with db.connect() as c:row=c.execute('SELECT * FROM company_documents WHERE id=?',(did,)).fetchone()
        if not row or not visible_scope(row['scope_type'],row['scope_id'],u,access,product_access,write):
            raise HTTPException(404,'资料版本不存在或无访问权限')
        get_model(row['model_id'],u)
        if write:
            with db.connect() as c:
                if component_removed(c,row['component_id']):raise HTTPException(409,'部件已删除')
        if not write and not knowledge_control.visible(did,u['roles']):raise HTTPException(404,'资料版本不存在或无访问权限')
        return dict(row)

    @app.get('/api/company-directory')
    def list_models(q:str='',u=Depends(user)):
        line=require_line(u)
        with db.connect() as c:
            sync_legacy(c)
            models=[detail_data(c,row,u,access,product_access) for row in c.execute('SELECT * FROM company_models WHERE line=? ORDER BY rowid DESC',(line,))
                    if visible_model(c,row,u,access,product_access)]
        if q.strip():models=[m for m in models if q.casefold() in (m['name']+' '+m['model']+' '+m['summary']+' '+' '.join(x['name'] for x in m['components'])).casefold()]
        return [{k:m[k] for k in ('id','line','name','model','summary','verified_fact_count')}|{'component_count':len(m['components']),
                'document_count':len(m['documents']),'pending_count':sum(f['status']=='pending' for d in m['documents'] for f in d['facts'])} for m in models]

    @app.get('/api/company-directory-search')
    def search_directory(q:str='',u=Depends(user)):
        require_line(u)
        return approved_facts(u,access,product_access,q)

    @app.get('/api/company-directory/{mid}')
    def model_detail(mid:str,u=Depends(user)):
        model=get_model(mid,u)
        with db.connect() as c:return detail_data(c,model,u,access,product_access)

    @app.post('/api/company-directory')
    def create_model(b:ModelCreate,u=Depends(user)):
        access(b.project_id,u,roles=['owner','product','engineering'])
        with db.connect() as c:
            line=c.execute('SELECT product_line FROM projects WHERE id=?',(b.project_id,)).fetchone()['product_line']
            if line!=require_line(u):raise HTTPException(403,'产品线不符')
            model=model_row(c,line,b.name,b.model)
            if b.summary.strip():c.execute('INSERT INTO company_notes VALUES(?,?,?,?,?,?,?,?)',
                (db.uid(),model['id'],None,'project',b.project_id,b.summary.strip(),db.now(),u['name']))
            elif not c.execute("SELECT 1 FROM company_notes WHERE model_id=? AND scope_type='project' AND scope_id=?",(model['id'],b.project_id)).fetchone():
                c.execute('INSERT INTO company_notes VALUES(?,?,?,?,?,?,?,?)',(db.uid(),model['id'],None,'project',b.project_id,'',db.now(),u['name']))
        return model

    @app.post('/api/company-directory/{mid}/components')
    def save_component(mid:str,b:ComponentCreate,u=Depends(user)):
        model=get_model(mid,u)
        if bool(b.project_id)==bool(b.product_id):raise ValueError('请选择项目或产品档案归属')
        scope_type='project' if b.project_id else 'product';scope_id=b.project_id or b.product_id
        if not visible_scope(scope_type,scope_id,u,access,product_access,True):raise HTTPException(403,'无权修改该项目或产品')
        with db.connect() as c:
            line=(c.execute('SELECT product_line FROM projects WHERE id=?',(scope_id,)).fetchone()['product_line'] if b.project_id else
                  c.execute('SELECT line FROM products WHERE id=?',(scope_id,)).fetchone()['line'])
            if line!=model['line']:raise ValueError('部件与产品不在同一产品线')
            component=component_row(c,mid,scope_type,scope_id,b.name,b.model,b.info)
            if component_removed(c,component['id']):
                raise HTTPException(409,'部件已删除')
            if b.info.strip():
                existing = c.execute('SELECT 1 FROM company_notes WHERE component_id=? AND summary=?',
                                     (component['id'],b.info.strip())).fetchone()
                if not existing:
                    c.execute('INSERT INTO company_notes VALUES(?,?,?,?,?,?,?,?)',
                              (db.uid(),mid,component['id'],scope_type,scope_id,b.info.strip(),db.now(),u['name']))
        return component

    @app.delete('/api/company-directory/{mid}/components/{cid}')
    def delete_component(mid:str,cid:str,u=Depends(user)):
        if u['account_role']!='admin':raise HTTPException(403,'仅管理员可删除部件')
        model=get_model(mid,u)
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            parts=detail_data(c,model,u,access,product_access)['components']
            part=next((p for p in parts if cid in p['source_ids']),None)
            if not part:raise HTTPException(404,'部件不存在或无访问权限')
            if not part['can_delete']:raise HTTPException(403,'无权修改该项目或产品')
            c.executemany('INSERT INTO removed_components VALUES(?,?,?)',
                          [(source,u['name'],db.now()) for source in part['source_ids']])
        return {'id':cid}

    @app.get('/api/company-directory/{mid}/components/{cid}')
    def component_detail(mid:str,cid:str,u=Depends(user)):
        model=get_model(mid,u)
        with db.connect() as c:
            component=c.execute('SELECT * FROM company_components WHERE id=? AND model_id=?',(cid,mid)).fetchone()
            if not component or not visible_scope(component['scope_type'],component['scope_id'],u,access,product_access):raise HTTPException(404,'部件不存在或无访问权限')
            data=detail_data(c,model,u,access,product_access)
        group=next((g for g in data['components'] if cid in g['source_ids']),None)
        if not group:raise HTTPException(404,'部件不存在或无访问权限')
        return group|{'documents':[d for d in data['documents'] if d['component_id'] in group['source_ids']],
                      'notes':[n for n in data['notes'] if n['component_id'] in group['source_ids']]}

    @app.post('/api/company-directory/{mid}/documents')
    async def upload_document(mid:str,file:UploadFile=File(...),project_id:str=Form(''),product_id:str=Form(''),component_id:str=Form(''),previous_id:str=Form(''),u=Depends(user)):
        model=get_model(mid,u)
        if bool(project_id)==bool(product_id):raise ValueError('请选择项目或产品档案归属')
        scope_type='project' if project_id else 'product';scope_id=project_id or product_id
        if not visible_scope(scope_type,scope_id,u,access,product_access,True):raise HTTPException(403,'无权上传到该项目或产品')
        with db.connect() as c:
            line=(c.execute('SELECT product_line FROM projects WHERE id=?',(scope_id,)).fetchone()['product_line'] if project_id else
                  c.execute('SELECT line FROM products WHERE id=?',(scope_id,)).fetchone()['line'])
            if line!=model['line']:raise ValueError('资料与产品不在同一产品线')
            if component_id:
                part=c.execute('SELECT * FROM company_components WHERE id=? AND model_id=?',(component_id,mid)).fetchone()
                if not part or not visible_scope(part['scope_type'],part['scope_id'],u,access,product_access):raise ValueError('部件不存在或无权访问')
                if part['scope_type']!=scope_type or part['scope_id']!=scope_id:
                    component_id=component_row(c,mid,scope_type,scope_id,part['name'],part['model'])['id']
            previous=c.execute('SELECT * FROM company_documents WHERE id=? AND model_id=?',(previous_id,mid)).fetchone() if previous_id else None
            if previous_id and not previous:raise ValueError('所选资料旧版本不存在')
            if previous and (previous['component_id'] or '')!=component_id:raise ValueError('文件新版本必须属于同一产品或部件')
            if previous and not visible_scope(previous['scope_type'],previous['scope_id'],u,access,product_access):raise ValueError('无权更新资料版本')
        name=file_assets.safe_name(file.filename);ext=Path(name).suffix.lower()
        if ext not in ('.pdf','.docx','.txt','.md','.json'):raise ValueError('Datasheet 仅支持 PDF、DOCX、TXT、Markdown、JSON')
        blob=await file.read(20_000_001)
        if not blob or len(blob)>20_000_000:raise ValueError('文件不能为空且最大 20 MB')
        pages=file_assets.extract_pages(ext,blob)
        if not pages:raise ValueError('文件没有可解析文字；扫描版请上传文字版')
        folder=db.FILES/db.uid();folder.mkdir();path=folder/name
        try:
            path.write_bytes(blob)
            with db.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                if component_removed(c,component_id):raise HTTPException(409,'部件已删除')
                current=c.execute('SELECT id FROM company_documents WHERE previous_id=?',(previous_id,)).fetchone() if previous_id else None
                if current:raise HTTPException(409,'文件已有更新版本，请刷新页面')
                version=str(int(previous['version'])+1) if previous and previous['version'].isdigit() else '1'
                doc=document_row(c,mid,component_id or None,scope_type,scope_id,'upload',db.uid(),name,version,name,
                                 str(path.relative_to(db.ROOT)),file_assets.mime_for(ext),u['name'],previous_id)
        except Exception:
            shutil.rmtree(folder,ignore_errors=True);raise
        response={'document':doc}
        if adapters.config()['model']=='ready' and adapters.config()['model_data_allowed']:
            response['next_job']=queue_extraction(doc,model,u,access,product_access)
        return response

    def queue_extraction(doc,model,u,access,product_access):
        from . import main
        if adapters.config()['model']!='ready' or not adapters.config()['model_data_allowed']:
            raise ValueError('文件解析需要已授权的模型服务')
        actor=u['id'];roles=u['roles'];scope=doc['scope_id']
        def run():
            with db.connect() as c:
                source=c.execute('SELECT * FROM company_documents WHERE id=?',(doc['id'],)).fetchone()
            if not source or not visible_scope(source['scope_type'],scope,{'id':actor,'roles':roles,'line_scope':model['line']},access,product_access):
                raise ValueError('资料解析权限已撤销')
            pages=pages_for_file(source['path'],Path(source['filename']).suffix.lower())
            if not pages:raise ValueError('文件正文不可读取')
            text='\n'.join(t for _,t in pages)[:60000]
            target={'product_name':model['name'],'product_model':model['model'],
                    'component_id':source['component_id'] or '', 'source_text':text}
            extracted=adapters.model_json('从目标产品或部件 Datasheet 逐项提取明确写出的产品说明、部件、规格和性能。'
                '每项必须附文件中的逐字 quote；不要推断未写明的参数。输出 facts；kind 只用 product、component、specification、performance。'
                'name 为项目名称，value 为原文可核实信息。部件资料只针对指定部件，不创建其他产品。',target,DocumentExtraction)
            saved=[]
            with db.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                for fact in extracted['facts']:
                    quote=fact['quote'];page=quote_page(quote,pages)
                    if page is None and quote not in text:raise ValueError('模型引句不在资料原文中')
                    component_id=source['component_id']
                    if not component_id and fact.get('component_name'):
                        component_id=component_row(c,model['id'],source['scope_type'],scope,fact['component_name'],fact.get('component_model',''))['id']
                    if fact['kind']=='component' and not component_id:raise ValueError('部件项须指明所属部件')
                    item=(db.uid(),source['id'],component_id,fact['kind'],fact['name'],fact['value'],quote,page,'pending','',db.now())
                    if not c.execute('SELECT 1 FROM company_facts WHERE document_id=? AND kind=? AND name=? AND value=? AND quote=?',
                                     (source['id'],fact['kind'],fact['name'],fact['value'],quote)).fetchone():
                        c.execute('INSERT INTO company_facts VALUES(?,?,?,?,?,?,?,?,?,?,?)',item);saved.append(item[0])
            return {'document_id':doc['id'],'fact_ids':saved,'status':'pending_verification'}
        if doc['scope_type']=='project':
            return main.submit(scope,'解析产品 Datasheet',{'document_id':doc['id'],'model_id':model['id']},run,actor,roles)
        jid=db.uid()
        with db.connect() as c:c.execute('INSERT INTO product_jobs VALUES(?,?,?,?,?,?,?,?)',(jid,scope,'解析产品 Datasheet','queued',None,None,db.now(),None))
        def product_run():
            with db.connect() as c:c.execute("UPDATE product_jobs SET status='running' WHERE id=?",(jid,))
            try:
                result=run()
                with db.connect() as c:c.execute("UPDATE product_jobs SET status='completed',result=?,finished_at=? WHERE id=?",(json.dumps(result),db.now(),jid))
            except Exception as exc:
                with db.connect() as c:c.execute("UPDATE product_jobs SET status='failed',error=?,finished_at=? WHERE id=?",(str(exc)[:1000],db.now(),jid))
        main.pool.submit(product_run)
        return {'product_job_id':jid}

    @app.post('/api/company-directory/{mid}/documents/{did}/highlights')
    def document_highlights(mid:str,did:str,language:Literal['zh','en']='zh',u=Depends(user)):
        def check_access():
            doc=get_document(did,u)
            if doc['model_id']!=mid:raise HTTPException(404,'资料不属于该产品')
            with db.connect() as c:
                if component_removed(c,doc['component_id']):raise HTTPException(409,'部件已删除')
            if not knowledge_control.ai_permitted(did,u['roles']):
                raise HTTPException(403,'此资料版本未授权 AI 使用')
        check_access()
        facts=summary_facts(did)
        if not facts:return {'points':[]}
        prompt=(
            '将已核对条目提炼为最多十条独立、简短但有效的性能要点。优先声学、电气、接口、尺寸或使用条件等关键性能；'
            '合并同类信息，保留数值、单位和测试条件。没有性能数据时仅概括已有规格。'
            '不推断性能或优势，每条用 fact_ids 引用支持它的输入条目。用'+('英文' if language=='en' else '中文')+'撰写。')
        fingerprint=hashlib.sha256(json.dumps([prompt,facts,PerformanceSummary.model_json_schema()],sort_keys=True).encode()).hexdigest()
        with db.connect() as c:
            cached=c.execute('SELECT points FROM company_document_highlights WHERE document_id=? AND language=? AND fingerprint=?',
                             (did,language,fingerprint)).fetchone()
        if cached:return {'points':json.loads(cached['points'])}
        result=adapters.model_json(prompt,{'facts':facts},PerformanceSummary)
        ids={f['id'] for f in facts}
        if any(not set(p['fact_ids'])<=ids for p in result['points']):
            raise HTTPException(422,'性能摘要引用了无效的资料条目')
        check_access()
        if facts!=summary_facts(did):raise HTTPException(409,'核对内容已更新，请重新生成摘要')
        with db.connect() as c:
            c.execute('INSERT OR REPLACE INTO company_document_highlights VALUES(?,?,?,?)',
                      (did,language,fingerprint,json.dumps(result['points'],ensure_ascii=False)))
        return result

    @app.post('/api/company-directory/{mid}/documents/{did}/extract')
    def extract_document(mid:str,did:str,u=Depends(user)):
        model=get_model(mid,u);doc=get_document(did,u,write=True)
        if doc['model_id']!=mid:raise HTTPException(404,'资料不属于该产品')
        if not doc['path']:raise ValueError('历史资料缺少可读取文件，请上传新版本')
        return queue_extraction(doc,model,u,access,product_access)

    @app.post('/api/company-directory/{mid}/facts/{fid}/review')
    def review_fact(mid:str,fid:str,b:FactReview,u=Depends(user)):
        get_model(mid,u)
        with db.connect() as c:
            fact=c.execute('SELECT f.*,d.model_id,d.scope_type,d.scope_id FROM company_facts f JOIN company_documents d ON d.id=f.document_id WHERE f.id=?',(fid,)).fetchone()
            if not fact or fact['model_id']!=mid or not visible_scope(fact['scope_type'],fact['scope_id'],u,access,product_access,True):
                raise HTTPException(404,'提取项不存在或无权核对')
            c.execute('UPDATE company_facts SET status=?,reviewed_by=? WHERE id=?',(b.status,u['name'],fid))
        return {'id':fid,'status':b.status,'reviewed_by':u['name']}

    @app.get('/api/company-documents/{did}')
    def download_document(did:str,inline:bool=False,u=Depends(user)):
        doc=get_document(did,u)
        if not doc['path']:raise HTTPException(404,'原文件未关联')
        path=(db.ROOT/doc['path']).resolve()
        if not path.is_relative_to(db.FILES.resolve()) or not path.is_file():raise HTTPException(404,'原文件不存在')
        mime=doc['mime'] or 'application/octet-stream'
        return FileResponse(path,media_type=mime,filename=doc['filename'],content_disposition_type='inline' if inline and mime in file_assets.PREVIEW_MIMES.values() else 'attachment',
            headers={'Content-Security-Policy':"sandbox; default-src 'none'; style-src 'unsafe-inline'"})

    @app.post('/api/company-directory/{mid}/references')
    def cite_document(mid:str,b:ReferenceCreate,u=Depends(user)):
        model=get_model(mid,u);access(b.project_id,u,roles=['owner','product','engineering'])
        doc=get_document(b.document_id,u)
        if doc['model_id']!=mid:raise ValueError('资料版本不属于该产品')
        review=knowledge_control.latest(doc['id'])
        if not review or review['status']!='verified':raise ValueError('资料版本须先人工核对后才能引用到项目')
        if b.component_id:
            with db.connect() as c:part=c.execute('SELECT id FROM company_components WHERE id=? AND model_id=?',(b.component_id,mid)).fetchone()
            if not part or doc['component_id'] not in (None,b.component_id):raise ValueError('部件与资料版本不符')
        with db.connect() as c:
            line=c.execute('SELECT product_line FROM projects WHERE id=?',(b.project_id,)).fetchone()['product_line']
            if line!=model['line']:raise ValueError('引用项目与产品不在同一产品线')
            if component_removed(c,doc['component_id']) or component_removed(c,b.component_id):raise HTTPException(409,'部件已删除')
            facts=[r['id'] for r in c.execute("SELECT id FROM company_facts WHERE document_id=? AND status='verified' AND (component_id IS NULL OR component_id NOT IN (SELECT component_id FROM removed_components))",(doc['id'],))]
        if not facts:raise ValueError('至少核对一项结构化信息后才能引用到项目')
        return db.add(b.project_id,'company_reference',{'model_id':mid,'product_name':model['name'],'product_model':model['model'],
            'component_id':b.component_id,'document_id':doc['id'],'document_version':doc['version'],
            'source_scope':doc['scope_type'],'source_scope_id':doc['scope_id'],'fact_ids':facts,'conditions':b.conditions,
            'status':'reference_requires_project_confirmation'},u['name'])

class ExtractedFact(s.Strict):
    kind:Literal['product','component','specification','performance']
    name:str=Field(min_length=1,max_length=200)
    value:str=Field(min_length=1,max_length=1000)
    quote:str=Field(min_length=2,max_length=1000)
    component_name:str=Field(default='',max_length=200)
    component_model:str=Field(default='',max_length=120)
class DocumentExtraction(s.Strict):
    facts:list[ExtractedFact]=Field(default_factory=list,max_length=100)
