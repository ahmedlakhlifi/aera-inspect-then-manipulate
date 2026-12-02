"""Paired integration checks. Scene settings are identical across vision modes."""
from pathlib import Path
import subprocess,sys,json,datetime,csv,html
ROOT=Path(__file__).resolve().parent

def report(out,rows):
    (out/'results.json').write_text(json.dumps(rows,indent=2))
    with (out/'results.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    body=''.join('<tr>'+''.join(f'<td>{html.escape(str(r[k]))}</td>' for k in ('scenario','vision','outcome','commands','position_error_m','reason'))+'</tr>' for r in rows)
    (out/'report.html').write_text('''<!doctype html><meta charset="utf-8"><title>Ned wrist-camera scenario checks</title>
<style>body{font:17px/1.5 system-ui;max-width:1300px;margin:35px auto;color:#182536;background:#f5f8fc}table{border-collapse:collapse;width:100%}td,th{padding:10px;border-bottom:1px solid #bac6d4}h1{color:#153961}</style>
<h1>Wrist-camera scenario checks</h1><p>The perception column records the setting requested on the command line. The wrist-camera controller uses FastSAM and SIFT for both settings. These rows therefore describe repeated runs of the wrist pipeline. They cannot establish a comparison with color-only object recognition.</p>
<p>Positive tasks require correct identity, physical placement within 55 mm, and an empty hand. In the absent-reference case the engine can inspect up to five times and must end the search before manipulation.</p>
<table><tr><th>Scene</th><th>Requested vision setting</th><th>Outcome</th><th>Commands</th><th>Physical error (m)</th><th>Reason</th></tr>'''+body+'''</table>
<p>The suite exercises the same manipulation task under changes in lighting, background, visibility and target presence. Each row describes a single run.</p>
<p>Each row's evidence directory is recorded in results.json/results.csv. Raw pixels, decoded proposals, SIFT scores, AERA actions and independent simulator checks are saved per run.</p>''',encoding='utf-8')

def main():
    out=ROOT/'benchmarks'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S');out.mkdir(parents=True)
    print('BENCHMARK',out,flush=True);rows=[]
    cases=['clear','distractors','lighting','background','occlusion','alternate','absent']
    for case in cases:
        for mode in ('color','fastsam-sift'):
            cmd=[sys.executable,str(ROOT/'run.py'),'--test','--scenario',case,'--vision',mode,'--scene-seed','2']
            if case=='alternate':cmd+=['--home','20','--goal','10']
            run=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True)
            (out/f'{case}-{mode}.log').write_text(run.stdout+'\n'+run.stderr)
            evidence=next((Path(l[8:]) for l in run.stdout.splitlines() if l.startswith('RESULTS ')),None)
            if evidence is None:raise RuntimeError('No run directory: '+run.stderr)
            result=json.loads((evidence/'summary.json').read_text()) if (evidence/'summary.json').exists() else {}
            error=json.loads((evidence/'error.json').read_text()) if (evidence/'error.json').exists() else {}
            commands=result.get('commands',error.get('commands_completed',0))
            if case=='absent':
                actions_path=evidence/'events.json'
                decisions_path=evidence/'inspection-decisions.json'
                actions=json.loads(actions_path.read_text()) if actions_path.exists() else []
                decisions=json.loads(decisions_path.read_text()) if decisions_path.exists() else []
                rejected=(decisions and decisions[-1]['action'].startswith('SEARCH_END ') and
                          all(e['command']=='inspect' for e in actions))
                outcome='correct rejection' if rejected else 'FAILED negative check'
            else:outcome='task passed' if run.returncode==0 else 'task incomplete'
            row=dict(scenario=case,vision=mode,outcome=outcome,commands=commands,
                     position_error_m=result.get('truth_target_error_m',''),reason=error.get('error',''),evidence=str(evidence))
            rows.append(row);report(out,rows);print(case,mode,outcome,flush=True)
    (ROOT/'latest-benchmark.txt').write_text(str(out))
    print('COMPLETE',out,flush=True)

if __name__=='__main__':main()
