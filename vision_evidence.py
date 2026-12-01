"""Build read-only perception provenance from saved protocol and engine evidence.

Legacy runs have no shared observation ID inside AERA. Reconstruct the ordered
input batches and fail closed unless every value agrees with the wire protocol.
Never use evaluation-truth.jsonl, predictions, or nearest-time image matching.
"""
from pathlib import Path
import json, re, html, shutil

def build(run, folder):
    run, folder = Path(run), Path(folder)
    if (run/'inspection-decisions.json').exists():
        from inspection_audit import audit
        records=[]
        for look in audit(run):
            frame=look['frame']
            for suffix in ('-overlay.png','-rgb.png'):
                shutil.copy2(run/(frame+suffix),folder/(frame+suffix))
            body=(f"<h2>Wrist look {look['look']}</h2><p>{look['regions']} FastSAM masks carried "
                  f"{look['distinct_ids']} distinct SIFT IDs. Mask {look['mask']} had {look['atlas']} target IDs "
                  f"and {look['competitor']} competing IDs. Replicode issued <b>{html.escape(look['action'])}</b>.</p>"
                  f'<img width="360" height="360" src="{frame}-overlay.png">')
            if 'training_attempts' in look:
                wins=sum(look['nearest_outcomes']);total=len(look['nearest_outcomes'])
                body+=f"<p>Grasp forecast used {look['training_attempts']} training attempts. Of the {total} closest matches, {wins} succeeded. Training attempt numbers: {look['nearest_attempts']}.</p>"
            records.append(dict(title=f"Look {look['look']} · {look['time']}",frame=frame,fresh=True,
                                labels=look['labels'],html=body))
        result=dict(version=1,run=str(run),mapping='per-look ID and native fact verification',records=records,
                    labels={label:i for i,rec in enumerate(records) for label in rec['labels']})
        (folder/'vision-evidence.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        return result
    obs = {x['frame']: x for x in json.loads((run/'observations.json').read_text())}
    wire = [json.loads(x) for x in (run/'aera-protocol.jsonl').read_text().splitlines()]
    wire = [x for x in wire if x['direction']=='to AERA' and x['line'].startswith('STATE ')]
    text = (run/'decompiled_objects.txt').read_text()
    vals = dict(re.findall(r'\b(mk_val\d+):\(mk.val ([^\n]+?) 1\)', text))
    facts = re.findall(r'^\d+\(\d+\) (fact_\d+):\(fact (mk_val\d+) (\d+s:\d+ms:\d+us) (\d+s:\d+ms:\d+us) 1 1\)', text, re.M)
    batches = {}
    for label, ref, start, end in facts:
        if ref in vals:
            batches.setdefault(start, {}).setdefault(vals[ref], []).append(label)
    def micros(t):
        s,m,u=map(int,re.findall(r'\d+',t)); return s*1000000+m*1000+u
    batches = [(t,b) for t,b in sorted(batches.items(), key=lambda x:micros(x[0])) if any(k.startswith('h position ') for k in b)]
    if len(batches)!=len(wire):
        raise ValueError(f'Cannot verify provenance: {len(batches)} engine batches vs {len(wire)} wire messages')
    records=[]; labels={}
    for i, ((t,b),w) in enumerate(zip(batches,wire)):
        _,h,c,s,held,known=w['line'].split()
        expected={f'h position {h}',f'c position {c}',f's localized {known}', 'h holding '+{'0':'[]','1':'[c]','2':'[s]'}[held]}
        if known=='1': expected.add(f's position {s}')
        if set(b)!=expected: raise ValueError(f'Input batch {i+1} mismatch: {set(b)} != {expected}')
        o=obs[w['frame']]; block=o.get('block_detection',{})
        frame=block.get('observed_frame',w['frame'])
        for f in {frame,w['frame']}:
            for suffix in ('-overlay.png','-rgb.png'):
                src=run/(f+suffix)
                if src.exists(): shutil.copy2(src,folder/src.name)
        fresh=bool(o.get('observed_now'))
        def esc(v):return html.escape(str(v))
        body=f'<h2>Observation {i+1}: {esc(w["frame"])}</h2><p><b>FastSAM regions → SIFT identity → depth + camera pose → symbolic fact</b></p>'
        body+=f'<p><img width="360" height="360" src="{w["frame"]}-overlay.png"></p>'
        body+=f'<p>Engine time: {t}. Webots time: {o.get("sim_time")} s. These clocks are different.</p>'
        body+=f'<p><b>{"Fresh ATLAS recognition" if fresh else "Remembered localization; ATLAS not recognized in this frame" if known=="1" else "ATLAS not localized: position withheld"}</b></p>'
        body+=f'<p>Identity: {esc(block.get("identity","unavailable"))}<br>SIFT geometric inliers: {esc(block.get("inliers","unavailable"))}<br>Last recognition frame: {esc(frame)}<br>Observation age: {esc(o.get("observation_age_s","unavailable"))} s<br>Estimated world XYZ (metres): {esc(o.get("xyz"))}<br>Abstract ATLAS position: {esc(s if known=="1" else "withheld")} (10 units/radian, not metres)</p>'
        body+=f'<p>Sent to AERA:<br><code>{esc(w["line"])}</code></p><p>h position comes from encoders; c=100 is an unused legacy channel. Target uses green-marker detection. Neither is a SIFT position measurement.</p>'
        if frame!=w['frame']:body+=f'<p><b>Last ATLAS recognition (cached evidence)</b></p><img width="360" height="360" src="{frame}-overlay.png">'
        body+='<p>FastSAM proposes regions; SIFT identifies the object. Depth and encoder-derived camera pose estimate position. AERA receives the resulting symbols, not these images or descriptors.</p><p>Link method: ordered protocol/engine batches, with every state value checked. Reconstructed from saved logs; not a shared runtime observation ID.</p>'
        # Only the first fact for each input value is the device-injected source.
        # Auto-focus copies link back to it; do not tag later inferred duplicates.
        associated=[ls[0] for value,ls in b.items() if value.startswith('s position ') or value.startswith('s localized ')]
        record=dict(title=f'{t} | {w["frame"]} | ATLAS '+(s if known=='1' else 'unknown'),html=body,labels=associated,frame=w['frame'],recognition_frame=frame,fresh=fresh,wire=w['line'])
        for label in associated:labels[label]=len(records)
        records.append(record)
    result=dict(version=1,run=str(run),mapping='validated ordered input batches',records=records,labels=labels)
    (folder/'vision-evidence.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result
