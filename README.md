# AERA Inspect then Manipulate

Can a robot use a wrist camera to decide when it has enough evidence to reach for an object? This Webots experiment puts an RGB-D camera on a Niryo Ned arm and gives AERA a goal of placing a textured block called ATLAS on a green target.

## The two experiments

1. **Inspect then manipulate.** At each preset wrist pose, Python segments the camera image with FastSAM, matches SIFT descriptors to supplied references, and sends AERA the individual feature IDs and estimated arc position for each region. A custom C++ user program counts the evidence. Supplied Replicode rules use its result to request another look, accept a region, or end the search. Webots executes the selected motor skills. The default stopping policy compares the evidence with measured grasp examples. The earlier fixed-policy demonstration uses a minimum of eight target matches and a lead of three.
2. **Learn from a failed grasp.** Webots runs three teaching attempts. AERA receives pre-grasp visual evidence, measured alignment, and the lift outcome. Its native prediction-failure learner can form an exception to the supplied grasp model. The evaluation compares its decisions with a fitted one-split planner on eight separately recorded Webots pickups across two other layouts. Both receive the same measurements. This experiment tests grasp alignment. The SIFT-to-object reference identities are supplied.

## Running on Windows

1. Install Webots R2025a at `C:\Program Files\Webots`, Windows Python with Tk, and WSL 2 with a distribution named `Ubuntu`. Install Git, Python 3, CMake and a C++17 compiler in Ubuntu.
2. In your Windows Python environment, run `python -m pip install -r requirements.txt`. Place the FastSAM-x ONNX model at `models/FastSAM-x.onnx`, or set `FASTSAM_MODEL` to its full Windows path. The model weights are a separate download.
3. Run `Build-Linux-Adapter.cmd`. It downloads the pinned [IIIM AERA engine](https://github.com/IIIM-IS/AERA/tree/77b570226d12052828ff5b7ee0ca968bf1702221) and its submodules, applies the demo adapter, compiles in Ubuntu, and records the executable path and hashes in `linux-build.json` in the checkout.
4. From the same Windows Python environment, run `Run-AERA-Inspection.cmd` and choose **1** or **2**. On the first launch, the menu collects the teaching examples or comparison layouts for your selected experiment in Webots. Later launches reuse those local records. The first option writes camera observations, commands and an independently scored placement to `results/`. The second creates a report in `native-studies/demo-*/`.

For the fixed stopping policy, run `python run.py --camera wrist --stop-policy fixed`. To replay the native grasp comparison using the locally collected observations, build the adapter and run `Replay-Native-Grasp-Exception.cmd`. A separate AERA Visualizer installation is optional. Set `AERA_VISUALIZER_REPLAY` to the Linux path of its replay script to open it after a completed live run.

## Follow one camera decision through the code

| Step | File |
| --- | --- |
| Find object regions and match visual features | [fastsam_sift.py](fastsam_sift.py) |
| Send wrist observations and receive AERA commands | [run.py](run.py) |
| Count the registered SIFT IDs in each region | [inspection_support.cpp](adapter/inspection_support.cpp) |
| Decide when to inspect again or accept a region | [inspection_policy.py](inspection_policy.py) |
| Define inspection and derive the task seed | [inspection.replicode](inspection.replicode) and [seed.py](seed.py) |
| Execute the selected action in Webots | [controller.py](controller.py) |
| Inspect the native-learning experiment and its controls | [grasp_exception_demo.py](grasp_exception_demo.py) and [value_preserving_study.py](value_preserving_study.py) |

See the [experiment guide](INSPECTION_GUIDE.md) for the protocol and [third-party notices](THIRD_PARTY.md) for attribution and licensing.
