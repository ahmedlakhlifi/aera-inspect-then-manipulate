# Inspect then Manipulate experiment guide

The two options in `Run-AERA-Inspection.cmd` address different questions. Option 1 asks when the robot has enough visual evidence to approach ATLAS. Option 2 asks whether AERA can learn an exception to a grasp prediction and apply it in another layout. The [README](README.md) lists the dependencies and build commands.

## Option 1 — Wrist-camera inspection

The goal is to place ATLAS on the green marker. The experiment supplies the target identity, destination arc, five possible wrist poses and their order, and the movement, grasp and release skills. AERA can request the next view, accept a region for approach or end the search.

1. **Observe.** Each `CMD inspect` moves the wrist to one preset pose. Python uses FastSAM to segment the image and SIFT to match features against registered textures for ATLAS, BIRCH and CEDAR. Depth and joint encoders provide the position estimate. The textures are also available as [reference images](assets).
2. **Send the evidence.** The `LOOK` message carries the look number, hand position, holding state and a list of anonymous regions. For each region it contains the image center, the estimated position on the arm’s arc (or `-1` if unavailable), and the individual SIFT IDs. The C++ adapter delivers those IDs to AERA in `sift_members` facts. The images and 128-value descriptors stay in Python.
3. **Choose an action.** A custom C++ program inside AERA counts the registered IDs in each region. It uses the number of ATLAS matches and their lead over competing evidence to compare the candidate with previous grasp attempts. A majority of successful grasps among the closest examples gives a positive forecast. The supplied Replicode policy accepts the candidate on a positive forecast. Otherwise it requests the next pose or ends the search after the fifth look.
4. **Act and measure.** When AERA accepts a region, the adapter returns `BOUND <look> <region> <arc>`. The supplied manipulation models can then use that arc to select commands. Python executes the motor skills in Webots. A grasp counts as successful training feedback when ATLAS remains at least 12 mm above its initial height at both measurement times. Final placement is scored separately.

### Stopping policies

The default policy reads teaching examples generated locally in `memory/inspection-training.txt`. Interactive runs can add a measured grasp outcome for future runs. To evaluate the same examples across runs, use `--frozen-stop --lessons memory/inspection-training.txt`. The alternative `--stop-policy fixed` accepts a reachable region with at least eight ATLAS matches and a lead of at least three. In both policies the reference identities and the rule for issuing each command are supplied.

For a paired comparison, [stop_trials.py](stop_trials.py) records the schedule and scoring criterion before collecting the trials. [compare_stopping.py](compare_stopping.py) evaluates each training prefix against a threshold planner on the same recorded wrist views.

## Option 2 — Grasp prediction after a failure

The teaching sequence calls for two aligned grasps and one grasp offset by three arc units. The program checks that the first two lifted ATLAS and the third missed before continuing. For each attempt, AERA receives the number of target matches, the vote margin, the measured alignment error and the grasp outcome. It starts with a supplied model that predicts a successful grasp. AERA’s native prediction-failure mechanism can learn a condition that blocks this prediction.

The test uses eight separately recorded pickups in two other layouts. AERA and a decision tree with one split receive the same pre-grasp measurements. One AERA condition represents each possible rounded alignment error with its own symbol, such as `reading_3`. The planner receives the same reading as an integer. The code saves the decisions before scoring them against the recorded lifts. In the report, *withhold* means that AERA emitted no grasp goal during the test interval. The results distinguish offsets seen in teaching from new offsets.

Run `Replay-Native-Grasp-Exception.cmd` to repeat the comparison on local observations. Its `numeric` argument selects the original numeric alignment study. For a separate trial collection, run `python native_grasp_trials.py <study-folder>`, then `python native_grasp_study.py <study-folder> --prepare` and `python native_grasp_study.py <study-folder>`. The scripts [value_preserving_trials.py](value_preserving_trials.py) and [value_preserving_study.py](value_preserving_study.py) implement the comparison using distinct symbols for the encoder readings.

## Inspection source files

| Question | Source |
| --- | --- |
| What does Python send after a look? | [inspection_features.py](inspection_features.py) builds the message. [run.py](run.py) sends it and records the reply. |
| Where do SIFT IDs enter AERA? | [inspection_io.inc](adapter/inspection_io.inc) creates the input facts. [inspection_support.cpp](adapter/inspection_support.cpp) counts matches and computes the example-based forecast. |
| Where are inspection and retry defined? | [inspection.replicode](inspection.replicode) defines the sensing model and localization goal. [inspection_policy.py](inspection_policy.py) generates the Replicode for accepting a region, requesting another look or ending the search. |
| How does the robot carry out a command? | [seed.py](seed.py) assembles the supplied models. [controller.py](controller.py) executes the corresponding skills in Webots. |
| Where can I inspect a learned grasp exception? | [native_grasp_engine.py](native_grasp_engine.py) builds the teaching and test queries. [value_preserving_study.py](value_preserving_study.py) identifies learned conditions in the engine trace. |

## Reading a run

Option 1 writes a timestamped directory under `results/`. Its `report.html` summarizes the run. For each inspected view, `inspection-decisions.json` records the feature counts and engine reply. Use `aera-protocol.jsonl` for the messages exchanged with AERA, `events.json` for the executed commands, and `summary.json` for the placement score or search outcome. The camera images, engine trace (`runtime_out.txt`) and decompiled models (`decompiled_objects.txt`) support inspection of individual decisions.

Option 2 writes `native-studies/demo-*/report.html`. The comparison links each test decision to the Webots pickup outcome and any matching learned alignment condition. A control repeats the query with prediction-failure learning disabled.

## Earlier single-sweep experiment

An earlier version issued one inspection command for an entire camera sweep. Python returned a `STATE` message containing the recognized object position once localization succeeded. In the archived run of 18 October 2026, the camera found ATLAS at the third pose (arc 10). Five manipulation commands followed, and the final placement error was 20.6 mm against a 55 mm tolerance. The current Option 1 issues a separate command for each look and receives feature IDs for each region.

[test_engine_inspection.py](test_engine_inspection.py) uses a synthetic device to check the original sensing model with an unknown position, with the sensing model removed, and with an already known position. [test_inspection_ids.py](test_inspection_ids.py) checks the per-view policy with controlled SIFT inputs.

## Runtime

Webots and the vision pipeline run on Windows. The native AERA engine runs in Ubuntu and exchanges messages with the Python bridge over local ports 8096 and 8123. [build_linux.py](build_linux.py) applies the adapter and Linux compatibility changes, including recursive critical sections and semaphore timeout handling. It records the executable path and SHA-256 digests in `linux-build.json`.
