"""Read-only evaluation. Only this step reads worked answers."""
import json
import re
from collections import Counter
from statistics import median
from archive import DATA, rows
from compare_agents import ROOT, requests, retryable
from benchmark import allocation

# Secondary diagnostic: numbers explicitly requested in the worked rationales.
# Presence alone is not proof of a correct explanation.
SPOTS = {'case_05':[41.51,28.57],'case_06':[2.84],'case_08':[12.5],
         'case_21':[4.12,4.44],'case_25':[92],'case_27':[620,536,42],
         'case_28':[9.52],'case_34':[5.28,.71]}


def read(path):
    return json.loads(path.read_text())


def number_check(out):
    text = ' '.join([out['rationale']]+[r.get('reason','') for r in out['creative_recommendations_json']])
    numbers = {round(float(s),2) for s in re.findall(r'(?<![\w.])\d+(?:\.\d+)?',text.replace(',',''))}
    return set(SPOTS[out['case_id']])<=numbers


def design(out):
    return sorted((x['status'],x.get('comparison_id'),x.get('estimated_cost_usd'),x.get('fits_budget'))
                  for x in out['comparisons_json'])


def packet(r,result,variant,gold):
    attempt = result.get(variant,{})
    t = attempt.get('trace',{})
    out = t.get('decision')
    proposed = t.get('proposed_allocations',t.get('proposal',out['allocations_json'] if out else None))
    raw = allocation(dict(allocations_json=proposed)) if proposed is not None else None
    valid = bool(attempt.get('audit'))
    error = attempt.get('error','') if attempt else result.get('error','')
    if valid:
        status = 'pass'
    elif retryable({'error':error}):
        status = 'transport'
    elif 'Review failed twice' in error:
        status = 'review'
    elif out:
        status = 'audit'
    else:
        status = 'blocked'
    calls = []
    seconds = attempt.get('seconds',0)
    if variant!='A':
        start,end = attempt.get('call_range',(0,0))
        calls = result['calls'][:result.get('shared',len(result['calls']))]+result['calls'][start:end]
        seconds += result['seconds']-sum(result.get(k,{}).get('seconds',0) for k in 'BC')
    entry = dict(case=r['case_id'],agent=variant,status=status,error=error,raw=raw,valid=valid,
                 seconds=seconds,advice=bool(t.get('advisory')),calls=len(calls),
                 tokens=sum(sum(c.get(k) or 0 for k in ['input_tokens','output_tokens','reasoning_tokens']) for c in calls),
                 risk=len(t.get('advisory',{}).get('bayesian_pending',[])),
                 controls=len(t.get('advisory',{}).get('creative_controls',[])))
    if gold:
        exact = raw==allocation(gold)
        match = bool(valid and exact and out['unallocated_budget_usd']==float(gold['unallocated_budget_usd']))
        entry.update(proposal_match=exact,match=match,
                     design=bool(valid and design(out)==design(gold)),
                     creative=bool(valid and out['creative_recommendations_json']))
        if r['case_id'] in SPOTS:
            entry['spot'] = bool(valid and number_check(out))
            # Last available draft is retained even when its reviewer vetoed release.
            draft = t.get('draft',{})
            entry['draft_spot'] = number_check(out or dict(case_id=r['case_id'],
                rationale=draft.get('rationale',''),creative_recommendations_json=[{'reason':draft.get('hypothesis','')}]))
    return entry


def report(folder):
    answers = {x['case_id']:{k:json.loads(v) if k.endswith('_json') else v for k,v in x.items()}
               for x in rows(DATA/'sample_output.csv')}
    cases = {}
    for r in requests():
        cid = r['case_id']
        result = read(folder/(cid+'.json'))
        cases[cid] = {v:packet(r,result,v,answers.get(cid)) for v in 'ABC'}
    (folder/'summary.json').write_text(json.dumps(cases,indent=2))
    lines = ['# Matched agent comparison','',
        'A uses the current scored planner with frozen ratings and ridge regression. B uses Codex for restrictions, booking amounts and recommendations. C uses the same interpretation with exact optimization and advisory Bayesian and creative forecasts. Gemini inspects selected media and reviews B and C. Python computes the metrics for all three.',
        '', '## Worked examples','',
        'The 37 public examples are regression checks. A was developed using these examples. Worked answers enter only this scoring step. The stress set has no answer key.','',
        '| Approach | Exact proposals /37 | Passed local audit /37 | Passed and exact /37 | Required test structure /7 | Creative present /7 | Numeric spot checks /8 | Stress audit /10 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    by_agent = {v:[case[v] for case in cases.values()] for v in 'ABC'}
    for v,records in by_agent.items():
        samples = [x for x in records if 'match' in x]
        tests = [x for x in samples if answers[x['case']]['comparisons_json']]
        lines.append('| '+v+' | '+' | '.join(str(sum(x.get(k,False) for x in subset)) for k,subset in [
            ('proposal_match',samples),('valid',samples),('match',samples),('design',tests),('creative',tests),
            ('spot',samples),('valid',[x for x in records if 'match' not in x])])+' |')
    lines += ['', '### Before review','',
              '| Agent | Exact worked proposals blocked downstream | Draft numeric checks /8 |',
              '|---|---:|---:|']
    for v,records in by_agent.items():
        blocked = sum(x.get('proposal_match',False) and not x['valid'] for x in records)
        spots = sum(x.get('draft_spot',False) for x in records)
        lines.append(f'| {v} | {blocked} | {spots} |')
    lines += ['', 'Draft checks use the last available text even if release was blocked. An exact allocation can still have a flawed explanation. The reviewer sees the whole answer.',
              '', 'Exact proposals compare ad, scope and amount before review. A delivered match also requires the correct balance. Blocked results receive no credit. A has no live reviewer, while B and C must also pass Gemini review and the optimizer check. A review rejection can occur even on a correct allocation. These are end-to-end pipeline results.',
        '', 'Test structure checks proposed/completed status, comparison IDs and quoted price and affordability where supplied. The eight numeric checks look for explicit results in the rationale or creative reason for cases 05, 06, 08, 21, 25, 27, 28 and 34. They can miss equivalent wording and cannot certify semantics.',
        '', '## Reliability and resources','',
        '| Agent | Passed /47 | Review rejected | Audit rejected | Blocked before delivery | Transport | Calls | Tokens | Median seconds |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for v,records in by_agent.items():
        counts = Counter(x['status'] for x in records)
        lines.append('| '+v+' | '+' | '.join(str(counts[k]) for k in ('pass','review','audit','blocked','transport'))+
                     f" | {sum(x['calls'] for x in records)} | {sum(x['tokens'] for x in records):,} | {median(x['seconds'] for x in records):.1f} |")
    c = by_agent['C']
    lines += ['',f"C supplied {sum(x['risk'] for x in c)} pending-risk estimates and {sum(x['controls'] for x in c)} creative control forecasts to the writer. Forecasts never authorize spend.",
        '', 'Calls and tokens are logical totals, including cache hits and shared interpretation attributed to each live path. A reuses previously prepared catalog features. Timing is the last run with mixed cache hits, concurrent execution and shared preparation. It is not cold-start latency. See attempts for interrupted runs.',
        '', '## Case results','',
        'Exact and mismatch refer to worked allocations. For the ten scored cases, agreement measures only consistency with A. An asterisk marks an exact proposal that could not be delivered.','',
        '| Case | A | B | C |','|---|---|---|---|']
    for cid,group in cases.items():
        def cell(x):
            if not x['valid']:
                return x['status']+(' *' if x.get('proposal_match') else '')
            if 'match' in x:
                return 'exact' if x['match'] else 'mismatch'
            if x['agent']=='A':
                return 'pass'
            return 'same' if x['raw']==group['A']['raw'] else 'differs'
        lines.append('| '+cid+' | '+' | '.join(cell(x) for x in group.values())+' |')
    lines += ['', '## Numeric detail','',
              'Cells show presence of the requested numeric values in the latest draft and in the released plan.','',
              '| Request | Values | A | B | C |','|---|---|---|---|---|']
    for cid,targets in SPOTS.items():
        marks = [' / '.join('yes' if cases[cid][v][key] else 'no' for key in ('draft_spot','spot')) for v in 'ABC']
        lines.append('| '+cid+' | '+', '.join(map(str,targets))+' | '+' | '.join(marks)+' |')
    lines += ['', '## Diagnostics','']
    for cid,group in cases.items():
        for v,x in group.items():
            if x['error']:
                lines.append(f"- {cid} {v} — "+' '.join(x['error'].split())[:280])
    (folder/'report.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines[:25]))


if __name__=='__main__':
    report(ROOT/'run')
