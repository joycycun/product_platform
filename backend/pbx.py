"""Software-first PBX project settings and versioned interaction specifications."""
from typing import Literal
from pydantic import Field
from fastapi import Depends, HTTPException
from . import db, schemas as s

GUIDANCE='PBX 软件优先：围绕 Web 管理界面、App、用户角色与权限、业务流程、页面状态、API/SIP 集成、兼容性、升级迁移和回滚设计。默认复用已有硬件与结构，hardware 字段说明复用平台和待验证约束，不虚构新器件或要求新结构设计。只有 software_profile 明确 hardware_strategy=change 时提出必要硬件变更。完整方案和 PRD 应包含界面与用户流程、前后端/App 分工、接口契约、权限、部署、测试、升级回滚；以当前配置和证据为准，未知平台或性能标为待确认。'
class Profile(s.Strict):
    clients:list[Literal['web','ios','android','desktop','server']]=Field(min_length=1,max_length=5)
    user_roles:str=Field(min_length=2,max_length=3000)
    deployment:str=Field(min_length=2,max_length=3000)
    compatibility:str=Field(min_length=2,max_length=3000)
    integrations:str=Field(default='',max_length=3000)
    hardware_strategy:Literal['reuse','change']='reuse'
    hardware_baseline:str=Field(min_length=2,max_length=3000)
    upgrade_rollback:str=Field(min_length=2,max_length=3000)
    previous_id:str=''
class Screen(s.Strict):
    title:str=Field(min_length=2,max_length=200)
    client:Literal['web','ios','android','desktop','server']='web'
    user_flow:str=Field(min_length=2,max_length=6000)
    states:str=Field(min_length=2,max_length=3000)
    permissions:str=Field(min_length=2,max_length=3000)
    api_contract:str=Field(min_length=2,max_length=3000)
    acceptance:str=Field(min_length=2,max_length=3000)
    need_ids:list[str]=Field(min_length=1,max_length=100)
    status:Literal['draft','confirmed']='draft'
    previous_id:str=''

def is_pbx(pid):
    with db.connect() as c:
        r=c.execute('SELECT product_line FROM projects WHERE id=?',(pid,)).fetchone()
    return bool(r and r['product_line']=='PBX')
def profile(pid):return db.latest(pid,'software_profile')
def hardware_change(pid):
    p=profile(pid)
    return bool(p and p['data']['hardware_strategy']=='change')
def context(pid):
    if not is_pbx(pid):return {}
    rows=db.rows(pid,'software_screen');old={r['data'].get('previous_id') for r in rows}
    return {'product_line_guidance':GUIDANCE,'software_profile':profile(pid),'software_screens':[r for r in rows if r['id'] not in old]}

def register(app,user,access):
    def check(pid,u,roles):
        access(pid,u,roles=roles)
        if not is_pbx(pid):raise HTTPException(404,'该工作区仅适用于 PBX 项目')
    @app.get('/api/projects/{pid}/software-design')
    def get(pid:str,u=Depends(user)):
        check(pid,u,['product','engineering','test','release']);return context(pid)|{'history':db.rows(pid,'software_profile')}
    def changed(pid,kind,data,u):
        # Changes enter the existing requirement feedback loop, invalidating downstream scope.
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if kind=='software_profile':old=profile(pid)
            else:old=db.record(data['previous_id'],pid,kind) if data['previous_id'] else None
            if (old['id'] if old else '')!=data['previous_id']:raise HTTPException(409,'版本已更新，请刷新')
            if old and any(r['data'].get('previous_id')==old['id'] for r in db.rows(pid,kind)):raise HTTPException(409,'该版本已有更新')
            if old and {k:v for k,v in old['data'].items() if k!='previous_id'}=={k:v for k,v in data.items() if k!='previous_id'}:return old
            row=db.add(pid,kind,data,u['name'],c)
            feedback=db.add(pid,'feedback',{'quote':('PBX 软件范围更新：' if kind=='software_profile' else 'PBX 界面与交互更新：')+'；'.join(k+'：'+('、'.join(v) if isinstance(v,list) else str(v)) for k,v in data.items() if k not in ('previous_id','need_ids')),
                'source':'软件设计记录 '+row['id'],'software_record_id':row['id'],'provenance':'manual'},u['name'],c)
        tone=db.latest(pid,'product_tone')
        if tone:
            from .main import generate_needs,confirmed_tone
            try:confirmed_tone(pid)
            except ValueError:return row
            row['next_job']=generate_needs(pid,s.Generation(mode=tone['data'].get('generation_mode','live')),u,[feedback])
        return row
    @app.post('/api/projects/{pid}/software-design/profile')
    def save_profile(pid:str,b:Profile,u=Depends(user)):
        check(pid,u,['product']);return changed(pid,'software_profile',b.model_dump(),u)
    @app.post('/api/projects/{pid}/software-design/screens')
    def save_screen(pid:str,b:Screen,u=Depends(user)):
        check(pid,u,['product','engineering'])
        if b.status=='confirmed':access(pid,u,roles=['product'])
        for nid in b.need_ids:db.record(nid,pid,'need')
        return changed(pid,'software_screen',b.model_dump(),u)
