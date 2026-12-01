"""Replicode evidence-to-action rules for a bounded five-view wrist search."""
VIEW_ARCS = (20, 15, 10, 5, 0)

def program(name, guards, command):
    return (f"{name}:(pgm [] []\n"
            "   (ptn (fact (mk.val s sight_support [I: B: A: D:] :) ::) [])\n[]\n   "
            +"\n   ".join(guards)+"\n[]\n   "+command+"\n1) |[]\n"
            +f"(ipgm {name} [] RUN_ALWAYS MAX_TIME VOLATILE SILENT 1) [[SYNC_ONCE now 0 forever wrist_evidence nil 1]]\n")

def seed(learned=False):
    code = "".join(f"{name}:(ont 1) [[SYNC_ONCE now 1 forever root nil]]\n"
                   for name in (("sift_members","look_end","sight_support","stop_forecast","grasp_outcome") if learned else ("sift_members","look_end","sight_support")))
    code += 'wrist_evidence:(std_grp 2 0 0 0 []) [[SYNC_ONCE now 0 forever root nil COV_OFF 0]]\n'
    extra=' stop_forecast grasp_outcome' if learned else ''
    code += (f'sift_support:(icpp_pgm "inspection_support" [s sift_members look_end sight_support wrist_evidence{extra}] '
             'RUN_ALWAYS 0us VOLATILE SILENT 1) [[SYNC_ONCE now 0 forever wrist_evidence nil 1]]\n')
    if learned:
        rules=(("use_grasp_forecast",["(>= A 1)"],"(cmd measure [s I B] 1)"),
               ("inspect_after_forecast",["(< A 1)",f"(< I {len(VIEW_ARCS)})"],"(cmd measure [h I] 1)"),
               ("end_after_forecast",["(< A 1)",f"(>= I {len(VIEW_ARCS)})"],"(cmd measure [s I -1] 1)"))
        return code+''.join(program(n,g,c).replace('mk.val s sight_support','mk.val s stop_forecast') for n,g,c in rules)
    code += program("bind_supported_region", ["(>= A 8)", "(>= A (+ D 3))"], "(cmd measure [s I B] 1)")
    for name, insufficient in (("few_ids", ["(< A 8)"]), ("ambiguous_ids", ["(>= A 8)", "(< A (+ D 3))"])):
        code += program("look_again_"+name, insufficient+[f"(< I {len(VIEW_ARCS)})"], "(cmd measure [h I] 1)")
        code += program("end_search_"+name, insufficient+[f"(>= I {len(VIEW_ARCS)})"], "(cmd measure [s I -1] 1)")
    return code

