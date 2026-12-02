"""Desktop option 2: collect three Webots demonstrations and replay their outcomes in native AERA."""
from datetime import datetime
from html import escape
import os
from pathlib import Path
import subprocess
import sys

from engine_process import ROOT, linux_path
from native_grasp_study import load, save, separate
from value_preserving_study import STUDY, evaluate


def collect(study):
    from stop_trials import trial

    plan = load(STUDY / "plan.json")
    plan["training_source"] = "New Webots teaching attempts recorded in this run."
    plan["held_out_source"] = str(STUDY.relative_to(ROOT))
    save(study / "plan.json", plan)
    for i, (scene, seed, pose, offset) in enumerate(plan["training"]):
        caption = f"Teaching grasp {i + 1} of {len(plan['training'])} | approach offset {offset}"
        print(caption, flush=True)
        folder = study / f"train-{i}"
        trial(folder, scene, seed, pose, offset, teaching_caption=caption)
        receipt = load(folder / "attempt.json")
        heights = receipt.get("heights")
        if heights is None:
            raise RuntimeError(f"No pickup measurement in {folder}. See its controller.log.")
        lift_mm = 1000 * (min(heights[1:]) - heights[0])
        print(f"Measured lift: {lift_mm:.1f} mm", flush=True)

    separate(study, held_out_study=STUDY)
    feedback = load(study / "training-feedback.json")
    inputs = load(study / "pregrasp-inputs.json")
    measured = [(inputs[name][2], lifted) for name, lifted in feedback.items()]
    if measured != [(0, True), (0, True), (3, False)]:
        raise RuntimeError(f"Webots produced {measured}. This run did not reproduce the two aligned lifts and offset miss. Measurements: {study}")


def show_results(study, evaluation):
    scores = load(evaluation / "scores.json")
    decisions = load(evaluation / "frozen-decisions.json")
    teaching = []
    for i, (features, lifted) in enumerate(scores["training"]):
        receipt = load(study / f"train-{i}" / "attempt.json")
        heights = receipt["heights"]
        lift_mm = 1000 * (min(heights[1:]) - heights[0])
        result = "ATLAS lifted" if lifted else "ATLAS stayed down"
        teaching.append(f'<figure><img src="train-{i}/teaching-result.png" alt="End of teaching grasp {i + 1}">'
                        f'<figcaption>Grasp {i + 1} · Offset {features[2]}<br><strong>{result}</strong> · {lift_mm:.1f} mm lift</figcaption></figure>')

    def decide(yes):
        return "Grasp" if yes else "Withhold"

    rows = []
    matched = []
    for i, (scene, seed, _, _) in enumerate(load(study / "plan.json")["held_out"]):
        name = f"test-{i}"
        obs = decisions[name]
        native = obs["tokens"]["goal"]
        offset = obs["features"][2]
        for rule in native["learned_error_rules"]:
            if rule["fired_during_query"]:
                matched.append((rule["error_field"],f"{evaluation.name}/{name}-tokens-goal/decompiled_objects.txt"))
        outcome = "Lifted" if scores["physical_outcomes"][name] else "Missed"
        rows.append(f"<tr><td>{escape(scene)} {seed}</td><td>{offset}</td><td>{decide(native['decision'])}</td>"
                    f"<td>{decide(obs['stump'])}</td><td>{outcome}</td></tr>")
    rules = dict(matched)
    rule_links = ", ".join(f'<a href="{path}"><code>{escape(field)}</code></a>' for field,path in rules.items())
    rule_summary = (f"Alignment conditions that matched during testing include {rule_links}."
                    if rules else "The trace contains no matching learned alignment condition for these test queries.")
    n = scores["denominators"]["all"]
    counts = scores["counts"]
    score_text = f"AERA {counts['tokens']['all']}/{n} · Simple planner {counts['stump']['all']}/{n}"
    withheld = sum(not row["tokens"]["goal"]["decision"] for row in decisions.values())
    control_withheld = sum(not row["induction_off"]["goal"]["decision"] for row in decisions.values())
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Inspect then Manipulate · Failed grasp</title><style>
body{{max-width:1060px;margin:32px auto;padding:0 20px;font:19px/1.45 'Segoe UI',sans-serif;color:#18312e;background:#f8f7f2}}
h1,h2{{line-height:1.15}}.photos{{display:flex;flex-wrap:wrap;gap:14px}}figure{{flex:1 1 220px;margin:0}}
img{{width:100%;display:block}}figcaption{{padding:8px 0}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:7px;border-bottom:1px solid #bed0c7}}th{{background:#e0ede6}}a{{color:#185e4f}}
</style><h1>Grasp prediction after a failed pickup</h1>
<h2>Three teaching attempts in this run</h2><div class="photos">{''.join(teaching)}</div>
<p>The supplied model predicts that grasping the candidate will leave it in the hand. For each teaching attempt, AERA received the camera match count, the vote margin, the alignment reading and the measured lift outcome.</p>
<h2>Alignment conditions in the engine trace</h2><p>On the third teaching attempt, the measured alignment error was three arc units. AERA received this value as <code>reading_3</code>. ATLAS stayed on the table.</p>
<p>{rule_summary} With learning enabled, AERA emitted no grasp goal in {withheld} of {n} test queries. With prediction-failure learning disabled, the count was {control_withheld} of {n}.</p>
<h2>Two new layouts · {score_text}</h2><p>Each row compares a decision from AERA and a decision from the fitted planner with a separately measured Webots pickup. The scores count correct decisions across the {n} test queries.</p>
<table><thead><tr><th>Test layout</th><th>Offset</th><th>AERA</th><th>Simple planner</th><th>Webots pickup</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<p><a href="{evaluation.name}/report.md">Full comparison and controls</a> · <a href="{evaluation.name}/frozen-decisions.json">Engine decisions</a></p></html>"""
    (study / "report.html").write_text(page, encoding="utf-8")
    print(f"Learned alignment condition: {', '.join(rules) or 'none'}. {score_text}", flush=True)


def main():
    if os.name != "nt":
        study = Path(sys.argv[1])
        show_results(study, evaluate(study))
        return

    study = ROOT / "native-studies" / datetime.now().strftime("demo-%Y%m%d-%H%M%S-%f")
    study.mkdir()
    print(f"Option 2: Learn from a failed grasp\nThis run: {study}", flush=True)
    collect(study)
    print("Running native AERA and the simple planner on recorded observations from two other layouts...", flush=True)
    subprocess.run(["wsl.exe","-d","Ubuntu","--cd",linux_path(ROOT),"--","python3",Path(__file__).name,linux_path(study)], check=True)
    report = study / "report.html"
    print(f"Opening {report}", flush=True)
    os.startfile(report)


if __name__ == "__main__":
    main()
