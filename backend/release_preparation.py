"""Versioned Excel release checklists; completion is derived from assigned uploads."""
import hashlib, io, zipfile, shutil, json
from html import escape
from datetime import date
from pathlib import Path
from fastapi import Depends, File, UploadFile, HTTPException
from fastapi.responses import Response
from openpyxl import load_workbook, Workbook
from pydantic import Field
from . import db, schemas as s, file_assets
from .test_execution import store_file

ROLES=('product','engineering','sales','marketing','support','test','release')
ALIASES={'title':{'资料名称','交付物','发布资料','任务名称','事项','清单项','title','deliverable'},
 'department':{'负责部门','责任部门','部门','department'},'owner':{'负责人','责任人','owner'},
 'detail':{'要求','说明','资料要求','description'},'due_date':{'截止日期','截止时间','计划完成时间','due date'}}
DEPARTMENTS={'产品':'product','产品部':'product','产品经理':'product','研发':'engineering','研发部':'engineering','软件':'engineering','硬件':'engineering','结构':'engineering','销售':'sales','销售部':'sales','市场':'marketing','市场部':'marketing','售后':'support','售后部':'support','测试':'test','测试部':'test','发布':'release'}
class Assignment(s.Strict):
    department_role:str
    assignee_id:str
    due_date:str
    base_id:str=''

def parse_excel(blob):
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            if sum(x.file_size for x in z.infolist())>50_000_000:raise ValueError('Excel 内容过大')
        book=load_workbook(io.BytesIO(blob),read_only=True,data_only=True,keep_links=False)
    except Exception as exc:raise ValueError('无法读取 XLSX 清单') from exc
    items=[]
    try:
        for sheet in book.worksheets[:10]:
            if sheet.max_row>3000 or sheet.max_column>80:raise ValueError('清单超出行列限制')
            headers=None;last_department=''
            for index,row in enumerate(sheet.iter_rows(values_only=True),1):
                values=[str(v).strip() if v is not None else '' for v in row]
                if headers is None:
                    candidate={k:next((i for i,v in enumerate(values) if v.lower() in names),None) for k,names in ALIASES.items()}
                    if candidate['title'] is not None and candidate['department'] is not None:headers=candidate
                    continue
                def val(k):return values[headers[k]] if headers[k] is not None else ''
                if val('department'):last_department=val('department')
                if not val('title'):continue
                if not last_department:raise ValueError(f'{sheet.title} 第 {index} 行缺少负责部门')
                items.append({k:val(k) for k in ALIASES}|{'department':last_department,'sheet':sheet.title,'row':index})
                if len(items)>300:raise ValueError('每份清单最多 300 项')
        if not items:raise ValueError('请提供包含“资料名称”和“负责部门”列的 XLSX 清单')
        return items
    finally:book.close()

def participants(pid):
    with db.connect() as c:
        rows=c.execute('''SELECT DISTINCT u.id,u.name,g.role FROM users u JOIN members m ON m.user_id=u.id
          JOIN projects p ON p.id=m.project_id JOIN project_role_grants g ON g.project_id=m.project_id AND g.user_id=u.id
          JOIN account_roles a ON a.user_id=u.id AND a.role=g.role JOIN line_grants l ON l.user_id=u.id AND l.line=p.product_line
          LEFT JOIN account_settings s ON s.user_id=u.id WHERE m.project_id=? AND m.role!='viewer' AND COALESCE(s.active,1)=1''',(pid,)).fetchall()
    users={}
    for row in rows:
        if row['role'] in ROLES:users.setdefault(row['id'],{'id':row['id'],'name':row['name'],'roles':[]})['roles'].append(row['role'])
    return list(users.values())

def state(pid):
    checklist=db.latest(pid,'release_checklist')
    if not checklist:return {'checklist':None,'items':[],'history':[],'members':participants(pid)}
    configs={r['data']['item_id']:r for r in db.rows(pid,'release_assignment')}
    uploads=db.rows(pid,'release_material')
    items=[]
    for item in checklist['data']['items']:
        config=configs.get(item['id']);a=config['data'] if config else {}
        files=[r for r in uploads if r['data']['item_id']==item['id']]
        complete=bool(config and any(r['data']['uploader_id']==a['assignee_id'] and r['data'].get('department_role')==a['department_role'] for r in files))
        items.append(item|{'assignment':config,'files':files,'completed':complete,'overdue':bool(a.get('due_date') and a['due_date']<date.today().isoformat() and not complete)})
    return {'checklist':checklist,'items':items,'members':participants(pid),'history':db.rows(pid,'release_checklist')}

def register(app,user,access):
    def view(pid,u):access(pid,u,roles=list(ROLES))
    @app.get('/api/projects/{pid}/release-checklist')
    def get_checklist(pid:str,u=Depends(user)):
        view(pid,u);return state(pid)
    @app.get('/api/projects/{pid}/release-checklist/template')
    def template(pid:str,u=Depends(user)):
        view(pid,u);book=Workbook();sheet=book.active;sheet.title='发布准备'
        sheet.append(['资料名称','负责部门','负责人','要求','截止日期'])
        sheet.append(['产品规格书','产品部','','填写账号登录名；截止日期由产品经理确认',''])
        blob=io.BytesIO();book.save(blob)
        return Response(blob.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="release-checklist-template.xlsx"'})
    @app.get('/api/projects/{pid}/release-checklist/{checklist_id}/history')
    def history(pid:str,checklist_id:str,u=Depends(user)):
        view(pid,u);record=db.record(checklist_id,pid,'release_checklist')
        material=db.rows(pid,'release_material');assignments=db.rows(pid,'release_assignment')
        sources=[r for r in db.rows(pid,'release_checklist_source') if r['data']['checklist_id']==checklist_id]
        body='<meta charset="utf-8"><title>发布准备历史清单</title><h1>'+escape(record['data']['filename'])+'</h1>'
        for source in sources:body+='<p><a href="/api/files/'+escape(source['data']['file_id'])+'">下载原始 Excel</a></p>'
        for item in record['data']['items']:
            body+='<h2>'+escape(item['title'])+'</h2><p>'+escape(item['department']+' · '+item['detail'])+'</p>'
            for a in assignments:
                if a['data']['item_id']==item['id']:body+='<p>'+escape('分工记录：'+a['author']+' · '+a['created_at']+' · 截止 '+a['data']['due_date'])+'</p>'
            for r in material:
                if r['data']['item_id']==item['id']:body+='<p><a href="/api/files/'+escape(r['data']['file_id'])+'">'+escape(r['data']['filename'])+'</a> · '+escape(r['author']+' · '+r['created_at'])+'</p>'
        return Response(body,media_type='text/html')
    @app.post('/api/projects/{pid}/release-checklist/import')
    async def import_checklist(pid:str,file:UploadFile=File(...),u=Depends(user)):
        access(pid,u,roles=['product'])
        name=file_assets.safe_name(file.filename)
        if Path(name).suffix.lower()!='.xlsx':raise ValueError('请上传 XLSX 发布准备清单')
        blob=await file.read(15_000_001)
        if not blob or len(blob)>15_000_000:raise ValueError('清单文件最大 15 MB')
        items=parse_excel(blob);digest=hashlib.sha256(json.dumps(items,sort_keys=True,ensure_ascii=False).encode()).hexdigest();folder=None
        try:
            with db.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                existing=c.execute("SELECT * FROM records WHERE project_id=? AND kind='release_checklist' AND json_extract(data,'$.digest')=?",(pid,digest)).fetchone()
                if existing:raise HTTPException(409,'这份清单已导入，请在现有清单设置负责人和时间')
                previous=db.latest(pid,'release_checklist')
                record=db.add(pid,'release_checklist',{'filename':name,'digest':digest,'previous_id':previous['id'] if previous else '',
                    'items':[item|{'id':db.uid(),'suggested_role':DEPARTMENTS.get(item['department'],item['department'] if item['department'] in ROLES else '')} for item in items]},u['name'],c)
                fid,folder=store_file(pid,name,blob,record['id'],c)
                db.add(pid,'release_checklist_source',{'checklist_id':record['id'],'file_id':fid},u['name'],c)
            return state(pid)
        except Exception:
            if folder:shutil.rmtree(folder,ignore_errors=True)
            raise
    @app.post('/api/projects/{pid}/release-checklist/{item_id}/assign')
    def assign(pid:str,item_id:str,b:Assignment,u=Depends(user)):
        access(pid,u,roles=['product'])
        try:date.fromisoformat(b.due_date)
        except ValueError:raise ValueError('请设置有效的截止日期')
        if b.department_role not in ROLES:raise ValueError('请选择部门对应的业务角色')
        if not any(m['id']==b.assignee_id and b.department_role in m['roles'] for m in participants(pid)):raise ValueError('负责人须具有该项目及负责部门的业务权限')
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            item=next((i for i in state(pid)['items'] if i['id']==item_id),None)
            if not item:raise HTTPException(404,'清单项不存在或已更新')
            previous=item['assignment']
            if (previous['id'] if previous else '')!=b.base_id:raise HTTPException(409,'分工已更新，请刷新后重试')
            return db.add(pid,'release_assignment',b.model_dump()|{'item_id':item_id,'previous_id':b.base_id},u['name'],c)
    @app.post('/api/projects/{pid}/release-checklist/{item_id}/upload')
    async def upload(pid:str,item_id:str,file:UploadFile=File(...),u=Depends(user)):
        view(pid,u)
        blob=await file.read(30_000_001)
        if not blob or len(blob)>30_000_000:raise ValueError('资料不能为空且最大 30 MB')
        name=file_assets.safe_name(file.filename);folder=None
        try:
            with db.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                item=next((i for i in state(pid)['items'] if i['id']==item_id),None)
                if not item or not item['assignment']:raise ValueError('请先由产品经理设置负责人及截止日期')
                assignment=item['assignment'];a=assignment['data']
                if a['assignee_id']!=u['id']:raise HTTPException(403,'仅此项指定负责人可以上传完成资料')
                access(pid,u,roles=[a['department_role']])
                rid=db.uid();fid,folder=store_file(pid,name,blob,rid,c)
                # Records remain append-only; every upload is a distinct material version.
                c.execute('INSERT INTO records VALUES(?,?,?,?,?,?)',(rid,pid,'release_material',json.dumps({'item_id':item_id,'assignment_id':assignment['id'],'uploader_id':u['id'],'department_role':a['department_role'],'filename':name,'file_id':fid,'version':len(item['files'])+1},ensure_ascii=False),db.now(),u['name']))
            return state(pid)
        except Exception:
            if folder:shutil.rmtree(folder,ignore_errors=True)
            raise
