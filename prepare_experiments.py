"""Generate the experiment inputs from local Webots trials on first launch."""
import argparse
import json
from pathlib import Path

from compare_stopping import packet
from engine_process import ROOT
from native_grasp_study import separate
from native_grasp_trials import main as collect_alignment_trials
from stop_trials import TRAIN, trial
from stopping_evidence import lesson
from value_preserving_trials import main as collect_encoder_trials


def prepare_inspection():
    destination = ROOT / "memory" / "inspection-training.txt"
    if destination.exists():
        return
    print("Recording the wrist-camera training grasps in Webots...", flush=True)
    lessons = []
    for index, (scene, seed, pose) in enumerate(TRAIN):
        folder = ROOT / "stop-studies" / "initial-training" / f"train-{index:02}-{scene}-{seed}-{pose}"
        trial(folder, scene, seed, pose)
        outcome = json.loads((folder / "attempt.json").read_text())["outcome"]
        if outcome is not None:
            lessons.append(lesson(packet(folder), outcome))
    if not lessons:
        raise RuntimeError("The training trials produced no measurable grasp outcomes.")
    destination.parent.mkdir(exist_ok=True)
    temporary = destination.with_suffix(".tmp")
    temporary.write_text("".join(lessons))
    temporary.replace(destination)


def prepare_grasp_tests():
    study = ROOT / "native-studies"
    if (study / "encoder-values-01" / "held-out-scoring-key.json").exists():
        return
    print("Recording the grasp comparison layouts in Webots...", flush=True)
    original = study / "alignment-01"
    collect_alignment_trials(original)
    separate(original)
    collect_encoder_trials()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", choices=("inspection", "grasp"))
    args = parser.parse_args()
    if args.experiment == "inspection":
        prepare_inspection()
    else:
        prepare_grasp_tests()
