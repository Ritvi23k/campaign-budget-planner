"""Two model-driven plans from one outcome-blind interpretation of the dated packet."""
from copy import deepcopy
from decimal import Decimal
from experiments import analyze
from intelligence import DRAFT, WRITE, TEXT, NUMBER, finish
from main import evidence
from providers import many, obj
from rollout import allocate, candidates, shared_cap
from risk import pending

PROPOSAL = obj(bookings=many(obj(ad=TEXT,scope=TEXT,usd=NUMBER)),draft=DRAFT)
CHOOSE = """Decide today's bookings yourself. Use only options with empty rejected lists.
Honor individual cap, aggregate scope ceilings, shared caps, budget and mandatory block prices.
A score is verified yield per dollar (larger is better), except for fixed bookings where it
is the whole projected objective. For divisible inventory fill the best eligible yield first,
then allocate remaining funds within each ceiling. Give one positive amount per funded pair
with at most two decimals. Empty bookings if nothing qualifies. Historical spend is sunk.
Do not spend on proposed tests. Explain the chosen bookings and remaining balance.
""" + WRITE.replace('The allocation is immutable.', 'Use your own proposed allocation.')


def advise(archive,t,predictor,allocation):
    estimates = pending(archive,t)
    t['audit_forecasts'] = estimates
    risk = [{k:x[k] for k in ('delivery_id','metric','expected_pct','interval_95_pct',
                              'probability_meeting_limit','history_count')}
            for x in estimates if x['status']=='estimated']
    controls = []
    if t['specification']['needs_test']:
        for c in t['options']:
            if not c['rejected'] and any(c['scope']==a['scope']['scope_id'] and
                                         c['ad']==a['ad_variant_id'] for a in allocation):
                f = predictor.control(c)
                if f:
                    controls.append(f)
    t['creative_controls'] = controls
    if risk or controls:
        t['advisory'] = dict(
            guidance='Advisory estimates only. Use to explain uncertainty or prioritize tests, never for clearance. '
                     'Keep pending results unknown. Label estimates. Control rates are outcomes per 1000 impressions.',
            bayesian_pending=risk,creative_controls=[{k:v for k,v in f.items() if k!='reports'} for f in controls])


def generate(archive,interpreted,models,predictor,trace):
    trace.update(deepcopy(interpreted))
    r = trace['request']
    if predictor is None:
        trace['options'] = list(candidates(trace))
        trace['rollout_ceiling'] = min(float(r['budget_usd']),shared_cap(r))
    else:
        allocation = allocate(trace)
        advise(archive,trace,predictor,allocation)
    refs = evidence(trace)
    comparisons = analyze(trace,refs)
    for peer in trace['peers']:
        refs[peer['ad_id']] = peer['ad_copy']
    if predictor is None:
        proposal = models.ask('propose_plan',CHOOSE,dict(
            request=r,brief=trace['brief'],specification=trace['specification'],evidence=refs,
            options=trace['options'],rollout_ceiling=trace['rollout_ceiling'],comparisons=comparisons),PROPOSAL)
        trace['proposal_draft'] = proposal['draft']
        allocation = [dict(ad_variant_id=b['ad'],scope=dict(scope_id=b['scope']),allocation_usd=b['usd'])
                      for b in proposal['bookings']]
        trace['proposal'] = allocation
        if any(not Decimal(str(b['usd'])).is_finite() or b['usd']<=0 or
               Decimal(str(b['usd']))%Decimal('.01') for b in proposal['bookings']):
            raise ValueError('Invalid booking amount')
        # Canonicalize order only. The auditor compares the proposal to the exact optimum.
        order = {(c['scope'],c['ad']):i for i,c in enumerate(trace['options'])}
        allocation.sort(key=lambda a:order[a['scope']['scope_id'],a['ad_variant_id']])
    trace['proposed_allocations'] = allocation
    balance = round(float(r['budget_usd'])-sum(a['allocation_usd'] for a in allocation),2)
    metrics = [c['metric'] for c in trace['options'] if 'ineligible scope' not in c['rejected']
               or any(d['ab_tests'] and d['delivery_id'] in c['metric']['delivery_ids'] for d in trace['deliveries'])]
    return finish(trace,allocation,balance,comparisons,refs,metrics,models)[0]
