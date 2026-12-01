"""Causal controls on the real AERA executable with a labelled synthetic device.

These test reasoning/transport only; they are not Webots or perception results.
"""
from pathlib import Path
import datetime,json,socket,subprocess,time
from seed import configure,ROOT
from engine_process import engine_command

def run_case(folder,known=False,model=True):
    folder.mkdir(parents=True)
    configure(folder,release=True,inspection_model=model)
    h,obj,held=25,0,0
    commands=[];states=[]
    with (folder/'aera.log').open('w') as log:
        proc=subprocess.Popen(engine_command(folder),cwd=folder,stdout=log,stderr=subprocess.STDOUT)
        try:
            end=time.monotonic()+20
            while True:
                try:peer=socket.create_connection(('127.0.0.1',8096),.2);break
                except OSError:
                    if proc.poll() is not None or time.monotonic()>end:raise RuntimeError((folder/'aera.log').read_text())
                    time.sleep(.1)
            with peer,peer.makefile('r') as stream:
                peer.settimeout(30)
                for line in stream:
                    with (folder/'protocol.txt').open('a') as p:p.write(line)
                    parts=line.split()
                    if not parts:continue
                    if parts[0]=='TICK':
                        state=f'STATE {h} 100 {obj} {held} {int(known)}'
                        states.append(state);peer.sendall((state+'\n').encode())
                    elif parts[0]=='CMD':
                        action,value=parts[1],float(parts[2]);commands.append([action,value])
                        if action=='inspect':known=True
                        elif not known:raise AssertionError('Manipulation before localization')
                        elif action=='move':
                            h+=value
                            if held:obj=h
                        elif action=='grab':
                            if h!=obj:raise AssertionError('Grab at wrong coordinate')
                            held=2
                        elif action=='release':held=0
            proc.wait(timeout=10)
            if proc.returncode:raise RuntimeError((folder/'aera.log').read_text())
        finally:
            if proc.poll() is None:proc.kill()
    result=dict(synthetic_device=True,model=model,initially_known=states[0].endswith('1'),commands=commands,states=states,final=dict(hand=h,object=obj,held=held))
    (folder/'control.json').write_text(json.dumps(result,indent=2))
    return result

if __name__=='__main__':
    root=ROOT/'engine-tests'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    results={}
    for name,known,model in [('unknown_with_model',False,True),('unknown_without_model',False,False),('already_known',True,True)]:
        result=run_case(root/name,known,model);results[name]=result
        print(name,json.dumps(result['commands']),flush=True)
    a,b,c=(results[k] for k in ('unknown_with_model','unknown_without_model','already_known'))
    assert a['commands'][0][0]=='inspect' and sum(x[0]=='inspect' for x in a['commands'])==1
    assert a['final']['object']==15 and a['final']['held']==0
    assert not b['commands'], 'The disabled-model control must not inspect or manipulate'
    assert all(x[0]!='inspect' for x in c['commands']) and c['final']['object']==15 and c['final']['held']==0
    (root/'passed.json').write_text(json.dumps(dict(passed=True,cases=list(results)),indent=2))
    print('PASS',root)
