"""Evidence that camera-image movement differs from world-object movement."""
import json,html
import numpy as np

def write_scan_report(out):
    scan=json.loads((out/'wrist-scan.json').read_text())
    memory=json.loads((out/'feature-memory.json').read_text())
    current=[r for r in memory['observations'] if r['frame'].startswith(out.name+'/')]
    measurements=[]
    for key in ('atlas','birch','cedar'):
        # Multiple overlapping FastSAM proposals in one image aren't independent
        # views. Aggregate each identity once per frame for the stability score.
        grouped={}
        for r in current:
            if r['object_key']==key:grouped.setdefault(r['frame'],[]).append(r)
        world=[];pixels=[]
        for rows in grouped.values():
            world.append(np.median([[r['world_x'],r['world_y'],r['world_z']] for r in rows],axis=0))
            pixels.append(np.median([[r['pixel_x'],r['pixel_y']] for r in rows],axis=0))
        if len(world)<2:continue
        world=np.array(world);pixels=np.array(pixels)
        measurements.append(dict(identity=key,views=len(world),world_spread_m=float(np.linalg.norm(world-np.median(world,axis=0),axis=1).max()),
            image_span_pixels=float(np.linalg.norm(pixels[:,None]-pixels[None,:],axis=2).max()),world_positions=world.tolist(),image_positions=pixels.tolist()))
    result=dict(scan_views=len(scan),pose_error_max_m=max(r['encoder_pose_error_m'] for r in scan),
                orientation_error_max_rad=max(r['encoder_orientation_error_rad'] for r in scan),identities=measurements,database=memory['database'],database_counts=memory['counts'])
    # These checks validate this scene's mapping only, not general SLAM.
    result['mapping_check_passed']=result['pose_error_max_m']<.005 and any(r['identity']=='atlas' and r['views']>=3 and r['world_spread_m']<.04 and r['image_span_pixels']>100 for r in measurements)
    (out/'mapping-validation.json').write_text(json.dumps(result,indent=2))
    rows=''.join(f"<tr><td>{r['identity']}</td><td>{r['views']}</td><td>{r['image_span_pixels']:.0f} px</td><td>{r['world_spread_m']*1000:.1f} mm</td></tr>" for r in measurements)
    frames=''.join(f"<figure><a href='{r['frame']}-overlay.png'><img src='{r['frame']}-overlay.png'></a><figcaption>Scan arc {r['scan_arc']} — visible: {html.escape(', '.join(r['visible']))}</figcaption></figure>" for r in scan)
    report=f'''<!doctype html><meta charset="utf-8"><title>Ned wrist camera and visual memory</title>
<style>body{{font:18px/1.6 system-ui;max-width:1150px;margin:35px auto;background:#f5f8fc;color:#182536}}table{{border-collapse:collapse;width:100%}}td,th{{padding:12px;border-bottom:1px solid #b5c4d5}}figure{{display:inline-block;width:340px;margin:12px}}img{{width:100%}}.flow{{background:#e1edf9;padding:20px}}</style>
<h1>Moving wrist camera: image change versus object movement</h1>
<p>Mapping check passed: <b>{result['mapping_check_passed']}</b>. Camera pose uses six joint encoders, the Ned arm geometry and a rigid wrist mount. Camera position audit error: {result['pose_error_max_m']*1000:.3f} mm maximum.</p>
<div class="flow">RGB-D wrist camera + encoders → camera-relative 3D points → arm forward kinematics → world-frame landmarks → persistent SQLite memory</div>
<p>The objects remain stationary during a supplied sensing sweep. The camera moves with the wrist. World spread measures variation of the observed visible surface, not object-center accuracy; different faces naturally have different surface centroids.</p>
<table><tr><th>Identity</th><th>Distinct frames</th><th>Image movement</th><th>World spread around median</th></tr>{rows}</table>
<h2>Persistent feature database</h2><p>Database: <code>{html.escape(memory['database'])}</code>. {memory['counts']['total_features']} landmarks, including {memory['counts']['confirmed_features']} confirmed in distinct camera views. Every descriptor stores all 128 SIFT values. Position and descriptor gates associate repeat observations. Unmatched features start tentative. Multiple overlapping masks and unfamiliar views do not automatically mean new objects.</p>
<p>Known identities come from supplied reference patterns. Unidentified proposals are stored as tentative visual landmarks, without inventing an object name. View matching is fallible; full autonomous object discovery and SLAM are not demonstrated. The robot base and camera mounting calibration are supplied. During manipulation moving-object surfaces can create additional spatial landmarks.</p>
<h2>Who controls this experiment?</h2><p>This scan is a supplied Python sensing routine. It issues no AERA manipulation goals. The existing fixed-camera AERA demo remains available, and wrist mode can separately attempt the same AERA task after scanning. Persisted off-screen positions must be identified as remembered observations; they are not fresh camera measurements.</p>
<h2>Actual wrist frames</h2>{frames}<p>See frame recognition JSON for pose, joint values and visual matches. feature-memory.json provides database observations. wrist-scan.json contains isolated pose audits. No object or camera truth is used in perception.</p>'''
    (out/'mapping-report.html').write_text(report,encoding='utf-8')
    (out/'report.html').write_text(report,encoding='utf-8')
    return result
