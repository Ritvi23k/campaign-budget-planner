"""Advisory forecasts for binary audits. No access to allocation or future labels."""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from math import exp, fsum, log
from metrics import latest


def predictive(alpha, beta, n, operator, limit):
    """Beta-binomial distribution over all possible event counts, including ties."""
    if n <= 0 or alpha <= 0 or beta <= 0 or operator not in ('<=', '>='):
        raise ValueError('Invalid forecast parameters')
    # Adjacent probability ratios avoid enormous factorials.
    logs = [0.0]
    for k in range(n):
        logs.append(logs[-1] + log((n-k)*(alpha+k)/((k+1)*(beta+n-k-1))))
    peak = max(logs)
    weights = [exp(x-peak) for x in logs]
    total = fsum(weights)
    cutoff = Decimal(str(limit))*n/100
    if not 0 <= cutoff <= n:
        raise ValueError('Invalid percentage')
    if operator == '<=':
        passing = weights[:int(cutoff.to_integral_value(rounding=ROUND_FLOOR))+1]
    else:
        passing = weights[int(cutoff.to_integral_value(rounding=ROUND_CEILING)):]
    def quantile(p):
        cumulative = 0.0
        for i, w in enumerate(weights):
            cumulative += w
            if cumulative >= p*total:
                return i
        return n
    low, high = quantile(.025), quantile(.975)
    return dict(expected_pct=round(100*alpha/(alpha+beta), 5),
                interval_95_counts=[low,high],
                interval_95_pct=[round(100*x/n, 4) for x in (low,high)],
                probability_meeting_limit=round(fsum(passing)/total, 7))


def fit(reports):
    """Empirical Bayes. Each delivery has its own rate drawn from a shared Beta."""
    size = len(reports)
    rates = [x['numerator']/x['denominator'] for x in reports]
    mean = fsum(rates)/size
    variance = fsum((r-mean)**2 for r in rates)/(size-1)
    inv_n = fsum(1/x['denominator'] for x in reports)/size
    # Var(Y/n) = mu(1-mu) * (E[1/n] + rho*(1-E[1/n])).
    # Bound precision by one median cohort to avoid collapsing to a point.
    cap = sorted(x['denominator'] for x in reports)[size//2]
    if mean in (0,1):
        return .5+cap*mean, .5+cap*(1-mean)
    rho = (variance/(mean*(1-mean))-inv_n)/(1-inv_n)
    precision = cap if rho <= 0 else min(cap, max(1., 1/rho-1))
    return mean*precision, (1-mean)*precision


def forecast(archive, request, delivery, target, cutoff):
    """Use other eligible cases only. Never fall back to another country or client."""
    if cutoff > request['as_of']:
        raise ValueError('Forecast cutoff exceeds request date')
    scope = delivery['scope']
    n = target['denominator']
    result = dict(case_id=request['case_id'], delivery_id=delivery['delivery_id'],
                  as_of=cutoff, metric=target['metric'], window_days=target['window_days'],
                  denominator=n, operator=request['secondary_operator'],
                  limit_pct=float(request['secondary_limit_pct']), advisory_only=True)
    if (not n or n < 1 or target['metric'] != request['secondary_metric']
            or scope['case_id'] != request['case_id'] or not scope['eligible']
            or delivery['delivery_date'] > cutoff or delivery['ad']['ad_source'] != 'campaign'
            or delivery['ad']['campaign_id'] != request['campaign_id']):
        return dict(result, status='unsupported')
    history = []
    for d in archive.deliveries.values():
        s = archive.scopes[d['scope_id']]
        ad = archive.ads[d['ad_id']]
        if (s['case_id']==request['case_id'] or not s['eligible'] or d['delivery_date']>cutoff
                or s['country']!=scope['country'] or ad['ad_source']!='campaign'
                or ad['campaign_id']!=request['campaign_id']):
            continue
        records = archive.tables['secondary_reports'].get(d['delivery_id'], [])
        visible = [x for x in records if x['reported_on']<=cutoff and x['metric']==target['metric']]
        if not visible:
            continue
        # Select latest before checking completeness. Pending revisions supersede older passes.
        x = sorted(visible,key=lambda row:row['reported_on'])[-1]
        if (x['window_days']!=target['window_days'] or x['numerator'] is None
                or (x.get('settles_on') or '')>cutoff or (x['denominator'] or 0)<2
                or not 0<=x['numerator']<=x['denominator']):
            continue
        history.append((s,x))
    for fields in [('channel','audience'), ('channel',), ()]:
        reports = [x for s,x in history if all(s[k]==scope[k] for k in fields)]
        if len(reports)>=5:
            break
    result.update(history_count=len(reports), source_ids=[x['report_id'] for x in reports])
    if len(reports)<5:
        return dict(result, status='insufficient_history')
    a,b = fit(reports)
    pooled = 100*sum(x['numerator'] for x in reports)/sum(x['denominator'] for x in reports)
    return dict(result, status='estimated', matched_on=['campaign','country','metric','window_days',*fields],
                alpha=a,beta=b,pooled_pct=pooled, **predictive(a,b,n,result['operator'],result['limit_pct']))


def pending(archive, trace):
    request = trace['request']
    estimates = []
    for d in trace['deliveries']:
        x = latest(d,request)[1]
        if not x or x['numerator'] is not None:
            continue
        if any(d['delivery_id'] in c['metric']['delivery_ids'] and
               c['metric']['secondary']['status']=='partial_window' for c in trace['options']):
            estimates.append(dict(case_id=request['case_id'],delivery_id=d['delivery_id'],
                                  status='use_partial_bounds',advisory_only=True,report_id=x['report_id']))
            continue
        result = forecast(archive,request,d,x,request['as_of'])
        estimates.append(dict(result, report_id=x['report_id']))
    return estimates
