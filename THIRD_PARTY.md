# Upstream components

* Ned robot: Cyberbotics Webots R2025a,
  https://github.com/cyberbotics/webots/blob/R2025a/projects/robots/niryo/ned/protos/Ned.proto
  Copyright Cyberbotics Ltd. Licensed for use only with Webots:
  https://cyberbotics.com/webots_assets_license
* Motor skill poses adapted from Cyberbotics `ned_python.py`.
  Copyright 1996–2024 Cyberbotics Ltd. Licensed under the Apache License, Version
  2.0. You may obtain a copy at https://www.apache.org/licenses/LICENSE-2.0 .
  Distributed on an AS IS BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND.
  Modifications: external command interface, measured state, calibrated object
  placement, AERA arc mapping, logging, labels and bounded motor skills.
* IIIM AERA is downloaded at build time from https://github.com/IIIM-IS/AERA at commit `77b570226d12052828ff5b7ee0ca968bf1702221`. Its License.txt and submodule notices accompany the upstream checkout.
  Models adapted from its `webots-planning.replicode` hand-grab example.
`NedCamera.proto` adds a camera/device slot to the upstream Ned PROTO and resolves its asset URLs against R2025a; robot geometry and joint physics are unchanged.

* FastSAM: https://github.com/CASIA-IVA-Lab/FastSAM . The pretrained FastSAM-x
  ONNX model is reused from the existing sibling `iiim-aera-vision/models`
  installation. It is not trained or modified by this demo. Consult the upstream
  repository's license and the model's distribution terms before redistribution.
* OpenCV supplies SIFT, descriptor matching, geometric verification and image
  operations: https://github.com/opencv/opencv . Its bundled license applies.
* ONNX Runtime executes the pretrained network:
  https://github.com/microsoft/onnxruntime (MIT license).
* NumPy and Pillow support array operations and image I/O; their license files
  remain in the reused Python installation. No dependencies or weights are
  copied into this demo's source package.

Reference labels and Webots scenario generation are local experiment code.
The names ATLAS, BIRCH and CEDAR are supplied reference identities, not labels
learned by AERA. Model and engine hashes are recorded in provenance.json.
