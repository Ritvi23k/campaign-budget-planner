"""Offline tests. No login, API key or paid requests needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from intelligence import interpret, has_test_price, interval, model_quote, validate_rules
from optimizer import optimize
from providers import Models, obj
from vision import observe


class Stub:
    mode='gemini'

    def __init__(self,answer):
        self.answer=answer

    def ask(self,*args):
        return self.answer


class HybridTests(unittest.TestCase):
    def test_media_gap(self):
        provider=Stub({'observations':[dict(time_ms=i,detail='test') for i in (10,500,700,950)]})
        seen=list(observe(provider,Path('movie.mp4'),[(0,500),(900,1000)]))
        self.assertEqual([x['time_ms'] for x in seen],[10,950])

    def test_overlapping_limits(self):
        # Greedy would spend the entire budget of each pair on A.
        options=[dict(ad=x,scope=x,score=s,cap=100,rejected=[],metric=dict(delivery_ids=[x]))
                 for x,s in zip('ABC',[3,2,2])]
        t=dict(options=options,deliveries=[dict(scope_id=x,scope=dict(max_spend_usd=100)) for x in 'ABC'],
               rollout_ceiling=200,specification=dict(rules=[
                   dict(kind='cap',delivery_ids=list(pair),value=100) for pair in ('AB','AC')]))
        self.assertEqual([a['ad_variant_id'] for a in optimize(t)],['B','C'])

    def test_missing_and_uncertain(self):
        self.assertIsNone(interval(None,100))
        self.assertGreater(interval(0,5)[1],interval(0,500)[1])

    def test_ungrounded_value(self):
        rule=dict(kind='cap',value=99,quote='up to $73',source_id='q',delivery_ids=['d'])
        spec=dict(inspect_media=[],rules=[rule],pricing_quote='')
        with self.assertRaises(ValueError):
            validate_rules(spec,{'q':'up to $73'},{'d'})
        rule['value']=73
        validate_rules(spec,{'q':'up to $73'},{'d'})
        with self.assertRaises(ValueError):
            validate_rules(spec,{'q':'up to $73'},{'other'})

    def test_avoid_confusing_unit_margin_with_test_price(self):
        spec=dict(needs_test=False,pricing_quote='Each eligible unit contributes $25.')
        self.assertFalse(has_test_price(spec))
        spec['needs_test']=True
        self.assertFalse(has_test_price(spec))
        spec['pricing_quote']='Reserve $18 for each arm and $5 setup.'
        self.assertTrue(has_test_price(spec))

    def test_second_read_requires_positive_clearance(self):
        from unittest.mock import Mock
        for final_status in ('match','unknown'):
            with self.subTest(status=final_status):
                t=dict(request=dict(case_id='x',campaign_id='y',question='Verify artwork',
                       objective='net_value',secondary_operator='>='),brief='',
                       deliveries=[dict(delivery_id='d',limit={},ab_tests=[],outcome_reports=[],video_segment_metrics=[],
                                        ad=dict(media_path='media/example.jpg'))])
                spec=dict(inspect_media=[],pricing_quote='',rules=[dict(kind='must_verify',
                          delivery_ids=['d'],source_id='x',quote='Verify artwork',value=0)])
                provider=Mock(mode='hybrid')
                def check(status,index):
                    return dict(checks=[dict(delivery_id='d',status=status,
                                             observation_indices=[index],reason='test')])
                provider.ask.side_effect=[spec,dict(observations=[dict(time_ms=-1,detail='logo')]),
                    check('unknown',0),dict(observations=[dict(time_ms=-1,detail='small print')]),
                    check(final_status,1)]
                interpret(t,provider)
                info=t['deliveries'][0]['interpretation']
                self.assertEqual(info['check']['status'],final_status)
                self.assertEqual(info['observations'][1]['pass_type'],'transcription')
                self.assertEqual([c.args[0] for c in provider.ask.call_args_list],
                                 ['interpret','media','clearance','transcribe','clearance'])

    def test_optimizer_with_baseline_inputs(self):
        from archive import Archive, DATA, rows
        from main import plan
        from benchmark import allocation
        archive=Archive()
        checked=0
        for request in rows(DATA/'marketing_requests.csv'):
            baseline,trace=plan(archive,request)
            if trace.get('forecasts'):
                continue  # Signed packages use a separate enumerator.
            with self.subTest(case=request['case_id']):
                trace['specification']=dict(rules=[])
                self.assertEqual(allocation(baseline),allocation(dict(allocations_json=optimize(trace))))
            checked+=1
        self.assertEqual(checked,498)

    def test_slot_math(self):
        text='Each side costs $19 plus a single $5 fee.'
        slot=dict(name='slot',source_id='x',price_quote=text,media_per_arm=19,total_media=0,
                  one_time_fee=5,minimum_per_arm=12,available_per_arm=13,capacity_per_day=7,
                  report_days=2,start_date='2026-02-10',result_deadline='2026-02-13')
        trace=dict(request=dict(case_id='x',campaign_id='y',question=text,as_of='2026-02-09'),
                   brief='',deliveries=[])
        result=model_quote(trace,Stub(dict(slots=[slot])),43)
        self.assertEqual(result['result_date'],'2026-02-14')
        self.assertTrue(result['fits_budget'])
        self.assertFalse(result['bookable'])

    def test_cached_provider_and_key_isolation(self):
        with TemporaryDirectory() as tmp, patch('providers.invoke_gemini') as call:
            call.return_value=({'ok':True},{'model':'test'})
            provider=Models('hybrid',limit=1,cache=Path(tmp))
            provider.config['GEMINI_API_KEY']='secret-for-unit-test'
            schema=obj(ok=dict(type='boolean'))
            provider.ask('review','test',{},schema)
            provider.offline=True
            provider.ask('review','test',{},schema)
            self.assertEqual(call.call_count,1)
            self.assertNotIn('secret-for-unit-test',next(Path(tmp).glob('*.json')).read_text())
            with self.assertRaises(RuntimeError):
                provider.ask('review','test',{'changed':True},schema)


if __name__=='__main__':
    unittest.main()
