import React,{useState,useEffect,useRef} from 'react';
import {createRoot} from 'react-dom/client';
import {Search,Plus,ArrowRight,ArrowUpRight,Layers3,BookOpen,Network,Settings2,Sun,Moon,Check,X,ChevronDown,ChevronRight,LoaderCircle,Download,Upload,SlidersHorizontal,MessageSquare,FileText,Sparkles,History,AlertCircle,ShieldCheck,ShieldAlert,AlertTriangle,Trash2,Table2,LayoutList,GitFork,Send,Compass} from 'lucide-react';
import './style.css';

let token=localStorage.getItem('papertrail.workspace')||'';
async function api(path,options={}){
  const response=await fetch('/api'+path,{...options,headers:{...(options.body instanceof FormData?{}:{'Content-Type':'application/json'}),...(token?{Authorization:'Bearer '+token}:{}),...options.headers}});
  if(!response.ok){let data;try{data=await response.json()}catch{}const e=new Error(typeof data?.detail==='string'?data.detail:'Please try again.');e.status=response.status;throw e;}
  return response.json();
}
function download(name,value,type='application/json'){
  const url=URL.createObjectURL(value instanceof Blob?value:new Blob([typeof value==='string'?value:JSON.stringify(value,null,2)],{type}));
  const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),500);
}
const date=x=>new Date(x).toLocaleDateString(undefined,{month:'short',day:'numeric'});
const formatBytes=b=>b>=1048576?(b/1048576).toFixed(1)+' MB':Math.max(1,Math.round((b||0)/1024))+' KB';
const examples=[
  ['Graph learning','Find graph neural network explanation methods evaluated on real-world graphs, published between 2018 and 2024.'],
  ['Language models','Find continuous prompt tuning methods that keep language model weights frozen.'],
  ['Research datasets','Find English datasets of unscripted two-speaker dialogue with speaker emotion annotations.'],
];
const prompts=[
  ['Compare methods','Compare the selected papers: how do their methods work, what evaluation evidence supports them, and what are their limitations?'],
  ['Explain simply','Explain the selected papers in plain English. What problem does each address, how does it work, and when would I use it?'],
  ['Check the evidence','What datasets, baselines, metrics and limitations do the selected papers actually report? Distinguish results from assumptions.'],
];
const chatPresets=[
  'Which datasets and benchmarks are evaluated across these papers?',
  'What methodological assumptions conflict across these papers?',
  'What limitations or failure modes do the authors explicitly report?',
];
const statusLabel={supported:'Matches',uncertain:'Needs checking',contradicted:'Conflicts'};
const verifyBadgeMap={
  entailed:{label:'Verified · Entailed',cls:'v-entailed',icon:ShieldCheck},
  qualified:{label:'Qualified caveat',cls:'v-qualified',icon:AlertTriangle},
  refuted_by_verifier:{label:'Refuted · Counter-evidence',cls:'v-refuted',icon:ShieldAlert},
  downgraded_insufficient:{label:'Downgraded · Not entailed',cls:'v-downgraded',icon:AlertTriangle},
  attributed_only:{label:'Quote attributed',cls:'v-attr',icon:FileText},
  abstained:{label:'Abstained',cls:'v-abstain',icon:AlertCircle},
};
const StatusIcon=({status})=>status==='supported'?<Check size={13}/>:status==='contradicted'?<X size={13}/>:<span className="question-mark">?</span>;

async function openSource(event,url){
  if(!url?.startsWith('/api/documents/'))return;
  event.preventDefault();
  const view=window.open('about:blank','_blank');
  try{
    const [path,page]=url.split('#');
    const response=await fetch(path,{headers:{Authorization:'Bearer '+token}});
    if(!response.ok)throw Error();
    const content=await response.blob();const blob=URL.createObjectURL(content);
    if(view)view.location.href=blob+(page?'#'+page:'');
    else download('paper.pdf',content,'application/pdf');
    setTimeout(()=>URL.revokeObjectURL(blob),60000);
  }catch{if(view){view.document.body.textContent='This PDF could not be opened. Return to PaperTrail and try again.';}}
}

function Evidence({items}){
  if(!items?.length)return null;
  return <div className="claim-sources">{items.map((e,i)=><details key={i}><summary><FileText size={13}/><span>{e.title}</span>{e.section_label&&<em className="section-tag">{e.section_label}</em>}{e.page&&<b>p. {e.page}</b>}{e.related_work_warning&&<em className="rw-tag">Prior work?</em>}<ChevronDown size={13}/></summary><blockquote>{e.context_before||e.context_after?<>{e.context_before}<mark>{e.quote}</mark>{e.context_after}</>:e.quote}</blockquote><a href={e.url} onClick={event=>openSource(event,e.url)} target="_blank" rel="noreferrer">Open source{e.page?` · page ${e.page}`:''}<ArrowUpRight size={13}/></a></details>)}</div>;
}

function AuditBoard({result,onSearch}){
  const r=result;
  const v=r.verification||{};
  return <div className="audit-board">
    <div className="audit-summary audit-summary-4">
      <div><b>{r.resolved_cells}</b><span>checks resolved from PDF</span></div>
      <div><b>{v.entailed||0}</b><span>entailment-verified</span></div>
      <div><b>{(v.downgraded||0)+(v.refuted||0)+(v.qualified||0)}</b><span>verifier flags &amp; caveats</span></div>
      <div><b>{r.decisions.filter(d=>d.decision==='include').length}</b><span>papers match all criteria</span></div>
    </div>
    <p className="small">Two-stage audit: compares abstract checks against PDF pages, then runs an independent adversarial entailment and counter-evidence check.</p>
    <div className="audit-matrix">
      <table>
        <caption>Evidence coverage · select a check to inspect entailment &amp; page quotes</caption>
        <thead><tr><th scope="col">Paper</th>{r.criteria.map((c,i)=><th scope="col" key={c.id} title={c.text}>C{i+1}</th>)}<th scope="col">Decision</th></tr></thead>
        <tbody>{r.decisions.map(d=><tr key={d.paper_id}><th scope="row">{d.title}</th>{r.criteria.map(c=>{const cell=r.rows.find(x=>x.paper_id===d.paper_id&&x.criterion_id===c.id);return <td key={c.id}><button className={'criterion-chip '+cell.status} aria-label={`Inspect ${c.text} in ${d.title}: ${statusLabel[cell.status]}`} onClick={()=>document.getElementById(`audit-${d.paper_id}-${c.id}`)?.scrollIntoView({behavior:'smooth',block:'center'})}><StatusIcon status={cell.status}/>{cell.verification_status==='entailed'&&<ShieldCheck size={11}/>}</button></td>})}<td><span className={'decision '+d.decision}>{d.decision==='include'?'Include':d.decision==='exclude'?'Exclude':'Review'}</span></td></tr>)}</tbody>
      </table>
      <div className="matrix-legend"><span><Check size={12}/>Matches</span><span><ShieldCheck size={12}/>Entailed</span><span><X size={12}/>Counter-evidence</span><span>? Needs review</span></div>
    </div>
    {r.decisions.map(d=><section className="audit-paper" key={d.paper_id}>
      <div className="section-title"><h3>{d.title}</h3><span className={'decision '+d.decision}>{d.decision==='include'?'Meets criteria':d.decision==='exclude'?'Has counter-evidence':'Needs review'}</span></div>
      {r.rows.filter(c=>c.paper_id===d.paper_id).map(c=>{
        const vb=verifyBadgeMap[c.verification_status||'attributed_only']||verifyBadgeMap.attributed_only;
        const VIcon=vb.icon;
        return <article className="audit-cell" id={`audit-${d.paper_id}-${c.criterion_id}`} key={c.criterion_id}>
          <div className="audit-cell-head"><h4>{c.criterion}</h4><span className={'verify-badge '+vb.cls}><VIcon size={12}/>{vb.label}</span></div>
          <div className="audit-transition"><span>{c.before_assessed?`Abstract: ${statusLabel[c.before]}`:'Not assessed before reading'}</span><ArrowRight size={14}/><span className={'criterion-chip '+c.status}><StatusIcon status={c.status}/>{statusLabel[c.status]}</span>{c.section_warning&&<span className="rw-tag">Related-work citation cue</span>}</div>
          <p>{c.reason}</p>
          {c.verification_reason&&<p className="verifier-note"><ShieldCheck size={13}/><span><b>Entailment critic:</b> {c.verification_reason}</span></p>}
          <Evidence items={c.evidence}/>
          {!!c.counter_evidence?.length&&<div className="counter-box"><b><ShieldAlert size={14}/>Adversarial counter-evidence / caveat found elsewhere in paper</b><Evidence items={c.counter_evidence}/></div>}
        </article>;
      })}
    </section>)}
    {!!r.unresolved_criteria.length&&<section className="open-questions"><h3>Close the remaining evidence gaps</h3>{r.unresolved_criteria.map(c=><button className="secondary" key={c.id} onClick={()=>onSearch('Find papers that '+c.text)}><Search size={14}/>{c.text}<ArrowUpRight size={14}/></button>)}</section>}
  </div>;
}

function EvidenceGraphView({result,onSearch}){
  const [nodeFilter,setNodeFilter]=useState('all');
  const [activeNode,setActiveNode]=useState(null);
  const [copied,setCopied]=useState(false);
  const r=result;
  const allNodes=r.nodes||[];
  const allEdges=r.edges||[];
  const typeOrder=['paper','method','dataset','claim','limitation'];
  const typeMeta={
    paper:{label:'Paper',color:'#2454ed',col:0},
    method:{label:'Method',color:'#0b7a75',col:1},
    dataset:{label:'Dataset',color:'#7c3aed',col:2},
    claim:{label:'Claim',color:'#0284c7',col:3},
    limitation:{label:'Limitation',color:'#be185d',col:4},
  };
  const filteredNodes=allNodes.filter(n=>nodeFilter==='all'||n.type==='paper'||n.type===nodeFilter||(nodeFilter==='conflicts'&&r.conflicts?.some(c=>c.paper_a_id===n.id||c.paper_b_id===n.id)));
  const visibleIds=new Set(filteredNodes.map(n=>n.id));
  const filteredEdges=allEdges.filter(e=>visibleIds.has(e.source)&&visibleIds.has(e.target)&&(nodeFilter!=='conflicts'||e.relation==='CONTRADICTS'));

  const columns=typeOrder.map(t=>filteredNodes.filter(n=>n.type===t)).filter(col=>col.length>0);
  const colCount=Math.max(columns.length,1);
  const maxPerCol=Math.max(...columns.map(c=>c.length),1);
  const svgW=Math.max(760,colCount*190+60);
  const svgH=Math.max(360,maxPerCol*92+80);
  const pos={};
  columns.forEach((col,ci)=>{
    const x=Math.round(95+ci*((svgW-190)/Math.max(colCount-1,1)));
    col.forEach((n,ri)=>{
      const y=Math.round(62+ri*((svgH-120)/Math.max(col.length-1,1)));
      pos[n.id]={x:colCount===1?svgW/2:x,y:col.length===1?svgH/2:y};
    });
  });
  const selectedNode=activeNode?allNodes.find(n=>n.id===activeNode):filteredNodes.find(n=>n.type!=='paper')||filteredNodes[0];
  const nodeEdges=selectedNode?allEdges.filter(e=>e.source===selectedNode.id||e.target===selectedNode.id):[];
  const gs=r.grounding_stats||{};

  return <div className="kg-board">
    <div className="audit-summary audit-summary-4">
      <div><b>{gs.verified_entities||0}</b><span>verified graph entities</span></div>
      <div><b>{gs.verified_edges||0}</b><span>grounded relations</span></div>
      <div><b>{r.conflicts?.length||0}</b><span>cross-paper conflicts</span></div>
      <div><b>{r.untested_gaps?.length||0}</b><span>untested method×dataset gaps</span></div>
    </div>
    <div className="kg-toolbar">
      <div className="kg-filters">
        {[['all','All nodes'],['method','Methods'],['dataset','Datasets'],['claim','Claims'],['limitation','Limitations'],['conflicts','Conflicts']].map(([k,lbl])=><button key={k} className={nodeFilter===k?'picked':''} onClick={()=>setNodeFilter(k)}>{lbl}</button>)}
      </div>
      <div className="kg-exports">
        <button className="secondary" onClick={()=>{navigator.clipboard?.writeText(r.mermaid||'');setCopied(true);setTimeout(()=>setCopied(false),2000);}}>{copied?'Copied Mermaid':'Copy Mermaid'}</button>
        <button className="secondary" onClick={()=>download('papertrail-evidence-graph.json',r)}><Download size={13}/>Graph JSON</button>
      </div>
    </div>
    <div className="kg-layout">
      <div className="kg-canvas">
        <svg viewBox={`0 0 ${svgW} ${svgH}`} role="img" aria-label="Provenance-backed research knowledge graph">
          <defs>
            <marker id="kg-arrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 0 L 10 5 L 0 10 z" fill="var(--subtle)"/></marker>
            <marker id="kg-conflict" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 0 L 10 5 L 0 10 z" fill="var(--negative)"/></marker>
          </defs>
          {filteredEdges.map(e=>{
            const a=pos[e.source],b=pos[e.target];
            if(!a||!b)return null;
            const isConflict=e.relation==='CONTRADICTS';
            const isActive=selectedNode&&(e.source===selectedNode.id||e.target===selectedNode.id);
            const mx=(a.x+b.x)/2,my=(a.y+b.y)/2-(isConflict?28:0);
            return <g key={e.id} className={'kg-edge '+(isConflict?'conflict':'')+(isActive?' active':'')}>
              <path d={`M ${a.x} ${a.y} Q ${mx} ${my} ${b.x} ${b.y}`} fill="none" strokeDasharray={isConflict?'6 4':undefined} markerEnd={isConflict?'url(#kg-conflict)':'url(#kg-arrow)'}/>
              {isActive&&<text x={mx} y={my-4} textAnchor="middle" className="kg-edge-label">{e.relation.replace('_',' ')}</text>}
            </g>;
          })}
          {filteredNodes.map(n=>{
            const p=pos[n.id];if(!p)return null;
            const meta=typeMeta[n.type]||typeMeta.claim;
            const chosen=selectedNode?.id===n.id;
            return <g key={n.id} className={'kg-node '+(chosen?'chosen':'')} role="button" tabIndex={0} onClick={()=>setActiveNode(n.id)} onKeyDown={e=>{if(e.key==='Enter')setActiveNode(n.id)}}>
              <title>{n.label}</title>
              <rect x={p.x-76} y={p.y-24} width="152" height="48" rx="10" style={{stroke:meta.color,strokeWidth:chosen?3:1.6}}/>
              <text x={p.x} y={p.y-7} textAnchor="middle" className="kg-node-type" style={{fill:meta.color}}>{meta.label.toUpperCase()}</text>
              <text x={p.x} y={p.y+11} textAnchor="middle" className="kg-node-lbl">{n.label.slice(0,22)}{n.label.length>22?'…':''}</text>
            </g>;
          })}
        </svg>
        <div className="matrix-legend">
          {typeOrder.map(t=><span key={t}><i className="legend-dot" style={{background:typeMeta[t].color}}/>{typeMeta[t].label}</span>)}
          <span><i className="legend-dot" style={{background:'var(--negative)'}}/>Conflict edge</span>
          <span className="grounding-pill">Ungrounded dropped: {(gs.dropped_entities||0)+(gs.dropped_edges||0)+(gs.dropped_links||0)}</span>
        </div>
      </div>
      {selectedNode&&<aside className="kg-inspector panel">
        <span className="kicker">{(typeMeta[selectedNode.type]?.label||'Node').toUpperCase()} PROVENANCE</span>
        <h3>{selectedNode.label}</h3>
        {selectedNode.detail&&<p className="small">{selectedNode.detail}</p>}
        <div className="kg-rel-list">
          {nodeEdges.slice(0,6).map(e=>{
            const otherId=e.source===selectedNode.id?e.target:e.source;
            const other=allNodes.find(x=>x.id===otherId);
            return <div key={e.id} className={'kg-rel-chip '+(e.relation==='CONTRADICTS'?'conflict':'')}><b>{e.relation.replace('_',' ')}</b><span>{other?.label?.slice(0,48)||otherId}</span>{e.metric&&<em>{e.metric}</em>}</div>;
          })}
        </div>
        <Evidence items={selectedNode.evidence}/>
      </aside>}
    </div>

    {!!r.conflicts?.length&&<section className="kg-section">
      <div className="section-title"><div><span className="kicker">CONFLICT RADAR</span><h3>Cross-paper tensions &amp; contradictions</h3></div><ShieldAlert size={20}/></div>
      <div className="conflict-grid">{r.conflicts.map(c=><article key={c.id} className="conflict-card"><h4>{c.topic}</h4><p>{c.summary}</p><Evidence items={c.evidence}/></article>)}</div>
    </section>}

    {!!r.agreements?.length&&<section className="kg-section">
      <div className="section-title"><div><span className="kicker">CONVERGENT EVIDENCE</span><h3>Cross-paper agreements</h3></div><ShieldCheck size={20}/></div>
      <div className="conflict-grid">{r.agreements.map(a=><article key={a.id} className="agree-card"><h4>{a.topic}</h4><p>{a.summary}</p><Evidence items={a.evidence}/></article>)}</div>
    </section>}

    {!!r.gap_matrix?.length&&!!r.datasets?.length&&<section className="kg-section">
      <div className="section-title"><div><span className="kicker">RESEARCH GAP RADAR</span><h3>Method × Dataset coverage matrix</h3></div><Compass size={20}/></div>
      <div className="audit-matrix">
        <table>
          <thead><tr><th scope="col">Method</th>{r.datasets.map(d=><th scope="col" key={d.id}>{d.label}</th>)}</tr></thead>
          <tbody>{r.gap_matrix.map(row=><tr key={row.method_id}><th scope="row">{row.method_label}</th>{row.cells.map(cell=><td key={cell.dataset_id}>{cell.status==='evaluated'?<span className="criterion-chip supported"><Check size={12}/>{cell.metric.slice(0,22)}{cell.page?` (p.${cell.page})`:''}</span>:<span className="gap-cell">Untested gap</span>}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {!!r.untested_gaps?.length&&<div className="open-questions"><h3>Fill untested research gaps</h3>{r.untested_gaps.map((g,i)=><button key={i} className="secondary" onClick={()=>onSearch(g.suggested_query)}><Search size={14}/>{g.suggested_query}<ArrowUpRight size={14}/></button>)}</div>}
    </section>}
  </div>;
}

function AnalysisNote({note,onSearch}){
  const r=note.result||{};
  if(['queued','running'].includes(note.status))return <div className="reading-progress"><div className="reading-orbit"><BookOpen size={28}/></div><h3>{note.request.mode==='audit'?'Running two-stage entailment audit':note.request.mode==='graph'?'Building provenance-backed Evidence Graph':'Reading the selected papers'}</h3><p>{note.request.mode==='audit'?'Matching criteria to PDF pages and running adversarial counter-evidence checks.':note.request.mode==='graph'?'Extracting verified methods, datasets, claims, limitations, conflicts, and research gaps.':'Finding the methods, results and evidence for your question.'}</p><div className="loading-track"><span/></div></div>;
  if(note.status==='failed')return <div className="empty"><AlertCircle size={28}/><h3>Analysis couldn’t finish</h3><p>{r.error||'Please try again.'}</p></div>;
  return <div className="reading-note">
    <div className="section-title"><div><span className="kicker">{r.kind==='graph'?'EVIDENCE GRAPH':r.kind==='audit'?'VERIFIED AUDIT':'RESEARCH NOTES'}</span><h2>{r.title}</h2></div><button className="icon-button" aria-label="Download analysis" onClick={()=>download(`papertrail-${r.kind||'analysis'}.json`,note)}><Download size={18}/></button></div>
    <div className="source-strip">{r.sources?.map(s=><a key={s.paper_id} href={s.pdf_url||s.url} onClick={event=>openSource(event,s.pdf_url||s.url)} target="_blank" rel="noreferrer" title={s.title}><FileText size={13}/>{s.basis.includes('PDF')?`PDF · ${s.pages_read||s.pages_total}/${s.pages_total}p${s.tables_detected?` · ${s.tables_detected} tbl`:''}`:'Abstract'}<ArrowUpRight size={12}/></a>)}</div>
    {r.kind==='audit'&&<AuditBoard result={r} onSearch={onSearch}/>}
    {r.kind==='graph'&&<EvidenceGraphView result={r} onSearch={onSearch}/>}
    {r.sections?.map((s,i)=><section className="analysis-section" key={i}><h3><span>{String(i+1).padStart(2,'0')}</span>{s.heading}</h3>{s.items.map((item,j)=><article className="analysis-claim" key={j}>{item.kind==='interpretation'&&<small className="synthesis">Synthesis</small>}<p>{item.text}</p><Evidence items={item.evidence}/></article>)}</section>)}
    {!!r.next_questions?.length&&<section className="open-questions"><h3>Worth checking next</h3>{r.next_questions.map((q,i)=><p key={i}><ArrowRight size={14}/>{q}</p>)}</section>}
    <details className="reading-scope"><summary>Sources, coverage &amp; verification scope<ChevronDown size={14}/></summary>{r.sources?.map(s=><p key={s.paper_id}><b>{s.title}</b><br/>{s.basis.includes('PDF')?`Neural-selected excerpts from pages ${s.context_pages.join(', ')} of ${s.pages_total}${s.skipped_pages?.length?` (${s.skipped_pages.length} sparse/image pages skipped)`:''}.`:s.notice}</p>)}<p>{r.citation_check||'Source quotes are checked. AI interpretations still require review.'}</p><small>{r.model}{r.verification?.verifier_model?` · Verifier: ${r.verification.verifier_model}`:''}</small></details>
  </div>;
}

function Connections({papers,edges,onPaper,graphNote,onBuildGraph,selectedCount,readingBusy,onSearch}){
  const [view,setView]=useState(graphNote?'evidence':'citations');
  useEffect(()=>{if(graphNote)setView('evidence');},[graphNote?.id]);
  const linked=new Set(edges.flatMap(e=>[e.source,e.target]));
  const nodes=papers.filter(p=>linked.has(p.id)).slice(0,12);
  const positions=Object.fromEntries(nodes.map((p,i)=>{const angle=i*2*Math.PI/Math.max(nodes.length,1)-Math.PI/2;return[p.id,{x:360+235*Math.cos(angle),y:205+140*Math.sin(angle)}]}));
  return <section className="connections panel">
    <div className="section-title">
      <div><span className="kicker">KNOWLEDGE &amp; CITATION GRAPH</span><h2>See how methods, claims, and conflicts connect.</h2></div>
      <div className="view-toggle">
        <button className={view==='evidence'?'picked':''} onClick={()=>setView('evidence')}><GitFork size={14}/>Evidence Graph</button>
        <button className={view==='citations'?'picked':''} onClick={()=>setView('citations')}><Network size={14}/>Citation Network</button>
      </div>
    </div>
    {view==='evidence'?(
      graphNote?<AnalysisNote note={graphNote} onSearch={onSearch}/>:<div className="empty"><GitFork size={30}/><h3>Build a provenance-backed Research Evidence Graph</h3><p>Extract verified Methods, Datasets, Claims, Limitations, Cross-Paper Conflicts, and Untested Research Gaps directly from your selected papers ({selectedCount}/4 selected).</p><button className="primary" disabled={!selectedCount||readingBusy} onClick={onBuildGraph}>{readingBusy?<LoaderCircle size={15} className="spin"/>:<Sparkles size={15}/>}Build Evidence Graph ({selectedCount} papers)<ArrowRight size={14}/></button></div>
    ):(
      nodes.length?<><div className="graph"><svg viewBox="0 0 720 420" role="img" aria-label="Citation connections between returned papers"><defs><marker id="arrow" viewBox="0 0 10 10" refX="31" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 0 L 10 5 L 0 10 z" fill="currentColor"/></marker></defs>{edges.filter(e=>positions[e.source]&&positions[e.target]).map((e,i)=><line key={i} x1={positions[e.source].x} y1={positions[e.source].y} x2={positions[e.target].x} y2={positions[e.target].y} markerEnd="url(#arrow)"/>)}{nodes.map((p,i)=><g key={p.id} role="button" tabIndex={0} aria-label={p.title} onClick={()=>onPaper(p)} onKeyDown={e=>{if(e.key==='Enter')onPaper(p)}}><title>{p.title}</title><circle cx={positions[p.id].x} cy={positions[p.id].y} r="23"/><text className="node-number" x={positions[p.id].x} y={positions[p.id].y+5} textAnchor="middle">{i+1}</text><text x={positions[p.id].x} y={positions[p.id].y+43} textAnchor="middle">{p.title.slice(0,29)}{p.title.length>29?'…':''}</text></g>)}</svg></div><p className="small">Arrows follow backward and forward citation links. Select a paper to inspect its evidence.</p><div className="connection-list">{nodes.map((p,i)=><button key={p.id} onClick={()=>onPaper(p)}><span>{i+1}</span>{p.title}<ArrowUpRight size={14}/></button>)}</div></>:<div className="empty"><Network size={28}/><h3>No shared citations in this list</h3><p>Try a thorough search with bidirectional snowballing or build an Evidence Graph above.</p></div>
    )}
  </section>;
}

function ChatTab({runId,selected,papers}){
  const [q,setQ]=useState('');
  const [readPdfs,setReadPdfs]=useState(true);
  const [busy,setBusy]=useState(false);
  const [history,setHistory]=useState([]);
  const [err,setErr]=useState('');

  async function ask(text){
    const query=(text||q).trim();
    if(query.length<5||busy)return;
    setBusy(true);setErr('');
    try{
      const body=readPdfs&&selected.length?{question:query,paper_ids:selected.slice(0,4),read_pdfs:true}:{question:query,read_pdfs:false};
      const res=await api(`/runs/${runId}/chat`,{method:'POST',body:JSON.stringify(body)});
      setHistory(h=>[...h,{question:query,answer:res,scope:readPdfs&&selected.length?`${selected.length} selected PDFs`:'All result abstracts'}]);
      setQ('');
    }catch(e){setErr(e.message);}finally{setBusy(false);}
  }

  return <section className="chat-panel panel">
    <div className="section-title">
      <div><span className="kicker">GROUNDED RESEARCH Q&amp;A</span><h2>Ask questions with verifiable page citations.</h2></div>
      <label className="check-label chat-toggle"><input type="checkbox" checked={readPdfs} onChange={e=>setReadPdfs(e.target.checked)} disabled={!selected.length}/>Read full PDFs ({selected.length} selected)</label>
    </div>
    {err&&<div className="error" role="alert"><AlertCircle size={16}/><span>{err}</span></div>}
    <div className="chat-presets">{chatPresets.map((p,i)=><button key={i} className="secondary" disabled={busy} onClick={()=>ask(p)}><MessageSquare size={13}/>{p}</button>)}</div>
    <div className="chat-thread">
      {history.map((turn,i)=><div key={i} className="chat-turn">
        <div className="chat-q"><b>You</b><span className="source-label">{turn.scope}</span><p>{turn.question}</p></div>
        <div className="chat-a">
          {turn.answer.claims?.length?turn.answer.claims.map((c,j)=><article key={j} className="analysis-claim"><p>{c.text}</p><Evidence items={[c]}/></article>):<p className="small">No directly supported claims were found in the supplied sources.</p>}
          <p className="small"><b>Evidence scope:</b> {turn.answer.limitations} <em>({turn.answer.evidence_basis})</em></p>
        </div>
      </div>)}
      {!history.length&&<div className="empty"><MessageSquare size={26}/><h3>Ask anything about your retrieved papers</h3><p>Every answer claim requires an exact verified quotation from your papers — never hallucinated outside knowledge.</p></div>}
    </div>
    <form className="chat-form" onSubmit={e=>{e.preventDefault();ask();}}>
      <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Ask a specific methodological or empirical question across these papers…" maxLength={1200}/>
      <button className="primary" disabled={busy||q.trim().length<5}>{busy?<LoaderCircle size={16} className="spin"/>:<Send size={15}/>}Ask</button>
    </form>
  </section>;
}

function App(){
  const [theme,setTheme]=useState(()=>localStorage.getItem('papertrail.theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'));
  const [question,setQuestion]=useState(''),[depth,setDepth]=useState('diligent'),[searchIntent,setSearchIntent]=useState('discovery'),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const [runs,setRuns]=useState([]),[run,setRun]=useState(null),[plan,setPlan]=useState(null),[library,setLibrary]=useState(false),[tab,setTab]=useState('papers'),[paperView,setPaperView]=useState('cards');
  const [inspected,setInspected]=useState(null),[selected,setSelected]=useState([]),[filter,setFilter]=useState('all');
  const [settings,setSettings]=useState(false),[accessCode,setAccessCode]=useState(''),[accessRequired,setAccessRequired]=useState(false);
  const [analysisQuestion,setAnalysisQuestion]=useState(prompts[0][1]),[note,setNote]=useState(null),[notes,setNotes]=useState([]),[readingBusy,setReadingBusy]=useState(false);
  const [analysisMode,setAnalysisMode]=useState('explain'),[auditText,setAuditText]=useState('');
  const [documentsOpen,setDocumentsOpen]=useState(false),[documents,setDocuments]=useState([]),[documentIds,setDocumentIds]=useState([]),[uploadBusy,setUploadBusy]=useState(false);
  const pdfInput=useRef(null);
  const current=useRef(null),initialized=useRef(null),restoreInput=useRef(null);

  useEffect(()=>{document.documentElement.dataset.theme=theme;localStorage.setItem('papertrail.theme',theme);document.querySelector('meta[name="theme-color"]')?.setAttribute('content',theme==='dark'?'#081329':'#ffffff');},[theme]);
  useEffect(()=>{if(token)loadRuns();},[]);
  useEffect(()=>{if(!run||!['queued','running'].includes(run.status))return;const timer=setInterval(()=>loadRun(run.id,false),2000);return()=>clearInterval(timer);},[run?.id,run?.status]);
  useEffect(()=>{if(!note||!['queued','running'].includes(note.status))return;const timer=setInterval(async()=>{try{const data=await api(`/runs/${note.run_id}/analysis/${note.id}`);if(current.current===note.run_id){setNote(data);if(!['queued','running'].includes(data.status))loadNotes(note.run_id,false);}}catch(e){setError(e.message);}},2200);return()=>clearInterval(timer);},[note?.id,note?.status]);
  useEffect(()=>{if(!settings&&!documentsOpen)return;const previous=document.activeElement;const dialog=document.querySelector('[role=dialog]');const controls=()=>[...dialog.querySelectorAll('button:not(:disabled),input:not([hidden]),select,textarea,summary,a[href]')].filter(el=>el.offsetParent!==null);controls()[0]?.focus();const listener=e=>{if(e.key==='Escape'){setSettings(false);setDocumentsOpen(false);}if(e.key==='Tab'){const list=controls(),first=list[0],last=list.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}}};document.addEventListener('keydown',listener);return()=>{document.removeEventListener('keydown',listener);previous?.focus();};},[settings,documentsOpen]);

  async function loadRuns(){try{setRuns(await api('/runs'));}catch(e){setError(e.message);}}
  async function ensureWorkspace(){if(token)return;const w=await api('/workspaces',{method:'POST',body:JSON.stringify({access_code:accessCode})});token=w.token;localStorage.setItem('papertrail.workspace',token);setAccessRequired(false);}
  function selectNote(n){setNote(n);if(n?.request.mode==='audit'){setAnalysisMode('audit');setAuditText((n.request.criteria||[]).map(c=>c.text).join('\n'));}else if(n?.request.mode==='graph'){setAnalysisMode('graph');}else{setAnalysisMode('explain');if(n?.request.question)setAnalysisQuestion(n.request.question);}}
  async function loadNotes(id,latest=true){try{const data=await api(`/runs/${id}/analysis`);if(current.current===id){setNotes(data);if(latest)selectNote(data[0]||null);}}catch(e){setError(e.message);}}
  async function loadRun(id,reset=true){if(reset){current.current=id;setLibrary(false);setPlan(null);setInspected(null);setTab('papers');setFilter('all');setNote(null);setNotes([]);setError('');}try{const data=await api('/runs/'+id);if(current.current!==id)return;setRun(data);setQuestion(data.request.plan.question);if(reset)setAuditText(data.request.plan.criteria.map(c=>c.text).join('\n'));if(data.status==='complete'&&initialized.current!==id){setSelected(data.result.papers.slice(0,3).map(p=>p.id));initialized.current=id;}if(reset){window.scrollTo({top:0,behavior:'auto'});loadNotes(id);}if(['complete','failed'].includes(data.status))loadRuns();}catch(e){setError(e.message);}}
  function newSearch(){current.current=null;initialized.current=null;setRun(null);setPlan(null);setQuestion('');setFilter('all');setAnalysisMode('explain');setAuditText('');setLibrary(false);setInspected(null);setSelected([]);setNote(null);setNotes([]);setError('');window.scrollTo({top:0,behavior:'auto'});}
  async function executeSearch(p){const data=await api('/runs',{method:'POST',body:JSON.stringify({plan:p,rerank:true,repair:true})});setPlan(null);if(data.deferred){api(`/runs/${data.id}/execute`,{method:'POST'}).catch(()=>{});}await loadRun(data.id);loadRuns();}
  async function search(e){e.preventDefault();if(question.trim().length<5)return;setBusy(true);setError('');try{await ensureWorkspace();const p=await api('/plan',{method:'POST',body:JSON.stringify({question})});await executeSearch({...p,mode:depth,intent:searchIntent});}catch(e){setError(e.message);if(e.status===403){setAccessRequired(true);setSettings(true);}}finally{setBusy(false);}}
  async function runPlan(){setBusy(true);setError('');try{await executeSearch(plan);}catch(e){setError(e.message);}finally{setBusy(false);}}
  function choose(p){setSelected(ids=>{if(ids.includes(p.id))return ids.filter(id=>id!==p.id);if(ids.length>=4){setError('Choose up to four papers for one analysis.');return ids;}return[...ids,p.id];});}
  async function startJob(modeOverride){
    const mode=modeOverride||analysisMode;
    if(!selected.length)return;
    if(mode==='explain'&&analysisQuestion.trim().length<5)return;
    const id=run.id;setReadingBusy(true);setError('');
    if(mode==='graph')setTab('connections'); else setTab('analysis');
    try{
      const auditCriteria=auditText.split('\n').map(t=>t.trim()).filter(Boolean).slice(0,5).map((text,i)=>({id:run.request.plan.criteria.find(c=>c.text===text)?.id||`audit-${i+1}`,text}));
      const data=await api(`/runs/${id}/analysis`,{method:'POST',body:JSON.stringify({paper_ids:selected,question:analysisQuestion,mode,criteria:mode==='audit'?auditCriteria:[]})});
      if(data.deferred){api(`/runs/${id}/analysis/${data.id}/execute`,{method:'POST'}).catch(()=>{});}
      const row=await api(`/runs/${id}/analysis/${data.id}`);
      if(current.current===id){setNote(row);loadNotes(id,false);}
    }catch(e){setError(e.message);}finally{setReadingBusy(false);}
  }
  async function analyze(e){e?.preventDefault();await startJob(analysisMode);}
  async function openDocuments(){try{await ensureWorkspace();setDocuments(await api('/documents'));setDocumentsOpen(true);setDocumentIds([]);}catch(e){setError(e.message);}}
  async function uploadPdfs(event){const files=[...event.target.files||[]];if(!files.length)return;setUploadBusy(true);setError('');try{await ensureWorkspace();const ids=[];for(const file of files.slice(0,4)){const data=new FormData();data.append('file',file);const doc=await api('/documents',{method:'POST',body:data});ids.push(doc.id);}setDocumentIds(ids);setDocuments(await api('/documents'));}catch(e){setError(e.message);}finally{setUploadBusy(false);event.target.value='';}}
  async function deleteDoc(doc){if(!confirm(`Remove "${doc.title}" from this workspace?`))return;try{await api(`/documents/${doc.id}`,{method:'DELETE'});setDocumentIds(ids=>ids.filter(x=>x!==doc.id));setDocuments(await api('/documents'));}catch(e){setError(e.message);}}
  async function readDocuments(){setUploadBusy(true);try{const data=await api('/document-collections',{method:'POST',body:JSON.stringify({document_ids:documentIds})});setDocumentsOpen(false);await loadRun(data.id);setTab('analysis');loadRuns();}catch(e){setError(e.message);}finally{setUploadBusy(false);}}
  async function exportRun(format){try{const r=await fetch(`/api/runs/${run.id}/export/${format}`,{headers:{Authorization:'Bearer '+token}});if(!r.ok)throw Error('Export couldn’t finish.');download(`papertrail.${format}`,await r.text(),r.headers.get('content-type'));}catch(e){setError(e.message);}}
  async function restore(event){const file=event.target.files?.[0];if(!file)return;const previous=token;try{const value=JSON.parse(await file.text());if(value.app!=='PaperTrail'||typeof value.token!=='string')throw Error();token=value.token;const data=await api('/runs');localStorage.setItem('papertrail.workspace',token);setRuns(data);setSettings(false);newSearch();}catch{token=previous;setError('This access file couldn’t be opened.');}event.target.value='';}

  const papers=run?.result?.papers||[],criteria=run?.request?.plan?.criteria||[],active=run&&['queued','running'].includes(run.status),noteActive=note&&['queued','running'].includes(note.status);
  const visible=papers.filter(p=>filter==='all'||(filter==='matches'?p.criteria?.length&&p.criteria.every(c=>c.status==='supported'):p.source===filter||p.sources?.includes(filter)));
  const graphNote=(note?.request?.mode==='graph'?note:notes.find(n=>n.request?.mode==='graph'))||null;
  const openPaper=p=>{setInspected(p);setTab('papers')};
  const totalDocBytes=documents.reduce((sum,d)=>sum+(d.size_bytes||0),0);

  return <div className="app">
    <aside className="sidebar"><button className="brand" onClick={newSearch}><span className="brandmark"><Layers3 size={22}/></span>PaperTrail<span className="brand-dot"/></button><button className="new-search" onClick={newSearch}><Plus size={17}/>New search<span>↗</span></button><div className="nav-label">WORKSPACE</div><button className={'nav-item '+(!library?'active':'')} onClick={newSearch}><Search size={18}/>Discover papers</button><button className={'nav-item '+(library?'active':'')} onClick={()=>{setLibrary(true);loadRuns();}}><BookOpen size={18}/>Saved searches<span>{runs.length||''}</span></button><button className="nav-item" onClick={openDocuments}><Upload size={18}/>My PDFs</button><div className="nav-label history-label">RECENT</div><div className="history">{runs.slice(0,10).map(r=><button key={r.id} title={r.question} className={r.id===run?.id&&!library?'current':''} onClick={()=>loadRun(r.id)}><span className="history-dot"/><span>{r.question}</span></button>)}{!runs.length&&<p>Your next idea starts here.</p>}</div><div className="sidebar-bottom"><div className="source-connection"><span/>arXiv + OpenAlex · v2</div><button className="nav-item" onClick={()=>setSettings(true)}><Settings2 size={17}/>Settings</button><div className="sidebar-signature"><span>EVIDENCE, VERIFIED.</span><ArrowUpRight size={14}/></div></div></aside>
    <main><header className="topbar"><button className="mobile-brand" onClick={newSearch}><Layers3 size={21}/>PaperTrail</button><div className="breadcrumb"><span>Workspace</span><ChevronRight size={13}/><b>{library?'Saved searches':run?'Research':'Discover'}</b></div><div className="top-actions"><span className="private-badge"><span/>Personal workspace</span><button className="icon-button theme-toggle" aria-label={theme==='dark'?'Switch to day mode':'Switch to night mode'} aria-pressed={theme==='dark'} onClick={()=>setTheme(t=>t==='dark'?'light':'dark')}>{theme==='dark'?<Sun size={19}/>:<Moon size={19}/>}</button><button className="icon-button mobile-only" aria-label="Saved searches" onClick={()=>{setLibrary(true);loadRuns();}}><BookOpen size={18}/></button><button className="icon-button mobile-only" aria-label="My PDFs" onClick={openDocuments}><Upload size={18}/></button><button className="icon-button" aria-label="Open settings" onClick={()=>setSettings(true)}><Settings2 size={18}/></button></div></header>
    <div className="content">{error&&<div className="error" role="alert"><AlertCircle size={17}/><span>{error}</span><button className="icon-button" aria-label="Dismiss error" onClick={()=>setError('')}><X size={16}/></button></div>}
    {library?<section className="library"><span className="kicker">YOUR LIBRARY</span><div className="section-title"><h1>Pick up where you left off.</h1><button className="primary" onClick={newSearch}><Plus size={16}/>New search</button></div><div className="library-grid">{runs.map(r=><button className="panel library-card" onClick={()=>loadRun(r.id)} key={r.id}><BookOpen size={22}/><h3>{r.question}</h3><span>{date(r.created_at)}<ArrowUpRight size={16}/></span></button>)}</div>{!runs.length&&<div className="empty"><BookOpen size={28}/><h3>Your reading journey starts with a question.</h3><button className="primary" onClick={newSearch}>Find papers<ArrowRight size={16}/></button></div>}</section>:<>
    {!run&&!plan&&<><section className="intro"><div className="hero-label"><span/>BEYOND LINKS &amp; SUMMARIES</div><h1>From papers to<br/><em>verified evidence.</em></h1><p>Discover via bidirectional citations. Audit PDFs with adversarial entailment verification.<br className="desktop"/> Map claims, conflicts, and untested research gaps in one graph.</p></section><form className="searchbox" onSubmit={search}><label htmlFor="question">What do you want to understand?</label><textarea id="question" rows={3} maxLength={1500} value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Find methods for explaining graph neural networks, evaluated on real-world datasets…"/><div className="searchbox-foot"><div className="search-sources"><span>arXiv</span><span>OpenAlex</span><select aria-label="Search depth" value={depth} onChange={e=>setDepth(e.target.value)}><option value="diligent">Thorough search</option><option value="fast">Fast search</option></select><select aria-label="Search goal" value={searchIntent} onChange={e=>setSearchIntent(e.target.value)}><option value="discovery">Explore a topic</option><option value="known_item">Find a specific paper</option></select></div><button className="primary" disabled={busy||question.trim().length<5}>{busy?<LoaderCircle size={17} className="spin"/>:<Search size={17}/>} {busy?'Starting your search…':'Find papers'}<ArrowRight size={16}/></button></div></form><section className="examples"><span className="kicker">EXPLORE A QUESTION</span><div className="examples-grid">{examples.map(([name,text],i)=><button key={i} onClick={()=>{setQuestion(text);document.getElementById('question')?.focus();}}><span className="example-icon">{i===0?<Network size={19}/>:i===1?<MessageSquare size={19}/>:<Layers3 size={19}/>}</span><div><b>{name}</b><p>{text}</p></div><ArrowUpRight size={17}/></button>)}</div></section><section className="principles"><div><Search size={21}/><b>Bidirectional discovery</b><p>Hybrid semantic + keyword retrieval, backward &amp; forward citation snowballing, and local neural reranking.</p></div><div><ShieldCheck size={21}/><b>Adversarial entailment audit</b><p>Checks PDF pages against your criteria, flags related-work misattributions, and hunts for counter-evidence.</p></div><div><GitFork size={21}/><b>Research evidence graph</b><p>Maps verified methods, datasets, claims, conflicts, and untested gaps with clickable page provenance.</p></div></section></>}
    {plan&&<section className="plan panel"><div className="section-title"><div><span className="kicker">REFINE YOUR SEARCH</span><h2>Make room for the right papers.</h2></div><button className="icon-button" aria-label="Close filters" onClick={()=>setPlan(null)}><X size={19}/></button></div><label htmlFor="refined-question">Research question</label><textarea id="refined-question" rows={2} value={plan.question} onChange={e=>setPlan({...plan,question:e.target.value})}/><div className="plan-grid"><div><label>Search queries</label><textarea aria-label="Search queries" rows={4} value={plan.queries.join('\n')} onChange={e=>setPlan({...plan,queries:e.target.value.split('\n').filter(Boolean).slice(0,3)})}/><label className="search-goal">Search goal<select aria-label="Search goal" value={plan.intent||'discovery'} onChange={e=>setPlan({...plan,intent:e.target.value})}><option value="known_item">Find a specific paper</option><option value="discovery">Explore a topic</option></select></label><div className="date-row"><label>From<input type="number" aria-label="From year" placeholder="Any year" value={plan.year_from||''} onChange={e=>setPlan({...plan,year_from:e.target.value?+e.target.value:null})}/></label><label>To<input type="number" aria-label="To year" placeholder="Any year" value={plan.year_to||''} onChange={e=>setPlan({...plan,year_to:e.target.value?+e.target.value:null})}/></label></div><label className="check-label"><input type="checkbox" checked={plan.open_access} onChange={e=>setPlan({...plan,open_access:e.target.checked})}/>Open access only</label></div><div><label>What should each paper meet?</label>{plan.criteria.map((c,i)=><div className="criterion-input" key={c.id}><span>{i+1}</span><input aria-label={`Criterion ${i+1}`} value={c.text} maxLength={240} onChange={e=>setPlan({...plan,criteria:plan.criteria.map(x=>x.id===c.id?{...x,text:e.target.value}:x)})}/><button className="icon-button" aria-label={`Remove criterion ${i+1}`} onClick={()=>setPlan({...plan,criteria:plan.criteria.filter(x=>x.id!==c.id)})}><X size={14}/></button></div>)}{plan.criteria.length<5&&<button className="text-button" onClick={()=>setPlan({...plan,criteria:[...plan.criteria,{id:'c'+Date.now(),text:'New requirement'}]})}><Plus size={14}/>Add requirement</button>}</div></div><div className="panel-foot"><button className="primary" disabled={busy||!plan.queries.length||plan.criteria.some(c=>c.text.length<3)} onClick={runPlan}>{busy?<LoaderCircle className="spin" size={16}/>:<Search size={16}/>}Search papers</button></div></section>}
    {run&&!plan&&<section className="investigation"><div className="run-heading"><div><span className="kicker">RESEARCH / {date(run.created_at)}</span><h1>{run.request.plan.question}</h1><div className="run-tags"><span>{run.request.kind==='documents'?'My PDFs':'arXiv + OpenAlex'}</span>{run.request.plan.year_from&&<span>{run.request.plan.year_from}–{run.request.plan.year_to||'now'}</span>}<span>{criteria.length} criteria</span>{run.result.intent==='known_item'&&<span>Specific paper</span>}</div></div><button className="secondary" onClick={()=>setPlan({...run.request.plan})}><SlidersHorizontal size={15}/>Refine search</button></div>{active&&<div className="progress panel"><LoaderCircle className="spin" size={24}/><div><b>Finding papers worth your time.</b><p>{run.events.at(-1)?.message||'Searching the literature…'}</p></div><span>IN PROGRESS</span></div>}{run.status==='failed'&&<div className="error"><AlertCircle size={17}/>{run.result.error}</div>}{!!run.result.warnings?.length&&<details className="warnings"><summary><AlertCircle size={14}/>Some sources were unavailable<ChevronDown size={14}/></summary>{run.result.warnings.map((w,i)=><p key={i}>{w}</p>)}</details>}
    <div className="result-toolbar"><div className="tabs">{[['papers','Papers',BookOpen],['analysis','Audit & Analysis',ShieldCheck],['connections','Evidence Graph',GitFork],['chat','Ask Papers',MessageSquare]].map(([key,name,Icon])=><button className={tab===key?'selected':''} key={key} onClick={()=>setTab(key)}><Icon size={16}/>{name}{key==='papers'&&<span>{papers.length}</span>}</button>)}</div>{!!papers.length&&<details className="export-menu"><summary><Download size={15}/>Export<ChevronDown size={13}/></summary><div>{['bib','csv','json'].map(format=><button key={format} onClick={()=>exportRun(format)}>{format==='bib'?'BibTeX':format.toUpperCase()}</button>)}</div></details>}</div>
    {tab==='papers'&&<><div className="result-meta"><div><b>{papers.length} papers</b><span>Ranked by neural relevance &amp; criteria</span></div><div className="result-actions"><div className="view-toggle"><button className={paperView==='cards'?'picked':''} aria-label="Card view" onClick={()=>setPaperView('cards')}><LayoutList size={14}/>Cards</button><button className={paperView==='table'?'picked':''} aria-label="Comparison table view" onClick={()=>setPaperView('table')}><Table2 size={14}/>Compare table</button></div><select aria-label="Filter papers" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All sources</option><option value="arXiv">arXiv</option><option value="OpenAlex">OpenAlex</option><option value="matches">All criteria match</option></select><button className="primary" disabled={!selected.length||active} onClick={()=>{setTab('analysis');setInspected(null);}}><Sparkles size={15}/>Analyze{selected.length?` ${selected.length}`:''}<ArrowRight size={14}/></button></div></div>
    {paperView==='table'?<div className="compare-table panel"><table><thead><tr><th scope="col">Select</th><th scope="col">Paper</th><th scope="col">Year</th><th scope="col">Citations</th><th scope="col">Why Ranked</th><th scope="col">Criteria</th><th scope="col">Actions</th></tr></thead><tbody>{visible.map((p,i)=><tr key={p.id} className={selected.includes(p.id)?'row-selected':''}><td><input type="checkbox" checked={selected.includes(p.id)} aria-label={`Select ${p.title}`} onChange={()=>choose(p)}/></td><td><button className="table-title" onClick={()=>setInspected(p)}>{p.title}</button><small className="authors">{p.authors.slice(0,3).join(', ')}{p.authors.length>3?' et al.':''}</small></td><td>{p.year||'—'}</td><td>{p.citations??'—'}</td><td><div className="why-pills">{(p.why_ranked?.channels||p.sources||[]).slice(0,3).map((ch,k)=><span key={k} className="why-pill">{ch}</span>)}{p.why_ranked?.neural_score!=null&&<span className="why-pill score">CE {p.why_ranked.neural_score.toFixed(2)}</span>}</div></td><td><div className="criterion-chips">{p.criteria?.map((c,j)=><span key={c.criterion_id} className={'criterion-chip '+c.status}><StatusIcon status={c.status}/>C{j+1}</span>)}</div></td><td><button className="text-button" onClick={()=>{setSelected([p.id]);setTab('analysis');}}>Audit<ArrowRight size={12}/></button></td></tr>)}</tbody></table></div>
    :<div className={'results-layout '+(inspected?'with-inspector':'')}><div className="paper-list">{visible.map((p,i)=><article className={'paper '+(inspected?.id===p.id?'chosen':'')} key={p.id}><div className="paper-selection"><span>{String(i+1).padStart(2,'0')}</span><input type="checkbox" checked={selected.includes(p.id)} aria-label={`Select ${p.title}`} onChange={()=>choose(p)}/></div><div className="paper-body"><div className="paper-meta"><span className="source-label">{p.sources?.join(' + ')||p.source||'OpenAlex'}</span><span>{p.year||'Year unknown'}</span>{p.citations!=null&&<span>{p.citations.toLocaleString()} cites</span>}{p.open_access&&<span>Open access</span>}{p.why_ranked?.channels?.filter(c=>c.includes('citation')||c==='Coverage repair').map((ch,k)=><span key={k} className="why-pill">{ch}</span>)}{p.why_ranked?.neural_score!=null&&<span className="why-pill score" title="Local GTE-ModernBERT cross-encoder score">CE {p.why_ranked.neural_score.toFixed(2)}</span>}</div><button className="paper-title" onClick={()=>setInspected(p)}>{p.title}</button><p className="authors">{p.authors.slice(0,4).join(', ')}{p.authors.length>4?' et al.':''}</p><p className="abstract-preview">{p.abstract||'No abstract available.'}</p><div className="criterion-chips">{p.criteria?.map((c,j)=><button key={c.criterion_id} title={criteria.find(x=>x.id===c.criterion_id)?.text} className={'criterion-chip '+c.status} onClick={()=>setInspected(p)}><StatusIcon status={c.status}/><span>C{j+1}</span>{statusLabel[c.status]}</button>)}</div><div className="paper-foot"><button onClick={()=>{setSelected([p.id]);setAnalysisQuestion(prompts[1][1]);setTab('analysis');}}><BookOpen size={14}/>Read with AI</button><button onClick={()=>setInspected(p)}>Evidence<ChevronRight size={14}/></button><a href={p.url} onClick={event=>openSource(event,p.url)} target="_blank" rel="noreferrer">Open paper<ArrowUpRight size={14}/></a></div></div></article>)}{active&&[1,2,3].map(x=><div className="paper skeleton" key={x}><div/><span/><span/></div>)}{!visible.length&&!active&&<div className="empty panel"><Search size={28}/><h3>No papers in this view</h3><p>Try another filter or refine your search.</p></div>}</div>{inspected&&<aside className="evidence-panel panel"><div className="inspector-top"><span className="kicker">PAPER EVIDENCE</span><button className="icon-button" aria-label="Close evidence" onClick={()=>setInspected(null)}><X size={18}/></button></div><h2>{inspected.title}</h2><a className="text-button" href={inspected.url} onClick={event=>openSource(event,inspected.url)} target="_blank" rel="noreferrer">Open paper<ArrowUpRight size={14}/></a>{!!inspected.why_ranked?.channels?.length&&<div className="why-pills inspector-why">{inspected.why_ranked.channels.map((ch,k)=><span key={k} className="why-pill">{ch}</span>)}</div>}{inspected.criteria?.map(c=><section className={'evidence-item '+c.status} key={c.criterion_id}><span className="evidence-state"><StatusIcon status={c.status}/>{statusLabel[c.status]}</span><h3>{criteria.find(x=>x.id===c.criterion_id)?.text}</h3>{c.quote&&<blockquote>{c.quote}</blockquote>}<p>{c.reason}</p></section>)}{!inspected.criteria?.length&&<p className="small">These criteria haven’t been assessed yet.</p>}<details className="abstract-details"><summary>Read abstract<ChevronDown size={14}/></summary><p>{inspected.abstract||'No abstract available.'}</p></details><button className="primary" onClick={()=>{setSelected([inspected.id]);setTab('analysis');}}><Sparkles size={15}/>Analyze this paper</button><small className="scope-label">Criteria checked against the abstract.</small></aside>}</div>}</>}
    {tab==='analysis'&&<div className="analysis-layout"><aside className="analysis-controls panel"><div className="analysis-controls-heading"><span className="kicker">YOUR READING LIST</span><span>{selected.length}/4</span></div><h2>Read. Verify.<br/>Expose counter-evidence.</h2><div className="selected-papers">{selected.map(id=>{const p=papers.find(x=>x.id===id);return p&&<div key={id}><FileText size={15}/><span>{p.title}</span><button className="icon-button" aria-label={`Remove ${p.title} from analysis`} onClick={()=>setSelected(selected.filter(x=>x!==id))}><X size={13}/></button></div>})}{!selected.length&&<p>Select papers from the results to get started.</p>}</div><button className="text-button" onClick={()=>setTab('papers')}><Plus size={14}/>Choose papers</button><div className="analysis-mode"><button type="button" className={analysisMode==='explain'?'picked':''} onClick={()=>setAnalysisMode('explain')}>Ask &amp; compare</button><button type="button" className={analysisMode==='audit'?'picked':''} onClick={()=>setAnalysisMode('audit')}>Verified audit</button><button type="button" className={analysisMode==='graph'?'picked':''} onClick={()=>setAnalysisMode('graph')}>Evidence graph</button></div>{analysisMode==='explain'&&<div className="prompt-options">{prompts.map(([label,text])=><button key={label} className={analysisQuestion===text?'picked':''} onClick={()=>setAnalysisQuestion(text)}>{label}<ArrowUpRight size={13}/></button>)}</div>}<form onSubmit={analyze}>{analysisMode==='audit'?<><label htmlFor="audit-criteria">Inclusion criteria · one per line</label><textarea id="audit-criteria" rows={6} maxLength={1200} value={auditText} onChange={e=>setAuditText(e.target.value)} placeholder="Evaluates on Natural Questions&#10;Evaluates on TriviaQA&#10;Keeps the pretrained generator frozen"/><p className="small">Two-stage check: PDF page extraction + independent adversarial entailment critic.</p></>:analysisMode==='graph'?<p className="small">Extract a provenance-backed Knowledge Graph of Methods, Datasets, Claims, Limitations, Cross-Paper Conflicts, and Untested Research Gaps across the selected papers.</p>:<><label htmlFor="analysis-question">What would you like to know?</label><textarea id="analysis-question" rows={5} maxLength={1200} value={analysisQuestion} onChange={e=>setAnalysisQuestion(e.target.value)}/></>}<button className="primary" disabled={!selected.length||readingBusy||noteActive||active||(analysisMode==='audit'?(!auditText.trim()||auditText.split('\n').filter(x=>x.trim()).some(x=>x.trim().length<3||x.trim().length>240)||auditText.split('\n').filter(x=>x.trim()).length>5):analysisMode==='explain'&&analysisQuestion.trim().length<5)}>{readingBusy||noteActive?<LoaderCircle size={17} className="spin"/>:analysisMode==='graph'?<GitFork size={17}/>:<Sparkles size={17}/>}{analysisMode==='audit'?'Run verified audit':analysisMode==='graph'?'Build Evidence Graph':'Analyze papers'}<ArrowRight size={15}/></button></form><p className="analysis-hint"><FileText size={13}/>Reads your PDFs or arXiv PDFs with neural page selection. Otherwise uses abstracts.</p>{!!notes.length&&<label className="saved-notes">Saved analyses<select value={note?.id||''} onChange={e=>selectNote(notes.find(n=>n.id===e.target.value)||null)}><option value="">New analysis</option>{notes.map(n=><option key={n.id} value={n.id}>{n.request.mode==='audit'?`Audit · ${n.request.criteria?.length||0} criteria · ${new Date(n.created_at).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}`:n.request.mode==='graph'?`Evidence Graph · ${n.request.paper_ids?.length||0} papers · ${new Date(n.created_at).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}`:n.request.question.slice(0,75)}</option>)}</select></label>}</aside><div className="analysis-output panel">{note?<AnalysisNote note={note} onSearch={q=>{newSearch();setQuestion(q);}}/>:<div className="analysis-welcome"><div className="analysis-symbol"><ShieldCheck size={32}/></div><span className="kicker">GO BEYOND A SUMMARY</span><h2>Verify the entailment.<br/>Surface counter-evidence.</h2><p>Run a two-stage verified eligibility audit, build a claim-level Evidence Graph, or compare methods with page-cited context.</p><div className="analysis-benefits"><span><ShieldCheck size={17}/>Two-stage entailment &amp; counter-evidence checks</span><span><GitFork size={17}/>Claim, Method, Dataset &amp; Conflict Graph</span><span><FileText size={17}/>Highlighted source context &amp; PDF page links</span></div></div>}</div></div>}
    {tab==='connections'&&<Connections papers={papers} edges={run.result.citation_edges||[]} onPaper={openPaper} graphNote={graphNote} onBuildGraph={()=>startJob('graph')} selectedCount={selected.length} readingBusy={readingBusy||noteActive} onSearch={q=>{newSearch();setQuestion(q);}}/>}
    {tab==='chat'&&<ChatTab runId={run.id} selected={selected} papers={papers}/>}
    {!!papers.length&&<details className="search-details"><summary><History size={14}/>Search trace &amp; pipeline steps<span>{run.events.length} steps</span><ChevronDown size={14}/></summary><div>{run.events.map((e,i)=><div className="trace-event" key={i}><span>{String(i+1).padStart(2,'0')}</span><p>{e.message}{e.query&&<code>{e.query}</code>}</p></div>)}</div></details>}</section>}
    </>}<footer><span>PaperTrail 2.0</span><span>Provenance-backed discovery, adversarial verification &amp; research evidence graphs.</span><span className="footer-sources">arXiv · OpenAlex · GTE-ModernBERT</span></footer></div></main>
    {documentsOpen&&<div className="modal-backdrop" onClick={e=>{if(e.target===e.currentTarget)setDocumentsOpen(false)}}><section className="modal panel" role="dialog" aria-modal="true" aria-labelledby="documents-title"><div className="section-title"><div><span className="kicker">YOUR READING ROOM</span><h2 id="documents-title">Bring your own papers.</h2></div><button className="icon-button" aria-label="Close PDFs" onClick={()=>setDocumentsOpen(false)}><X size={20}/></button></div>{error&&<div className="error" role="alert">{error}</div>}<div className="quota-bar"><span>{documents.length} / 20 PDFs stored</span><span>{formatBytes(totalDocBytes)}</span></div><button className="upload-zone" disabled={uploadBusy} onClick={()=>pdfInput.current?.click()}>{uploadBusy?<LoaderCircle className="spin" size={25}/>:<Upload size={25}/>}<b>{uploadBusy?'Extracting layout & tables…':'Add PDFs'}</b><span>Up to 4 at once · 20 MB each · Layout &amp; table-aware extraction</span></button><input type="file" ref={pdfInput} accept="application/pdf,.pdf" multiple hidden onChange={uploadPdfs}/><div className="document-list">{documents.map(d=><div className="doc-row" key={d.id}><label><input type="checkbox" checked={documentIds.includes(d.id)} onChange={()=>setDocumentIds(ids=>ids.includes(d.id)?ids.filter(x=>x!==d.id):ids.length<4?[...ids,d.id]:ids)}/><FileText size={17}/><span>{d.title}<small>{d.pages_read||d.pages}/{d.pages} pages{d.tables_detected?` · ${d.tables_detected} tables`:''}{d.skipped_pages?` · ${d.skipped_pages} skipped`:''}{d.size_bytes?` · ${formatBytes(d.size_bytes)}`:''}</small></span></label><button className="icon-button danger-icon" aria-label={`Delete ${d.title}`} title="Delete PDF from workspace" onClick={()=>deleteDoc(d)}><Trash2 size={15}/></button></div>)}</div><p className="small">Your PDFs stay in your workspace. Analysis sends selected excerpts to your configured AI provider.</p><button className="primary" disabled={!documentIds.length||uploadBusy} onClick={readDocuments}>Read {documentIds.length||''} selected papers<ArrowRight size={15}/></button></section></div>}
    {settings&&<div className="modal-backdrop" onClick={e=>{if(e.target===e.currentTarget)setSettings(false)}}><section className="modal panel" role="dialog" aria-modal="true" aria-labelledby="settings-title"><div className="section-title"><h2 id="settings-title">Settings</h2><button className="icon-button" aria-label="Close settings" onClick={()=>setSettings(false)}><X size={20}/></button></div><label>Appearance</label><div className="theme-options"><button className={theme==='light'?'picked':''} aria-pressed={theme==='light'} onClick={()=>setTheme('light')}><Sun size={20}/>Day{theme==='light'&&<Check size={15}/>}</button><button className={theme==='dark'?'picked':''} aria-pressed={theme==='dark'} onClick={()=>setTheme('dark')}><Moon size={20}/>Night{theme==='dark'&&<Check size={15}/>}</button></div>{accessRequired&&<div className="access-required"><label htmlFor="access-code">Workspace code</label><input id="access-code" type="password" value={accessCode} onChange={e=>setAccessCode(e.target.value)}/><button className="primary" onClick={async()=>{try{await ensureWorkspace();setSettings(false);}catch(e){setError(e.message);}}}>Continue</button></div>}<details className="transfer"><summary>Access on another device<ChevronDown size={15}/></summary><div><button className="secondary" disabled={!token} onClick={()=>download('papertrail-access.json',{app:'PaperTrail',version:1,token})}><Download size={15}/>Save access file</button><button className="secondary" onClick={()=>restoreInput.current?.click()}><Upload size={15}/>Open access file</button></div><input ref={restoreInput} type="file" accept="application/json,.json" hidden onChange={restore}/><p>Keep your access file private.</p></details></section></div>}
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
