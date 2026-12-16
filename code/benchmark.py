"""Paired hybrid vs baseline decision audit. Preserve each attempt, including failures."""
import argparse
import json
from datetime import datetime
from subprocess import TimeoutExpired
from archive import Archive, DATA, rows
from providers import Models, STATE
from main import plan, compact
from evaluation.main import review
from ai_run import usage

SUITE = {
    'case_236':'Video clearance and future opening test',
    'case_36':'Signed contribution by product',
    'case_189':'Pending revision of a quality floor',
    'case_75':'Still image and CTA clearance',
    'case_50':'Two markets plus priced experiment',
    'case_63':'Indivisible activation quotes',
    'case_82':'Shared budget and proposed creative change',
    'case_85':'Completed A/B with unresolved secondary result',
}


def allocation(record):
    return sorted((a['ad_variant_id'],a['scope']['scope_id'],a['allocation_usd'])
                  for a in record['allocations_json'])


def show(record):
    return ', '.join(f'{a} in {s} ${v:g}' for a,s,v in allocation(record)) or 'Hold all'


def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-calls',type=int,default=32)
    parser.add_argument('--offline',action='store_true')
    parser.add_argument('--case',action='append',choices=SUITE)
    args=parser.parse_args()
    archive=Archive()
    models=Models('hybrid',args.offline,args.max_calls)
    if not args.offline and not models.config['GEMINI_API_KEY']:
        parser.error('Configure GEMINI_API_KEY in .env')
    folder=STATE/'benchmark'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True)
    print(folder,flush=True)
    requests={r['case_id']:r for r in rows(DATA/'marketing_requests.csv')}
    summary=['# Paired decision benchmark','',
             'Agreement checks exact ad, scope, amount and balance. The baseline is not an answer key.',
             '', '| Case | Focus | Baseline | Hybrid | Review |','|---|---|---|---|---|']
    failed=0
    for cid in args.case or SUITE:
        r=requests[cid]
        base,_=plan(archive,r)
        print(cid,SUITE[cid],flush=True)
        start=len(models.calls)
        result=dict(request=r,baseline=base)
        try:
            out,t=plan(archive,r,models)
            result['trace']=t
            result['audit']=review(archive,r,t,out)
            same=allocation(out)==allocation(base) and out['unallocated_budget_usd']==base['unallocated_budget_usd']
            verdict='Agree' if same else 'Differ'
            display=show(out)
        except (ValueError,RuntimeError,KeyError,IndexError,TypeError,TimeoutExpired) as error:
            failed+=1
            verdict='Blocked'
            display='No verified decision'
            result['error']=str(error) if not isinstance(error,TimeoutExpired) else 'Timeout'
        result.update(verdict=verdict,calls=models.calls[start:])
        (folder/(cid+'.json')).write_text(compact(result),encoding='utf-8')
        summary.append(f'| {cid} | {SUITE[cid]} | {show(base)} | {display} | {verdict} |')
        print(verdict,result.get('error','')[:350],flush=True)
        (folder/'report.md').write_text('\n'.join(summary)+'\n',encoding='utf-8')
        (folder/'usage.md').write_text(usage(models),encoding='utf-8')
        if any(x in result.get('error','') for x in ('HTTP 429','HTTP 403','Call budget','Codex inference failed')):
            break
    return bool(failed)


if __name__=='__main__':
    raise SystemExit(run())
