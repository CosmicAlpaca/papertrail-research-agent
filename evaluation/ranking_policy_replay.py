"""Change only final ordering of frozen returned candidates; no new inference."""
import json
from pathlib import Path
import statistics
import re
from evaluation.metrics import score,canonical
from evaluation.december_metrics import interval
from server.ranking import order_results,intent_for

def main():
    root=Path(__file__).parent/'december';reports={}
    for group in ['diagnostic','extension']:
        source=root if group=='diagnostic' else root/'extension'
        protocol=json.loads((source/'protocol.json').read_text(encoding='utf8'))
        rows=[]
        for task in protocol['tasks']:
            path=source/'papertrail'/(task['id']+'.json')
            if not any(canonical(g) for g in task['gold_titles']) or not path.exists():continue
            run=json.loads(path.read_text(encoding='utf8'));papers=run['result'].get('papers',[])
            # Reproduce the frozen candidate heuristic, including its regression.
            plan=run['request']['plan'];question=plan['question'].casefold()
            explicit=re.search(r'\bwhich (?:research )?(?:paper|work|study|article)\b|\bfind (?:the|a specific) (?:paper|study|article)\b',question)
            candidate_plan={**plan,'intent':'known_item' if explicit else 'discovery'}
            reordered=order_results(papers,candidate_plan,run['result'].get('ablations',{}).get('single_semantic',[]))
            before=score([p['title'] for p in papers],task['gold_titles'])
            after=score([p['title'] for p in reordered],task['gold_titles'])
            rows.append({'task_id':task['id'],'intent':intent_for(candidate_plan),'before':before,'replay':after,
                'replay_top10':[p['title'] for p in reordered[:10]]})
        if rows:
            differences=[r['replay']['mrr_at_10']-r['before']['mrr_at_10'] for r in rows]
            reports[group]={'n':len(rows),'before_hits':sum(r['before']['hit_at_10'] for r in rows),'replay_hits':sum(r['replay']['hit_at_10'] for r in rows),
                'before_mrr':statistics.mean(r['before']['mrr_at_10'] for r in rows),'replay_mrr':statistics.mean(r['replay']['mrr_at_10'] for r in rows),
                'paired_mrr_difference':statistics.mean(differences),'bootstrap_95':interval(differences),'rows':rows}
    report={'method':'Replay of final retained 30-paper pools only. Existing metadata, assessments and candidate lists unchanged. This is not a new end-to-end run. Cannot restore candidates trimmed before final output. Policy frozen before extension outputs were inspected.','decision':'Reject automatic switching after extension regression. Final app keeps semantic anchoring only as an explicit user search-goal option.','groups':reports}
    (root/'ranking-policy-replay.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps({k:{a:b for a,b in v.items() if a!='rows'} for k,v in reports.items()},indent=2))

if __name__=='__main__':main()
