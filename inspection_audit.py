"""Check the recorded masks, Replicode input facts, and the command after each look."""
from collections import Counter
from pathlib import Path
import json
import re

def audit(folder):
    folder=Path(folder)
    wire=[json.loads(x) for x in (folder/'aera-protocol.jsonl').read_text().splitlines()]
    dump=(folder/'decompiled_objects.txt').read_text()
    runtime=(folder/'runtime_out.txt').read_text()
    injected=set(re.findall(r' I/O device inject (\d+),',runtime))
    facts={}
    for oid,label,marker,t in re.findall(r'^(\d+)\(\d+\) (\w+):\(fact (\w+) (\d+s:\d+ms:\d+us) ',dump,re.M):
        if marker not in facts or oid in injected:
            facts[marker]=(label,t,oid)
    native={}
    for marker,prop,values in re.findall(r'^\d*\(\d+\) (\w+):\(mk\.val s (sift_members|look_end|sight_support|stop_forecast) \[([\d\s-]+)\] 1\)',dump,re.M):
        data=tuple(map(int,values.split()))
        label,t,oid=facts[marker]
        if prop in ('sift_members','look_end') and oid not in injected:raise ValueError(f'Unrecorded camera injection {label}')
        native.setdefault((data[0],prop),[]).append((data,label,t))
    registry=dict(tuple(map(int,l.split())) for l in (folder/'registered-sift-ids.txt').read_text().splitlines())
    outputs=[]
    learned=(folder/'grasp-lessons.txt').exists()
    if learned:
        from stopping_evidence import nearest
        budget=len((folder/'grasp-lessons.txt').read_text().splitlines())
        samples=[tuple(map(int,line.split()[2:])) for line in (folder/'inspection-support.txt').read_text().splitlines() if line.startswith('learn ')][:budget]
        if len(samples)!=budget:raise ValueError('Incomplete native training trace')
    bound=False
    grabbed=False
    for ix,row in enumerate(wire):
        fields=row['line'].split()
        if fields[0]=='FEEDBACK':
            if not (learned and bound and grabbed and fields[2] in ('0','1')):raise ValueError('Outcome before grasp')
            fields=fields[3:]
        if row['direction']=='from AERA':
            if fields[0]=='BOUND':bound=True
            if fields[:2]==['CMD','grab']:grabbed=True
        elif fields[0] not in ('LOOK','SENSE','TRACK') or (fields[0]=='TRACK' and not (bound and grabbed)):
            raise ValueError('Unexpected supervisory input on the inspection protocol')
        if fields[0]!='LOOK':continue
        _,serial,hand,held,num=fields[:5]
        i=int(serial)
        obj=json.loads((folder/(row['frame']+'-object-ids.json')).read_text())
        regions=obj['objects']
        if i!=len(outputs)+1 or obj['look']!=i or obj['frame']!=row['frame'] or len(regions)!=int(num):
            raise ValueError('Wrist image does not match its inspection packet')
        expected=[];payload=[];ranks=[]
        for n,region in enumerate(regions):
            ids=region['ids'];x,y=region['center'];arc=region['arc'] if region['arc'] is not None else -1
            if ids!=sorted(set(ids)):raise ValueError('Repeated ID inside a mask')
            payload.extend((x,y,arc,len(ids),*ids))
            for ofs in range(0,max(1,len(ids)),100):expected.append((i,n,x,y,arc,ofs,*ids[ofs:ofs+100]))
            votes=Counter(registry.get(k) for k in ids)
            if arc>=0:ranks.append((n,arc,votes[1],max(votes[2],votes[3])))
        if payload!=list(map(int,fields[5:])):raise ValueError('Bridge modified camera IDs or geometry')
        chunks=native.get((i,'sift_members'),[])
        if Counter(expected)!=Counter(t[0] for t in chunks):raise ValueError(f'Native mask or feature IDs missing from look {i}')
        footer=native[i,'look_end'];scores=native[i,'sight_support']
        if len(footer)!=1 or footer[0][0]!=(i,len(expected)) or len(scores)!=1:raise ValueError('Incomplete native look')
        best=max(ranks,key=lambda v:(v[2]-v[3],v[2]),default=(-1,-1,0,0))
        n,arc,a,rival=best
        rival=max([rival]+[v[2] for v in ranks if abs(v[1]-arc)>1 and v[2]>v[3]])
        if scores[0][0]!=(i,n,a,rival):raise ValueError('Native evidence and reference-ID counts disagree')
        answer=next((m['line'] for m in wire[ix+1:] if m['line'].split()[0] in ('CMD','BOUND','SEARCH_END')),None)
        from inspection_policy import VIEW_ARCS
        accept=a>=8 and a>=rival+3
        if learned:
            forecast=native[i,'stop_forecast']
            accept=n>=0 and nearest(samples,a,a-rival)
            if len(forecast)!=1 or forecast[0][0]!=(i,n,int(accept),budget):raise ValueError('Incorrect native grasp forecast')
            scores=scores+forecast
        expected_action=(f'BOUND {i} {n} {arc}' if accept else
                         f'SEARCH_END {i}' if i==len(VIEW_ARCS) else f'CMD inspect {i+1}')
        if answer!=expected_action:raise ValueError(f'Look {i}: expected {expected_action}, saw {answer}')
        outputs.append(dict(look=i,frame=row['frame'],regions=len(regions),distinct_ids=len({k for r in regions for k in r['ids']}),
                            mask=n,arc=arc,atlas=a,competitor=rival,action=answer,time=scores[0][2],
                            labels=[s[1] for s in chunks+footer+scores]))
        if learned:
            distances=[abs(target-a)+abs(margin-(a-rival)) for target,margin,_ in samples]
            closest=[index+1 for index,distance in enumerate(distances) if distance==min(distances)]
            outputs[-1].update(training_attempts=budget,predicts_grasp_success=accept,nearest_attempts=closest,
                               nearest_outcomes=[samples[index-1][2] for index in closest])
    if not outputs:raise ValueError('No per-look camera evidence')
    return outputs

