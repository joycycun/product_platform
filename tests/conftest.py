"""Keep every test collection and TestClient run away from the mounted live database."""
import os
import sys
import tempfile
from pathlib import Path

test_root=Path(tempfile.mkdtemp(prefix='platform2-pytest-isolated-'))
os.environ['DATA_DIR']=str(test_root)
os.environ['BOOTSTRAP_PASSWORD']='test-password-123'
os.environ['BOOTSTRAP_PRODUCT_LINES']='PA'
os.environ['BOOTSTRAP_BUSINESS_ROLES']='product,engineering'
os.environ['COOKIE_SECURE']='false'

# A plugin may import backend.db before test modules are collected.
if module:=sys.modules.get('backend.db'):
    module.ROOT=test_root
    module.FILES=test_root/'files'
    module.FILES.mkdir(exist_ok=True)

def pytest_sessionstart(session):
    from backend import db
    if db.ROOT.resolve()!=test_root.resolve():
        raise RuntimeError('测试数据库未隔离，停止运行以保护现有资料')
