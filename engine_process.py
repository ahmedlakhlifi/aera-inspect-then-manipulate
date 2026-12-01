"""Launch the isolated Linux engine; the camera and Webots stay on Windows."""
from pathlib import Path
import json
import os
ROOT=Path(__file__).resolve().parent
build_record = ROOT / 'linux-build.json'
LINUX_BUILD = (str(Path(json.loads(build_record.read_text())['executable']).parent).replace(chr(92), '/')
               if build_record.is_file() else '')
def linux_path(path):
    text=str(Path(path).resolve()).replace('\\','/')
    return '/mnt/'+text[0].lower()+text[2:] if len(text)>1 and text[1]==':' else text
def engine_command(out):
    if os.name!='nt':return [LINUX_BUILD+'/aera_inspection',str(out/'settings.xml'),str(out/'models.replicode')]
    return ['wsl.exe','-d','Ubuntu','--cd',linux_path(out),'--',LINUX_BUILD+'/aera_inspection',
            linux_path(out/'settings.xml'),linux_path(out/'models.replicode')]
