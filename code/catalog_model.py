"""Replay frozen, outcome-blind annotations and fit dated creative models locally."""
import json
from pathlib import Path
from statistics import mean

from creative_features import assets, FOLDER
from creative_backtest import examples, evaluate, summary, vector, fit, predict, label

MODEL_DATA = Path(__file__).with_name('catalog_features.json')


def combine(pair):
    scores = {}
    for name in pair['gemini']:
        known = [v[name] for v in pair.values() if v[name]>=0]
        if known:
            scores[name] = mean(known)
    return scores


class CatalogModel:
    def __init__(self, archive):
        self.archive = archive
        saved = json.loads(MODEL_DATA.read_text())
        self.stats = saved['visuals']
        paths,_ = assets(archive.ads.values(),False)
        self.records = list(examples(archive,paths))
        self.by_id = {x['id']:x for x in self.records}
        self.ratings = {x['id']:combine(saved['annotations'][x['key']]) for x in self.records}
        self.vectors = {x['id']:vector(x,self.stats,True,self.ratings) for x in self.records}
        self.months = {}

    def train(self,cutoff):
        if cutoff not in self.months:
            history = [(x,label(self.archive,x,cutoff)) for x in self.records if x['day']<cutoff]
            train = [(x,y) for x,y in history if y]
            model = None
            if len(train)>=30:
                model = fit([self.vectors[x['id']] for x,y in train],[y[1] for x,y in train])
            self.months[cutoff] = model,train
        return self.months[cutoff]

    def control(self,option):
        """Use a pre-delivery estimate only when the source history supports the control."""
        m = option['metric']
        group = [self.by_id[did] for did in m['delivery_ids'] if did in self.by_id]
        if len(group)!=len(m['delivery_ids']) or not m['qualifying_outcomes']:
            return
        first = min(group,key=lambda x:x['day'])
        cutoff = first['day'][:7]+'-01'
        model,train = self.train(cutoff)
        if not model:
            return
        event = first['request']['success_event']
        matched = [x for x,y in train if x['request']['success_event']==event]
        if not matched or (first['media'] and not any(set(first['media']).intersection(x['media']) for x in matched)):
            return
        n = sum(self.archive.deliveries[x['id']]['impressions'] for x in group)
        if not n:
            return
        return dict(ad=option['ad'],scope=option['scope'],delivery=first['id'],before=cutoff,
                    reports=[y[0] for x,y in train],matched=len(matched),impressions=n,
                    expected=round(predict(model,self.vectors[first['id']]),4),
                    observed=round(1000*m['qualifying_outcomes']/n,4),
                    ratings=self.ratings[first['id']])


def backtest(archive):
    model = CatalogModel(archive)
    folder = FOLDER/'catalog_test'
    folder.mkdir(exist_ok=True,parents=True)
    results = list(evaluate(archive,model.records,model.stats,model.ratings,folder))
    (folder/'predictions.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in results))
    report = summary(results,full=True)
    # Check the deployment setting too, including later flights of familiar ads.
    # Compare all three models on the same dated, settled deliveries.
    followups = []
    alternatives = {}
    for x in model.records:
        y = label(archive,x)
        cutoff = x['day'][:7]+'-01'
        if not y or x['launch']:
            continue
        full,train = model.train(cutoff)
        if not full:
            continue
        history = [row for row,_ in train if row['request']['success_event']==x['request']['success_event']]
        if not history or (x['media'] and not any(set(x['media']).intersection(row['media']) for row in history)):
            continue
        if cutoff not in alternatives:
            alternatives[cutoff] = [fit([vector(row,model.stats,creative) for row,_ in train],
                                        [z[1] for _,z in train]) for creative in (False,True)]
        context,local = alternatives[cutoff]
        followups.append(dict(delivery=x['id'],actual=y[1],report=y[0],before=cutoff,
                              context=predict(context,vector(x,model.stats,False)),
                              local=predict(local,vector(x,model.stats)),
                              combined=predict(full,model.vectors[x['id']])))
    (folder/'followups.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in followups))
    report += f'\n## Later flights with comparable history ({len(followups)} deliveries)\n\n'
    for k in ('context','local','combined'):
        error = mean(abs(x['actual']-x[k]) for x in followups)
        report += f'- {k.title()} MAE per delivery was {error:.4f}.\n'
    (folder/'report.md').write_text(report)
    print(report)


if __name__=='__main__':
    import argparse
    from archive import Archive
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',action='store_true')
    args = parser.parse_args()
    archive = Archive()
    if args.freeze:
        from catalog import export
        paths,stats = assets(archive.ads.values())
        export(archive,paths,stats,MODEL_DATA)
    backtest(archive)
