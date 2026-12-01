"""Adapt supplied IIIM action models to the Ned's one-dimensional arc workspace.

This is supplied-model planning, not learning or causal adaptation. The bridge
uses abstract arc coordinates: pickup=0, target=15, home=25, 10 units/radian.
"""
from pathlib import Path
import xml.etree.ElementTree as ET
from engine_process import linux_path,LINUX_BUILD
ROOT=Path(__file__).resolve().parent
SEEDS = ROOT / '.aera-seeds'
def configure(out,release=False,goal=15,inspection_model=True,individual_ids=False,learned_stop=False):
    text=(SEEDS/'webots-planning.replicode').read_text()
    # The legacy adapter requires a c entity. Keep it as an unused channel,
    # without essence facts or a physical cube in this new one-object world.
    start=text.index('c_is_a_cube:');end=text.index('s:(ent',start)
    text=text[:start]+text[end:]
    text=text.replace('(mk.val s essence sphere 1)','(mk.val s essence cube 1)')
    # Supplied task decomposition: once the object is at the target, request an
    # empty hand. This supplies a second goal, NOT a release command. The engine
    # must choose release through M4/M5; Python has no goal-solving fallback.
    finish='''
placement_done:(ent 1) [[SYNC_ONCE now 1 forever root nil]]
m_place:(mdl [] []
   (fact (mk.val h holding [] 1) T0: T1: 1 1)
   (fact placement_done T0: T1: ::)
|[]
|[]
[stdin drives] 1 1 1 0 1) [[SYNC_ONCE now 0 forever primary nil 1]]

pgm_place_goal:(pgm [] []
   (ptn (fact (mk.val s position 15 :) After: Before: ::) [])
[]
   (>= After this.vw.ijt)
[]
   (inj [f_done:(fact placement_done After (+ Before 500ms) 1 1) []])
   (inj [G:(goal f_done self nil 1) []])
   (inj []
      (fact G T0:(+ After 10ms) T0 1 1)
      [SYNC_ONCE T0 1 forever primary nil]
   )
   (prb [1 "print" "Target observed: requesting empty hand" []])
1) |[]
(ipgm pgm_place_goal [] RUN_ALWAYS MAX_TIME VOLATILE NOTIFY 1) []
   [SYNC_ONCE now 0 forever primary nil 1]

'''
    if release:
        text+=finish
    text=text.replace('!def pS1 15',f'!def pS1 {goal}')
    text=text.replace('(mk.val s position 15 :)',f'(mk.val s position {goal} :)')
    # Supplied task ordering: transport begins only after actual localization.
    text=text.replace('(ptn (fact (mk.val h position : :) After: Before: ::) [])',
                      '(ptn (fact (mk.val s localized 1 :) After: Before: ::) [])')
    inspection=(ROOT/'inspection.replicode').read_text()
    if not inspection_model:
        start=inspection.index('M_inspect:(mdl')
        end=inspection.index('; A supplied epistemic goal:',start)
        inspection=inspection[:start]+inspection[end:]
    declaration='localized:(ont 1) [[SYNC_ONCE now 1 forever root nil]]'
    inspection=inspection.replace(declaration,'')
    text=declaration+'\n'+text+'\n'+inspection
    if individual_ids:
        from inspection_policy import seed
        text+='\n'+seed(learned_stop)
    (out/'seed.replicode').write_text(text)
    tree=ET.parse(ROOT/'config/settings.xml');cfg=tree.getroot()
    load=cfg.find('Load');load.set('usr_operator_path',LINUX_BUILD+'/libusr_operators.so')
    load.set('usr_class_path',linux_path(SEEDS/'user.classes.replicode'));load.set('source_file_name',linux_path(out/'seed.replicode'))
    cfg.find('Run').set('run_time','3000');cfg.find('Debug').set('trace_levels','FFFF')
    tree.write(out/'settings.xml')

