"""Freeze the rule-representation comparison before collecting the held-out grasps."""
from pathlib import Path
import json
import shutil
from stop_trials import trial
from native_grasp_trials import TRAIN
from native_grasp_study import separate

ROOT=Path(__file__).resolve().parent
STUDY=ROOT/'native-studies'/'encoder-values-01'
TEST=[('occlusion',419,5,0),('occlusion',419,5,2),('occlusion',419,5,3),('occlusion',419,5,1),
      ('lighting',431,10,3),('lighting',431,10,1),('lighting',431,10,0),('lighting',431,10,2)]
PLAN=dict(training=TRAIN,held_out=TEST,training_source='alignment-01: original three measured pickups, in original order; two successes then one failure',
          inputs='Same wrist-camera target votes, margin and rounded absolute camera-to-encoder error. No scene ID, intervention, label or safety threshold in either learner.',
          primary='Represent each possible integer encoder-error measurement (0 through 25) by its own neutral ontology token. Preserve numeric visual counts, seed grasp-effect, timing and goal. Stock PTPX learns from the outcome.',
          reference='Original numeric AERA, native PTPX off, counterfactual all-success replay, and the fitted midpoint stump with the same measurements and labels.',
          readout='Each frozen query gets pre-grasp measurements and a goal. Score the non-simulated subgoal to grasp against a separately executed forced physical pickup. Check forward forecasts separately.',
          endpoints='Report all trials, separately for previously trained errors 0 and 3 and new errors 1 and 2. A selective learned exception requires accepting viable aligned trials and withholding failed known-offset trials. Broad transfer also requires correcting unseen offsets.',
          feedback='Save predictions before using the held-out scoring key. Fresh process per query. No adaptation to held-out feedback.')
def main():
    STUDY.mkdir(parents=True,exist_ok=True)
    plan=json.dumps(PLAN,indent=2)+'\n';p=STUDY/'plan.json'
    if p.exists() and p.read_text()!=plan:raise ValueError('Plan already frozen with different contents')
    if not p.exists():p.write_text(plan)
    for i in range(len(TRAIN)):
        src=ROOT/'native-studies'/'alignment-01'/f'train-{i}'
        dst=STUDY/src.name;dst.mkdir(exist_ok=True)
        for f in [src/'attempt.json',src/'registered-sift-ids.txt',*src.glob('frame-*-object-ids.json')]:
            shutil.copy2(f,dst/f.name)
    for i,(scene,seed,pose,offset) in enumerate(TEST):
        trial(STUDY/f'test-{i}',scene,seed,pose,offset)
    separate(STUDY)
if __name__=='__main__':main()
