"""Replay recorded pre-grasp signals and lift feedback through stock r_exec."""
import json
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from engine_process import LINUX_BUILD
from seed import SEEDS, ROOT

FEATURES=('sift_votes','sift_margin','arc_error')

def seed_for(training, query, goal_query=False, *, encoder_tokens=False, omit_query_error=False):
    # Use the normal grasp-effect model in the supplied IIIM planner. It has
    # no exception, alignment rule, SIFT cutoff or trained exemplars.
    original=(SEEDS/'webots-planning.replicode').read_text()
    effect=original[original.index('M2:(mdl'):original.index('; M2 will work')].replace('M2:', 'grasp_effect:')
    text='h:(ent 1) [[SYNC_ONCE now 1 forever root nil]]\ns:(ent 1) [[SYNC_ONCE now 1 forever root nil]]\n'
    text+=''.join(f'{name}:(ont 1) [[SYNC_ONCE now 1 forever root nil]]\n' for name in ('candidate',*FEATURES))
    if encoder_tokens:
        # The calibrated arc is [0,25]. Give every possible rounded absolute
        # difference the same representation, independently of grasp outcomes.
        text+=''.join(f'reading_{n}:(ont 1) [[SYNC_ONCE now 1 forever root nil]]\n' for n in range(26))
    text+=effect+"""
admit_candidate:(mdl [] []
   (fact (mk.val H: candidate [C:] :) T0: T1: ::)
   (fact (imdl grasp_effect [H: C: (ti T0: T1:)] [T1_RHS: T3:] : :) T0: T1: ::)
|[]
|[]
[stdin] 1 1 1 1 1) [[SYNC_ONCE now 0 forever primary nil 1]]

see_forecast:(pgm [] []
   (ptn (fact P:(pred (fact (mk.val h holding [s] :) A: B: ::) ::) ::) [])
[]
   (= (is_sim P) false)
[]
   (prb [1 "print" "GRASP_FORECAST" []])
1) |[]
(ipgm see_forecast [] RUN_ALWAYS MAX_TIME VOLATILE SILENT 1) [[SYNC_ONCE now 0 forever primary nil 1]]

see_grasp_goal:(pgm [] []
   (ptn (fact G:(goal (fact (cmd grab [h] :) ::) ::) ::) [])
[]
   (= (is_sim G) false)
[]
   (prb [1 "print" "GRASP_SELECTED" []])
1) |[]
(ipgm see_grasp_goal [] RUN_ALWAYS MAX_TIME VOLATILE SILENT 1) [[SYNC_ONCE now 0 forever primary nil 1]]
"""
    def at(t):return f'(+ (now) {t}ms)'
    def event(payload,start,end,delivery):
        tag='item_'+str(delivery)+'_'+payload.split()[2 if payload.startswith('(mk.val') else 1]
        return (f'   (inj [{tag}:{payload} []])\n   (inj []\n      (fact {tag} {at(start)} {at(end)} 1 1)\n'
                f'      [SYNC_ONCE {at(delivery)} 1 1 stdin nil]\n   )\n')
    for i,(features,label) in enumerate([*training,(query,None)]):
        t=200+500*i
        body=event('(mk.val h candidate [s] 1)',t,t+100,t)
        for name,value in zip(FEATURES,features):
            if name=='arc_error':
                if label is None and omit_query_error:continue
                if encoder_tokens:
                    if type(value) is not int or not 0<=value<=25:raise ValueError('Unrepresentable encoder reading')
                    value=f'reading_{value}'
            body+=event(f'(mk.val h {name} {value} 1)',t,t+100,t)
        if label is None and goal_query:
            body+=f"""   (inj [held:(mk.val h holding [s] 1) []])
   (inj [desired:(fact held {at(t+100)} {at(t+200)} 1 1) []])
   (inj [goal_hold:(goal desired self nil 1) []])
   (inj []
      (fact goal_hold {at(t+10)} {at(t+10)} 1 1)
      [SYNC_ONCE {at(t+10)} 1 1 primary nil]
   )
"""
        else:body+=event('(cmd grab [h] 1)',t+20,t+100,t+20)
        if label is not None:
            body+=event('(mk.val h holding '+('[s]' if label else '[]')+' 1)',t+100,t+200,t+100)
        text+=f'episode_{i}:(pgm [] [] [] []\n'+body+'1) |[]\n'
        text+=f'(ipgm episode_{i} [] RUN_ONCE 0us VOLATILE SILENT 1) [[SYNC_ONCE now 0 forever stdin nil 1]]\n'
    return text

def run_native(dest,training,query,induce=True,goal_query=False,**representation):
    dest=Path(dest)
    with tempfile.TemporaryDirectory(prefix='aera-grasp-') as temp:
        path=Path(temp)
        (path/'seed.replicode').write_text(seed_for(training,query,goal_query,**representation))
        # Both conditions use identical classes and seed. Only PTPX is switched.
        std=(SEEDS/'std.replicode').read_text()
        if not induce:
            old='"auto_focus" [true true true true true true'
            if old not in std:raise ValueError('Unrecognized autofocus settings')
            std=std.replace(old,'"auto_focus" [true true true false true true')
        (path/'std.replicode').write_text(std)
        shutil.copy2(SEEDS/'user.classes.replicode',path/'user.classes.replicode')
        cfg=ET.parse(ROOT/'config/settings-learning.xml')
        cfg.find('IODevice').set('io_device','test_mem')
        load=cfg.find('Load');load.set('usr_operator_path',LINUX_BUILD+'/libusr_operators.so')
        load.set('source_file_name','seed.replicode');load.set('usr_class_path','user.classes.replicode')
        # Stop just before the query prediction is due. A missing test label
        # must never be counted as a new teaching failure.
        cfg.find('Run').set('run_time',str(200+500*len(training)+95))
        cfg.write(path/'settings.xml')
        exe=[LINUX_BUILD+'/aera_inspection','settings.xml','models.replicode']
        with (path/'console.log').open('w') as log:
            proc=subprocess.run(['prlimit','--as=3221225472','--',*exe],cwd=path,stdout=log,stderr=subprocess.STDOUT,timeout=45)
        shutil.copytree(path,dest)
    if proc.returncode or not (dest/'decompiled_objects.txt').is_file() or 'shutting rMem down' not in (dest/'console.log').read_text():
        raise RuntimeError(f'Engine replay failed in {dest}')
    return (dest/'console.log').read_text()
