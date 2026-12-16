"""Read the release once. Only dated, case-scoped records cross the tool boundary."""
import csv
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'dataset'


def rows(path):
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def index(records, key):
    result = defaultdict(list)
    for item in records:
        result[item[key]].append(item)
    return result


class Archive:
    def __init__(self):
        self.briefs = {}
        for path in sorted((DATA / 'campaign_briefs').glob('*.md')):
            brief = path.read_text(encoding='utf-8')
            self.briefs[re.search(r'campaign_\d+', brief)[0]] = brief

        def table(name):
            uri = (DATA / (name + '.sqlite')).as_uri() + '?mode=ro&immutable=1'
            db = sqlite3.connect(uri, uri=True)
            db.row_factory = sqlite3.Row
            try:
                return list(map(dict, db.execute('SELECT * FROM ' + name)))
            finally:
                db.close()

        self.ads = {a['ad_id']: a for a in table('ads')}
        self.scopes = {a['scope_id']: a for a in table('case_scopes')}
        self.cases = index(self.scopes.values(), 'case_id')
        self.deliveries = {a['delivery_id']: a for a in table('delivery_report')}
        self.by_scope = index(self.deliveries.values(), 'scope_id')
        self.limits = index(table('ad_limits'), 'scope_id')
        self.tables = {name: index(table(name), 'delivery_id') for name in
                       ('outcome_reports', 'secondary_reports', 'ab_tests', 'video_segment_metrics')}

    def retrieve(self, request):
        cutoff = request['as_of']
        deliveries = [d for s in self.cases[request['case_id']]
                      for d in self.by_scope[s['scope_id']]]
        for ref in re.findall(r'delivery_\d+', request['question']):
            if self.deliveries[ref] not in deliveries:
                deliveries.append(self.deliveries[ref])
        results = []
        for d in deliveries:
            if d['delivery_date'] > cutoff:
                continue
            sid, did, aid = d['scope_id'], d['delivery_id'], d['ad_id']
            reports = {k: sorted((r for r in t[did] if r['reported_on'] <= cutoff),
                                 key=lambda r: r['reported_on']) for k, t in self.tables.items()}
            limits = [r for r in self.limits[sid] if r['ad_id'] == aid
                      and max(r['effective_on'], r['reported_on']) <= cutoff]
            limit = max(limits, key=lambda r: (r['effective_on'], r['reported_on']), default={})
            results.append(dict(d, scope=self.scopes[sid], ad=self.ads[aid], limit=limit, **reports))
        peers = [a for a in self.ads.values() if a['ad_source'] == 'peer'
                 and a['brand'] in request['question'] and a['campaign_id'] == request['campaign_id']]
        return dict(request=request, peers=peers, brief=self.briefs[request['campaign_id']], deliveries=results)
