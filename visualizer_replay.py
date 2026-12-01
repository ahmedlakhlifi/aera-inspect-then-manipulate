"""Prepare a self-contained replay of one completed inspection run.

Original trace/settings are preserved. This is recorded reasoning, not a live
Webots connection. The installed official Visualizer runs under WSL/Qt.
"""
from pathlib import Path
import argparse,hashlib,json,os,shutil,subprocess,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent

def windows_path(value,base):
    if value.startswith('/mnt/') and len(value)>7 and value[6]=='/':
        return Path(value[5].upper()+':/'+value[7:])
    p=Path(value)
    return p if p.is_absolute() else base/p

def prepare(run):
    run=Path(run).resolve()
    if (run/'error.json').exists() or not (run/'summary.json').exists():
        raise RuntimeError('Choose a completed run; this run failed or is still running.')
    tree=ET.parse(run/'settings.xml');cfg=tree.getroot()
    folder=run/('replay-inspection-'+run.name);folder.mkdir(exist_ok=True)
    sources={}
    for element,attribute in [('Load','usr_class_path'),('Load','source_file_name'),
                              ('Debug','runtime_output_file_path'),('Debug/Objects','decompilation_file_path')]:
        node=cfg.find(element);source=windows_path(node.attrib[attribute],run)
        if not source.is_file() or source.stat().st_size==0:raise RuntimeError('Missing replay input: '+str(source))
        dest=folder/source.name;shutil.copy2(source,dest);node.set(attribute,source.name)
        sources[source.name]=dict(source=str(source),sha256=hashlib.sha256(source.read_bytes()).hexdigest())
        if attribute=='usr_class_path':
            standard=source.with_name('std.replicode')
            if not standard.exists():raise RuntimeError('Missing std.replicode ontology')
            shutil.copy2(standard,folder/standard.name)
            sources[standard.name]=dict(source=str(standard),sha256=hashlib.sha256(standard.read_bytes()).hexdigest())
    from vision_evidence import build
    evidence=build(run,folder)
    print(f"Validated camera evidence: {len(evidence['records'])} observations",flush=True)
    tree.write(folder/'settings.xml',encoding='utf-8',xml_declaration=True)
    (folder/'manifest.json').write_text(json.dumps(dict(original_run=str(run),mode='recorded reasoning replay',inputs=sources),indent=2))
    return folder

def replay(run=None,check=False):
    run=Path(run) if run else Path((ROOT/'latest-results.txt').read_text().strip())
    folder=prepare(run)
    print('Recorded inspection run:',run,flush=True)
    print('Visualizer settings:',folder/'settings.xml',flush=True)
    if check:return
    with (run/'visualizer-linux.log').open('w') as log:
        command=['wsl.exe','-d','Ubuntu','--','python3',os.environ['AERA_VISUALIZER_REPLAY'],folder.as_posix()]
        proc=subprocess.Popen(command,cwd=run,stdout=log,stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        (run/'visualizer-launch.json').write_text(json.dumps(dict(pid=proc.pid,process_started=True,
             replay_folder=str(folder),mode='recorded replay; launch is not proof of successful loading'),indent=2))
        code=proc.wait()
        if code:raise RuntimeError(f'Visualizer exited with {code}; see {run / "visualizer-linux.log"}')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run',nargs='?');parser.add_argument('--check',action='store_true')
    args=parser.parse_args();replay(args.run,args.check)
