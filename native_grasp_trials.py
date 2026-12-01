"""Independent Webots grasps for the native prediction-failure experiment."""
import argparse
from pathlib import Path
import json
from stop_trials import trial

TRAIN=[('distractors',307,10,0),('lighting',311,10,0),('background',313,10,3)]
TEST=[('occlusion',317,10,3),('occlusion',317,10,0),('background',331,10,0),('background',331,10,3)]
PLAN=dict(training=TRAIN,held_out=TEST,features=['candidate target votes','vote margin','absolute camera-to-encoder offset in rounded arc units'],
          prior='A reachable candidate presented for grasp is normally lifted. The initial exception set is empty.',
          test='Grasp or withhold at the current approach. Score each decision against an independently executed forced pickup.',
          planner='Fit a decision stump on any of the three features, both split directions and midpoints, with majority leaves. Pure training sets predict their observed class. Same default grasp forecast as AERA.',
          native='Require a positive prediction before the measured failure, a new PTPX negative requirement on the grasp model, and a held-out decision change attributable to it. Require continued acceptance of aligned controls.',
          feedback='Frozen tests receive pre-grasp observations only. The outcomes are read for scoring afterward.')
def main(path,followup=False):
    path.mkdir(parents=True,exist_ok=True)
    train=TRAIN+[('lighting',347,10,0),('distractors',349,10,3)] if followup else TRAIN
    test=[('background',359,5,2),('background',359,5,0)] if followup else TEST
    doc=path/'plan.json';plan=json.loads(json.dumps(dict(PLAN,training=train,held_out=test)))
    if followup:
        plan['purpose']='Exploratory follow-up after the primary alignment test. Add one aligned and one offset forced training grasp, then test a different wrist pose and a previously untrained two-unit offset.'
    if doc.exists() and json.loads(doc.read_text())!=plan:raise ValueError('different plan')
    if not doc.exists():doc.write_text(json.dumps(plan,indent=2))
    for group,rows in [('train',train),('test',test)]:
        for i,(scene,seed,pose,offset) in enumerate(rows):
            if followup and group=='train' and i<len(TRAIN):
                previous=path.parent/'alignment-01'/f'train-{i}'
                # Reuse exact recorded training evidence. Copy only the inputs
                # and receipt needed for auditing, never count a replay twice.
                import shutil
                dest=path/f'train-{i}';dest.mkdir(exist_ok=True)
                for source in [previous/'attempt.json',previous/'registered-sift-ids.txt',*previous.glob('frame-*-object-ids.json')]:
                    shutil.copy2(source,dest/source.name)
                continue
            trial(path/f'{group}-{i}',scene,seed,pose,offset)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--followup',action='store_true')
    args=p.parse_args();main(args.folder.resolve(),args.followup)
