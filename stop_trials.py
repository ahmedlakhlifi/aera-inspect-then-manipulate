"""Collect independent camera-and-grasp trials from reset Webots worlds."""
from pathlib import Path
from datetime import datetime
import json
import os
import socket
import subprocess
import sys
from prepare_scenes import build
from run import WEBOTS, ROOT

TRAIN = [('distractors',37,20), ('lighting',41,10), ('absent',43,5),
         ('background',47,5), ('lighting',53,0), ('absent',59,20),
         ('distractors',61,10), ('lighting',67,15)]
TEST = [('occlusion',113,[20,15,10,5,0]), ('background',127,[10,20,5,15,0]),
        ('absent',139,[5,0,15,20,10])]
CRITERION = 'At least budget k and at every later measured budget, stop at the first physically successful candidate in every test scene, or exhaust the five views if none succeeds.'
def save(path, data):
    path.write_text(json.dumps(data,indent=2),encoding='utf-8')

def trial(folder, scenario, seed, pose, approach_offset=0, *, teaching_caption=None):
    folder.mkdir(parents=True,exist_ok=True)
    if (folder/'attempt.json').exists():return
    world=build(scenario,seed,'wrist')
    with socket.socket() as port:
        port.bind(('127.0.0.1',0))
        number=port.getsockname()[1]
    env={k.upper():v for k,v in os.environ.items()}
    env.update(NED_STOP_PROBE=str(pose),NED_PROBE_APPROACH_OFFSET=str(approach_offset),NED_CAMERA='wrist',NED_GOAL='15',NED_INSPECTION_IDS='1',
               NED_SCENARIO=scenario,NED_RESULTS=str(folder),WEBOTS_HOME='C:/Program Files/Webots',
               WEBOTS_CONTROLLER_URL=f'ipc://{number}/AERA_Ned')
    flags=['--batch','--minimize','--mode=fast']
    if teaching_caption is not None:
        env['NED_GRASP_DEMO_CAPTION']=teaching_caption
        flags=['--mode=realtime']
    with (folder/'webots.log').open('w') as w,(folder/'controller.log').open('w') as c:
        sim=subprocess.Popen([str(WEBOTS),*flags,f'--port={number}',str(world)],env=env,cwd=WEBOTS.parent,stdout=w,stderr=subprocess.STDOUT)
        try:
            control=subprocess.Popen([sys.executable,str(ROOT/'controller.py')],env=env,cwd=ROOT,stdout=c,stderr=subprocess.STDOUT)
            try:
                control.wait(timeout=200)
                if not (folder/'attempt.json').exists():
                    raise RuntimeError(f'Incomplete probe in {folder}')
                try:sim.wait(timeout=10)
                except subprocess.TimeoutExpired:sim.terminate()
            finally:
                if control.poll() is None:control.terminate()
        finally:
            if sim.poll() is None:sim.terminate()
    print(folder.name,flush=True)

def main():
    folder=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'stop-studies'/datetime.now().strftime('%Y%m%d-%H%M%S')
    folder.mkdir(parents=True,exist_ok=True)
    plan=dict(train=TRAIN,test=TEST,criterion=CRITERION,success='Correct target lifted at least 12 mm immediately and again 0.5 simulated seconds later',
              algorithms={'AERA':'nearest labelled exemplar, Manhattan distance on target votes and signed margin, majority of equally near cases, conservative tie',
                          'planner':'empirical-risk-minimizing threshold on target votes or signed margin, also considers constant actions, conservative tie by fewer accepts then feature order then higher threshold'},
              no_examples='both keep looking',missing_candidate='no grasp available, no label and no training example',budgets='every prefix, including zero')
    planfile=folder/'plan.json'
    if planfile.exists() and json.loads(planfile.read_text())!=json.loads(json.dumps(plan)):raise ValueError('Plan changed')
    if not planfile.exists():save(planfile,plan)
    print(folder,flush=True)
    for i,(s,k,v) in enumerate(TRAIN):trial(folder/f'train-{i:02}-{s}-{k}-{v}',s,k,v)
    for s,k,poses in TEST:
        for i,v in enumerate(poses):trial(folder/f'test-{k}-{i}-{s}-{v}',s,k,v)
if __name__=='__main__':main()
