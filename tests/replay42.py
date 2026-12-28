"""Private acceptance rehearsal. Expects the original operator exports. No live traffic."""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from resolution42 import load, Runner, BATCHES
from identity42 import Verifier


def main():
    plan=load()
    earlier=[(key,r['domain']) for key,r in plan.live.items() if r['v4']['verdict']=='verified']
    assert len(earlier)==60
    assert sum(plan.graph[key]['ranked'][0]['domain']!=domain for key,domain in earlier)==15
    assert sum(plan.graph[key]['status']=='conflict' for key,_ in earlier)==25
    assert all(plan.resolve(key)['selected']==domain and
               plan.resolve(key)['ranked'][0]['domain']==domain for key,domain in earlier)
    assert [len({lei for lei,_ in plan.jobs[b]}) for b in BATCHES[:4]]==[36,59,40,280]
    assert sum(len(plan.jobs[b]) for b in BATCHES[:5])==2384
    print('Corrected 15 rankings. Preserved 60 V4 selections and 25 alternative sets.',flush=True)
    with tempfile.TemporaryDirectory() as tmp, patch.object(Verifier,'_request',return_value=(403,'',b'')) as mock:
        runner=Runner(plan,Path(tmp),Verifier({}))
        for batch in BATCHES:
            # Exhaust the historical denial fixtures directly with mocked transport.
            # The operator's capped selection API is tested separately in test_423.
            runner.worker(batch,list(plan.jobs[batch]))
            assert runner.note=='Batch complete',runner.note
        assert all(c.args[0].path=='/robots.txt' for c in mock.call_args_list)
        status=runner.status(full=True)
        assert status['verified']==60 and status['promoted']==0
        assert status['checked']==len(plan.seen)==status['verdicts']['error']
        print('Denial rehearsal passed',status['checked'],'pairs',len(json.dumps(status)),'JSON characters')


if __name__=='__main__':
    main()
