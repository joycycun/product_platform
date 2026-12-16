"""Add two labelled simulated projects without calling providers or changing accounts.
Run with --apply after reviewing the names printed by the default dry run.
"""
import argparse, hashlib, io, json, sys, shutil
from pathlib import Path
from datetime import date, timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import db
from backend.test_execution import parse_report
from openpyxl import Workbook

TAG='full-lifecycle-demo-v1'
NAMES={'PA':'【全流程模拟】PA 校园带屏广播终端','PBX':'【全流程模拟】PBX Web 与移动 App 改版'}
NOTE='全部为合成演示资料，不代表实际客户、产品指标、人工审批或真实发布。'

def workbook(rows,title='演示表格'):
    w=Workbook();s=w.active;s.title=title
    for row in rows:s.append(row)
    s.freeze_panes='A2'
    for col in s.columns:s.column_dimensions[col[0].column_letter].width=24
    b=io.BytesIO();w.save(b);return b.getvalue()

def seed(owner_name):
    folders=[];results=[]
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        owner=c.execute('SELECT id,name FROM users WHERE name=?',(owner_name,)).fetchone()
        if not owner:raise ValueError('指定演示项目负责人不存在')
        roles=[r['role'] for r in c.execute('SELECT role FROM account_roles WHERE user_id=?',(owner['id'],))]
        lines={r['line'] for r in c.execute('SELECT line FROM line_grants WHERE user_id=?',(owner['id'],))}
        if not {'PA','PBX'}<=lines or 'product' not in roles:raise ValueError('负责人须已有 PA/PBX 和产品角色授权；脚本不会更改账户权限')
        def insert(table,values):
            c.execute(f'INSERT INTO {table} ({",".join(values)}) VALUES ({",".join("?" for _ in values)})',tuple(values.values()))
        def record(pid,kind,data,author='模拟·产品经理'):
            r={'id':db.uid(),'project_id':pid,'kind':kind,'data':data|{'provenance':'demo','demo_seed':TAG},'created_at':db.now(),'author':author}
            insert('records',r|{'data':json.dumps(r['data'],ensure_ascii=False)});return r
        def file(pid,rid,name,content):
            folder=db.FILES/db.uid();folder.mkdir(parents=True);folders.append(folder)
            p=folder/name;p.write_bytes(content.encode() if isinstance(content,str) else content)
            mime={'xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','md':'text/markdown','txt':'text/plain','svg':'image/svg+xml'}.get(p.suffix[1:],'application/octet-stream')
            f=dict(id=db.uid(),project_id=pid,record_id=rid,name=name,path=str(p.relative_to(db.ROOT)),mime=mime,created_at=db.now());insert('files',f);return f
        try:
            for line,name in NAMES.items():
                existing=c.execute("SELECT p.id,p.product_id FROM projects p JOIN records r ON r.project_id=p.id WHERE r.kind='demo_manifest' AND json_extract(r.data,'$.demo_seed')=? AND p.product_line=?",(TAG,line)).fetchone()
                if existing:results.append(dict(line=line,name=name,project_id=existing['id'],product_id=existing['product_id'],status='already_exists'));continue
                if c.execute('SELECT 1 FROM projects WHERE name=?',(name,)).fetchone():raise ValueError('存在同名非本脚本项目，停止以避免覆盖')
                software=line=='PBX';pid=db.uid();product_id=db.uid();model='DEMO-PBX-UC' if software else 'DEMO-PA-SCREEN';now=db.now()
                release_date=(date.today()-timedelta(days=1)).isoformat()
                insert('products',dict(id=product_id,line=line,name=name,model=model,status='on_sale',owner=owner_name,target_scenario='模拟企业统一通信' if software else '模拟校园教室与走廊',origin='new',created_at=now,target_market='内部演示环境'))
                insert('projects',dict(id=pid,name=name,direction='Web管理、移动App、SIP集成、复用PBX平台' if software else 'SIP广播、显示屏、扬声器、警示灯',constraints=NOTE,created_at=now,product_line=line,product_id=product_id,project_type='new',source_version_id=None,target_market='内部演示环境',plan_start=(date.today()-timedelta(days=28)).isoformat(),plan_end=release_date))
                insert('members',dict(project_id=pid,user_id=owner['id'],role='owner'));insert('product_members',dict(product_id=product_id,user_id=owner['id'],role='owner'))
                for role in roles:insert('project_role_grants',dict(project_id=pid,user_id=owner['id'],role=role))
                def rec(kind,data,author='模拟·产品经理'):return record(pid,kind,data,author)
                def work(kind,title,detail,**extra):return rec('work_item',dict(kind=kind,title=title,detail=detail,source='全流程模拟场景',owner=owner_name,status='completed',track='general',source_ids=[])|extra)
                titles=['多角色 Web 管理','移动 App 呼叫与状态','SIP / API 集成','软件升级与回滚'] if software else ['分区广播与优先级','屏幕与警示灯联动','断网恢复与故障上报','扬声器与供电适配']
                descriptions=['管理员与坐席看到不同操作入口，越权操作返回拒绝。','App 可发起与接听呼叫，异常断线给出明确提示。','SIP 注册、呼叫状态与业务 API 数据保持一致。','升级前备份配置，升级失败恢复旧版并保留日志。'] if software else ['支持按区域广播，紧急广播优先于背景音。','广播事件同时驱动显示与灯光，配置优先级可追溯。','网络恢复后重新注册并上报状态，避免重复播放。','复用演示扬声器模块，核对供电、驱动和安装约束。']
                source=rec('feedback_source',{'name':'模拟访谈与设计输入','title':'模拟客户需求访谈','text':'\n'.join(descriptions),'status':'parsed'})
                feedback_file=file(pid,source['id'],'模拟客户反馈.txt',NOTE+'\n'+'\n'.join(descriptions))
                feedbacks=[rec('feedback',dict(quote=d,source='模拟访谈：企业管理员' if software else '模拟访谈：校园广播管理员',source_id=source['id'],customer_key='DEMO-CUSTOMER-'+line)) for d in descriptions]
                work('market_feedback','模拟市场反馈','管理员希望降低部署与维护成本，保留版本兼容性说明。')
                work('support_feedback','模拟售后设计参考','需要清晰的诊断日志和故障恢复路径。')
                work('raw_requirement','模拟原始需求池','已归并四类需求，保留原始访谈文件。',source_ids=[r['id'] for r in feedbacks])
                insert('matches',dict(project_id=pid,source_system='demo-sales',external_id='DEMO-'+line,data=json.dumps({'customer_name':'模拟企业 A' if software else '模拟学校 A','reasons':['存在软件改版需求' if software else '存在分区广播需求'],'source_system':'demo-sales','provenance':'demo'},ensure_ascii=False),updated_at=now))
                competitors=[rec('competitor',dict(brand='模拟厂商 '+str(i+1),model=('DEMO-UC-' if software else 'DEMO-AUDIO-')+str(i+1),url='',summary=NOTE+' '+('支持 Web 管理与移动客户端，功能边界待核对。' if software else '网络广播与可视告警产品对比样例。'),status='candidate_needs_verification')) for i in range(2)]
                baseline=rec('baseline',dict(competitor_id=competitors[0]['id'],competitor=competitors[0]['data'],reason='模拟选择：与目标用户和场景接近',facts=[],unknowns=['本条为模拟竞品，不含真实官网证据'],previous_id=None,impacted_ids=[]))
                tone=rec('product_tone',dict(baseline_id=baseline['id'],target_users='企业管理员与坐席' if software else '校园管理人员',core_value='统一管理与可靠通信' if software else '清晰广播与及时提醒',positioning='演示标准版',design_principles='清晰、可恢复、易运维',differentiation='复用平台减少部署成本',constraints='默认复用已有 PBX 硬件' if software else '规格需经硬件验证',out_of_scope='不扩展无依据的功能',rationale='模拟评审取舍',confirmed=True,status='confirmed',generation_mode='demo',confirmed_by='模拟·产品经理'))
                profile=None
                if software:
                    profile=rec('software_profile',dict(clients=['web','android','ios','server'],user_roles='管理员配置系统；坐席仅管理本人呼叫；审计员只读日志',deployment='演示 PBX 虚拟机与既有硬件平台，灰度部署',compatibility='模拟覆盖 Chrome、Edge、Android、iOS；真实版本支持矩阵待验证',integrations='SIP 注册与呼叫、REST API、事件通知',hardware_strategy='reuse',hardware_baseline='DEMO-PBX-HW-BASE v1，沿用设备和结构，无新增硬件',upgrade_rollback='导出配置→灰度升级→健康检查→失败恢复旧版→核对配置',previous_id=''))
                needs=[]
                for i,(title,detail) in enumerate(zip(titles,descriptions)):
                    needs.append(rec('need',dict(title=title,description=detail,scenario='模拟业务场景',priority='high' if i<2 else 'medium',target_version='DEMO-SW-1.0' if software else 'DEMO-FW-1.0',acceptance_method='按模拟测试流程完成正常、异常和恢复验证',decision_reason='演示确认：纳入首版范围',change_impact='',change_decision='',owner=owner_name,dependencies='',feedback_ids=[feedbacks[i]['id']],allocation={'software':detail,'hardware':'复用既有平台与结构；不做硬件改版' if software else '复用扬声器和主控模块；核对功率、供电与安装空间','interface':'定义 API / SIP 事件、鉴权、错误码与重试' if software else '定义主控与显示、灯光和音频驱动的事件接口','acceptance':'模拟环境验证正常、异常、恢复路径；数值仅为演示'},baseline_id=baseline['id'],tone_id=tone['id'],status='confirmed',knowledge_ids=[])))
                screens=[]
                if software:
                    for i,title in enumerate(['Web 管理控制台','App 呼叫与状态页面']):
                        screens.append(rec('software_screen',dict(title=title,client='web' if i==0 else 'android',user_flow='登录→查看状态→配置或呼叫→显示结果→异常重试',states='加载中、空列表、无权限、离线、成功与失败',permissions='管理员可配置；坐席只操作本人数据',api_contract='GET 状态；POST 操作；401 重新登录；403 明确提示；超时可重试',acceptance='无权限时隐藏操作入口并拒绝接口请求；异常状态可恢复',need_ids=[needs[i]['id']],status='confirmed',previous_id='')))
                # Product knowledge is explicitly pending and unavailable for AI reuse.
                model_id=db.uid();insert('company_models',dict(id=model_id,line=line,model_key=model.lower().replace('-',''),name=name,model=model,created_at=now))
                for index,part in enumerate([None,'PBX 复用运行平台' if software else '扬声器模块','软件通信服务' if software else '主控与灯光驱动']):
                    component_id=db.uid() if part else None
                    if part:insert('company_components',dict(id=component_id,model_id=model_id,scope_type='product',scope_id=product_id,name=part,model='DEMO-COMP-'+str(index),info=NOTE,created_at=now))
                    text=NOTE+'\n'+(part or name)+'：'+('演示兼容平台；性能和真实规格待验证。' if software else '演示标称功率 8W；不代表真实规格。')
                    asset=rec('demo_knowledge_file',{'title':part or name});f=file(pid,asset['id'],('模拟部件-'+str(index) if part else '模拟产品')+'-Datasheet.txt',text)
                    doc=db.uid();insert('company_documents',dict(id=doc,model_id=model_id,component_id=component_id,scope_type='project',scope_id=pid,source_type='upload',source_id=asset['id'],title=(part or name)+' · 模拟资料',version='1',filename=f['name'],path=f['path'],mime=f['mime'],previous_id='',created_at=now,author='模拟·资料管理员'))
                    insert('company_facts',dict(id=db.uid(),document_id=doc,component_id=component_id,kind='specification',name='演示规格状态',value='待核对模拟资料',quote=text.split('\n')[1],page=None,status='pending',reviewed_by='',created_at=now))
                    insert('knowledge_reviews',dict(id=db.uid(),source_id=doc,status='pending',ai_allowed=0,allowed_roles=json.dumps(['product','engineering','support','sales','marketing','test','release']),owner=owner_name,reason=NOTE,reviewer='模拟·资料管理员',created_at=now))
                features=[dict(name=n['data']['title'],need_ids=[n['id']],relationship='新增',premier_behavior='模拟基准，非真实事实',our_behavior=n['data']['description'],rationale='模拟需求确认记录',risks='真实部署与性能需验证') for n in needs]
                document='# '+name+' · 完整功能方案\n\n> '+NOTE+'\n\n## 产品目标\n'+tone['data']['core_value']+'\n\n## 功能与需求覆盖\n'+'\n'.join('### '+n['data']['title']+'\n'+n['data']['description']+'\n软件：'+n['data']['allocation']['software']+'\n硬件：'+n['data']['allocation']['hardware'] for n in needs)+'\n\n## 接口与异常\n统一事件与错误码，超时重试并保存诊断日志。\n\n## 复用策略\n'+('沿用现有 PBX 平台和结构，新增 Web 与 App 软件能力。' if software else '复用演示扬声器、主控与接口模块，实物规格由研发核对。')+'\n\n## 验收与风险\n覆盖正常、异常、权限和恢复路径，模拟验证不能替代真实验收。'
                plan=rec('proposal',dict(name='全需求完整功能方案 · 模拟',document=document,document_format='markdown',features=features,component_recommendations=[],baseline_id=baseline['id'],tone_id=tone['id'],need_ids=[n['id'] for n in needs],feedback_ids=[f['id'] for f in feedbacks],knowledge_ids=[],status='confirmed'))
                rec('review',dict(target_id=plan['id'],discipline='产品',conclusion='通过',comment='模拟评审通过；不代表真实人工批准'))
                rec('selection',dict(proposal_id=plan['id']))
                prd=rec('prd',dict(content=document+'\n\n## PRD 页面与交付\n'+('Web 与 App 共用权限模型；安装包、接口文档、兼容矩阵、升级回滚说明按版本交付。' if software else '设备状态、广播配置、告警查看；设计人员制作 CAD 后上传，演示项目不包含实际 CAD。'),baseline_id=baseline['id'],tone_id=tone['id'],proposal_id=plan['id'],need_ids=[n['id'] for n in needs],knowledge_ids=[],status='approved',note='完整模拟 PRD',base_id=''))
                designs=[]
                for i,title in enumerate(['界面与交互说明','API 与部署说明'] if software else ['软件与控制逻辑说明','硬件与结构约束说明']):
                    r=rec('upload',dict(name='模拟-'+title+'.md',purpose='design',version=1,asset_id=db.uid(),previous_id='',note=NOTE,need_ids=[n['id'] for n in needs],proposal_id=plan['id'],hardware_feature_indexes=list(range(4)),prd_id=prd['id'],status='uploaded'))
                    f=file(pid,r['id'],r['data']['name'],'# '+title+'\n\n'+NOTE+'\n\n'+document+'\n\n本文件为说明文档，不是 CAD 图纸。');rec('upload_file',{'upload_id':r['id'],'file':f});designs.append((r,f))
                    rec('review',dict(target_id=r['id'],discipline='研发',conclusion='通过',comment='模拟文件评审：关联需求和 PRD 齐全'))
                for i,n in enumerate(needs):work('engineering_task','模拟研发：'+n['data']['title'],n['data']['description'],need_ids=[n['id']],target_version='DEMO-1.0',track='software' if software else ['software','hardware','software','structure'][i],software_area=['frontend','app','integration','deployment'][i] if software else '')
                work('technical_assessment','模拟技术评估','复用平台、接口兼容及版本风险已列明；真实验证仍需工程团队执行。',source_ids=[plan['id']])
                handoff=work('test_handoff','模拟测试移交','记录可测试范围和配置，所有结果均为合成。',batch='' if software else 'DEMO-PROTOTYPE-01',device_id='' if software else 'DEMO-DEVICE-01',software_version='DEMO-SW-1.0' if software else 'DEMO-FW-1.0',hardware_version='' if software else 'DEMO-HW-1.0',structure_version='' if software else 'DEMO-ST-1.0',scope='覆盖四类已确认需求',excluded_scope='模拟已知问题：异常状态恢复需验证',source_ids=[prd['id']])
                work('test_handoff_review','模拟测试移交审核','模拟审核通过，配置与范围齐全。',source_ids=[handoff['id']])
                runs=[];issues=[];passed_points=[]
                for round_number in (1,2):
                    points=[dict(id=f'TP-{i+1:03d}',number=i+1,feature_index=i,title=t,steps='模拟执行：'+descriptions[i],expected='符合已确认需求；恢复到可用状态') for i,t in enumerate(titles)]
                    run=rec('test_run',dict(device={'id':product_id,'name':name,'model':model,'line':line,'project_id':pid,'handoff':{**handoff['data'],'id':handoff['id'],'known_issues':handoff['data']['excluded_scope']},'software_context':{'software_profile':profile} if software else {}},features=[{'index':i,**f} for i,f in enumerate(features)],points=points,proposal_id=plan['id'],prd_id=prd['id'],previous_run_id=runs[-1]['id'] if runs else '',status='planned',mode='demo',schema_version=1));runs.append(run)
                    sheet=[['模拟设备测试报告'],['型号',model,'软件版本',handoff['data']['software_version']],['序号','测试项','测试步骤','预期结果','实际结果','备注']]+[[p['number'],p['title'],p['steps'],p['expected'],'失败' if round_number==1 and i==1 else '通过',('模拟缺陷：异常状态未恢复' if round_number==1 and i==1 else '模拟结果；非实际测试')] for i,p in enumerate(points)]
                    blob=workbook(sheet,'模拟测试结果');parsed=parse_report(blob)
                    source=rec('test_result_file',dict(run_id=run['id'],filename=f'模拟测试第{round_number}轮.xlsx',source='合成 Excel',status='uploaded',proposal_id=plan['id']))
                    f=file(pid,source['id'],source['data']['filename'],blob);result_ids=[];round_issues=[]
                    for i,p in enumerate(parsed['points']):
                        result=work('test_result',p['title'],p['notes'],outcome=p['outcome'],raw_outcome=p['raw_outcome'],run_id=run['id'],point_id=points[i]['id'],feature_index=i,steps=p['steps'],expected=p['expected'],sheet=p['sheet'],row=p['row'],source_ids=[run['id'],source['id']],report_file_id=f['id'],case_id='',handoff_id=handoff['id'])
                        result_ids.append(result['id'])
                        if round_number==2:passed_points.append(result)
                        if p['outcome']!='passed':
                            issue=work('issue','模拟问题：'+p['title'],'模拟异常后未恢复，已安排研发定位。',status='open',severity='high',result_id=result['id'],run_id=run['id'],point_id=points[i]['id'],report_file_id=f['id']);issues.append(issue);round_issues.append(issue['id'])
                    summary=rec('test_run_result',dict(run_id=run['id'],file_record_id=source['id'],file_id=f['id'],filename=f['name'],device_model=model,reported_model=model,status='failed' if round_number==1 else 'passed',run_mode='demo',counts={'passed':3 if round_number==1 else 4,'failed':1 if round_number==1 else 0,'pending':0,'blocked':0,'not_run':0},total=4,point_result_ids=result_ids,issue_ids=round_issues,proposal_id=plan['id'],report_metadata=parsed['metadata']))
                for issue in issues:work('issue',issue['data']['title'],'模拟修复异常状态同步逻辑，复测通过。',status='closed',previous_id=issue['id'],result_id=issue['data']['result_id'],severity='high',fix_version='DEMO-1.0-rc2',retest_result_id=passed_points[1]['id'])
                pilot_source=rec('pilot_file',dict(filename='模拟客户试点反馈.txt',customer='模拟企业 A' if software else '模拟学校 A',scenario='代表性用户场景',run_id=runs[-1]['id'],status='uploaded'))
                pf=file(pid,pilot_source['id'],pilot_source['data']['filename'],NOTE+'\n四类功能完成试点演练；后续希望增加批量配置入口。')
                work('pilot','模拟客户试点及反馈','合成试点结果：核心功能可用，建议后续增加批量配置。',scope='模拟现场试点',customer=pilot_source['data']['customer'],run_id=runs[-1]['id'],file_id=pf['id'],source_ids=[pilot_source['id']])
                conclusion=work('test_conclusion','模拟测试结论','首次失败项已修复，第二轮 4/4 通过；不代表真实测试。',source_ids=[summary['id']],outcome='passed',coverage={'confirmed_cases':4,'executed_cases':4,'passed_cases':4,'unresolved_issues':0},risk_decision='所有证据为模拟数据')
                # Parallel release checklist with upload-derived completion.
                checklist_items=[dict(id=db.uid(),title=t,department=d,owner=owner_name,detail=NOTE,due_date=release_date,sheet='模拟发布清单',row=i+2,suggested_role=role) for i,(t,d,role) in enumerate([('软件发布说明' if software else '产品规格说明','产品部','product'),('部署升级与回滚说明' if software else '安装与维护说明','研发部','engineering'),('销售与售后培训资料','市场部','marketing')])]
                excel=workbook([['资料名称','负责部门','负责人','要求','截止日期']]+[[i['title'],i['department'],i['owner'],i['detail'],release_date] for i in checklist_items],'模拟发布清单')
                checklist=rec('release_checklist',dict(filename='模拟发布准备清单.xlsx',digest=hashlib.sha256(excel).hexdigest(),previous_id='',items=checklist_items));cf=file(pid,checklist['id'],'模拟发布准备清单.xlsx',excel);rec('release_checklist_source',{'checklist_id':checklist['id'],'file_id':cf['id']})
                final_files=[f['id'] for _,f in designs]
                for item in checklist_items:
                    role=item['suggested_role'] if item['suggested_role'] in roles else 'product'
                    assignment=rec('release_assignment',dict(item_id=item['id'],department_role=role,assignee_id=owner['id'],due_date=release_date,previous_id='',base_id=''))
                    material=rec('release_material',dict(item_id=item['id'],assignment_id=assignment['id'],uploader_id=owner['id'],department_role=role,filename='模拟-'+item['title']+'.md',version=1))
                    mf=file(pid,material['id'],material['data']['filename'],'# '+item['title']+'\n\n'+NOTE+'\n\n'+document);material['data']['file_id']=mf['id'];c.execute('UPDATE records SET data=? WHERE id=?',(json.dumps(material['data'],ensure_ascii=False),material['id']));final_files.append(mf['id'])
                work('release_check','模拟发布资料检查','清单三项均有模拟上传文件，版本引用齐全。',scope='内部演示发布',source_ids=[checklist['id']])
                release_review=work('release_review','模拟发布评审','仅演示评审状态和引用关系，不代表正式发布授权。',result_id=conclusion['id'],risk_decision=NOTE,source_ids=[prd['id'],conclusion['id'],checklist['id']])
                validation=rec('validation',dict(target_id=designs[0][0]['id'],result='模拟验证通过；非实际工程证据',status='通过'))
                decisions={};stages=['requirements','positioning','scope','solution_prd','development','testing','release_readiness','release']
                for index,stage in enumerate(stages):
                    outputs={'requirements':[f['id'] for f in feedbacks],'positioning':[tone['id']],'scope':[n['id'] for n in needs],'solution_prd':[plan['id'],prd['id']],'development':[r['id'] for r,_ in designs],'testing':[validation['id'],summary['id']],'release_readiness':[checklist['id'],release_review['id']],'release':[prd['id']]}[stage]
                    for track in (['software'] if software else ['software','hardware','structure']) if stage=='development' else ['main']:
                        eid=db.uid();insert('stage_events',dict(id=eid,project_id=pid,stage=stage,track=track,status='completed',owner=owner_name,plan_start=(date.today()-timedelta(days=28-index*3)).isoformat(),plan_end=(date.today()-timedelta(days=max(1,26-index*3))).isoformat(),actual_done=(date.today()-timedelta(days=max(1,26-index*3))).isoformat(),blocker='',reason='全流程模拟阶段完成；非真实审批',output_ids=json.dumps(outputs),decision='',author='模拟·项目负责人',created_at=now))
                for stage,decision,outputs in [('scope','scope_approval',[n['id'] for n in needs]),('solution_prd','technical_feasibility',[plan['id']]),('solution_prd','prd_approval',[prd['id']]),('testing','verification',[validation['id']]),('release_readiness','release_approval',[prd['id']])]:
                    eid=db.uid();decisions[decision]=eid;insert('stage_events',dict(id=eid,project_id=pid,stage=stage,track='main',status='completed',owner=owner_name,plan_start=None,plan_end=None,actual_done=release_date,blocker='',reason='模拟人工决定，不代表真实批准',output_ids=json.dumps(outputs),decision=decision,author='模拟·审批人',created_at=now))
                version=db.uid();snapshot=dict(provenance='demo',demo_seed=TAG,prd_id=prd['id'],baseline_id=baseline['id'],tone_id=tone['id'],design_record_ids=[r['id'] for r,_ in designs],validation_ids=[validation['id']],decision_ids=decisions,final_file_ids=final_files,release_scope='internal',release_review_id=release_review['id'],release_checklist_id=checklist['id'],software_profile_id=profile['id'] if profile else None)
                insert('release_versions',dict(id=version,product_id=product_id,project_id=pid,kind='demo',hardware_version='' if software else 'DEMO-HW-1.0',firmware_version='DEMO-SW-1.0' if software else 'DEMO-FW-1.0',structure_version='' if software else 'DEMO-ST-1.0',released_at=release_date,previous_id=None,change_note='模拟发布：'+NOTE,snapshot=json.dumps(snapshot,ensure_ascii=False),created_at=now,author='模拟·发布负责人',release_scope='internal',target_market='内部演示',plan_release_at=release_date))
                def product_work(kind,data):
                    rid=db.uid();insert('product_work_items',dict(id=rid,product_id=product_id,kind=kind,data=json.dumps(data|{'provenance':'demo','demo_seed':TAG},ensure_ascii=False),created_at=db.now(),author='模拟·售后人员'));return rid
                support=product_work('support_feedback',dict(title='模拟在售反馈：批量配置效率',detail='希望多设备或多账号批量应用配置。',source='模拟客户工单',owner=owner_name,status='open',version_id=version,customer='模拟客户 A',scenario='批量部署与运维',category='improvement',impact='影响配置效率，不影响核心通信',resolution='纳入下个版本评估',file_ids=[]))
                product_work('known_issue',dict(title='模拟已知问题：诊断信息不够清晰',detail='部分异常提示需补充可操作的排查建议。',source='模拟售后复盘',owner=owner_name,status='open',version_id=version))
                product_work('improvement_request',dict(title='模拟下一版本：批量配置与诊断增强',detail='根据在售反馈规划后续迭代范围，尚未创建迭代项目。',source='模拟售后分析',owner=owner_name,status='open',version_id=version,feedback_ids=[support],priority='medium',target_version='DEMO-1.1'))
                rec('demo_manifest',dict(title='全流程模拟数据说明',note=NOTE,product_id=product_id,release_version_id=version,knowledge_model_id=model_id,coverage=['公司知识','竞品','客户反馈','产品基调','需求拆解','功能方案','PRD','研发与设计','测试失败与复测','试点','发布清单','模拟发布','在售迭代']))
                results.append(dict(line=line,name=name,project_id=pid,product_id=product_id,status='created'))
            c.commit()
        except Exception:
            c.rollback()
            for folder in folders:shutil.rmtree(folder,ignore_errors=True)
            raise
    return results

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');parser.add_argument('--owner',default='admin');args=parser.parse_args()
    if not args.apply:
        print(json.dumps({'projects':NAMES,'note':NOTE,'action':'Run with --apply to add these projects'},ensure_ascii=False,indent=2));return
    with db.connect() as c:
        backup=db.ROOT/('platform.db.before-full-lifecycle-demo-'+db.uid()[:8]+'.bak')
        import sqlite3
        with sqlite3.connect(backup) as target:c.backup(target)
    print(json.dumps(seed(args.owner),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
