import os, tempfile
from pathlib import Path
TEMP=tempfile.TemporaryDirectory()
os.environ['DATABASE_URL']=os.environ.get('TEST_DATABASE_URL','sqlite:///'+str(Path(TEMP.name)/'test.db'))
os.environ['REDIS_URL']=os.environ.get('TEST_REDIS_URL','')
os.environ['UPLOAD_DIR']=str(Path(TEMP.name)/'uploads')
os.environ['JWT_SECRET']='tests-only-secret-long-enough-for-hs256'
import pytest
from fastapi.testclient import TestClient
from app.db import Base, engine, Session, seed
from app.main import app
from app import live
@pytest.fixture
def client():
    Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
    with Session() as db: seed(db)
    if live.client: live.client.flushdb() # dedicated TEST_REDIS_URL only
    with TestClient(app) as c: yield c
