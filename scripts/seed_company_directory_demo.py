"""Seed isolated screenshot data only. Set DATA_DIR to a disposable directory."""
import io, json, os, time
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, StreamObject
from fastapi.testclient import TestClient
from backend.main import app
from backend import adapters, db

if not os.getenv('DATA_DIR') or db.ROOT.resolve()==(db.ROOT.parent/'data').resolve():
    raise SystemExit('Set DATA_DIR to an isolated screenshot directory')

def pdf():
    writer=PdfWriter()
    for text in ('SP-8 rated power 8W','SP-8 frequency response 300Hz to 8kHz'):
        page=writer.add_blank_page(width=612,height=792)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
        stream=StreamObject();stream._data=f'BT /F1 12 Tf 72 720 Td ({text}) Tj ET'.encode()
        page[NameObject('/Contents')]=writer._add_object(stream)
    buffer=io.BytesIO();writer.write(buffer);return buffer.getvalue()

original_config=adapters.config;original_model_json=adapters.model_json
adapters.config=lambda:{'model':'ready','model_data_allowed':True}
def synthetic_extract(task,context,schema):
    if context.get('component_id'):
        return {'facts':[{'kind':'specification','name':'额定功率','value':'8W','quote':'SP-8 rated power 8W'},
                         {'kind':'performance','name':'频率响应','value':'300Hz–8kHz','quote':'SP-8 frequency response 300Hz to 8kHz'}]}
    return {'facts':[{'kind':'product','name':'目标场景','value':'走廊广播','quote':'A300 network audio terminal for corridor announcements.'}]}
adapters.model_json=synthetic_extract

def wait_job(client,result):
    jid=result['next_job']['job_id']
    for _ in range(100):
        state=client.get('/api/jobs/'+jid).json()
        if state['status']=='completed':return state['result']
        if state['status']=='failed':raise RuntimeError(state['error'])
        time.sleep(.05)
    raise RuntimeError('Extraction timed out')

with TestClient(app) as client:
    username=os.getenv('BOOTSTRAP_USER','knowledge-ui')
    password=os.getenv('BOOTSTRAP_PASSWORD','knowledge-ui-password')
    login=client.post('/api/auth/login',json={'name':username,'password':password})
    assert login.status_code==200,login.text
    project=client.post('/api/projects',json={'product_line':'PA','name':'演示：公司知识库整理','direction':'网络广播、扬声器'}).json()
    pid=project['id']
    model=client.post('/api/company-directory',json={'project_id':pid,'name':'演示 A300 网络广播终端','model':'DEMO-A300',
        'summary':'用于走廊广播的合成示例型号；展示产品与部件 Datasheet、来源版本和核对状态。'}).json()
    mid=model['id']
    part=client.post(f'/api/company-directory/{mid}/components',json={'project_id':pid,'name':'扬声器模块','model':'SP-8',
        'info':'声学输出部件；额定功率与频率响应以 Datasheet 原文为准。'}).json()
    product_doc=client.post(f'/api/company-directory/{mid}/documents',files={'file':('A300-product.txt',
        b'A300 network audio terminal for corridor announcements.','text/plain')},data={'project_id':pid}).json()
    wait_job(client,product_doc)
    component_doc=client.post(f'/api/company-directory/{mid}/documents',files={'file':('SP-8-datasheet.pdf',pdf(),'application/pdf')},
        data={'project_id':pid,'component_id':part['id']}).json()
    wait_job(client,component_doc)
    detail=client.get('/api/company-directory/'+mid).json()
    for document in detail['documents']:
        for fact in document['facts']:
            if document['component_id'] is None or fact['name']=='额定功率':
                response=client.post(f"/api/company-directory/{mid}/facts/{fact['id']}/review",json={'status':'verified'})
                assert response.status_code==200,response.text
        response=client.post('/api/knowledge/'+document['id']+'/controls',json={'status':'verified',
            'ai_allowed':bool(document['component_id']),'allowed_roles':['product','engineering'],
            'owner':'演示资料责任人','reason':'已核对示例文件中的逐字引句和版本'})
        assert response.status_code==200,response.text
    legacy={'name':'演示 A300 网络广播终端','model':'DEMO-A300','quote':'A300 演示控制板',
        'components':[{'name':'控制板','model':'CTRL-1','quote':'A300 演示控制板','attributes':[]}]}
    db.add(pid,'product_catalog',{'source_id':'legacy-demo','source_title':'历史解析记录','source_version':'0.9','products':[legacy]},'演示')
    result=client.get('/api/company-directory').json()
    assert len([row for row in result if row['model']=='DEMO-A300'])==1
    print(json.dumps({'project_id':pid,'model_id':mid,'component_id':part['id']},ensure_ascii=False))

adapters.config=original_config;adapters.model_json=original_model_json
