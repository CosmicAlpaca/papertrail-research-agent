"""PaperTrail 2.0 final research report: 8 richly illustrated main pages + 1 references page (9 total).

Built deterministically from preserved December baselines (evaluation/december/)
and PaperTrail 2.0 multi-domain, adversarial stress-test, Research Evidence Graph,
and neural passage-selection evaluations (evaluation/v2/).
"""
import json
import shutil
import statistics
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs'
OUT.mkdir(exist_ok=True)
WORK = ROOT / 'work' / 'v2-report'
WORK.mkdir(parents=True, exist_ok=True)
EVAL_DEC = ROOT / 'evaluation' / 'december'
EVAL_V2 = ROOT / 'evaluation' / 'v2'


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


diagnostic = load(EVAL_DEC / 'metrics.json')
extension = load(EVAL_DEC / 'extension' / 'metrics.json')
v2 = load(EVAL_V2 / 'metrics.json')
stress = load(EVAL_V2 / 'adversarial-stress.json')
passage_ablation = load(EVAL_V2 / 'passage-ablation.json')
g_llm = load(EVAL_V2 / 'graphs' / 'llm-methods-v2.json')
g_cross = load(EVAL_V2 / 'graphs' / 'cross-domain-v2.json')

for system in ['asta', 'scholar', 'papertrail']:
    assert diagnostic['retrieval'][system]['n'] == 6
    assert extension['retrieval'][system]['n'] == 7
assert v2['arms']['pdf_verified_v2']['total'] == 30
assert stress['n'] == 12

for name, font_file in [('Body', 'arial.ttf'), ('Bold', 'arialbd.ttf')]:
    pdfmetrics.registerFont(TTFont(name, 'C:/Windows/Fonts/' + font_file))
pdfmetrics.registerFontFamily('Body', normal='Body', bold='Bold')

INK = colors.HexColor('#12244c')
BLUE = colors.HexColor('#2454ed')
LINE = colors.HexColor('#cfddf5')
MUTED = colors.HexColor('#425b86')

styles = {
    'body': ParagraphStyle('body', fontName='Body', fontSize=9.2, leading=13.2, textColor=INK, spaceAfter=7),
    'small': ParagraphStyle('small', fontName='Body', fontSize=8.0, leading=11.2, textColor=INK, spaceAfter=5.5),
    'tiny': ParagraphStyle('tiny', fontName='Body', fontSize=7.4, leading=9.6, textColor=INK, spaceAfter=0),
    'cell': ParagraphStyle('cell', fontName='Body', fontSize=8.0, leading=10.8, textColor=INK, spaceAfter=0),
    'caption': ParagraphStyle('caption', fontName='Body', fontSize=8.0, leading=11.2, textColor=MUTED, spaceAfter=7),
    'hero': ParagraphStyle('hero', fontName='Bold', fontSize=25, leading=29.5, textColor=INK, spaceAfter=9),
    'section': ParagraphStyle('section', fontName='Bold', fontSize=18.5, leading=22.5, textColor=INK, spaceAfter=9),
    'sub': ParagraphStyle('sub', fontName='Bold', fontSize=10.2, leading=13.5, textColor=INK, spaceBefore=6, spaceAfter=5),
    'label': ParagraphStyle('label', fontName='Bold', fontSize=7.8, leading=11, textColor=BLUE, spaceAfter=7),
}
story = []


def para(text, style='body'):
    return Paragraph(text, styles[style])


def add(text, style='body'):
    story.append(para(text, style))


def section(label, title):
    add(label.upper(), 'label')
    add(title, 'section')


def page():
    story.append(PageBreak())


def table(rows, widths, style_name='cell', pad=4.5):
    t = Table([[para(escape(str(c)), style_name) for c in row] for row in rows], colWidths=widths, hAlign='LEFT')
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#eef4ff')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), pad),
        ('BOTTOMPADDING', (0, 0), (-1, -1), pad),
        ('LINEBELOW', (0, 0), (-1, 0), 0.8, BLUE),
        ('LINEBELOW', (0, 1), (-1, -1), 0.35, LINE),
    ]))
    story.extend([t, Spacer(1, 6)])


# === Generate Architecture Diagram (Figure 2 on Page 3) ===
plt.rcParams.update({'font.family': 'DejaVu Sans'})
fig, ax = plt.subplots(figsize=(9.2, 2.55))
ax.set_xlim(0, 100)
ax.set_ylim(0, 32)
ax.axis('off')


def draw_box(x, y, w, h, title, sub, fc='#eef4ff', ec='#2454ed', tc='#12244c'):
    box = FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.6,rounding_size=1.4', facecolor=fc, edgecolor=ec, linewidth=1.3)
    ax.add_patch(box)
    ax.text(x + w / 2, y + h * 0.65, title, ha='center', va='center', fontsize=7.6, fontweight='bold', color=tc)
    ax.text(x + w / 2, y + h * 0.28, sub, ha='center', va='center', fontsize=6.4, color='#334155')


def draw_arrow(x1, y1, x2, y2, color='#2454ed'):
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle='->', color=color, lw=1.3))


# Top row: Retrieval & Ranking LangGraph Pipeline
draw_box(1, 18, 16, 11, '1. Plan & Goal', 'Queries + Criteria\nSearch Goal control')
draw_box(21, 18, 18, 11, '2. Multi-Channel', 'arXiv Atom +\nOpenAlex KW & Sem')
draw_box(43, 18, 18, 11, '3. Dedup + Rerank', 'RRF + Local CPU\nGTE-ModernBERT')
draw_box(65, 18, 16, 11, '4. Snowballing', 'Backward refs +\nForward citations')
draw_box(84, 18, 15, 11, '5. Assess & Repair', 'Tri-state quotes +\n1 gap-repair round')

draw_arrow(17.5, 23.5, 20.4, 23.5)
draw_arrow(39.5, 23.5, 42.4, 23.5)
draw_arrow(61.5, 23.5, 64.4, 23.5)
draw_arrow(81.5, 23.5, 83.4, 23.5)

# Bottom row: Deep Reading, Two-Stage Verification, Evidence Graph & Ask Papers
draw_box(4, 2, 21, 11, '6. Neural PDF Reader', 'PyMuPDF layout/tables +\nONNX page scorer', fc='#e6f7f5', ec='#0b7a75')
draw_box(29, 2, 22, 11, '7. Two-Stage Verifier', 'Stage-1 check + Stage-2\nEntailment & Counter-Pass', fc='#fff4df', ec='#b45309')
draw_box(55, 2, 22, 11, '8. Evidence Graph', 'Methods/Datasets/Claims\nConflict Radar & Gaps', fc='#f2ebff', ec='#6d28d9')
draw_box(81, 2, 18, 11, '9. Ask & Export', 'Full-PDF Q&A +\nBib/CSV/JSON/Mermaid', fc='#eef4ff', ec='#2454ed')

draw_arrow(91.5, 17.4, 14.5, 13.6, color='#0b7a75')
draw_arrow(25.6, 7.5, 28.4, 7.5, color='#0b7a75')
draw_arrow(51.6, 7.5, 54.4, 7.5, color='#6d28d9')
draw_arrow(77.6, 7.5, 80.4, 7.5, color='#2454ed')

fig.savefig(WORK / 'architecture-v2.png', dpi=180, bbox_inches='tight', pad_inches=0.05)
plt.close(fig)

# === Generate Figure 3: Retrieval Comparison + Neural Passage Ablation ===
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False})
fig, axes = plt.subplots(1, 3, figsize=(9.2, 2.35), layout='constrained')
names = ['Scholar', 'Asta', 'PaperTrail']
keys = ['scholar', 'asta', 'papertrail']
for i, (label, report) in enumerate([('Familiar targets (n=6)', diagnostic), ('LitSearch ext. (n=7)', extension)]):
    values = [report['retrieval'][k]['mrr'] for k in keys]
    axes[i].bar(names, values, color=['#91b6ff', '#5685f5', '#2454ed'], width=0.55)
    axes[i].set_ylim(0, 1.15)
    axes[i].set_title(label, fontsize=9.5, fontweight='bold')
    axes[i].set_ylabel('MRR@10')
    for j, value in enumerate(values):
        axes[i].text(j, value + 0.04, f'{value:.3f}', ha='center', fontsize=8.5)

pa = v2['passage_ablation']
p_vals = [pa['v1_lexical_hits'] / pa['n_non_p1_cases'], pa['v2_neural_hits'] / pa['n_non_p1_cases']]
axes[2].bar(['v1 Lexical', 'v2 PyMuPDF\n+ ONNX'], p_vals, color=['#94a3b8', '#0b7a75'], width=0.5)
axes[2].set_ylim(0, 1.15)
axes[2].set_title(f'Passage recall @14k (n={pa["n_non_p1_cases"]})', fontsize=9.5, fontweight='bold')
axes[2].set_ylabel('Gold page hit rate')
for j, (v, hits) in enumerate(zip(p_vals, [pa['v1_lexical_hits'], pa['v2_neural_hits']])):
    axes[2].text(j, v + 0.04, f'{hits}/{pa["n_non_p1_cases"]} ({int(v*100)}%)', ha='center', fontsize=8.5)
fig.savefig(WORK / 'retrieval-and-passage.png', dpi=180)
plt.close(fig)

# === Generate Figure 4: Multi-Domain Audit & Adversarial Stress Test ===
fig, axes = plt.subplots(1, 2, figsize=(8.8, 2.25), layout='constrained')
arms_lbl = ['Abstract\nonly', 'PDF + Quote\n(v1)', 'PDF + Entailment\nVerifier (v2)']
arms_acc = [v2['arms'][k]['accuracy'] * 100 for k in ['abstract_only', 'pdf_quote_v1', 'pdf_verified_v2']]
axes[0].bar(arms_lbl, arms_acc, color=['#91b6ff', '#5685f5', '#2454ed'], width=0.52)
axes[0].set_ylim(0, 116)
axes[0].set_title('Multi-domain eligibility (30 checks, 6 papers)', fontsize=9.5, fontweight='bold')
axes[0].set_ylabel('Label agreement (%)')
for j, (pct, k) in enumerate(zip(arms_acc, ['abstract_only', 'pdf_quote_v1', 'pdf_verified_v2'])):
    c = v2['arms'][k]['correct']
    axes[0].text(j, pct + 3, f'{c}/30 ({pct:.1f}%)', ha='center', fontsize=8.5)

s_lbl = ['v1 Quote-Only\n(ALCE baseline)', 'v2 Entailment +\nCounter-Evidence']
s_acc = [stress['v1_quote_only_correct'] / stress['n'] * 100, stress['v2_verifier_correct'] / stress['n'] * 100]
s_err = [stress['v1_false_accepts_on_traps'] / 6 * 100, stress['v2_false_accepts_on_traps'] / 6 * 100]
x = [0, 1]
axes[1].bar([i - 0.18 for i in x], s_acc, width=0.34, label='Overall accuracy', color='#0b7a75')
axes[1].bar([i + 0.18 for i in x], s_err, width=0.34, label='False-accept rate on traps', color='#be185d')
axes[1].set_xticks(x)
axes[1].set_xticklabels(s_lbl)
axes[1].set_ylim(0, 136)
axes[1].set_title('Adversarial verbatim-quote stress test (n=12)', fontsize=9.5, fontweight='bold')
axes[1].set_ylabel('Percentage (%)')
axes[1].legend(fontsize=7.5, frameon=False, loc='upper center', ncol=2)
for i, (a, e) in enumerate(zip(s_acc, s_err)):
    axes[1].text(i - 0.18, a + 3, f'{int(a)}%', ha='center', fontsize=8)
    axes[1].text(i + 0.18, e + 3, f'{int(e)}%', ha='center', fontsize=8)
fig.savefig(WORK / 'verification-gains.png', dpi=180)
plt.close(fig)

# =====================================================================
# PAGE 1: HERO, OVERVIEW & CAPABILITY MATRIX VS SCHOLAR & ASTA
# =====================================================================
add('PAPERTRAIL 2.0 / PAPER FINDER TRIAL REPORT / 6 DECEMBER 2026', 'label')
add('From papers to<br/>verified scientific evidence.', 'hero')
add('An end-to-end agentic literature research system that goes beyond flat link ranking and abstract summaries — combining bidirectional citation snowballing, neural PDF reading, two-stage adversarial entailment verification, and a provenance-backed Research Evidence Graph. Deployed live on Vercel (Fluid Compute + Neon Postgres) and rigorously evaluated.')

hero_img = OUT / 'PaperTrail-V2-Evidence-Graph-Hero.jpg'
story.extend([Image(str(hero_img), width=483, height=302), Spacer(1, 4)])
add('Figure 1. Live PaperTrail 2.0 Research Evidence Graph deployed on Railway. Typed Method, Dataset, Claim, and Limitation nodes link directly to verified PDF quotes and page numbers, with automated Conflict Radar and Method x Dataset Gap Discovery.', 'caption')

add('Capability comparison: Google Scholar vs. Ai2 Asta Find Papers vs. PaperTrail 2.0', 'sub')
table([
    ['Capability', 'Google Scholar', 'Ai2 Asta Find Papers', 'PaperTrail 2.0 (Ours)'],
    ['Search & citation discovery', 'Keyword + manual dates; massive index', 'LLM intent routing + semantic snippets', 'arXiv + OpenAlex + RRF + CPU GTE-ModernBERT + Backward & Forward Snowballing'],
    ['Structured criteria screening', 'None (flat blue links)', 'Abstract / snippet criteria labels', 'Abstract ledger + Structured Compare Table + full-PDF diff matrix'],
    ['Full-text PDF reading', 'External link only', 'Limited to indexed snippets in Find Papers', 'PyMuPDF layout/table/section extraction + local ONNX neural page selection (8/10 vs 3/10 @14k)'],
    ['Entailment vs. quote check', 'None', 'Quote/snippet attribution only', 'Two-stage Adversarial Entailment Critic + Related Work flagging + counter-passage sweep (12/12 vs 6/12)'],
    ['Cross-paper graph & gaps', 'Cited-by list only', 'Paper list (prose reports in AstaBrief)', 'Provenance-backed Method/Dataset/Claim/Limitation Graph, Conflict Radar & Gap Matrix'],
], [95, 92, 112, 184], style_name='tiny')
add('Honesty principle: We preserve all mixed retrieval results and negative findings unchanged. Google Scholar leads familiar known-item lookup under expert keywords; PaperTrail 2.0\'s distinctive value lies in structured verification, counter-evidence auditing, and provenance-backed synthesis.', 'small')
page()

# =====================================================================
# PAGE 2: PART 1 (O1) — OBSERVE, COMPARE, AND SURVEY SOTA
# =====================================================================
section('01 / Observe, compare & survey', 'Treat the strongest baseline fairly.')
add('To evaluate how Ai2\'s Asta Find Papers works and how it compares with Google Scholar (O1), we designed two frozen evaluation strata prior to executing searches: (1) six familiar known-item diagnostic tasks plus two constrained multi-criteria topic queries, and (2) eight official LitSearch queries (quality 2, specificity 1, sampled from rows >=100, seed 20261205) strictly outside the November development slice. Asta ran default Find Papers; Google Scholar received fixed expert keyword queries plus explicit year controls for constrained tasks; PaperTrail received only the raw natural-language question (never gold titles). First paper-list titles were recorded verbatim without counting narrative citations as ranked hits.')

table([
    ['Evidence source', 'Key observation', 'Design implication for PaperTrail 2.0'],
    ['Live Asta Find Papers', 'Specific-item queries can return a single exact hit; broad topical queries expose criteria, snippets, and candidate pools. On the RAG diagnostic, a broad hallucination survey outranked the seminal RAG paper.', 'Separate explicit search goal (specific paper vs. topical discovery); inspect direct source evidence rather than trusting relevance labels.'],
    ['Live Google Scholar', 'Ranked 6/6 familiar targets first under expert keyword queries. However, date limits require manual UI filters, and Scholar offers zero criteria checking, full-text verification, or cross-paper synthesis.', 'Treat expert-query Scholar as a strong retrieval baseline; focus innovation on deep reading, entailment auditing, and structured synthesis.'],
    ['Frozen Asta source [1,2]', 'Structured query analysis routes requests to intent-specific pipelines and LLM judgments over abstracts/snippets. The public snapshot explicitly diverges from the evolving production service.', 'Keep LangGraph state transitions bounded and inspectable; never conflate public source snapshots with live production internals.'],
    ['Observed failure modes', 'Asta highlights negation and criteria spread across paper sections as difficult. Quote-matching LLMs frequently cite Related Work or partial keyword matches as support; hosted APIs can throttle.', 'Build section-aware neural PDF reading, independent Stage-2 entailment & counter-evidence verification, and preserve provider failures transparently.'],
], [92, 218, 173])

add('State-of-the-art literature survey and research positioning (C1.4)', 'sub')
add('<b>1. Scholarly retrieval &amp; multi-channel fusion:</b> LitSearch [4] introduces realistic expert-authored literature search questions, though transferring queries to live evolving indexes differs from its fixed-corpus leaderboard. BEIR [5] demonstrates that zero-shot neural rankers vary sharply across domains and rarely dominate lexical retrieval everywhere. Reciprocal Rank Fusion (RRF) [6] provides a scale-free way to combine heterogeneous lexical, semantic, and citation channels. Building on these insights, PaperTrail 2.0 fuses arXiv Atom, OpenAlex keyword + native Qwen3-Embedding-0.6B semantic search [13], bidirectional citation snowballing (backward references + forward citing works), and a pinned CPU int8 ONNX cross-encoder (Alibaba-NLP/gte-reranker-modernbert-base [12]).')
add('<b>2. Systematic screening, scientific claim verification &amp; cited generation:</b> ASReview [7] demonstrates active-learning screening over titles and abstracts, leaving deep methodological verification to manual full-text review. SciFact and SciFact-Open [8,9] formalize tri-state scientific verification (support, refute, insufficient evidence) over incomplete pools, proving that calibrated abstention is essential. Most importantly, ALCE [10] established that <i>citation attribution does not guarantee logical entailment</i>: LLMs frequently quote real verbatim sentences that fail to prove the claim or belong to Related Work. Self-RAG [11] motivates interleaved retrieval and critique via learned reflection tokens; PaperTrail 2.0 achieves decoupled adversarial critique at inference time without custom model training.')
add('<b>3. Beyond cited prose reports &amp; paper-only citation maps:</b> Ai2\'s AstaBrief (October 2026) [3] generates cited scientific prose reports, while tools like Connected Papers plot paper-level similarity networks. PaperTrail 2.0 advances beyond both by making the <b>abstract-to-full-text eligibility transition</b> verifiable (with active counter-evidence hunting in Limitations/Experiments) and turning a reading list into a <b>typed, provenance-gated Claim-Method-Dataset-Limitation Knowledge Graph</b> with Conflict Radar and automated research-gap discovery.')
page()

# =====================================================================
# PAGE 3: PART 2 (O2) — SYSTEM ARCHITECTURE & IMPLEMENTATION
# =====================================================================
section('02 / Design and implementation', 'A bounded, inspectable agent architecture.')
add('PaperTrail 2.0 is implemented as a production FastAPI + React + PostgreSQL (SQLite locally) service orchestrated by a bounded LangGraph workflow (<code>server/agent.py</code>), paired with modular engines for neural PDF reading (<code>server/reading.py</code>), two-stage entailment verification (<code>server/verifier.py</code>, <code>server/audit.py</code>), provenance-backed knowledge graphs (<code>server/knowledge_graph.py</code>), and live full-PDF grounded Q&amp;A (<code>server/grounded_chat.py</code>).')

story.extend([Image(str(WORK / 'architecture-v2.png'), width=483, height=134), Spacer(1, 5)])
add('Figure 2. PaperTrail 2.0 end-to-end architecture: bounded multi-channel discovery and bidirectional snowballing (top) flow into neural PDF reading, two-stage adversarial entailment verification, Research Evidence Graph extraction, and full-PDF Q&amp;A (bottom).', 'caption')

table([
    ['Pipeline stage', 'Implemented behavior and engineering rationale'],
    ['1. Plan & Goal', 'Hosted Gemini proposes 1-3 queries, up to 5 explicit criteria, and year/open-access filters. Explicit Search Goal (Explore a topic vs. Find a specific paper) and Search Depth controls are placed directly on the home search bar and Refine Search panel.'],
    ['2. Retrieve & Dedup', 'Queries arXiv Atom API (serialized >=3.1s, cached 24h, Retry-After cooldowns) plus OpenAlex keyword and native semantic search. Deduplicates by normalized DOI/title while retaining multi-channel provenance; RRF keeps top 60 candidates plus 20 protected semantic anchors.'],
    ['3. Rerank & Snowball', 'Pinned CPU GTE-ModernBERT int8 ONNX reranks candidates locally with DB caching. Diligent mode performs bidirectional citation snowballing: backward references from top-3 papers (foundations) + forward citing works of top-2 papers (high-impact descendants), re-enforcing year, OA, and retraction filters.'],
    ['4. Assess & Repair', 'Evaluates up to 15 abstracts with tri-state criteria and deterministic verbatim quote checks. LangGraph allows at most one targeted semantic gap-repair round within a hard 12-call API budget and returns up to 30 ranked papers with Why-Ranked provenance pills.'],
    ['5. Neural PDF Reader', 'Reads arXiv PDFs and workspace-private uploaded PDFs (up to 20/workspace, 20 MB each, quota meter, workspace-scoped DELETE). PyMuPDF (fallback pypdf) extracts layout-ordered text, detects tables and section roles (Abstract, Related Work, Method, Experiments, Limitations, References), and uses local ONNX cross-encoder scoring to fill the 48k-char context budget.'],
    ['6. Verify & Graph', 'Audit mode runs Stage-1 full-text PDF checks + Stage-2 independent Adversarial Entailment Verification. Graph mode extracts typed Method/Dataset/Claim/Limitation nodes, prunes ungrounded hallucinations deterministically, detects Cross-Paper Conflicts, and computes Method x Dataset research gaps.'],
    ['7. Ask & Export', 'Live Ask Papers tab supports full-PDF or abstract grounded Q&A with highlighted quote context. Exports BibTeX, formula-safe CSV, JSON, Audit Notes JSON, Graph JSON, and Mermaid flowcharts.'],
], [95, 388], style_name='tiny')

add('Models, execution &amp; security boundaries', 'sub')
add('<b>Models:</b> Hosted <code>gemini-3.6-flash</code> (availability fallback <code>gemini-2.5-flash</code>) performs planning, assessment, Stage-2 entailment critique, Q&amp;A, and graph extraction; model identity is logged per artifact. Local CPU reranking, neural page selection, and adversarial counter-passage retrieval reuse pinned <code>Alibaba-NLP/gte-reranker-modernbert-base</code> int8 ONNX (revision <code>f7481e6055501a30fb19d090657df9ec1f79ab2c</code> [12]). No new model weights were trained.<br/>'
    '<b>Security &amp; operational limits:</b> Single app worker/replica (queues and rate limits are process-local). Workspace bearer tokens are SHA-256 hashed server-side; all reads, chats, downloads, and deletes enforce workspace ownership. Document text is strictly untrusted data. Scanned image-only PDFs require external OCR; sparse/skipped pages are explicitly counted and displayed in the UI.', 'small')
page()

# =====================================================================
# PAGE 4: O2 RETRIEVAL, COMPARE TABLE & NEURAL PASSAGE ABLATION
# =====================================================================
section('03 / Retrieval & reading evaluation', 'Preserve losses; measure every upgrade.')
add('Retrieval evaluation measures canonical exact-title known-target Hit@10 and MRR@10 on the two frozen December strata (familiar targets n=6; official LitSearch extension n=7 after uniformly excluding query 111 whose official gold title is empty). All first-run outputs remain preserved unmodified. Alongside retrieval, we evaluate PaperTrail 2.0\'s upgraded neural PDF passage selector in a zero-LLM-cost deterministic ablation under a tight 14,000-character budget.')

comp_img = OUT / 'PaperTrail-V2-Compare-Table.jpg'
story.extend([Image(str(comp_img), width=483, height=225), Spacer(1, 4)])
add('Figure 3. Live PaperTrail 2.0 Compare Table view for the GNN explanation query, displaying Year, Citation counts, Why-Ranked provenance pills (arXiv, OpenAlex keyword/semantic, Coverage repair, local GTE-ModernBERT CE scores), criterion chips, and one-click Audit actions.', 'caption')

rows = [['Frozen retrieval stratum', 'Scholar Hit / MRR', 'Asta Hit / MRR', 'PaperTrail Hit / MRR']]
for label, report in [('Familiar targets (n=6)', diagnostic), ('Official LitSearch extension (n=7)', extension)]:
    rows.append([label, *[f"{report['retrieval'][k]['hits']}/{report['retrieval'][k]['n']} / {report['retrieval'][k]['mrr']:.3f}" for k in keys]])
table(rows, [155, 109, 109, 110])

story.extend([Image(str(WORK / 'retrieval-and-passage.png'), width=483, height=118), Spacer(1, 4)])
add('Figure 4. Left & Center: Preserved first-run December MRR@10 across Scholar, Asta, and PaperTrail (different live indexes). Right: Deterministic tight-budget (14k-char) gold-page recall comparing v1 lexical heuristics (3/10) vs. PaperTrail 2.0 PyMuPDF + local GTE-ModernBERT ONNX passage selection (8/10, +50 pp at zero extra LLM cost).', 'caption')

new_runs = [load(p) for p in (EVAL_DEC / 'papertrail').glob('*.json')] + [load(p) for p in (EVAL_DEC / 'extension' / 'papertrail').glob('*.json')]
warned = sum(bool(r['result'].get('warnings')) for r in new_runs)
times = [r['elapsed_seconds'] for r in new_runs]
add(f'<b>Key O2 findings &amp; negative result retained:</b> (1) Every familiar target was present in PaperTrail\'s candidate pool (semantic retrieval placed 5/6 first), but downstream reranking sometimes demoted classic originals behind derivatives/surveys. A frozen wording-based automatic anchoring replay raised familiar MRR from 0.625 to 0.917, yet regressed the official LitSearch extension from 0.393 to 0.321 — so automatic switching was <i>rejected</i> and Search Goal was elevated directly to the user search bar. (2) Under a tight 14k-char budget across all 10 non-page-1 gold evidence anchors in our 6-paper set, PyMuPDF + ONNX neural page selection lifted gold-page recall from <b>3/10 (30%) to 8/10 (80%)</b> (+50 pp). (3) All {len(new_runs)} preserved December runs completed retrieval ({warned} retained hosted warnings; median client time {statistics.median(times):.1f}s); v2 increased primary timeout to 65s and bounded graph context to 18k chars/paper for robustness.', 'small')
page()

# =====================================================================
# PAGE 5: PART 3 (O3) INNOVATION #1 — TWO-STAGE VERIFICATION & STUDY A
# =====================================================================
section('04 / Innovation #1: Entailment verification', 'Close the quote-vs.-entailment gap.')
add('<b>Motivation (C3.1):</b> Relevant-looking papers routinely fail hard inclusion criteria whose details live in Section 4 tables or Limitations rather than the abstract. Worse, as ALCE [10] showed, standard verbatim quote checks only confirm <i>string presence</i> — not whether the quote logically entails the criterion or belongs to Related Work. PaperTrail 2.0 introduces a <b>Two-Stage Adversarial Entailment &amp; Counter-Evidence Verifier</b> (<code>server/verifier.py</code>):')
add('<b>Stage 1 (Deterministic attribution &amp; section profiling):</b> Verifies exact normalized quote spans, extracts a 280-character surrounding context window for UI highlighting, classifies the section role (<code>Experiments</code>, <code>Method</code>, <code>Limitations</code>, <code>Related Work</code>, <code>References</code>), and flags Related Work attribution cues (e.g., <code>"prior work"</code>, <code>"et al. (2020)"</code>, <code>"unlike"</code>).<br/>'
    '<b>Stage 2 (Adversarial counter-passage sweep &amp; isolated entailment critic):</b> For every confident <code>supported</code>/<code>contradicted</code> row, the local CPU GTE-ModernBERT ONNX model retrieves the highest-scoring potentially conflicting passage from <i>other</i> pages of the paper (prioritizing <code>Limitations</code>, <code>Experiments</code>, and <code>Conclusion</code>). An isolated LLM critic inspects only <code>(criterion, proposed_status, quote, context_window, section_role, counter_passage)</code> and emits <code>entailed</code>, <code>qualified</code>, <code>insufficient</code> (auto-downgraded to <code>uncertain</code>), or <code>refuted</code> (requiring a deterministically verified counter-quote before flipping the verdict).', 'small')

audit_img = OUT / 'PaperTrail-V2-Verified-Audit.jpg'
story.extend([Image(str(audit_img), width=483, height=238), Spacer(1, 4)])
add('Figure 5. Live PaperTrail 2.0 Two-Stage Verified Audit on uploaded LoRA, RAG, and DPO PDFs (showing PyMuPDF page/table coverage badges, 4-metric KPI strip, and interactive entailment-verified coverage matrix).', 'caption')

add('Study A: Multi-domain eligibility audit (30 preregistered checks, 6 papers, 4 domains)', 'sub')
add('Before running any inference, we froze 30 checks (<code>evaluation/v2/protocol.json</code>, SHA-256 recorded) across 6 real arXiv papers spanning NLP/LLMs (LoRA [14], RAG [16], DPO [15]), Graph ML (GNNExplainer [19]), Computer Vision (ViT [20]), and Clinical AI (Med-PaLM [21]): 12 full-text support, 6 contradiction, 6 adversarial traps, and 6 unanswerable abstentions. All 3 arms used identical criteria and prompts with zero post-hoc tuning.')
table([
    ['Outcome across 30 preregistered checks (6 papers, 4 domains)', 'Abstract-only', 'PDF + Quote (v1)', 'PDF + Verifier (v2)'],
    ['Agrees with source-verified label', f"{v2['arms']['abstract_only']['correct']}/30 ({v2['arms']['abstract_only']['accuracy']*100:.1f}%)", f"{v2['arms']['pdf_quote_v1']['correct']}/30 ({v2['arms']['pdf_quote_v1']['accuracy']*100:.1f}%)", f"{v2['arms']['pdf_verified_v2']['correct']}/30 ({v2['arms']['pdf_verified_v2']['accuracy']*100:.1f}%)"],
    ['Confident resolved checks / Wrong confident errors', f"{v2['arms']['abstract_only']['confident_predictions']} / {v2['arms']['abstract_only']['wrong_confident_errors']}", f"{v2['arms']['pdf_quote_v1']['confident_predictions']} / {v2['arms']['pdf_quote_v1']['wrong_confident_errors']}", f"{v2['arms']['pdf_verified_v2']['confident_predictions']} / {v2['arms']['pdf_verified_v2']['wrong_confident_errors']}"],
    ['Adversarial traps correct / Unanswerable abstentions correct', f"{v2['arms']['abstract_only']['adversarial_traps_correct']}/6 · {v2['arms']['abstract_only']['abstentions_correct']}/6", f"{v2['arms']['pdf_quote_v1']['adversarial_traps_correct']}/6 · {v2['arms']['pdf_quote_v1']['abstentions_correct']}/6", f"{v2['arms']['pdf_verified_v2']['adversarial_traps_correct']}/6 · {v2['arms']['pdf_verified_v2']['abstentions_correct']}/6"],
    ['Paired paper-cluster gain vs. Abstract-only (95% bootstrap CI)', 'Baseline', '+26.7 pp [+6.7, +50.0]', '+26.7 pp [+6.7, +50.0]'],
], [220, 86, 88, 89])
page()

# =====================================================================
# PAGE 6: STUDY B — ADVERSARIAL VERBATIM-QUOTE STRESS TEST (FULL 12 CASES)
# =====================================================================
section('05 / Adversarial verifier stress test', 'Catching ALCE quote-without-entailment traps.')
add('In Study A, Gemini 3.6 Flash\'s Stage-1 prompt was conservative enough to make zero false-confident errors, leaving an essential question: <i>when a Stage-1 model does make realistic ALCE-style mistakes — quoting a real verbatim sentence from the PDF that fails to entail the claim — does PaperTrail 2.0\'s Stage-2 Verifier reliably catch it without harming valid evidence?</i>')
add('To isolate Stage-2 verifier precision and recall directly, Study B (<code>evaluation/v2/run_adversarial_stress.py</code>) constructs <b>12 controlled cases across all 6 multi-domain papers</b> where <i>every single quote is a verified verbatim substring of the PDF</i>: 6 genuinely entailed primary-evidence quotes and 6 real verbatim ALCE traps (Related Work, References, exam-question RCT, partial scope, and a claim contradicted later in the paper). Because every quote is verbatim, <b>v1 Quote-Attribution accepts 12/12 (6/6 false accepts = 100% trap failure!)</b>. PaperTrail 2.0\'s Stage-2 Verifier achieves <b>12/12 (100% accuracy, 0/6 false accepts, 6/6 entailed retained)</b>.')

story.extend([Image(str(WORK / 'verification-gains.png'), width=483, height=104), Spacer(1, 4)])
add('Figure 6. Left: Multi-domain Study A agreement across 30 checks (6 papers, 4 domains). Right: Adversarial verbatim-quote stress test (n=12): v1 quote-presence suffers 100% false-accept rate on verbatim traps (50% overall accuracy), while PaperTrail 2.0 Stage-2 Entailment + Counter-Evidence Verification eliminates every false accept (100% accuracy).', 'caption')

stress_rows = [['Paper', 'Case Type', 'Verbatim PDF Quote (abbreviated)', 'v1 Quote', 'v2 Verifier Outcome']]
for r in stress['rows']:
    kind_lbl = 'Primary entailed' if r['kind'] == 'entailed' else r['kind'].replace('trap_', 'TRAP: ').replace('_', ' ')
    q_short = (r['quote'][:48] + '...') if len(r['quote']) > 48 else r['quote']
    v2_lbl = f"{r['v2_status']} ({r['v2_verification']})"
    stress_rows.append([f"{r['arxiv_id']} (p.{r['page']})", kind_lbl, q_short, r['v1_status'], v2_lbl])
table(stress_rows, [72, 92, 158, 52, 109], style_name='tiny', pad=2.6)

add('<b>Highlight discovery:</b> On RAG (<code>2005.11401</code>), when Stage-1 falsely claimed <code>"Keeps the BART generator fixed"</code> by citing the real verbatim phrase <code>"We use BART-large..."</code> from p. 3, our local CPU cross-encoder counter-passage sweep independently retrieved the fine-tuning passage from p. 4 and the Stage-2 critic <b>flipped the false positive into a deterministically verified <code>contradicted</code> (<code>refuted_by_verifier</code>)</b>! Similarly, it caught <code>"object detection (Hu et al., 2018; Carion et al., 2020), video processing"</code> as Related Work on ViT p. 2, <code>"Adam Santoro"</code> as a bibliography author on GNNExplainer p. 10, and <code>"Patients were randomly assigned..."</code> as a medical exam question rather than a Med-PaLM clinical trial on p. 36.', 'small')
page()

# =====================================================================
# PAGE 7: INNOVATION #2 — PROVENANCE-BACKED RESEARCH EVIDENCE GRAPH
# =====================================================================
section('06 / Innovation #2: Research Evidence Graph', 'Map claims, conflicts & untested gaps.')
add('<b>Beyond citation bubbles (C3.1 - C3.2):</b> Standard literature graphs only connect paper A to paper B via citation links. Researchers actually need to synthesize <i>which methods were evaluated on which datasets, where papers conflict, and which combinations remain untested</i>. PaperTrail 2.0\'s Research Evidence Graph (<code>server/knowledge_graph.py</code>) transforms a 1-4 paper reading list into an interactive, provenance-gated knowledge graph:')
add('<b>1. Typed Scientific Schema &amp; Canonicalization:</b> Extracts <code>Paper</code>, <code>Method</code>, <code>Dataset</code>, <code>Claim</code>, and <code>Limitation</code> nodes plus <code>PROPOSES</code>, <code>EVALUATES_ON</code>, <code>REPORTS_CLAIM</code>, <code>HAS_LIMITATION</code>, <code>SUPPORTS</code>, and <code>CONTRADICTS</code> edges. Alias normalization merges shared benchmarks (e.g., <code>NQ</code>/<code>Natural Questions</code>, <code>WMT14</code>/<code>WMT 2014</code>) across papers.<br/>'
    '<b>2. Deterministic Grounding Gate:</b> Every single entity, edge, and cross-paper conflict link MUST match an exact verbatim quote in its source PDF via <code>reading.locate_quote_context()</code>. Any ungrounded hallucination is deterministically dropped before rendering, with drop statistics displayed openly in the UI.<br/>'
    '<b>3. Automated Conflict Radar &amp; Research Gap Matrix:</b> Cross-paper <code>CONTRADICTS</code> edges require verified quotes from <i>both</i> papers and appear side-by-side in the Conflict Radar. Simultaneously, a <code>Method x Dataset</code> coverage matrix flags untested combinations and attaches one-click <code>"Search to fill gap"</code> buttons. Graphs export cleanly as <b>Graph JSON</b> and <b>Mermaid</b>.', 'small')

add('Multi-collection Research Evidence Graph evaluation (2 collections, 6 papers)', 'sub')
gl, gc = g_llm['graph'], g_cross['graph']
table([
    ['Collection (3 full PDFs each)', 'Entities Verified / Proposed', 'Edges Verified / Dropped', 'Cross-Paper Links Verified / Dropped', 'Verified Conflicts / Agreements', 'Untested Method x Dataset Gaps'],
    ['LLM Methods (LoRA, RAG, DPO)', f"{gl['grounding_stats']['verified_entities']}/{gl['grounding_stats']['proposed_entities']} (1 dropped)", f"{gl['grounding_stats']['verified_edges']} / {gl['grounding_stats']['dropped_edges']}", f"{gl['grounding_stats']['verified_links']}/{gl['grounding_stats']['proposed_links']} (0 dropped)", f"{len(gl['conflicts'])} conflict · {len(gl['agreements'])} agreement", str(len(gl['untested_gaps']))],
    ['Cross-Domain (GNNExplainer, ViT, Med-PaLM)', f"{gc['grounding_stats']['verified_entities']}/{gc['grounding_stats']['proposed_entities']} (1 dropped)", f"{gc['grounding_stats']['verified_edges']} / {gc['grounding_stats']['dropped_edges']}", f"{gc['grounding_stats']['verified_links']}/{gc['grounding_stats']['proposed_links']} (1 dropped)", f"{len(gc['conflicts'])} conflict · {len(gc['agreements'])} agreement", str(len(gc['untested_gaps']))],
], [115, 80, 68, 86, 78, 56], style_name='tiny')

add('Concrete verified cross-paper discoveries surfaced by the graph', 'sub')
add('<b>Verified Conflict (<code>LLM Methods</code>):</b> <i>"Full parameter updates versus parameter-efficient adaptation"</i> — LoRA freezes all pretrained weights and injects low-rank matrices with zero added inference latency, whereas RAG and DPO perform end-to-end parameter fine-tuning of language model / generator weights (both sides backed by verified PDF quotes).<br/>'
    '<b>Verified Agreement (<code>LLM Methods</code> &amp; <code>Cross-Domain</code>):</b> Both RAG and DPO explicitly build on parametric world knowledge acquired during unsupervised pretraining; in Cross-Domain, both GNNExplainer and Med-PaLM highlight post-hoc interpretability/alignment barriers blocking direct high-stakes deployment.<br/>'
    '<b>Deterministic Hallucination Filtering in Action:</b> Across the two collections, the grounding gate caught and removed <b>2 ungrounded entities, 3 ungrounded edges, and 1 ungrounded cross-paper link</b> that failed exact verbatim attribution — demonstrating why deterministic post-extraction verification is essential for scientific graphs.', 'small')

add('Honest scientific limits of our Part 3 evaluations', 'sub')
add('Labels in Studies A and B were authored from direct source-page inspection rather than blinded multi-human adjudication; Study B intentionally injects verbatim traps to measure Stage-2 verifier precision/recall rather than natural Stage-1 error frequency. Evidence Graph recall against an exhaustive human-annotated knowledge graph and measured researcher time-savings remain future work.', 'small')
page()

# =====================================================================
# PAGE 8: DELIVERY, ACCOUNTABILITY, LIVE VERIFICATION & AI TOOL USAGE
# =====================================================================
section('07 / Delivery & accountability', 'Reproducible, live-verified, and transparent.')
add('<b>Live Deployment:</b> https://papertrail-six-kappa.vercel.app &nbsp;·&nbsp; <b>Public Code:</b> https://github.com/CosmicAlpaca/papertrail-research-agent<br/>'
    '<b>Infrastructure:</b> Vercel Services on Fluid Compute (<code>nguyn-99ea/papertrail</code>, Vite frontend + FastAPI Python 3.12 backend) with managed Neon Postgres (<code>papertrail-db</code>), migrated from the earlier Railway trial deployment.')

table([
    ['Trial Brief Criterion', 'Delivered PaperTrail 2.0 evidence and honest scope'],
    ['O1 / C1.1 - C1.3', 'Two frozen December comparisons (familiar n=6, LitSearch ext. n=7), competitive expert Scholar baseline, live Asta observations separated from frozen source snapshot, preserved negative findings & missing-gold exclusion.'],
    ['O1 / C1.4', 'SOTA literature survey (LitSearch, BEIR, RRF, ASReview, SciFact/Open, ALCE, Self-RAG, AstaBrief, GTE-ModernBERT, OpenAlex semantic search) explicitly mapped to design decisions.'],
    ['O2 / C2.1 - C2.2', 'Bounded LangGraph agent, arXiv + OpenAlex + bidirectional citation snowballing, CPU ONNX reranker & neural page selector, Compare Table, Ask Papers full-PDF Q&A, PDF quota/delete lifecycle, Day/Night UI, PostgreSQL.'],
    ['O2 / C2.3', 'Preserved 13 scorable target queries + rejected automatic intent-switching replay + new 10-case deterministic neural passage ablation (3/10 -> 8/10, +50 pp). Honest limits; no fabricated superiority claim.'],
    ['O3 / C3.1 - C3.3', 'Two-Stage Adversarial Entailment Verifier + Provenance-Backed Research Evidence Graph (Conflict Radar & Gap Matrix). Evaluated via 30-check multi-domain study (+26.7 pp over abstract), 12-case verbatim-trap stress test (6/12 -> 12/12), and 2 multi-paper graph studies.'],
    ['Deliverables', 'Written research report (8 main pages + references); public GitHub code & clean source ZIP; 5-minute continuous live browser navigation video with Vietnamese narration (not slides).'],
], [95, 388])

add('Verification, testing &amp; reproduction instructions', 'sub')
add('<b>Automated Tests &amp; Build:</b> <b>28/28 automated tests pass</b> (<code>python -m pytest -q</code>), covering source boundaries, DOI/title dedup, bidirectional snowballing, PyMuPDF + neural passage selection, Stage-2 entailment downgrades &amp; counter-evidence refutation, fabrication rejection in Audit &amp; Knowledge Graph, workspace-isolated PDF upload/download/delete, and search-goal invariants. Vite production bundle builds cleanly in ~2.8s.<br/>'
    '<b>Live Browser Audit &amp; Video:</b> Live Railway deployment verified via browser automation (<code>HTTP 200</code>, <code>0 console errors</code>, <code>0 failed network requests</code>, Day/Night toggle, single-row Search Goal &amp; Depth controls, My PDFs quota bar) and recorded end-to-end as a 5-minute continuous 30fps live browser navigation video with synchronized voiceover (<code>PaperTrail-Demo-Video.mp4</code> / <code>docs/PaperTrail-Feature-Tour.mp4</code>).<br/>'
    '<b>Reproduce locally:</b> Clone the repo, install <code>requirements.txt</code> + <code>pytest</code>, copy <code>.env.example</code> to private <code>.env</code> with your OpenAlex/Gemini keys, run <code>pytest -q</code>, <code>python -m evaluation.december_metrics</code>, <code>python -m evaluation.v2.run_v2_suite</code>, and <code>python -m evaluation.v2.run_adversarial_stress</code>.', 'small')

add('How AI tools were used (staying in charge)', 'sub')
add('AI assistants (Codex and Antigravity) accelerated literature inspection, FastAPI/React engineering, automated test authoring, browser verification, live navigation capture, and report typesetting. Throughout the project, <b>human scientific judgment and deterministic guardrails stayed in charge</b>: preregistered evaluation protocols hashed before inference, deterministic verbatim quotation and span validation, strict preservation of negative results (the rejected automatic intent-switching replay and transient provider timeouts), and transparent separation between deterministic grounding checks and AI interpretations. No new model training, undisclosed human adjudication, or fabricated metrics are claimed.', 'small')
page()

# =====================================================================
# PAGE 9: REFERENCES (NOT COUNTED IN MAIN PAGES)
# =====================================================================
section('References', 'Primary sources and artifact provenance')
refs = [
    '[1] Ai2. Introducing Ai2 Paper Finder. https://allenai.org/blog/paper-finder',
    '[2] AllenAI. Frozen Paper Finder source; README blob b8c983ae8963b1132ea2b488fb5cca9d612ec198. https://github.com/allenai/asta-paper-finder',
    '[3] Ai2. Open-sourcing AstaBrief, 2 October 2026. https://allenai.org/blog/astabrief ; AstaBench: https://allenai.org/asta/bench',
    '[4] Ajith et al. LitSearch, EMNLP 2024. https://aclanthology.org/2024.emnlp-main.840/ ; https://huggingface.co/datasets/princeton-nlp/LitSearch',
    '[5] Thakur et al. BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of Information Retrieval Models (2021). https://arxiv.org/abs/2104.08663',
    '[6] Cormack, Clarke and Buettcher. Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods (2009). https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf',
    '[7] van de Schoot et al. An open source machine learning framework for efficient and transparent systematic reviews (ASReview, 2021). https://www.nature.com/articles/s42256-020-00287-7',
    '[8] Wadden et al. Fact or Fiction: Verifying Scientific Claims (SciFact, 2020). https://arxiv.org/abs/2004.14974',
    '[9] Wadden et al. SciFact-Open: Towards open-domain scientific claim verification (2022). https://arxiv.org/abs/2210.13777',
    '[10] Gao et al. Enabling Large Language Models to Generate Text with Citations (ALCE, 2023). https://arxiv.org/abs/2305.14627',
    '[11] Asai et al. Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection (2023). https://arxiv.org/abs/2310.11511',
    '[12] Alibaba-NLP. GTE ModernBERT reranker, model card and int8 ONNX exports. https://huggingface.co/Alibaba-NLP/gte-reranker-modernbert-base',
    '[13] OpenAlex semantic search & API: https://help.openalex.org/api/semantic-search/ ; arXiv API policy: https://info.arxiv.org/help/api/tou.html ; Scholar help: https://scholar.google.com/intl/en/scholar/help.html',
    '[14] Hu et al. LoRA: Low-Rank Adaptation of Large Language Models (2021). https://arxiv.org/abs/2106.09685',
    '[15] Rafailov et al. Direct Preference Optimization: Your Language Model is Secretly a Reward Model (2023). https://arxiv.org/abs/2305.18290',
    '[16] Lewis et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks (2020). https://arxiv.org/abs/2005.11401',
    '[17] Vaswani et al. Attention Is All You Need (2017). https://arxiv.org/abs/1706.03762',
    '[18] LangGraph: https://docs.langchain.com/oss/python/langgraph/overview ; Gemini OpenAI compatibility: https://ai.google.dev/gemini-api/docs/openai',
    '[19] Ying et al. GNNExplainer: Generating Explanations for Graph Neural Networks (NeurIPS 2019). https://arxiv.org/abs/1903.03894',
    '[20] Dosovitskiy et al. An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale (ICLR 2021). https://arxiv.org/abs/2010.11929',
    '[21] Singhal et al. Large Language Models Encode Clinical Knowledge (Med-PaLM, Nature 2023). https://arxiv.org/abs/2212.13138',
]
for ref in refs:
    add(escape(ref), 'small')
add('Live interfaces, Railway deployment, and v2 evaluations verified 6 December 2026. Private environment keys, database contents, workspace bearer tokens, and uploaded PDFs are excluded from public archives. Preserved December artifacts live under evaluation/december/; PaperTrail 2.0 multi-domain, adversarial, graph, and passage evaluations live under evaluation/v2/.', 'small')


def frame(c, doc):
    w, h = doc.pagesize
    c.setStrokeColor(LINE)
    c.line(56, 38, w - 56, 38)
    c.setFont('Body', 7.8)
    c.setFillColor(INK)
    c.drawString(56, 25, 'PAPERTRAIL 2.0 / RESEARCH ENGINEERING / 6 DEC 2026')
    c.drawRightString(w - 56, 25, str(doc.page))


out_pdf = OUT / 'PaperTrail-Research-Report.pdf'
doc = SimpleDocTemplate(
    str(out_pdf),
    pagesize=(595.28, 841.89),
    rightMargin=56, leftMargin=56, topMargin=40, bottomMargin=50,
    title='PaperTrail 2.0: Verified Scientific Evidence & Research Knowledge Graphs',
    author='PaperTrail',
)
doc.build(story, onFirstPage=frame, onLaterPages=frame)

from pypdf import PdfReader
pdf = PdfReader(out_pdf)
assert len(pdf.pages) == 9, f'Expected 8 main pages + 1 references page (9 total); got {len(pdf.pages)}'
assert 'Primary sources and artifact provenance' in pdf.pages[8].extract_text()
shutil.copy2(out_pdf, ROOT / 'docs' / 'PaperTrail-Research-Report.pdf')
print('Built expanded 8 main pages + 1 references page (9 pages total):', out_pdf)
