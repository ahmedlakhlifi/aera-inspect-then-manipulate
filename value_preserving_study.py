"""Compare stock AERA with exact encoder tokens against the numeric control and stump."""
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
import subprocess
from engine_process import ROOT,linux_path,LINUX_BUILD
from native_grasp_study import native_case,load,save,stump

STUDY=ROOT/'native-studies'/'encoder-values-01'
POLICIES=('numeric','tokens','stump','induction_off','all_success')
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def learned_error_rules(dest, evidence):
    objects=(dest/'decompiled_objects.txt').read_text()
    rules=[]
    for model,lhs in evidence['generated_negative_models'].items():
        ref=re.search(r'\(icst (cst_\d+) ',lhs)
        if not ref:continue
        block=re.search(r'^\d+\(\d+\) '+ref[1]+r':\(cst .*?(?=\n\n)',objects,re.M|re.S)
        if not block:raise ValueError('Missing learned composite state '+ref[1])
        error=re.search(r'\(mk\.val \S+ arc_error (\S+) :\)',block[0])
        if error:
            rules.append(dict(model=model,composite=ref[1],error_field=error[1],
                              fired_during_query=model in evidence['query_active_negative_models']))
    return rules

def evaluate(study):
    plan=load(study/'plan.json')
    features=load(study/'pregrasp-inputs.json'); feedback=load(study/'training-feedback.json')
    train=[(features[k],y) for k,y in feedback.items()]
    spec,predict=stump(train)
    out=study/datetime.now().strftime('evaluation-%Y%m%d-%H%M%S-%f');out.mkdir()
    preds={}
    modes={'numeric':(train,True,False),'tokens':(train,True,True),'induction_off':(train,False,True),
           'all_success':([(x,True) for x,_ in train],True,True)}
    for i,_ in enumerate(plan['held_out']):
        name=f'test-{i}';x=features[name];r={'features':x,'stump':predict(x)};preds[name]=r
        for variant,(history,induce,tokens) in modes.items():
            r[variant]={}
            for method,goal in [('goal',True),('forecast',False)]:
                dest=out/f'{name}-{variant}-{method}'
                data=native_case(dest,history,x,induce,goal,encoder_tokens=tokens)
                seed=(dest/'seed.replicode').read_text()
                if '(|fact (imdl grasp_effect' in seed or 'inspection_support' in seed:
                    raise ValueError('Unexpected supplied exception or learner')
                data['learned_error_rules']=learned_error_rules(dest,data)
                r[variant][method]=data
            if r[variant]['goal']['decision']!=r[variant]['forecast']['decision']:
                raise ValueError('Forward forecast and planner decision disagree in '+str(dest))
    # Audit the old aligned decision by omitting only the offset on the last
    # input. The nominated candidate and the entire training history are identical.
    aligned=next(x for k,x in features.items() if k.startswith('test') and x[2]==0)
    missing=native_case(out/'diagnostic-numeric-no-query-offset',train,aligned,True,True,omit_query_error=True)
    save(out/'diagnostic.json',missing)
    save(out/'frozen-decisions.json',preds)
    truth=load(study/'held-out-scoring-key.json')
    levels={x[2] for x,_ in train}
    def choice(row,k):return row[k] if k=='stump' else row[k]['goal']['decision']
    subsets={'all':list(preds),'seen_offsets':[k for k,r in preds.items() if r['features'][2] in levels],
             'unseen_offsets':[k for k,r in preds.items() if r['features'][2] not in levels]}
    counts={k:{part:sum(choice(preds[j],k)==truth[j] for j in keys) for part,keys in subsets.items()} for k in POLICIES}
    summary={'counts':counts,'denominators':{part:len(keys) for part,keys in subsets.items()},'training':train,
             'stump':spec,'physical_outcomes':truth,'old_numeric_without_query_offset':missing['decision'],
             'study_plan_sha256':sha(study/'plan.json'),'predictions_sha256':sha(out/'frozen-decisions.json'),
             'engine_sha256':sha(Path(LINUX_BUILD) / 'aera_inspection')}
    save(out/'scores.json',summary)
    word=lambda v:'grasp' if v else 'withhold'
    rows=['# Preserving encoder readings during native AERA learning','',
          'Two training grasps at offset 0 lifted the target. A third grasp at offset 3 failed. In the revised representation each of the 26 possible rounded encoder errors has a distinct ontology symbol. The symbol carries the reading alone. The grasp-effect model, visual votes, goal and training order are shared with the numeric control. The planner receives the same integer values and fits its cutoff to the three outcomes.','',
          '| Policy | Seen offsets | Unseen offsets | All trials |','|---|---:|---:|---:|']
    for k,label in zip(POLICIES,['Numeric AERA control','Exact-reading AERA','Simple threshold planner','Exact-reading AERA with PTPX off','Exact-reading AERA with success-only feedback']):
        c=counts[k]
        rows.append('| '+label+' | '+' | '.join(f'{c[s]}/{len(subsets[s])}' for s in ('seen_offsets','unseen_offsets','all'))+' |')
    rows+=['','| New scene | Wrist pose | Measured offset | Target votes / margin | Webots lift | Exact-reading AERA | Planner |','|---|---:|---:|---|---|---|---|']
    for i,(sc,seed,pose,_) in enumerate(plan['held_out']):
        k=f'test-{i}';r=preds[k];a,m,e=r['features']
        rows.append(f"| {sc} {seed} | {pose} | {e} | {a} / {m} | {'yes' if truth[k] else 'no'} | {word(choice(r,'tokens'))} | {word(choice(r,'stump'))} |")
    rows+=['','## What was measured','',
           'The score compares the non-simulated grasp subgoal emitted by a fresh AERA process with the result of a separately executed Webots pickup. The held-out goal query contains only pre-grasp evidence. The engine also ran an independent forward-forecast query per trial. Withhold means that no grasp subgoal appeared in the query window. Camera pose, perturbation setting, scene identity and scoring labels were withheld from the learners.',
           '', 'The native control for the old rule kept the same candidate and omitted the encoder-error fact from one aligned query. Its decision was '+word(missing['decision'])+'. This input omission is a diagnostic intervention. The primary comparison uses complete observations.',
           '',f"The stump split on {spec['feature']} at {spec['cut']}. The scene changes test transfer across layouts with the same registered target. Only three measured training outcomes, two fresh layouts and a discrete one-dimensional approach were used.",
           '', '[Original plan](../plan.json) · [Frozen decisions and runtime controls](frozen-decisions.json) · [Scores](scores.json) · [Learned objects on the aligned query](test-0-tokens-goal/decompiled_objects.txt) · [Learned objects on the offset-3 query](test-2-tokens-goal/decompiled_objects.txt)']
    rows+=['','## Which learned condition matched?','',
           '| First scene | Encoder error | Numeric AERA learned error field | Matched | Revised AERA learned error field | Matched |',
           '|---|---:|---|---|---|---|']
    for i in range(4):
        r=preds[f'test-{i}'];fields=[]
        for variant in ('numeric','tokens'):
            rules=r[variant]['goal']['learned_error_rules']
            fields.extend([', '.join(dict.fromkeys(x['error_field'] for x in rules)) or 'none',
                           'yes' if any(x['fired_during_query'] for x in rules) else 'no'])
        rows.append(f"| Test {i+1} | {r['features'][2]} | "+' | '.join(fields)+' |')
    (out/'report.md').write_text('\n'.join(rows)+'\n',encoding='utf-8')
    print(out/'report.md',counts,flush=True)
    return out

if __name__=='__main__':
    if os.name=='nt':
        subprocess.run(['wsl.exe','-d','Ubuntu','--cd',linux_path(ROOT),'--','python3',Path(__file__).name],check=True)
    else:evaluate(STUDY)
