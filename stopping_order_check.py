"""Post-hoc sensitivity to example order using the verified stopping forecasts."""
from collections import Counter
from itertools import permutations
from pathlib import Path
import json
import sys
from statistics import median
from compare_stopping import load,packet,training,planner,midpoint_planner
from stopping_evidence import candidate,nearest,read_registry

def run(evaluation):
    study=evaluation.parent
    samples=[v for _,v in training(study)]
    n=len(samples)
    if n>9:raise ValueError('Exact enumeration is intended for small studies')
    result=load(evaluation/'study-results.json')
    recorded={(r['budget'],r['scene']):r for r in load(evaluation/'predictions.json')}
    tests={}
    for scene,seed,poses in load(study/'plan.json')['test']:
        features=[]
        for i,pose in enumerate(poses):
            p=study/f'test-{seed}-{i}-{scene}-{pose}'
            features.append(candidate(packet(p),read_registry(p/'registered-sift-ids.txt')))
        tests[f'{scene}-{seed}']=features
    keys=('AERA','planner','midpoint_planner')
    perfect={}
    for mask in range(1<<n):
        group=[s for i,s in enumerate(samples) if mask&(1<<i)]
        forecasts=(lambda a,m:nearest(group,a,m),planner(group),midpoint_planner(group))
        correct=[True]*len(keys)
        for name,features in tests.items():
            for j,predict in enumerate(forecasts):
                decision=next((i for i,e in enumerate(features,1) if e['mask']>=0 and predict(e['target'],e['margin'])),None)
                if mask==(1<<len(group))-1 and recorded[len(group),name][keys[j]]!=decision:
                    raise AssertionError('Reference model disagrees with recorded prefix')
                correct[j]&=decision==result['earliest_success'][name]
        perfect[mask]=correct
    distribution=[Counter() for _ in keys]
    paired=Counter()
    for ordering in permutations(range(n)):
        mask=0;last_wrong=[-1 if x else 0 for x in perfect[0]]
        for count,index in enumerate(ordering,1):
            mask|=1<<index
            for j,correct in enumerate(perfect[mask]):
                if not correct:last_wrong[j]=count
        budgets=[k+1 for k in last_wrong]
        for d,k in zip(distribution,budgets):d[k]+=1
        a,_,p=budgets
        paired['tie' if a==p else 'AERA fewer' if a<p else 'midpoint fewer']+=1
    data=dict(orders=sum(paired.values()),units='Permutations of the same eight attempts, scored on the same three layouts',
              method='Offline order-invariant exemplar and threshold calculations, checked against recorded decisions at every original prefix. A budget greater than the number of examples represents an unreached criterion.',
              median_sustained_budget={k:median(d.elements()) for k,d in zip(keys,distribution)},
              histograms={k:dict(sorted(d.items())) for k,d in zip(keys,distribution)},
              paired_AERA_vs_midpoint=dict(paired))
    (evaluation/'order-sensitivity.json').write_text(json.dumps(data,indent=2))
    report=evaluation/'study-report.md'
    heading='## Sensitivity to the training order'
    main=report.read_text(encoding='utf-8').partition('\n'+heading)[0].rstrip()
    med=data['median_sustained_budget']
    appendix=(f"\n\n{heading}\n\nA post-hoc calculation checked all {data['orders']:,} orders of the same eight training attempts. "
              f"The AERA exemplar learner and the midpoint planner tied in {paired['tie']:,} orders. "
              f"Their median sustained budgets were {med['AERA']:g} and {med['midpoint_planner']:g}. "
              f"The prespecified threshold planner had a median budget of {med['planner']:g}. "
              "The calculation used the offline decision functions and reproduced all logged decisions on the original training order. "
              "The held-out scenes and physical grasp outcomes were reused.\n")
    report.write_text(main+appendix,encoding='utf-8')
    print(data['median_sustained_budget'],dict(paired))
if __name__=='__main__':run(Path(sys.argv[1]).resolve())
