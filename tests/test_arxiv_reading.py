import io
import httpx
import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
from server import arxiv,analysis,reading
from server.agent import merge_papers

FEED=b'''<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom"><entry><id>http://arxiv.org/abs/2010.05788v2</id><title>PGM-Explainer: Probabilistic Graphical Models</title><summary>We evaluate explanations on real-world graphs.</summary><published>2020-10-12T00:00:00Z</published><author><name>Example Author</name></author><arxiv:doi>10.1234/example</arxiv:doi></entry></feed>'''

def test_arxiv_feed_normalizes_ids_and_merges_cross_source_versions():
    row=arxiv.parse_feed(FEED)[0]
    assert row['arxiv_id']=='2010.05788' and row['year']==2020
    assert row['pdf_url']=='https://arxiv.org/pdf/2010.05788'
    other={**row,'id':'https://openalex.org/W123','arxiv_id':None,'source':'OpenAlex','references':['https://openalex.org/W9']}
    papers=merge_papers([('arxiv',[row]),('semantic',[other])])
    assert len(papers)==1 and len(papers[0]['aliases'])==2
    assert papers[0]['sources']==['arXiv','OpenAlex']
    assert papers[0]['references']==other['references']

def test_arxiv_rate_limit_respects_retry_after_without_hammering(monkeypatch):
    monkeypatch.setattr(arxiv,'_blocked_until',0)
    monkeypatch.setattr(arxiv,'_last_request',0)
    monkeypatch.setattr(arxiv,'cache_get',lambda *args,**kw:None)
    monkeypatch.setattr(arxiv.time,'sleep',lambda *args:None)
    calls=[];original=httpx.Client
    def handle(request):
        calls.append(request)
        return httpx.Response(429,headers={'Retry-After':'600'})
    monkeypatch.setattr(arxiv.httpx,'Client',lambda **kwargs:original(transport=httpx.MockTransport(handle)))
    for query in ['graph explanation','prompt tuning']:
        with pytest.raises(arxiv.ArxivUnavailable):arxiv.search(query,{})
    assert len(calls)==1

def test_arxiv_identifier_rejects_arbitrary_fetch_targets():
    assert arxiv.identifier('https://doi.org/10.48550/arXiv.1903.03894')=='1903.03894'
    assert arxiv.identifier('hep-th/9901001v3')=='hep-th/9901001'
    assert arxiv.identifier('http://127.0.0.1/private') is None
    with pytest.raises(arxiv.ArxivUnavailable):arxiv.download_pdf('../../private')

def test_pdf_page_locations_survive_extraction():
    writer=PdfWriter()
    for text in ['We propose a method to explain graph predictions. '*4,'We evaluate on real molecular graphs and report a limitation. '*4]:
        page=writer.add_blank_page(width=612,height=792)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
        stream=DecodedStreamObject();stream.set_data(f'BT /F1 12 Tf 30 700 Td ({text}) Tj ET'.encode())
        page[NameObject('/Contents')]=stream
    out=io.BytesIO();writer.write(out)
    document=reading.extract_pages(out.getvalue())
    passages=reading.select_passages({},'datasets and limitations',document)
    assert document['pages_total']==2
    assert any(p['page']==2 and 'molecular graphs' in p['text'] for p in passages)

def test_analysis_repairs_page_labels_but_rejects_invented_quotes_and_one_sided_comparisons():
    sources=[{'paper_id':'a','title':'Paper A','url':'https://arxiv.org/abs/2010.05788','passages':[{'id':'p2-0','page':2,'text':'We evaluate on real molecular graphs.'}]}]
    valid={'text':'Molecular graphs are used.','kind':'finding','evidence':[{'paper_id':'a','passage_id':'p2-0','quote':'We evaluate on real molecular graphs.'}]}
    bad_page={**valid,'evidence':[{'paper_id':'a','passage_id':'p99-0','quote':'We evaluate on real molecular graphs.'}]}
    bad_quote={**valid,'evidence':[{'paper_id':'a','passage_id':'p2-0','quote':'We surpass every method by ninety percent.'}]}
    one_sided={**valid,'scope':'cross_paper','text':'Paper A outperforms Paper B.'}
    result=analysis.validate({'sections':[{'heading':'Results','items':[valid,bad_page,bad_quote,one_sided]}]},sources)
    assert len(result['sections'][0]['items'])==2
    assert result['sections'][0]['items'][0]['evidence'][0]['page']==2
    assert result['sections'][0]['items'][1]['evidence'][0]['page']==2
