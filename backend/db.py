import json, os, sqlite3, uuid
from contextvars import ContextVar
from pathlib import Path
from datetime import datetime, timezone
ROOT = Path(os.getenv('DATA_DIR', str(Path(__file__).resolve().parent.parent / 'data')))
ROOT.mkdir(parents=True, exist_ok=True)
FILES = ROOT / 'files'
FILES.mkdir(exist_ok=True)
job_actor=ContextVar('job_actor',default=None)
job_roles=ContextVar('job_roles',default=())
def now(): return datetime.now(timezone.utc).isoformat()
def uid(): return uuid.uuid4().hex

def connect():
    c=sqlite3.connect(ROOT / 'platform.db', timeout=30)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('PRAGMA foreign_keys=ON')
    return c

def init():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS migrations(version INTEGER PRIMARY KEY);
        INSERT OR IGNORE INTO migrations VALUES(1);
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,name TEXT UNIQUE NOT NULL,password TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id TEXT NOT NULL,expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,direction TEXT NOT NULL,constraints TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS part_analyses(
            project_id TEXT REFERENCES projects(id) ON DELETE CASCADE, root TEXT, task_id TEXT,
            prd_id TEXT, plan_id TEXT, revision TEXT, analyzed_at TEXT, mode TEXT,
            PRIMARY KEY(project_id,root));
        CREATE TABLE IF NOT EXISTS part_choices(
            id TEXT PRIMARY KEY, project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,
            root TEXT, model_key TEXT, snapshot TEXT, change TEXT, previous TEXT, decisions TEXT,
            UNIQUE(project_id,root,model_key));
        CREATE TABLE IF NOT EXISTS engineering_drafts(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            batch TEXT NOT NULL, revision INTEGER NOT NULL, state TEXT NOT NULL, data TEXT NOT NULL,
            author TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS engineering_drafts_project ON engineering_drafts(project_id,state);
        CREATE TABLE IF NOT EXISTS members(project_id TEXT,user_id TEXT,role TEXT NOT NULL,PRIMARY KEY(project_id,user_id));
        CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,kind TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL,author TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS records_project_kind ON records(project_id,kind);
        CREATE TABLE IF NOT EXISTS matches(project_id TEXT,source_system TEXT,external_id TEXT,data TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(project_id,source_system,external_id));
        CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,project_id TEXT,source_system TEXT,external_id TEXT,received_at TEXT);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,project_id TEXT,kind TEXT,status TEXT,input TEXT,result TEXT,error TEXT,created_at TEXT,finished_at TEXT);
        CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,project_id TEXT,record_id TEXT,name TEXT,path TEXT,mime TEXT,created_at TEXT);
        CREATE TABLE IF NOT EXISTS record_archives(record_id TEXT PRIMARY KEY,project_id TEXT NOT NULL,archived_at TEXT NOT NULL,archived_by TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS translation_cache(project_id TEXT NOT NULL,source_hash TEXT NOT NULL,english TEXT NOT NULL,PRIMARY KEY(project_id,source_hash));
        ''')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS account_settings(user_id TEXT PRIMARY KEY,role TEXT NOT NULL DEFAULT 'member',active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS admin_audit(id TEXT PRIMARY KEY,actor TEXT,action TEXT,target_id TEXT,created_at TEXT);
        INSERT OR IGNORE INTO migrations VALUES(2);
        ''')
        if not c.execute('SELECT 1 FROM migrations WHERE version=3').fetchone():
            # Existing projects stay unclassified. No line or product is inferred from a name.
            columns={r['name'] for r in c.execute('PRAGMA table_info(projects)')}
            for name,definition in [('product_line','TEXT'),('product_id','TEXT'),('project_type',"TEXT NOT NULL DEFAULT 'legacy'"),('source_version_id','TEXT')]:
                if name not in columns:c.execute(f'ALTER TABLE projects ADD COLUMN {name} {definition}')
            c.executescript('''
            CREATE TABLE IF NOT EXISTS product_lines(code TEXT PRIMARY KEY,name TEXT NOT NULL);
            INSERT OR IGNORE INTO product_lines VALUES('PA','PA');
            INSERT OR IGNORE INTO product_lines VALUES('PBX','PBX');
            CREATE TABLE IF NOT EXISTS line_grants(user_id TEXT NOT NULL,line TEXT NOT NULL,PRIMARY KEY(user_id,line));
            CREATE TABLE IF NOT EXISTS account_roles(user_id TEXT NOT NULL,role TEXT NOT NULL,PRIMARY KEY(user_id,role));
            CREATE TABLE IF NOT EXISTS products(id TEXT PRIMARY KEY,line TEXT NOT NULL,name TEXT NOT NULL,model TEXT NOT NULL,status TEXT NOT NULL,owner TEXT NOT NULL,target_scenario TEXT NOT NULL,origin TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS product_members(product_id TEXT NOT NULL,user_id TEXT NOT NULL,role TEXT NOT NULL,PRIMARY KEY(product_id,user_id));
            CREATE TABLE IF NOT EXISTS project_role_grants(project_id TEXT NOT NULL,user_id TEXT NOT NULL,role TEXT NOT NULL,PRIMARY KEY(project_id,user_id,role));
            CREATE TABLE IF NOT EXISTS release_versions(id TEXT PRIMARY KEY,product_id TEXT NOT NULL,project_id TEXT,kind TEXT NOT NULL,hardware_version TEXT NOT NULL,firmware_version TEXT NOT NULL,released_at TEXT,previous_id TEXT,change_note TEXT NOT NULL,snapshot TEXT NOT NULL,created_at TEXT NOT NULL,author TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS product_files(id TEXT PRIMARY KEY,product_id TEXT NOT NULL,version_id TEXT,category TEXT NOT NULL,name TEXT NOT NULL,path TEXT NOT NULL,mime TEXT NOT NULL,file_version INTEGER NOT NULL,previous_id TEXT,uploader TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS product_feedback(id TEXT PRIMARY KEY,product_id TEXT NOT NULL,version_id TEXT,source TEXT NOT NULL,quote TEXT NOT NULL,issue TEXT NOT NULL,status TEXT NOT NULL,submitted_by TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS stage_events(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,stage TEXT NOT NULL,track TEXT NOT NULL,status TEXT NOT NULL,owner TEXT NOT NULL,plan_start TEXT,plan_end TEXT,actual_done TEXT,blocker TEXT NOT NULL,reason TEXT NOT NULL,output_ids TEXT NOT NULL,decision TEXT NOT NULL,author TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS products_line ON products(line);
            CREATE INDEX IF NOT EXISTS release_product ON release_versions(product_id);
            CREATE INDEX IF NOT EXISTS product_files_product ON product_files(product_id);
            CREATE INDEX IF NOT EXISTS stage_events_project ON stage_events(project_id);
            INSERT OR IGNORE INTO account_roles SELECT user_id,role FROM account_settings WHERE role IN ('sales','marketing');
            INSERT OR IGNORE INTO migrations VALUES(3);
            ''')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS product_catalogs(id TEXT PRIMARY KEY,product_id TEXT NOT NULL,source_file_id TEXT NOT NULL,data TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS product_jobs(id TEXT PRIMARY KEY,product_id TEXT NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL,result TEXT,error TEXT,created_at TEXT NOT NULL,finished_at TEXT);
        CREATE INDEX IF NOT EXISTS product_catalogs_product ON product_catalogs(product_id);
        INSERT OR IGNORE INTO migrations VALUES(4);
        ''')
        if 'active_line' not in {r['name'] for r in c.execute('PRAGMA table_info(sessions)')}:
            c.execute('ALTER TABLE sessions ADD COLUMN active_line TEXT')
        c.execute('INSERT OR IGNORE INTO migrations VALUES(5)')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS product_file_reviews(id TEXT PRIMARY KEY,product_id TEXT NOT NULL,file_id TEXT NOT NULL,
            discipline TEXT NOT NULL,conclusion TEXT NOT NULL,comment TEXT NOT NULL,reviewer TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS product_file_reviews_file ON product_file_reviews(file_id);
        INSERT OR IGNORE INTO migrations VALUES(6);
        ''')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS product_translation_cache(product_id TEXT NOT NULL,source_hash TEXT NOT NULL,
            english TEXT NOT NULL,PRIMARY KEY(product_id,source_hash));
        INSERT OR IGNORE INTO migrations VALUES(7);
        ''')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS product_work_items(id TEXT PRIMARY KEY,product_id TEXT NOT NULL,kind TEXT NOT NULL,
            data TEXT NOT NULL,created_at TEXT NOT NULL,author TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS product_work_items_product ON product_work_items(product_id,kind);
        INSERT OR IGNORE INTO migrations VALUES(8);
        ''')
        if not c.execute('SELECT 1 FROM migrations WHERE version=9').fetchone():
            for table,fields in {'projects':{'target_market':'TEXT NOT NULL DEFAULT ""','plan_start':'TEXT','plan_end':'TEXT'},
                                 'products':{'target_market':'TEXT NOT NULL DEFAULT ""'},
                                 'release_versions':{'structure_version':'TEXT NOT NULL DEFAULT ""','release_scope':'TEXT NOT NULL DEFAULT ""',
                                                     'target_market':'TEXT NOT NULL DEFAULT ""','plan_release_at':'TEXT'}}.items():
                columns={r['name'] for r in c.execute(f'PRAGMA table_info({table})')}
                for name,definition in fields.items():
                    if name not in columns:c.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')
            c.execute('INSERT INTO migrations VALUES(9)')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS knowledge_reviews(id TEXT PRIMARY KEY,source_id TEXT NOT NULL,status TEXT NOT NULL,
            ai_allowed INTEGER NOT NULL,allowed_roles TEXT NOT NULL,owner TEXT NOT NULL,reason TEXT NOT NULL,
            reviewer TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS knowledge_reviews_source ON knowledge_reviews(source_id);
        INSERT OR IGNORE INTO migrations VALUES(10);
        ''')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS project_approvers(project_id TEXT NOT NULL,decision TEXT NOT NULL,user_id TEXT NOT NULL,
            PRIMARY KEY(project_id,decision,user_id));
        INSERT OR IGNORE INTO migrations VALUES(11);
        ''')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS company_models(id TEXT PRIMARY KEY,line TEXT NOT NULL,model_key TEXT NOT NULL,
            name TEXT NOT NULL,model TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(line,model_key));
        CREATE TABLE IF NOT EXISTS company_notes(id TEXT PRIMARY KEY,model_id TEXT NOT NULL,component_id TEXT,
            scope_type TEXT NOT NULL,scope_id TEXT NOT NULL,summary TEXT NOT NULL,created_at TEXT NOT NULL,author TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS company_components(id TEXT PRIMARY KEY,model_id TEXT NOT NULL,scope_type TEXT NOT NULL,
            scope_id TEXT NOT NULL,name TEXT NOT NULL,model TEXT NOT NULL,info TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS company_documents(id TEXT PRIMARY KEY,model_id TEXT NOT NULL,component_id TEXT,
            scope_type TEXT NOT NULL,scope_id TEXT NOT NULL,source_type TEXT NOT NULL,source_id TEXT NOT NULL,
            title TEXT NOT NULL,version TEXT NOT NULL,filename TEXT NOT NULL,path TEXT NOT NULL,mime TEXT NOT NULL,
            previous_id TEXT NOT NULL,created_at TEXT NOT NULL,author TEXT NOT NULL,UNIQUE(model_id,source_type,source_id));
        CREATE TABLE IF NOT EXISTS company_facts(id TEXT PRIMARY KEY,document_id TEXT NOT NULL,component_id TEXT,
            kind TEXT NOT NULL,name TEXT NOT NULL,value TEXT NOT NULL,quote TEXT NOT NULL,page INTEGER,
            status TEXT NOT NULL,reviewed_by TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS removed_components(
            component_id TEXT PRIMARY KEY REFERENCES company_components(id) ON DELETE CASCADE,
            removed_by TEXT NOT NULL, removed_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS removed_approvals(
            event_id TEXT PRIMARY KEY REFERENCES stage_events(id) ON DELETE CASCADE,
            removed_by TEXT NOT NULL, removed_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS company_document_highlights(
            document_id TEXT NOT NULL REFERENCES company_documents(id) ON DELETE CASCADE,
            language TEXT NOT NULL, fingerprint TEXT NOT NULL, points TEXT NOT NULL,
            PRIMARY KEY(document_id,language));
        CREATE INDEX IF NOT EXISTS company_documents_model ON company_documents(model_id);
        CREATE INDEX IF NOT EXISTS company_facts_document ON company_facts(document_id);
        INSERT OR IGNORE INTO migrations VALUES(12);
        ''')
        from . import company_directory
        company_directory.sync_legacy(c)
        c.execute("UPDATE jobs SET status='failed',error='服务重启，任务中断；请重新提交',finished_at=? WHERE status IN ('queued','running')",(now(),))
        c.execute("UPDATE product_jobs SET status='failed',error='服务重启，任务中断；请重新提交',finished_at=? WHERE status IN ('queued','running')",(now(),))

def add(project,kind,data,author='system',c=None):
    row=dict(id=uid(),project_id=project,kind=kind,data=data,created_at=now(),author=author)
    def run(conn):
        actor_id=job_actor.get()
        if actor_id and not conn.execute('''SELECT 1 FROM projects p JOIN members m ON m.project_id=p.id
            JOIN line_grants g ON g.user_id=m.user_id AND g.line=p.product_line
            LEFT JOIN account_settings a ON a.user_id=m.user_id
            WHERE p.id=? AND m.user_id=? AND COALESCE(a.active,1)=1''',(project,actor_id)).fetchone():
            raise ValueError('后台任务的项目或产品线权限已撤销')
        if actor_id and any(not conn.execute('SELECT 1 FROM account_roles WHERE user_id=? AND role=?',(actor_id,role)).fetchone() for role in job_roles.get()):
            raise ValueError('后台任务的业务角色权限已撤销')
        inserted=conn.execute('INSERT INTO records SELECT ?,?,?,?,?,? WHERE EXISTS(SELECT 1 FROM projects WHERE id=?)',
            (row['id'],project,kind,json.dumps(data,ensure_ascii=False),row['created_at'],author,project))
        if inserted.rowcount!=1:raise ValueError('项目已删除，无法写入记录')
    if c is not None:run(c)
    else:
        with connect() as conn:run(conn)
    return row

def rows(project,kind=None):
    with connect() as c:
        rs=c.execute('SELECT r.* FROM records r LEFT JOIN record_archives a ON a.record_id=r.id WHERE r.project_id=? AND a.record_id IS NULL'+(' AND r.kind=?' if kind else '')+' ORDER BY r.rowid',(project,kind) if kind else (project,)).fetchall()
    return [dict(r)|{'data':json.loads(r['data'])} for r in rs]

def archive(project,rids,actor):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        for rid in rids:
            row=c.execute('SELECT id FROM records WHERE id=? AND project_id=?',(rid,project)).fetchone()
            if not row:raise ValueError('对象不存在或不属于当前项目')
            c.execute('INSERT OR IGNORE INTO record_archives VALUES(?,?,?,?)',(rid,project,now(),actor))

def record(rid,project,kind=None):
    with connect() as c:r=c.execute('SELECT * FROM records WHERE id=? AND project_id=?',(rid,project)).fetchone()
    if not r or (kind and r['kind']!=kind):raise ValueError('对象不存在或不属于当前项目')
    return dict(r)|{'data':json.loads(r['data'])}

def latest(project,kind):
    rr=rows(project,kind)
    return rr[-1] if rr else None

def audit(project,actor,action,detail):return add(project,'audit',dict(action=action,detail=detail),actor)
