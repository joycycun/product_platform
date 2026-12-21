"""Send a frozen single-product test plan and import traceable Excel results."""
import base64
import io
import json
import os
import re
import shutil
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import Depends, File, Form, HTTPException, UploadFile
from openpyxl import load_workbook
from pydantic import Field
from typing import Literal

from . import adapters, db, file_assets, schemas as s, pbx, handoffs

MAX_REPORT=15_000_000
PILOT_EXTENSIONS={'.xlsx','.pdf','.docx','.txt','.md','.csv','.png','.jpg','.jpeg'}
HEADERS={
    'number':{'序号','测试点id','测试点编号','用例编号','id','testid','testpointid','no','number'},
    'title':{'测试项','测试点','用例名称','测试名称','testitem','testpoint','title'},
    'steps':{'测试步骤','执行步骤','steps','teststeps'},
    'expected':{'预期结果','预期','expected','expectedresult'},
    'outcome':{'实际结果','测试结果','结果','状态','actualresult','result','status'},
    'note':{'备注','问题描述','说明','note','remarks','comment'},
}

class PlanRequest(s.Strict):
    mode:Literal['live','demo']='live'

class PlannedPoint(s.Strict):
    feature_index:int=Field(ge=0)
    title:str=Field(min_length=2,max_length=200)
    steps:str=Field(min_length=2,max_length=4000)
    expected:str=Field(min_length=2,max_length=4000)

class PlannedFlow(s.Strict):
    points:list[PlannedPoint]=Field(min_length=1,max_length=120)

def cell_text(value):
    if value is None:return ''
    if isinstance(value,float) and value.is_integer():return str(int(value))
    return str(value).strip()

def header_key(value):return re.sub(r'[\s_\-:：]+','',cell_text(value)).casefold()

def outcome(value):
    raw=cell_text(value);key=raw.casefold()
    if key in {'通过','成功','合格','pass','passed','ok','yes','true','1','√','✓'}:return 'passed'
    if key in {'待审核','待确认','审核中','pending','review'}:return 'pending'
    if key in {'阻塞','blocked','block'}:return 'blocked'
    if key in {'','未执行','未测试','待测','notrun','n/a','na'}:return 'not_run'
    return 'failed'

def parse_report(blob):
    """Read both flat reports and the supplied multi-row Chinese template."""
    if not blob or len(blob)>MAX_REPORT:raise ValueError('Excel 报告不能为空且最大 15 MB')
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            if len(archive.infolist())>2000 or sum(item.file_size for item in archive.infolist())>50_000_000:
                raise ValueError('Excel 解压内容超出限制')
        workbook=load_workbook(io.BytesIO(blob),read_only=True,data_only=True,keep_links=False)
    except (zipfile.BadZipFile,KeyError,ValueError):raise ValueError('无法读取 XLSX 测试报告')
    except Exception as exc:raise ValueError('无法读取 XLSX 测试报告') from exc
    metadata={};points=[];found=False
    try:
        for sheet in workbook.worksheets[:10]:
            if sheet.max_row>5000 or sheet.max_column>80:raise ValueError('Excel 工作表超过解析限制')
            rows=sheet.iter_rows(values_only=True);headers=None;current=None
            for row_number,row in enumerate(rows,1):
                values=[cell_text(value) for value in row]
                if row_number<=20:
                    for index,value in enumerate(values[:-1]):
                        if value in ('型号','设备型号','软件版本','硬件版本','设备名称'):
                            metadata[value]=next((entry for entry in values[index+1:] if entry),'')
                    candidate={name:next((i for i,value in enumerate(values) if header_key(value) in aliases),None)
                               for name,aliases in HEADERS.items()}
                    if candidate['number'] is not None and candidate['outcome'] is not None:
                        headers=candidate;found=True;continue
                if headers is None:continue
                def column(name):
                    index=headers[name]
                    return values[index] if index is not None and index<len(values) else ''
                number=column('number')
                if number:
                    if not re.fullmatch(r'(?:\d+|TP[-_]?\d+)',number,re.I):
                        current=None;continue
                    current={'number':number,'title':column('title'),'steps':column('steps'),
                             'expected':column('expected'),'raw_outcome':column('outcome'),
                             'notes':column('note'),'sheet':sheet.title,'row':row_number}
                    points.append(current)
                    if len(points)>500:raise ValueError('Excel 测试点超过 500 项限制')
                elif current and any(column(name) for name in ('steps','expected','note')):
                    for name,field in (('steps','steps'),('expected','expected'),('note','notes')):
                        value=column(name)
                        if value:current[field]+=('\n' if current[field] else '')+value
                    if column('outcome') and not current['raw_outcome']:current['raw_outcome']=column('outcome')
        if not found:raise ValueError('未找到“序号”和“实际结果”列，请核对测试报告模板')
        if not points:raise ValueError('Excel 中没有测试点')
        if len({item['number'] for item in points})!=len(points):raise ValueError('Excel 测试点序号重复')
        for item in points:item['outcome']=outcome(item['raw_outcome'])
        return {'metadata':metadata,'points':points}
    finally:workbook.close()

def package(pid,u,access,product_access):
    access(pid,u)
    if set(u['roles'])=={'contractor'}:raise HTTPException(403,'外包账户无权查看测试资料')
    from . import main
    trace=main.trace(pid)
    with db.connect() as c:
        project=c.execute('SELECT * FROM projects WHERE id=?',(pid,)).fetchone()
        if not project or not project['product_id']:raise ValueError('项目尚未关联单个产品档案')
        product=product_access(project['product_id'],u)
    plan=db.record(trace['proposal_id'],pid,'proposal')
    prd=db.latest(pid,'prd')
    handoff=handoffs.latest(pid)
    device={key:product.get(key,'') for key in ('id','line','name','model','status','target_scenario','target_market')}
    if pbx.is_pbx(pid):device['software_context']=pbx.context(pid)
    device['project_id']=pid;device['project_direction']=project['direction'];device['project_constraints']=project['constraints']
    if handoff:device['handoff']=handoff
    needs={row['id']:row for row in main.current_needs(pid)}
    features=[]
    for index,feature in enumerate(plan['data']['features']):
        linked=[needs[nid] for nid in feature.get('need_ids',[]) if nid in needs]
        features.append({'index':index,'name':feature['name'],'behavior':feature.get('our_behavior',''),
            'risks':feature.get('risks',''),'need_ids':feature.get('need_ids',[]),
            'acceptance':[row['data'].get('acceptance_method') or row['data'].get('allocation',{}).get('acceptance','') for row in linked]})
    if not features:raise ValueError('当前功能方案没有可测试功能点')
    return {'device':device,'features':features,'proposal_id':plan['id'],
            'prd_id':prd['id'] if prd and prd['data'].get('proposal_id')==plan['id'] else '',
            'configured':bool(os.getenv('TEST_PLATFORM_URL'))}

def planned_points(context,mode):
    features=context['features']
    if mode=='live':
        points=adapters.model_json(context['device'].get('software_context',{}).get('product_line_guidance','')+'针对单个产品的每个功能点规划可执行测试流程。每项须引用 feature_index，写明操作步骤和可验证的预期结果。覆盖全部功能点，不编造设备规格；未知阈值标为待确认。不要输出空白项。',
            {'device':context['device'],'features':features},PlannedFlow)['points']
    else:
        points=[{'feature_index':feature['index'],'title':feature['name'],'steps':'准备目标设备；执行功能：'+feature['name']+'；观察正常与异常响应',
                 'expected':'；'.join(x for x in feature['acceptance'] if x) or feature['behavior'] or '功能符合已确认需求，具体阈值待测试人员核对'}
                for feature in features]
    if {point['feature_index'] for point in points}!={feature['index'] for feature in features}:
        raise ValueError('测试流程未覆盖全部功能点，请重新规划')
    if any(point['feature_index']>=len(features) for point in points):raise ValueError('测试流程引用了不存在的功能点')
    return [{'id':f'TP-{index:03d}','number':index,'feature_index':point['feature_index'],
             'title':point['title'],'steps':point['steps'],'expected':point['expected']}
            for index,point in enumerate(points,1)]

def match_report(plan,report):
    by_number={str(point['number']):point for point in plan};by_id={point['id'].upper():point for point in plan}
    matched={}
    for row in report['points']:
        point=by_number.get(row['number']) or by_id.get(row['number'].upper())
        if not point:raise ValueError('Excel 包含未发送的测试点序号：'+row['number'])
        if point['id'] in matched:raise ValueError('Excel 测试点序号重复：'+row['number'])
        matched[point['id']]=row
    return [{'plan':point,'report':matched.get(point['id']),'outcome':matched.get(point['id'],{}).get('outcome','not_run')}
            for point in plan]

def store_file(pid,filename,blob,record_id,c):
    folder=db.FILES/db.uid();folder.mkdir();name=file_assets.safe_name(filename)
    path=folder/name;path.write_bytes(blob);fid=db.uid()
    c.execute('INSERT INTO files VALUES(?,?,?,?,?,?,?)',(fid,pid,record_id,name,str(path.relative_to(db.ROOT)),
              'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if name.lower().endswith('.xlsx') else file_assets.mime_for(Path(name).suffix.lower()),db.now()))
    return fid,folder

def import_result(pid,run,blob,filename,u):
    report=parse_report(blob);device_model=run['data']['device'].get('model','')
    reported_model=report['metadata'].get('型号') or report['metadata'].get('设备型号')
    if device_model and reported_model and header_key(device_model)!=header_key(reported_model):
        raise ValueError('Excel 设备型号与本次测试产品不一致')
    matched=match_report(run['data']['points'],report)
    if any(row['kind']=='test_run_result' and row['data'].get('run_id')==run['id'] for row in db.rows(pid,'test_run_result')):
        raise HTTPException(409,'此测试任务已有结果；请创建新任务进行复测')
    folder=None
    try:
        with db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute("SELECT 1 FROM records WHERE project_id=? AND kind='test_run_result' AND json_extract(data,'$.run_id')=?",(pid,run['id'])).fetchone():
                raise HTTPException(409,'此测试任务已有结果')
            file_record=db.add(pid,'test_result_file',{'run_id':run['id'],'filename':filename,'source':'外部测试平台' if u.get('external') else '人工导入',
                'status':'uploaded','proposal_id':run['data']['proposal_id']},u['name'],c)
            fid,folder=store_file(pid,filename,blob,file_record['id'],c)
            point_ids=[];issue_ids=[];counts={'passed':0,'failed':0,'pending':0,'blocked':0,'not_run':0}
            for item in matched:
                point=item['plan'];source=item['report'];state=item['outcome'];counts[state]+=1
                result=db.add(pid,'work_item',{'kind':'test_result','title':point['title'],'detail':source['notes'] if source and source['notes'] else
                    ('Excel 中未提供此测试点结果' if source is None else '从 Excel 导入测试点结果'),
                    'source':'Excel 测试报告','owner':u['name'],'status':'completed','outcome':'passed' if state=='passed' else 'failed',
                    'raw_outcome':source['raw_outcome'] if source else '缺少测试结果','run_id':run['id'],'point_id':point['id'],
                    'feature_index':point['feature_index'],'steps':source['steps'] if source else point['steps'],
                    'expected':source['expected'] if source else point['expected'], 'sheet':source['sheet'] if source else '',
                    'row':source['row'] if source else None,'source_ids':[run['id'],file_record['id']],'report_file_id':fid,
                    'provenance':'external_excel'},u['name'],c)
                point_ids.append(result['id'])
                if state!='passed':
                    issue=db.add(pid,'work_item',{'kind':'issue','title':'测试未通过：'+point['title'][:175],
                        'detail':('测试点 '+point['id']+' · 原始结果：'+(source['raw_outcome'] or '空白' if source else 'Excel 缺失')+
                                  '\n备注：'+(source['notes'] if source else '无')+'\n预期：'+point['expected'])[:8000],
                        'source':'Excel 自动识别','owner':u['name'],'status':'open','severity':'high' if state=='failed' else 'medium',
                        'result_id':result['id'],'run_id':run['id'],'point_id':point['id'],'report_file_id':fid,
                        'source_ids':[result['id'],file_record['id']],'provenance':'external_excel'},u['name'],c)
                    issue_ids.append(issue['id'])
            overall='passed' if counts['passed']==len(matched) else 'failed'
            summary=db.add(pid,'test_run_result',{'run_id':run['id'],'file_record_id':file_record['id'],'file_id':fid,
                'filename':filename,'device_model':device_model,'reported_model':reported_model or '',
                'status':overall,'run_mode':run['data'].get('mode','live'),'counts':counts,'total':len(matched),'point_result_ids':point_ids,
                'issue_ids':issue_ids,'proposal_id':run['data']['proposal_id'], 'report_metadata':report['metadata']},u['name'],c)
        return summary
    except Exception:
        if folder:shutil.rmtree(folder,ignore_errors=True)
        raise

def send_to_platform(run):
    url=os.getenv('TEST_PLATFORM_URL','').strip();parsed=urlparse(url)
    if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('请先配置有效的 TEST_PLATFORM_URL')
    payload={'schema_version':1,'request_id':run['id'],'device':run['data']['device'],
             'features':run['data']['features'],'test_plan':run['data']['points'],
             'proposal_id':run['data']['proposal_id'],'prd_id':run['data']['prd_id']}
    headers={'Accept':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/json',
             'X-Request-ID':run['id']}
    if key:=os.getenv('TEST_PLATFORM_API_KEY'):headers['Authorization']='Bearer '+key
    with httpx.Client(timeout=120,trust_env=False,follow_redirects=False) as client:
        with client.stream('POST',url,json=payload,headers=headers) as response:
            response.raise_for_status()
            if response.is_redirect:raise ValueError('测试平台返回跳转，请配置最终接口地址')
            blob=b''
            for chunk in response.iter_bytes():
                blob+=chunk
                if len(blob)>MAX_REPORT*2:raise ValueError('测试平台返回文件过大')
            mime=response.headers.get('content-type','').lower()
    if 'json' in mime:
        try:
            result=json.loads(blob)
            blob=base64.b64decode(result['excel_base64'],validate=True)
            filename=file_assets.safe_name(result.get('filename') or '测试结果.xlsx')
        except (ValueError,KeyError,TypeError):raise ValueError('测试平台未返回有效的 Excel 文件')
    else:filename='测试结果.xlsx'
    if not filename.lower().endswith('.xlsx'):raise ValueError('测试平台必须返回 XLSX 测试报告')
    return filename,blob

def register(app,user,access,product_access):
    def run_record(pid,rid,u):
        access(pid,u)
        if set(u['roles'])=={'contractor'}:raise HTTPException(403,'无权查看测试任务')
        return db.record(rid,pid,'test_run')

    @app.get('/api/projects/{pid}/test-runs/context')
    def test_context(pid:str,u=Depends(user)):
        return package(pid,u,access,product_access)

    @app.get('/api/projects/{pid}/test-runs')
    def list_runs(pid:str,u=Depends(user)):
        access(pid,u)
        if set(u['roles'])=={'contractor'}:raise HTTPException(403,'无权查看测试任务')
        rows=db.rows(pid)
        results={row['data']['run_id']:row for row in rows if row['kind']=='test_run_result'}
        return [run|{'result':results.get(run['id'])} for run in reversed(rows) if run['kind']=='test_run']

    @app.post('/api/projects/{pid}/test-runs')
    def create_run(pid:str,b:PlanRequest,u=Depends(user)):
        access(pid,u,roles=['test'])
        context=package(pid,u,access,product_access)
        if b.mode=='live' and context['device']['line']!='PBX' and not str(context['device'].get('model','')).strip():
            raise ValueError('真实测试须先在产品档案填写设备型号，以便核对返回的 Excel')
        if b.mode=='live' and context['device']['line']=='PBX' and (not context['device']['software_context'].get('software_profile') or not context['device'].get('handoff',{}).get('software_version')):
            raise ValueError('PBX 真实测试须先保存软件范围，并在测试移交登记本轮交付软件版本')
        if b.mode=='live':
            delivery=context['device'].get('handoff',{})
            required=['software_version','scope','known_issues']
            if not pbx.is_pbx(pid) or pbx.hardware_change(pid):required+=['hardware_version','structure_version']
            if any(not str(delivery.get(key,'')).strip() for key in required):
                raise ValueError('请先在测试移交登记本轮交付版本、功能范围与已知问题')
        points=planned_points(context,b.mode)
        previous=next((row['id'] for row in reversed(db.rows(pid,'test_run'))
                       if row['data'].get('proposal_id')==context['proposal_id']),None)
        return db.add(pid,'test_run',{'device':context['device'],'features':context['features'],
            'points':points,'proposal_id':context['proposal_id'],'prd_id':context['prd_id'],
            'previous_run_id':previous or '', 'status':'planned','mode':b.mode,'schema_version':1},u['name'])

    @app.post('/api/projects/{pid}/test-runs/{rid}/send')
    def dispatch(pid:str,rid:str,u=Depends(user)):
        access(pid,u,roles=['test']);run=run_record(pid,rid,u)
        if run['data'].get('mode')!='live':raise ValueError('演示规划不能发送到真实测试平台，请在真实模式创建新测试任务')
        delivery=handoffs.latest(pid)
        if not delivery or delivery['id']!=run['data']['device'].get('handoff',{}).get('id'):
            raise ValueError('测试移交版本已变化，请重新规划测试')
        reviews=[r for r in db.rows(pid,'work_item') if r['data'].get('kind')=='test_handoff_review' and delivery['id'] in r['data'].get('source_ids',[])]
        if (reviews and reviews[-1]['data'].get('status')!='completed') or (not reviews and delivery['status'] in ('open','pending_review','returned','in_progress','blocked')):
            raise ValueError('请先通过当前版本的测试移交审核，再发送测试任务')
        if not os.getenv('TEST_PLATFORM_URL'):raise ValueError('测试平台接口尚未配置；可先导入返回的 Excel 报告')
        if any(row['data'].get('run_id')==rid for row in db.rows(pid,'test_run_result')):
            raise HTTPException(409,'此测试任务已有结果')
        from . import main
        def work():
            with db.connect() as c:
                granted=c.execute('SELECT 1 FROM account_roles WHERE user_id=? AND role=?',(u['id'],'test')).fetchone()
            if not granted:raise ValueError('测试人员权限已撤销')
            filename,blob=send_to_platform(run)
            return import_result(pid,run,blob,filename,u|{'external':True})
        return main.submit(pid,'发送单产品测试任务并导入 Excel',{'run_id':rid,'proposal_id':run['data']['proposal_id']},work,u['id'],u['roles'])

    @app.post('/api/projects/{pid}/test-runs/{rid}/results')
    async def upload_result(pid:str,rid:str,file:UploadFile=File(...),u=Depends(user)):
        access(pid,u,roles=['test']);run=run_record(pid,rid,u)
        name=file_assets.safe_name(file.filename)
        if Path(name).suffix.lower()!='.xlsx':raise ValueError('测试结果仅支持 XLSX 文件')
        blob=await file.read(MAX_REPORT+1)
        return import_result(pid,run,blob,name,u)

    @app.post('/api/projects/{pid}/pilots/upload')
    async def upload_pilot(pid:str,file:UploadFile=File(...),customer:str=Form(...),scenario:str=Form(...),
                           summary:str=Form(...),run_id:str=Form(''),u=Depends(user)):
        access(pid,u,roles=['test'])
        if len(customer.strip())<2 or len(scenario.strip())<2 or len(summary.strip())<2:
            raise ValueError('请填写客户、试点场景和反馈摘要')
        if run_id:run_record(pid,run_id,u)
        name=file_assets.safe_name(file.filename);ext=Path(name).suffix.lower()
        if ext not in PILOT_EXTENSIONS:raise ValueError('试点附件格式不支持')
        blob=await file.read(20_000_001)
        if not blob or len(blob)>20_000_000:raise ValueError('试点附件不能为空且最大 20 MB')
        folder=None
        try:
            with db.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                source=db.add(pid,'pilot_file',{'filename':name,'customer':customer.strip(),'scenario':scenario.strip(),
                    'run_id':run_id,'status':'uploaded'},u['name'],c)
                fid,folder=store_file(pid,name,blob,source['id'],c)
                pilot=db.add(pid,'work_item',{'kind':'pilot','title':'客户试点：'+customer.strip(),
                    'detail':summary.strip(),'source':'测试人员手动上传','owner':u['name'],'status':'pending_review',
                    'scope':scenario.strip(),'customer':customer.strip(),'run_id':run_id,'file_id':fid,
                    'source_ids':[source['id']],'provenance':'manual_upload'},u['name'],c)
            return pilot|{'file_id':fid}
        except Exception:
            if folder:shutil.rmtree(folder,ignore_errors=True)
            raise
