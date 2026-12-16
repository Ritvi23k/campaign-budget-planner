"""Compare the scored planner, LLM proposals and statistically assisted optimization."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from catalog_model import CatalogModel
from agent_variants import generate
import json
from time import perf_counter, sleep
from archive import Archive, DATA, rows
from benchmark import SUITE
from main import plan, compact
from providers import Models, STATE
from intelligence import interpret
from evaluation.main import review

EXTRA = [*SUITE,'case_533','case_89']
ROOT = STATE/'three_way'


class ResumingModels(Models):
    def ask(self,*args,**kwargs):
        try:
            return super().ask(*args,**kwargs)
        except RuntimeError as error:
            if self.offline or 'Gemini HTTP 429: perminute' not in str(error):
                raise
            print('Gemini per-minute limit. Waiting for a new quota window.',flush=True)
            sleep(64)
            return super().ask(*args,**kwargs)


def requests():
    scored = {x['case_id']:x for x in rows(DATA/'marketing_requests.csv')}
    return rows(DATA/'sample_marketing_requests.csv')+[scored[k] for k in EXTRA]


def compare(archive,t,models,result,predictor):
    result['shared'] = len(models.calls)
    for name,agent in [('B',None),('C',predictor)]:
        start = perf_counter()
        first = len(models.calls)
        trace = {}
        attempt = result[name] = dict(trace=trace)
        try:
            out = generate(archive,t,models,agent,trace)
            attempt['audit'] = review(archive,t['request'],trace,out)
        except Exception as exc:
            attempt['error'] = type(exc).__name__+' '+str(exc)[:500]
        attempt.update(seconds=perf_counter()-start,call_range=[first,len(models.calls)])


def retryable(result):
    errors = [result.get('error','')]+[result.get(k,{}).get('error','') for k in 'BC']
    return any(error.startswith(('RuntimeError','TimeoutExpired','JSONDecodeError','URLError')) for error in errors)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--retry',action='store_true',help='Resume transport failures using cached responses')
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--stage',choices=['prepare','run'],default='run')
    parser.add_argument('--workers',type=int,default=1)
    args = parser.parse_args()
    archive = Archive()
    predictor = CatalogModel(archive) if args.stage=='run' else None
    folder = ROOT/args.stage
    if not args.live:
        folder = ROOT/('offline_'+args.stage)
    folder.mkdir(exist_ok=True,parents=True)
    def process(r):
        cid = r['case_id']
        path = folder/(cid+'.json')
        if args.retry and not path.exists():
            return
        if path.exists() and args.live:
            previous = json.loads(path.read_text())
            if args.retry and not retryable(previous):
                return
            backup = folder/'attempts'
            backup.mkdir(exist_ok=True)
            (backup/f'{cid}-{path.stat().st_mtime_ns}.json').write_bytes(path.read_bytes())
        model_type = ResumingModels if args.retry else Models
        models = model_type('hybrid',not args.live,limit=18)
        if args.stage=='run':
            base = {}
            begin = perf_counter()
            try:
                out,base['trace'] = plan(archive,r,predictor=predictor)
                base['audit'] = review(archive,r,base['trace'],out)
            except Exception as exc:
                base['error'] = type(exc).__name__+' '+str(exc)[:500]
            base['seconds'] = perf_counter()-begin
        start = perf_counter()
        result = {'A':base} if args.stage=='run' else {}
        try:
            t = archive.retrieve(r)
            interpret(t,models)
            if args.stage=='prepare':
                result['trace'] = t
            else:
                compare(archive,t,models,result,predictor)
        except Exception as e:
            result['error'] = type(e).__name__+' '+str(e)[:500]
        result.update(calls=models.calls,seconds=perf_counter()-start)
        path.with_suffix('.tmp').write_text(compact(result))
        path.with_suffix('.tmp').replace(path)
        print(cid,len(models.calls),result.get('error','done'),{k:v.get('error','OK')[:90] for k,v in result.items() if k in ['A','B','C']},flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(process,requests()))


if __name__=='__main__':
    run()
