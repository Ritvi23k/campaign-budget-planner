"""Run offline historical audit forecasts. Future labels are used only for scoring."""
from datetime import date, timedelta
from archive import Archive, DATA, ROOT, rows
from main import compact, plan
from metrics import latest
from risk import forecast, pending


def score(prediction, label):
    if prediction['status']!='estimated' or not label or label['numerator'] is None:
        return prediction
    if label['denominator']!=prediction['denominator'] or label['window_days']!=prediction['window_days']:
        return dict(prediction, label_mismatch=True)
    k = label['numerator']
    actual = 100*k/label['denominator']
    limit = prediction['limit_pct']
    passed = actual<=limit if prediction['operator']=='<=' else actual>=limit
    low,high = prediction['interval_95_counts']
    return dict(prediction,label_id=label['report_id'],label_date=label['reported_on'],
                actual_pct=actual,passed=passed,covered=low<=k<=high,
                error=abs(actual-prediction['expected_pct']),
                pooled_error=abs(actual-prediction['pooled_pct']),
                brier=(prediction['probability_meeting_limit']-passed)**2)


def evaluate(archive, requests):
    for r in requests:
        _,t = plan(archive,r)
        forecasts = {x['delivery_id']:x for x in pending(archive,t)}
        for d in t['deliveries']:
            did = d['delivery_id']
            x = latest(d,r)[1]
            if not x or d['scope']['case_id']!=r['case_id'] or not d['scope']['eligible']:
                continue
            if did in forecasts:
                result = forecasts[did]
                later = [y for y in archive.tables['secondary_reports'][did]
                         if y['metric']==x['metric'] and y['reported_on']>r['as_of']]
                label = sorted(later,key=lambda y:y['reported_on'])[-1] if later else None
                yield dict(score(result,label), cohort='pending')
            elif x['numerator'] is not None and x['denominator']:
                # Condition on the eventual sample size. Hide the entire case from fitting.
                cutoff = (date.fromisoformat(x['reported_on'])-timedelta(days=1)).isoformat()
                if cutoff<d['delivery_date']:
                    continue
                target = {k:x[k] for k in ('metric','window_days','denominator')}
                result = forecast(archive,r,d,target,cutoff)
                if result['status']!='unsupported':
                    yield dict(score(result,x),cohort='masked')


def summary(records):
    lines = ['# Secondary audit backtest','',
             'Errors are absolute percentage points averaged per delivery. Lower is better.',
             'Brier measures squared probability error for passing the limit. Lower is better.',
             'Coverage is the fraction of observed counts inside the nominal 95% prediction interval.',
             '', '| Cohort | Candidates | Estimated | Scored | Bayes MAE | Pooled MAE | Coverage | Brier |',
             '|---|---:|---:|---:|---:|---:|---:|---:|']
    for cohort in ('pending','masked'):
        group = [x for x in records if x['cohort']==cohort]
        scored = [x for x in group if 'actual_pct' in x]
        count = sum(x['status']=='estimated' for x in group)
        def avg(key):
            return sum(x[key] for x in scored)/len(scored)
        values = (f"{avg('error'):.3f} | {avg('pooled_error'):.3f} | {avg('covered'):.1%} | {avg('brier'):.3f}"
                  if scored else '— | — | — | —')
        lines.append(f'| {cohort} | {len(group)} | {count} | {len(scored)} | {values} |')
    lines.extend(['','Pending uses the actual request cutoff. Masked hides a completed result one day',
                  'before publication, assuming its final denominator is known. Both exclude the entire',
                  'target case. Scoring alone reads later labels. The pooled benchmark divides total events',
                  'by total trials in the same history. Neither result verifies eligibility.','',
                  '| Pending case | Status | History | Expected | 95% range | Chance of meeting limit | Later observed |',
                  '|---|---|---:|---:|---:|---:|---:|'])
    for x in records:
        if x['cohort']!='pending':
            continue
        row = f"| {x['case_id']} | {x['status']} | {x.get('history_count','—')} | "
        if x['status']=='estimated':
            lo,hi = x['interval_95_pct']
            row += f"{x['expected_pct']:.2f}% | {lo:.2f}–{hi:.2f}% | {x['probability_meeting_limit']:.1%} | "
        else:
            row += '— | — | — | '
        lines.append(row+(f"{x['actual_pct']:.2f}% |" if 'actual_pct' in x else '— |'))
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    results = list(evaluate(Archive(),rows(DATA/'marketing_requests.csv')))
    folder = ROOT/'.planner'/'backtest'
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'predictions.jsonl').write_text(''.join(compact(x)+'\n' for x in results), encoding='utf-8')
    report = summary(results)
    (folder/'report.md').write_text(report, encoding='utf-8')
    print(report)
