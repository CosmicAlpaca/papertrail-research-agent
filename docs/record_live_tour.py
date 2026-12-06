"""Record a real, continuous 5-minute live browser navigation video of PaperTrail 2.0 (NOT slides).

Uses Microsoft Edge via Playwright to navigate the live deployed Railway app
(https://papertrail-production-da48fd85.up.railway.app/), with an animated pointer
cursor, click ripples, smooth scrolling, live typing, and real production data.
Outputs silent H.264 MP4 (PaperTrail-Feature-Tour.mp4) and exact chapter timestamps.
"""
import json
import os
import subprocess
import time
from pathlib import Path
import httpx
import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs'
WORK = ROOT / 'work' / 'live-tour'
WORK.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

BASE_URL = os.environ.get('PAPERTRAIL_URL', 'https://papertrail-production-da48fd85.up.railway.app').rstrip('/')

CURSOR_INIT_JS = """
(() => {
  if (document.getElementById('pt-demo-cursor')) return;
  const style = document.createElement('style');
  style.textContent = `
    #pt-demo-cursor {
      position: fixed; z-index: 999999; pointer-events: none;
      width: 20px; height: 20px; border-radius: 50%;
      background: rgba(36, 84, 237, 0.28);
      border: 2.5px solid #2454ed;
      box-shadow: 0 0 0 2px rgba(255,255,255,0.85), 0 4px 12px rgba(0,0,0,0.28);
      transform: translate(-50%, -50%);
      transition: left 0.32s cubic-bezier(.22,.61,.36,1), top 0.32s cubic-bezier(.22,.61,.36,1), transform 0.14s ease;
      left: 640px; top: 400px;
    }
    #pt-demo-cursor.clicking {
      transform: translate(-50%, -50%) scale(0.72);
      background: rgba(36, 84, 237, 0.55);
    }
    .pt-ripple {
      position: fixed; z-index: 999998; pointer-events: none;
      width: 14px; height: 14px; border-radius: 50%;
      border: 2px solid #2454ed;
      transform: translate(-50%, -50%);
      animation: ptRipple 0.55s ease-out forwards;
    }
    @keyframes ptRipple {
      0% { width: 14px; height: 14px; opacity: 0.9; }
      100% { width: 52px; height: 52px; opacity: 0; }
    }
    #pt-demo-banner {
      position: fixed; bottom: 16px; left: 50%; transform: translateX(-50%);
      z-index: 999990; pointer-events: none;
      background: rgba(8, 19, 41, 0.88); color: #edf4ff;
      border: 1px solid rgba(130, 173, 255, 0.45);
      backdrop-filter: blur(8px);
      padding: 8px 16px; border-radius: 999px;
      font: 600 13px/1.3 Inter, Arial, sans-serif;
      letter-spacing: 0.1px; box-shadow: 0 10px 30px rgba(0,0,0,0.35);
      opacity: 0; transition: opacity 0.25s ease;
      max-width: 820px; text-align: center;
    }
    #pt-demo-banner.show { opacity: 1; }
  `;
  document.head.appendChild(style);
  const cur = document.createElement('div');
  cur.id = 'pt-demo-cursor';
  document.body.appendChild(cur);
  const ban = document.createElement('div');
  ban.id = 'pt-demo-banner';
  document.body.appendChild(ban);
  window.__ptMove = (x, y) => {
    cur.style.left = x + 'px';
    cur.style.top = y + 'px';
  };
  window.__ptClick = (x, y) => {
    cur.style.left = x + 'px';
    cur.style.top = y + 'px';
    cur.classList.add('clicking');
    const r = document.createElement('div');
    r.className = 'pt-ripple';
    r.style.left = x + 'px';
    r.style.top = y + 'px';
    document.body.appendChild(r);
    setTimeout(() => cur.classList.remove('clicking'), 160);
    setTimeout(() => r.remove(), 600);
  };
  window.__ptCaption = (text) => {
    ban.textContent = text || '';
    ban.classList.toggle('show', Boolean(text));
  };
})();
"""


def wait_poll(client, headers, path, timeout=240):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        r = client.get(f'{BASE_URL}{path}', headers=headers, timeout=30)
        r.raise_for_status()
        data = r.json()
        if data.get('status') in {'complete', 'failed'}:
            return data
        time.sleep(3)
    raise TimeoutError(f'Timed out waiting for {path}')


def seed_live_demo_workspace():
    """Create a fresh demo workspace on live Railway and pre-populate real runs + audit + graph + PDF."""
    cache_file = WORK / 'demo-workspace.json'
    with httpx.Client(timeout=45) as client:
        if cache_file.exists():
            saved = json.loads(cache_file.read_text(encoding='utf8'))
            headers = {'Authorization': 'Bearer ' + saved['token']}
            chk = client.get(f'{BASE_URL}/api/runs', headers=headers)
            if chk.status_code == 200 and len(chk.json()) >= 2:
                print('Reusing seeded live demo workspace:', saved['search_run_id'], saved['doc_run_id'])
                return saved

        w = client.post(f'{BASE_URL}/api/workspaces', json={})
        w.raise_for_status()
        token = w.json()['token']
        headers = {'Authorization': 'Bearer ' + token}
        print('Created live demo workspace on Railway.')

        # 1) Upload 3 real arXiv PDFs (LoRA, RAG, DPO) from local/arXiv so PDF Reading Room + Audit + Evidence Graph work on full PDFs!
        from server import arxiv as srv_arxiv
        doc_ids = []
        for aid, fname in [
            ('2106.09685', 'LoRA_Low_Rank_Adaptation.pdf'),
            ('2005.11401', 'RAG_Knowledge_Intensive_NLP.pdf'),
            ('2305.18290', 'DPO_Direct_Preference_Optimization.pdf'),
        ]:
            pdf_cache = WORK / fname
            if not pdf_cache.exists():
                pdf_cache.write_bytes(srv_arxiv.download_pdf(aid))
            up = client.post(
                f'{BASE_URL}/api/documents',
                headers=headers,
                files={'file': (fname, pdf_cache.read_bytes(), 'application/pdf')},
                timeout=60,
            )
            up.raise_for_status()
            doc_ids.append(up.json()['id'])
            print('Uploaded to live Railway:', fname)

        # Create a 3-paper collection for Deep Audit + Evidence Graph
        col = client.post(
            f'{BASE_URL}/api/document-collections',
            headers=headers,
            json={'document_ids': doc_ids, 'question': 'Compare LoRA, RAG, and DPO: adaptation, retrieval, and alignment'},
        )
        col.raise_for_status()
        doc_run_id = col.json()['id']
        doc_run = client.get(f'{BASE_URL}/api/runs/{doc_run_id}', headers=headers).json()
        doc_paper_ids = [p['id'] for p in doc_run['result']['papers']]

        # Run Two-Stage Verified Audit on the 3 PDFs
        audit_criteria = [
            {'id': 'c1', 'text': 'Freezes the pretrained model weights or generator during fine-tuning'},
            {'id': 'c2', 'text': 'Evaluates on Natural Questions or TriviaQA benchmarks'},
            {'id': 'c3', 'text': 'Evaluates on the GLUE benchmark or IMDb sentiment generation'},
            {'id': 'c4', 'text': 'Reports training energy consumption in kilowatt-hours'},
        ]
        a_job = client.post(
            f'{BASE_URL}/api/runs/{doc_run_id}/analysis',
            headers=headers,
            json={'paper_ids': doc_paper_ids, 'mode': 'audit', 'criteria': audit_criteria},
        )
        a_job.raise_for_status()
        audit_note = wait_poll(client, headers, f'/api/runs/{doc_run_id}/analysis/{a_job.json()["id"]}', timeout=240)
        print('Live Verified Audit status:', audit_note['status'])

        # Run Provenance-Backed Research Evidence Graph on the 3 PDFs
        g_job = client.post(
            f'{BASE_URL}/api/runs/{doc_run_id}/analysis',
            headers=headers,
            json={'paper_ids': doc_paper_ids, 'mode': 'graph'},
        )
        g_job.raise_for_status()
        graph_note = wait_poll(client, headers, f'/api/runs/{doc_run_id}/analysis/{g_job.json()["id"]}', timeout=240)
        print('Live Evidence Graph status:', graph_note['status'])

        # 2) Run a real live literature search (bidirectional citation snowballing + criteria)
        search_q = 'Find graph neural network explanation methods evaluated on real-world graphs, published between 2018 and 2024.'
        plan_resp = client.post(f'{BASE_URL}/api/plan', headers=headers, json={'question': search_q}, timeout=60)
        plan_resp.raise_for_status()
        plan = plan_resp.json()
        plan['mode'] = 'diligent'
        plan['intent'] = 'discovery'
        s_job = client.post(f'{BASE_URL}/api/runs', headers=headers, json={'plan': plan, 'rerank': True, 'repair': True})
        s_job.raise_for_status()
        search_run = wait_poll(client, headers, f'/api/runs/{s_job.json()["id"]}', timeout=240)
        print('Live Search status:', search_run['status'], 'papers:', len(search_run.get('result', {}).get('papers', [])))

        saved = {
            'token': token,
            'doc_run_id': doc_run_id,
            'audit_note_id': audit_note['id'],
            'graph_note_id': graph_note['id'],
            'search_run_id': search_run['id'],
        }
        cache_file.write_text(json.dumps(saved, indent=2), encoding='utf8')
        return saved


def record_navigation(demo):
    raw_dir = WORK / 'raw-video'
    raw_dir.mkdir(exist_ok=True)
    for f in raw_dir.glob('*'):
        f.unlink()

    chapters = []
    t_start = None

    def mark(title, vi_cue):
        nonlocal t_start
        now = time.monotonic()
        if t_start is None:
            t_start = now
        if chapters:
            chapters[-1]['end_seconds'] = round(now - t_start, 2)
        chapters.append({'scene': len(chapters) + 1, 'title': title, 'start_seconds': round(now - t_start, 2), 'end_seconds': 0.0, 'cue': vi_cue})
        print(f'[{now - t_start:6.1f}s] Chapter {len(chapters)}: {title}', flush=True)

    def ensure_cursor(page):
        page.evaluate(CURSOR_INIT_JS)

    def caption(page, text):
        ensure_cursor(page)
        page.evaluate('(t) => window.__ptCaption && window.__ptCaption(t)', text)

    def move_and_click(page, locator, pause_before=0.55, pause_after=0.9):
        ensure_cursor(page)
        locator.scroll_into_view_if_needed()
        box = locator.bounding_box()
        if box:
            cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            page.evaluate('([x,y]) => window.__ptMove && window.__ptMove(x,y)', [cx, cy])
            time.sleep(pause_before)
            page.evaluate('([x,y]) => window.__ptClick && window.__ptClick(x,y)', [cx, cy])
            time.sleep(0.12)
        locator.click()
        time.sleep(pause_after)

    def hover_el(page, locator, dwell=1.1):
        ensure_cursor(page)
        locator.scroll_into_view_if_needed()
        box = locator.bounding_box()
        if box:
            cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            page.evaluate('([x,y]) => window.__ptMove && window.__ptMove(x,y)', [cx, cy])
            page.mouse.move(cx, cy)
        time.sleep(dwell)

    def smooth_scroll(page, delta_y, steps=10, step_delay=0.09):
        for _ in range(steps):
            page.mouse.wheel(0, delta_y / steps)
            time.sleep(step_delay)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True, args=['--disable-gpu-sandbox'])
        context = browser.new_context(
            viewport={'width': 1280, 'height': 800},
            record_video_dir=str(raw_dir),
            record_video_size={'width': 1280, 'height': 800},
            color_scheme='dark',
        )
        page = context.new_page()
        page.goto(BASE_URL, wait_until='networkidle', timeout=60000)
        # Inject demo workspace token + dark theme before starting tour
        page.evaluate(f"localStorage.setItem('papertrail.workspace', {json.dumps(demo['token'])}); localStorage.setItem('papertrail.theme', 'dark');")
        page.reload(wait_until='networkidle', timeout=60000)
        time.sleep(1.5)
        ensure_cursor(page)

        # === CHAPTER 1: 00:00 - 00:36 Home, Positioning, Day/Night & Search Controls ===
        mark('Discover & Search Goal Controls', 'Gioi thieu PaperTrail 2.0, Day/Night, Search Goal & Depth')
        caption(page, 'PaperTrail 2.0 — Live on Railway · Beyond Links & Abstracts')
        time.sleep(3.5)

        # Toggle Day mode then back to Night mode smoothly
        move_and_click(page, page.locator('.theme-toggle'), pause_before=0.7, pause_after=3.0)
        caption(page, 'Accessible Day & Night Themes · Explicit Search Depth & Search Goal')
        time.sleep(2.0)
        move_and_click(page, page.locator('.theme-toggle'), pause_before=0.7, pause_after=2.0)

        # Hover the 3 innovation pillars
        for idx in range(3):
            hover_el(page, page.locator('.principles > div').nth(idx), dwell=2.0)

        # Click an example card and show typing + controls
        move_and_click(page, page.locator('.examples-grid > button').nth(0), pause_before=0.7, pause_after=2.0)
        hover_el(page, page.locator('select[aria-label="Search depth"]'), dwell=1.8)
        hover_el(page, page.locator('select[aria-label="Search goal"]'), dwell=1.8)
        smooth_scroll(page, 240, steps=8)
        time.sleep(1.5)
        smooth_scroll(page, -240, steps=8)
        time.sleep(1.0)

        # === CHAPTER 2: 00:36 - 01:30 Bidirectional Discovery, Compare Table & Evidence Inspector ===
        mark('Bidirectional Discovery & Compare Table', 'Tim kiem da kenh, Backward/Forward Snowballing, Compare Table & Evidence Inspector')
        caption(page, 'Live Search Results · Bidirectional Citation Snowballing + GTE-ModernBERT Reranker')
        # Click the saved GNN search in the sidebar
        gnn_btn = page.locator('.history button', has_text='graph neural network').first
        move_and_click(page, gnn_btn, pause_before=0.7, pause_after=3.0)

        # Hover over first paper card provenance badges + criterion chips
        first_paper = page.locator('.paper').first
        hover_el(page, first_paper.locator('.paper-meta'), dwell=2.5)
        hover_el(page, first_paper.locator('.criterion-chips'), dwell=2.2)

        # Click first paper to open Paper Evidence Inspector on right
        caption(page, 'Click any paper for verbatim source quotes & why-ranked provenance')
        move_and_click(page, first_paper.locator('.paper-title'), pause_before=0.6, pause_after=3.5)
        # Scroll inspector slightly
        smooth_scroll(page, 320, steps=10)
        time.sleep(2.5)
        smooth_scroll(page, -320, steps=10)
        time.sleep(1.5)

        # Close inspector & switch to Compare Table view!
        move_and_click(page, page.locator('button[aria-label="Close evidence"]'), pause_before=0.5, pause_after=1.2)
        caption(page, 'Structured Side-by-Side Comparison Table — Beyond Flat Google Scholar Links')
        move_and_click(page, page.locator('button[aria-label="Comparison table view"]'), pause_before=0.6, pause_after=3.5)
        smooth_scroll(page, 420, steps=14)
        time.sleep(3.0)
        smooth_scroll(page, 420, steps=14)
        time.sleep(2.5)

        # Expand Search trace & pipeline steps at bottom
        trace = page.locator('.search-details summary')
        move_and_click(page, trace, pause_before=0.7, pause_after=2.5)
        caption(page, 'Observable LangGraph Pipeline: arXiv + OpenAlex + Backward/Forward Snowballing')
        smooth_scroll(page, 360, steps=12)
        time.sleep(4.0)
        smooth_scroll(page, -1400, steps=16)
        time.sleep(1.5)

        # Also capture a clean screenshot of the upgraded Papers / Compare view for report!
        page.screenshot(path=str(OUT / 'PaperTrail-V2-Compare-Table.jpg'), type='jpeg', quality=92)

        # === CHAPTER 3: 01:30 - 02:40 Two-Stage Entailment Verification & Counter-Evidence Audit ===
        mark('Two-Stage Entailment Audit', 'Kiem dinh hai giai doan: Full-text PDF + Entailment Critic + Adversarial Counter-Evidence')
        caption(page, 'Two-Stage Verified Eligibility Audit · Abstract vs PDF + Adversarial Entailment Critic')
        # Open the 3-paper LoRA/RAG/DPO collection from sidebar
        col_btn = page.locator('.history button', has_text='Compare LoRA').first
        move_and_click(page, col_btn, pause_before=0.7, pause_after=2.5)

        # Switch to Audit & Analysis tab
        move_and_click(page, page.locator('.tabs button', has_text='Audit & Analysis'), pause_before=0.6, pause_after=2.5)

        # Select the saved Audit from Saved analyses dropdown if not already shown
        saved_sel = page.locator('.saved-notes select')
        if saved_sel.count():
            audit_val = page.evaluate("""() => {
              const sel = document.querySelector('.saved-notes select');
              const opt = [...sel.options].find(o => o.textContent.startsWith('Audit'));
              return opt ? opt.value : '';
            }""")
            if audit_val:
                hover_el(page, saved_sel, dwell=0.8)
                saved_sel.select_option(audit_val)
                time.sleep(2.5)

        # Show 4-metric KPI strip & Coverage Matrix
        hover_el(page, page.locator('.audit-summary'), dwell=3.0)
        caption(page, 'Interactive Coverage Matrix — Click any cell to inspect page quotes & entailment')
        page.screenshot(path=str(OUT / 'PaperTrail-V2-Verified-Audit.jpg'), type='jpeg', quality=92)
        time.sleep(2.0)

        # Click a matrix cell to scroll smoothly to that criterion!
        matrix_btn = page.locator('.audit-matrix tbody button.criterion-chip').first
        if matrix_btn.count():
            move_and_click(page, matrix_btn, pause_before=0.7, pause_after=2.5)

        # Open a quote disclosure to reveal highlighted verbatim context & section role badge!
        caption(page, 'Section Role Tags (Experiments / Method) + Highlighted Context + PDF Page Links')
        quotes = page.locator('.audit-cell .claim-sources details summary')
        for qi in range(min(3, quotes.count())):
            move_and_click(page, quotes.nth(qi), pause_before=0.7, pause_after=3.5)
            smooth_scroll(page, 260, steps=10)
            time.sleep(2.5)

        smooth_scroll(page, 500, steps=14)
        time.sleep(3.5)
        smooth_scroll(page, 450, steps=14)
        time.sleep(3.0)
        smooth_scroll(page, -1800, steps=16)
        time.sleep(1.5)

        # === CHAPTER 4: 02:40 - 03:50 Provenance-Backed Research Evidence Graph, Conflict Radar & Gap Matrix ===
        mark('Provenance-Backed Evidence Graph', 'Do thi tri thuc khoa hoc: Methods, Datasets, Claims, Conflict Radar & Gap Matrix')
        caption(page, 'Innovation #2: Provenance-Backed Research Evidence Graph (Methods · Datasets · Claims · Conflicts)')
        move_and_click(page, page.locator('.tabs button', has_text='Evidence Graph'), pause_before=0.7, pause_after=3.0)

        # Make sure Evidence Graph toggle is active
        ev_toggle = page.locator('.connections .view-toggle button', has_text='Evidence Graph')
        if ev_toggle.count():
            move_and_click(page, ev_toggle, pause_before=0.5, pause_after=2.5)

        page.screenshot(path=str(OUT / 'PaperTrail-V2-Evidence-Graph.jpg'), type='jpeg', quality=92)
        time.sleep(2.5)

        # Interact with graph nodes to live-update the Provenance Inspector!
        caption(page, 'Click any graph node to inspect verified source quotes & cross-paper relations')
        kg_nodes = page.locator('.kg-node')
        for ni in [1, 2, 3, 4]:
            if ni < kg_nodes.count():
                move_and_click(page, kg_nodes.nth(ni), pause_before=0.6, pause_after=2.8)
                insp_sum = page.locator('.kg-inspector .claim-sources details summary').first
                if insp_sum.count():
                    move_and_click(page, insp_sum, pause_before=0.5, pause_after=2.4)

        # Test filter pills on the Evidence Graph!
        caption(page, 'Filter graph by Methods, Datasets, Claims, Limitations, or Conflicts')
        for flt in ['Methods', 'Datasets', 'All nodes']:
            fbtn = page.locator('.kg-filters button', has_text=flt)
            if fbtn.count():
                move_and_click(page, fbtn, pause_before=0.5, pause_after=2.2)

        # Click Copy Mermaid
        mermaid_btn = page.locator('.kg-exports button', has_text='Mermaid')
        if mermaid_btn.count():
            move_and_click(page, mermaid_btn, pause_before=0.6, pause_after=1.8)

        # Scroll down to Conflict Radar & Method x Dataset Gap Matrix!
        caption(page, 'Conflict Radar & Method × Dataset Research Gap Matrix with One-Click Search')
        smooth_scroll(page, 520, steps=16)
        time.sleep(4.5)
        # Open a conflict quote if present
        conf_sum = page.locator('.conflict-card details summary').first
        if conf_sum.count():
            move_and_click(page, conf_sum, pause_before=0.6, pause_after=3.2)
        smooth_scroll(page, 520, steps=16)
        time.sleep(4.5)

        # Scroll back up and switch briefly to Citation Network on the GNN run!
        smooth_scroll(page, -1100, steps=14)
        time.sleep(1.5)
        cit_btn = page.locator('.connections .view-toggle button', has_text='Citation Network')
        if cit_btn.count():
            move_and_click(page, cit_btn, pause_before=0.6, pause_after=2.5)
        move_and_click(page, ev_toggle, pause_before=0.5, pause_after=1.5)

        # === CHAPTER 5: 03:50 - 04:30 Live Grounded Q&A (Ask Papers) ===
        mark('Live Grounded Q&A Over Full PDFs', 'Hoi dap truc tiep tren full PDF co trich dan trang va ngu canh')
        caption(page, 'Ask Papers: Live Full-PDF Grounded Q&A with Verified Page Citations')
        move_and_click(page, page.locator('.tabs button', has_text='Ask Papers'), pause_before=0.6, pause_after=2.0)

        # Click the first preset question so viewers watch real live Q&A happen!
        preset_btn = page.locator('.chat-presets button').first
        move_and_click(page, preset_btn, pause_before=0.7, pause_after=1.0)
        # Wait up to 35s for real live grounded answer to appear
        t_wait = time.monotonic()
        while time.monotonic() - t_wait < 35:
            if page.locator('.chat-turn').count() > 0:
                break
            time.sleep(0.5)
        time.sleep(3.5)
        smooth_scroll(page, 340, steps=12)
        chat_sum = page.locator('.chat-a details summary').first
        if chat_sum.count():
            move_and_click(page, chat_sum, pause_before=0.6, pause_after=4.0)
        smooth_scroll(page, -340, steps=10)
        time.sleep(2.0)

        # === CHAPTER 6: 04:30 - 05:00 Document Lifecycle, Exports, Saved Library & Closing ===
        mark('PDF Lifecycle, Exports & Workspace Control', 'Quan ly PDF rieng (quota, xoa file), Export BibTeX/CSV/JSON & Thu vien da luu')
        caption(page, 'Complete Document Lifecycle: Quota Meter, Table Counts & Workspace-Scoped Delete')
        move_and_click(page, page.locator('aside.sidebar button', has_text='My PDFs'), pause_before=0.6, pause_after=3.5)
        hover_el(page, page.locator('.quota-bar'), dwell=2.0)
        hover_el(page, page.locator('.doc-row').first, dwell=2.5)
        move_and_click(page, page.locator('button[aria-label="Close PDFs"]'), pause_before=0.5, pause_after=1.5)

        # Export menu
        caption(page, 'Export Reviewable Evidence: BibTeX, CSV, JSON, Audit Notes & Mermaid Graphs')
        exp_btn = page.locator('.export-menu summary')
        if exp_btn.count():
            move_and_click(page, exp_btn, pause_before=0.6, pause_after=2.5)
            move_and_click(page, exp_btn, pause_before=0.4, pause_after=1.0)

        # Saved searches library
        move_and_click(page, page.locator('aside.sidebar button', has_text='Saved searches'), pause_before=0.6, pause_after=3.0)
        # Settings modal
        move_and_click(page, page.locator('aside.sidebar button', has_text='Settings'), pause_before=0.6, pause_after=2.5)
        move_and_click(page, page.locator('.transfer summary'), pause_before=0.5, pause_after=2.2)
        move_and_click(page, page.locator('button[aria-label="Close settings"]'), pause_before=0.5, pause_after=1.5)

        # Return to Discover home & Day/Night showcase finale
        move_and_click(page, page.locator('aside.sidebar button.brand'), pause_before=0.6, pause_after=2.0)
        caption(page, 'PaperTrail 2.0 — From Papers to Verified Scientific Evidence')
        # Pad gently if under 290s so total hits ~295-305s cleanly
        elapsed = time.monotonic() - t_start
        if elapsed < 292:
            # Revisit Evidence Graph briefly for a polished closing visual!
            move_and_click(page, page.locator('.history button', has_text='Compare LoRA').first, pause_before=0.6, pause_after=2.0)
            move_and_click(page, page.locator('.tabs button', has_text='Evidence Graph'), pause_before=0.6, pause_after=2.0)
            rem = max(3.0, 296.0 - (time.monotonic() - t_start))
            time.sleep(min(rem, 12.0))
            if time.monotonic() - t_start < 294:
                move_and_click(page, page.locator('.theme-toggle'), pause_before=0.6, pause_after=3.0)
                move_and_click(page, page.locator('.theme-toggle'), pause_before=0.6, pause_after=max(2.0, 298.0 - (time.monotonic() - t_start)))

        chapters[-1]['end_seconds'] = round(time.monotonic() - t_start, 2)
        video_path = Path(page.video.path())
        context.close()
        browser.close()

    # Transcode WebM -> crisp 30fps H.264 MP4 (silent, faststart, <=300s)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    out_mp4 = OUT / 'PaperTrail-Feature-Tour.mp4'
    docs_mp4 = ROOT / 'docs' / 'PaperTrail-Feature-Tour.mp4'
    # Probe duration and gently time-stretch only if >300s so it's strictly <=5:00
    dur = chapters[-1]['end_seconds']
    vf = 'fps=30,scale=1280:800:flags=lanczos'
    if dur > 300.0:
        factor = 298.0 / dur
        vf = f'setpts={factor:.6f}*PTS,' + vf
        for ch in chapters:
            ch['start_seconds'] = round(ch['start_seconds'] * factor, 2)
            ch['end_seconds'] = round(ch['end_seconds'] * factor, 2)
    subprocess.run([
        ffmpeg, '-hide_banner', '-loglevel', 'error', '-y',
        '-i', str(video_path),
        '-vf', vf, '-an', '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
        '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out_mp4),
    ], check=True)
    import shutil
    shutil.copy2(out_mp4, docs_mp4)
    (OUT / 'PaperTrail-Video-Timestamps.json').write_text(json.dumps(chapters, indent=2, ensure_ascii=False), encoding='utf8')
    (ROOT / 'docs' / 'PaperTrail-Video-Timestamps.json').write_text(json.dumps(chapters, indent=2, ensure_ascii=False), encoding='utf8')
    print(f'Saved LIVE navigation MP4: {out_mp4} ({round(out_mp4.stat().st_size / 1e6, 2)} MB, {chapters[-1]["end_seconds"]}s)')


if __name__ == '__main__':
    demo = seed_live_demo_workspace()
    record_navigation(demo)
