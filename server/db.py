import hashlib
import os
import time
from datetime import datetime, timezone
from threading import Lock
from sqlalchemy import create_engine, Column, String, JSON, Float, LargeBinary
from sqlalchemy.orm import declarative_base, sessionmaker
from server.config import ROOT, IS_VERCEL, settings

if not IS_VERCEL:
    (ROOT / 'work').mkdir(exist_ok=True)
database_url = settings.database_url
if database_url.startswith('postgres://'): database_url = database_url.replace('postgres://', 'postgresql+psycopg://', 1)
elif database_url.startswith('postgresql://'): database_url = database_url.replace('postgresql://', 'postgresql+psycopg://', 1)
engine = create_engine(
    database_url,
    connect_args={'check_same_thread': False, 'timeout': 30} if database_url.startswith('sqlite') else {},
    pool_pre_ping=True,
    **({} if database_url.startswith('sqlite') else {'pool_recycle': 300}),
)
Session = sessionmaker(bind=engine, expire_on_commit=False)
Base = declarative_base()

_schema_ready = False
_schema_lock = Lock()

def ensure_schema(bind_engine=None):
    global _schema_ready
    target = bind_engine or engine
    if _schema_ready and bind_engine is None:
        return
    with _schema_lock:
        if _schema_ready and bind_engine is None:
            return
        Base.metadata.create_all(target)
        if bind_engine is None:
            _schema_ready = True

def now():
    return datetime.now(timezone.utc).isoformat()

class Workspace(Base):
    __tablename__ = 'workspaces'
    id = Column(String, primary_key=True)
    token_hash = Column(String, unique=True, nullable=False)
    created_at = Column(String, default=now)

class Run(Base):
    __tablename__ = 'runs'
    id = Column(String, primary_key=True)
    workspace_id = Column(String, index=True, nullable=False)
    created_at = Column(String, default=now)
    status = Column(String, default='queued')
    request = Column(JSON, default=dict)
    result = Column(JSON, default=dict)
    events = Column(JSON, default=list)
    feedback = Column(JSON, default=dict)

class Cache(Base):
    __tablename__ = 'api_cache'
    key = Column(String, primary_key=True)
    created_at = Column(Float, default=time.time)
    payload = Column(JSON)

class Analysis(Base):
    __tablename__ = 'analyses'
    id = Column(String, primary_key=True)
    run_id = Column(String, index=True, nullable=False)
    workspace_id = Column(String, index=True, nullable=False)
    created_at = Column(String, default=now)
    status = Column(String, default='queued')
    request = Column(JSON, default=dict)
    result = Column(JSON, default=dict)

class Document(Base):
    __tablename__ = 'documents'
    id = Column(String, primary_key=True)
    workspace_id = Column(String, index=True, nullable=False)
    created_at = Column(String, default=now)
    title = Column(String, nullable=False)
    digest = Column(String, index=True, nullable=False)
    content = Column(LargeBinary, nullable=False)
    extracted = Column(JSON, nullable=False)

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def update_run(run_id, **values):
    with Session() as db:
        row = db.get(Run, run_id)
        if row:
            for key, value in values.items():
                setattr(row, key, value)
            db.commit()

def event(run_id, step, message, **detail):
    with Session() as db:
        row = db.get(Run, run_id)
        if row:
            row.events = [*(row.events or []), {'at': now(), 'step': step, 'message': message, **detail}]
            db.commit()
