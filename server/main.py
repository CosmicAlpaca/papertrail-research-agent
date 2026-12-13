import csv
import hashlib
import hmac
import io
import json
import re
import secrets
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from threading import Lock
from uuid import uuid4
from fastapi import Depends, FastAPI, Header, HTTPException, Request, UploadFile, File
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from server.config import ROOT, IS_VERCEL, settings
from server.db import Base, engine, Session, Workspace, Run, Analysis, Document, token_hash, ensure_schema
from server.schemas import PlanRequest, Plan, Criterion, SearchRequest, Feedback
from server import agent, llm
from server import grounded_chat
from server import analysis as research_analysis
from server import audit, reading, knowledge_graph
from typing import Literal

executor = ThreadPoolExecutor(max_workers=2)
limits = defaultdict(deque)
limit_lock = Lock()

def rate_limit(key, count=20, window=3600):
    with limit_lock:
        q = limits[key]; stamp = time.monotonic()
        while q and stamp-q[0] > window: q.popleft()
        if len(q) >= count: raise HTTPException(429, 'Research budget reached. Please try again later.')
        q.append(stamp)

@asynccontextmanager
async def lifespan(app):
    ensure_schema(engine)
    if not IS_VERCEL:
        with Session() as db:
            for run in db.query(Run).filter(Run.status.in_(['queued', 'running'])).all():
                run.status = 'failed'; run.result = {'error': 'The server restarted during this run. Your search plan is preserved; run it again.'}
            for note in db.query(Analysis).filter(Analysis.status.in_(['queued','running'])).all():
                note.status='failed';note.result={'error':'Analysis was interrupted. Your paper selection is saved; please retry.'}
            db.commit()
    agent.warm_reranker()
    yield

app = FastAPI(title='PaperTrail', lifespan=lifespan)

def current_workspace(authorization: str | None = Header(default=None)):
    ensure_schema(engine)
    if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401, 'Create or restore a workspace first.')
    with Session() as db:
        workspace = db.query(Workspace).filter_by(token_hash=token_hash(authorization[7:])).first()
        if not workspace: raise HTTPException(401, 'Workspace key is invalid.')
        return workspace.id

def owned_run(run_id, workspace_id):
    with Session() as db:
        run = db.get(Run, run_id)
        if not run or run.workspace_id != workspace_id: raise HTTPException(404, 'Search not found in this workspace.')
        return run

def run_json(row):
    return {'id': row.id, 'created_at': row.created_at, 'status': row.status, 'request': row.request,
            'result': row.result, 'events': row.events, 'feedback': row.feedback}

@app.get('/api/status')
def status():
    ensure_schema(engine)
    return {'app': 'PaperTrail', 'platform': 'Vercel Fluid Compute' if IS_VERCEL else 'Server',
            'arxiv_available':True, 'openalex_configured': bool(settings.openalex_api_key),
            'llm_configured': bool(settings.llm_api_key), 'llm_model': settings.llm_model if settings.llm_api_key else None,
            'reranker_ready': agent._model is not None, 'reranker_enabled': settings.reranker_enabled,
            'reranker_model': settings.reranker_model, 'reranker_backend': settings.reranker_backend,
            'database': 'PostgreSQL' if settings.database_url.startswith('postgres') else 'SQLite (local file)',
            'max_api_calls': settings.max_api_calls}

class WorkspaceRequest(BaseModel):
    access_code: str = ''

@app.post('/api/workspaces', status_code=201)
def create_workspace(payload: WorkspaceRequest, request: Request):
    ensure_schema(engine)
    rate_limit('workspace:' + (request.client.host if request.client else 'unknown'), count=10)
    if settings.access_code and not hmac.compare_digest(payload.access_code, settings.access_code):
        raise HTTPException(403, 'Enter the workspace access code.')
    token = secrets.token_urlsafe(32); workspace_id = str(uuid4())
    with Session() as db:
        db.add(Workspace(id=workspace_id, token_hash=token_hash(token))); db.commit()
    return {'id': workspace_id, 'token': token}

def fallback_plan(question):
    stop = {'find','papers','paper','published','from','that','introduce','methods','for','and','the','on','of','to','with','rather','than','only','about','looking','research','i','am','a','an','in','between','after','before'}
    tokens = [t for t in re.findall(r'[\w-]+', question) if t.lower() not in stop and not re.fullmatch(r'\d{4}', t)]
    years = [int(x) for x in re.findall(r'\b(?:19|20)\d{2}\b', question)]
    criteria = []
    # These are suggestions that must be reviewed, never silently imposed.
    for i, part in enumerate(re.split(r';|\n', question)):
        if len(part.strip()) > 8 and len(part.strip()) < 240 and len(criteria) < 5:
            criteria.append(Criterion(id=f'c{i+1}', text=part.strip()))
    return Plan(question=question, queries=[' '.join(tokens[:14]) or question[:250]], criteria=criteria,
                year_from=min(years) if len(years) >= 2 else None, year_to=max(years) if len(years) >= 2 else None,
                planner='reviewable rule-based plan; hosted model unavailable')

@app.post('/api/plan', response_model=Plan)
def plan_search(payload: PlanRequest, workspace_id: str = Depends(current_workspace)):
    rate_limit('plan:' + workspace_id, count=20)
    try:
        raw = llm.make_plan(payload.question)
        return Plan(question=payload.question, queries=raw['queries'],
                    criteria=[Criterion(id=f'c{i+1}', text=text) for i, text in enumerate(raw.get('criteria', []))],
                    year_from=raw.get('year_from'), year_to=raw.get('year_to'), open_access=raw.get('open_access', False), planner=raw.get('_model', settings.llm_model))
    except (llm.LLMUnavailable, ValueError, KeyError, TypeError):
        return fallback_plan(payload.question)

@app.post('/api/runs', status_code=202)
def create_run(payload: SearchRequest, workspace_id: str = Depends(current_workspace)):
    rate_limit('run:' + workspace_id, count=12)
    with Session() as db:
        pending = db.query(Run).filter(Run.status.in_(['queued', 'running'])).count()
        pending += db.query(Analysis).filter(Analysis.status.in_(['queued', 'running'])).count()
        if pending >= 4: raise HTTPException(429, 'The research queue is full. Please wait for an active search to finish.')
        run_id = str(uuid4())
        db.add(Run(id=run_id, workspace_id=workspace_id, request=payload.model_dump(), result={}, events=[], feedback={}))
        db.commit()
    if IS_VERCEL:
        return {'id': run_id, 'deferred': True}
    executor.submit(agent.execute, run_id, payload.model_dump())
    return {'id': run_id}

@app.post('/api/runs/{run_id}/execute')
def execute_run_inline(run_id: str, workspace_id: str = Depends(current_workspace)):
    """Serverless-safe execution endpoint kept alive inside a single Fluid Compute invocation."""
    row = owned_run(run_id, workspace_id)
    if row.status == 'queued':
        agent.execute(run_id, row.request)
    return run_json(owned_run(run_id, workspace_id))

@app.get('/api/runs')
def list_runs(workspace_id: str = Depends(current_workspace)):
    with Session() as db:
        return [{'id': r.id, 'question': r.request['plan']['question'], 'created_at': r.created_at, 'status': r.status}
                for r in db.query(Run).filter_by(workspace_id=workspace_id).order_by(Run.created_at.desc()).limit(50)]

@app.get('/api/runs/{run_id}')
def read_run(run_id: str, workspace_id: str = Depends(current_workspace)):
    return run_json(owned_run(run_id, workspace_id))

class AnalysisRequest(BaseModel):
    question: str = Field(default='Explain the methods, compare the evaluation evidence, and identify limitations.',min_length=5,max_length=1200)
    paper_ids: list[str] = Field(default_factory=list,max_length=4)
    mode: Literal['explain','audit','graph'] = 'explain'
    criteria: list[Criterion] = Field(default_factory=list,max_length=5)

def note_json(row):
    return {'id':row.id,'run_id':row.run_id,'created_at':row.created_at,'status':row.status,'request':row.request,'result':row.result}

@app.post('/api/runs/{run_id}/analysis',status_code=202)
def start_analysis(run_id: str,payload: AnalysisRequest,workspace_id: str=Depends(current_workspace)):
    row=owned_run(run_id,workspace_id)
    if row.status!='complete':raise HTTPException(409,'Wait for the paper search to finish.')
    rate_limit('analysis:'+workspace_id,count=20)
    lookup={p['id']:p for p in row.result.get('papers',[])}
    ids=list(dict.fromkeys(payload.paper_ids)) or list(lookup)[:3]
    if not ids:raise HTTPException(422,'Select at least one paper.')
    if any(id not in lookup for id in ids):raise HTTPException(404,'Select papers from this search.')
    audit_criteria=payload.criteria or row.request.get('plan',{}).get('criteria',[])
    audit_criteria=[c.model_dump() if isinstance(c,Criterion) else c for c in audit_criteria]
    if payload.mode=='audit' and (not audit_criteria or len({c['id'] for c in audit_criteria})!=len(audit_criteria)):
        raise HTTPException(422,'Add one to five distinct inclusion criteria.')
    with Session() as db:
        pending=db.query(Analysis).filter(Analysis.status.in_(['queued','running'])).count()
        pending+=db.query(Run).filter(Run.status.in_(['queued','running'])).count()
        if pending>=4:raise HTTPException(503,'The reading queue is busy. Please try again shortly.')
        note_id=str(uuid4())
        for id in ids:
            if lookup[id].get('document_id'):
                doc=db.get(Document,lookup[id]['document_id'])
                if not doc or doc.workspace_id!=workspace_id:raise HTTPException(404,'Document not available in this workspace.')
        req_question='Eligibility audit' if payload.mode=='audit' else ('Research evidence graph' if payload.mode=='graph' else payload.question)
        db.add(Analysis(id=note_id,run_id=run_id,workspace_id=workspace_id,request={'question':req_question,'paper_ids':ids,'mode':payload.mode,'criteria':audit_criteria},result={}))
        db.commit()
    if IS_VERCEL:
        return {'id':note_id,'deferred':True}
    if payload.mode=='audit':
        original={c['id']:c['text'] for c in row.request['plan']['criteria']}
        comparable={c['id'] for c in audit_criteria if original.get(c['id'])==c['text']}
        selected=[{**lookup[id],'criteria':[c for c in lookup[id].get('criteria',[]) if c['criterion_id'] in comparable]} for id in ids]
        executor.submit(audit.execute,note_id,selected,audit_criteria)
    elif payload.mode=='graph':
        executor.submit(knowledge_graph.execute,note_id,[lookup[id] for id in ids])
    else:executor.submit(research_analysis.execute,note_id,[lookup[id] for id in ids],payload.question)
    return {'id':note_id}

@app.post('/api/runs/{run_id}/analysis/{note_id}/execute')
def execute_analysis_inline(run_id: str, note_id: str, workspace_id: str = Depends(current_workspace)):
    """Serverless-safe inline execution for audit, evidence graph, and explain analyses."""
    row = owned_run(run_id, workspace_id)
    with Session() as db:
        note = db.get(Analysis, note_id)
        if not note or note.run_id != run_id or note.workspace_id != workspace_id:
            raise HTTPException(404, 'Analysis not found.')
        if note.status != 'queued':
            return note_json(note)
        req = note.request
    lookup = {p['id']: p for p in row.result.get('papers', [])}
    ids = req.get('paper_ids', [])
    mode = req.get('mode', 'explain')
    audit_criteria = req.get('criteria', [])
    if mode == 'audit':
        original = {c['id']: c['text'] for c in row.request.get('plan', {}).get('criteria', [])}
        comparable = {c['id'] for c in audit_criteria if original.get(c['id']) == c['text']}
        selected = [{**lookup[i], 'criteria': [c for c in lookup[i].get('criteria', []) if c['criterion_id'] in comparable]} for i in ids if i in lookup]
        audit.execute(note_id, selected, audit_criteria)
    elif mode == 'graph':
        knowledge_graph.execute(note_id, [lookup[i] for i in ids if i in lookup])
    else:
        research_analysis.execute(note_id, [lookup[i] for i in ids if i in lookup], req.get('question', ''))
    with Session() as db:
        return note_json(db.get(Analysis, note_id))

MAX_UPLOAD = 4_200_000 if IS_VERCEL else 20_000_000

def document_paper(doc):
    return {'id':'document:'+doc.id,'document_id':doc.id,'title':doc.title,'authors':[],
        'year':None,'abstract':'First-page excerpt: '+doc.extracted['pages'][0]['text'][:1800],
        'url':'/api/documents/'+doc.id+'/pdf','source':'My PDFs','sources':['My PDFs'],
        'criteria':[],'references':[],'open_access':False}

@app.post('/api/documents',status_code=201)
def upload_document(file: UploadFile=File(...),workspace_id: str=Depends(current_workspace)):
    rate_limit('upload:'+workspace_id,count=20)
    data=file.file.read(MAX_UPLOAD+1)
    if len(data)>MAX_UPLOAD:raise HTTPException(413,'Choose a PDF smaller than 20 MB.')
    if not data.startswith(b'%PDF-'):raise HTTPException(422,'Choose a valid PDF document.')
    digest=hashlib.sha256(data).hexdigest()
    with Session() as db:
        old=db.query(Document).filter_by(workspace_id=workspace_id,digest=digest).first()
        if old:return {'id':old.id,'paper':document_paper(old),'duplicate':True}
        if db.query(Document).filter_by(workspace_id=workspace_id).count()>=20:
            raise HTTPException(409,'This workspace has reached its 20-PDF upload limit.')
    try:extracted=reading.extract_pages(data)
    except Exception:raise HTTPException(422,'This PDF could not be read. Try an unprotected, text-based PDF.') from None
    if not extracted['pages']:raise HTTPException(422,'No readable text was found. OCR is not available yet.')
    filename=(file.filename or 'Research paper').replace('\\','/').rsplit('/',1)[-1]
    title=re.sub(r'\.pdf$','',filename,flags=re.I)[:180] or 'Research paper'
    with Session() as db:
        doc=Document(id=str(uuid4()),workspace_id=workspace_id,title=title,digest=digest,content=data,extracted=extracted)
        db.add(doc);db.commit()
        return {'id':doc.id,'paper':document_paper(doc),'pages':extracted['pages_total']}

@app.get('/api/documents')
def list_documents(workspace_id: str=Depends(current_workspace)):
    with Session() as db:
        return [{
            'id':d.id,'title':d.title,'pages':d.extracted['pages_total'],
            'pages_read':d.extracted.get('pages_read',d.extracted['pages_total']),
            'skipped_pages':len(d.extracted.get('skipped_pages',[])),
            'tables_detected':d.extracted.get('tables_detected',0),
            'size_bytes':len(d.content or b''),
            'created_at':d.created_at,
        } for d in db.query(Document).filter_by(workspace_id=workspace_id).order_by(Document.created_at.desc()).limit(20)]

@app.delete('/api/documents/{document_id}')
def delete_document(document_id: str,workspace_id: str=Depends(current_workspace)):
    with Session() as db:
        doc=db.get(Document,document_id)
        if not doc or doc.workspace_id!=workspace_id:raise HTTPException(404,'Document not found.')
        db.delete(doc);db.commit()
        return {'deleted':True,'id':document_id}

@app.get('/api/documents/{document_id}/pdf')
def get_document_pdf(document_id: str,workspace_id: str=Depends(current_workspace)):
    with Session() as db:
        doc=db.get(Document,document_id)
        if not doc or doc.workspace_id!=workspace_id:raise HTTPException(404,'Document not found.')
        return Response(doc.content,media_type='application/pdf',headers={'Cache-Control':'private, no-store','Content-Disposition':'inline; filename="paper.pdf"','X-Content-Type-Options':'nosniff'})

class DocumentCollection(BaseModel):
    document_ids: list[str] = Field(min_length=1,max_length=4)
    question: str = Field(default='Read and compare my papers',min_length=5,max_length=300)

@app.post('/api/document-collections',status_code=201)
def create_document_collection(payload: DocumentCollection,workspace_id: str=Depends(current_workspace)):
    rate_limit('collection:'+workspace_id,count=20)
    with Session() as db:
        papers=[]
        for id in dict.fromkeys(payload.document_ids):
            doc=db.get(Document,id)
            if not doc or doc.workspace_id!=workspace_id:raise HTTPException(404,'Document not found.')
            papers.append(document_paper(doc))
        id=str(uuid4())
        db.add(Run(id=id,workspace_id=workspace_id,status='complete',request={'kind':'documents','plan':{
            'question':payload.question,'criteria':[],'queries':[],'mode':'fast','open_access':False}},
            result={'papers':papers,'citation_edges':[],'warnings':[],'evidence_basis':'Uploaded PDF excerpts'},events=[],feedback={}))
        db.commit()
    return {'id':id}

@app.get('/api/runs/{run_id}/analysis')
def list_analysis(run_id: str,workspace_id: str=Depends(current_workspace)):
    owned_run(run_id,workspace_id)
    with Session() as db:
        return [note_json(n) for n in db.query(Analysis).filter_by(run_id=run_id,workspace_id=workspace_id).order_by(Analysis.created_at.desc()).limit(15)]

@app.get('/api/runs/{run_id}/analysis/{note_id}')
def read_analysis(run_id: str,note_id: str,workspace_id: str=Depends(current_workspace)):
    owned_run(run_id,workspace_id)
    with Session() as db:
        note=db.get(Analysis,note_id)
        if not note or note.run_id!=run_id or note.workspace_id!=workspace_id:raise HTTPException(404,'Analysis not found.')
        return note_json(note)

@app.post('/api/runs/{run_id}/feedback')
def save_feedback(run_id: str, payload: Feedback, workspace_id: str = Depends(current_workspace)):
    row = owned_run(run_id, workspace_id)
    if payload.paper_id not in {p['id'] for p in row.result.get('papers', [])}: raise HTTPException(404, 'Paper not in this result.')
    with Session() as db:
        row = db.get(Run, run_id)
        row.feedback = {**row.feedback, payload.paper_id: payload.model_dump()}
        db.commit()
    return {'saved': True}

class ChatRequest(BaseModel):
    question: str = Field(min_length=5, max_length=1200)
    paper_ids: list[str] = Field(default_factory=list, max_length=4)
    read_pdfs: bool = False

@app.post('/api/runs/{run_id}/chat')
def chat_with_results(run_id: str, payload: ChatRequest, workspace_id: str = Depends(current_workspace)):
    row = owned_run(run_id, workspace_id)
    rate_limit('chat:' + workspace_id, count=30)
    if row.status != 'complete': raise HTTPException(409, 'Wait for the investigation to finish.')
    try:
        papers = row.result.get('papers', [])
        if payload.paper_ids:
            lookup = {p['id']: p for p in papers}
            selected = [lookup[pid] for pid in dict.fromkeys(payload.paper_ids) if pid in lookup]
            if not selected: raise HTTPException(404, 'Selected papers not found in this search.')
            with Session() as db:
                for p in selected:
                    if p.get('document_id'):
                        doc = db.get(Document, p['document_id'])
                        if not doc or doc.workspace_id != workspace_id: raise HTTPException(404, 'Document not available in this workspace.')
            return grounded_chat.answer(payload.question, selected, read_pdfs=payload.read_pdfs)
        try:
            scores = agent.neural_scores(payload.question, papers) if papers else None
            if scores: papers = [p for _, p in sorted(zip(scores, papers), key=lambda pair: pair[0], reverse=True)]
        except Exception: pass
        return grounded_chat.answer(payload.question, papers, read_pdfs=False)
    except llm.LLMUnavailable as exc:
        raise HTTPException(503, str(exc)) from None

@app.get('/api/runs/{run_id}/export/{format}')
def export_run(run_id: str, format: str, workspace_id: str = Depends(current_workspace)):
    row = owned_run(run_id, workspace_id); papers = row.result.get('papers', [])
    if format == 'json':
        text = json.dumps(run_json(row), ensure_ascii=False, indent=2); media = 'application/json'
    elif format == 'csv':
        out = io.StringIO(); writer = csv.writer(out)
        def cell(value):
            text = '' if value is None else str(value)
            return "'" + text if text.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else text
        writer.writerow(['id', 'title', 'year', 'doi', 'criterion', 'status', 'quote', 'quote_verified'])
        for p in papers:
            for c in p.get('criteria') or [{}]: writer.writerow([cell(v) for v in [p['id'], p['title'], p.get('year'), p.get('doi'), c.get('criterion_id'), c.get('status'), c.get('quote'), c.get('quote_verified')]])
        text = out.getvalue(); media = 'text/csv'
    elif format == 'bib':
        def clean(x): return re.sub(r'[{}\\]', '', str(x or ''))
        text = '\n\n'.join('@article{'+p['id'].rsplit('/', 1)[-1]+',\n  title={'+clean(p['title'])+'},\n  year={'+clean(p.get('year'))+'},\n  doi={'+clean((p.get('doi') or '').replace('https://doi.org/', ''))+'}\n}' for p in papers)
        media = 'text/plain'
    else: raise HTTPException(404, 'Export format not supported.')
    return Response(text, media_type=media, headers={'Content-Disposition': f'attachment; filename="papertrail-{run_id[:8]}.{format}"'})

static = ROOT / 'static'
if not static.exists(): static = ROOT / 'web' / 'dist'
if static.exists():
    app.mount('/assets', StaticFiles(directory=static / 'assets'), name='assets')
    @app.get('/{path:path}')
    def frontend(path: str):
        return FileResponse(static / 'index.html')
