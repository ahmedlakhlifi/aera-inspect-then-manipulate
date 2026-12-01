"""Report measured results, the source of each decision, and experiment limits."""
import html
import json

def write_report(out,result,events):
    if result.get('inspection_input'):
        return write_id_report(out,result,events)
    rows=[]
    for i,event in enumerate(events,1):
        before,after=event['before'],event['after']
        rows.append(f"<tr><td>{i}</td><td>{html.escape(event['command'])} {event['value']:g}</td><td>{before['localized']} → {after['localized']}</td><td>{after['object']}</td><td>{after['held']==2}</td><td><a href='{after['frame']}-overlay.png'>Camera</a></td></tr>")
    page=f'''<!doctype html><meta charset="utf-8"><title>AERA inspection experiment</title>
<style>body{{font:18px/1.6 system-ui;max-width:1100px;margin:35px auto;color:#182536;background:#f5f8fc}}h1,h2{{color:#153961}}table{{border-collapse:collapse;width:100%}}td,th{{padding:10px;border-bottom:1px solid #bac6d4}}img{{max-width:100%}}.flow{{padding:20px;background:#e1edf9;border-radius:10px}}</style>
<h1>AERA chooses inspection, then manipulation</h1>
<p>Initial localization: <b>{result['initial_localized']}</b>. Inspection commands issued by AERA: <b>{result['inspection_commands']}</b>.</p>
<p>Camera placement check: <b>{result['success']}</b>. Independent physical check: <b>{result['truth_success']}</b>. Correct recognized identity: <b>{result['identity_correct']}</b>.</p>
<p>Physical target error: {result['truth_target_error_m']*1000:.1f} mm. Vision target error: {result['target_error_m']*1000:.1f} mm. Allowed placement error: 55 mm.</p>
<div class="flow">Unknown position → localization goal in Replicode → M_inspect backward chaining → measure command → Python camera-search skill → FastSAM + SIFT + RGB-D + encoders → localized fact and object position → AERA manipulation commands</div>
<h2>Commands received from the original IIIM engine</h2>
<table><tr><th>#</th><th>Command</th><th>Localized</th><th>Object arc</th><th>Holding</th><th>Evidence</th></tr>{''.join(rows)}</table>
<img src="scene.png"><img src="camera-latest.png">
<h2>Who decides what?</h2><p>AERA selects the inspection command using supplied Replicode models. Python supplies the bounded search trajectory (up to five viewpoints), motor skills, recognition thresholds, coordinate transforms and persistence rules. It executes inspection only after CMD inspect arrives from AERA. There is no automatic initial sweep.</p>
<p>We supply the task order: obtain localization, transport ATLAS to arc 15, then empty the hand. The green marker must visually agree with the requested destination. Unknown object positions are withheld from AERA. The wire placeholder zero is ignored until localized=1.</p>
<h2>What this demonstrates</h2><p>This run tests whether original IIIM AERA can use an authored sensing model to obtain missing observations and continue manipulation. The separate real-engine controls remove the sensing model or start with known position. Their device is synthetic and their results must be distinguished from this Webots run.</p>
<h2>Limits</h2><p>This is initial discovery with one supplied inspection skill, not learned viewpoint selection, calibrated probabilistic uncertainty, or recovery after a hidden object moves. Remembered positions remain localized off-screen; contact actions require a current view. SIFT references, the inspection trajectory and action models are supplied. Motion uses the existing calibrated one-dimensional arc. AERA does not receive raw images or SIFT descriptors.</p>
<p>The original C++ engine runs in Ubuntu with a custom I/O adapter and documented Linux compatibility corrections. Webots and vision run on Windows. Simulator object poses are used only for scene setup and separate scoring.</p>
<h2>Inspect the evidence</h2><p><a href="seed.replicode">Executed Replicode</a> · <a href="runtime_out.txt">AERA reasoning trace</a> · <a href="decompiled_objects.txt">Facts/models</a> · <a href="aera-protocol.jsonl">Exact bridge messages</a> · <a href="inspection-observations.json">Inspection camera observations</a> · <a href="events.json">Executed commands</a> · <a href="summary.json">Measured results</a></p>'''
    page=page.replace('<h2>Inspect the evidence</h2>', '<h2>Open the reasoning graph</h2><p>Use the desktop shortcut <b>AERA - Inspection Reasoning</b>. It opens this demo\'s latest completed run in the official Visualizer. Press Play. This is recorded reasoning, not a live camera feed. AERA calls its sensing action <b>measure</b>; the bridge calls the same action <b>inspect</b>. Distinguish simulated goals from executed commands using the bridge log.</p><h2>Inspect the evidence</h2>')
    (out/'report.html').write_text(page,encoding='utf-8')


def write_id_report(out,result,events):
    looks=json.loads((out/'inspection-decisions.json').read_text())
    rows=[]
    for look in looks:
        frame=look['frame']
        rows.append(f"<tr><td>{look['look']}</td><td>{look['regions']}</td><td>{look['distinct_ids']}</td>"
                    f"<td>{look['mask']}</td><td>{look['atlas']} / {look['competitor']}</td>"
                    f"<td>{html.escape(look['action'])}"+(f"<br>{sum(look['nearest_outcomes'])} of {len(look['nearest_outcomes'])} closest examples succeeded" if 'nearest_outcomes' in look else "")+f"</td><td><a href='{frame}-overlay.png'>Wrist image</a> · "
                    f"<a href='{frame}-object-ids.json'>IDs by mask</a></td></tr>")
    actions=' → '.join(f"{e['command']} {e['value']:g}" for e in events)
    rule="Replicode accepts a reachable candidate with at least eight target IDs and a lead of at least three over competing evidence."
    if (out/'grasp-lessons.txt').exists():
        budget=len((out/'grasp-lessons.txt').read_text().splitlines())
        rule=f"The AERA user program learned from {budget} recorded grasp attempts. It compares target support and its lead over competing evidence with past attempts. Replicode accepts a reachable mask when successful examples form a majority among the closest matches."
    page=f"""<!doctype html><meta charset="utf-8"><title>Inspect then Manipulate</title>
<style>body{{font:17px/1.5 system-ui;max-width:1050px;margin:32px auto;color:#20332f}}td,th{{text-align:left;padding:8px;border-bottom:1px solid #ccd6d1}}table{{border-collapse:collapse}}</style>
<h1>Inspect then Manipulate</h1><p>{html.escape(actions)}</p>
<p>Webots placement check <b>{'passed' if result['truth_success'] else 'failed'}</b>.
Distance to the target center was {1000*result['truth_target_error_m']:.1f} mm.</p>
<h2>Decisions after each wrist look</h2><table><tr><th>Look</th><th>Masks</th><th>Distinct IDs</th><th>Candidate mask</th><th>Target / competing IDs</th><th>Engine output</th><th>Evidence</th></tr>{''.join(rows)}</table>
<p>Each inspection moves to one preset wrist pose. Python sends the individual SIFT IDs, image center and measured arc for each anonymous FastSAM mask. Registration uses the three supplied object textures. A user program inside AERA counts matching reference IDs per mask. {rule} On a rejected view it requests another look or ends the search after five poses.</p>
<p>The initial inspection and the transport commands use supplied planning models. Once AERA selects a mask, its measured arc guides the approach. Post-grasp tracking and holding estimates come from the existing wrist pipeline.</p>
<p><a href="aera-protocol.jsonl">Wire messages</a> · <a href="inspection-support.txt">Native mask scores</a> · <a href="seed.replicode">Executed rules</a> · <a href="inspection-decisions.json">Verified trace links</a></p>"""
    (out/'report.html').write_text(page,encoding='utf-8')
