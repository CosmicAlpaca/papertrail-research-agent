"""Six main pages plus references, generated from preserved December evidence."""
import json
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

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs';OUT.mkdir(exist_ok=True)
WORK=ROOT/'work/december';WORK.mkdir(exist_ok=True)
EVAL=ROOT/'evaluation/december'
def load(path):return json.loads(path.read_text(encoding='utf8'))
diagnostic=load(EVAL/'metrics.json');extension=load(EVAL/'extension/metrics.json')
replay=load(EVAL/'ranking-policy-replay.json');audit=diagnostic['audit']
for system in ['asta','scholar','papertrail']:
    assert diagnostic['retrieval'][system]['n']==6,'Finish diagnostic observations'
    assert extension['retrieval'][system]['n']==7,'Finish all extension observations'
    if system!='papertrail':assert len(load(EVAL/'extension'/(system+'.json')))==8
assert audit['pdf']['total']==20
for name,file in [('Body','arial.ttf'),('Bold','arialbd.ttf')]:pdfmetrics.registerFont(TTFont(name,'C:/Windows/Fonts/'+file))
pdfmetrics.registerFontFamily('Body',normal='Body',bold='Bold')
INK=colors.HexColor('#12244c');BLUE=colors.HexColor('#2454ed');LINE=colors.HexColor('#cfddf5')
styles={
 'body':ParagraphStyle('body',fontName='Body',fontSize=9.5,leading=13.3,textColor=INK,spaceAfter=8),
 'small':ParagraphStyle('small',fontName='Body',fontSize=8.2,leading=11.4,textColor=INK,spaceAfter=6),
 'hero':ParagraphStyle('hero',fontName='Bold',fontSize=29,leading=34,textColor=INK,spaceAfter=14),
 'section':ParagraphStyle('section',fontName='Bold',fontSize=21,leading=26,textColor=INK,spaceAfter=14),
 'sub':ParagraphStyle('sub',fontName='Bold',fontSize=10.5,leading=14,textColor=INK,spaceBefore=6,spaceAfter=7),
 'label':ParagraphStyle('label',fontName='Bold',fontSize=8,leading=12,textColor=BLUE,spaceAfter=11)}
story=[]
def para(text,style='body'):return Paragraph(text,styles[style])
def add(text,style='body'):story.append(para(text,style))
def section(label,title):add(label.upper(),'label');add(title,'section')
def page():story.append(PageBreak())
def table(rows,widths):
    t=Table([[para(str(c),'small') for c in row] for row in rows],colWidths=widths,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eef4ff')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),('LINEBELOW',(0,0),(-1,0),.7,LINE),('LINEBELOW',(0,1),(-1,-1),.35,LINE)]))
    story.extend([t,Spacer(1,10)])

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False})
fig,axes=plt.subplots(1,2,figsize=(8.8,2.65),layout='constrained')
names=['Scholar','Asta','PaperTrail'];keys=['scholar','asta','papertrail']
for i,(label,report) in enumerate([('Six familiar targets',diagnostic),('Seven scorable LitSearch queries',extension)]):
    values=[report['retrieval'][k]['mrr'] for k in keys]
    axes[i].bar(names,values,color=['#91b6ff','#5685f5','#2454ed'],width=.55)
    axes[i].set_ylim(0,1.15);axes[i].set_title(label,fontsize=11);axes[i].set_ylabel('Known-target MRR@10')
    for j,value in enumerate(values):axes[i].text(j,value+.04,f'{value:.3f}',ha='center',fontsize=10)
fig.savefig(WORK/'retrieval-comparison.png',dpi=180);plt.close(fig)

add('PAPERTRAIL / PAPER FINDER TRIAL / 5 DECEMBER 2026','label')
add('Find papers.<br/>Make the evidence usable.','hero')
add('A working agent, a live comparison with Asta and Google Scholar, and a page-grounded eligibility audit. This report replaces the November pilot; its first-run artifacts remain unchanged.')
story.extend([Image(str(OUT/'PaperTrail-Eligibility-Audit.jpg'),width=483,height=339.6),Spacer(1,7)])
add('Figure 1. Actual deployed audit. Source quotations open at PDF pages; explicit counter-evidence changes the reading decision. Missing measurements remain uncertain.','small')
add('The contribution and the result','sub')
add('The advance is an inspectable transition from search relevance to eligibility: abstract checks, PDF evidence, counter-evidence and unresolved requirements are retained as a saved decision artifact. A constructed 20-check study resolved ten additional checks from PDF text while preserving four correct abstentions. This is exploratory evidence, not a general accuracy guarantee.')
add('Retrieval is mixed. Scholar wins the familiar-item comparison; harder queries expose misses across systems. An automatic ranking change that helped familiar examples regressed on the frozen extension and was rejected. No overall superiority over Scholar or Asta is claimed.','small')
page()

section('01 / Observe and survey','Treat the strongest baseline fairly.')
add('The study froze six familiar-item tasks and two constrained topic cases before searching, then separately sampled eight quality-2, specificity-1 LitSearch questions from rows 100 onward, seed 20261205, outside the November development slice. Asta uses default Find papers. Scholar receives fixed expert keyword queries and explicit years for constrained cases. PaperTrail receives the original question, never gold titles. Preserve first paper-list titles, rather than counting narrative citations as ranked results.')
table([['Evidence','Observation','Design implication'],
 ['Live Asta','Specific-item searches can return one paper; broad requests expose criteria, evidence and many candidates. In the RAG diagnostic, a broad survey preceded the target.','Separate paper identity from topical relevance; inspect evidence rather than trusting relevance labels.'],
 ['Live Scholar','Every familiar target ranked first with expert queries. Date restrictions require explicit controls.','Use a competitive keyword baseline and actual date filters.'],
 ['Frozen Asta source [1,2]','Structured query analysis routes to intent-specific workflows and LLM judgments over abstracts/snippets. The snapshot expressly differs from the evolving live product.','Bound and expose transitions; do not describe the current product solely from its public snapshot.'],
 ['Failure cases','Asta discussion identifies negation and criteria distributed across sections as difficult. PaperTrail also encountered provider quota failures.','Read source pages, retain uncertainty and preserve first failures.']],[90,228,165])
add('Research position','sub')
add('LitSearch [4] motivates realistic expert-checked queries, but this transfer to live indexes is not its fixed-corpus benchmark. BEIR [5] cautions against assuming ranker transfer; RRF [6] combines unlike retrieval scores. ASReview [7] already applies active learning to screening. SciFact and SciFact-Open [8,9] establish scientific support/refutation and incomplete evidence pools. ALCE [10] separates citation quality from correctness: finding a quotation does not prove entailment. Self-RAG [11] motivates retrieval and critique; its trained reflection model is not implemented here.')
add('AstaBrief, released in October 2026, already produces cited scientific reports [3]. Full-text question answering, citations, criteria and summaries are not new by themselves. The workflow contribution is a retained abstract-to-PDF eligibility diff and controlled audit, relative to the observed Find Papers flow. No worldwide priority or categorical absence-of-feature claim is made.','small')
page()

section('02 / Design and implementation','A bounded service with source boundaries.')
table([['Stage','Implemented behavior and rationale'],
 ['Plan','Gemini proposes up to three queries, five explicit content criteria and date/access filters. Users can refine all of these. Specific-paper semantic anchoring is an explicit search-goal control.'],
 ['Retrieve','Public arXiv Atom search plus OpenAlex keyword and semantic search. DOI/title deduplication retains source provenance. RRF selects up to 60 candidates plus up to 20 protected original-semantic candidates.'],
 ['Rerank and explore','Pinned GTE ModernBERT int8 ONNX runs on CPU without an inference API. Diligent mode follows references from three leading papers; recheck year, access and retraction filters.'],
 ['Assess and repair','Assess up to 15 abstracts with tri-state criteria. Normalized quotation matching rejects fabricated attribution. LangGraph permits one gap-repair round within a 12-call retrieval budget; return at most 30 papers.'],
 ['Read and audit','Select up to four arXiv papers or private uploaded PDFs. Retain page boundaries and prioritize evaluation passages. Bound each PDF to 20 MB, 60 extracted pages and 48,000 context characters. Other sources use labelled abstracts.'],
 ['Retain and export','Workspace-isolated searches, notes and PDFs persist in PostgreSQL. Connections use actual references. Export JSON, CSV, BibTeX and audit-note JSON with reviewable evidence.']],[100,383])
add('Models and execution','sub')
add('Gemini 3.6 Flash performs planning, assessment and reading, with Gemini 2.5 Flash as availability fallback; actual model identity is retained. Both conditions in the audit study used Gemini 3.6 Flash. The local model is Alibaba-NLP/gte-reranker-modernbert-base, official int8 ONNX revision f7481e6055501a30fb19d090657df9ec1f79ab2c [12]. OpenAlex manages its documented Qwen3-Embedding-0.6B semantic index [13]. All are pretrained models; no new weights were trained.')
add('Operational and privacy limits','sub')
add('Use one worker/replica: queues and rate limits are process-local. arXiv access is serialized at 3.1 seconds minimum, cached and subject to Retry-After cooldowns. Final hosted pacing defaults to 15 seconds, with caching; provider limits still apply. Uploaded PDFs require workspace authorization and remain in the account-controlled database. Analysis sends selected excerpts to the configured hosted provider. No OCR, arbitrary remote-PDF fetching, exhaustive full-paper reading or execution of document instructions is offered.','small')
page()

section('03 / Retrieval evaluation','Preserve the losses and the uncertainty.')
add('Measure canonical exact-title known-target Hit@10 and reciprocal rank, not precision or exhaustive recall. All eight official questions were run for every system, but one corpus_clean gold title is empty; exclude it uniformly, leaving seven scorable queries. Keep its outputs as a qualitative case. Underconstrained questions can admit other relevant answers; unjudged papers are never labelled irrelevant. Protocols, source hashes, sanitized title lists and scoring code are public.')
rows=[['Frozen task group','Scholar Hit / MRR','Asta Hit / MRR','PaperTrail Hit / MRR']]
for label,report in [('Familiar targets (n=6)',diagnostic),('Official extension (n=7)',extension)]:
    rows.append([label,*[f"{report['retrieval'][k]['hits']}/{report['retrieval'][k]['n']} / {report['retrieval'][k]['mrr']:.3f}" for k in keys]])
table(rows,[147,112,112,112])
story.extend([Image(str(WORK/'retrieval-comparison.png'),width=483,height=145.5),Spacer(1,7)])
add('Figure 2. First-run ordering, before the experimental replay. Different live indexes, small diagnostic samples; not an official LitSearch leaderboard. Bootstrap intervals and per-query results are retained in metrics.json.','small')
add('A useful idea that did not generalize','sub')
add('Every familiar target was in PaperTrail candidate pools. Original semantic retrieval placed five first and AlphaFold second; later ranking sometimes harmed identity. A wording-based semantic-anchor policy was frozen before inspecting extension outputs. A replay on the same retained pools raises familiar MRR from 0.625 to 0.917 but lowers extension MRR from 0.393 to 0.321. Automatic switching was rejected; anchoring remains an explicit user choice. Replay changes ordering of retained 30-paper pools, not retrieval or assessment, and is not a fresh end-to-end trial.')
new_runs=[load(p) for p in (EVAL/'papertrail').glob('*.json')]+[load(p) for p in (EVAL/'extension/papertrail').glob('*.json')]
warned=sum(bool(r['result'].get('warnings')) for r in new_runs);times=[r['elapsed_seconds'] for r in new_runs]
add(f'All {len(new_runs)} PaperTrail searches completed retrieval; {warned} preserved hosted-assessment warnings and some uncertain criteria. Median client wall time: {statistics.median(times):.1f}s (range {min(times):.1f}-{max(times):.1f}s). Audit and search shared provider quota during part of collection; final pacing was increased after these failures. Asta internal research timers and Scholar server timings are not comparable client latencies. No speed or cost win is asserted.','small')
page()

section('04 / Innovation and controlled test','Test what extra reading actually buys.')
add('Need: a relevant-looking paper may fail a hard inclusion rule, while an abstract omits crucial experimental details. The audit retains each criterion and its earlier state, reads selected pages, and shows support, counter-evidence or uncertainty. A paper meets criteria only when every check is supported. Search records remain unchanged. Gap buttons prepare a new question rather than silently relaxing requirements.')
add('Controlled design','sub')
add('Before inference, the study froze 20 checks on LoRA, DPO, RAG and Attention Is All You Need [14-17], with page anchors and text hashes: 12 supported, four contradicted and four unanswerable. The coding agent authored labels from source inspection; they are constructed labels, not independent human gold. Both conditions used the same model, prompt, criteria and quotation validator with abstract-only versus bounded PDF context. Labels never enter the model payload. First outputs were retained without post-result prompt tuning.')
table([['Outcome on 20 checks','Abstract','PDF'],
 ['Agrees with constructed source label',f"{audit['abstract']['correct']}/20",f"{audit['pdf']['correct']}/20"],
 ['Supported/contradicted checks resolved',str(audit['abstract']['confident_checks']),str(audit['pdf']['confident_checks'])],
 ['Wrong confident decisions',str(audit['abstract']['confident_errors']),str(audit['pdf']['confident_errors'])],
 ['Correct abstentions on four energy checks',str(audit['abstract']['correct_abstentions']),str(audit['pdf']['correct_abstentions'])]],[295,94,94])
add('Observed gain: ten additional resolved checks, or 50 percentage points in label agreement. A paired bootstrap resampling the four paper clusters gives a descriptive 95% interval of +30 to +70 points. Four hand-selected clusters cannot establish generalization. The test deliberately includes details absent from abstracts, which favors full-text reading; it does not estimate ordinary-query accuracy.')
add('Concrete source checks','sub')
add('LoRA reports GLUE evaluation on PDF page 5. RAG names Natural Questions and TriviaQA and describes BART fine-tuning on page 4. Transformer training details on page 7 establish Adam settings and 4,000 warmup steps. The deployed upload demo independently shows dataset support, generator counter-evidence and an uncertain energy check. Page references are PDF indices, not necessarily printed pagination.')
add('Limits of the claim','sub')
add('Quotation matching checks attribution, not logical entailment. No independent assessor study, measured human time saving, population-level accuracy or controlled superiority over Asta analysis is established. The contribution is a working, exportable eligibility workflow with a reproducible small context ablation, building on scientific claim verification and cited generation.','small')
page()

section('05 / Delivery and accountability','Make the submission reviewable.')
add('<b>Live:</b> https://papertrail-production-da48fd85.up.railway.app<br/><b>Code:</b> https://github.com/CosmicAlpaca/papertrail-research-agent<br/><b>Primary files:</b> D:/PaperTrail<br/><b>Control:</b> separate application and PostgreSQL services in Hai Nguyen\'s Railway account.')
table([['Brief criterion','Evidence and scope'],
 ['C1.1-C1.3','Two frozen comparisons, visible-interface observations, expert Scholar baseline, Asta source/production distinction, negative results and missing-gold handling. Small and CS-heavy; no blind pooled relevance study.'],
 ['C1.4','Primary literature and current Asta sources connect to design choices on page 2; distinguish adoption from originality.'],
 ['C2.1-C2.2','Bounded LangGraph workflow, scholarly APIs, genuine CPU reranker, hosted planning/reading, private PDFs, cited audits, saved research, themes and exports. Public code and run instructions.'],
 ['C2.3','13 scorable target queries in two strata plus two constrained cases. Preserve first-run failures, paired intervals and a rejected ranking replay. No official fixed-corpus score or overall win.'],
 ['C3.1-C3.3','Retained abstract-to-PDF eligibility diff with explicit uncertainty, implemented and tested in the UI and a frozen 20-check paired study. Workflow novelty relative to the observed Find Papers flow, not worldwide priority.'],
 ['Deliverables','Six main pages plus references, public code and ZIP, five-minute silent feature tour and separate timestamped speaking script.']],[105,378])
add('Verification and reproduction','sub')
add('22 automated tests cover source boundaries, fabricated/cross-paper quotes, page recovery, provider cooldown/cache, reranking cache, metadata filters, workspace isolation, upload/download, invalid PDFs and explicit search goals. The frontend builds. Browser checks cover real uploads, saved PDF questions, audits, uncertainty, exports and responsive themes. Protected PDF links opened a blob URL at the requested page fragment; the automation URL policy blocked inspection of the viewer pixels. Endpoint authorization and PDF bytes are covered by tests. README and evaluation scripts reproduce scoring and replays; new live searches require user-owned keys and can differ as indexes and models change.')
add('How AI was used','sub')
add('Codex assisted literature inspection, implementation, browser observations, protocol drafting, source-label authoring, tests, analysis, report and video. Deterministic source checks, frozen protocols and retained failures constrained model output. Audit labels were not independently human-adjudicated. No new model training, hidden human assessment or invented success is claimed. Submission ownership and final scientific judgment remain with the user.','small')
page()

section('References','Primary sources and artifact provenance')
refs=[
 '[1] Ai2. Introducing Ai2 Paper Finder. https://allenai.org/blog/paper-finder',
 '[2] AllenAI. Frozen Paper Finder source; README blob b8c983ae8963b1132ea2b488fb5cca9d612ec198. https://github.com/allenai/asta-paper-finder',
 '[3] Ai2. Open-sourcing AstaBrief, 2 October 2026. https://allenai.org/blog/astabrief ; AstaBench: https://allenai.org/asta/bench',
 '[4] Ajith et al. LitSearch, EMNLP 2024. https://aclanthology.org/2024.emnlp-main.840/ ; https://huggingface.co/datasets/princeton-nlp/LitSearch',
 '[5] Thakur et al. BEIR (2021). https://arxiv.org/abs/2104.08663',
 '[6] Cormack, Clarke and Buettcher. Reciprocal Rank Fusion (2009). https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf',
 '[7] van de Schoot et al. An open source machine learning framework for efficient and transparent systematic reviews (2021). https://www.nature.com/articles/s42256-020-00287-7',
 '[8] Wadden et al. Fact or Fiction: Verifying Scientific Claims (2020). https://arxiv.org/abs/2004.14974',
 '[9] Wadden et al. SciFact-Open (2022). https://arxiv.org/abs/2210.13777',
 '[10] Gao et al. Enabling Large Language Models to Generate Text with Citations (2023). https://arxiv.org/abs/2305.14627',
 '[11] Asai et al. Self-RAG (2023). https://arxiv.org/abs/2310.11511',
 '[12] Alibaba-NLP. GTE ModernBERT reranker, model card and ONNX exports. https://huggingface.co/Alibaba-NLP/gte-reranker-modernbert-base',
 '[13] OpenAlex semantic search. https://help.openalex.org/api/semantic-search/ ; arXiv API policy: https://info.arxiv.org/help/api/tou.html ; Scholar help: https://scholar.google.com/intl/en/scholar/help.html',
 '[14] Hu et al. LoRA. https://arxiv.org/abs/2106.09685',
 '[15] Rafailov et al. Direct Preference Optimization. https://arxiv.org/abs/2305.18290',
 '[16] Lewis et al. Retrieval-Augmented Generation. https://arxiv.org/abs/2005.11401',
 '[17] Vaswani et al. Attention Is All You Need. https://arxiv.org/abs/1706.03762',
 '[18] LangGraph. https://docs.langchain.com/oss/python/langgraph/overview ; Gemini compatibility: https://ai.google.dev/gemini-api/docs/openai']
for ref in refs:add(escape(ref),'small')
add('Sources and live interfaces rechecked 5 December 2026. The task brief, account-bearing snapshots, uploaded PDFs, private database and credentials are excluded from the repository. Protocol hashes, metadata exclusion, sanitized outputs and uncertainty calculations are retained under evaluation/december/. The archived November pilot is not evaluation of this update.','small')

def frame(c,doc):
    w,h=doc.pagesize;c.setStrokeColor(LINE);c.line(56,40,w-56,40)
    c.setFont('Body',8);c.setFillColor(INK);c.drawString(56,27,'PAPERTRAIL / RESEARCH ENGINEERING / 5 DEC 2026');c.drawRightString(w-56,27,str(doc.page))
doc=SimpleDocTemplate(str(OUT/'PaperTrail-Research-Report.pdf'),pagesize=(595.28,841.89),rightMargin=56,leftMargin=56,topMargin=43,bottomMargin=55,title='PaperTrail: Paper Finding and Evidence Audits',author='PaperTrail')
doc.build(story,onFirstPage=frame,onLaterPages=frame)
from pypdf import PdfReader
pdf=PdfReader(OUT/'PaperTrail-Research-Report.pdf')
assert len(pdf.pages)==7,f'Expected six main pages plus references; got {len(pdf.pages)}'
assert 'Primary sources and artifact provenance' in pdf.pages[6].extract_text()
print('Built six main pages plus references:',OUT/'PaperTrail-Research-Report.pdf')
