from backend import db
from test_handoffs import client, project


def test_duplicate_cleanup(client):
    pid = project(client)
    root = '/api/projects/' + pid
    mid = client.post('/api/company-directory', json=dict(project_id=pid, name='广播终端', model='S1')).json()['id']
    parts = '/api/company-directory/' + mid + '/components'
    payload = dict(project_id=pid, name='PA Speaker', model='SQ10', info='音频')
    part = client.post(parts, json=payload).json()
    assert client.post(parts, json=payload | dict(name='pa   speaker', model='ＳＱ10')).json()['id'] == part['id']
    other = client.post(parts, json=payload | dict(model='SQ11')).json()
    outputs = [db.add(pid,'need',dict(title=t))['id'] for t in ['音质','音量']]
    approval = dict(stage='scope', status='completed', decision='scope_approval', owner='admin',
                    reason='核对通过', output_ids=outputs)
    stages = root + '/stages'
    event = client.post(stages,json=approval).json()
    assert client.post(stages,json=approval | dict(output_ids=outputs[::-1])).json()['id'] == event['id']
    with db.connect() as c:
        assert c.execute('SELECT count(*) FROM stage_events').fetchone()[0] == 1
        assert c.execute('SELECT count(*) FROM company_notes WHERE component_id=?',(part['id'],)).fetchone()[0] == 1
        c.execute("""INSERT INTO stage_events SELECT 'newer',project_id,stage,track,status,owner,plan_start,
                     plan_end,actual_done,blocker,reason,output_ids,decision,author,created_at FROM stage_events""")
        c.execute("UPDATE account_settings SET role='member'")
    assert client.delete(stages+'/'+event['id']).status_code == 403
    assert client.delete(parts+'/'+part['id']).status_code == 403
    with db.connect() as c:
        c.execute("UPDATE account_settings SET role='admin'")
    assert client.delete(stages+'/newer').status_code == 409
    assert client.delete(stages+'/'+event['id']).status_code == 200
    history = next(s['history'] for s in client.get(root+'/timeline').json()['stages'] if s['stage']=='scope')
    assert [e['id'] for e in history] == ['newer']
    assert client.delete(parts+'/'+part['id']).status_code == 200
    assert client.get(parts+'/'+part['id']).status_code == 404
    assert client.get(parts+'/'+other['id']).status_code == 200
