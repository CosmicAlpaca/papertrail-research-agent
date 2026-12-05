"""Read bounded public arXiv PDFs and select question-relevant page passages."""
import io
import re
import unicodedata
from pypdf import PdfReader
from server import arxiv

MAX_PAGES=60

def normalize(text):
    text=unicodedata.normalize('NFKC',text)
    text=re.sub(r'(?<=\w)-\s*\n(?=\w)','',text)
    return re.sub(r'\s+',' ',text).strip()

def extract_pages(data):
    reader=PdfReader(io.BytesIO(data),strict=False)
    if reader.is_encrypted: raise ValueError('The PDF is protected.')
    pages=[]
    for number,page in enumerate(reader.pages[:MAX_PAGES],1):
        text=normalize(page.extract_text() or '')[:16000]
        if len(text)>80:pages.append({'page':number,'text':text})
    return {'pages':pages,'pages_total':len(reader.pages),'pages_read':min(MAX_PAGES,len(reader.pages))}

def select_passages(paper,question,document,budget=48000):
    """Keep pages intact and prioritize actual experiments over introductions."""
    terms=set(re.findall(r'[a-z]{4,}',question.casefold()))-set(re.findall(r'[a-z]{4,}',paper.get('title','').casefold()))-{'paper','papers','which','what','does','their','these','with','from','explain','compare'}
    ranked=[]
    for page in document.get('pages',[]):
        text=normalize(page['text']);lower=text.casefold()
        score=sum(min(lower.count(t),2) for t in terms)
        if page['page']==1:score+=100
        if re.search(r'\b(?:experiments|experimental|evaluation|datasets|limitations|results|conclusion)\b',lower[:1600]) and page['page']>2:score+=25
        if re.search(r'\breferences\b',lower[:120]):score-=50
        ranked.append({**page,'text':text,'score':score})
    selected=[];size=0
    for page in sorted(ranked,key=lambda x:(-x['score'],x['page'])):
        if size>=budget:break
        text=page['text'][:min(10000,budget-size)]
        if len(text)<80:continue
        selected.append({'id':f'page-{page["page"]}','page':page['page'],'text':text});size+=len(text)
    return sorted(selected,key=lambda x:x['page'])

def read_paper(paper,question):
    if paper.get('document_id'):
        # Only server-owned run records may refer to uploads; ownership is also
        # checked at the request boundary before scheduling a reading job.
        from server.db import Session, Document
        with Session() as db:
            document=db.get(Document,paper['document_id'])
            if not document:raise ValueError('Document not available')
            passages=select_passages(paper,question,document.extracted)
            return {'paper_id':paper['id'],'title':paper['title'],'url':paper['url'],
                'pdf_url':paper['url'],'basis':'Uploaded PDF excerpts',
                'pages_total':document.extracted['pages_total'],'pages_read':document.extracted['pages_read'],
                'context_pages':[p['page'] for p in passages],'passages':passages}
    aid=arxiv.paper_arxiv_id(paper)
    if aid:
        key='arxiv:pdf-text:v1:'+aid
        document=arxiv.cache_get(key,ttl=14*86400)
        try:
            if not document:
                document=extract_pages(arxiv.download_pdf(aid))
                if document['pages']:arxiv.cache_put(key,document)
            if document.get('pages'):
                passages=select_passages(paper,question,document)
                return {'paper_id':paper['id'],'title':paper['title'],'url':'https://arxiv.org/abs/'+aid,
                    'pdf_url':'https://arxiv.org/pdf/'+aid,'basis':'PDF excerpts','pages_total':document['pages_total'],
                    'pages_read':document['pages_read'],'context_pages':sorted({x['page'] for x in passages}),'passages':passages}
        except Exception:
            # Parsing/downloading failures never turn metadata into full-text claims.
            error='PDF unavailable; using the abstract.'
    else:error='No verified arXiv PDF; using the abstract.'
    text=normalize(paper['title']+' '+(paper.get('abstract') or ''))
    return {'paper_id':paper['id'],'title':paper['title'],'url':paper.get('url') or paper['id'],
            'basis':'Abstract only','pages_total':None,'pages_read':0,'context_pages':[],
            'notice':error,'passages':[{'id':'abstract','page':None,'text':text[:9000]}]}
