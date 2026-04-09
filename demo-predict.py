"""
Expose the FastAPI `app` defined in the root-level `demo-predict.py` so the
server can be started from within `smart_surveillance_system`.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_PATH = PROJECT_ROOT / "ultralytics-main" / "demo-predict.py"

if not BACKEND_PATH.exists():
    raise RuntimeError(
        f"Expected YOLO backend at {BACKEND_PATH}, but the file does not exist. "
        "Ensure the repository is laid out as documented."
    )

spec = importlib.util.spec_from_file_location("ultralytics_demo_predict", BACKEND_PATH)
if spec is None or spec.loader is None:
    raise ImportError(f"Unable to load spec for YOLO backend at {BACKEND_PATH}")

module = importlib.util.module_from_spec(spec)
sys.modules["ultralytics_demo_predict"] = module
spec.loader.exec_module(module)

app = getattr(module, "app", None)
if app is None:
    raise AttributeError(
        "The referenced backend module does not expose an `app` attribute required by Uvicorn."
    )

__all__ = ["app"]

