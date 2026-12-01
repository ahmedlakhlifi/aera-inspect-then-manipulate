"""Shared, outcome-blind candidate for forced grasps and the simple planner."""
from collections import Counter

def candidate(regions, registry):
    ranks = []
    for mask, region in enumerate(regions):
        if region['arc'] is None or region['arc'] < 0:
            continue
        votes = Counter(registry.get(k) for k in region['ids'])
        ranks.append((mask, region['arc'], votes[1], max(votes[2], votes[3])))
    mask, arc, target, rival = max(ranks, key=lambda v: (v[2]-v[3], v[2]), default=(-1,-1,0,0))
    rival = max([rival] + [a for _, pos, a, other in ranks if abs(pos-arc)>1 and a>other])
    return dict(mask=mask, arc=arc, target=target, margin=target-rival)

def read_registry(path):
    return dict(tuple(map(int,line.split())) for line in path.read_text().splitlines())

def lesson(regions, outcome):
    fields=[int(outcome),len(regions)]
    for region in regions:
        fields.extend([-1 if region['arc'] is None else region['arc'],len(region['ids']),*region['ids']])
    return ' '.join(map(str,fields))+'\n'

def nearest(samples, target, margin):
    if not samples:return False
    distances=[abs(a-target)+abs(m-margin) for a,m,_ in samples]
    votes=[y for d,(_,_,y) in zip(distances,samples) if d==min(distances)]
    return 2*sum(votes)>len(votes)
