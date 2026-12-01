"""Exercise the production engine with a synthetic wrist, varying only the IDs."""
from datetime import datetime
from pathlib import Path
import json
import subprocess
import shutil
import sys
from engine_process import engine_command
from seed import configure
import socket
import time
import xml.etree.ElementTree as ET

def connect_engine(process):
    deadline=time.monotonic()+25
    while time.monotonic()<deadline and process.poll() is None:
        try:return socket.create_connection(('127.0.0.1',8096),.2)
        except OSError:time.sleep(.1)
    raise RuntimeError(f'Could not connect to the inspection test engine (exit={process.poll()})')

ROOT=Path(__file__).resolve().parent

def case(root, name, frames, expected, initial_arc=0, registration=None, lessons=None, observed_outcome=None):
    folder=root/name
    folder.mkdir(parents=True)
    if registration:
        shutil.copyfile(registration,folder/'registered-sift-ids.txt')
    else:
        (folder/'registered-sift-ids.txt').write_text(''.join(f'{i} {1 if i<=10 else 2}\n' for i in range(1,21)))
    if lessons is not None:(folder/'grasp-lessons.txt').write_text(lessons)
    configure(folder,release=True,individual_ids=True,learned_stop=lessons is not None)
    if lessons is not None and observed_outcome is None:
        # Five inspection decisions fit inside the first diagnostic second.
        # Downstream transport is outside the replay endpoint.
        settings=folder/'settings.xml';tree=ET.parse(settings)
        tree.find('Load').set('source_file_name','seed.replicode')
        tree.find('Run').set('run_time','1200');tree.write(settings)
    hand=25;held=0;position=initial_arc;pending=0;bound=False;events=[]
    terminal=[]
    feedback=None;fed=False
    with (folder/'aera.log').open('w') as log:
        command=engine_command(folder)
        start=command.index('--')+1 if command[0]=='wsl.exe' else 0
        command[start:start]=['prlimit','--as=3221225472','--']
        proc=subprocess.Popen(command,cwd=folder,stdout=log,stderr=subprocess.STDOUT)
        try:
            with connect_engine(proc) as peer,peer.makefile('r') as reader:
                peer.settimeout(20)
                for line in reader:
                    parts=line.split()
                    if not parts: continue
                    if parts[0]=='TICK':
                        if pending:
                            regions=frames[min(pending,len(frames))-1]
                            fields=['LOOK',pending,hand,held,len(regions)]
                            for n,region in enumerate(regions):
                                if isinstance(region,dict):
                                    ids=region['ids'];arc=region['arc'];x,y=region['center']
                                else:
                                    ids=region;arc=position;x,y=10+n,20
                                fields.extend([x,y,arc if arc is not None else -1,len(ids),*ids])
                            msg=' '.join(map(str,fields));pending=0
                        else:
                            msg=f'TRACK {hand} {held} {position}' if 'grab' in events else f'SENSE {hand} {held}'
                        if feedback is not None:
                            msg=f'FEEDBACK {terminal[0].split()[1]} {int(feedback)} '+msg
                            feedback=None;fed=True
                        peer.sendall((msg+'\n').encode())
                    elif parts[0]=='BOUND':
                        terminal.append(line.strip())
                        events.append('bind');bound=True
                    elif parts[0]=='SEARCH_END':
                        terminal.append(line.strip());events.append('end')
                    elif parts[0]=='CMD':
                        cmd=parts[1];events.append(cmd)
                        if cmd=='inspect':pending=int(parts[2])
                        elif not bound:raise AssertionError('Unexpected movement before accepting a mask')
                        elif cmd=='move':
                            hand+=int(parts[2])
                            if held:position=hand
                        elif cmd=='grab':
                            held=0 if observed_outcome is False else 2
                            if observed_outcome is not None and not fed:feedback=observed_outcome
                        elif cmd=='release':held=0
            proc.wait(timeout=15)
            if proc.returncode:raise RuntimeError((folder/'aera.log').read_text()[-1000:])
        finally:
            if proc.poll() is None:proc.terminate()
    (folder/'actions.json').write_text(json.dumps(events))
    (folder/'stopping-command.json').write_text(json.dumps(terminal))
    if expected is not None and events!=expected:raise AssertionError(f'{name}: {events} != {expected}')
    print(name,events,flush=True)
    return events

if __name__=='__main__':
    root=ROOT/'engine-tests'/datetime.now().strftime('sift-%Y%m%d-%H%M%S')
    good=list(range(1,11));bad=list(range(11,21))
    transport=['bind','move','move','grab','move','release']
    if len(sys.argv)>1:
        run=Path(sys.argv[1])
        camera=[json.loads(f.read_text()) for f in sorted(run.glob('frame-*-object-ids.json'))]
        case(root,'recorded_masks',[v['objects'] for v in camera],['inspect']*len(camera)+transport,
             registration=run/'registered-sift-ids.txt')
    case(root,'target_on_first',[[good]],['inspect']+transport)
    case(root,'target_on_third',[[bad],[good[:5],good[5:]],[good]],['inspect']*3+transport)
    case(root,'ambiguous_or_absent',[[good+bad],[bad],[],[bad],[bad]],['inspect']*5+['end'])
    print(root)

