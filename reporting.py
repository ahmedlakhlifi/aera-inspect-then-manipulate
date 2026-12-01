"""Human-readable evidence report; all outcomes are read from measured results."""
import html,json

def write_report(out,result,events):
    wrist=result.get('camera')=='wrist'
    camera_description=('The camera moves rigidly with the wrist. Joint encoders and calibrated arm geometry project its RGB-D observations into the world frame. The initial sensing sweep is supplied Python code. Off-screen positions are explicitly remembered; contact actions require a current view. See mapping-validation.json for the sensing test and feature-memory.json for the persistent feature database.' if wrist else 'The camera is fixed at an angled table view, not on the gripper.')
    if wrist:camera_description+=' <a href="mapping-report.html">Open the camera-motion and memory report.</a>'
    rows=[]
    for i,e in enumerate(events):
        a=e['after'];m=a['block_detection'].get('fastsam_sift',{})
        rows.append(f"<tr><td>{i+1}</td><td>{e['command']} {e['value']:g}</td><td>{a['object']}</td><td>{a['held']==2}</td><td>{m.get('inliers','—')}</td><td><a href='{a['frame']}-overlay.png'>Frame</a></td></tr>")
    recognition=[json.loads(p.read_text()) for p in out.glob('*-recognition.json')]
    inference=[r['seconds'] for r in recognition if 'seconds' in r and not r.get('identical_frame_cache')]
    timing=f'{sum(inference)/len(inference):.3f} s' if inference else 'not applicable'
    text=f'''<!doctype html><meta charset="utf-8"><title>Ned perception + AERA</title>
<style>body{{font:18px/1.6 system-ui;max-width:1100px;margin:35px auto;color:#182536;background:#f5f8fc}}h1,h2{{color:#153961}}table{{border-collapse:collapse;width:100%}}td,th{{padding:10px;border-bottom:1px solid #bac6d4}}img{{max-width:100%}}.camera{{width:650px}}.pipeline{{padding:20px;background:#e1edf9;border-radius:10px}}</style>
<h1>Ned: reference recognition and original IIIM AERA</h1>
<p>Perception: <b>{result['vision']}</b>. Scene: <b>{result['scenario']}</b>. Scene seed: {result['scene_seed']}.</p>
<p>Camera placement check: <b>{result['success']}</b>. Independent physical check: <b>{result['truth_success']}</b>. Correct identity at every recorded observation: <b>{result['identity_correct']}</b>.</p>
<p>Final physical target error: {result['truth_target_error_m']*1000:.1f} mm. Camera target error: {result['target_error_m']*1000:.1f} mm. Maximum camera XY surface-to-object-center error: {result['max_camera_xy_error_m']*1000:.1f} mm. Placement tolerance: 55 mm.</p>
<img class="camera" src="camera-latest.png"><img src="scene.png">
<h2>What each component does</h2>
<div class="pipeline">RGB image → FastSAM instance masks → SIFT reference matching → identity ATLAS<br>Mask + depth → surface XYZ → symbolic position / holding<br>Original C++ AERA + supplied Replicode models → move / grab / release<br>Ned motor routines → physical contact → new camera observation</div>
<p>In color mode, magenta pixel groups replace FastSAM and SIFT. The destination is a green marker in both modes, measured once before it becomes partly covered. The joint encoder supplies hand position in both modes.</p>
<p>Python binds the visually recognized requested object to AERA's existing entity <code>s</code>. AERA receives timestamped position and holding facts; SIFT descriptors and neural masks stay in the perception layer. Distractor identities appear in the perception evidence but are not supplied as extra AERA planning objects.</p>
<h2>Actions actually issued by AERA</h2><table><tr><th>#</th><th>Command</th><th>Observed block arc</th><th>Holding</th><th>SIFT inliers</th><th>Evidence</th></tr>{''.join(rows)}</table>
<h2>Supplied knowledge and learning claims</h2>
<p>Reference texture images, rectangular-face template variants, camera calibration, color target convention, motor skills, task goals and AERA action models are supplied. FastSAM uses pretrained neural weights. SIFT uses all 128 descriptor dimensions with ratio matching and geometric verification. Nothing here demonstrates AERA learning manipulation models or autonomous causal diagnosis.</p>
<p>The task requests the reference identity ATLAS at the observed target, followed by empty hand. This goal sequencing is supplied in seed.py. AERA chooses the motor-skill commands through its existing models. Failed recognition withholds action through a Python rule; this is not an AERA-invented recovery policy.</p>
<h2>Performance and limits</h2><p>Mean uncached FastSAM + SIFT detection time: {timing}. Identical RGB and depth frames can reuse the same result; the exact input hash and cache flag are logged. During motion the viewer shows live pixels; fresh facts are supplied after a motor skill finishes.</p>
<p>{camera_description} The label textures help SIFT; featureless objects are outside this test. The pickup position and motor trajectory are calibrated; the alternate case changes hand start and destination. No arbitrary 3D grasp planner or obstacle-avoidance planner is present. No simulator object pose is used to recognize or locate the requested object.</p>
<h2>Evidence and code</h2><p>Raw RGB, compressed depth NPZ, annotated frames, decoded proposals and SIFT scores are saved in this directory. events.json records commands; evaluation-truth.jsonl is isolated simulator scoring. runtime_out.txt and seed.replicode preserve the AERA trace and inputs. See the project README for the complete code map and benchmark commands.</p>'''
    (out/'report.html').write_text(text,encoding='utf-8')
