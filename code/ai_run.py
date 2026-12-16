"""Model-enabled runs are isolated from the original submission by default."""
import argparse
import csv
import json
from pathlib import Path
import sys

from archive import Archive, DATA, rows
from main import plan, compact, HEADER
from providers import Models, STATE
from evaluation.main import review


def usage(models):
    fresh = [c for c in models.calls if not c['cached']]
    lines = ['# Model usage', '',f'{len(fresh)} fresh responses, {len(models.calls)-len(fresh)} cache hits.',
             'Cached token counts describe original generation and are excluded from fresh usage.',
             'Billing depends on subscription and project tier. Monetary cost unavailable from responses.',
             '', '| Provider | Model | Stage | Cache | Input | Output | Reasoning if separately reported |',
             '|---|---|---|---|---:|---:|---:|']
    for x in models.calls:
        lines.append('| '+' | '.join(str(x.get(k,'unknown')) for k in (
            'provider','model','task','cached','input_tokens','output_tokens','reasoning_tokens'))+' |')
    for key in ('input_tokens','output_tokens','reasoning_tokens'):
        count=sum(x.get(key) or 0 for x in fresh)
        lines.append(f"\nReported fresh {key} = {count}")
    return '\n'.join(lines)+'\n'


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=['hybrid','codex','gemini'],default='hybrid')
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument('--case',action='append',help='repeat to run several cases')
    which.add_argument('--all',action='store_true')
    which.add_argument('--request',type=Path,help='one JSON request with existing archive IDs')
    parser.add_argument('--question',help='replace one case question, keeping its dated structured fields')
    parser.add_argument('--offline',action='store_true')
    parser.add_argument('--max-calls',type=int,default=12)
    args = parser.parse_args()
    models = Models(args.mode,args.offline,args.max_calls)
    if not args.offline and args.mode!='codex' and not models.config['GEMINI_API_KEY']:
        parser.error('Set GEMINI_API_KEY in .env or use --mode codex')
    requests = rows(DATA/'marketing_requests.csv')
    if args.request:
        requests = [json.loads(args.request.read_text(encoding='utf-8'))]
    if args.case:
        requests = [r for r in requests if r['case_id'] in args.case]
        if len(requests)!=len(set(args.case)):
            parser.error('Unknown case ID')
    if args.question:
        if not args.case or len(requests)!=1:
            parser.error('--question requires one --case')
        requests[0]['question']=args.question
    archive = Archive()
    for r in requests:
        if not r.get('question','').strip() or r.get('case_id') not in archive.cases:
            parser.error('Provide a question and an existing case ID')
        if r.get('campaign_id') not in archive.briefs:
            parser.error('Provide a known campaign ID')
        if not any(d['ad']['campaign_id']==r['campaign_id'] and d['scope']['eligible']
                   for d in archive.retrieve(r)['deliveries']):
            parser.error('No eligible archived evidence for this campaign and cutoff')
    name = 'all' if args.all else ('custom' if args.request or args.question else 'preview')
    if args.offline:
        name += '-replay'
    folder = STATE/'runs'/args.mode/name
    folder.mkdir(parents=True,exist_ok=True)
    verdicts = []
    try:
        with (folder/'partial.csv').open('w',encoding='utf-8',newline='') as f, (
                folder/'partial.jsonl').open('w',encoding='utf-8') as log:
            writer = csv.DictWriter(f,fieldnames=HEADER,lineterminator='\n')
            writer.writeheader()
            for r in requests:
                print(r['case_id'],flush=True)
                start = len(models.calls)
                out,t = plan(archive,r,models)
                t['model_calls']=models.calls[start:]
                verdict = review(archive,r,t,out)
                verdicts.append(f"- {r['case_id']} PASS — {verdict}")
                writer.writerow({k:compact(v) if k.endswith('_json') else v for k,v in out.items()})
                log.write(compact(t)+'\n')
                if not args.all:
                    print(out['rationale'])
                    print(compact(out['allocations_json']))
                    for estimate in t['audit_forecasts']:
                        print('Advisory audit forecast', estimate['delivery_id'], estimate['status'])
                        if estimate['status']=='estimated':
                            lo,hi = estimate['interval_95_pct']
                            print(f"Expected {estimate['expected_pct']:.2f}% (pooled {estimate['pooled_pct']:.2f}%), "
                                  f"95% prediction interval {lo:.2f}% to {hi:.2f}%, "
                                  f"chance of meeting limit {estimate['probability_meeting_limit']:.1%} "
                                  f"from {estimate['history_count']} reports.")
        (folder/'partial.csv').replace(folder/'output.csv')
        (folder/'partial.jsonl').replace(folder/'traces.jsonl')
        (folder/'evaluation.md').write_text('\n'.join(verdicts)+'\n')
        print(f'{len(verdicts)} passed. Results in {folder}')
    finally:
        (folder/'last_attempt_usage.md').write_text(usage(models))
    (folder/'usage_report.md').write_text(usage(models))


if __name__=='__main__':
    try:
        run()
    except (ValueError,RuntimeError) as error:
        sys.exit(str(error))
