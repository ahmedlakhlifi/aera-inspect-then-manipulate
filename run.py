"""Original AERA <-> measured Webots Ned state. No fallback task planner."""
from pathlib import Path
import os,sys,socket,subprocess,time,datetime,json,argparse,hashlib,html
from seed import configure
from engine_process import engine_command
from prepare_scenes import build,SCENARIOS
ROOT=Path(__file__).resolve().parent
WEBOTS=Path('C:/Program Files/Webots/msys64/mingw64/bin/webotsw.exe')
def save(path,value):path.write_text(json.dumps(value,indent=2),encoding='utf-8')
def connect(port,process,seconds=60):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if process.poll() is not None:break
        try:
            sock=socket.create_connection(('127.0.0.1',port),.2);sock.settimeout(45);return sock
        except OSError:time.sleep(.1)
    raise RuntimeError(f'Could not connect on {port}; process exit={process.poll()}; inspect saved logs')
def main():
    p=argparse.ArgumentParser();p.add_argument('--test',action='store_true');p.add_argument('--capture',action='store_true');p.add_argument('--vision',choices=['color','fastsam-sift'],default='fastsam-sift');p.add_argument('--scenario',choices=SCENARIOS,default='distractors');p.add_argument('--scene-seed',type=int,default=1);p.add_argument('--actuator-check',action='store_true');p.add_argument('--transport-only',action='store_true');p.add_argument('--goal',type=int,default=15,choices=range(5,21));p.add_argument('--home',type=int,default=25,choices=range(15,26))
    p.add_argument('--camera',choices=['wrist'],default='wrist')
    p.add_argument('--stop-policy',choices=['learned','fixed'],default='learned')
    p.add_argument('--lessons',type=Path,help='Use only these recorded training attempts')
    p.add_argument('--frozen-stop',action='store_true',help='Withhold outcome updates during evaluation')
    args=p.parse_args()
    if args.actuator_check or args.capture:p.error('This experiment runs AERA inspection followed by manipulation')
    world=build(args.scenario,args.scene_seed,args.camera)
    # Each run targets its own Webots IPC endpoint, including when a completed
    # simulation is still open in the desktop viewer.
    with socket.socket() as simulator_socket:
        simulator_socket.bind(('127.0.0.1',0))
        simulator_port=simulator_socket.getsockname()[1]
    for port in (8096,8123):
        with socket.socket() as check:
            if os.name=='nt':check.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            try:check.bind(('127.0.0.1',port))
            except OSError as error:raise RuntimeError(f'Port {port} is occupied. Close the previous Ned Webots demo before launching again.') from error
    out=ROOT/('mechanical-checks' if args.actuator_check else 'results')/datetime.datetime.now().strftime('%Y%m%d-%H%M%S');out.mkdir(parents=True)
    print('RESULTS',out,flush=True)
    env={k.upper():v for k,v in os.environ.items()};env['NED_RESULTS']=str(out);env['WEBOTS_HOME']='C:/Program Files/Webots';env['WEBOTS_CONTROLLER_URL']=f'ipc://{simulator_port}/AERA_Ned'
    env['NED_GOAL']=str(args.goal);env['NED_HOME']=str(args.home)
    env['NED_VISION']=args.vision
    env['NED_SCENARIO']=args.scenario
    env['NED_CAMERA']=args.camera
    env['NED_INSPECTION_IDS']='1'
    learned=args.stop_policy=='learned'
    if learned:
        prior=args.lessons or ROOT/'memory'/'inspection-training.txt'
        experiences=prior.read_text()
        if args.lessons is None:
            experiences+=''.join(path.read_text() for path in sorted((ROOT/'memory'/'inspection-grasps').glob('*.txt')))
        (out/'grasp-lessons.txt').write_text(experiences)
        env['NED_LEARNED_STOP']='1'
    save(out/'run-config.json',{**vars(args),'lessons':str(args.lessons) if args.lessons else None})
    if args.actuator_check:env['NED_CALIBRATION']='1'
    if args.test:env['NED_AUTOQUIT']='1'
    processes=[];device=None;peer=None;events=[];observations=[]
    if not args.test:
        viewer=subprocess.Popen([sys.executable,str(ROOT/'camera_viewer.py'),str(out)],cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW)
        processes.append(viewer)
    with (out/'webots.log').open('w') as wlog,(out/'controller.log').open('w') as clog,(out/'aera.log').open('w') as alog:
        try:
            cmd=[str(WEBOTS),'--stdout','--stderr',f'--port={simulator_port}','--mode='+('fast' if args.test else 'realtime')]
            if args.test:cmd+=['--batch','--minimize']
            cmd+=[str(world)]
            webots=subprocess.Popen(cmd,cwd=WEBOTS.parent,env=env,stdout=wlog,stderr=subprocess.STDOUT);processes.append(webots)
            controller=subprocess.Popen([sys.executable,str(ROOT/'controller.py')],cwd=ROOT,env=env,stdout=clog,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW);processes.append(controller)
            device=connect(8123,controller);wire=device.makefile('r');assert wire.readline().strip()=='READY NED'
            device.settimeout(300 if args.camera=='wrist' else 45)
            def request(text):
                device.sendall((text+'\n').encode());reply=wire.readline()
                if not reply:
                    failure=out/'perception-failure.json'
                    reason=json.loads(failure.read_text())['reason'] if failure.exists() else 'Ned controller stopped; see controller.log'
                    raise RuntimeError(reason)
                return json.loads(reply)
            if args.capture:
                request('CAPTURE');webots.wait(timeout=30);return
            if args.actuator_check:
                # Explicitly separate mechanical calibration from AERA results.
                for action,value in [('move',-20),('move',-5),('grab',0),('move',15),('release',0)]:
                    e=request(f'ACT {action} {value}');e['source']='mechanical calibration script';events.append(e);save(out/'events.json',events);print(f'CALIBRATION: {action} {value}',flush=True)
            else:
                initial=request('STATE');observations.append(initial)
                save(out/'initial-observation.json',initial)
                configure(out,release=not args.transport_only,goal=args.goal,individual_ids=True,learned_stop=learned)
                engine=subprocess.Popen(engine_command(out),cwd=out,env=env,stdout=alog,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW);processes.append(engine)
                peer=connect(8096,engine);stream=peer.makefile('r')
                peer.settimeout(300)
                protocol=(out/'aera-protocol.jsonl').open('w')
                pending_look=None
                bound_serial=None;feedback=None;experience=None
                bound=False
                tracking=False
                exhausted=False
                for line in stream:
                    parts=line.strip().split()
                    if not parts:continue
                    protocol.write(json.dumps(dict(direction='from AERA',line=line.strip()))+'\n');protocol.flush()
                    if parts[0]=='TICK':
                        obs=request('STATE');observations.append(obs);save(out/'observations.json',observations)
                        frame=obs['frame']
                        if pending_look:
                            from inspection_features import look_message
                            frame=pending_look
                            packet=json.loads((out/(frame+'-object-ids.json')).read_text())
                            message=look_message(packet['look'],obs['hand'],obs['held'],packet['objects'])
                            pending_look=None
                        elif tracking:
                            position=obs['object'] if obs['object'] is not None else -1
                            message=f"TRACK {obs['hand']} {obs['held']} {position}"
                        else:
                            message=f"SENSE {obs['hand']} {obs['held']}"
                        if feedback is not None:
                            message=f'FEEDBACK {bound_serial} {int(feedback)} '+message
                            feedback=None
                        peer.sendall((message+'\n').encode())
                        protocol.write(json.dumps(dict(direction='to AERA',line=message,frame=frame))+'\n');protocol.flush()
                    elif parts[0]=='BOUND':
                        bound=True
                        bound_serial=int(parts[1])
                        print(f"AERA accepted look {parts[1]}, region {parts[2]}, arc {parts[3]}",flush=True)
                    elif parts[0]=='SEARCH_END':
                        exhausted=True
                    elif parts[0]=='CMD':
                        if parts[1] in ('move','grab','release') and not bound:
                            raise RuntimeError('Engine issued manipulation before accepting a mask')
                        e=request(f'ACT {parts[1]} {parts[2]}');e['source']='original IIIM AERA';events.append(e);save(out/'events.json',events);print(f"AERA: {parts[1]} {parts[2]} | camera block={e['after']['object']} held={e['after']['held']==2}",flush=True)
                        if parts[1]=='inspect':pending_look=e['look_frame']
                        if parts[1]=='grab':
                            tracking=True
                            if learned and not args.frozen_stop and experience is None:
                                from stopping_evidence import lesson
                                feedback=e['grasp_receipt']['outcome']
                                frame=next(x['look_frame'] for x in events if x['command']=='inspect' and x['value']==bound_serial)
                                regions=json.loads((out/(frame+'-object-ids.json')).read_text())['objects']
                                experience=lesson(regions,feedback)
                                # Preserve the measured attempt even when later transport fails.
                                (out/'online-lesson.txt').write_text(experience)
                                if not args.test and args.lessons is None:
                                    memory=ROOT/'memory'/'inspection-grasps';memory.mkdir(exist_ok=True)
                                    temp=memory/(out.name+'.tmp');temp.write_text(experience);temp.replace(memory/(out.name+'.txt'))
                protocol.close();engine.wait(timeout=15)
                if engine.returncode or 'error:' in (out/'aera.log').read_text(errors='replace').lower():raise RuntimeError('AERA execution/compilation failed; see aera.log')
                if not events:raise RuntimeError('AERA issued no commands')
                from inspection_audit import audit
                decisions=audit(out)
                save(out/'inspection-decisions.json',decisions)
                if experience is not None:
                    choice=decisions[bound_serial-1]
                    label=experience.split(maxsplit=1)[0]
                    expected=f"learn {choice['training_attempts']+1} {choice['atlas']} {choice['atlas']-choice['competitor']} {label}"
                    if (out/'inspection-support.txt').read_text().splitlines().count(expected)!=1:
                        raise RuntimeError('Native learner did not acknowledge the grasp outcome')
                if exhausted and learned:
                    request('FINISH')
                    save(out/'summary.json',dict(status='abstained',stop_policy='learned',inspection_commands=len(decisions),
                         scenario=args.scenario,scene_seed=args.scene_seed,commands=len(events)))
                    (out/'report.html').write_text('<h1>Inspection ended without a grasp</h1><p>AERA exhausted the available wrist views.</p><a href="inspection-decisions.json">Decisions and camera frames</a>')
                    (ROOT/'latest-results.txt').write_text(str(out))
                    if args.test:webots.wait(timeout=30)
                    print('COMPLETE: AERA abstained after inspecting all five poses.',flush=True)
                    return
                if exhausted or not bound:raise RuntimeError('AERA ended inspection without accepting a target region')
            final=request('FINISH')
            target=final['target_xy'];distance=((final['xyz'][0]-target[0])**2+(final['xyz'][1]-target[1])**2)**.5
            truth=json.loads((out/'evaluation-truth.jsonl').read_text().strip().splitlines()[-1])
            truth_error=((truth['xyz'][0]-truth['target_xy'][0])**2+(truth['xyz'][1]-truth['target_xy'][1])**2)**.5
            # Any resting block orientation is allowed; lying flat is not failure.
            success=distance<.055 and (args.transport_only or (final['held']==0 and .74<=final['block_detection']['top_z']<=.80))
            result=dict(success=success,truth_success=truth_error<.055 and .744<=truth['xyz'][2]<=.77 and final['gripper']>.008,truth_target_error_m=truth_error,mode='AERA supplied-model sensing and manipulation',commands=len(events),final=final,target_error_m=distance,goal='block at target and empty hand',goal_arc=args.goal,initial_hand_arc=args.home,task_decomposition='supplied localization goal, then transport, then empty hand',state_source='RGB-D pixels + joint encoders; truth only in evaluation-truth.jsonl',camera_goal_arc=final['target_arc'],block_pose_assigned_during_execution=False,engine_sha256=json.loads((ROOT/'linux-build.json').read_text())['sha256'],initial_localized=initial['localized'],inspection_commands=sum(e['command']=='inspect' for e in events))
            audit_rows=[json.loads(line) for line in (out/'evaluation-truth.jsonl').read_text().splitlines()]
            identity_correct=all(r['nearest_object']=='requested' and r['reference_present'] for r in audit_rows)
            result.update(vision=args.vision,camera=args.camera,scenario=args.scenario,scene_seed=args.scene_seed,reference_object='atlas',identity_correct=identity_correct,
                          max_camera_xy_error_m=max(r['estimated_xy_error_m'] for r in audit_rows),target_perception='green goal marker; initial pixel measurement cached')
            result['inspection_input']='individual SIFT IDs per FastSAM mask'
            result['stop_policy']=args.stop_policy
            if learned:
                result['prior_training_attempts']=len((out/'grasp-lessons.txt').read_text().splitlines())
                result['frozen_stop']=args.frozen_stop
                result['grasp_outcomes']=[e['grasp_receipt']['outcome'] for e in events if e.get('grasp_receipt')]
                result['learner_library_sha256']=json.loads((ROOT/'linux-build.json').read_text()).get('learner_library_sha256')
            save(out/'summary.json',result);write_report(out,result,events)
            if args.test:webots.wait(timeout=30)
            print('COMPLETE',json.dumps({k:result[k] for k in ('success','truth_success','identity_correct','vision','scenario','commands','truth_target_error_m')}),flush=True)
            if not success or not identity_correct or (not args.transport_only and not result['truth_success']):raise RuntimeError('Run ended without achieving camera, identity and physical checks; results preserved')
            if not args.actuator_check:(ROOT/'latest-results.txt').write_text(str(out))
        except Exception as error:
            save(out/'error.json',dict(error=str(error),vision=args.vision,scenario=args.scenario,commands_completed=len(events),status='stopped; no fallback'))
            if not (out/'report.html').exists():
                (out/'report.html').write_text('<!doctype html><meta charset="utf-8"><h1>Run stopped</h1><p>'+html.escape(str(error))+'</p><p>Completed commands: '+str(len(events))+'. No hidden-state or color fallback was used.</p><p>Inspect the raw camera frame, recognition JSON, controller.log and error.json.</p>',encoding='utf-8')
            raise
        finally:
            if peer:peer.close()
            if device:device.close()
            if args.test or (out/'error.json').exists():
                for proc in reversed(processes):
                    if proc.poll() is None:proc.terminate()

from inspection_report import write_report
if __name__=='__main__':main()




