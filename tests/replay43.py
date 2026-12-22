"""Compare the original post-P3 export with an isolated checkpoint replay."""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from benchmark43 import baseline, read_checkpoint, run
from argparse import Namespace
from tests import replay423
from resolution42 import Runner, load


def main(report):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        data = json.loads(report.read_text(encoding='utf-8-sig'))
        plan = load()
        entities = baseline(plan,data)
        original = Runner.status
        captured = []
        def check_copy(runner,full=False):
            result = original(runner,full)
            if full:
                copied = read_checkpoint(load(),runner.path)
                assert baseline(plan,copied)==entities
                captured.append(copied['version'])
            return result
        # Intercept only the reconstruction, leaving the disposable reader unchanged.
        def capture(plan,folder,verifier):
            runner = Runner(plan,folder,verifier)
            runner.status = lambda full=False: check_copy(runner,full)
            return runner
        with patch.object(replay423,'Runner',capture),patch('socket.getaddrinfo',side_effect=AssertionError):
            replay423.main(report)
        assert captured==['4.2.4']
        sample = next(r for r in plan.rows.values() if r['city'] and r['postcode']
                      and entities[r['lei']]['status']=='missing')
        import csv
        osm = folder/'trial.osm.csv'
        with osm.open('w',encoding='utf8',newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['@type','@id','official_name','addr:city','addr:postcode','website'])
            writer.writerow(['way','123',sample['name'],sample['city'],sample['postcode'],'https://mock.example/'])
        args = Namespace(diagnostics=report,osm=osm,notice=None,directory=None,reviews=None,
                         effort=None,out=folder/'result')
        with patch('socket.getaddrinfo',side_effect=AssertionError):
            summary = run(args)
        assert summary['selected']==77 and summary['promoted']==0 and summary['requests']==0
        assert summary['combined']['candidates']==1
        assert summary['sources']['directory']['status']=='not supplied'
        assert json.loads((args.out/'candidates.jsonl').read_text(encoding='utf8'))['domain']=='mock.example'
        print('Frozen diagnostics, disposable SQLite replay and synthetic OSM comparison passed.')


if __name__=='__main__':
    main(Path(sys.argv[1]))
