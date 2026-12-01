"""Paired, frozen-policy replay of predeclared Webots inspection sequences."""
from pathlib import Path
from datetime import datetime
import argparse
import json
import hashlib
import os
import shutil
import tempfile
from stopping_evidence import candidate, lesson, nearest, read_registry
from test_inspection_ids import case

def load(path):
    return json.loads(path.read_text())

def planner(samples):
    if not samples:return lambda a,m:False
    options=[]
    for dim in (0,1):
        values=sorted({v[dim] for v in samples})
        for threshold in [*values,values[-1]+1]:
            decisions=[v[dim]>=threshold for v in samples]
            errors=sum(pred!=bool(v[2]) for pred,v in zip(decisions,samples))
            options.append(((errors,sum(decisions),dim,-threshold),dim,threshold))
    _,dim,threshold=min(options)
    return lambda a,m:(a,m)[dim]>=threshold

def arc_lookup(examples, arc):
    votes=[outcome for position,outcome in examples if position==arc]
    return bool(votes) and sum(votes)*2>len(votes)

def midpoint_planner(samples):
    # Ordinary decision-stump splits lie midway between adjacent observed values.
    # A pure node predicts its sole observed class, matching the exemplar prior.
    if not samples or all(y==samples[0][2] for _,_,y in samples):
        return lambda a,m:bool(samples and samples[0][2])
    options=[]
    for dim in (0,1):
        values=sorted({v[dim] for v in samples})
        thresholds=[float('-inf'),*((a+b)/2 for a,b in zip(values,values[1:])),float('inf')]
        for t in thresholds:
            active=[v[dim]>=t for v in samples]
            errors=sum(pred!=bool(v[2]) for pred,v in zip(active,samples))
            options.append(((errors,sum(active),dim,-t),dim,t))
    _,dim,t=min(options)
    return lambda a,m:(a,m)[dim]>=t

def packet(folder):
    files=list(folder.glob('frame-*-object-ids.json'))
    if len(files)!=1:raise ValueError(f'Expected exactly one wrist packet in {folder}')
    return load(files[0])['objects']

def training(study):
    rows=[]
    for i,(scene,seed,pose) in enumerate(load(study/'plan.json')['train']):
        folder=study/f'train-{i:02}-{scene}-{seed}-{pose}'
        result=load(folder/'attempt.json')
        regions=packet(folder)
        ev=candidate(regions,read_registry(folder/'registered-sift-ids.txt'))
        if ev!=result['candidate']:raise ValueError('Attempt differs from ranked camera candidate')
        if result['outcome'] is not None:
            rows.append((lesson(regions,result['outcome']),(ev['target'],ev['margin'],int(result['outcome']))))
    return rows

def native_decision(root,name,images,registration,lessons,samples):
    path=root/name
    if os.name=='posix':
        # The engine writes thousands of small trace records. Keep the working
        # trace on Linux and transfer the finished files to the recorded study.
        with tempfile.TemporaryDirectory(prefix='aera-stop-') as tmp:
            staging=Path(tmp)
            try:case(staging,name,images,None,registration=registration,lessons=lessons)
            finally:
                if (staging/name).exists():shutil.copytree(staging/name,path)
    else:case(root,name,images,None,registration=registration,lessons=lessons)
    trace=(path/'inspection-support.txt').read_text().splitlines()
    learned=[tuple(map(int,s.split()[2:])) for s in trace if s.startswith('learn ')]
    if learned!=samples:raise ValueError(f'Teaching examples disagree inside AERA: {learned} != {samples}')
    supports=[tuple(map(int,s.split()[1:])) for s in trace if s.startswith('support ')]
    forecasts=[tuple(map(int,s.split()[1:])) for s in trace if s.startswith('forecast ')]
    registry=read_registry(registration)
    if not supports or len(forecasts)!=len(supports):raise ValueError('Missing native forecasts')
    for i,(support,forecast) in enumerate(zip(supports,forecasts),1):
        e=candidate(images[i-1],registry)
        if support!=(i,e['mask'],e['target'],e['target']-e['margin']):raise ValueError('Native candidate mismatch')
        prediction=e['mask']>=0 and nearest(samples,e['target'],e['margin'])
        if forecast[:2]!=(i,len(samples)) or forecast[-1]!=int(prediction):raise ValueError('Native prediction mismatch')
        if i<len(supports) and prediction:raise ValueError('Native engine continued after positive prediction')
    i=len(supports)
    command=load(path/'stopping-command.json')
    expected=f"BOUND {i} {e['mask']} {e['arc']}" if prediction else f"SEARCH_END {len(images)}"
    if command!=[expected] or (not prediction and i!=len(images)):raise ValueError(f'Wrong native decision {command}')
    return i if prediction else None

def run(study):
    plan=load(study/'plan.json')
    lessons=training(study)
    arcs=[]
    for i,(scene,seed,pose) in enumerate(plan['train']):
        receipt=load(study/f'train-{i:02}-{scene}-{seed}-{pose}'/'attempt.json')
        if receipt['outcome'] is not None:arcs.append((receipt['candidate']['arc'],receipt['outcome']))
    root=study/('evaluation-'+datetime.now().strftime('%Y%m%d-%H%M%S'));root.mkdir()
    reg=next(study.glob('train-00-*/registered-sift-ids.txt'))
    reference=reg.read_bytes()
    for other in study.glob('*/registered-sift-ids.txt'):
        if reference!=other.read_bytes():raise ValueError('Registration changed across trials')
    tests=[]
    for scene,seed,poses in plan['test']:
        paths=[study/f'test-{seed}-{i}-{scene}-{v}' for i,v in enumerate(poses)]
        images=[packet(p) for p in paths]
        tests.append((f'{scene}-{seed}',paths,images,[candidate(im,read_registry(reg)) for im in images]))
    predictions=[]
    for n in range(len(lessons)+1):
        experience=''.join(wire for wire,_ in lessons[:n])
        samples=[e for _,e in lessons[:n]];predict=planner(samples);midpoint=midpoint_planner(samples)
        for name,paths,images,features in tests:
            stop=native_decision(root,f'{name}-budget-{n}',images,reg,experience,samples)
            baseline=next((i for i,e in enumerate(features,1) if e['mask']>=0 and predict(e['target'],e['margin'])),None)
            spatial=next((i for i,e in enumerate(features,1) if e['mask']>=0 and arc_lookup(arcs[:n],e['arc'])),None)
            middle=next((i for i,e in enumerate(features,1) if e['mask']>=0 and midpoint(e['target'],e['margin'])),None)
            predictions.append(dict(budget=n,scene=name,AERA=stop,planner=baseline,arc_lookup=spatial,midpoint_planner=middle))
    # Write frozen predictions before opening held-out physical outcome receipts.
    (root/'predictions.json').write_text(json.dumps(predictions,indent=2))
    outcomes={name:[load(p/'attempt.json')['outcome'] for p in paths] for name,paths,_,_ in tests}
    oracle={name:next((i for i,y in enumerate(ys,1) if y),None) for name,ys in outcomes.items()}
    rows=[]
    for n in range(len(lessons)+1):
        row={'budget':n}
        for key in ('AERA','planner','arc_lookup','midpoint_planner'):
            selected=[(r['scene'],r[key]) for r in predictions if r['budget']==n]
            row[key]=dict(correct=sum(oracle[name]==stop for name,stop in selected),
                          wrong_grasps=sum(stop is not None and not outcomes[name][stop-1] for name,stop in selected),
                          looks=sum(stop or len(outcomes[name]) for name,stop in selected))
        rows.append(row)
    first={k:next((r['budget'] for i,r in enumerate(rows) if all(v[k]['correct']==len(tests) for v in rows[i:])),None) for k in ('AERA','planner','arc_lookup','midpoint_planner')}
    result=dict(training_examples=len(lessons),training_candidates=len(plan['train']),training_success=sum(x[1][2] for x in lessons),
                build=load(Path(__file__).resolve().parent/'linux-build.json'),
                plan_sha256=hashlib.sha256((study/'plan.json').read_bytes()).hexdigest(),
                reference_registry_sha256=hashlib.sha256(reference).hexdigest(),
                criterion=plan['criterion'],first_sustained_perfect_budget=first,heldout_outcomes=outcomes,earliest_success=oracle,budgets=rows)
    (root/'study-results.json').write_text(json.dumps(result,indent=2))
    lines=['# When did each system stop inspecting?','',
           'A decision counted as correct when the system stopped at the first view from which a physical pickup succeeded, or declined to act after all five views failed. The primary measure was the earliest training budget at which all three scenes were correct and stayed correct through the final budget.','',
           '| Stopping policy | First perfect budget | First sustained perfect budget |','|---|---:|---:|']
    for key,title in [('AERA','AERA exemplar learner'),('planner','Prespecified threshold planner'),('midpoint_planner','Midpoint threshold planner (sensitivity check)')]:
        earliest=next((r['budget'] for r in rows if r[key]['correct']==len(tests)),None)
        lines.append(f"| {title} | {earliest if earliest is not None else 'unreached'} | {first[key] if first[key] is not None else 'unreached'} |")
    lines+=['',
           f"Training comprised {len(lessons)} attempted grasps, including {result['training_success']} successful pickups. Each held-out pose was probed from a reset copy of its Webots scene. Both policies saw the same frames, supplied SIFT registration, candidate ranking and view order. The evaluator released held-out grasp outcomes only for scoring.",'',
           'AERA used an authored native nearest-example learner and Replicode stopping rules. The simple planner fitted one threshold on either target support or its margin over competing support. Results concern the stopping decision. The replay driver simulates downstream commands after a decision.','',
           '| Training attempts | AERA correct scenes | Planner correct scenes | AERA wrong grasps | Planner wrong grasps | Total looks, AERA / planner |','|---:|---:|---:|---:|---:|---:|']
    for r in rows:
        a,p=r['AERA'],r['planner']
        lines.append(f"| {r['budget']} | {a['correct']}/{len(tests)} | {p['correct']}/{len(tests)} | {a['wrong_grasps']} | {p['wrong_grasps']} | {a['looks']} / {p['looks']} |")
    lines+=['','| Held-out scene | Wrist arcs in order | First successful look | AERA at full budget | Planner at full budget |','|---|---|---:|---:|---:|']
    for (scene,seed,poses),r in zip(plan['test'],predictions[-len(tests):]):
        name=r['scene'];lines.append(f"| {name} | {', '.join(map(str,poses))} | {oracle[name] or 'none'} | {r['AERA'] or 'abstain'} | {r['planner'] or 'abstain'} |")
    lines+=['', 'The exact-arc lookup control '+(f"reached the sustained criterion at {first['arc_lookup']} examples." if first['arc_lookup'] is not None else 'did not reach the sustained criterion at any measured budget.'),
            '', 'An additional exploratory control counts successful and failed training grasps at the exact candidate arc, and declines unseen arcs and ties. It uses the calibrated location already present in the camera packet. The preregistered two-policy comparison is the table above.',
            '', 'After examining the primary results we tested sensitivity to threshold placement. A decision stump placed its cutoff midway between adjacent training values. It predicted the observed class when all training outcomes agreed. Its correct-scene counts at budgets 0 through 8 were '+', '.join(str(r['midpoint_planner']['correct']) for r in rows)+'. It used the same labels, vote counts and frozen test packets as the primary comparison.',
            '', 'The target occupies the same calibrated pickup location whenever present. A controller with that location supplied would face an easier task. One training order, three held-out layouts and fixed registered objects limit the inference.']
    (root/'study-report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(root,first,flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('study',type=Path)
    parser.add_argument('--export-lessons',type=Path)
    args=parser.parse_args()
    if args.export_lessons:
        args.export_lessons.write_text(''.join(s for s,_ in training(args.study)))
    else:run(args.study.resolve())
