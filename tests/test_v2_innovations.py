"""Tests for PaperTrail 2.0: two-stage entailment verification, knowledge graph,
bidirectional citation snowballing, neural passage selection, and document lifecycle."""
import io
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from sqlalchemy import create_engine
from server import agent, audit, db, knowledge_graph, main, providers, reading, verifier


def _make_pdf(pages_text):
    writer = PdfWriter()
    for text in pages_text:
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({
            NameObject('/Type'): NameObject('/Font'),
            NameObject('/Subtype'): NameObject('/Type1'),
            NameObject('/BaseFont'): NameObject('/Helvetica'),
        })
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): font})})
        stream = DecodedStreamObject()
        safe = text.replace('(', '[').replace(')', ']')
        stream.set_data(f'BT /F1 11 Tf 30 700 Td ({safe}) Tj ET'.encode())
        page[NameObject('/Contents')] = stream
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_verifier_downgrades_unentailed_quote_and_flags_related_work(monkeypatch):
    sources = [{
        'paper_id': 'p1',
        'title': 'Paper One',
        'url': 'https://arxiv.org/abs/2401.00001',
        'pdf_url': 'https://arxiv.org/pdf/2401.00001',
        'passages': [
            {
                'id': 'page-2', 'page': 2, 'section_role': 'related_work', 'has_table': False,
                'text': 'Related Work. Prior work by Smith et al. (2022) evaluated sparse adapters on the GLUE benchmark and reported zero latency.',
            },
            {
                'id': 'page-8', 'page': 8, 'section_role': 'limitations', 'has_table': False,
                'text': 'Limitations. Unlike prior methods, our approach adds 14ms inference overhead and is only tested on SQuAD.',
            },
        ],
    }]
    papers = [{'id': 'p1', 'title': 'Paper One', 'criteria': []}]
    criteria = [
        {'id': 'c1', 'text': 'Evaluates on the GLUE benchmark'},
        {'id': 'c2', 'text': 'Introduces zero inference overhead'},
    ]
    stage1_raw = {
        'judgments': [
            {
                'paper_id': 'p1', 'criterion_id': 'c1', 'status': 'supported',
                'reason': 'Mentions GLUE benchmark.',
                'evidence': [{'paper_id': 'p1', 'passage_id': 'page-2', 'quote': 'evaluated sparse adapters on the GLUE benchmark'}],
            },
            {
                'paper_id': 'p1', 'criterion_id': 'c2', 'status': 'supported',
                'reason': 'Mentions zero latency.',
                'evidence': [{'paper_id': 'p1', 'passage_id': 'page-2', 'quote': 'reported zero latency'}],
            },
        ],
        '_model': 'test-model',
    }
    monkeypatch.setattr(
        verifier.llm,
        'json_completion',
        lambda system, payload: {
            'verdicts': [
                {'row_id': 'r0', 'verdict': 'insufficient', 'reason': 'Quote describes prior work by Smith et al., not this paper.', 'counter_quote': ''},
                {
                    'row_id': 'r1', 'verdict': 'refuted',
                    'reason': 'Limitations explicitly state this approach adds 14ms inference overhead.',
                    'counter_quote': 'our approach adds 14ms inference overhead and is only tested on SQuAD',
                    'counter_passage_id': 'page-8',
                },
            ],
            '_model': 'test-verifier',
        },
    )
    res = audit.validate_audit(stage1_raw, papers, criteria, sources, verify_entailment=True)
    assert res['rows'][0]['section_warning'] is True
    assert res['rows'][0]['status'] == 'uncertain'
    assert res['rows'][0]['verification_status'] == 'downgraded_insufficient'
    assert res['rows'][1]['status'] == 'contradicted'
    assert res['rows'][1]['verification_status'] == 'refuted_by_verifier'
    assert res['rows'][1]['counter_evidence'][0]['page'] == 8
    assert res['decisions'][0]['decision'] == 'exclude'
    assert res['verification']['downgraded'] == 1
    assert res['verification']['refuted'] == 1


def test_verifier_rejects_fabricated_counter_quote(monkeypatch):
    sources = [{
        'paper_id': 'p1', 'title': 'Paper One', 'url': 'https://example.org/p1', 'pdf_url': 'https://example.org/p1.pdf',
        'passages': [{'id': 'page-4', 'page': 4, 'section_role': 'experiments', 'has_table': True,
                      'text': 'Experiments. Table 1 shows we evaluate LoRA on GLUE with frozen pretrained weights.'}],
    }]
    papers = [{'id': 'p1', 'title': 'Paper One', 'criteria': []}]
    criteria = [{'id': 'c1', 'text': 'Freezes pretrained weights'}]
    stage1_raw = {'judgments': [{'paper_id': 'p1', 'criterion_id': 'c1', 'status': 'supported', 'reason': 'Frozen weights.',
                                 'evidence': [{'paper_id': 'p1', 'passage_id': 'page-4', 'quote': 'evaluate LoRA on GLUE with frozen pretrained weights'}]}]}
    monkeypatch.setattr(
        verifier.llm, 'json_completion',
        lambda s, p: {'verdicts': [{'row_id': 'r0', 'verdict': 'refuted', 'reason': 'Fake contradiction', 'counter_quote': 'This fabricated counter-quote does not exist anywhere.'}], '_model': 'test-v'},
    )
    res = audit.validate_audit(stage1_raw, papers, criteria, sources, verify_entailment=True)
    # Without a verified counter-quote, never flips to contradicted; safely downgrades to uncertain.
    assert res['rows'][0]['status'] == 'uncertain'
    assert res['rows'][0]['counter_evidence'] == []


def test_knowledge_graph_prunes_ungrounded_and_derives_conflicts_and_gaps():
    papers = [
        {'id': 'p1', 'title': 'LoRA Paper', 'year': 2021, 'url': 'https://arxiv.org/abs/2106.09685'},
        {'id': 'p2', 'title': 'RAG Paper', 'year': 2020, 'url': 'https://arxiv.org/abs/2005.11401'},
    ]
    sources = [
        {
            'paper_id': 'p1', 'title': 'LoRA Paper', 'url': 'https://arxiv.org/abs/2106.09685', 'pdf_url': 'https://arxiv.org/pdf/2106.09685',
            'basis': 'PDF excerpts', 'pages_total': 10, 'pages_read': 10, 'context_pages': [1, 5],
            'passages': [
                {'id': 'page-1', 'page': 1, 'section_role': 'abstract', 'text': 'LoRA freezes the pretrained model weights and introduces no additional inference latency.'},
                {'id': 'page-5', 'page': 5, 'section_role': 'experiments', 'text': 'We evaluate RoBERTa and DeBERTa with LoRA on the GLUE benchmark.'},
            ],
        },
        {
            'paper_id': 'p2', 'title': 'RAG Paper', 'url': 'https://arxiv.org/abs/2005.11401', 'pdf_url': 'https://arxiv.org/pdf/2005.11401',
            'basis': 'PDF excerpts', 'pages_total': 12, 'pages_read': 12, 'context_pages': [4],
            'passages': [
                {'id': 'page-4', 'page': 4, 'section_role': 'experiments', 'text': 'We fine-tune the BART generator jointly on Natural Questions and TriviaQA benchmarks.'},
            ],
        },
    ]
    raw = {
        'title': 'Adaptation vs Retrieval Synthesis',
        'entities': [
            {'id': 'e1', 'type': 'method', 'label': 'LoRA', 'detail': 'Low-rank adaptation', 'paper_id': 'p1', 'passage_id': 'page-1', 'quote': 'LoRA freezes the pretrained model weights'},
            {'id': 'e2', 'type': 'dataset', 'label': 'GLUE', 'detail': 'NLU benchmark', 'paper_id': 'p1', 'passage_id': 'page-5', 'quote': 'evaluate RoBERTa and DeBERTa with LoRA on the GLUE benchmark'},
            {'id': 'e3', 'type': 'method', 'label': 'RAG', 'detail': 'Retrieval-augmented generation', 'paper_id': 'p2', 'passage_id': 'page-4', 'quote': 'fine-tune the BART generator jointly on Natural Questions'},
            {'id': 'e4', 'type': 'dataset', 'label': 'Natural Questions', 'detail': 'Open-domain QA', 'paper_id': 'p2', 'passage_id': 'page-4', 'quote': 'jointly on Natural Questions and TriviaQA benchmarks'},
            {'id': 'e5', 'type': 'dataset', 'label': 'InventedBench', 'detail': 'Fabricated', 'paper_id': 'p2', 'passage_id': 'page-4', 'quote': 'this quote was completely invented by the model'},
        ],
        'relations': [
            {'source_paper_id': 'p1', 'relation': 'PROPOSES', 'target_entity_id': 'e1', 'paper_id': 'p1', 'passage_id': 'page-1', 'quote': 'LoRA freezes the pretrained model weights'},
            {'source_paper_id': 'p1', 'relation': 'EVALUATES_ON', 'target_entity_id': 'e2', 'metric': 'GLUE', 'paper_id': 'p1', 'passage_id': 'page-5', 'quote': 'evaluate RoBERTa and DeBERTa with LoRA on the GLUE benchmark'},
            {'source_paper_id': 'p2', 'relation': 'PROPOSES', 'target_entity_id': 'e3', 'paper_id': 'p2', 'passage_id': 'page-4', 'quote': 'fine-tune the BART generator jointly on Natural Questions'},
            {'source_paper_id': 'p2', 'relation': 'EVALUATES_ON', 'target_entity_id': 'e4', 'metric': 'EM', 'paper_id': 'p2', 'passage_id': 'page-4', 'quote': 'jointly on Natural Questions and TriviaQA benchmarks'},
        ],
        'cross_paper_links': [
            {
                'relation': 'CONTRADICTS', 'topic': 'Generator weight freezing',
                'summary': 'LoRA freezes pretrained weights whereas RAG fine-tunes the BART generator jointly.',
                'paper_a_id': 'p1', 'quote_a': 'LoRA freezes the pretrained model weights',
                'paper_b_id': 'p2', 'quote_b': 'fine-tune the BART generator jointly on Natural Questions',
            },
            {
                'relation': 'SUPPORTS', 'topic': 'Hallucinated link',
                'summary': 'Bad quote',
                'paper_a_id': 'p1', 'quote_a': 'not present in text at all',
                'paper_b_id': 'p2', 'quote_b': 'fine-tune the BART generator jointly on Natural Questions',
            },
        ],
        '_model': 'test-graph-model',
    }
    graph = knowledge_graph.validate_graph(raw, papers, sources)
    assert graph['grounding_stats']['dropped_entities'] == 1
    assert graph['grounding_stats']['verified_entities'] == 4
    assert graph['grounding_stats']['dropped_links'] == 1
    assert len(graph['conflicts']) == 1
    assert graph['conflicts'][0]['topic'] == 'Generator weight freezing'
    assert len(graph['untested_gaps']) >= 2  # LoRA on NQ, RAG on GLUE
    assert 'flowchart LR' in graph['mermaid']


def test_neural_passage_selector_prefers_semantically_relevant_page():
    doc = reading.extract_pages(_make_pdf([
        'Abstract. We study neural language models and efficiency across domains. ' * 4,
        'Section 2. Background on tokenization and vocabulary size for multilingual corpora. ' * 4,
        'Section 4. Experiments and Table 1. Runtime overhead is completely eliminated by merging adapter matrices. ' * 4,
    ]))
    assert doc['pages_total'] == 3
    assert doc['tables_detected'] >= 1
    # Mock cross-encoder scorer strongly favoring page 3 even with a tight budget
    passages = reading.select_passages(
        {'title': 'Efficiency Study'},
        'inference latency',
        doc,
        budget=600,
        scorer=lambda q, texts: [0.1, -2.0, 9.5],
    )
    pages_picked = [p['page'] for p in passages]
    assert 3 in pages_picked


def test_bidirectional_snowballing_and_why_ranked(monkeypatch):
    seed = {'id': 'https://openalex.org/W100', 'title': 'Seed Paper', 'year': 2020, 'abstract': 'Base method.',
            'references': ['https://openalex.org/W50'], 'retracted': False, 'open_access': True, 'provenance': [], 'criteria': []}
    back = {'id': 'https://openalex.org/W50', 'title': 'Foundational Paper', 'year': 2018, 'abstract': 'Origin.',
            'references': [], 'retracted': False, 'open_access': True, 'provenance': [], 'criteria': []}
    fwd = {'id': 'https://openalex.org/W200', 'title': 'Follow-up Paper', 'year': 2023, 'abstract': 'Extension.',
           'references': ['https://openalex.org/W100'], 'retracted': False, 'open_access': True, 'provenance': [], 'criteria': []}
    monkeypatch.setattr(providers, 'citation_neighbors', lambda ids: ([back], False))
    monkeypatch.setattr(providers, 'citing_neighbors', lambda ids, plan=None: ([fwd], False))
    monkeypatch.setattr(agent, 'neural_scores', lambda *a: None)
    monkeypatch.setattr(agent, 'event', lambda *a, **k: None)
    monkeypatch.setattr(agent, 'update_run', lambda *a, **k: None)

    state = {
        'run_id': 'r1',
        'request': {'plan': {'question': 'test', 'mode': 'diligent', 'criteria': []}, 'rerank': False, 'repair': False},
        'lists': [('semantic: test', [seed])],
        'papers': [seed],
        'usage': {'api_calls': 1, 'cache_hits': 0, 'llm_calls': 0},
        'warnings': [], 'repaired': False, 'ablations': {}, 'candidate_index': {}, 'gaps': [], 'joint_gap': False,
    }
    agent.explore(state)
    ids = {p['id'] for p in state['papers']}
    assert {'https://openalex.org/W100', 'https://openalex.org/W50', 'https://openalex.org/W200'}.issubset(ids)
    agent.finish(state)
    channels_by_id = {p['id']: p['why_ranked']['channels'] for p in state['papers']}
    assert 'Backward citation' in channels_by_id['https://openalex.org/W50']
    assert 'Forward citation' in channels_by_id['https://openalex.org/W200']


def test_document_delete_lifecycle_and_workspace_isolation(tmp_path, monkeypatch):
    original = db.engine
    engine = create_engine('sqlite:///' + str(tmp_path / 'lifecycle.sqlite3'), connect_args={'check_same_thread': False})
    monkeypatch.setattr(main, 'engine', engine)
    monkeypatch.setattr(main.agent, 'warm_reranker', lambda: None)
    db.Session.configure(bind=engine)
    try:
        with TestClient(main.app) as client:
            h0 = {'Authorization': 'Bearer ' + client.post('/api/workspaces', json={}).json()['token']}
            h1 = {'Authorization': 'Bearer ' + client.post('/api/workspaces', json={}).json()['token']}
            pdf = _make_pdf(['Experiments. Table 1 shows Natural Questions accuracy is 44.5 percent on the test set. ' * 3])
            up = client.post('/api/documents', headers=h0, files={'file': ('demo.pdf', pdf, 'application/pdf')})
            assert up.status_code == 201
            doc_id = up.json()['id']
            listed = client.get('/api/documents', headers=h0).json()
            assert len(listed) == 1 and listed[0]['size_bytes'] == len(pdf) and listed[0]['tables_detected'] >= 1
            # Other workspace cannot delete
            assert client.delete(f'/api/documents/{doc_id}', headers=h1).status_code == 404
            # Owner deletes cleanly
            assert client.delete(f'/api/documents/{doc_id}', headers=h0).status_code == 200
            assert client.get('/api/documents', headers=h0).json() == []
    finally:
        db.Session.configure(bind=original)
        engine.dispose()
