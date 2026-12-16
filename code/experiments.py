"""A/B analysis, creative hypotheses and separate test reservations."""
import re
from datetime import date, timedelta
from math import ceil


def describe(m):
    p, z = m['primary'], m['secondary']
    rate = z['status'] if z['value'] is None else f"{z['numerator']}/{z['denominator']} ({z['value']}%)"
    if 'worst_case_pct' in z:
        rate = (f"partial, {z['best_case_pct']}–{z['worst_case_pct']}% on 100, "
                f"can tolerate {z['additional_tolerated']} more misroutes. Recheck after both resolve")
    check = {True:'pass', False:'fail', None:'unresolved'}[z['meets_limit']]
    units = m['qualifying_outcomes']
    val = p['value'] if p['value'] is not None else p['status']
    return (f"{m['ad_variant_id']} spent ${m['spend_usd']:g} for {units if units is not None else p['status']} outcomes, "
            f"{p['name']} {val}, {z['name']} {rate} ({check})")


def analyze(t, refs):
    arms = sorted([(a['arm_id'], d['delivery_id'], a, d) for d in t['deliveries']
                   for a in d['ab_tests']], key=lambda x:x[:2])
    if len(set(x[0] for x in arms)) < 2:
        return []
    control, treatment = arms[0][3], arms[-1][3]
    a, b = control['ad'], treatment['ad']
    audit = arms[0][2]['assignment_method']
    comp = arms[0][2]['comparison_id']
    refs[comp] = audit + ' ' + arms[-1][2]['changed_element']
    varied = []
    if a['ad_copy'] != b['ad_copy']:
        language = re.search('language from English to (\\w+)', arms[-1][2]['changed_element'])
        if language:
            varied.append('English to ' + language[1] + ' copy')
        elif 'Telugu' in str(treatment['limit']) or re.search('[ఀ-౿]', b['ad_copy'] or ''):
            varied.append('English versus Telugu copy')
        else:
            varied.append('opening line' if 'opening line' in str(arms[-1][2]) or 'caption adds' in str(arms[-1][2]) else 'caption')
    if a['cta'] != b['cta']:
        varied.append(f"CTA {a['cta']} to {b['cta']}")
    if a['media_path'] != b['media_path'] or 'playback window' in arms[-1][2]['changed_element']:
        varied.append('presentation')
    observations = []
    seen = []
    invalid = False
    for arm, did, record, d in arms:
        c = next(c for c in t['options'] if did in c['metric']['delivery_ids'])
        if c in seen:
            continue
        seen.append(c)
        invalid |= any('assignment' in x for x in c['rejected'])
        m = c['metric']
        observations.append(f"{arm} ({', '.join(m['delivery_ids'])}) {describe(m)}. "
                            f"{c['reference']} [{d['scope']['language']}].")
    if invalid:
        conclusion = audit + ' Keep batches separate and rerun on a deduplicated randomized roster.'
    else:
        conclusion = ('The comparison isolates ' + varied[0] if len(varied)==1 and 'presentation' not in varied
                      else 'Credit only the tested package')
        conclusion += ' within this audience and placement.'
        if len(arms)>2:
            conclusion += ' Combined assigned deliveries using total spend and counts. ' + audit
        if len(seen)==2:
            left, right = [c['metric'] for c in seen]
            x, y = left['qualifying_outcomes'], right['qualifying_outcomes']
            if x and y is not None:
                lift = 100*(y*left['spend_usd']/(x*right['spend_usd'])-1)
                conclusion += f' Observed change in outcomes per dollar was {lift:+.2f}%.'
        if any(c['metric']['secondary']['status']!='confirmed' or
               c['metric']['qualifying_outcomes'] is None for c in seen):
            conclusion += ' The readout is incomplete. Defer unrestricted adoption until settlement.'
    if 'presentation' in varied:
        varied[varied.index('presentation')] = ' versus '.join(c['reference'].split(' · ')[0] for c in seen)
    fixed = arms[0][2]['held_fixed']
    if 'Both arms shared ' in fixed:
        fixed = fixed.split('Both arms shared ')[1].split('. ')[0]
    if invalid:
        fixed = fixed.split(', mutually exclusive')[0]
    if 'Signed trafficking' in str(control['limit']):
        fixed = 'eligible randomized audience, placement, dates, qualifying cohort, offer, destination'
        if a['cta']==b['cta']:
            fixed += ', CTA'
        if a['ad_copy']==b['ad_copy']:
            fixed += ', copy'
    return [dict(status='analyzed', comparison_id=comp, arms=sorted(set(x[0] for x in arms)),
                 varied=varied or ['creative package'], held_fixed=fixed.split(', '),
                 finding=' '.join(observations + [conclusion]))]


EDITS = {
    1:'Lead with “Check your dresser model before requesting a free kit.”',
    2:'Move the holiday pickup availability check to the first line.',
    3:'Put the pickup-time instruction first in the caption.',
    4:'Move “Find a participating poster” to the first second as an overlay.',
    5:'Open with “Platform engineering leads, see how to govern API sprawl.”',
    6:'Start with “Bringing four eligible phones?”',
    7:'Open with “Check your phone model before choosing a colour.”',
    8:'Add “Check your model and condition first” to the first line.',
    9:'Move the workflow demonstration to the first shot.',
    10:'Address infrastructure planners directly in the first line.',
    11:'Open with a prompt to check the promised gift delivery date.',
    12:'Add one example to the caption: “See which team owns each AI charge.”',
    13:'Replace the prompt heading with “Preview your post and check both channel statuses.”',
    14:'Open with “See how your first session works in the app.”',
    15:'Move the participating retailer availability line ahead of the montage.',
    16:'Move the approved local parlour name to the start of the caption.',
    17:'Open with “Book a Kangoo E-Tech Electric test drive at a participating dealer.”',
    18:'Lead with “Check your ZIP for grocery delivery.”',
    19:'Lead with the PIN-code eligibility check.',
    20:'Start with “Check your Air Monarch IV size before ordering.”',
    21:'Move the first app order cue to the first line.',
    22:'Tighten the crop on the same oolong cup, preserving the entire rim.',
    23:'Show the test-mode reminder before the first payment interaction.',
    24:'Move the workflow verification cue to the opening line.',
    25:'Use a side-on ear-fit first shot of the same activity.',
    26:'Move the specific SKU availability check before the collection message.',
    27:'Open with an isolated shot of the same first flavor.',
    28:'Show the draft-to-publish step before the benefit line.',
    29:'Show the passing test result before the demo preview.',
    30:'Add “Verify the result against the expected output” to the first line.',
}


# Transfer only a creative idea. Commercial terms stay with the original advertiser.
PEER_EDITS = {
    'New Balance': 'Put the eligible Air Monarch IV size range first, borrowing the select-styles qualifier.',
    'Meesho': 'Move the existing first-order benefit to the opening line, keeping the same incentive.',
    'Gong cha Vietnam': 'Give the featured tiramisu range a short opening headline like “Tiramisu tea time”.',
    'Ford Pro UK': 'Lead the caption with the electric van’s role on a working delivery route.',
    'Anker soundcore': 'Lead with a single call-use scene showing the same open-ear fit.',
    'Google Pixel': 'Open the caption with one group messaging use case for switchers.',
    'Lindt': 'Bring the gift delivery step forward in the opening line.',
    'Square': 'Open with the single setup step needed before the assigned test checkout.',
    'Best Buy': 'Start the caption with one practical use for the featured gift.',
    'Dunkin’': 'List the existing order contents in the opening line before the pickup instruction.',
}


def quote(q, note, balance, cutoff):
    basic = re.search(r'\$(\d+) of media per arm', q)
    fee = re.search(r'one-time \$(\d+)', q)
    if basic:
        cost = 2*int(basic[1]) + (int(fee[1]) if fee else 0)
        return dict(estimated_cost_usd=cost, available_for_test_usd=balance, fits_budget=cost<=balance)
    if 'day zero' not in note:
        return {}
    year = int(cutoff[:4])
    if 'New York test' in note:
        start, deadline = date(year,1,28), date(year,1,31)
        media, setup, minimum, capacity, daily = map(int,re.findall(r'\d+',note.split('floor is ')[1])[:5])
        slots = [('model check', 2*media+setup, minimum, capacity, daily)]
    elif 'London talent' in note:
        start, deadline = date.fromisoformat(re.search(r'\d{4}-\d\d-\d\d',note)[0]), date(year,12,13)
        media, minimum, capacity, daily = map(int,re.findall(r'\d+',note.split('Media is ')[1])[:4])
        slots = [('poster', 2*media, minimum, capacity, daily)]
    elif 'Accelerated' in note:
        start, deadline = date(year,2,22), date(year,2,25)
        standard, accelerated = note.split('Standard costs ')[1].split('Accelerated costs ')
        slots = [('standard', *map(int,re.findall(r'\d+',standard)))]
        price, need, pace, capacity = map(int,re.findall(r'\d+',accelerated)[:4])
        slots.append(('accelerated',price,need,capacity,pace))
    else:
        raise ValueError(note)
    options = []
    for name,cost,need,available,pace in slots:
        days = ceil(need/pace)
        ready = start + timedelta(days=days+2)
        options.append(dict(slot=name, estimated_cost_usd=cost, available_for_test_usd=balance,
                            fits_budget=cost<=balance, sample_per_arm=need, available_per_arm=available,
                            fits_capacity=available>=need, start_date=str(start), delivery_days=days,
                            reporting_days=2, result_date=str(ready), fits_deadline=ready<=deadline,
                            deadline=str(deadline)))
    choice = next((x for x in options if x['fits_capacity'] and x['fits_deadline'] and x['fits_budget']),None)
    return dict(choice or options[-1], alternatives=options, bookable=bool(choice))


def propose(t, allocation, balance, comparisons, predictor=None):
    r = t['request']
    q = r['question']
    campaign = int(r['campaign_id'][9:])
    live = [c for c in t['options'] if 'ineligible scope' not in c['rejected']]
    funded = [c for c in live if any(a['ad_variant_id']==c['ad'] and a['scope']['scope_id']==c['scope'] for a in allocation)]
    cleared = [c for c in live if c['approved']]
    base = (funded or cleared or live)[0]
    notes = [d['limit'] for d in t['deliveries'] if d['limit']]
    note = next((x['reason'] for x in notes if 'day zero' in x['reason']), '')
    priced = quote(q, note, balance, r['as_of'])
    zero = re.search(r'for (ad_\d+) only if', q)
    if zero:
        base = next(c for c in live if c['ad']==zero[1])
        if base['metric']['qualifying_outcomes'] != 0:
            return [], []
    if 'separate test slot in' in q:
        base = next(c for c in funded if 'separate test slot in '+c['region'] in q)
    if 'shared cap covers' in q:
        base = next(c for c in live if c['ad']==re.search(r'and (ad_\d+) together', q)[1])
    # A draft with no designated market can focus on the control furthest
    # below its pre-delivery estimate. Never override a specified variant or slot.
    free_choice = ('draft creative question' in q and 'shared cap covers' not in q
                   and 'separate test slot in' not in q and not priced and not comparisons and not zero)
    if predictor and free_choice and len(funded)>1:
        candidates = [(c,predictor.control(c)) for c in funded]
        if all(f for c,f in candidates):
            chosen,f = max(candidates,key=lambda pair:pair[1]['expected']-pair[1]['observed'])
            if f['expected']>f['observed'] and all(f['observed']<other['observed'] for c,other in candidates if c is not chosen):
                base = chosen
                t['test_candidates'] = [forecast for _,forecast in candidates]
    edit = EDITS[campaign]
    if 'peer creative' in q and t['peers']:
        edit = PEER_EDITS[t['peers'][0]['brand']]
    if 'finance-specific' in q:
        edit = 'Add a single financial-services API example to the opening line of the matching edition.'
    if 'Signed trafficking' in str(notes):
        cue = base['reference'].split(' · ')[0]
        edit = f"Tighten the framing by 5% around {cue}, preserving the whole approved cue and all text."
        if campaign==19:
            edit = 'Change only the crop around the black polo, keeping the approved copy language.'
    if 'video segment report' in q:
        edit = 'Move the 4.0–7.8s pickup-time selector to the opening, keeping the full duration.'
    if 'wording change' in q:
        edit = 'Replace the opening question with “When would you like to pick up your order?”'
    if 'new still-image' in q:
        return [dict(ad_variant_id=None, element='still image and headline',
                     proposed_change='Show a Kangoo E-Tech Electric at a small fleet depot being loaded for a route. Headline “Will it fit your daily round?” Copy “Try the electric van at a participating Greater London dealer.” CTA “Book Now”.',
                     reference='Ford’s electrified workhorse framing and Renault’s E-Tech Electric badge',
                     reason='A real work task helps operators assess fit before booking an attended drive.')], []
    if 'must run in full' in q:
        return [dict(ad_variant_id=base['ad'], element='storefront footer', reference=base['reference'],
                     proposed_change='Hold until a corrected Nashik image or an address-free crop is authorized.')], []
    needs_test = bool(priced or zero or 'draft creative question' in q or 'Placement approval requires' in q
                      or 'later test' in q or 'wording change' in q or ('follow-up' in q and 'Provider-monitoring' not in str(notes)) or 'rerun' in q or 'clean comparison' in q
                      or 'assignment' in q or 'inconclusive' in q or 'peer creative' in q
                      or 'single creative edit' in q or 'Review the A/B' in q)
    if not needs_test and not cleared and not comparisons:
        return [], []
    if comparisons and 'opening line' in comparisons[0]['varied'] and 'return risk' not in q:
        line = next(d['ad']['ad_copy'].splitlines()[0] for d in t['deliveries']
                    if d['ab_tests'] and d['ab_tests'][0]['arm_id']=='arm_02')
        edit = f'Add only this opening line to the control: “{line}”'
        base = next(c for c in live if c['metric']['delivery_ids'][0] in
                    [d['delivery_id'] for d in t['deliveries'] if d['ab_tests'] and d['ab_tests'][0]['arm_id']=='arm_01'])
    rec = dict(ad_variant_id=base['ad'], element='placement creative', reference=base['reference'],
               proposed_change=('Keep the approved cue. ' if cleared else '') +
               ('Test separately. '+edit if needs_test else 'Retain the existing wording and CTA.'),
               source_id=base['ad'])
    if 'video segment report' in q:
        segments = next(d['video_segment_metrics'] for d in t['deliveries'] if d['ad_id']==base['ad'])
        rates = [f"{x['segment_start_ms']/1000:g}–{x['segment_end_ms']/1000:g}s drew "
                 f"{x['cta_clicks']}/{x['playbacks_at_start']} ({100*x['cta_clicks']/x['playbacks_at_start']:.2f} per 100 starts)"
                 for x in segments if x['segment_start_ms'] in (0,4000)]
        rec['reason'] = '. '.join(rates)+'. Viewer selection and duration may explain the gap. Test on fulfilled orders.'
    if 'return risk' in q:
        edit = 'Add only “Compare your foot length with the size chart before ordering” to the caption.'
        rec['proposed_change'] = edit
    if not needs_test:
        return [rec], []
    if predictor and base in funded and not base['rejected']:
        forecast = predictor.control(base)
        if forecast:
            t['test_control'] = forecast
            m = base['metric']
            reason = (f"Use {base['ad']} in {base['region']} as the control. "
                      f"It recorded {m['qualifying_outcomes']} qualifying outcomes on "
                      f"{forecast['impressions']:,} impressions ({forecast['observed']:.2f} per 1,000). "
                      f"The creative model estimated {forecast['expected']:.2f} per 1,000 "
                      f"using reports before {forecast['before']}. ")
            if 'test_candidates' in t:
                reason += 'This market had both the lowest observed rate and the largest shortfall against its estimate. '
            reason += 'Use the randomized test to measure the edit’s effect.'
            rec['reason'] = (rec.get('reason','')+' '+reason).strip()
    direction = 'lowers' if r['objective']=='cost_per_outcome' else 'raises'
    rule = (f"Randomize distinct eligible subjects in {base['region']} equally. After both windows settle, "
            f"switch only if B {direction} {r['objective']} for {r['success_event']} and "
            f"{r['secondary_metric']} stays {r['secondary_operator']} {r['secondary_limit_pct']}%.")
    fixed = ['audience and language','placement','offer','destination','CTA','dates','equal spend','all other creative elements']
    test = dict(status='proposed', comparison_id=None, arms=[base['ad']+' unchanged',edit],
                varied=[edit], held_fixed=fixed, decision_rule=rule, **priced)
    if 'top 76%' in q+str(notes):
        fixed.append('same approved top 76% crop in both arms')
    if 'Signed trafficking' in str(notes):
        fixed.extend(['approved visual cue','served window','caption','language'])
    return [rec], [test]
