"""End-to-end checks for catalog replay and test recommendations."""
import unittest
from copy import deepcopy
from archive import Archive, DATA, rows
from catalog_model import CatalogModel, combine
from main import plan
from evaluation.main import audit_controls


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = Archive()
        cls.predictor = CatalogModel(cls.archive)
        cls.predictor.publication = {x['report_id']:x['reported_on']
            for reports in cls.archive.tables['outcome_reports'].values() for x in reports}
        cls.requests = rows(DATA/'marketing_requests.csv')

    def test_coverage_and_missing(self):
        self.assertEqual(len({x['key'] for x in self.predictor.records}),200)
        self.assertEqual(combine({'gemini':{'a':-1,'b':2,'c':-1},
                                  'codex':{'a':0,'b':1,'c':-1}}),{'a':0,'b':1.5})

    def test_dated_controls(self):
        reviewed = 0
        for r in self.requests:
            if 'draft creative question' not in r['question']:
                continue
            baseline,_ = plan(self.archive,r)
            out,t = plan(self.archive,r,predictor=self.predictor)
            self.assertEqual(baseline['allocations_json'],out['allocations_json'])
            if 'shared cap covers' in r['question']:
                self.assertEqual(baseline['comparisons_json'],out['comparisons_json'])
            if 'test_control' in t:
                audit_controls(self.archive,t,out,self.predictor)
                corruption = deepcopy(t)
                corruption['test_control']['expected'] += 50
                with self.assertRaises(ValueError):
                    audit_controls(self.archive,corruption,out,self.predictor)
                reviewed += 1
        self.assertGreater(reviewed,0)
