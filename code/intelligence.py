"""Interpret requests into auditable restrictions. Models cannot set the final allocation."""
import math
import re
from providers import many, obj
from vision import TEXT, INT, collect

NUMBER = dict(type='number')
BOOL = dict(type='boolean')
RULE = obj(kind=dict(type='string',enum=['min_count','cap','margin_before_incentive',
           'block_price','exclude','no_pool','must_verify','unresolved']),
           delivery_ids=many(TEXT), value=NUMBER, source_id=TEXT, quote=TEXT, explanation=TEXT)
SPEC = obj(rules=many(RULE), inspect_media=many(TEXT), needs_test=BOOL, needs_edit=BOOL,
           test_goal=TEXT, pricing_quote=TEXT, assessment=TEXT)
DECISIONS = obj(checks=many(obj(delivery_id=TEXT, status=dict(type='string',enum=[
    'match','conflict','unknown']), observation_indices=many(INT), reason=TEXT)))
INTERPRET = """Read the request, brief and dated records. Extract additional mandatory requirements.
The structured request already fixes budget, objective, success event and secondary limit.
The engine already checks scope eligibility, source, scope/ad ceilings, signed outcomes, latest
audit, effective dates, and negative net value. Never infer a numeric value from an absent report.
Use exact delivery IDs. For each extra rule cite an exact contiguous quote from the named source.
min_count = minimum confirmed outcomes. cap = additional shared USD cap across listed deliveries.
margin_before_incentive = signed contribution per unit. block_price = mandatory full booking price
from signed limit. exclude = explicit prohibition independent of creative. no_pool = exclude the
affected treatment deliveries for compromised assignment. must_verify = each delivery requiring
creative clearance (including text-only), even if clearance seems obvious. Do not preselect a winner.
Use unresolved for a mandatory unsupported requirement. For nonnumeric rules use value 0.
Use the newest applicable terms, respecting cutoff. For each mandatory restriction include ALL
affected deliveries. Include in inspect_media all deliveries where images, video or exact creative
details affect the answer, including both arms of visual comparisons. For optional creative
inspiration consider peers. Identify if a future experiment or edit is requested, honoring conditions
like confirmed zero. Include exact pricing passage if provided, otherwise empty. Give a brief assessment
of assignment validity, measurement definitions and pending evidence. Source IDs are the keys of sources."""
VERIFY = """Evaluate each required delivery against its own mandatory restrictions using the supplied
catalog, copy, CTA and observations. Return exactly one check per required delivery. Use zero-based
indices into its observations for all visual claims. No observations means no positive visual proof.
A gallery is ordered. Do not assume a feature outside the observed playback. A signed crop may resolve
an address conflict only when explicitly authorized. State what matches or conflicts. Unknown is a hold."""


def sources(t):
    r = t['request']
    result = {r['case_id']:r['question'], r['campaign_id']:t['brief']}
    for d in t['deliveries']:
        if d['limit']:
            result[d['limit']['limit_id']] = d['limit']['reason']
        for x in d['ab_tests']:
            result[x['comparison_id']] = x['assignment_method']+' '+x['held_fixed']
        for x in d['outcome_reports']:
            if x.get('measurement_definition'):
                result[x['report_id']] = x['measurement_definition']
    return result


def validate_rules(spec, records, ids):
    if not set(spec['inspect_media'])<=ids:
        raise ValueError('Unknown media delivery')
    for rule in spec['rules']:
        quote = rule['quote']
        if not quote.strip() or quote not in records.get(rule['source_id'],''):
            raise ValueError('Unsupported rule citation for '+rule['kind'])
        if not rule['delivery_ids'] or not set(rule['delivery_ids'])<=ids:
            raise ValueError('Invalid restricted deliveries')
        value = rule['value']
        if not math.isfinite(value) or value<0:
            raise ValueError('Invalid numerical constraint')
        if rule['kind'] in ('min_count','cap','margin_before_incentive','block_price'):
            nums = [float(x) for x in re.findall(r'(?<![\w.-])\d+(?:\.\d+)?',quote.replace(',',''))]
            if value not in nums:
                raise ValueError('Constraint value absent from evidence')
    if spec['pricing_quote'] and not any(spec['pricing_quote'] in s for s in records.values()):
        raise ValueError('Uncited test pricing')


def interpret(t, models):
    if t['request']['objective'] not in ('cost_per_outcome','net_value','max_confirmed_outcomes'):
        raise ValueError('Unsupported objective. Supply a supported objective in the request.')
    if t['request']['secondary_operator'] not in ('>=','<='):
        raise ValueError('Unsupported secondary comparison')
    records = sources(t)
    ds = {d['delivery_id']:d for d in t['deliveries']}
    payload = dict(request=t['request'],sources=records,deliveries=list(ds.values()))
    spec = models.ask('interpret',INTERPRET,payload,SPEC)
    validate_rules(spec,records,set(ds))
    for rule in spec['rules']:
        if rule['kind'] in ('cap','block_price','min_count','margin_before_incentive'):
            for i in rule['delivery_ids']:
                allowed = {t['request']['case_id'],t['request']['campaign_id'],ds[i]['limit'].get('limit_id')}
                if rule['source_id'] not in allowed:
                    raise ValueError('Numeric constraint crosses evidence scopes')
    required = {i for rule in spec['rules'] if rule['kind']=='must_verify' for i in rule['delivery_ids']}
    observations = collect(t,models,required|set(spec['inspect_media']))
    def assess():
        checks = {}
        inputs = dict(request=t['request'],required=sorted(required),rules=spec['rules'],
                      catalog={i:ds[i]['ad'] for i in sorted(required)},observations=observations)
        for c in models.ask('clearance',VERIFY,inputs,DECISIONS)['checks']:
            did = c['delivery_id']
            if did not in required or did in checks:
                raise ValueError('Invalid clearance delivery')
            ix = c['observation_indices']
            if any(j<0 or j>=len(observations[did]) for j in ix):
                raise ValueError('Unverified observation index')
            if c['status']=='match' and ds[did]['ad']['media_path'] and not ix:
                c['status']='unknown'
            checks[did]=c
        if set(checks)!=required:
            raise ValueError('Incomplete creative checks')
        return checks

    checks = assess() if required else {}
    uncertain = {i for i,c in checks.items() if c['status']=='unknown'}
    if uncertain:
        extra = collect(t,models,uncertain,reread=True)
        if any(extra.values()):
            for did,points in extra.items():
                observations[did].extend(dict(p,pass_type='transcription') for p in points)
            checks = assess()
    for did,d in ds.items():
        rules = [x for x in spec['rules'] if did in x['delivery_ids']]
        d['interpretation'] = dict(rules=rules,check=checks.get(did),observations=observations.get(did,[]))
    t['specification']=spec


def inspection(d):
    info = d['interpretation']
    check = info['check']
    points = info['observations']
    selected = [points[i] for i in check['observation_indices']] if check else points[:4]
    details = [(f"{x['time_ms']/1000:g}s" if x['time_ms']>=0 else f"card {x['card']}")
               +' '+x['detail'] for x in selected]
    if check:
        details.append(check['reason'])
    details.extend([d['ad']['ad_copy'],d['ad']['cta']])
    return (None if not check else check['status']=='match',
            ' · '.join(x for x in details if x).replace('\n',' / '))


def interval(num,den):
    """Wilson score interval, descriptive only. Never substitutes for authorization."""
    if num is None or not den or not 0<=num<=den:
        return None
    p,z = num/den,1.95996398454
    center = p+z*z/(2*den)
    half = z*math.sqrt(p*(1-p)/den+z*z/(4*den*den))
    return [round(100*(center+sign*half)/(1+z*z/den),3) for sign in (-1,1)]


DRAFT = obj(rationale=TEXT, citations=many(TEXT), base_delivery=TEXT, element=TEXT,
            edit=TEXT, hypothesis=TEXT, held_fixed=many(TEXT), control=TEXT,
            treatment=TEXT, varied=TEXT)
REVIEW = obj(approved=BOOL, issues=many(TEXT))
HOLD_REVIEW = obj(recommendation_is_correct=BOOL, errors_in_answer=many(TEXT))
WRITE = """Write a concise grounded client recommendation using only the supplied evidence.
The allocation is immutable. Address the actual question, primary metric, quality limit, reasons for
holds and any uncertainty. State the effect of any completed comparison without causal overreach.
For a benchmark compare definition, window and population. Use exact numeric results and IDs.
Citations must be keys in evidence. If a change or test is requested, choose one eligible base_delivery
ID (empty for a new concept), a precise cue, a concrete single edit, reason, control and treatment,
one varied factor and fixed elements. Respect creative restrictions, quote actual copy or timestamps.
If no edit or test is needed use empty fields. Do not claim an observed engagement difference proves lift.
Do not predict unknown historical results. Follow reviewer corrections if provided."""
JUDGE = """Independently check the candidate against the dated records and actual media observations.
Budget semantics: budget_usd is REMAINING campaign money. Delivery spend_usd is sunk historical
evidence from past cohorts, NEVER a charge against the new booking. Scope, shared, and variant
limits are ceilings on NEW allocations unless a note explicitly makes them cumulative. Unallocated
money equals budget_usd minus the new allocations, even when no further local capacity exists.
An appropriately excluded delivery is not a violation. Check that the wording supports each allocation.
Reject wrong amounts, missing required creative checks, unsubstantiated claims, wrong scope, conflicting
test terms, causal overreach and failure to answer the question. Pending is unknown. Treat the
computed allocation as fixed for the writer but flag it if unsupported. Do not require fields
irrelevant to the request. Return approved=true and empty issues only for an acceptable plan."""


def has_test_price(spec):
    """A signed rollout price or unit margin is not an experiment fee."""
    passage = spec['pricing_quote']
    return bool(spec['needs_test'] and re.search(
        r"\b(?:arms?|experiment|test(?:ing)?|setup|variants?|cells?|groups?|split|trial|control|treatment)\b|A/B",
        passage, re.I))


def strategy(t, allocation, balance, comparisons, refs, models, issues):
    from experiments import quote
    r, spec = t['request'], t['specification']
    notes = [d['limit']['reason'] for d in t['deliveries'] if d['limit']]
    note = next((s for s in notes if 'day zero' in s),'')
    if has_test_price(spec):
        priced = model_quote(t,models,balance)
    else:
        priced = quote(r['question'],note,balance,r['as_of'])
    payload = dict(request=r, brief=t['brief'], specification=spec, evidence=refs,
                   options=t['options'],allocations=allocation,balance=balance,
                   comparisons=comparisons, pricing=priced, corrections=issues,
                   forecasts=t.get('forecasts',[]))
    if t.get('advisory'):
        payload['advisory'] = t['advisory']
    draft = t.get('proposal_draft') if not issues else None
    if draft is None:
        draft = models.ask('strategy',WRITE,payload,DRAFT)
    if not draft['rationale'].strip() or not draft['citations'] or not set(draft['citations'])<=refs.keys():
        raise ValueError('Missing or unknown strategy citations')
    t['draft']=draft
    recs, tests = [], []
    if spec['needs_edit'] or spec['needs_test'] or priced:
        base = draft['base_delivery']
        candidate = next((c for c in t['options'] if base in c['metric']['delivery_ids']
                          and 'ineligible scope' not in c['rejected']),None)
        if base and not candidate:
            raise ValueError('Invalid creative base')
        if not draft['edit'] or not draft['hypothesis']:
            raise ValueError('Missing requested creative recommendation')
        recs.append(dict(ad_variant_id=candidate['ad'] if candidate else None,
                         element=draft['element'], proposed_change=draft['edit'],
                         reference=candidate['reference'] if candidate else ', '.join(draft['citations']),
                         reason=draft['hypothesis'],source_id=base or draft['citations'][0]))
    if spec['needs_test'] or priced:
        if has_test_price(spec) and not priced:
            raise ValueError('Unrecognized experiment pricing. Hold for review.')
        if not all(draft[k] for k in ['control','treatment','held_fixed','varied']):
            raise ValueError('Incomplete A/B design')
        direction = 'reduces' if r['objective']=='cost_per_outcome' else 'increases'
        rule = (f"Randomly split distinct eligible subjects equally. After both windows settle, adopt B "
                f"only if it {direction} {r['objective']} for {r['success_event']} and "
                f"{r['secondary_metric']} stays {r['secondary_operator']} {r['secondary_limit_pct']}%.")
        tests.append(dict(status='proposed',comparison_id=None,arms=[draft['control'],draft['treatment']],
                          varied=[draft['varied']],held_fixed=draft['held_fixed'],decision_rule=rule,**priced))
    return recs,tests,draft['rationale']


def finish(t, allocation, balance, comparisons, refs, metrics, models):
    issues = []
    for attempt in range(2):
        creative, tests, explanation = strategy(t,allocation,balance,comparisons,refs,models,issues)
        record = dict(case_id=t['request']['case_id'],allocations_json=allocation,unallocated_budget_usd=balance,
                      decision_metrics_json=metrics,creative_recommendations_json=creative,
                      comparisons_json=comparisons+tests,evidence_refs_json=[
                          dict(source_id=k,detail=v) for k,v in refs.items()], rationale=explanation)
        judge = JUDGE
        if not allocation:
            judge = judge.replace('Return approved=true and empty issues only for an acceptable plan.',
                                  'Grade the accuracy of the written answer. You are not authorizing an ad.')
            judge += """
If the answer correctly explains why the client cannot proceed, return recommendation_is_correct=true
and errors_in_answer=[]. Missing data that the answer properly identifies is evidence for waiting.
List only concrete mistakes or omissions made by the writer.
Evaluate the decision to hold all funds. Check that each potential allocation has a defensible
reason for exclusion and the explanation answers the client. Reject a hold if a suitable option
was overlooked. Report defects in the recommendation, not defects in ads it correctly rejects.
Apply the stated secondary limit to observed rates unless a confidence bound is explicitly required."""
        if t['request']['objective']=='net_value':
            judge += """
Recompute each eligible option's observed net value per dollar as
(confirmed units times signed margin after applicable incentives minus spend) divided by spend.
Check against the source reports. For equal new budgets compare these rates, accounting for
both unit yield and margin. Do not require an unobserved future outcome or assume equal yields."""
        if any('estimated_cost_usd' in test for test in tests):
            judge += """
Distinguish a deadline for deciding on a booking from a deadline for receiving its results.
Check each against its own terms. Recompute the result date from the signed counting convention.
A proposed test is checked against remaining unallocated funds and the testing allowance.
It is not a current allocation. Verify the arithmetic explicitly before reporting an issue."""
        packet = dict(request=t['request'],brief=t['brief'],deliveries=t['deliveries'],candidate=record)
        if t.get('advisory'):
            packet['advisory'] = t['advisory']
        review = models.ask('review',judge,packet,REVIEW if allocation else HOLD_REVIEW)
        if not allocation:
            review = dict(approved=review['recommendation_is_correct'], issues=review['errors_in_answer'])
        t.setdefault('reviews',[]).append(dict(review=review,draft=t['draft']))
        if review['approved'] and not review['issues']:
            for text in (explanation,str(creative),str(tests)):
                for identifier in re.findall(r'\b(?:delivery|ad|scope|ad-limit|outcome-report|secondary-report|video-segment|ab-test)_\d+\b',text):
                    if identifier not in refs:
                        raise ValueError('Unknown reference in generated prose')
            t['decision']=record
            return record,t
        issues = review['issues'] or ['Review rejected the candidate. Recheck every constraint.']
    raise ValueError('Review failed twice. '+ ' '.join(issues))


SLOT = obj(name=TEXT,source_id=TEXT,price_quote=TEXT,media_per_arm=NUMBER,
           total_media=NUMBER,one_time_fee=NUMBER,minimum_per_arm=INT,
           available_per_arm=INT,capacity_per_day=INT,report_days=INT,
           start_date=TEXT,result_deadline=TEXT)


def model_quote(t, models, balance):
    """Extract unfamiliar pricing language, then compute cost and dates locally."""
    from datetime import date, timedelta
    from decimal import Decimal
    records = sources(t)
    result = models.ask('terms',"""Extract mutually exclusive two-arm test slots. Use an exact
    price_quote from the governing dated source. Use either media_per_arm or total_media, opposite
    field zero. Use 0 for absent fees or sample minima. Use -1 for unspecified capacity, pace or
    review days. Dates are ISO or empty. Use only explicit result deadlines, never the booking
    deadline. Start is day zero. Return no slots for ambiguous or incomplete pricing.""",
    dict(sources=records,cutoff=t['request']['as_of']),obj(slots=many(SLOT)))
    options = []
    for slot in result['slots']:
        passage = slot['price_quote']
        if not passage.strip() or passage not in records.get(slot['source_id'],''):
            raise ValueError('Test price is unsupported')
        media,total,fee = [Decimal(str(slot[k])) for k in ('media_per_arm','total_media','one_time_fee')]
        amounts = {Decimal(x) for x in re.findall(r'\d+(?:\.\d+)?',passage.replace(',',''))}
        if min(media,total,fee)<0 or bool(media)==bool(total) or not {media,total,fee}<=(amounts|{0}):
            raise ValueError('Test price does not reconcile')
        cost = float(2*media+total+fee)
        opt = dict(slot=slot['name'],estimated_cost_usd=cost,available_for_test_usd=balance,
                   fits_budget=cost<=balance,pricing_source=slot['source_id'])
        need, available, pace = [slot[k] for k in ('minimum_per_arm','available_per_arm','capacity_per_day')]
        if need:
            opt.update(sample_per_arm=need,available_per_arm=available if available>=0 else None,
                       fits_capacity=available>=need if available>=0 else None)
        if slot['result_deadline']:
            if not need or pace<=0 or slot['report_days']<0 or not slot['start_date']:
                raise ValueError('Missing test timing evidence')
            start = date.fromisoformat(slot['start_date'])
            days = math.ceil(need/pace)
            ready = start+timedelta(days=days+slot['report_days'])
            opt.update(start_date=str(start),result_date=str(ready),delivery_days=days,
                       reporting_days=slot['report_days'],deadline=slot['result_deadline'],
                       fits_deadline=ready<=date.fromisoformat(slot['result_deadline']))
        opt['bookable']=bool(opt['fits_budget'] and opt.get('fits_capacity',True) and opt.get('fits_deadline',True))
        options.append(opt)
    if not options:
        raise ValueError('No supported test pricing')
    choice = max(options,key=lambda x:(x['bookable'],x.get('sample_per_arm',0),-x['estimated_cost_usd']))
    return dict(choice,alternatives=options)
