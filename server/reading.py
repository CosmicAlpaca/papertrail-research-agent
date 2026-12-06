"""Read bounded public arXiv and private PDFs with layout-aware section detection and neural passage selection."""
import io
import re
import unicodedata
from pypdf import PdfReader
from server import arxiv

try:
    import pymupdf
except Exception:
    pymupdf = None

MAX_PAGES = 60

SECTION_PATTERNS = [
    ('abstract', re.compile(r'\babstract\b', re.I)),
    ('related_work', re.compile(r'\b(?:related\s+work|prior\s+work|background\s+and\s+related|literature\s+review)\b', re.I)),
    ('experiments', re.compile(r'\b(?:experiments?|experimental\s+(?:setup|results|evaluation)|evaluation|empirical\s+results|benchmarks?|ablation|results\s+and\s+analysis)\b', re.I)),
    ('limitations', re.compile(r'\b(?:limitations?|broader\s+impact|threats?\s+to\s+validity|discussion\s+and\s+limitations?|failure\s+cases?)\b', re.I)),
    ('method', re.compile(r'\b(?:method(?:ology|s)?|approach|architecture|algorithm|formulation|model\s+overview|training\s+details?)\b', re.I)),
    ('conclusion', re.compile(r'\b(?:conclusions?|concluding\s+remarks|summary\s+and\s+future)\b', re.I)),
    ('introduction', re.compile(r'\bintroduction\b', re.I)),
    ('references', re.compile(r'^\s*(?:\d+\.?\s+)?references\b', re.I)),
]

TABLE_RE = re.compile(r'\b(?:table|tab\.)\s*\d+\b', re.I)


def normalize(text):
    text = unicodedata.normalize('NFKC', text or '')
    text = re.sub(r'(?<=\w)-\s*\n(?=\w)', '', text)
    return re.sub(r'\s+', ' ', text).strip()


def detect_sections(text, page_num):
    head = text[:2200]
    found = []
    if page_num == 1:
        found.append('abstract')
    for role, pattern in SECTION_PATTERNS:
        if role == 'abstract' and page_num > 1:
            continue
        if pattern.search(head if role != 'references' else text[:260]):
            if role not in found:
                found.append(role)
    if not found:
        found.append('body')
    return found


def primary_section_role(sections):
    for role in ['experiments', 'limitations', 'method', 'abstract', 'conclusion', 'related_work', 'introduction', 'references']:
        if role in (sections or []):
            return role
    return 'body'


def _extract_with_pymupdf(data):
    doc = pymupdf.open(stream=data, filetype='pdf')
    try:
        if doc.is_encrypted:
            raise ValueError('The PDF is protected.')
        pages_total = len(doc)
        pages = []
        skipped = []
        tables_found = 0
        for number in range(1, min(MAX_PAGES, pages_total) + 1):
            raw = doc[number - 1].get_text('text', sort=True) or ''
            text = normalize(raw)[:16000]
            if len(text) > 80:
                sections = detect_sections(text, number)
                has_table = bool(TABLE_RE.search(text))
                if has_table:
                    tables_found += 1
                pages.append({'page': number, 'text': text, 'sections': sections, 'has_table': has_table})
            else:
                skipped.append(number)
        return {
            'pages': pages,
            'pages_total': pages_total,
            'pages_read': min(MAX_PAGES, pages_total),
            'skipped_pages': skipped,
            'tables_detected': tables_found,
            'extractor': 'pymupdf',
        }
    finally:
        doc.close()


def _extract_with_pypdf(data):
    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        raise ValueError('The PDF is protected.')
    pages = []
    skipped = []
    tables_found = 0
    for number, page in enumerate(reader.pages[:MAX_PAGES], 1):
        text = normalize(page.extract_text() or '')[:16000]
        if len(text) > 80:
            sections = detect_sections(text, number)
            has_table = bool(TABLE_RE.search(text))
            if has_table:
                tables_found += 1
            pages.append({'page': number, 'text': text, 'sections': sections, 'has_table': has_table})
        else:
            skipped.append(number)
    return {
        'pages': pages,
        'pages_total': len(reader.pages),
        'pages_read': min(MAX_PAGES, len(reader.pages)),
        'skipped_pages': skipped,
        'tables_detected': tables_found,
        'extractor': 'pypdf',
    }


def extract_pages(data):
    """Extract page-bounded text with section and table cues using PyMuPDF (fallback pypdf)."""
    if pymupdf is not None:
        try:
            result = _extract_with_pymupdf(data)
            if result['pages']:
                return result
        except ValueError:
            raise
        except Exception:
            pass
    return _extract_with_pypdf(data)


def _neural_page_scores(question, page_texts, scorer=None):
    if not page_texts:
        return None
    fn = scorer
    if fn is None:
        try:
            from server import agent
            fn = agent.score_texts
        except Exception:
            return None
    try:
        scores = fn(question, [t[:2000] for t in page_texts])
        if scores and len(scores) == len(page_texts):
            return scores
    except Exception:
        return None
    return None


def select_passages(paper, question, document, budget=48000, scorer=None):
    """Keep pages intact; combine section/table awareness with local neural cross-encoder scoring."""
    raw_pages = document.get('pages', [])
    if not raw_pages:
        return []
    terms = (
        set(re.findall(r'[a-z0-9]{3,}', (question or '').casefold()))
        - set(re.findall(r'[a-z0-9]{3,}', (paper.get('title', '') or '').casefold()))
        - {'paper', 'papers', 'which', 'what', 'does', 'their', 'these', 'with', 'from', 'explain', 'compare', 'check', 'eligibility', 'that', 'this'}
    )
    norm_pages = []
    for page in raw_pages:
        text = normalize(page['text'])
        sections = page.get('sections') or detect_sections(text, page['page'])
        has_table = page.get('has_table', bool(TABLE_RE.search(text)))
        norm_pages.append({**page, 'text': text, 'sections': sections, 'has_table': has_table})

    neural = _neural_page_scores(question, [p['text'] for p in norm_pages], scorer=scorer)
    if neural:
        lo, hi = min(neural), max(neural)
        span = (hi - lo) if hi > lo else 1.0
        norm_neural = [(s - lo) / span for s in neural]
    else:
        norm_neural = [0.0] * len(norm_pages)

    ranked = []
    for idx, page in enumerate(norm_pages):
        lower = page['text'].casefold()
        lexical = sum(min(lower.count(t), 3) for t in terms)
        score = lexical * 3.0 + norm_neural[idx] * 45.0
        if page['page'] == 1:
            score += 100.0
        role = primary_section_role(page['sections'])
        if role in {'experiments', 'limitations'} and page['page'] > 1:
            score += 24.0
        elif role == 'method' and page['page'] > 1:
            score += 14.0
        if page['has_table'] and page['page'] > 1:
            score += 12.0
        if role == 'references' or re.search(r'\breferences\b', lower[:120]):
            score -= 60.0
        ranked.append({**page, 'score': round(score, 3), 'section_role': role, 'neural_page_score': round(neural[idx], 4) if neural else None})

    selected = []
    size = 0
    for page in sorted(ranked, key=lambda x: (-x['score'], x['page'])):
        if size >= budget:
            break
        text = page['text'][:min(10000, budget - size)]
        if len(text) < 80:
            continue
        selected.append({
            'id': f'page-{page["page"]}',
            'page': page['page'],
            'text': text,
            'section_role': page['section_role'],
            'sections': page['sections'],
            'has_table': page['has_table'],
        })
        size += len(text)
    return sorted(selected, key=lambda x: x['page'])


def locate_quote_context(passages, quote, window=280):
    """Find exact normalized quote span, surrounding context window, and section role."""
    clean_quote = normalize(quote)
    if len(clean_quote) < 12:
        return None
    needle = clean_quote.casefold()
    for p in passages or []:
        text = normalize(p.get('text', ''))
        idx = text.casefold().find(needle)
        if idx != -1:
            start = max(0, idx - window)
            end = min(len(text), idx + len(clean_quote) + window)
            prefix = ('…' if start > 0 else '') + text[start:idx]
            matched = text[idx:idx + len(clean_quote)]
            suffix = text[idx + len(clean_quote):end] + ('…' if end < len(text) else '')
            role = p.get('section_role') or primary_section_role(detect_sections(text, p.get('page') or 1))
            return {
                'passage_id': p['id'],
                'page': p.get('page'),
                'section_role': role,
                'has_table': bool(p.get('has_table')),
                'char_start': idx,
                'char_end': idx + len(clean_quote),
                'quote': matched,
                'context_before': prefix,
                'context_after': suffix,
                'context_window': (prefix + matched + suffix).strip(),
            }
    return None


def read_paper(paper, question):
    if paper.get('document_id'):
        # Only server-owned run records may refer to uploads; ownership is also
        # checked at the request boundary before scheduling a reading job.
        from server.db import Session, Document
        with Session() as db:
            document = db.get(Document, paper['document_id'])
            if not document:
                raise ValueError('Document not available')
            passages = select_passages(paper, question, document.extracted)
            skipped = document.extracted.get('skipped_pages', [])
            return {
                'paper_id': paper['id'],
                'title': paper['title'],
                'url': paper['url'],
                'pdf_url': paper['url'],
                'basis': 'Uploaded PDF excerpts',
                'pages_total': document.extracted['pages_total'],
                'pages_read': document.extracted['pages_read'],
                'skipped_pages': skipped,
                'tables_detected': document.extracted.get('tables_detected', 0),
                'context_pages': [p['page'] for p in passages],
                'passages': passages,
            }
    aid = arxiv.paper_arxiv_id(paper)
    if aid:
        key = 'arxiv:pdf-text:v2:' + aid
        legacy_key = 'arxiv:pdf-text:v1:' + aid
        document = arxiv.cache_get(key, ttl=14 * 86400) or arxiv.cache_get(legacy_key, ttl=14 * 86400)
        try:
            if not document:
                document = extract_pages(arxiv.download_pdf(aid))
                if document['pages']:
                    arxiv.cache_put(key, document)
            if document.get('pages'):
                passages = select_passages(paper, question, document)
                return {
                    'paper_id': paper['id'],
                    'title': paper['title'],
                    'url': 'https://arxiv.org/abs/' + aid,
                    'pdf_url': 'https://arxiv.org/pdf/' + aid,
                    'basis': 'PDF excerpts',
                    'pages_total': document['pages_total'],
                    'pages_read': document['pages_read'],
                    'skipped_pages': document.get('skipped_pages', []),
                    'tables_detected': document.get('tables_detected', 0),
                    'context_pages': sorted({x['page'] for x in passages}),
                    'passages': passages,
                }
        except Exception:
            # Parsing/downloading failures never turn metadata into full-text claims.
            error = 'PDF unavailable; using the abstract.'
    else:
        error = 'No verified arXiv PDF; using the abstract.'
    text = normalize(paper['title'] + ' ' + (paper.get('abstract') or ''))
    return {
        'paper_id': paper['id'],
        'title': paper['title'],
        'url': paper.get('url') or paper['id'],
        'basis': 'Abstract only',
        'pages_total': None,
        'pages_read': 0,
        'skipped_pages': [],
        'tables_detected': 0,
        'context_pages': [],
        'notice': error,
        'passages': [{'id': 'abstract', 'page': None, 'text': text[:9000], 'section_role': 'abstract', 'has_table': False}],
    }
