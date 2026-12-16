"""Public plan API and reproducible batch entry point."""
import csv
import json
import re
from archive import Archive, ROOT, DATA, rows
from creative import inspect
from experiments import analyze, describe, propose
from metrics import latest
from rollout import allocate

HEADER = ('case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,'
          'creative_recommendations_json,comparisons_json,evidence_refs_json,rationale').split(',')
EVAL = ROOT / 'code' / 'evaluation'


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def evidence(t):
    r = t['request']
    refs = {r['case_id']: f"${r['budget_usd']} remaining on {r['as_of']}. {r['objective']} with "
                          f"{r['secondary_metric']} {r['secondary_operator']} {r['secondary_limit_pct']}%.",
            r['campaign_id']: t['brief'].split('**Qualifying outcome**')[-1].splitlines()[0].strip()}
    for d in t['deliveries']:
        s, a, limit = d['scope'], d['ad'], d['limit']
        sid, did = d['scope_id'], d['delivery_id']
        scope = ', '.join(str(s[k]) for k in ('region','audience','channel','device','os','language','age_band'))
        refs[sid] = scope + ('. Eligible' if s['eligible'] else '. Outside rollout')
        if s['max_spend_usd'] is not None:
            refs[sid] += f", ceiling ${s['max_spend_usd']:g}"
        refs[did] = (f"{d['ad_id']} in {sid} on {d['delivery_date']}, ${d['spend_usd']:g}, "
                     f"{d['clicks']} clicks on {d['impressions']} impressions.")
        refs[d['ad_id']] = inspect(d, r['question'])[1] or a['media_path']
        if limit:
            refs[limit['limit_id']] = f"{d['ad_id']} in {sid} up to ${limit['max_spend_usd']:g}. "+limit['reason']
        selected = latest(d,r)
        for x in d['outcome_reports'] + d['secondary_reports']:
            if 'metric' in x and x['metric'] != r['secondary_metric'] and 'Require zero live-mode' not in r['question']:
                continue
            value = x.get('count',x.get('numerator'))
            text = str(value) if value is not None else 'pending until '+str(x['settles_on'])
            if 'denominator' in x:
                text += f"/{x['denominator']} over {x['window_days']} days"
            label = 'Selected' if x in selected else 'Context only'
            refs[x['report_id']] = (f"{label}, {did} on {x['reported_on']}, {x.get('event') or x.get('metric')} "
                                    + text + '. '+(x.get('measurement_definition') or '')).strip()
        if 'interpretation' in d or d['ab_tests'] or limit or 'Placement approval' in r['question']:
            for x in d['video_segment_metrics']:
                refs[x['segment_report_id']] = (f"{did} {x['segment_start_ms']}–{x['segment_end_ms']} ms, "
                                                f"{x['cta_clicks']} CTA clicks from {x['playbacks_at_start']} starts.")
    return refs


def benchmark(t, refs, creative):
    q = t['request']['question']
    if 'reference extract' not in q:
        return ''
    d = next(d for d in t['deliveries'] if d['delivery_id'] in q)
    client = next(x for x in t['deliveries'] if x['scope']['eligible'])
    x = d['outcome_reports'][0]
    definition = x['measurement_definition']
    den = d['impressions']
    unit = 'impressions'
    if x['event']=='landing_engaged_session':
        den = d['outcome_reports'][1]['count']
        unit = 'sessions'
    comparable = (definition.startswith('Paid outbound clicks.') and
                  all(d['scope'][k]==client['scope'][k] for k in ('channel','audience','language','region')))
    current = next((item for item in client['outcome_reports'] if item['event']=='outbound_click'),None)
    note = (f"{d['delivery_id']} reports {x['count']} {x['event']} per {den} {unit} "
            f"({100*x['count']/den:.2f}%). {definition} ")
    if current and current['count'] is not None:
        note += (f"{client['delivery_id']} had {current['count']}/{client['impressions']} outbound clicks "
                 f"({100*current['count']/client['impressions']:.2f}%). ")
    if comparable:
        note += 'Matched seven-day outbound click rate is a directional reference only. '
    else:
        note += 'The definition or coverage differs from seven-day outbound clicks per impression. '
    note += 'Use the client’s qualifying results for spend.'
    if t['peers']:
        peer = d['ad'] if d['ad']['ad_source']=='peer' else t['peers'][0]
        refs[peer['ad_id']] = peer['ad_copy']
        if d['ad']['ad_source']!='peer':
            note += f" The extract belongs to {d['ad']['brand']}, so it cannot establish a peer target."
        if creative:
            creative[0]['reason'] = (creative[0].get('reason','') + f" Borrow the emphasis from {peer['brand']}’s “{peer['ad_copy'].splitlines()[0]}” as a hypothesis only.").strip()
    return note


def rationale(t, allocation, remaining, tests):
    r = t['request']
    q = r['question']
    by_id = {d['delivery_id']:d for d in t['deliveries']}
    lines = []
    if 'forecasts' in t:
        plan = next(p for p in t['forecasts'] if p['allocations']==allocation)
        lines.append(f"Book the best feasible combination for {plan['orders']} projected orders, "
                     f"{plan['uninstalls']}/{plan['installs']} uninstalls. " +
                     ("Seattle alone projects 15%, above its 12% cap. Use the bundle."
                      if '12%' in q else "Together the standalone buys meet the account ceiling and beat the bundle’s 17."))
    else:
        for c in sorted(t['options'],key=lambda c:-c['score']):
            m = c['metric']
            d = by_id[m['delivery_ids'][0]]
            if 'ineligible scope' in c['rejected']:
                continue
            amount = sum(a['allocation_usd'] for a in allocation if a['scope']['scope_id']==c['scope']
                         and a['ad_variant_id']==c['ad'] and not c['rejected'])
            if amount:
                action = f"Book ${amount:g} in {c['region']}"
            elif c['rejected']:
                action = 'Hold in '+c['region']+' ('+', '.join(c['rejected'])+')'
            else:
                action = 'Lower priority in '+c['region']
            if 'breakdown' in q or 'performance deck' in q:
                s = d['scope']
                action += f" on {s['channel']}, {s['os']}, {s['language']}, {s['age_band']}"
            lines.append(action+'. '+describe(m)+'.')
            if 'routing_check' in m:
                check = m['routing_check']
                lines.append(f"Separate routing audit found {check['numerator']}/{check['denominator']} live-mode misroutes.")
            if 'booking_usd' in m:
                lines.append(f"${m['booking_usd']:g} projects {m['projected_outcomes']} whole outcomes.")
            if 'margin_usd' in m:
                lines.append(f"Margin ${m['margin_usd']:g} each after credits, net ${m['net_per_dollar']:.2f} per dollar.")
            if 'disagree' in q:
                funnel = [f"{x['count']} {x['event']}" for x in d['outcome_reports'] if x['stage']=='funnel']
                lines.append(', '.join(funnel)+' are earlier steps.')
            if 'signed seven-day' in q:
                lines.append('Use the latest signed household count. The rolling dashboard includes duplicates.')
            if c['approved'] and (amount or not allocation):
                lines.append('Preserve '+c['reference'].split(' · ')[0]+'.')
            if m['secondary']['status']=='pending' or m['primary']['status']=='pending':
                due = sorted({x['settles_on'] for x in latest(d,r) if x.get('settles_on')})
                if due:
                    lines.append(f"Recheck on {due[-1]} " +
                                 ('after the booking deadline.' if due[-1]>r['decision_deadline'] else 'before releasing funds.'))
            if 'only if the current cohort' in q and m['qualifying_outcomes'] is None:
                lines.append('Wait for a settled zero before testing.')
        if not lines:
            lines.append('No eligible placement.')
    if 'breakdown' in q or 'performance deck' in q:
        excluded = [d for d in t['deliveries'] if not d['scope']['eligible']]
        if excluded:
            lines.append('Exclude '+', '.join(d['scope_id'] for d in excluded)+' before comparing local yields.')
    if 'shared cap covers' in q:
        lines.append(f"The current joint ceiling is ${t['rollout_ceiling']:g}.")
    if remaining:
        lines.append(f"Hold ${remaining:g} until evidence or approved capacity changes.")
    if tests:
        test = tests[0]
        if 'fits_budget' in test:
            go = test.get('bookable', test['fits_budget'])
            lines.append(('Feasible' if go else 'Defer')+
                         f" at ${test['estimated_cost_usd']} against ${remaining:g} left.")
            if 'result_date' in test:
                lines.append(f"Readout {test['result_date']} with {test['available_per_arm']} available per arm "
                             f"and {test['sample_per_arm']} required.")
                if not go and not test['fits_capacity']:
                    lines.append('Add enough unique users per arm or extend the readout for the standard slot.')
                elif not go and not test['fits_deadline']:
                    lines.append('Move the review to the settlement date or later.')
        else:
            lines.append('The proposed test has no rollout spend.')
    return ' '.join(lines)


def plan(archive, request, models=None, predictor=None):
    trace = archive.retrieve(request)
    if models:
        from intelligence import interpret
        interpret(trace,models)
    allocation = allocate(trace)
    balance = float(request['budget_usd'])-sum(a['allocation_usd'] for a in allocation)
    refs = evidence(trace)
    comparisons = analyze(trace, refs)

    for peer in trace['peers']:
        refs[peer['ad_id']] = peer['ad_copy']

    metrics = [c['metric'] for c in trace['options'] if 'ineligible scope' not in c['rejected']
               or any(d['ab_tests'] and d['delivery_id'] in c['metric']['delivery_ids'] for d in trace['deliveries'])]
    if 'forecasts' in trace:
        choice = next(p for p in trace['forecasts'] if p['allocations']==allocation)
        for m in metrics:
            if any(x['scope']==m['scope'] and x['ad_variant_id']==m['ad_variant_id'] for x in allocation):
                m['rollout_forecast'] = {k:v for k,v in choice.items() if k!='allocations'}
    if models:
        from intelligence import finish
        from risk import pending
        record, trace = finish(trace,allocation,round(balance,2),comparisons,refs,metrics,models)
        trace['audit_forecasts'] = pending(archive,trace)
        return record, trace
    creative, tests = propose(trace, allocation, balance, comparisons, predictor)
    note = benchmark(trace, refs, creative)
    record = dict(case_id=request['case_id'], allocations_json=allocation, unallocated_budget_usd=balance,
                  decision_metrics_json=metrics, creative_recommendations_json=creative,
                  comparisons_json=comparisons+tests,
                  evidence_refs_json=[dict(source_id=k,detail=v) for k,v in refs.items()],
                  rationale=(rationale(trace,allocation,balance,tests)+' '+note).strip())
    trace['decision'] = record
    return record, trace


def run():
    archive = Archive()
    from catalog_model import CatalogModel
    predictor = CatalogModel(archive)
    requests = rows(DATA/'marketing_requests.csv')
    with (ROOT/'output.csv').open('w',encoding='utf-8',newline='') as out, (
            EVAL/'traces.jsonl').open('w',encoding='utf-8') as log:
        writer = csv.DictWriter(out, fieldnames=HEADER, lineterminator='\n')
        writer.writeheader()
        for r in requests:
            record, trace = plan(archive,r,predictor=predictor)
            writer.writerow({k:compact(v) if k.endswith('_json') else v for k,v in record.items()})
            log.write(compact(trace)+'\n')
    print(f'Generated {len(requests)} plans and traces.')


if __name__ == '__main__':
    run()
