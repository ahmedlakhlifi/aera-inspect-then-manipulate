"""Physical Ned actuator and state abstraction, using Webots' Python API.

No task-solving action sequence here in normal mode. The motor routines are
supplied skills adapted from Cyberbotics' sample. Grasping uses contact physics;
we never assign the block's pose or attach it to the gripper.
"""
# Motor skill poses adapted from Cyberbotics ned_python.py (Apache-2.0).
# Copyright 1996-2024 Cyberbotics Ltd. See THIRD_PARTY.md.
from pathlib import Path
import os,sys,socket,json,math,csv,select,time
W=Path('C:/Program Files/Webots');os.environ['WEBOTS_HOME']=str(W)
os.add_dll_directory(str(W/'lib/controller'));sys.path.insert(0,str(W/'lib/controller/python'))
from controller import Supervisor
from vision import Vision
sim=Supervisor();DT=16;out=Path(os.environ['NED_RESULTS'])
# Ground truth below is used ONLY to place the target and audit outcomes.
block=sim.getFromDef('OBJECT');base=sim.getSelf().getPosition()
if os.environ.get('NED_CAMERA')=='wrist':
    from wrist_vision import WristVision
    vision=WristVision(sim,out)
    if os.environ.get('NED_INSPECTION_IDS')=='1':
        from inspection_features import InspectionFeatures
        vision.feature_bank=InspectionFeatures(vision.recognizer,out)
else:vision=Vision(sim,out)
initial=list(block.getPosition());source_angle=math.atan2(initial[1]-base[1],initial[0]-base[0])
goal=float(os.environ.get('NED_GOAL','15'));home=float(os.environ.get('NED_HOME','25'))
dx,dy=initial[0]-base[0],initial[1]-base[1];target_rotation=-goal/10
target_xy=[base[0]+math.cos(target_rotation)*dx-math.sin(target_rotation)*dy,base[1]+math.sin(target_rotation)*dx+math.cos(target_rotation)*dy]
sim.getFromDef('TARGET').getField('translation').setSFVec3f([*target_xy,.7405])
motors=[sim.getDevice(f'joint_{i}') for i in range(1,7)]
sensors=[sim.getDevice(f'joint_{i}_sensor') for i in range(1,7)]
for m,s in zip(motors,sensors):m.setVelocity(.5);s.enable(DT);m.setPosition(0)
if os.environ.get('NED_CAMERA')=='wrist':vision.pose_provider=lambda:[s.getValue() for s in sensors]
grip=sim.getDevice('gripper::left');grip.setVelocity(.02);grip.setPosition(.01)
g_sensor=sim.getDevice('gripper::left_sensor');g_sensor.enable(DT)
trajectory=(out/'physical-trajectory.csv').open('w',newline='');writer=csv.writer(trajectory)
writer.writerow(['sim_time','x','y','z','joint1','joint2','joint3','gripper'])
def step(seconds):
    for k in range(max(1,math.ceil(seconds/(DT/1000)))):
        if sim.step(DT)==-1:raise SystemExit(0)
        if wrist_mode and k%8==0 and 'NED_STOP_PROBE' not in os.environ:
            vision.preview(sensors[0].getValue())
        elif not wrist_mode and k%16==0 and vision.origin_angle is not None and 'NED_STOP_PROBE' not in os.environ:
            try:
                vision.observe((1.6-sensors[0].getValue())*10,g_sensor.getValue(),sim.getTime(),save=False)
            except ValueError:
                # Temporary motion occlusion is displayed, never sent as a fact.
                vision.display.setColor(0xff4444)
                vision.display.drawText('Camera occluded during motion',8,24)
        if k%4==0:writer.writerow([sim.getTime(),*block.getPosition(),*(s.getValue() for s in sensors[:3]),g_sensor.getValue()])
    trajectory.flush()
def label(i,text,y,color=0xffffff,size=.045):sim.setLabel(i,text,.025,y,size,color,0,'Arial')
teaching_caption=os.environ.get('NED_GRASP_DEMO_CAPTION')
wrist_mode=os.environ.get('NED_CAMERA')=='wrist'
label(0,'AERA: INSPECT, THEN MANIPULATE',.035,size=.065)
label(6,'GOAL: ATLAS (yellow A) to the green target',.87,0xffdc44,size=.038)
calibrating=os.environ.get('NED_CALIBRATION')=='1'
label(1,'Mechanical calibration script (not AERA)' if calibrating else 'AERA: chooses actions | Ned controller: executes motor skills',.13,0xa3d9ff)
label(5,'SUPPLIED: goal + models + motor/scan skills | AERA: chooses commands',.94,size=.032)
if teaching_caption:
    label(0,'AERA: LEARNING FROM A FAILED GRASP',.035,size=.060)
    label(1,teaching_caption,.13,0xa3d9ff)
    label(5,'The experiment sets the approach. Webots measures the lift.',.94,size=.032)
    label(6,'Teaching task: try to lift ATLAS',.87,0xffdc44,size=.038)
motors[0].setPosition(1.6-home/10);motors[1].setPosition(.69);motors[2].setPosition(.30);step(3)
home_z=initial[2]
def solids(node):
    result={}
    name=node.getField('name')
    if name:result[name.getSFString()]=node
    children=node.getBaseNodeField('children') if node.isProto() else node.getField('children')
    if children:
        for i in range(children.getCount()):result.update(solids(children.getMFNode(i)))
    endpoint=node.getField('endPoint')
    if endpoint and endpoint.getSFNode():result.update(solids(endpoint.getSFNode()))
    return result
robot_parts=solids(sim.getSelf())
def snapshot(name):
    data={key:dict(position=node.getPosition(),orientation=node.getOrientation()) for key,node in robot_parts.items() if key in ('jaw_1','jaw_2','base_gripper','hand_link')}
    data['object']=dict(position=block.getPosition())
    (out/(name+'.json')).write_text(json.dumps(data,indent=2))
    sim.exportImage(str(out/(name+'.png')),95)
# Keep evaluation truth in a separate file; it never enters AERA STATE messages.
audit=(out/'evaluation-truth.jsonl').open('w')
def observe(look=None):
    try:state=vision.observe((1.6-sensors[0].getValue())*10,g_sensor.getValue(),sim.getTime(),**({'look':look} if look is not None else {}))
    except ValueError as error:
        (out/'perception-failure.json').write_text(json.dumps(dict(reason=str(error),decision='withhold action',mode=vision.mode)))
        raise
    if state['xyz'] is None:return state
    others={}
    for i in range(2):
        node=sim.getFromDef(f'DISTRACTOR_{i}')
        if node:others[f'distractor_{i}']=list(node.getPosition())
    # Audit is written AFTER perception returns, and never feeds into it.
    xyz=list(block.getPosition());estimate=state['xyz']
    distances={'requested':math.dist(estimate[:2],xyz[:2])}
    distances.update({name:math.dist(estimate[:2],pos[:2]) for name,pos in others.items()})
    audit.write(json.dumps(dict(frame=state['frame'],xyz=xyz,target_xy=target_xy,others=others,
        estimated_xy_error_m=distances['requested'],nearest_object=min(distances,key=distances.get),
        reference_present=os.environ.get('NED_SCENARIO')!='absent'))+'\n');audit.flush()
    return state

def scan_wrist():
    """Supplied sensing sweep, visibly distinguished from AERA manipulation."""
    from wrist_geometry import camera_pose,MOUNT_OFFSET,MOUNT_ROTATION
    import numpy as np
    if os.environ.get('NED_CAMERA')!='wrist':raise RuntimeError('Wrist scan needs wrist camera')
    vision.scan_mode=True;records=[]
    label(1,'Sensing sweep: supplied routine | camera pose: joint encoders',.13,0xa3d9ff)
    for arc_position in (0,5,10,15,20,25,20,15,10,5,0):
        current=(1.6-sensors[0].getValue())*10
        label(2,f'PERCEPTION SCAN (supplied): camera arc {arc_position}',.23,0xffdc88)
        motors[0].setPosition(1.6-arc_position/10);step(abs(arc_position-current)/5+.7)
        state=vision.observe((1.6-sensors[0].getValue())*10,g_sensor.getValue(),sim.getTime())
        # Independent pose check only. These values never enter WristVision.
        hand=robot_parts['hand_link'];actual_R=np.array(hand.getOrientation()).reshape(3,3)
        actual_p=np.array(hand.getPosition())+actual_R@MOUNT_OFFSET
        predicted_p,predicted_R=camera_pose([s.getValue() for s in sensors])
        state.update(scan_arc=arc_position,encoder_pose_error_m=float(np.linalg.norm(actual_p-predicted_p)),
                     encoder_orientation_error_rad=float(np.arccos(np.clip((np.trace(predicted_R.T@(actual_R@MOUNT_ROTATION))-1)/2,-1,1))))
        records.append(state)
    current=(1.6-sensors[0].getValue())*10
    motors[0].setPosition(1.6-home/10);step(abs(home-current)/5+.7)
    vision.scan_mode=False
    label(2,'SCAN COMPLETE | world coordinates + persistent visual landmarks',.23,0x8ee5b4)
    (out/'wrist-scan.json').write_text(json.dumps(records,indent=2))
    sim.exportImage(str(out/'scene.png'),95)
    return dict(views=len(records),registered_identities=list(vision.memory),database_counts=vision.database.counts(),
                pose_error_max_m=max(r['encoder_pose_error_m'] for r in records))

look_records=[]
def inspect_once(number, arc_position=None):
    from inspection_policy import VIEW_ARCS
    if number!=len(look_records)+1 or number>len(VIEW_ARCS):
        raise RuntimeError(f'Invalid inspection sequence {number}')
    if arc_position is None:arc_position=VIEW_ARCS[number-1]
    current=(1.6-sensors[0].getValue())*10
    look_origin='Teaching observation' if teaching_caption else f'AERA requested look {number}'
    label(2,f'{look_origin} | camera arc {arc_position}',.23,0xffdc88)
    motors[0].setPosition(1.6-arc_position/10);step(abs(arc_position-current)/5+.7)
    state=observe(look=number)
    state.update(look=number,scan_arc=arc_position)
    look_records.append(state)
    (out/'inspection-observations.json').write_text(json.dumps(look_records,indent=2))
    motors[0].setPosition(1.6-home/10);step(abs(home-arc_position)/5+.7)
    return state['frame']

def inspect_workspace():
    """AERA selects this skill; Python supplies its bounded search trajectory.

    Only actual camera recognition can mark localization complete. No scan is
    called automatically from STATE, startup, or uncertainty handling.
    """
    records=[]
    label(1,'AERA DECISION: inspect | PYTHON EXECUTION: fixed camera search',.13,0xa3d9ff)
    for arc_position in (20,15,10,5,0):
        current=(1.6-sensors[0].getValue())*10
        label(2,f'SUPPLIED SCAN: camera arc {arc_position} (angle not selected by AERA)',.23,0xffdc88)
        motors[0].setPosition(1.6-arc_position/10);step(abs(arc_position-current)/5+.7)
        state=observe();records.append(state)
        if state['localized']:break
    current=(1.6-sensors[0].getValue())*10
    motors[0].setPosition(1.6-home/10);step(abs(home-current)/5+.7)
    (out/'inspection-observations.json').write_text(json.dumps(records,indent=2))
    if not records[-1]['localized']:raise RuntimeError('Inspection ended without recognizing object and destination')
    # The requested symbolic goal is supplied; verify the marker grounds it.
    if records[-1]['target_arc']!=round(goal):raise RuntimeError('Observed destination does not match the requested symbolic goal')

def close_and_lift(snapshots=False):
    motors[2].setPosition(.50);step(1.2)
    if snapshots:snapshot('before-close')
    grip.setPosition(0);step(1.5)
    if snapshots:snapshot('after-close')
    motors[2].setPosition(.30);step(1.2)

def score_lift(start_z, first_z):
    step(.5)
    heights=[start_z,first_z,block.getPosition()[2]]
    success=os.environ.get('NED_SCENARIO')!='absent' and min(heights[1:])-start_z>=.012
    return dict(heights=heights,outcome=success)

def execute(command,value):
    label(1,'AERA: chooses actions | Ned controller: executes motor skills',.13,0xa3d9ff)
    before=observe();label(2,f'{"Calibration script" if calibrating else "AERA DECISION"}: {command} {value:g} | Python executes skill',.23,0xffdc88)
    learned_grab=command=='grab' and os.environ.get('NED_LEARNED_STOP')=='1'
    if os.environ.get('NED_CAMERA')=='wrist' and command in ('grab','release') and not learned_grab and not before['observed_now']:
        raise RuntimeError('Contact skill withheld: requested object is remembered but not currently visible')
    look_frame=None;grasp_receipt=None
    if command=='inspect':
        if getattr(vision,'feature_bank',None) is None:inspect_workspace()
        else:look_frame=inspect_once(int(value))
    elif getattr(vision,'feature_bank',None) is None and not before['localized']:raise RuntimeError('Manipulation withheld: object position is unknown')
    elif command=='move':
        target=before['hand']+value
        if target<0 or target>25:raise RuntimeError('Requested position outside calibrated arc')
        motors[0].setPosition(1.6-target/10);step(abs(value)/5+.6)
    elif command=='grab':
        start_z=block.getPosition()[2]
        close_and_lift(snapshots=True)
        if learned_grab:grasp_receipt=score_lift(start_z,block.getPosition()[2])
    elif command=='release':
        motors[2].setPosition(.50);step(1.2);grip.setPosition(.01);step(.7)
        motors[2].setPosition(.30);step(1.2)
    else:raise RuntimeError('Unsupported AERA command')
    after=observe();label(3,f"Measured: hand {after['hand']} | block {after['object']} | lifted {after['held']==2}",.31,0x8ee5b4)
    return dict(command=command,value=value,before=before,after=after,look_frame=look_frame,grasp_receipt=grasp_receipt)

if 'NED_STOP_PROBE' in os.environ:
    from stopping_evidence import candidate,read_registry
    observe()  # Same opportunity to see the destination marker at home.
    frame=inspect_once(1,int(os.environ['NED_STOP_PROBE']))
    regions=json.loads((out/(frame+'-object-ids.json')).read_text())['objects']
    choice=candidate(regions,read_registry(out/'registered-sift-ids.txt'))
    receipt=dict(frame=frame,candidate=choice,outcome=None)
    if choice['mask']>=0:
        current=(1.6-sensors[0].getValue())*10
        approach=choice['arc']+int(os.environ.get('NED_PROBE_APPROACH_OFFSET','0'))
        if not 0<=approach<=25:raise ValueError('Probe approach outside calibrated workspace')
        motors[0].setPosition(1.6-approach/10);step(abs(approach-current)/5+.6)
        measured=(1.6-sensors[0].getValue())*10
        receipt.update(measured_hand_arc=measured,alignment_error=abs(round(measured)-choice['arc']))
        z0=block.getPosition()[2]
        close_and_lift()
        receipt.update(score_lift(z0,block.getPosition()[2]))
    if teaching_caption:
        if receipt['outcome'] is None:
            outcome_text='No measurable grasp candidate'
        else:
            outcome_text='ATLAS lifted' if receipt['outcome'] else 'Grasp missed: ATLAS stayed down'
        label(3,outcome_text,.31,0x8ee5b4 if receipt['outcome'] else 0xffcc88)
        step(.2)
        sim.exportImage(str(out/'teaching-result.png'),95)
        step(2)
    (out/'attempt.json').write_text(json.dumps(receipt,indent=2))
    trajectory.close();audit.close();sim.simulationQuit(0)
    raise SystemExit(0)

with socket.socket() as listener:
    listener.bind(('127.0.0.1',8123));listener.listen(1)
    while not select.select([listener],[],[],.01)[0]:step(.016)
    peer,_=listener.accept()
with peer,peer.makefile('r') as stream:
    peer.sendall(b'READY NED\n')
    for line in stream:
        parts=line.strip().split();cmd=parts[0]
        if cmd=='SCAN':
            result=scan_wrist();peer.sendall((json.dumps(result)+'\n').encode());continue
        if cmd=='SCAN_DONE':
            peer.sendall(b'{"scan_complete":true}\n');break
        if cmd=='CAPTURE':
            result=vision.capture()
            (out/'capture-truth.json').write_text(json.dumps(dict(object=list(block.getPosition()),target=target_xy)))
            sim.exportImage(str(out/'scene.png'),95)
            peer.sendall((json.dumps(result)+'\n').encode());break
        if cmd=='STATE':result=observe()
        elif cmd=='ACT':result=execute(parts[1],float(parts[2]))
        elif cmd=='FINISH':
            result=observe();label(2,'RUN COMPLETE | Inspect result and reasoning trace',.23,0x8ee5b4)
            step(.1);sim.exportImage(str(out/'scene.png'),95);peer.sendall((json.dumps(result)+'\n').encode());break
        else:raise RuntimeError('Invalid bridge request')
        peer.sendall((json.dumps(result)+'\n').encode())
trajectory.close();audit.close()
if os.environ.get('NED_AUTOQUIT'):sim.simulationQuit(0)
else:
    sim.simulationSetMode(Supervisor.SIMULATION_MODE_PAUSE)
    while sim.step(DT)!=-1:pass

