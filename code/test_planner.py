"""Regression checks use worked allocations and adversarial edits to in-memory copies."""
import copy
import json
import unittest

from archive import Archive, DATA, rows
from evaluation.main import review
from main import plan
from metrics import latest


def amounts(items):
    return sorted((a['ad_variant_id'],a['scope']['scope_id'],a['allocation_usd']) for a in items)


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = Archive()
        cls.requests = rows(DATA/'marketing_requests.csv')

    def test_all_worked_allocations(self):
        solutions = {x['case_id']:x for x in rows(DATA/'sample_output.csv')}
        self.assertEqual(len(solutions),37)
        for r in rows(DATA/'sample_marketing_requests.csv'):
            with self.subTest(case=r['case_id']):
                expected = solutions[r['case_id']]
                got = plan(self.archive,r)[0]['allocations_json']
                self.assertEqual(amounts(got),amounts(json.loads(expected['allocations_json'])))
                self.assertEqual(float(r['budget_usd'])-sum(a['allocation_usd'] for a in got),
                                 float(expected['unallocated_budget_usd']))

    def test_newer_pending_review_supersedes_pass(self):
        r = next(x for x in self.requests if 'practice-organization audit' in x['question'])
        ds = self.archive.retrieve(r)['deliveries']
        d = next(x for x in ds if any(z['numerator'] is None for z in x['secondary_reports']))
        self.assertIsNone(latest(d,r)[1]['numerator'])
        out,_ = plan(self.archive,r)
        self.assertNotIn(d['ad_id'],[a['ad_variant_id'] for a in out['allocations_json']])

    def test_fixed_options_are_whole(self):
        for r in self.requests:
            if 'three fixed booking options' in r['question']:
                out,t = plan(self.archive,r)
                self.assertEqual(len(out['allocations_json']),2)
                self.assertEqual(out['unallocated_budget_usd'],20 if '12%' in r['question'] else 0)
                self.assertEqual(len(t['forecasts']),4)

    def test_mutations(self):
        r = next(x for x in self.requests if 'New York placement quote' in x['question'])
        out,t = plan(self.archive,r)
        review(self.archive,r,t,out)
        for mutation in ('budget','future','outcomes','cost','citation'):
            with self.subTest(mutation=mutation):
                trace = copy.deepcopy(t)
                record = trace['decision']
                if mutation=='budget':
                    record['unallocated_budget_usd']+=1
                if mutation=='future':
                    trace['deliveries'][0]['delivery_date']='2099-01-01'
                if mutation=='outcomes':
                    record['decision_metrics_json'][0]['qualifying_outcomes']+=1
                if mutation=='cost':
                    record['comparisons_json'][-1]['fits_budget']=False
                if mutation=='citation':
                    record['evidence_refs_json'].pop(0)
                with self.assertRaises(ValueError):
                    review(self.archive,r,trace,record)


if __name__=='__main__':
    unittest.main()
