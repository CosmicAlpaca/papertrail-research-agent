"""Paired context ablation. Gold labels never enter the model payload."""
import hashlib
import json
import time
from pathlib import Path
from server import arxiv, reading, audit
from server.db import Base,engine

def main():
    Base.metadata.create_all(engine)
    root=Path(__file__).parent/'december';out=root/'audit';out.mkdir(exist_ok=True)
    protocol=json.loads((root/'audit-protocol.json').read_text(encoding='utf8'))
    with arxiv._gate:
        papers=arxiv.parse_feed(arxiv._fetch('https://export.arxiv.org/api/query',{'id_list':','.join(protocol['sources'])}))
    for paper in papers:
        aid=paper['arxiv_id'];path=out/(aid+'.json')
        if path.exists():continue
        cases=[c for c in protocol['cases'] if c['paper_arxiv_id']==aid]
        criteria=[{'id':c['criterion_id'],'text':c['criterion']} for c in cases]
        started=time.monotonic()
        abstract={'paper_id':paper['id'],'title':paper['title'],'url':paper['url'],'basis':'Abstract only',
            'context_pages':[],'pages_total':None,'pages_read':0,
            'passages':[{'id':'abstract','page':None,'text':reading.normalize(paper['title']+' '+paper['abstract'])}]}
        before=audit.generate([paper],criteria,sources=[abstract])
        source=reading.read_paper(paper,'; '.join(c['text'] for c in criteria))
        document=arxiv.cache_get('arxiv:pdf-text:v1:'+aid,ttl=14*86400)
        if not document:raise RuntimeError('Full text unavailable; preserve failure, do not replace control.')
        digest=hashlib.sha256(json.dumps(document['pages'],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if digest!=protocol['sources'][aid]['extracted_pages_sha256']:raise RuntimeError('Source snapshot changed: '+aid)
        contextual={**paper,'criteria':[{'criterion_id':r['criterion_id'],'status':r['status']} for r in before['rows']]}
        after=audit.generate([contextual],criteria,sources=[source])
        data={'arxiv_id':aid,'elapsed_seconds':round(time.monotonic()-started,2),'abstract':before,'pdf':after,
              'source_hash_verified':True,'reference_pages_in_context':{c['criterion_id']:c['reference_page'] in source['context_pages'] for c in cases if c['reference_page']}}
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
        print(aid,'abstract/pdf statuses',[r['status'] for r in before['rows']],[r['status'] for r in after['rows']],flush=True)

if __name__=='__main__':main()
