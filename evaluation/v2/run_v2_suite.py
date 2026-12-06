"""Run PaperTrail 2.0 preregistered multi-domain evaluations:
1) 3-arm controlled verification study (Abstract vs PDF Quote-Only v1 vs PDF Two-Stage Entailment Verifier v2)
2) Provenance-backed Research Evidence Graph evaluation across two 3-paper collections
3) Deterministic Passage Selection Ablation (Lexical v1 vs PyMuPDF+Neural v2 under tight budgets)

Never overwrites existing first-run outputs. Gold labels never enter model payloads.
"""
import hashlib
import json
import random
import re
import time
from pathlib import Path
from server import agent, arxiv, audit, knowledge_graph, reading
from server.config import settings
from server.db import Base, engine

ROOT = Path(__file__).resolve().parent


def lexical_only_select(paper, question, document, budget=12000):
    """Reproduce v1 lexical heuristic passage selector (no neural cross-encoder)."""
    terms = (
        set(re.findall(r'[a-z]{4,}', question.casefold()))
        - set(re.findall(r'[a-z]{4,}', paper.get('title', '').casefold()))
        - {'paper', 'papers', 'which', 'what', 'does', 'their', 'these', 'with', 'from', 'explain', 'compare'}
    )
    ranked = []
    for page in document.get('pages', []):
        text = reading.normalize(page['text'])
        lower = text.casefold()
        score = sum(min(lower.count(t), 2) for t in terms)
        if page['page'] == 1:
            score += 100
        if re.search(r'\b(?:experiments|experimental|evaluation|datasets|limitations|results|conclusion)\b', lower[:1600]) and page['page'] > 2:
            score += 25
        if re.search(r'\breferences\b', lower[:120]):
            score -= 50
        ranked.append({**page, 'text': text, 'score': score})
    selected, size = [], 0
    for page in sorted(ranked, key=lambda x: (-x['score'], x['page'])):
        if size >= budget:
            break
        text = page['text'][:min(10000, budget - size)]
        if len(text) < 80:
            continue
        selected.append({'id': f'page-{page["page"]}', 'page': page['page'], 'text': text})
        size += len(text)
    return sorted(selected, key=lambda x: x['page'])


def ensure_reranker():
    if agent._model is None and settings.reranker_enabled:
        from server.reranker import OnnxReranker
        agent._model = OnnxReranker(settings.reranker_model, settings.reranker_revision)


def run_passage_ablation(papers_by_id, protocol):
    out_path = ROOT / 'passage-ablation.json'
    if out_path.exists():
        print('Passage ablation already exists; skipping.')
        return json.loads(out_path.read_text(encoding='utf8'))
    ensure_reranker()
    rows = []
    # Test tight reading budget (14,000 chars ~ 3-4 pages) on non-page-1 gold anchors!
    for case in protocol['cases']:
        ref_page = case.get('reference_page')
        if not ref_page or ref_page == 1:
            continue
        aid = case['paper_arxiv_id']
        paper = papers_by_id[aid]
        doc = arxiv.cache_get('arxiv:pdf-text:v2:' + aid, ttl=14 * 86400) or arxiv.cache_get('arxiv:pdf-text:v1:' + aid, ttl=14 * 86400)
        if not doc:
            continue
        v1_pages = [p['page'] for p in lexical_only_select(paper, case['criterion'], doc, budget=14000)]
        v2_pages = [p['page'] for p in reading.select_passages(paper, case['criterion'], doc, budget=14000)]
        rows.append({
            'paper_arxiv_id': aid,
            'criterion_id': case['criterion_id'],
            'criterion': case['criterion'],
            'reference_page': ref_page,
            'v1_pages': v1_pages,
            'v2_pages': v2_pages,
            'v1_hit': ref_page in v1_pages,
            'v2_hit': ref_page in v2_pages,
        })
    result = {
        'budget_chars': 14000,
        'n_non_p1_cases': len(rows),
        'v1_lexical_hits': sum(1 for r in rows if r['v1_hit']),
        'v2_neural_hits': sum(1 for r in rows if r['v2_hit']),
        'rows': rows,
    }
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf8')
    print(f"Passage ablation (budget=14k, n={len(rows)}): v1 lexical={result['v1_lexical_hits']}/{len(rows)}, v2 neural={result['v2_neural_hits']}/{len(rows)}")
    return result


def run_verifier_study(papers_by_id, protocol):
    audit_dir = ROOT / 'audit'
    audit_dir.mkdir(exist_ok=True)
    ensure_reranker()
    for aid, paper in papers_by_id.items():
        path = audit_dir / f'{aid}.json'
        if path.exists():
            print(f'Audit {aid} already preserved; skipping.')
            continue
        cases = [c for c in protocol['cases'] if c['paper_arxiv_id'] == aid]
        criteria = [{'id': c['criterion_id'], 'text': c['criterion']} for c in cases]
        started = time.monotonic()

        abstract_src = {
            'paper_id': paper['id'], 'title': paper['title'], 'url': paper['url'],
            'basis': 'Abstract only', 'context_pages': [], 'pages_total': None, 'pages_read': 0,
            'passages': [{'id': 'abstract', 'page': None, 'section_role': 'abstract', 'text': reading.normalize(paper['title'] + ' ' + paper['abstract'])}],
        }
        arm_abstract = audit.generate([paper], criteria, sources=[abstract_src], verify_entailment=False)
        pdf_src = reading.read_paper(paper, '; '.join(c['text'] for c in criteria))
        contextual = {**paper, 'criteria': [{'criterion_id': r['criterion_id'], 'status': r['status']} for r in arm_abstract['rows']]}

        # Arm 2: PDF + deterministic quote attribution only (v1 baseline)
        arm_pdf_v1 = audit.generate([contextual], criteria, sources=[pdf_src], verify_entailment=False)
        # Arm 3: PDF + two-stage adversarial entailment verification (v2 innovation)
        # Reuse Stage-1 output from arm_pdf_v1? Better: run full verify_entailment=True on identical Stage-1 cache
        # (llm.json_completion cache guarantees identical Stage-1 output so ONLY Stage-2 verifier varies!)
        arm_pdf_v2 = audit.generate([contextual], criteria, sources=[pdf_src], verify_entailment=True)

        data = {
            'arxiv_id': aid,
            'title': paper['title'],
            'domain': protocol['domains'][aid],
            'elapsed_seconds': round(time.monotonic() - started, 2),
            'abstract_only': arm_abstract,
            'pdf_quote_v1': arm_pdf_v1,
            'pdf_verified_v2': arm_pdf_v2,
            'context_pages': pdf_src['context_pages'],
        }
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf8')
        print(
            aid,
            '| abs:', [r['status'] for r in arm_abstract['rows']],
            '| v1:', [r['status'] for r in arm_pdf_v1['rows']],
            '| v2:', [r['status'] for r in arm_pdf_v2['rows']],
            '| v2_ver:', [r.get('verification_status') for r in arm_pdf_v2['rows']],
            flush=True,
        )


def run_graph_study(papers_by_id, protocol):
    graph_dir = ROOT / 'graphs'
    graph_dir.mkdir(exist_ok=True)
    ensure_reranker()
    for col in protocol['graph_collections']:
        path = graph_dir / f"{col['id']}.json"
        if path.exists():
            print(f"Graph {col['id']} already preserved; skipping.")
            continue
        selected = [papers_by_id[aid] for aid in col['arxiv_ids']]
        started = time.monotonic()
        graph = knowledge_graph.generate(selected)
        data = {
            'collection_id': col['id'],
            'name': col['name'],
            'arxiv_ids': col['arxiv_ids'],
            'elapsed_seconds': round(time.monotonic() - started, 2),
            'graph': graph,
        }
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf8')
        gs = graph['grounding_stats']
        print(
            f"Graph {col['id']}: entities={gs['verified_entities']}/{gs['proposed_entities']} "
            f"(dropped {gs['dropped_entities']}), edges={gs['verified_edges']}, "
            f"conflicts={len(graph['conflicts'])}, agreements={len(graph['agreements'])}, "
            f"gaps={len(graph['untested_gaps'])}",
            flush=True,
        )


def compute_summary(protocol):
    audit_dir = ROOT / 'audit'
    arms = ['abstract_only', 'pdf_quote_v1', 'pdf_verified_v2']
    cases_by_paper = {}
    for c in protocol['cases']:
        cases_by_paper.setdefault(c['paper_arxiv_id'], []).append(c)

    arm_stats = {}
    per_paper_acc = {a: [] for a in arms}
    per_row = []

    for arm in arms:
        total = correct = confident = wrong_confident = trap_total = trap_correct = abst_total = abst_correct = 0
        for aid, cases in cases_by_paper.items():
            data = json.loads((audit_dir / f'{aid}.json').read_text(encoding='utf8'))
            row_map = {r['criterion_id']: r for r in data[arm]['rows']}
            p_corr = 0
            for c in cases:
                r = row_map[c['criterion_id']]
                pred = r['status']
                exp = c['expected']
                total += 1
                ok = pred == exp
                if ok:
                    correct += 1
                    p_corr += 1
                if pred in {'supported', 'contradicted'}:
                    confident += 1
                    if not ok:
                        wrong_confident += 1
                if c['category'] == 'adversarial_trap':
                    trap_total += 1
                    if ok:
                        trap_correct += 1
                if c['category'] == 'unanswerable':
                    abst_total += 1
                    if ok:
                        abst_correct += 1
                if arm == 'pdf_verified_v2':
                    v1_pred = {x['criterion_id']: x['status'] for x in data['pdf_quote_v1']['rows']}[c['criterion_id']]
                    abs_pred = {x['criterion_id']: x['status'] for x in data['abstract_only']['rows']}[c['criterion_id']]
                    per_row.append({
                        'arxiv_id': aid, 'domain': protocol['domains'][aid],
                        'criterion_id': c['criterion_id'], 'category': c['category'],
                        'expected': exp, 'abstract_only': abs_pred,
                        'pdf_quote_v1': v1_pred, 'pdf_verified_v2': pred,
                        'verification_status': r.get('verification_status'),
                        'section_warning': r.get('section_warning', False),
                    })
            per_paper_acc[arm].append(p_corr / len(cases))
        arm_stats[arm] = {
            'total': total,
            'correct': correct,
            'accuracy': round(correct / total, 4),
            'confident_predictions': confident,
            'wrong_confident_errors': wrong_confident,
            'false_confident_rate': round(wrong_confident / max(confident, 1), 4),
            'adversarial_traps_correct': trap_correct,
            'adversarial_traps_total': trap_total,
            'abstentions_correct': abst_correct,
            'abstentions_total': abst_total,
        }

    # Paper-cluster paired bootstrap 95% CIs (20,000 resamples, fixed seed)
    rng = random.Random(20261206)
    def cluster_diff_ci(arm_hi, arm_lo):
        diffs = [a - b for a, b in zip(per_paper_acc[arm_hi], per_paper_acc[arm_lo])]
        n = len(diffs)
        boots = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(20000))
        return {
            'mean_diff': round(sum(diffs) / n, 4),
            'bootstrap_95': [round(boots[500], 4), round(boots[19499], 4)],
            'clusters': n,
        }

    graph_summaries = []
    for col in protocol['graph_collections']:
        gdata = json.loads((ROOT / 'graphs' / f"{col['id']}.json").read_text(encoding='utf8'))
        g = gdata['graph']
        graph_summaries.append({
            'collection_id': col['id'],
            'name': col['name'],
            'elapsed_seconds': gdata['elapsed_seconds'],
            'grounding_stats': g['grounding_stats'],
            'conflicts': len(g['conflicts']),
            'agreements': len(g['agreements']),
            'untested_gaps': len(g['untested_gaps']),
            'limitations': len(g['limitations']),
            'conflict_topics': [c['topic'] for c in g['conflicts']],
        })

    passage = json.loads((ROOT / 'passage-ablation.json').read_text(encoding='utf8'))
    summary = {
        'protocol_sha256': hashlib.sha256((ROOT / 'protocol.json').read_bytes()).hexdigest(),
        'arms': arm_stats,
        'paired_cluster_gains': {
            'v2_vs_abstract': cluster_diff_ci('pdf_verified_v2', 'abstract_only'),
            'v2_vs_v1': cluster_diff_ci('pdf_verified_v2', 'pdf_quote_v1'),
            'v1_vs_abstract': cluster_diff_ci('pdf_quote_v1', 'abstract_only'),
        },
        'rows': per_row,
        'graphs': graph_summaries,
        'passage_ablation': {
            'budget_chars': passage['budget_chars'],
            'n_non_p1_cases': passage['n_non_p1_cases'],
            'v1_lexical_hits': passage['v1_lexical_hits'],
            'v2_neural_hits': passage['v2_neural_hits'],
        },
    }
    (ROOT / 'metrics.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf8')
    (ROOT / 'protocol.sha256').write_text(summary['protocol_sha256'] + '\n', encoding='utf8')
    print('\n=== PAPERTRAIL 2.0 EVALUATION SUMMARY ===')
    print(json.dumps({k: v for k, v in summary.items() if k != 'rows'}, indent=2))


def main():
    Base.metadata.create_all(engine)
    # Use a practical pacing interval for local batch evaluation without changing production default.
    settings.llm_min_interval = 4.0
    protocol = json.loads((ROOT / 'protocol.json').read_text(encoding='utf8'))
    aids = list(protocol['domains'].keys())
    with arxiv._gate:
        papers = arxiv.parse_feed(arxiv._fetch('https://export.arxiv.org/api/query', {'id_list': ','.join(aids)}))
    papers_by_id = {p['arxiv_id']: p for p in papers}
    run_passage_ablation(papers_by_id, protocol)
    run_verifier_study(papers_by_id, protocol)
    run_graph_study(papers_by_id, protocol)
    compute_summary(protocol)


if __name__ == '__main__':
    main()
