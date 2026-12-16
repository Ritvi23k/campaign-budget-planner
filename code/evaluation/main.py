"""Offline audit of the CSV, retrieved evidence, decision path and rollout."""
import csv
import json
import re
import sys
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archive import Archive, DATA, ROOT, rows
from main import EVAL, HEADER, compact
from metrics import latest
from rollout import shared_cap


def check(condition, message):
    if not condition:
        raise ValueError(message)


def decode(record):
    for key in HEADER:
        check(record.get(key), 'missing '+key)
        if key.endswith('_json'):
            value = json.loads(record[key])
            check(isinstance(value,list) and all(isinstance(x,dict) for x in value), key+' shape')
            check(compact(value)==record[key], 'noncompact JSON')
            record[key] = value
    record['unallocated_budget_usd'] = float(record['unallocated_budget_usd'])
    return record


def audit_metric(m, evidence, r, cited):
    group = [evidence[x] for x in m['delivery_ids']]
    check(all(x['ad_id']==m['ad_variant_id'] and x['scope_id']==m['scope']['scope_id'] for x in group),
          'metric crossed scopes')
    reports = [latest(d,r) for d in group]
    for pair in reports:
        check(all(x['report_id'] in cited for x in pair if x), 'missing report citation')
    counts = [x.get('count') for x,y in reports]
    spend = sum(Decimal(str(x['spend_usd'])) for x in group)
    count = None if None in counts else sum(counts)
    check(m['spend_usd']==float(spend) and m['qualifying_outcomes']==count, 'outcome aggregation')
    z,p = m['secondary'],m['primary']
    check(z['name']==r['secondary_metric'] and z['operator']==r['secondary_operator']
          and z['limit']==float(r['secondary_limit_pct']) and p['name']==r['objective'], 'objective mismatch')
    for field in ('numerator','denominator'):
        values = [y.get(field) for x,y in reports]
        check(z[field]==(None if None in values else sum(values)), 'secondary counts')
    if z['numerator'] is not None and z['denominator']:
        pct = 100*z['numerator']/z['denominator']
        ok = pct<=z['limit'] if z['operator']=='<=' else pct>=z['limit']
        check(round(pct,2)==z['value'] and ok==z['meets_limit'], 'secondary arithmetic')
    elif 'worst_case_pct' in z:
        known = int(re.search(r'records (\d+) misroutes',r['question'])[1])
        check(z['value'] is None and z['worst_case_pct']==known+2 and z['meets_limit']==(known+2<=2),
              'partial adjudication bounds')
    else:
        check(z['value'] is None and z['meets_limit'] is None, 'unknown treated as zero')
    if count is None:
        check(p['value'] is None, 'pending outcome used')
        return
    if 'booking_usd' in m:
        price = Decimal(str(group[0]['limit']['max_spend_usd']))
        count = int(price*count/spend)
        check(m['projected_outcomes']==count and p['status']=='projected','forecast')
        spend = price
    if p['name']=='cost_per_outcome':
        expected = round(float(spend/count),2) if count else None
    elif p['name']=='net_value':
        margin = Decimal(str(m['margin_usd']))
        expected = float(count*margin-spend)
    else:
        expected = count
    check(expected==p['value'], 'primary arithmetic')


def review(archive, r, t, out):
    check(t['decision']==out,'writer differs from trace')
    fresh = archive.retrieve(r)
    raw = dict(t, deliveries=[{k:v for k,v in d.items() if k!='interpretation'} for d in t['deliveries']])
    check(all(fresh[k]==raw[k] for k in fresh), 'retrieval differs from release')
    ds = {d['delivery_id']:d for d in t['deliveries']}
    cited = {x['source_id'] for x in out['evidence_refs_json'] if x['detail']}
    check({r['case_id'],r['campaign_id']}<=cited,'missing request or brief')
    sources = {r['case_id'],r['campaign_id']} | {a['ad_id'] for a in t['peers']}
    comparisons = {}
    for did,d in ds.items():
        check(d['delivery_date']<=r['as_of'], 'future delivery')
        required = {did,d['ad_id'],d['scope_id']}
        if d['limit']:
            required.add(d['limit']['limit_id'])
            check(max(d['limit']['reported_on'],d['limit']['effective_on'])<=r['as_of'],'future cap')
        check(required<=cited,'missing delivery, scope, ad or limit')
        sources.update(required)
        for table,field in [('outcome_reports','report_id'),('secondary_reports','report_id'),
                            ('ab_tests','comparison_id'),('video_segment_metrics','segment_report_id')]:
            for x in d[table]:
                check(x['reported_on']<=r['as_of'],'future report')
                sources.add(x[field])
                if table=='ab_tests':
                    comparisons.setdefault(x[field],set()).add(x['arm_id'])
    check(cited<=sources, 'unknown source')
    for m in out['decision_metrics_json']:
        audit_metric(m,ds,r,cited)
    for item in out['creative_recommendations_json']:
        check(item['reference'] and item['proposed_change'] and
              (item['ad_variant_id'] is None or item['ad_variant_id'] in cited), 'creative grounding')
    spent = Counter()
    balance = out['unallocated_budget_usd']
    allocations = out['allocations_json']
    for a in allocations:
        sid,aid,usd = a['scope']['scope_id'],a['ad_variant_id'],a['allocation_usd']
        options = [c for c in t['options'] if c['scope']==sid and c['ad']==aid and not c['rejected']]
        check(len(options)==1,'unapproved variant')
        option = options[0]
        m = option['metric']
        check(m in out['decision_metrics_json'] and m['secondary']['meets_limit'] and
              m['qualifying_outcomes'] and option['approved'] is not False, 'unsupported funding')
        d = ds[m['delivery_ids'][0]]
        check(d['scope']['eligible'] and d['scope']['case_id']==r['case_id'] and
              d['ad']['ad_source']=='campaign' and d['ad']['campaign_id']==r['campaign_id'],'scope')
        check(0<usd<=d['limit'].get('max_spend_usd',float(r['budget_usd'])), 'ad ceiling')
        if 'booking_usd' in m:
            check(len(allocations)==1 and usd==m['booking_usd'] and m['primary']['value']>0,'indivisibility')
        spent[sid]+=usd
        cap = d['scope']['max_spend_usd']
        check(cap is None or spent[sid]<=cap,'scope ceiling')
    total = sum(spent.values())
    check(balance>=0 and total+balance==float(r['budget_usd']) and total<=shared_cap(r),'budget')
    if 'forecasts' in t:
        best = max((plan for plan in t['forecasts'] if plan['feasible']),key=lambda x:x['orders'])
        check(best['allocations']==allocations,'forecast choice')
    elif 'specification' in t:
        from intelligence import validate_rules,sources as rule_sources
        validate_rules(t['specification'],rule_sources(t),set(ds))
        check(t['reviews'][-1]['review']['approved'],'semantic review')
        for rule in t['specification']['rules']:
            affected = {(ds[i]['ad_id'],ds[i]['scope_id']) for i in rule['delivery_ids']}
            selected = [a for a in allocations if (a['ad_variant_id'],a['scope']['scope_id']) in affected]
            if rule['kind']=='cap':
                check(round(sum(a['allocation_usd'] for a in selected),2)<=rule['value'],'shared limit')
            if rule['kind'] in ('exclude','unresolved','no_pool'):
                check(not selected,'restricted inventory')
        from optimizer import optimize
        check(allocations==optimize(t),'optimization mismatch')
    else:
        # Verify there is no feasible one-dollar improvement or better whole booking.
        rates = {(x['scope']['scope_id'],x['ad_variant_id']):x['allocation_usd'] for x in allocations}
        check(len(rates)==len(allocations),'duplicate placement')
        eligible = [c for c in t['options'] if not c['rejected']]
        for c in eligible:
            sid = c['scope']
            if rates.get((sid,c['ad']),0)>=c['cap']:
                continue
            full = spent[sid]==archive.scopes[sid]['max_spend_usd']
            check(full or total==shared_cap(r) or 'booking_usd' in c['metric'],'unexplained hold')
            for other in eligible:
                if (other['scope'],other['ad']) in rates and (not full or other['scope']==sid):
                    check(other['score']>=c['score'],'better feasible placement')
    for test in out['comparisons_json']:
        check(all(test[k] and all(isinstance(x,str) and x for x in test[k])
                  for k in ('arms','held_fixed','varied')), 'incomplete design')
        if test['status']=='analyzed':
            cid=test['comparison_id']
            check(cid in cited and set(test['arms'])==comparisons.pop(cid),'wrong comparison')
            for did,d in ds.items():
                if d['ab_tests']:
                    check(did in test['finding'],'missing arm delivery')
        else:
            check(test['status']=='proposed' and test['comparison_id'] is None and
                  r['secondary_metric'] in test['decision_rule'] and r['success_event'] in test['decision_rule'],
                  'test rule')
            if 'fits_budget' in test:
                check(test['available_for_test_usd']==balance and
                      test['fits_budget']==(test['estimated_cost_usd']<=balance),'test cost')
            if 'fits_deadline' in test:
                ready = date.fromisoformat(test['start_date'])+timedelta(days=test['delivery_days']+test['reporting_days'])
                check(str(ready)==test['result_date'] and test['fits_deadline']==(str(ready)<=test['deadline']),'readout date')
    check(not comparisons,'missing comparison')
    return (f"{len(ds)} deliveries by {r['as_of']}, {len(out['decision_metrics_json'])} metric pairs checked, "
            f"{len(out['comparisons_json'])} comparisons reviewed. ${total:g} funded, ${balance:g} held.")


def audit_controls(archive,t,out,predictor):
    forecast = t.get('test_control')
    if not forecast:
        check('test_candidates' not in t,'missing control')
        return
    check(any(test['status']=='proposed' and test['arms'][0]==forecast['ad']+' unchanged'
              for test in out['comparisons_json']),'forecast control mismatch')
    rec = next((x for x in out['creative_recommendations_json'] if x['ad_variant_id']==forecast['ad']),{})
    check(f"{forecast['expected']:.2f} per 1,000" in rec.get('reason',''),'forecast absent from recommendation')
    candidates = t.get('test_candidates',[forecast])
    if 'test_candidates' in t:
        check('draft creative question' in t['request']['question'] and
              'shared cap covers' not in t['request']['question'],'restricted control choice')
        check(forecast==max(candidates,key=lambda x:x['expected']-x['observed'])
              and forecast['expected']>forecast['observed']
              and all(forecast['observed']<x['observed'] for x in candidates if x!=forecast),'control selection')
    for f in candidates:
        check(any(a['scope']['scope_id']==f['scope'] and a['ad_variant_id']==f['ad']
                  for a in out['allocations_json']),'test forecast outside rollout')
        option = next((c for c in t['options'] if c['ad']==f['ad'] and c['scope']==f['scope']
                       and not c['rejected']),None)
        check(option and predictor.control(option)==f,'forecast replay mismatch')
        check(f['before']<=archive.deliveries[f['delivery']]['delivery_date']<=t['request']['as_of'],
              'forecast cutoff')
        check(all(predictor.publication[rid]<f['before'] for rid in f['reports']),'future training report')


def usage_report(count):
    from catalog_model import MODEL_DATA
    usage = json.loads(MODEL_DATA.read_text())['usage']
    lines = ['# Scored-run model usage','',
             f'The {count} plans used local ridge regression and frozen catalog features. '
             'Replaying the CSV made 0 remote calls and used 0 new tokens, costing $0.00 total and per request.',
             '', '## Feature generation attributed to this run','',
             'The following totals count the original annotation calls once, including features reused across requests.',
             '', '| Provider | Model | Calls | Input tokens | Output including reasoning | Total tokens | Estimated API cost |',
             '|---|---|---:|---:|---:|---:|---:|']
    calls = inputs = outputs = 0
    cost = 0.
    for provider,u in usage.items():
        i,o = u['input_tokens'],u['output_tokens']+u['reasoning_tokens']
        calls += u['calls']
        inputs += i
        outputs += o
        models = ', '.join(u['models'])
        price = 'Subscription'
        if provider=='gemini':
            cost = (.25*i+1.5*o)/1e6
            price = f'${cost:.5f}'
        lines.append(f"| {provider} | {models} | {u['calls']} | {i} | {o} | {i+o} | {price} |")
    lines += [f'| Total | Both | {calls} | {inputs} | {outputs} | {inputs+outputs} | ${cost:.5f} |','',
              f'Amortized across {count} requests, {(inputs+outputs)/count:.2f} tokens and ${cost/count:.7f} per request.',
              'The estimate uses [Gemini 3.1 Flash-Lite standard pricing](https://aistudio.google.com/docs/pricing#gemini-3.1-flash-lite) '
              'of $0.25 per million image/text input tokens and $1.50 per million output tokens. Actual billing depends on tier. '
              'ChatGPT-authenticated Codex did not expose a resolved model identifier or dollar charge. '
              'No separate API cost is assumed for that subscription. Local compute, subscription fees and the earlier pilot are excluded.']
    return '\n'.join(lines)+'\n'


def evaluate():
    from catalog_model import CatalogModel
    archive = Archive()
    predictor = CatalogModel(archive)
    predictor.publication = {x['report_id']:x['reported_on'] for reports in archive.tables['outcome_reports'].values()
                             for x in reports}
    requests = rows(DATA/'marketing_requests.csv')
    output = rows(ROOT/'output.csv')
    with (EVAL/'traces.jsonl').open(encoding='utf-8') as stream:
        traces = [json.loads(line) for line in stream]
    check(list(output[0])==HEADER and b'\r' not in (ROOT/'output.csv').read_bytes(),'CSV header or line endings')
    check(len(output)==len(requests)==len(traces)==500 and
          [o['case_id'] for o in output]==[r['case_id'] for r in requests] and
          len(set(o['case_id'] for o in output))==500, 'coverage')
    verdicts = []
    errors = 0
    for r,t,row in zip(requests,traces,output):
        try:
            verdict = 'PASS | '+review(archive,r,t,decode(row))
            audit_controls(archive,t,row,predictor)
            if 'test_control' in t:
                verdict += ' Replayed the creative control forecast and checked training dates.'
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            errors+=1
            verdict = 'FAIL | '+str(exc)
        verdicts.append(f"| {r['case_id']} | {verdict} |")
    report = f"""# Full-run audit

{len(requests)-errors} of {len(requests)} passed the local checks. These checks cover retrieval,
cutoffs, source IDs, metric arithmetic, eligibility, spend, comparison coverage and test feasibility.
Snapshot selection and creative annotations are shared with the planner. The audit cannot independently
verify visual interpretation, causal claims or writing quality.

| Case | Verdict | Evidence and decision |
|---|---|---|
"""
    (EVAL/'evaluation.md').write_text(report+'\n'.join(verdicts)+'\n',encoding='utf-8')
    (EVAL/'usage_report.md').write_text(usage_report(len(requests)),encoding='utf-8')
    print(f'{len(requests)-errors} passed, {errors} failed')
    return errors


if __name__=='__main__':
    sys.exit(bool(evaluate()))
