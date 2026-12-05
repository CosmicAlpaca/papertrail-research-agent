import io
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from sqlalchemy import create_engine
from server import main, db, audit

def pdf_bytes():
    writer=PdfWriter();page=writer.add_blank_page(width=612,height=792)
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
    content=DecodedStreamObject();content.set_data(b'BT /F1 12 Tf 30 700 Td (We evaluate on the Natural Questions dataset and report measured retrieval accuracy. Our method keeps the generator frozen during training.) Tj ET')
    page[NameObject('/Contents')]=content
    out=io.BytesIO();writer.write(out);return out.getvalue()

def test_uploaded_documents_are_private_deduplicated_and_readable(tmp_path,monkeypatch):
    original=db.engine
    engine=create_engine('sqlite:///'+str(tmp_path/'docs.sqlite3'),connect_args={'check_same_thread':False})
    monkeypatch.setattr(main,'engine',engine);monkeypatch.setattr(main.agent,'warm_reranker',lambda:None)
    db.Session.configure(bind=engine)
    try:
        with TestClient(main.app) as client:
            h=[{'Authorization':'Bearer '+client.post('/api/workspaces',json={}).json()['token']} for _ in range(2)]
            response=client.post('/api/documents',headers=h[0],files={'file':('../paper.pdf',pdf_bytes(),'application/pdf')})
            assert response.status_code==201
            doc=response.json();id=doc['id']
            assert doc['paper']['title']=='paper'
            assert client.post('/api/documents',headers=h[0],files={'file':('paper.pdf',pdf_bytes(),'application/pdf')}).json()['id']==id
            assert client.get('/api/documents',headers=h[1]).json()==[]
            assert client.get(f'/api/documents/{id}/pdf',headers=h[1]).status_code==404
            assert client.get(f'/api/documents/{id}/pdf').status_code==401
            assert client.get(f'/api/documents/{id}/pdf',headers=h[0]).content==pdf_bytes()
            assert client.post('/api/document-collections',headers=h[1],json={'document_ids':[id]}).status_code==404
            run=client.post('/api/document-collections',headers=h[0],json={'document_ids':[id]}).json()['id']
            row=client.get('/api/runs/'+run,headers=h[0]).json()
            assert row['status']=='complete' and row['result']['papers'][0]['document_id']==id
            source=main.reading.read_paper(row['result']['papers'][0],'datasets')
            assert source['basis']=='Uploaded PDF excerpts' and source['passages'][0]['page']==1
            assert client.post('/api/documents',headers=h[0],files={'file':('fake.pdf',b'not a pdf')}).status_code==422
            assert client.post(f'/api/runs/{run}/analysis',headers=h[0],json={'mode':'audit'}).status_code==422
            assert 'content' not in client.get('/api/documents',headers=h[0]).json()[0]
    finally:
        db.Session.configure(bind=original);engine.dispose()

def test_audit_rejects_cross_paper_attribution_and_preserves_missing_evidence():
    papers=[{'id':'a','title':'Paper A','criteria':[]}]
    criteria=[{'id':'c1','text':'Uses Natural Questions'},{'id':'c2','text':'Uses TriviaQA'}]
    sources=[{'paper_id':'a','title':'Paper A','url':'https://example.org/a','passages':[{'id':'page-2','page':2,'text':'We evaluate on the Natural Questions dataset and report measured retrieval accuracy.'}]}]
    good={'paper_id':'a','criterion_id':'c1','status':'supported','reason':'Reports Natural Questions evaluation.',
        'evidence':[{'paper_id':'a','passage_id':'wrong-page','quote':'We evaluate on the Natural Questions dataset'}]}
    result=audit.validate_audit({'judgments':[good]},papers,criteria,sources)
    assert result['rows'][0]['status']=='supported' and result['rows'][0]['evidence'][0]['page']==2
    assert result['rows'][1]['status']=='uncertain'
    assert result['resolved_cells']==1 and result['decisions'][0]['decision']=='review'
    bad={**good,'evidence':[{**good['evidence'][0],'paper_id':'b'}]}
    assert audit.validate_audit({'judgments':[bad]},papers,criteria,sources)['resolved_cells']==0

def test_audit_explicit_counter_evidence_changes_the_decision():
    paper={'id':'a','title':'Paper A','criteria':[{'criterion_id':'c','status':'supported'}]}
    sources=[{'paper_id':'a','title':'Paper A','url':'https://example.org','passages':[{'id':'page-4','page':4,'text':'We train all parameters of the generator on every downstream task.'}]}]
    raw={'judgments':[{'paper_id':'a','criterion_id':'c','status':'contradicted','reason':'The generator is trained.',
        'evidence':[{'paper_id':'a','passage_id':'page-4','quote':'We train all parameters of the generator on every downstream task.'}]}]}
    result=audit.validate_audit(raw,[paper],[{'id':'c','text':'Freezes the generator'}],sources)
    assert result['decisions'][0]['decision']=='exclude' and result['changed_cells']==1
