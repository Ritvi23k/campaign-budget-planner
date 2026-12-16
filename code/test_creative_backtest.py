import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from archive import Archive
from creative_backtest import examples, evaluate, label, vector, fit, predict
from creative_features import assets, identity


class LaunchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = Archive()
        cls.paths,_ = assets(cls.archive.ads.values(),False)
        cls.records = list(examples(cls.archive,cls.paths))

    def test_content_grouping(self):
        x = self.records[0]
        ad = dict(x['ad'],ad_id='other',ad_copy='  '+x['ad']['ad_copy'].upper())
        self.assertEqual(identity(ad,self.paths)[0],x['key'])
        for x in self.records:
            if x['launch']:
                earlier = [d for d in self.archive.deliveries.values() if d['delivery_date']<x['day']]
                for d in earlier:
                    key,media = identity(self.archive.ads[d['ad_id']],self.paths)
                    self.assertNotEqual(key,x['key'])
                    if x['fresh']:
                        self.assertTrue(set(media).isdisjoint(x['media']))

    def test_no_performance_features(self):
        x = self.records[0]
        altered = dict(x,impressions=100,clicks=50,spend_usd=99,
                       request=dict(x['request'],question='unavailable',budget_usd=100))
        self.assertEqual(vector(x,{}),vector(altered,{}))

    def test_future_results_only_change_scoring(self):
        archive = deepcopy(self.archive)
        with TemporaryDirectory() as tmp:
            first = next(evaluate(archive,self.records,{},{},Path(tmp)))
            for reports in archive.tables['outcome_reports'].values():
                for y in reports:
                    if y['reported_on']>=first['cutoff'] and y['count'] is not None:
                        y['count'] += 123
            changed = next(evaluate(archive,self.records,{},{},Path(tmp)))
            self.assertNotEqual(first['actual'],changed['actual'])
            self.assertEqual(dict(first,actual=changed['actual']),changed)

    def test_report_cutoffs(self):
        x = next(x for x in self.records if label(self.archive,x))
        self.assertIsNone(label(self.archive,x,x['day']))
        hidden = dict(x,request=dict(x['request'],as_of='2000-01-01'))
        self.assertIsNone(label(self.archive,hidden))

    def test_constant_model(self):
        self.assertAlmostEqual(predict(fit([{},{}],[2,2]),{'unknown':1}),2)
