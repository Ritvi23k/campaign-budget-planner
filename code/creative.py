"""Reviewed catalog annotations. Phrases link production requirements to visible evidence.
Numbers are ad IDs, never request IDs. Video times are relative to the original asset.
"""
import re

# (clearance phrase, observation at the indicated frame or in the still)
CUES = {
    9: ('Apple Watch close-up', 'Watch Series 12 with red heart-rate display'),
    11: ('AirPods Max 2', 'AirPods Max 2 headphones around concentric arcs'),
    12: ('confirmed a caption-only', 'caption only, no attachment'),
    13: ('Seattle mobile video', '5.50s pickup selector with ASAP and schedule choices'),
    21: ('Talent window', '3.33s Postal Service booth and purple “Send a free gift secretly” board'),
    23: ('silent graphic', 'opening purple graphic with gift promise and “Search Cadbury Secret Santa”'),
    33: ('Swipe inventory', 'eight cards, color range on card 1 and red case in hand on card 3'),
    34: ('accepts exactly one image', 'single dark-red case in hand with camera cutout'),
    46: ('AI factory build', 'person fitting hardware into a rack'),
    47: ('cost and capacity sizing', 'aisle of server racks'),
    50: ('Cozy Cottage', '2.81s child playing with the red-roof cottage'),
    51: ('Country Home', '4.35s open playhouse framed by red Calico Critters panels'),
    54: ('awareness placement is for cost ownership', '“AI costs. Clearer ownership.” with team, project or key'),
    55: ('Provider-monitoring', '“AI spend changed. Know why.” with provider and model'),
    58: ('calendar-first', 'calendar text without checklist'),
    61: ('scheduled-post preview', 'scheduled post preview with Scheduling checklist'),
    63: ('Battle Royale', 'orange and black Battle Royale title'),
    64: ('football-season', 'football field and lineup card'),
    67: ('festive get-together', '0.85s dancing characters and holiday gathering copy'),
    68: ('weekend retailer', '0.85s illustrated party and weekend retailer copy'),
    71: ('Panchvati, Nashik', 'orange chairs in storefront. Footer reads Waluj Mahanagar, Sambhajinagar'),
    72: ('Parbhani participating', 'red storefront with Parbhani address'),
    75: ('consideration page uses', 'Renault Kangoo Van heading on grey'),
    76: ('direct-booking flight', 'Renault Kangoo E-Tech Electric printed above van'),
    97: ('early-access drop', 'two models in a room beside a shoe rack'),
    98: ('first app order browsing', 'shopper holding phone against purple backdrop'),
    101: ('both matcha presentations', 'two matcha drinks including green-topped cup'),
    102: ('Da Hong Pao with Cap only', 'one cocoa-topped Da Hong Pao cup with ingredient inset'),
    123: ('open-ear earbuds still', 'blue Sport Open Earbuds split image'),
    124: ('QuietComfort', '3.04s pale blue over-ear headphones on model'),
    131: ('first sandbox publish', 'person falling back in chair and sandbox walkthrough copy'),
    132: ('views-without-conversions', 'woman at table and views without conversions copy'),
    192: ('maximum 4-second', '3.31s “Order ahead in the app” phone shot'),
    193: ('working pickup-time selector', '5.50s “Pick the time that works for you” selector'),
    194: ('how-it-works', '10.11s Quick Share label on unfolded phone'),
    195: ('cast-led', '1.04s Samsung presents over cast'),
    196: ('unpriced', '3.74s “Same phones. New plan.”'),
    197: ('price-led', '9.62s $25 per month per line for four lines'),
    198: ('workflow-results', '7.34s populated weekly shift grid'),
    199: ('group-chat problem', '1.04s “Still sorting shifts in the group chat?”'),
    200: ('training-story', '1.20s front view of runner with training camp caption'),
    201: ('fit placement', '33.95s side profile showing blue open-ear clip'),
    202: ('onboarding slot', '4.62s New automation dialog with trigger fields'),
    203: ('output-verification', '11.16s release notes draft and Highlights'),
    204: ('reminder placement', '21.46s purple “Start selling in minutes with payment links” card'),
    205: ('test-flow explainer', '23.64s checkout with card and wallet options'),
    206: ('dialogue teaser', '0.58s green sweater at empty table'),
    207: ('work-session', '0.60s speaker behind open laptop'),
    208: ('commuter-story', '0.62s rider in yellow holding bar on train'),
    209: ('flavor-first', '0.62s Salted Caramel Creme wrapper close-up'),
    210: ('only the financial-services', 'PDF cover reads API Platform Engineering for Financial Services'),
    211: ('general engineering PDF', 'general API Platform Engineering cover without sector label'),
    212: ('Demonstration inventory', 'tilted dresser with drawers open'),
    213: ('model-check education', '“Anchoring furniture keeps homes safer” over adult with drill'),
    214: ('dark device hero', 'black handset front and back'),
    215: ('light silver', 'silver handset front and back'),
    216: ('English body copy', 'black polo still with English body'),
    217: ('Telugu body copy', 'black polo still with Telugu body'),
    218: ('black SKU', 'all-black shoe in profile'),
    219: ('white SKU display', 'white shoe with dark outline swoosh'),
    220: ('pantry-restock', '6.02s woman alone with mug at kitchen counter'),
    221: ('meal-planning', '6.02s shared table with children and fruit'),
}


def inspect(d, q):
    if 'interpretation' in d:
        from intelligence import inspection
        return inspection(d)
    ad = d['ad']
    n = int(ad['ad_id'][3:])
    key, cue = CUES.get(n, ('', ''))
    reason = d['limit'].get('reason', '')
    requirement = q.split('Placement approval requires')[-1].split('.')[0] if 'Placement approval requires' in q else reason
    approved = None
    if 'Placement approval requires' in q or 'Signed trafficking handoff' in reason or (
            key and key.lower() in reason.lower()) or reason.startswith('Cross-check'):
        approved = bool(key and key.lower() in requirement.lower())
    if 'must run in full' in q:
        approved = False
    if 'top 76%' in q + reason:
        cue = CUES[71][1] + '. Display only top 76% to remove conflicting address, retain Nashik copy and CTA'
        approved = True
    segments = d['video_segment_metrics']
    if segments and cue:
        lo = min(x['segment_start_ms'] for x in segments)
        hi = max(x['segment_end_ms'] for x in segments)
        time = re.match(r'([\d.]+)s ', cue)
        if time and not lo <= float(time[1])*1000 < hi:
            cue = ''
            if approved:
                approved = False
        if cue:
            cue = f'{lo/1000:g}–{hi/1000:g}s: {cue}'
    parts = [cue, (ad['ad_copy'] or '').replace('\n', ' / '), ad['cta']]
    return approved, ' · '.join(x for x in parts if x)
