# AERA selects an inspection action

Launch **AERA - Inspect then Manipulate** or `Run-AERA-Inspection.cmd`. Select **1** for the live inspect-and-place demo. Select **2** for the separate failed-grasp experiment. Option 2 opens Webots for three teaching attempts, runs native AERA on their measured outcomes, and opens a local results page with the learned rule and the simple planner comparison. The eight test pickups in the two comparison layouts were recorded previously. Each launch saves its measurements and report under `native-studies/demo-*/`.
The engine and device bridge use ports 8096 and 8123. Each run starts its own Webots IPC endpoint.
The desktop demo now uses one AERA command per look. See `inspection_policy.py` for the Replicode acceptance and retry rules and `inspection-decisions.json` in each new run for verified feature counts and commands.

## Learning when to stop

The desktop shortcut starts with the measured Webots grasps in `memory/inspection-training.txt`. A native AERA user program ranks anonymous masks from their registered SIFT IDs, then compares target votes and their lead over competing votes to recorded attempts. A majority of successes among equally near examples predicts a successful grasp. Replicode issues the next inspection, accepts a mask, or exhausts five preset wrist poses. The registration, ranking, learning algorithm, scan order and motor skills are supplied.

After a live grasp, Webots measures whether the requested target stayed at least 12 mm above its pre-grasp height at two successive readings. AERA receives that outcome after acting. Interactive runs save the measured lesson for later launches even if transport subsequently fails. Use `--frozen-stop --lessons memory/inspection-training.txt` for a fixed evaluation policy, or `--stop-policy fixed` to replay the earlier eight-ID/three-vote rule.

For the paired comparison, `stop_trials.py` writes the training schedule, held-out layouts, view orders and scoring criterion before collecting frames and physics outcomes. Pass its study directory to `compare_stopping.py` to test every training prefix against the fitted threshold planner. The report in each evaluation directory gives decisions, incorrect grasps and looks by training budget. Both policies use the same recorded wrist views. Inspect `attempt.json` in a trial directory for the selected mask, measured heights and outcome.

## AERA's native grasp-exception experiment

Run `Replay-Native-Grasp-Exception.cmd` in this folder for the revised exact-reading comparison. Use `Replay-Native-Grasp-Exception.cmd numeric` for the original numeric representation and its report in `native-studies/alignment-01/evaluation-*`. Both exception experiments use the stock AERA prediction-failure extractor and a supplied general grasp-effect model. The ordinary desktop demonstration uses the added exemplar learner.

To collect an independent copy of the physical trials, run `python native_grasp_trials.py <new-study-folder>` in the demo’s Webots-capable Python environment, followed by `python native_grasp_study.py <new-study-folder> --prepare` and `python native_grasp_study.py <new-study-folder>`. Each held-out goal replay gets pre-grasp camera evidence and encoder error. Physical outcomes are opened for scoring after decisions have been saved.

## Testing whether the encoder reading survives abstraction

The revised encoder-representation test uses the same three teaching grasps as the original alignment study. From this folder, run `python value_preserving_trials.py` with the demo's Webots Python installation to collect the two fresh layouts. Then run `python value_preserving_study.py` to replay the frozen queries through the Ubuntu engine. Each possible rounded encoder reading gets a distinct neutral symbol. Training supplies the association between a reading and a failed grasp. The report in `native-studies/encoder-values-01/evaluation-*` separates seen and unseen offsets and links the actual learned Replicode. The same measurement is available as an integer to the threshold planner.

## Archived single-sweep experiment

The wrist starts at its normal home posture. The requested ATLAS object is
outside that camera view. Python reports `localized=0` and withholds object
position. A supplied Replicode drive asks for localization. The authored
`M_inspect` model predicts that `measure [h]` can obtain it. AERA uses backward
chaining to select that command; the C++ adapter sends `CMD inspect 0`.

Python executes a supplied camera search at arcs 20, 15, 10, 5, 0, stopping once
the object and destination have both been observed. It returns to the home
posture. FastSAM segments regions, SIFT matches the supplied reference, and
depth plus calibrated encoder kinematics produce world coordinates. AERA
then receives `localized=1` and the measured object arc, and selects the
existing movement/grab/release skills to satisfy the manipulation goals.

The initial scan is **not called by startup or a Python uncertainty rule**.
Only receipt of an AERA inspection command dispatches the search skill.

## Files to show your supervisor

1. `inspection.replicode`: `M_inspect`, its context model, the localization
   goal, and the program that forwards only non-simulated command goals.
2. `seed.py`: combines the supplied sensing and manipulation models;
   transport is gated on actual localization. The ontology is declared first.
3. `adapter/webots_io.h`: injects timestamped `localized` facts,
   withholds unknown positions, and translates `measure` to `CMD inspect`.
4. `run.py`: forwards observations and executes commands received from AERA.
5. `controller.py`, `inspect_workspace`: supplies the bounded camera trajectory.
6. `wrist_vision.py`: obtains identity/position from pixels and encoders.

Protocol: `STATE hand unused object held localized`. The unused field remains
100 for compatibility. When localized=0 the object field is a wire placeholder
and is NOT injected as an AERA position fact. The engine receives one requested
object, not every detected region or the 128 SIFT descriptor numbers.

## Evidence

Each launch saves a dated `results` folder, linked by `latest-results.txt`.
Read `report.html`, `summary.json`, `aera-protocol.jsonl`, `events.json`,
`inspection-observations.json`, `runtime_out.txt`, and `decompiled_objects.txt`.
RGB/depth files and independent simulator scoring are saved separately.

`test_engine_inspection.py` tests the real engine against a **synthetic device**:
unknown position with the sensing model, unknown position with the model removed,
and position already known. It expects inspection only in the first case,
no manipulation in the disabled-model case, and successful placement in the
other two. These controls are evidence about reasoning/dispatch, not vision.

## What is supplied and what remains future work

We supply the sensing model, references, target goal, task ordering, calibrated
coordinate system, scan trajectory and motor skills. AERA selects commands using
those models. It does not learn the sensing model or individual viewpoints here.
`localized` is binary acquisition state, not calibrated probabilistic confidence.
Cached positions remain known when out of view; no stale-position expiry or
hidden-displacement recovery is claimed. Contact skills still require visibility.
The target marker must agree with the supplied goal arc; arbitrary 3D planning,
obstacle avoidance and general object discovery remain outside this experiment.

## Runtime and build provenance

Webots and the Python vision pipeline run on Windows. The native AERA engine runs in Ubuntu. The build script writes the executable path and SHA-256 digest to `linux-build.json`.

Besides the new adapter, the Linux build applies GCC compatibility fixes from the
existing visualiser port and two CoreLibrary fixes: recursive critical sections
to match Windows semantics, and true-on-timeout semaphore return semantics for
the existing job queue. These changes are explicit in `build_linux.py`; this is
the IIIM codebase with documented portability patches, not a byte-identical build.
The source retains its original license notices. Rebuild with
`Build-Linux-Adapter.cmd` using the existing Ubuntu compiler/CMake installation.


## Verified first run (18 October 2026)

All three synthetic-device engine controls passed. The Webots run
`results/20261018-174817` began with localized=0. AERA issued one inspection,
which found ATLAS on the third camera viewpoint (arc 10), followed by five
manipulation commands. Camera, identity and independent physical checks passed.
Final physical target error was 20.6 mm against a 55 mm tolerance.
This is one demonstrated scene, not a statistical robustness result.
The separate camera viewer displays perception; duplicate Webots camera overlays
are hidden in the saved layout for the next launch.

## Readable object identities (18 October 2026)
ATLAS is yellow with a large A, BIRCH red with B, and CEDAR blue with C. Distinct irregular landmarks remain on each face for SIFT matching. The generated texture PNGs are also the registered reference images. Color is a human aid, not the identity classifier. New landmarks use wrist_features_abc_v1.sqlite; the old feature database is preserved. Geometry and AERA models are unchanged.

