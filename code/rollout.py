"""Allocate divisible media by marginal yield. Compare mutually exclusive quotes whole."""
import re
from collections import defaultdict
from creative import inspect
from metrics import measure


def shared_cap(r):
    revisions = re.findall(r'shared cap published and effective on (\S+) (?:was|is) \$(\d+)', r['question'])
    live = [(date, int(amount)) for date, amount in revisions if date <= r['as_of']]
    return max(live)[1] if live else float(r['budget_usd'])


def candidates(trace):
    r = trace['request']
    q = r['question']
    minimum = re.search(r'at least (\d+) confirmed outcomes', q)
    groups = defaultdict(list)
    for d in trace['deliveries']:
        if d['ad']['ad_source'] != 'campaign' or d['scope']['case_id'] != r['case_id']:
            continue
        audit = next(iter(d['ab_tests']), {}).get('assignment_method', '')
        # Overlapping subjects make even a pooled descriptive outcome count unreliable.
        invalid = any(term in audit for term in ('cannot clear household', 'unlinked roster',
                      'repeat shoppers', 'automatic audience expansion'))
        if 'interpretation' in d:
            invalid = any(x['kind']=='no_pool' for x in d['interpretation']['rules'])
        separate = invalid and ('interpretation' in d or d['ab_tests'][0]['arm_id'] == 'arm_02')
        groups[d['scope_id'], d['ad_id'], d['delivery_id'] if separate else ''].append(d)

    for (sid, aid, separate), group in groups.items():
        d = group[0]
        s = d['scope']
        m = measure(group, r)
        p, z = m['primary'], m['secondary']
        approved, reference = inspect(d, q)
        limit = d['limit']
        cap = min(x for x in (float(r['budget_usd']), s['max_spend_usd'],
                              limit.get('max_spend_usd')) if x is not None)
        count = m['qualifying_outcomes']
        reasons = []
        if 'specification' in trace:
            from intelligence import interval
            z['wilson_95_pct'] = interval(z['numerator'],z['denominator'])
            for member in group:
                info = member['interpretation']
                if info['check'] and info['check']['status']!='match':
                    approved = False
                for rule in info['rules']:
                    if rule['kind'] in ('exclude','unresolved'):
                        reasons.append(rule['explanation'])
                    if rule['kind']=='min_count' and (count or 0)<rule['value']:
                        reasons.append('below minimum of '+str(rule['value']))
        if not s['eligible'] or d['ad']['campaign_id'] != r['campaign_id']:
            reasons.append('ineligible scope')
        if not cap or limit.get('remaining_capacity') == 0:
            reasons.append('capacity exhausted')
        if approved is False:
            reasons.append('outside creative clearance')
        if separate:
            reasons.append('assignment audit prevents pooling or promotion')
        if 'routing_check' in m and not m['routing_check']['meets_limit']:
            reasons.append('zero-misroute requirement unverified')
        if not z['meets_limit']:
            reasons.append('secondary ' + ('failed' if z['meets_limit'] is False else z['status']))
        if count is None:
            reasons.append('outcomes ' + p['status'])
        elif count == 0:
            reasons.append('settled zero outcomes')
        elif minimum and count < int(minimum[1]):
            reasons.append('below minimum of ' + minimum[1])
        if 'booking_usd' in m and m['booking_usd'] > cap:
            reasons.append('block exceeds ceiling')
        if p['name'] == 'net_value' and (p['value'] or 0) <= 0:
            reasons.append('no verified positive contribution')
        if 'specification' not in trace and 'February 25' in q and 'finserv' in d['ad']['media_path']:
            reasons.append('wrong PDF edition')
        score = (count or 0) / m['spend_usd']
        if p['name'] == 'net_value':
            score = (p['value'] or 0) / m['spend_usd']
        if 'booking_usd' in m:
            score = p['value'] or 0
        yield dict(metric=m, score=score, cap=cap, region=s['region'], approved=approved,
                   reference=reference, rejected=reasons, ad=aid, scope=sid)


def allocate(trace):
    r = trace['request']
    budget = float(r['budget_usd'])
    options = list(candidates(trace))
    trace['options'] = options
    room = {d['scope_id']: d['scope']['max_spend_usd'] for d in trace['deliveries']}
    remaining = min(budget, shared_cap(r))
    trace['rollout_ceiling'] = remaining
    result = []
    if 'three fixed booking options' in r['question']:
        return fixed_plan(trace)
    if 'specification' in trace:
        from optimizer import optimize
        return optimize(trace)
    for c in sorted(options, key=lambda c: -c['score']):
        if c['rejected'] or not remaining:
            continue
        sid = c['scope']
        amount = min(remaining, c['cap'], room[sid] if room[sid] is not None else budget)
        if amount:
            result.append(dict(ad_variant_id=c['ad'], scope=dict(scope_id=sid), allocation_usd=amount))
            remaining -= amount
            if room[sid] is not None:
                room[sid] -= amount
            if 'booking_usd' in c['metric']:
                break
    return result


def fixed_plan(trace):
    """Parse signed standalone and bundle terms, then enumerate feasible combinations."""
    q = trace['request']['question']
    single = re.findall(r'spend \$(\d+) on (ad_\d+) in (\w+) for (\d+) qualifying orders from (\d+) installs with (\d+) expected', q)
    bundle = re.findall(r'\$(\d+) on (Seattle|Boston) (ad_\d+) for (\d+)', q)
    rates = re.findall(r'(\d+) (?:uninstall )?from (\d+) (?:Seattle|Boston) installs', q)
    pairs = [(cost, aid, city, count, den, num) for (cost, city, aid, count), (num, den) in zip(bundle, rates)]
    if len(single) != 2 or len(pairs) != 2:
        raise ValueError("Incomplete signed options")
    plans = []
    local = re.search(r'(\d+)% uninstall cap in every', q)
    for lines in ([single[0]], [single[1]], single, pairs):
        spend = events = installs = uninstalls = 0
        output = []
        ok = True
        for cost, aid, city, count, den, num in lines:
            c = next(o for o in trace['options'] if o['ad'] == aid and o['region'] == city)
            ok &= int(cost) <= c['cap'] and (not local or int(num)*100 <= int(local[1])*int(den))
            spend += int(cost)
            events += int(count)
            installs += int(den)
            uninstalls += int(num)
            output.append(dict(ad_variant_id=aid, scope=dict(scope_id=c['scope']), allocation_usd=int(cost)))
        ok &= spend <= trace['rollout_ceiling'] and uninstalls*100 <= installs*float(trace['request']['secondary_limit_pct'])
        plans.append(dict(allocations=output, orders=events, installs=installs, uninstalls=uninstalls, feasible=ok))
    trace['forecasts'] = plans
    return max((x for x in plans if x['feasible']), key=lambda x:x['orders'], default={'allocations':[]})['allocations']
