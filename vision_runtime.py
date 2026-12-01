"""Locate the FastSAM-x ONNX model used by the wrist camera."""
import os
from pathlib import Path

MODEL = Path(os.environ.get("FASTSAM_MODEL", Path(__file__).resolve().parent / "models" / "FastSAM-x.onnx"))
