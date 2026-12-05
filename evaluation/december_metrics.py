"""Recompute paired retrieval and audit metrics from preserved first outputs."""
import json
import statistics
import re
from pathlib import Path
import numpy as np
import argparse
from evaluation.metrics import score,canonical

ROOT=Path(__file__).parent/'december'

def load(name):return json.loads((ROOT/name).read_text(encoding='utf8'))

def interval(values):
    rng=np.random.default_rng(20261205);v=np.asarray(values,dtype=float)
    samples=rng.choice(v,size=(20000,len(v)),replace=True).mean(axis=1)
    return [round(float(x),4) for x in np.quantile(samples,[.025,.975])]

def main():
    global ROOT
    parser=argparse.ArgumentParser();parser.add_argument('--extension',action='store_true');args=parser.parse_args()
    if args.extension:ROOT=ROOT/'extension'
    protocol=load('protocol.json');known=[t for t in protocol['tasks'] if any(canonical(g) for g in t['gold_titles'])]
    unscorable=[t['id'] for t in protocol['tasks'] if t['gold_titles'] and not any(canonical(g) for g in t['gold_titles'])]
    systems={}
    for system in ['asta','scholar']:
        path=ROOT/(system+'.json')
        if path.exists():systems[system]={r['task_id']:r for r in load(path.name)}
    systems['papertrail']={}
    for path in (ROOT/'papertrail').glob('*.json'):
        r=json.loads(path.read_text(encoding='utf8'))
        systems['papertrail'][r['task_id']]={**r,'titles':[p['title'] for p in r['result'].get('papers',[])]}
    rows=[];summary={}
    for system,records in systems.items():
        group=[]
        for task in known:
            if task['id'] not in records:continue
            r=records[task['id']]
            titles=[re.sub(r'^(?:\[(?:HTML|PDF|CITATION|SÁCH)\]\s*)+','',t,flags=re.I).strip() for t in r['titles']]
            row={'system':system,'task_id':task['id'],**score(titles,task['gold_titles']),
                'top10':titles[:10],'status':r.get('status','observed'),'seconds':r.get('elapsed_seconds',r.get('reported_research_seconds'))}
            rows.append(row);group.append(row)
        if group:summary[system]={'n':len(group),'hits':sum(r['hit_at_10'] for r in group),
            'mrr':statistics.mean(r['mrr_at_10'] for r in group),'mrr_bootstrap_95':interval([r['mrr_at_10'] for r in group]),
            'timing_basis':'PaperTrail client wall time; Asta interface research timer; Scholar not comparable and omitted'}
    paired={}
    pt={r['task_id']:r for r in rows if r['system']=='papertrail'}
    for system in ['asta','scholar']:
        other={r['task_id']:r for r in rows if r['system']==system}
        shared=sorted(set(pt)&set(other));diff=[pt[t]['mrr_at_10']-other[t]['mrr_at_10'] for t in shared]
        if diff:paired[system]={'n':len(diff),'mrr_difference':statistics.mean(diff),'bootstrap_95':interval(diff)}
    audit_protocol=load('audit-protocol.json') if (ROOT/'audit-protocol.json').exists() else {'cases':[]};audit_rows=[]
    for path in (ROOT/'audit').glob('*.json'):
        result=json.loads(path.read_text(encoding='utf8'));aid=result['arxiv_id']
        gold={c['criterion_id']:c for c in audit_protocol['cases'] if c['paper_arxiv_id']==aid}
        for before,after in zip(result['abstract']['rows'],result['pdf']['rows']):
            expected=gold[after['criterion_id']]['expected']
            audit_rows.append({'arxiv_id':aid,'criterion_id':after['criterion_id'],'expected':expected,
                'abstract':before['status'],'pdf':after['status'],'abstract_correct':before['status']==expected,
                'pdf_correct':after['status']==expected,'pdf_source_pages':[e['page'] for e in after['evidence']],
                'pdf_quote_checked':bool(after['evidence']) if after['status']!='uncertain' else None})
    audit_summary={}
    if audit_rows:
        for mode in ['abstract','pdf']:
            confident=[r for r in audit_rows if r[mode]!='uncertain']
            audit_summary[mode]={'correct':sum(r[mode+'_correct'] for r in audit_rows),'total':len(audit_rows),
                'confident_checks':len(confident),'confident_errors':sum(not r[mode+'_correct'] for r in confident),
                'correct_abstentions':sum(r[mode]=='uncertain' and r['expected']=='uncertain' for r in audit_rows)}
        gains=[statistics.mean(int(r['pdf_correct'])-int(r['abstract_correct']) for r in audit_rows if r['arxiv_id']==aid)
            for aid in sorted({r['arxiv_id'] for r in audit_rows})]
        audit_summary.update(accuracy_gain=statistics.mean(gains),cluster_bootstrap_95=interval(gains),
            clusters=len(gains),newly_resolved=sum(r['abstract']=='uncertain' and r['pdf']!='uncertain' for r in audit_rows),
            limitation='Four familiar papers and agent-authored constructed labels; estimates are exploratory and do not prove human time savings, generalization, or superiority over Asta.')
    report={'retrieval':summary,'unscorable_missing_gold_titles':unscorable,'paired_mrr_differences':paired,'retrieval_rows':rows,'audit':audit_summary,'audit_rows':audit_rows}
    (ROOT/'metrics.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in report.items() if not k.endswith('_rows')},indent=2))

if __name__=='__main__':main()
