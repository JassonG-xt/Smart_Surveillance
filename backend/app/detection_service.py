"""Utilities for running YOLO detections, tracking, and analytics."""


from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import cv2
import numpy as np
try:
    import torch  # type: ignore
except Exception:  # pragma: no cover - torch may be absent in minimal envs
    torch = None
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ultralytics import YOLO

from .databasemodels import DetectionRecord, SessionLocal
from .utils import get_config, get_logger
from .utils.tracking import MultiObjectTracker


logger = get_logger(__name__)


def _point_in_polygon(point: Tuple[float, float], polygon: Sequence[Sequence[float]]) -> bool:
    """Return True if point lies inside polygon (ray casting algorithm)."""
    x, y = point
    inside = False
    n = len(polygon)
    if n < 3:
        return False
    px1, py1 = polygon[0]
    for i in range(n + 1):
        px2, py2 = polygon[i % n]
        if min(py1, py2) < y <= max(py1, py2) and x <= max(px1, px2):
            if py1 != py2:
                xinters = (y - py1) * (px2 - px1) / (py2 - py1 + 1e-9) + px1
            else:
                xinters = x
            if px1 == px2 or x <= xinters:
                inside = not inside
        px1, py1 = px2, py2
    return inside


class DetectionService:
    """Encapsulates model inference, tracking, annotation, and analytics."""

    def __init__(
        self,
        model_path: str,
        *,
        default_conf: float,
        default_iou: float,
        tracker: Optional[MultiObjectTracker] = None,
    ) -> None:
        self.config = get_config()
        resolved_model_path = self._resolve_model_path(model_path)
        self.model = YOLO(resolved_model_path)
        # Try lightweight model graph optimizations
        try:
            self.model.fuse()
        except Exception:
            pass

        # Device/precision configuration
        self.device_arg = None if self.config.DEVICE.lower() == "auto" else self.config.DEVICE
        try:
            if self.device_arg:
                self.model.to(self.device_arg)
        except Exception as exc:
            logger.debug("Model.to(%s) failed or not supported: %s", self.device_arg, exc)

        dev_str = str(self.device_arg or "")
        self.use_half = bool(self.config.HALF_PRECISION and ("cuda" in dev_str or dev_str.isdigit()))
        self.class_names = self.model.names
        self.default_conf = default_conf
        self.default_iou = default_iou

        self.tracker = tracker or MultiObjectTracker(
            iou_threshold=self.config.TRACKER_IOU_THRESHOLD,
            max_age=self.config.TRACKER_MAX_AGE,
            min_hits=self.config.TRACKER_MIN_HITS,
            max_history=self.config.TRACK_HISTORY,
        )
        self.detection_history: List[Dict[str, Any]] = []

        self._baseline_cache: Dict[str, Any] = {}
        self._baseline_cache_ts: float = 0.0
        self._baseline_refresh = self.config.BASELINE_REFRESH_SECONDS
        self._baseline_window = self.config.BASELINE_LOOKBACK_SECONDS
        self._anomaly_cooldown = timedelta(seconds=self.config.ALERT_COOLDOWN)
        self._restricted_zones = self.config.get_restricted_zones()
        self._recent_anomalies: Dict[str, datetime] = {}
        self._perf_log_interval = float(getattr(self.config, "PERF_LOG_INTERVAL", 5.0))
        self._last_perf_log = 0.0

    def detect_objects(
        self,
        frame: np.ndarray,
        *,
        conf: float | None = None,
        iou: float | None = None,
    ) -> Dict[str, Any]:
        """Run YOLO, assign tracks, and return structured detections."""
        confidence = conf if conf is not None else self.default_conf
        iou_threshold = iou if iou is not None else self.default_iou

        try:
            kwargs = dict(conf=confidence, iou=iou_threshold, imgsz=self.config.INFER_IMG_SIZE)
            if self.device_arg:
                kwargs["device"] = self.device_arg
            if self.use_half:
                kwargs["half"] = True
            results = self.model(frame, **kwargs)
            self._log_performance_metrics(results)
        except Exception as exc:
            return self._format_error(str(exc))

        raw_detections: List[Dict[str, Any]] = []
        for result in results:
            boxes = getattr(result, "boxes", None)
            if not boxes:
                continue

            for box in boxes:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                confidence_score = float(box.conf[0].cpu().numpy())
                class_id = int(box.cls[0].cpu().numpy())

                raw_detections.append(
                    {
                        "class_id": class_id,
                        "class_name": self.class_names[class_id],
                        "confidence": confidence_score,
                        "bbox": [int(x1), int(y1), int(x2), int(y2)],
                    }
                )

        tracked_detections = self.tracker.update(
            raw_detections,
            timestamp=time.time(),
        )

        for detection in tracked_detections:
            bbox = detection["bbox"]
            detection["center"] = [int((bbox[0] + bbox[2]) / 2), int((bbox[1] + bbox[3]) / 2)]

        detection_result = {
            "timestamp": datetime.utcnow().isoformat(),
            "frame_id": len(self.detection_history),
            "detections": tracked_detections,
            "total_objects": len(tracked_detections),
        }
        self._remember(detection_result)
        return detection_result

    def draw_detections(self, frame: np.ndarray, detections: List[Dict[str, Any]]) -> np.ndarray:
        """Return annotated frame including track IDs and trails."""
        annotated = frame.copy()
        for detection in detections:
            x1, y1, x2, y2 = detection["bbox"]
            class_name = detection["class_name"]
            confidence = detection["confidence"]
            track_id = detection.get("track_id")

            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 0), 2)
            label = f"{class_name}#{track_id} {confidence:.2f}" if track_id else f"{class_name}: {confidence:.2f}"
            label_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)[0]

            cv2.rectangle(
                annotated,
                (x1, max(0, y1 - label_size[1] - 10)),
                (x1 + label_size[0], y1),
                (0, 255, 0),
                -1,
            )
            cv2.putText(
                annotated,
                label,
                (x1, max(12, y1 - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 0, 0),
                2,
            )

            trail = detection.get("trail") or []
            if len(trail) >= 2:
                points = np.array(trail, dtype=np.int32)
                cv2.polylines(annotated, [points], False, (255, 255, 0), 2)
        return annotated

    def get_detection_statistics(self) -> Dict[str, Any]:
        """Return aggregated statistics for historical detections."""
        if not self.detection_history:
            return {
                "total_frames": 0,
                "total_objects": 0,
                "average_objects": 0.0,
                "class_distribution": {},
            }

        total_frames = len(self.detection_history)
        total_objects = sum(item["total_objects"] for item in self.detection_history)
        class_counts: Dict[str, int] = {}
        for item in self.detection_history:
            for obj in item["detections"]:
                name = obj["class_name"]
                class_counts[name] = class_counts.get(name, 0) + 1

        return {
            "total_frames": total_frames,
            "total_objects": total_objects,
            "average_objects": total_objects / total_frames if total_frames else 0.0,
            "class_distribution": class_counts,
        }

    def detect_anomalies(self, detections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Detect anomalies including crowd, loitering, intrusion, and speed."""
        anomalies: List[Dict[str, Any]] = []
        if not detections:
            return anomalies

        now = datetime.utcnow()
        self._prune_anomaly_cache(now)
        self._refresh_baseline_if_needed(now)

        anomalies.extend(self._crowd_anomalies(detections, now))
        anomalies.extend(self._loitering_anomalies(detections, now))
        anomalies.extend(self._speed_anomalies(detections, now))
        anomalies.extend(self._zone_intrusion_anomalies(detections, now))

        return anomalies

    def _log_performance_metrics(self, results: Sequence[Any]) -> None:
        if not results or self._perf_log_interval <= 0:
            return

        now = time.time()
        if now - self._last_perf_log < self._perf_log_interval:
            return

        self._last_perf_log = now
        speed_info = {}
        try:
            first = results[0]
            speed = getattr(first, "speed", None)
            if isinstance(speed, dict):
                speed_info = {key: float(value) for key, value in speed.items()}
        except Exception:
            speed_info = {}

        preprocess = speed_info.get("preprocess", 0.0)
        inference = speed_info.get("inference", 0.0)
        postprocess = speed_info.get("postprocess", 0.0)

        mem_msg = ""
        if torch and torch.cuda.is_available():
            try:
                free, total = torch.cuda.mem_get_info()
                allocated = torch.cuda.memory_allocated()
                reserved = torch.cuda.memory_reserved()
                mem_msg = (
                    f" | cuda_mem free/total={free/1e6:.0f}/{total/1e6:.0f}MB"
                    f" alloc={allocated/1e6:.0f}MB reserved={reserved/1e6:.0f}MB"
                )
            except Exception:
                mem_msg = ""

        logger.info(
            "YOLO perf: preprocess=%.1fms infer=%.1fms post=%.1fms%s",
            preprocess,
            inference,
            postprocess,
            mem_msg,
        )

    def _crowd_anomalies(self, detections: List[Dict[str, Any]], now: datetime) -> List[Dict[str, Any]]:
        person_detections = [det for det in detections if det["class_name"] == "person"]
        if not person_detections:
            return []

        current_count = len(person_detections)
        baseline_count = float(self._baseline_cache.get("person", 0.0))
        threshold = max(self.config.CROWD_MIN_COUNT, baseline_count * self.config.CROWD_ALERT_MULTIPLIER)

        if current_count < threshold:
            return []

        if not self._can_emit_anomaly("crowd_detected", None, now):
            return []

        return [
            {
                "type": "crowd_detected",
                "description": f"Detected crowd of {current_count} persons (baseline {baseline_count:.1f})",
                "severity": "medium",
                "timestamp": now.isoformat(),
                "track_id": None,
                "metadata": {
                    "current_count": current_count,
                    "baseline": baseline_count,
                    "frame_person_ids": [det.get("track_id") for det in person_detections],
                },
            }
        ]

    def _loitering_anomalies(self, detections: List[Dict[str, Any]], now: datetime) -> List[Dict[str, Any]]:
        anomalies: List[Dict[str, Any]] = []
        for det in detections:
            if det["class_name"] != "person":
                continue
            track_age = float(det.get("track_age") or 0.0)
            speed = float(det.get("speed") or 0.0)
            track_id = det.get("track_id")
            if track_age < self.config.LOITERING_THRESHOLD_SECONDS:
                continue
            if speed > self.config.STATIONARY_SPEED_THRESHOLD:
                continue

            if not self._can_emit_anomaly("loitering", track_id, now):
                continue

            anomalies.append(
                {
                    "type": "loitering",
                    "description": f"Person #{det.get('track_id')} loitering for {track_age:.1f}s",
                    "severity": "medium",
                    "timestamp": now.isoformat(),
                    "track_id": track_id,
                    "metadata": {
                        "track_id": track_id,
                        "duration": track_age,
                        "speed": speed,
                    },
                }
            )
        return anomalies

    def _speed_anomalies(self, detections: List[Dict[str, Any]], now: datetime) -> List[Dict[str, Any]]:
        anomalies: List[Dict[str, Any]] = []
        for det in detections:
            class_name = det["class_name"]
            speed = float(det.get("speed") or 0.0)
            track_id = det.get("track_id")

            if class_name in {"car", "truck", "bus", "motorcycle"} and speed > self.config.VEHICLE_SPEED_LIMIT:
                if not self._can_emit_anomaly("vehicle_speeding", track_id, now):
                    continue
                anomalies.append(
                    {
                        "type": "vehicle_speeding",
                        "description": f"Vehicle #{track_id} speed {speed:.1f}px/s exceeds limit",
                        "severity": "high",
                        "timestamp": now.isoformat(),
                        "track_id": track_id,
                        "metadata": {"track_id": track_id, "speed": speed},
                    }
                )
            elif class_name == "person" and speed > self.config.PERSON_SPEED_LIMIT:
                if not self._can_emit_anomaly("running_person", track_id, now):
                    continue
                anomalies.append(
                    {
                        "type": "running_person",
                        "description": f"Person #{track_id} running at {speed:.1f}px/s",
                        "severity": "low",
                        "timestamp": now.isoformat(),
                        "track_id": track_id,
                        "metadata": {"track_id": track_id, "speed": speed},
                    }
                )
        return anomalies

    def _zone_intrusion_anomalies(self, detections: List[Dict[str, Any]], now: datetime) -> List[Dict[str, Any]]:
        if not self._restricted_zones:
            return []

        anomalies: List[Dict[str, Any]] = []
        for det in detections:
            center = det.get("center") or [0, 0]
            class_name = det["class_name"]
            track_id = det.get("track_id")

            for zone in self._restricted_zones:
                polygon = zone.get("polygon") or []
                allowed_classes: Iterable[str] = zone.get("allowed_classes") or []
                if not polygon:
                    continue

                if allowed_classes and class_name in allowed_classes:
                    continue

                if _point_in_polygon(tuple(center), polygon):
                    if not self._can_emit_anomaly("zone_intrusion", track_id, now):
                        continue
                    anomalies.append(
                        {
                            "type": "zone_intrusion",
                            "description": f"Track #{track_id} entered restricted zone {zone.get('name','unnamed')}",
                            "severity": zone.get("severity", "high"),
                            "timestamp": now.isoformat(),
                            "track_id": track_id,
                            "metadata": {
                                "track_id": track_id,
                                "zone": zone.get("name"),
                                "class_name": class_name,
                            },
                        }
                    )
        return anomalies

    def _refresh_baseline_if_needed(self, now: datetime) -> None:
        if (now.timestamp() - self._baseline_cache_ts) < self._baseline_refresh:
            return

        window_start = now - timedelta(seconds=self._baseline_window)
        try:
            with SessionLocal() as session:
                self._baseline_cache = self._load_baseline_stats(session, window_start)
        except Exception as exc:
            logger.debug("Baseline refresh skipped: %s", exc)
            self._baseline_cache = {}
        self._baseline_cache_ts = now.timestamp()

    @staticmethod
    def _load_baseline_stats(session: Session, window_start: datetime) -> Dict[str, float]:
        stmt = (
            select(DetectionRecord.class_name, func.count(DetectionRecord.id))
            .where(DetectionRecord.timestamp >= window_start)
            .group_by(DetectionRecord.class_name)
        )
        results = session.execute(stmt).all()
        return {row[0]: float(row[1]) for row in results}

    def _can_emit_anomaly(self, event_type: str, track_id: Optional[int], now: datetime) -> bool:
        if self.config.ALERT_COOLDOWN <= 0:
            return True
        key = f"{event_type}:{track_id if track_id is not None else 'global'}"
        recent = self._recent_anomalies.get(key)
        if recent and now - recent < self._anomaly_cooldown:
            return False
        self._recent_anomalies[key] = now
        return True

    def _prune_anomaly_cache(self, now: datetime) -> None:
        if not self._recent_anomalies:
            return
        expiry = self._anomaly_cooldown * 2 if self.config.ALERT_COOLDOWN > 0 else timedelta(seconds=0)
        stale_keys = [
            key for key, ts in self._recent_anomalies.items() if expiry and now - ts > expiry
        ]
        for key in stale_keys:
            self._recent_anomalies.pop(key, None)

    def _remember(self, detection_result: Dict[str, Any]) -> None:
        self.detection_history.append(detection_result)
        if len(self.detection_history) > 1000:
            self.detection_history = self.detection_history[-500:]

    def _format_error(self, message: str) -> Dict[str, Any]:
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "frame_id": len(self.detection_history),
            "detections": [],
            "total_objects": 0,
            "error": message,
        }

    def _resolve_model_path(self, model_path: str) -> str:
        normalized = str(model_path).replace("\\", "/")
        project_root = Path(__file__).resolve().parents[3]
        backend_root = Path(__file__).resolve().parents[2]

        base_dirs = [
            Path.cwd(),
            backend_root,
            project_root,
            project_root / "models",
            project_root / "data",
            project_root / "data" / "models",
            Path(self.config.DATA_DIR),
            Path(self.config.MODELS_DIR),
        ]

        variant_strings = set()

        def _add_variant(value: str) -> None:
            cleaned = value.strip()
            if cleaned:
                variant_strings.add(cleaned)

        _add_variant(normalized)
        _add_variant(normalized.lstrip("/\\"))

        if "/app/" in normalized:
            _add_variant(normalized.split("/app/", 1)[1])
        if "/data/" in normalized:
            _add_variant(normalized.split("/data/", 1)[1])

        basename = Path(normalized).name
        _add_variant(basename)

        tested: set[str] = set()

        def _check_candidate(path: Path) -> Optional[str]:
            try:
                candidate = path.resolve()
            except Exception:
                return None
            candidate_key = str(candidate)
            if candidate_key in tested:
                return None
            tested.add(candidate_key)
            if candidate.exists():
                return candidate_key
            return None

        for variant in list(variant_strings):
            found = _check_candidate(Path(variant))
            if found:
                return found

        for base in base_dirs:
            if not base:
                continue
            base_path = Path(base)
            for variant in variant_strings:
                candidate = base_path / Path(variant)
                found = _check_candidate(candidate)
                if found:
                    logger.info("Resolved model path %s -> %s", model_path, found)
                    return found

        logger.warning("Model path %s not found; attempting to load as-is", model_path)
        return model_path
