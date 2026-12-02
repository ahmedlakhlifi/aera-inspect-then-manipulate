# AERA Inspect then Manipulate

This Webots project uses a wrist-mounted RGB-D camera on a simulated Niryo Ned arm. It tests when to stop looking for the textured block ATLAS and when to attempt a grasp after an earlier grasp failed.

## Code map

| What to find | Start here | Follow the code |
| --- | --- | --- |
| **Replicode for inspection** | [Inspection model and localization goal](inspection.replicode#L9-L52) | Python generates the [Replicode stopping rules](inspection_policy.py#L17-L25) for accepting a region, requesting another look, or ending the search. [Seed assembly](seed.py#L54-L68) writes the `seed.replicode` file AERA executes. |
| **SIFT IDs sent to AERA** | [Python sender in run.py](run.py#L102-L117) | [Message format](inspection_features.py#L62-L67) shows the IDs sent for each FastSAM region. The [C++ receiver](adapter/inspection_io.inc#L44-L60) inserts them into AERA’s memory. The [trace check](inspection_audit.py#L46-L62) verifies that the recorded IDs agree. |
| **AERA Visualizer** | [Replay launcher](Open-Latest-Reasoning.cmd) | [Replay code](visualizer_replay.py#L41-L54) opens a completed Option 1 run in the separately installed Visualizer. [Camera evidence](vision_evidence.py#L12-L30) connects each wrist image, its SIFT counts and the recorded decision to the timeline. |

## The two experiments

1. **Inspect then manipulate.** At each preset wrist pose, Python segments the camera image with FastSAM, matches SIFT descriptors to supplied references, and sends AERA the individual feature IDs and estimated arc position for each region. A custom C++ program inside AERA counts matches to each reference object. Supplied Replicode rules use its result to request another look, accept a region, or end the search. Webots executes the selected motor skills. The default policy uses a supplied nearest-example algorithm to compare the current counts with past Webots grasp outcomes. The fixed policy requires at least eight ATLAS matches and a lead of at least three.
2. **Learn from a failed grasp.** Webots runs three teaching attempts. AERA receives pre-grasp visual evidence, measured alignment, and the lift outcome. The test examines whether AERA’s native learning mechanism can use a failed prediction to form an exception to the supplied grasp model. It compares AERA’s decisions with those of a decision tree with one split, fitted to the same three attempts. Both systems receive the same pre-grasp measurements for each of the eight test pickups in two other layouts. The SIFT reference identities are supplied in both experiments.

## Running on Windows

1. Install Webots R2025a at `C:\Program Files\Webots`, Windows Python with Tk, and WSL 2 with a distribution named `Ubuntu`. Install Git, Python 3, CMake and a C++17 compiler in Ubuntu.
2. In your Windows Python environment, run `python -m pip install -r requirements.txt`. Place the FastSAM-x ONNX model at `models/FastSAM-x.onnx`, or set `FASTSAM_MODEL` to its full Windows path. The model weights are a separate download.
3. Run `Build-Linux-Adapter.cmd`. It downloads the pinned [IIIM AERA engine](https://github.com/IIIM-IS/AERA/tree/77b570226d12052828ff5b7ee0ca968bf1702221) and its submodules, applies the demo adapter, compiles in Ubuntu, and records the executable path and hashes in `linux-build.json` in the checkout.
4. From the same Windows Python environment, run `Run-AERA-Inspection.cmd` and choose **1** or **2**. On the first launch, the menu collects the teaching examples or comparison layouts for your selected experiment in Webots. Later launches reuse those local records. The first option writes camera observations, commands and an independently scored placement to `results/`. The second creates a report in `native-studies/demo-*/`.

For the fixed stopping policy, run `python run.py --camera wrist --stop-policy fixed`. To replay the native grasp comparison using the locally collected observations, build the adapter and run `Replay-Native-Grasp-Exception.cmd`. A separate AERA Visualizer installation is optional. Set `AERA_VISUALIZER_REPLAY` to the Linux path of its replay script to open it after a completed live run.

## Related implementation

- **Camera and robot.** Python segments the image and matches descriptors, a C++ program counts the registered IDs per region, and the Webots controller executes the selected skill. [Perception](fastsam_sift.py) · [Vote counting](adapter/inspection_support.cpp) · [Robot controller](controller.py)
- **Grasp learning.** Option 2 collects teaching grasps and tests which learned conditions match in the held-out layouts. [Experiment](grasp_exception_demo.py) · [Engine queries](native_grasp_engine.py) · [Trace analysis](value_preserving_study.py)

See the [experiment guide](INSPECTION_GUIDE.md) for the protocol and [third-party notices](THIRD_PARTY.md) for attribution and licensing.
