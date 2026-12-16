"""Offline tests for probability, isolation, cutoff and holdout behavior."""
import unittest
from copy import deepcopy
from archive import Archive, DATA, rows
from backtest import evaluate
from main import plan
from risk import pending, predictive, fit


class RiskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = Archive()
        cls.requests = {r['case_id']:r for r in rows(DATA/'marketing_requests.csv')}

    def test_inclusive_thresholds(self):
        # Beta(1,1) gives equal mass to each possible event count.
        for op in ('<=','>='):
            self.assertEqual(predictive(1,1,4,op,50)['probability_meeting_limit'],.6)
        self.assertEqual(predictive(1,1,4,'<=',49.99)['probability_meeting_limit'],.4)
        self.assertEqual(predictive(1,1,4,'>=',50.01)['probability_meeting_limit'],.4)
        self.assertEqual(predictive(1,1,4,'<=',0)['probability_meeting_limit'],.2)
        self.assertEqual(predictive(1,1,4,'>=',100)['probability_meeting_limit'],.2)

    def test_extreme_cohorts(self):
        for k in (0,100):
            a,b = fit([dict(numerator=k,denominator=100)]*5)
            result = predictive(a,b,2000,'>=',90)
            self.assertTrue(0<result['expected_pct']<100)
            self.assertTrue(0<=result['probability_meeting_limit']<=1)

    def test_future_and_current_case_isolation(self):
        archive = deepcopy(self.archive)
        request = self.requests['case_85']
        decision,trace = plan(archive,request)
        before = deepcopy(trace)
        estimate, = pending(archive,trace)
        self.assertEqual(trace,before)
        self.assertEqual(estimate['status'],'estimated')
        for did,reports in archive.tables['secondary_reports'].items():
            for report in reports:
                if report['reported_on']>request['as_of']:
                    report['numerator']=0
        after,new_trace = plan(archive,request)
        self.assertEqual(after,decision)
        self.assertEqual(pending(archive,new_trace),[estimate])
        for d in new_trace['deliveries']:
            if d['delivery_id']!=estimate['delivery_id']:
                for x in d['secondary_reports']:
                    x['numerator']=0
        self.assertEqual(pending(archive,new_trace),[estimate])
        self.assertNotIn('ad_174',[x['ad_variant_id'] for x in decision['allocations_json']])

    def test_pending_revision_removes_old_evidence(self):
        archive = deepcopy(self.archive)
        request = self.requests['case_85']
        _,trace = plan(archive,request)
        source = pending(archive,trace)[0]['source_ids'][0]
        records = next(v for v in archive.tables['secondary_reports'].values()
                       if any(x['report_id']==source for x in v))
        current = next(x for x in records if x['report_id']==source)
        records.append(dict(current,reported_on=request['as_of'],numerator=None,report_id='revision'))
        self.assertNotIn(source,pending(archive,trace)[0]['source_ids'])

    def test_temporal_backtest(self):
        reports = {x['report_id']:x for v in self.archive.tables['secondary_reports'].values() for x in v}
        results = list(evaluate(self.archive,self.requests.values()))
        statuses = {x['case_id']:x['status'] for x in results if x['cohort']=='pending'}
        self.assertEqual(statuses['case_189'],'insufficient_history')
        self.assertEqual(statuses['case_642'],'use_partial_bounds')
        for x in results:
            if 'label_date' in x:
                self.assertGreater(x['label_date'],x['as_of'])
            for key in x.get('source_ids',[]):
                y = reports[key]
                d = self.archive.deliveries[y['delivery_id']]
                self.assertLessEqual(y['reported_on'],x['as_of'])
                self.assertLessEqual(d['delivery_date'],x['as_of'])
                self.assertNotEqual(self.archive.scopes[d['scope_id']]['case_id'],x['case_id'])
                self.assertEqual(y['metric'],x['metric'])
                self.assertEqual(y['window_days'],x['window_days'])


if __name__=='__main__':
    unittest.main()
