from test_handoffs import client,project

def test_prd_missing_selection_explains_business_step(client):
    pid=project(client)
    r=client.post('/api/projects/'+pid+'/prd/generate',json={'mode':'demo'})
    assert r.status_code==422
    error=r.json()['detail']
    assert error['code']=='missing_prerequisite'
    assert '确认最终功能方案' in error['message']
    assert 'selection' not in error['message']
    assert error['action']=={'page':6,'target':'selection','label':'前往确认最终方案'}
