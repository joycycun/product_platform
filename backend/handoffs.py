"""Resolve delivery snapshots without rewriting historical integration records."""
from . import db
VERSION_FIELDS=('software_version','hardware_version','structure_version','device_id','batch')

def resolved(data,rows):
    legacy=next((r['data'] for r in rows if r['id']==data.get('prototype_id') and r['kind']=='work_item' and r['data'].get('kind')=='prototype_integration'),{})
    return {**data,**{key:data.get(key) or legacy.get(key,'') for key in VERSION_FIELDS}}

def latest(pid):
    rows=db.rows(pid,'work_item');replaced={r['data'].get('previous_id') for r in rows}
    row=next((r for r in reversed(rows) if r['data'].get('kind')=='test_handoff' and r['id'] not in replaced),None)
    if not row:return None
    data=resolved(row['data'],rows)
    return {'id':row['id'],**{key:data.get(key,'') for key in VERSION_FIELDS},'known_issues':data.get('excluded_scope',''),
            'scope':data.get('scope',''),'status':data.get('status',''),'legacy_prototype_id':data.get('prototype_id','')}
