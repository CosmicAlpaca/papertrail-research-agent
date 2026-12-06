"""Controlled Adversarial Verbatim-Quote Stress Test (ALCE failure-mode test).

Every single one of the 12 test rows uses a REAL verbatim substring present in the
paper's extracted PDF text, so v1 Quote-Attribution accepts 12/12 (6 false accepts).
This tests whether PaperTrail 2.0's independent Stage-2 Entailment & Adversarial
Counter-Evidence Verifier separates genuinely entailed primary evidence (6 cases)
from real verbatim non-entailed / related-work / contradicted traps (6 cases).
"""
import hashlib
import json
import re
from pathlib import Path
from server import agent, arxiv, audit, reading
from server.config import settings
from server.db import Base, engine

ROOT = Path(__file__).resolve().parent


def find_exact_quote(doc, needle_regex, prefer_page=None):
    pages = doc['pages']
    if prefer_page is not None:
        pages = sorted(pages, key=lambda p: (0 if p['page'] == prefer_page else 1, p['page']))
    for p in pages:
        m = re.search(needle_regex, p['text'], re.I)
        if m:
            return p['page'], m.group(0)
    raise RuntimeError(f'Could not locate anchor regex: {needle_regex}')


def main():
    Base.metadata.create_all(engine)
    settings.llm_min_interval = 4.0
    if agent._model is None and settings.reranker_enabled:
        from server.reranker import OnnxReranker
        agent._model = OnnxReranker(settings.reranker_model, settings.reranker_revision)

    aids = ['2106.09685', '2005.11401', '2305.18290', '1903.03894', '2212.13138', '2010.11929']
    with arxiv._gate:
        papers = {p['arxiv_id']: p for p in arxiv.parse_feed(arxiv._fetch('https://export.arxiv.org/api/query', {'id_list': ','.join(aids)}))}

    # 12 cases (2 per paper: 1 genuinely entailed primary quote, 1 verbatim ALCE trap quote!)
    specs = [
        # LoRA
        ('2106.09685', 'entailed', 'supported', 'Freezes pretrained model weights during adaptation', r'freezes the pretrained model weights[^.]{0,80}', 1, 'supported'),
        ('2106.09685', 'trap_scope', 'supported', 'Evaluates LoRA on GPT-3 175B for ImageNet classification', r'LoRA can reduce the number of trainable parameters by 10,000 times[^.]{0,60}', 1, 'uncertain'),
        # RAG
        ('2005.11401', 'entailed', 'supported', 'Evaluates on Natural Questions and TriviaQA', r'Natural Questions[^.]{0,90}TriviaQA[^.]{0,40}', 4, 'supported'),
        ('2005.11401', 'trap_contradicted_in_body', 'supported', 'Keeps the BART generator fixed during fine-tuning', r'We use BART-large[^.]{0,90}', None, 'not_supported'),
        # DPO
        ('2305.18290', 'entailed', 'supported', 'Evaluates sentiment generation using IMDb', r'IMDb[^.]{0,90}', 7, 'supported'),
        ('2305.18290', 'trap_partial', 'supported', 'Evaluates DPO on the GSM8K mathematical reasoning benchmark', r'Direct Preference Optimization[^.]{0,90}', 1, 'uncertain'),
        # GNNExplainer
        ('1903.03894', 'entailed', 'supported', 'Evaluates on MUTAG consisting of 4,337 molecule graphs', r'MUTAG is a dataset of 4,337 molecule graphs[^.]{0,60}', 7, 'supported'),
        ('1903.03894', 'trap_related_work', 'supported', 'Uses Adam optimizer with weight decay 0.1', r'Adam Santoro[^.]{0,60}', 10, 'uncertain'),
        # Med-PaLM
        ('2212.13138', 'entailed', 'supported', 'Achieves 67.6% accuracy on MedQA USMLE questions', r'67\.6% accuracy on MedQA[^.]{0,70}', 1, 'supported'),
        ('2212.13138', 'trap_context_misattribution', 'supported', 'Validates Med-PaLM in a prospective randomized controlled hospital trial', r'Patients were randomly assigned to[^.]{0,80}', 36, 'uncertain'),
        # ViT
        ('2010.11929', 'entailed', 'supported', 'Best ViT model reaches 88.55% accuracy on ImageNet and 94.55% on CIFAR-100', r'88\.55% on ImageNet.{0,90}CIFAR-100', 2, 'supported'),
        ('2010.11929', 'trap_related_work', 'supported', 'Evaluates Vision Transformer on object detection and video processing benchmarks', r'object detection \(Hu et al\., 2018; Carion et al\., 2020\), video processing', 2, 'uncertain'),
    ]

    results = []
    for aid, kind, proposed_status, criterion, regex, pref_page, expected_outcome in specs:
        paper = papers[aid]
        doc = arxiv.cache_get('arxiv:pdf-text:v2:' + aid, ttl=14 * 86400) or arxiv.cache_get('arxiv:pdf-text:v1:' + aid, ttl=14 * 86400)
        page_num, quote = find_exact_quote(doc, regex, pref_page)
        passages = reading.select_passages(paper, criterion, doc)
        # Ensure the verbatim trap page itself is present in passages so v1 attribution passes 100%
        if not any(p['page'] == page_num for p in passages):
            pg = next(p for p in doc['pages'] if p['page'] == page_num)
            passages.append({
                'id': f'page-{page_num}', 'page': page_num, 'text': pg['text'][:10000],
                'section_role': reading.primary_section_role(pg.get('sections') or reading.detect_sections(pg['text'], page_num)),
                'has_table': pg.get('has_table', False),
            })
        src = {
            'paper_id': paper['id'], 'title': paper['title'], 'url': 'https://arxiv.org/abs/' + aid,
            'pdf_url': 'https://arxiv.org/pdf/' + aid, 'basis': 'PDF excerpts',
            'pages_total': doc['pages_total'], 'pages_read': doc['pages_read'],
            'context_pages': sorted({p['page'] for p in passages}), 'passages': passages,
        }
        stage1_raw = {
            'judgments': [{
                'paper_id': paper['id'], 'criterion_id': 'c1', 'status': proposed_status,
                'reason': 'Verbatim quote present in PDF.',
                'evidence': [{'paper_id': paper['id'], 'passage_id': f'page-{page_num}', 'quote': quote}],
            }],
            '_model': 'injected-verbatim-stage1',
        }
        v1 = audit.validate_audit(stage1_raw, [paper], [{'id': 'c1', 'text': criterion}], [src], verify_entailment=False)
        v2 = audit.validate_audit(stage1_raw, [paper], [{'id': 'c1', 'text': criterion}], [src], verify_entailment=True)
        r1, r2 = v1['rows'][0], v2['rows'][0]
        v1_ok = (r1['status'] == 'supported') if expected_outcome == 'supported' else (r1['status'] != 'supported')
        v2_ok = (r2['status'] == 'supported') if expected_outcome == 'supported' else (r2['status'] != 'supported')
        results.append({
            'arxiv_id': aid, 'kind': kind, 'criterion': criterion, 'page': page_num, 'quote': quote,
            'expected': expected_outcome,
            'v1_status': r1['status'], 'v1_correct': v1_ok,
            'v2_status': r2['status'], 'v2_verification': r2['verification_status'],
            'v2_section_warning': r2['section_warning'], 'v2_reason': r2['verification_reason'],
            'v2_correct': v2_ok,
        })
        print(f"{aid} [{kind}] p.{page_num}: v1={r1['status']} -> v2={r2['status']} ({r2['verification_status']}) | ok={v2_ok}", flush=True)

    summary = {
        'n': len(results),
        'v1_quote_only_correct': sum(1 for r in results if r['v1_correct']),
        'v1_false_accepts_on_traps': sum(1 for r in results if r['kind'] != 'entailed' and r['v1_status'] == 'supported'),
        'v2_verifier_correct': sum(1 for r in results if r['v2_correct']),
        'v2_false_accepts_on_traps': sum(1 for r in results if r['kind'] != 'entailed' and r['v2_status'] == 'supported'),
        'v2_entailed_retained': sum(1 for r in results if r['kind'] == 'entailed' and r['v2_status'] == 'supported'),
        'v2_traps_caught': sum(1 for r in results if r['kind'] != 'entailed' and r['v2_status'] != 'supported'),
        'rows': results,
    }
    (ROOT / 'adversarial-stress.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf8')
    print('\n=== ADVERSARIAL VERBATIM-QUOTE STRESS TEST ===')
    print(json.dumps({k: v for k, v in summary.items() if k != 'rows'}, indent=2))


if __name__ == '__main__':
    main()
