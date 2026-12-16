"""Offline checks for the common scoring rules and proposal boundary."""
import unittest
from unittest.mock import patch
from agent_variants import generate
from archive import Archive, DATA, rows
from compare_agents import requests, retryable
from compare_report import packet, number_check


class Proposal:
    def __init__(self, usd):
        self.usd = usd

    def ask(self,task,instruction,data,schema):
        assert task=='propose_plan' and 'allocations' not in data
        c = next(c for c in data['options'] if not c['rejected'])
        return dict(bookings=[dict(ad=c['ad'],scope=c['scope'],usd=self.usd)],draft={})


class CompareTests(unittest.TestCase):
    def test_matched_cases(self):
        suite = requests()
        self.assertEqual(len(set(x['case_id'] for x in suite)),47)
        self.assertFalse(any('allocations_json' in r for r in suite))

    def test_no_optimizer_substitution(self):
        archive = Archive()
        trace = archive.retrieve(rows(DATA/'sample_marketing_requests.csv')[1])
        trace['specification'] = dict(rules=[],needs_test=False)
        for d in trace['deliveries']:
            d['interpretation'] = dict(check=None,observations=[],rules=[])
        with patch('agent_variants.finish',return_value=({},{})) as writer:
            result = {}
            generate(archive,trace,Proposal(1),None,result)
            self.assertEqual(writer.call_args.args[1][0]['allocation_usd'],1)
            self.assertNotIn('audit_forecasts',result)
            for amount in [0,-1,1.234]:
                with self.assertRaises(ValueError):
                    generate(archive,trace,Proposal(amount),None,{})

    def test_rejected_proposal_scores_no_delivery_credit(self):
        gold = dict(allocations_json=[],unallocated_budget_usd=100,comparisons_json=[])
        r = {'case_id':'example'}
        result = dict(calls=[],seconds=1,B=dict(error='ValueError Review failed twice',
                      trace=dict(proposed_allocations=[])))
        entry = packet(r,result,'B',gold)
        self.assertTrue(entry['proposal_match'])
        self.assertFalse(entry['match'])
        self.assertFalse(retryable(result))
        self.assertTrue(retryable(dict(error='RuntimeError Gemini HTTP 429')))

    def test_balance_from_csv_and_shared_failure(self):
        gold = dict(allocations_json=[],unallocated_budget_usd='100',comparisons_json=[])
        out = dict(gold,unallocated_budget_usd=100.0,creative_recommendations_json=[])
        result = dict(error='shared interpretation failed',A=dict(audit='pass',trace=dict(decision=out)))
        entry = packet({'case_id':'example'},result,'A',gold)
        self.assertTrue(entry['match'])
        self.assertFalse(entry['error'])
        out['unallocated_budget_usd'] = 99
        self.assertFalse(packet({'case_id':'example'},result,'A',gold)['match'])

    def test_spots_exclude_ids(self):
        out = dict(case_id='case_25',rationale='ad_92',creative_recommendations_json=[])
        self.assertFalse(number_check(out))
        out['rationale'] = 'A 92% result.'
        self.assertTrue(number_check(out))
