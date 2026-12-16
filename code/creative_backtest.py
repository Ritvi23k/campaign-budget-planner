"""First-day forecasts for previously unseen ads. Never used to authorize allocations."""
import argparse
import json
from statistics import mean
from archive import Archive, DATA, rows
from creative_features import FOLDER, assets, features, identity, pilot
from metrics import latest


def examples(archive, paths):
    requests = {r['case_id']:r for name in ('marketing_requests','sample_marketing_requests')
                for r in rows(DATA/(name+'.csv'))}
    seen, assets_seen = {}, {}
    for d in sorted(archive.deliveries.values(),key=lambda d:(d['delivery_date'],d['delivery_id'])):
        day = d['delivery_date']
        ad = archive.ads[d['ad_id']]
        key,media = identity(ad,paths)
        seen.setdefault(key,day)
        for k in media:
            assets_seen.setdefault(k,day)
        scope = archive.scopes[d['scope_id']]
        r = requests.get(scope['case_id'])
        if (not r or ad['ad_source']!='campaign' or not scope['eligible']
                or day>r['as_of'] or ad['campaign_id']!=r['campaign_id']):
            continue
        yield dict(launch=day==seen[key],id=d['delivery_id'],day=day,key=key,media=media,scope=scope,ad=ad,
                   fresh=bool(media) and all(assets_seen[k]==day for k in media),request=r)


def label(archive, x, before=None):
    r = x['request']
    reports = sorted((y for y in archive.tables['outcome_reports'][x['id']]
                      if y['reported_on']<=r['as_of'] and (not before or y['reported_on']<before)),
                     key=lambda y:y['reported_on'])
    report = latest(dict(outcome_reports=reports,secondary_reports=[]),r)[0]
    n = archive.deliveries[x['id']]['impressions']
    if n and report.get('count') is not None:
        return report['report_id'],1000*report['count']/n


def vector(x, stats, creative=True, ratings=None):
    scope = x['scope']
    v = {k+'='+str(scope[k]):1. for k in ('country','language','channel','age_band','device','audience')}
    v['event='+x['request']['success_event']] = 3.
    if creative:
        v.update(features(x['ad'],scope['audience'],x['media'],stats))
    if ratings:
        for k,val in ratings.get(x['id'],{}).items():
            if val>=0:
                v['rated_'+k] = val-1
    return v


def fit(inputs, targets, penalty=10):
    """Sparse coordinate descent on log1p rates, unpenalized intercept."""
    from math import log1p
    columns = {}
    for i,row in enumerate(inputs):
        for k,val in row.items():
            if val:
                columns.setdefault(k,[]).append((i,val))
    residual = list(map(log1p,targets))
    weights = dict.fromkeys(columns,0.)
    intercept = 0.
    for _ in range(150):
        shift = sum(residual)/len(residual)
        intercept += shift
        residual = [v-shift for v in residual]
        largest = abs(shift)
        for k,col in columns.items():
            delta = (sum(residual[i]*v for i,v in col)-penalty*weights[k]) / (
                penalty+sum(v*v for _,v in col))
            weights[k] += delta
            largest = max(largest,abs(delta))
            for i,v in col:
                residual[i] -= delta*v
        if largest<1e-7:
            break
    return intercept,weights


def predict(model, row):
    from math import expm1
    intercept,weights = model
    return max(0.,expm1(intercept+sum(weights.get(k,0)*v for k,v in row.items())))


def evaluate(archive, records, stats, ratings, folder=FOLDER):
    from collections import defaultdict
    months = defaultdict(list)
    for x in records:
        if x['launch']:
            months[x['day'][:7]+'-01'].append(x)
    vectors = {name:{x['id']:vector(x,stats,name!='context',ratings if name=='pilot' else None)
                     for x in records} for name in (['context','creative','pilot'] if ratings
                                                    else ['context','creative'])}
    for cutoff,targets in months.items():
        history = [(x,label(archive,x,cutoff)) for x in records if x['day']<cutoff]
        train = [(x,y) for x,y in history if y]
        if len(train)<30:
            continue
        assert not {x['key'] for x,y in train}.intersection(x['key'] for x in targets)
        models = {k:fit([v[x['id']] for x,y in train],[y[1] for x,y in train])
                  for k,v in vectors.items()}
        sources = [y[0] for x,y in train]
        (folder/(cutoff+'.json')).write_text(json.dumps(dict(reports=sources,models=models)))
        for x in targets:
            did = x['id']
            estimates = {k:predict(m,vectors[k][did]) for k,m in models.items()
                         if k!='pilot' or did in ratings}
            actual = label(archive,x)
            if actual:
                yield dict(delivery=did,day=x['day'],key=x['key'],fresh=x['fresh'],
                           ad=x['ad']['ad_id'],campaign=x['ad']['campaign_id'],cutoff=cutoff,
                           history=len(train),report=actual[0],actual=actual[1],**estimates)


def summary(results,full=False):
    lines = ['# First-day qualifying outcomes per 1,000 impressions','',
             'Mean absolute error, weighting each creative equally within each slice. Lower is better.',
             '', '| Slice | Ads | Deliveries | Reference | MAE | Challenger | MAE | Error reduction |',
             '|---|---:|---:|---|---:|---|---:|---:|']
    sensitivity = []
    slices = [
        ('Unseen creative',results,'context','creative'),
        ('Unseen media',[x for x in results if x['fresh']],'context','creative'),
        ('Dual-provider subset',[x for x in results if 'pilot' in x],'creative','pilot')]
    if full:
        slices.pop()
        for title,group in [('All',results),('Unseen media',[x for x in results if x['fresh']]),
                            ('Reused media or text',[x for x in results if not x['fresh']])]:
            for base in ('context','creative'):
                slices.append((title,group,base,'pilot'))
    for title,group,base,other in slices:
        keys = set(x['key'] for x in group)
        if not keys:
            continue
        def mae(k):
            return mean(mean(abs(x['actual']-x[k]) for x in group if x['key']==key) for key in keys)
        a,b = mae(base),mae(other)
        change = f'{1-b/a:+.2%}' if a else 'n/a'
        lines.append(f'| {title} | {len(keys)} | {len(group)} | {base} | {a:.4f} | {other} | {b:.4f} | {change} |')
        campaigns = sorted({x['campaign'] for x in group})
        if len(campaigns)>1:
            changes = []
            for campaign in campaigns:
                subset = [x for x in group if x['campaign']!=campaign]
                errors = {}
                for model in (base,other):
                    errors[model] = mean(mean(abs(x['actual']-x[model]) for x in subset if x['key']==key)
                                         for key in {x['key'] for x in subset})
                if errors[base]:
                    changes.append(1-errors[other]/errors[base])
            if changes:
                sensitivity.append(f'- {title}, {other} vs {base} ({len(campaigns)} campaigns) ranges from '
                                   f'{min(changes):+.2%} to {max(changes):+.2%}.')
    lines += ['', 'Error reduction after omitting each campaign from scoring in turn', '',*sensitivity,
              '','Each fold uses reports available before the launch month and by the source request cutoff.',
              'Context includes success event and placement/audience. Creative adds local copy and media features.',
              'Pilot adds averaged Gemini and Codex scores where available. The small sample is exploratory.',
              'These are historical associations. They do not establish causal effects or clear spending limits.']
    if full:
        lines[-2] = 'Combined adds averaged Gemini and Codex catalog scores. Audience overlap is computed locally.'
        lines = [line.replace('pilot','combined') for line in lines]
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot',choices=['gemini','codex','both'])
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--copy-only',action='store_true')
    args = parser.parse_args()
    if args.copy_only and args.pilot:
        parser.error('Pilot needs media previews')
    archive = Archive()
    paths,stats = assets(archive.ads.values(),not args.copy_only)
    records = list(examples(archive,paths))
    launches = [x for x in records if x['launch']]
    ratings = {}
    if args.pilot:
        providers = ['gemini','codex'] if args.pilot=='both' else [args.pilot]
        batches = [pilot(launches,stats,p,not args.live) for p in providers]
        if len(batches)==1:
            print('Rated',len(batches[0]),'ads')
            raise SystemExit()
        for did,item in batches[0].items():
            ratings[did] = {}
            for k in item['scores']:
                known = [b[did]['scores'][k] for b in batches if b[did]['scores'][k]>=0]
                if known:
                    ratings[did][k] = mean(known)
    folder = FOLDER/('dual' if ratings else 'copy' if args.copy_only else 'local')
    folder.mkdir(exist_ok=True)
    results = list(evaluate(archive,records,stats,ratings,folder))
    (folder/'predictions.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in results))
    report = summary(results)
    (folder/'report.md').write_text(report)
    print(report)
