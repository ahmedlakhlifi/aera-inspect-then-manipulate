"""Check that a measured failure updates the native learner after its own bind."""
from datetime import datetime
import sys
from pathlib import Path
from compare_stopping import load, packet
from stopping_evidence import lesson
from test_inspection_ids import case

def run(study):
    training=sorted(study.glob('train-*/attempt.json'))
    good=next(p.parent for p in training if load(p)['outcome'] is True)
    missed=next(p.parent for p in training if load(p)['outcome'] is False)
    root=study/('feedback-control-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
    root.mkdir()
    trace=case(root,'observed_failure',[packet(missed)],None,registration=good/'registered-sift-ids.txt',
               lessons=lesson(packet(good),True),observed_outcome=False)
    if 'bind' not in trace or 'grab' not in trace:raise AssertionError('Missing grasp command')
    entries=(root/'observed_failure'/'inspection-support.txt').read_text().splitlines()
    e=load(missed/'attempt.json')['candidate']
    expected=f"learn 2 {e['target']} {e['margin']} 0"
    if entries.count(expected)!=1:raise AssertionError('Failed attempt did not update the native learner exactly once')
    if not any(line.startswith('forecast 1 1 ') and line.endswith(' 1') for line in entries):raise AssertionError('Missing pre-grasp positive forecast')
    case(root,'after_failure',[packet(missed),packet(good)],None,registration=good/'registered-sift-ids.txt',
         lessons=lesson(packet(good),True)+lesson(packet(missed),False))
    if not load(root/'after_failure'/'stopping-command.json')[0].startswith('BOUND 2 '):
        raise AssertionError('After learning the failure, the engine should inspect again')
    print('Verified positive forecast, failed pickup feedback, and revised stopping decision.',flush=True)

if __name__=='__main__':run(Path(sys.argv[1]).resolve())
