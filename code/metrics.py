"""Snapshot selection and metric algebra. Keep raw counts for every limit check."""
import re
from decimal import Decimal


def latest(d, r):
    outcomes = [x for x in d['outcome_reports'] if x['stage'] == 'outcome'
                and x['event'] == r['success_event']
                and 'operational dashboard' not in (x['measurement_definition'] or '').lower()]
    secondary = [x for x in d['secondary_reports'] if x['metric'] == r['secondary_metric']]
    return (outcomes or [{}])[-1], (secondary or [{}])[-1]


def total(records, key):
    values = [x.get(key) for x in records]
    return None if None in values else sum(values)


def status(records, value):
    if not all(records):
        return 'unavailable'
    if value is None:
        return 'pending' if any(x.get('settles_on') for x in records) else 'unavailable'
    return 'confirmed'


def measure(group, r):
    d = group[0]
    aid = d['ad_id']
    q = r['question']
    outcomes, audits = zip(*(latest(x, r) for x in group))
    count = total(outcomes, 'count')
    spend = sum(Decimal(str(x['spend_usd'])) for x in group)
    num, den = total(audits, 'numerator'), total(audits, 'denominator')
    rate = num * 100 / den if den and num is not None else None
    bound = float(r['secondary_limit_pct'])
    op = r['secondary_operator']
    passed = None if rate is None else (rate <= bound if op == '<=' else rate >= bound)
    secondary = dict(name=r['secondary_metric'], value=None if rate is None else round(rate, 2),
                     numerator=num, denominator=den, status=status(audits, rate),
                     unit='percent', operator=op, limit=bound, meets_limit=passed)
    if 'fixed 100-checkout' in q and den == 100 and num is None:
        known = int(re.search(r'records (\d+) misroutes', q)[1])
        unresolved = den - int(re.search(r'(\d+) have been adjudicated', q)[1])
        secondary.update(status='partial_window', best_case_pct=known, worst_case_pct=known+unresolved,
                         additional_tolerated=int(bound)-known, meets_limit=known+unresolved <= bound)

    objective = r['objective']
    reason = d['limit'].get('reason', '')
    price = d['limit'].get('max_spend_usd')
    block = 'indivisible booking' in reason or 'Signed account finance' in reason
    rules = {x['kind']:x['value'] for x in d.get('interpretation',{}).get('rules',[])}
    if 'block_price' in rules:
        if price is not None and price!=rules['block_price']:
            raise ValueError('Booking price conflicts with signed limit')
        block,price = True,rules['block_price']
    m = dict(ad_variant_id=aid, scope=dict(scope_id=d['scope_id']), spend_usd=float(spend),
             qualifying_outcomes=count, secondary=secondary,
             delivery_ids=[x['delivery_id'] for x in group])
    units, cost = count, spend
    state = status(outcomes, count)
    if block and count is not None:
        cost = Decimal(str(price))
        units = int(cost * count // spend)
        state = 'projected'
        m.update(projected_outcomes=units, booking_usd=price)
    if 'Require zero live-mode' in q:
        reviews = [x for x in d['secondary_reports'] if x['metric']=='live_mode_misrouting_rate']
        review = (reviews or [{}])[-1]
        m['routing_check'] = dict(numerator=review.get('numerator'), denominator=review.get('denominator'),
                                  meets_limit=review.get('numerator')==0 and bool(review.get('denominator')))
    value = None
    if objective == 'net_value':
        terms = re.search(r'Contribution is \$([\d.]+)', reason) or re.search(
            rf'\$([\d.]+) (?:per qualifying unit )?for {aid}\b', q)
        contribution = (terms[1] if terms else r['outcome_value_usd'])
        if 'margin_before_incentive' in rules:
            supplied = str(rules['margin_before_incentive'])
            if contribution and Decimal(contribution)!=Decimal(supplied):
                raise ValueError('Contribution differs from signed terms')
            contribution = supplied
        if contribution and units is not None:
            margin = Decimal(contribution) - Decimal(r['incentive_cost_usd'] or '0')
            value = float(margin * units - cost)
            m.update(margin_usd=float(margin), net_per_dollar=round(value/float(cost), 5))
        elif units is not None:
            state = 'unavailable'
    elif objective == 'max_confirmed_outcomes':
        value = units
    elif units:
        value = round(float(cost / units), 2)
    elif units == 0:
        state = 'unavailable'
    m['primary'] = dict(name=objective, unit='count' if objective.startswith('max') else 'USD',
                        value=value, status=state)
    return m
