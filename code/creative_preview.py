"""Estimate prelaunch qualifying outcomes for a local ad in a known campaign scope."""
import argparse
from datetime import date
import json
from pathlib import Path
from archive import Archive, DATA, rows
from creative_backtest import examples, label, vector, fit, predict
from creative_features import assets, identity


def preview(archive, path, visual=True):
    data = json.loads(path.read_text())
    scope = archive.scopes[data['scope_id']]
    if not scope['eligible']:
        raise ValueError('Choose an eligible campaign scope')
    request = next(r for r in rows(DATA/'marketing_requests.csv') if r['case_id']==scope['case_id'])
    day = date.fromisoformat(data['launch_date']).isoformat()
    ad = dict(ad_copy=data.get('copy'),cta=data.get('cta'),media_path='\n'.join(data.get('media',[])))
    if not ad['ad_copy'] and not ad['media_path']:
        raise ValueError('Supply copy or media')
    paths,stats = assets(archive.ads.values(),visual)
    new_paths,new_stats = assets([ad],visual,path.parent)
    key,media = identity(ad,new_paths)
    stats.update(new_stats)
    target = dict(ad=ad,scope=scope,request=request,key=key,media=media)
    cutoff = day[:7]+'-01'
    train = []
    for x in examples(archive,paths):
        if x['day']>=cutoff or x['key']==key:
            continue
        y = label(archive,x,cutoff)
        if y:
            train.append((x,y))
    if len(train)<30 or not any(x['request']['success_event']==request['success_event'] for x,y in train):
        raise ValueError('Insufficient history for this launch month or qualifying event')
    estimates = {}
    for name in ('context','creative'):
        use = name=='creative'
        model = fit([vector(x,stats,use) for x,y in train],[y[1] for x,y in train])
        estimates[name] = predict(model,vector(target,stats,use))
    return dict(event=request['success_event'],reports_before=cutoff,history=len(train),
                outcomes_per_1000_impressions=estimates,
                shared_media_in_training=any(set(media).intersection(x['media']) for x,y in train),
                advisory_only=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    parser.add_argument('--copy-only',action='store_true')
    args = parser.parse_args()
    print(json.dumps(preview(Archive(),args.file,not args.copy_only),indent=2))
