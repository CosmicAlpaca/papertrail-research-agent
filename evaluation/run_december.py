"""Run the frozen December protocol, preserving every first-run outcome."""
import json
import time
from pathlib import Path
import httpx
import argparse

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--extension',action='store_true');args=parser.parse_args()
    root=Path(__file__).parent/'december'
    if args.extension:root=root/'extension'
    out=root/'papertrail';out.mkdir(exist_ok=True)
    tasks=json.loads((root/'protocol.json').read_text(encoding='utf8'))['tasks']
    with httpx.Client(base_url='http://127.0.0.1:8010',timeout=160) as client:
        response=client.post('/api/workspaces',json={});response.raise_for_status()
        client.headers['Authorization']='Bearer '+response.json()['token']
        for task in tasks:
            path=out/(task['id']+'.json')
            if path.exists():continue
            start=time.monotonic()
            r=client.post('/api/plan',json={'question':task['question']});r.raise_for_status()
            plan=r.json();plan['mode']='diligent'
            r=client.post('/api/runs',json={'plan':plan});r.raise_for_status();id=r.json()['id']
            deadline=time.monotonic()+900
            while time.monotonic()<deadline:
                r=client.get('/api/runs/'+id);r.raise_for_status();row=r.json()
                if row['status'] in {'complete','failed'}:break
                time.sleep(3)
            else:row={'status':'timeout','request':{'plan':plan},'result':{},'events':[]}
            row.update(task_id=task['id'],elapsed_seconds=round(time.monotonic()-start,2))
            path.write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf8')
            print(task['id'],row['status'],row['elapsed_seconds'],flush=True)

if __name__=='__main__':main()
