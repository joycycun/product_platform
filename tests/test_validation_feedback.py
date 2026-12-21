from test_handoffs import client,project

def test_prd_missing_selection_explains_business_step(client):
    pid=project(client)
    from io import BytesIO
    from docx import Document
    document=Document();document.add_paragraph('人工 PRD');buffer=BytesIO();document.save(buffer)
    r=client.post('/api/projects/'+pid+'/prd/import',files={'file':('PRD.docx',buffer.getvalue())})
    assert r.status_code==422
    error=r.json()['detail']
    assert error['code']=='missing_prerequisite'
    assert '确认最终功能方案' in error['message']
    assert 'selection' not in error['message']
    assert error['action']=={'page':6,'target':'selection','label':'前往确认最终方案'}

def test_prd_generation_disabled(client):
    pid=project(client)
    response=client.post('/api/projects/'+pid+'/prd/generate',json={'mode':'live'})
    assert response.status_code==410
    assert '手动上传' in response.json()['detail']
