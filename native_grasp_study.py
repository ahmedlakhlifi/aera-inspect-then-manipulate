"""Paired test of stock AERA negative requirements against a learned decision stump."""
import argparse
from datetime import datetime
import itertools
import json
import os
import subprocess
from pathlib import Path
import re
from compare_stopping import packet
from stopping_evidence import candidate,read_registry
from native_grasp_engine import run_native,FEATURES
from engine_process import ROOT,linux_path

def load(path):return json.loads(path.read_text())
def save(path,data):path.write_text(json.dumps(data,indent=2)+'\n')
def separate(study, held_out_study=None):
    records={};key={}
    plan=load(study/'plan.json')
    for group,rows in [('train',plan['training']),('test',plan['held_out'])]:
        for index,_ in enumerate(rows):
            name=f'{group}-{index}'
            source=held_out_study if group=='test' and held_out_study is not None else study
            p=source/name
            r=load(p/'attempt.json')
            c=candidate(packet(p),read_registry(p/'registered-sift-ids.txt'))
            if r['candidate']!=c or c['mask']<0:raise ValueError('Unusable physical attempt '+name)
            offset=abs(round(r['measured_hand_arc'])-c['arc'])
            if offset!=r['alignment_error']:raise ValueError('Encoder mismatch')
            records[name]=[c['target'],c['margin'],offset]
            z0,z1,z2=r['heights']
            if (min(z1,z2)-z0>=.012)!=r['outcome']:raise ValueError('Inconsistent physical label')
            key[name]=r['outcome']
    save(study/'pregrasp-inputs.json',records)
    save(study/'training-feedback.json',{k:v for k,v in key.items() if k.startswith('train')})
    save(study/'held-out-scoring-key.json',{k:v for k,v in key.items() if k.startswith('test')})

def stump(rows):
    best=None
    for feature in range(len(FEATURES)):
        values=sorted({x[feature] for x,y in rows})
        for cut in [float('inf'),*((a+b)/2 for a,b in zip(values,values[1:]))]:
            for lo,hi in itertools.product((False,True),repeat=2):
                errors=sum((lo if x[feature]<cut else hi)!=y for x,y in rows)
                rank=(errors,int(lo!=hi),feature,-cut,int(lo),int(hi))
                if best is None or rank<best[0]:best=(rank,feature,cut,lo,hi)
    _,i,cut,lo,hi=best
    spec={'feature':FEATURES[i],'cut':cut if cut!=float('inf') else None,'below':lo,'above_or_equal':hi}
    return spec,lambda x:lo if x[i]<cut else hi

def milliseconds(stamp):
    s,m,u=map(int,re.fullmatch(r'(\d+)s:(\d+)ms:(\d+)us',stamp).groups())
    return 1000*s+m+u/1000

def native_case(path,training,x,ptpx,goal,**representation):
    console=run_native(path,training,x,ptpx,goal,**representation)
    runtime=(path/'runtime_out.txt').read_text()
    objects=(path/'decompiled_objects.txt').read_text()
    name='GRASP_SELECTED' if goal else 'GRASP_FORECAST'
    events=[milliseconds(t) for t in re.findall(r'^([\dsmu:]+): '+name+'$',console,re.M)]
    query_at=200+500*len(training)
    # A positive score requires an actual non-simulated goal/forecast in this
    # query window. The absence of training feedback in the query is deliberate.
    decision=any(query_at<=t<query_at+95 for t in events)
    failures=[milliseconds(t) for t in re.findall(r'^([\dsmu:]+) \|fact \d+ fact \d+ pred failure',runtime,re.M)]
    models={m.group(1):m.group(2).strip() for m in re.finditer(r'^\d+\(\d+\) (mdl_\d+):\(mdl [^\n]+\n([^\n]+)\n   \(\|fact \(imdl grasp_effect ',objects,re.M)}
    invoked=re.findall(r'(?:^|\n)([\dsmu:]+) mdl (\d+) predict imdl',runtime)
    active=[f'mdl_{model}' for stamp,model in invoked if query_at<=milliseconds(stamp)<query_at+95 and f'mdl_{model}' in models]
    pre=[milliseconds(t) for t in re.findall(r'^([\dsmu:]+): GRASP_FORECAST$',console,re.M) if milliseconds(t)<query_at]
    return dict(decision=decision,training_grasp_forecasts_ms=pre,prediction_failures_ms=failures,
                ptpx_jobs=runtime.count('make ReductionJob<PTPX>'),generated_negative_models=models,
                query_active_negative_models=active)

def evaluate(study,out):
    features=load(study/'pregrasp-inputs.json');feedback=load(study/'training-feedback.json')
    train=[(features[k],y) for k,y in feedback.items()]
    tests={k:x for k,x in features.items() if k.startswith('test')}
    spec,predict=stump(train)
    conditions={'before_failure':(train[:2],True),'native':(train,True),
                'induction_off':(train,False),'counterfactual_success':([(x,True) for x,y in train],True)}
    if len(train)>3:conditions['after_first_failure']=(train[:3],True)
    out.mkdir(parents=True)
    predictions={}
    for name,x in tests.items():
        row={'features':x,'planner':predict(x)}
        for variant,(rows,enabled) in conditions.items():
            for mode,goal in [('goal',True),('forecast',False)]:
                row[variant+'_'+mode]=native_case(out/(name+'-'+variant+'-'+mode),rows,x,enabled,goal)
        predictions[name]=row
    save(out/'predictions.json',predictions)
    save(out/'planner.json',spec)
    truth=load(study/'held-out-scoring-key.json')
    policy_names=['before_failure_goal','native_goal','native_forecast','induction_off_goal','counterfactual_success_goal','planner']
    counts={policy:sum((r[policy] if policy=='planner' else r[policy]['decision'])==truth[k] for k,r in predictions.items()) for policy in policy_names}
    result=dict(training_features=train,physical_outcomes=truth,correct=counts,planner=spec,
                native_only_correct=[k for k,r in predictions.items() if r['native_goal']['decision']==truth[k] and r['planner']!=truth[k]])
    save(out/'scores.json',result)
    write_report(study,out,predictions,result)
    print(json.dumps(result),flush=True)
    print(out/'report.md',flush=True)
    return result

def write_report(study,out,predictions,result):
    plan=load(study/'plan.json');n=len(predictions)
    render=lambda b:'grasp' if b else 'withhold'
    lines=['# Did AERA learn when a grasp would fail?','',
           f"The native AERA planner made {result['correct']['native_goal']} of {n} held-out decisions correctly. The simple decision stump made {result['correct']['planner']} of {n} correctly.",
           '', 'Each row is a forced Webots pickup from a reset scene. Grasping counts as correct when the actual target rises at least 12 mm and stays raised at the second reading. Withholding counts as correct when that physical attempt fails.',
           '', '| Scene and seed | Wrist view | Measured offset | Physical outcome | AERA before failure | AERA after training | Induction disabled | Simple planner |',
           '|---|---:|---:|---|---|---|---|---|']
    for (name,row),(scene,seed,pose,_) in zip(predictions.items(),plan['held_out']):
        outcome='lifted' if result['physical_outcomes'][name] else 'missed'
        lines.append(f"| {scene} {seed} | {pose} | {row['features'][2]} | {outcome} | {render(row['before_failure_goal']['decision'])} | {render(row['native_goal']['decision'])} | {render(row['induction_off_goal']['decision'])} | {render(row['planner'])} |")
    witness=next(iter(predictions.values()))['native_goal']
    if all(not r['native_goal']['decision'] and r['induction_off_goal']['decision'] for r in predictions.values()):
        lines+=['', 'Enabling native prediction-failure learning changed every held-out choice from grasp to withhold. This avoided the missed pickups and also suppressed the aligned pickups that succeeded.']
    lines+=['','## Where the decision came from','',
            'Both systems saw the same target-ID count, margin over competing SIFT matches and rounded distance between the encoder and the camera-estimated grasp position. The approach perturbation and scene name were withheld. The general grasp-effect model and eligibility of a nominated candidate were supplied to AERA. AERA’s stock prediction-failure extractor could learn negative requirements. The added exemplar learner was absent from the seed.',
            '',f"The native trace logged positive training forecasts at {witness['training_grasp_forecasts_ms']} ms and failed predictions at {witness['prediction_failures_ms']} ms. It recorded {witness['ptpx_jobs']} prediction-failure analysis jobs in this run. The generated negative requirements active in the first held-out goal query were {', '.join(witness['query_active_negative_models']) or 'none'}.",
            '', 'For each held-out condition, a fresh AERA process replayed the same training history, then received the pre-grasp measurements and a goal to hold the target. A grasp counted only when AERA issued a non-simulated grasp subgoal within the decision window. A second independent replay checked its forward prediction. The frozen query contained no test outcome. Physical pickup labels came from separately executed forced grasps. This is a replay of the grasp decision, without a learned next-view or corrective motion policy.',
            '', 'The controls repeat the test with native prediction-failure induction disabled and with failed training outcomes counterfactually changed to successes. The latter is a diagnostic control using altered labels.',
            '',f"The fitted decision stump used {result['planner']['feature']} with cutoff {result['planner']['cut']}. The offset was an experimental manipulation, and the limited scenes, discretized measurements and shared object template limit generalization.",
            '', '[Executed seed](test-0-native-goal/seed.replicode) · [Native reasoning trace](test-0-native-goal/runtime_out.txt) · [Decompiled learned models](test-0-native-goal/decompiled_objects.txt) · [All predictions and controls](predictions.json) · [Physical scoring](scores.json) · [OpenAERA learning example](https://openaera.org/examples/)']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('study',type=Path);p.add_argument('--prepare',action='store_true')
    args=p.parse_args();study=args.study.resolve()
    if args.prepare:separate(study)
    elif os.name=='nt':
        subprocess.run(['wsl.exe','-d','Ubuntu','--cd',linux_path(ROOT),'--','python3',Path(__file__).name,linux_path(study)],check=True)
    else:evaluate(study,study/datetime.now().strftime('evaluation-%Y%m%d-%H%M%S'))
