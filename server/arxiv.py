"""Keyless arXiv search, serialized and cached across application requests."""
import hashlib
import json
import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from threading import Lock
from urllib.parse import urlsplit
import httpx
from sqlalchemy.exc import IntegrityError
from server.db import Cache, Session

_gate = Lock()
_last_request = 0.0
_blocked_until = 0.0
MIN_INTERVAL = 3.1
NS = {'a':'http://www.w3.org/2005/Atom','ar':'http://arxiv.org/schemas/atom'}
USER_AGENT = 'PaperTrail/0.2 (+https://github.com/CosmicAlpaca/papertrail-research-agent)'

class ArxivUnavailable(RuntimeError): pass

def cache_get(key, ttl=86400):
    with Session() as db:
        row=db.get(Cache,key)
        return row.payload if row and time.time()-row.created_at<ttl else None

def cache_put(key,payload):
    with Session() as db:
        row=db.get(Cache,key)
        if row: row.payload=payload; row.created_at=time.time()
        else: db.add(Cache(key=key,payload=payload))
        try: db.commit()
        except IntegrityError: db.rollback()

def identifier(value):
    value=str(value or '').strip()
    match=re.search(r'(?:arxiv[.:/]|arxiv\.org/(?:abs|pdf)/)([a-z-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?',value,re.I)
    if match: return match.group(1)
    if re.fullmatch(r'(?:[a-z-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?',value,re.I):
        return re.sub(r'v\d+$','',value)
    return None

def paper_arxiv_id(paper):
    return next((v for v in (identifier(paper.get(k)) for k in ['arxiv_id','id','doi','url','pdf_url']) if v),None)

def retry_seconds(value, default=30):
    try: return max(3,float(value))
    except (TypeError,ValueError):
        try: return max(3,parsedate_to_datetime(value).timestamp()-time.time())
        except (TypeError,ValueError,OverflowError): return default

def _fetch(url,params=None,max_bytes=20_000_000):
    """Caller holds the gate for a single connection, including redirects."""
    global _last_request,_blocked_until
    if time.monotonic()<_blocked_until:
        raise ArxivUnavailable('arXiv is resting; other sources remain available. Please try again shortly.')
    started=time.monotonic()
    try:
        with httpx.Client(timeout=40,headers={'User-Agent':USER_AGENT}) as client:
            for _ in range(4):
                delay=MIN_INTERVAL-(time.monotonic()-_last_request)
                if delay>0:time.sleep(delay)
                _last_request=time.monotonic()
                with client.stream('GET',url,params=params) as response:
                    if response.status_code in {301,302,303,307,308}:
                        target=response.headers.get('location','')
                        if target.startswith('/'): target='https://'+urlsplit(url).netloc+target
                        parsed=urlsplit(target)
                        if parsed.scheme!='https' or parsed.hostname not in {'arxiv.org','export.arxiv.org','www.arxiv.org'}:
                            raise ArxivUnavailable('The paper link could not be verified.')
                        url=target; params=None
                        continue
                    if response.status_code in {429,503}:
                        _blocked_until=time.monotonic()+retry_seconds(response.headers.get('Retry-After'))
                        raise ArxivUnavailable('arXiv is temporarily busy. Cached and other-source results remain available.')
                    if response.status_code!=200:
                        raise ArxivUnavailable(f'arXiv could not return this resource (HTTP {response.status_code}).')
                    chunks=[]; size=0
                    for chunk in response.iter_bytes():
                        if time.monotonic()-started>45:raise ArxivUnavailable('This paper took too long to download. Try again shortly.')
                        size+=len(chunk)
                        if size>max_bytes: raise ArxivUnavailable('This paper exceeds the reading size limit.')
                        chunks.append(chunk)
                    return b''.join(chunks)
        raise ArxivUnavailable('The paper link redirected too many times.')
    except httpx.HTTPError:
        _blocked_until=time.monotonic()+15
        raise ArxivUnavailable('arXiv did not respond in time; other sources remain available.') from None

def query_expression(query,plan):
    # Keep phrases together and prohibit user text from injecting API operators.
    tokens=re.findall(r'"([^"\n]{2,100})"|([\w-]+)',query)
    terms=[a or b for a,b in tokens if (a or b).lower() not in {'and','or','not'}][:14]
    expression=' AND '.join('all:"'+t+'"' for t in terms) or 'all:"research"'
    if plan.get('year_from') or plan.get('year_to'):
        expression+=f" AND submittedDate:[{plan.get('year_from') or 1900}01010000 TO {plan.get('year_to') or 2100}12312359]"
    return expression

def parse_feed(data):
    try: root=ET.fromstring(data)
    except ET.ParseError: raise ArxivUnavailable('arXiv returned an unreadable response.') from None
    rows=[]
    for entry in root.findall('a:entry',NS):
        def txt(name): return re.sub(r'\s+',' ',entry.findtext(name,default='',namespaces=NS)).strip()
        if '/api/errors' in txt('a:id'):raise ArxivUnavailable('arXiv could not process this query; other sources remain available.')
        aid=identifier(txt('a:id'))
        if not aid: continue
        published=txt('a:published'); year=int(published[:4]) if published[:4].isdigit() else None
        doi=txt('ar:doi')
        rows.append({'id':'https://arxiv.org/abs/'+aid,'arxiv_id':aid,'title':txt('a:title'),
            'abstract':txt('a:summary'),'year':year,'published':published,
            'authors':[re.sub(r'\s+',' ',a.findtext('a:name','',NS)) for a in entry.findall('a:author',NS)],
            'doi':'https://doi.org/'+doi if doi else None,'venue':txt('ar:journal_ref') or 'arXiv',
            'citations':None,'open_access':True,'url':'https://arxiv.org/abs/'+aid,
            'pdf_url':'https://arxiv.org/pdf/'+aid,'source':'arXiv','references':[],
            'retracted':bool(re.search(r'withdrawn|retracted',txt('ar:comment'),re.I)),
            'provenance':[],'criteria':[]})
    return rows

def search(query,plan):
    params={'search_query':query_expression(query,plan),'start':0,'max_results':25,'sortBy':'relevance','sortOrder':'descending'}
    key='arxiv:search:'+hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()
    cached=cache_get(key)
    if cached is not None:return cached,True
    with _gate:
        cached=cache_get(key)
        if cached is not None:return cached,True
        try: rows=parse_feed(_fetch('https://export.arxiv.org/api/query',params))
        except ArxivUnavailable:
            old=cache_get(key,ttl=7*86400)
            if old is not None:return [{**r,'cache_stale':True} for r in old],True
            raise
        cache_put(key,rows)
        return rows,False

def download_pdf(aid):
    aid=identifier(aid)
    if not aid:raise ArxivUnavailable('A verified arXiv identifier is needed to read this paper.')
    with _gate: return _fetch('https://arxiv.org/pdf/'+aid)
