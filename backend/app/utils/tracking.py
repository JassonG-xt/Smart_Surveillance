"""Lightweight multi-object tracking utilities."""

from __future__ import annotations

import itertools
import math
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from .logger import get_logger


logger = get_logger(__name__)


def _compute_iou_matrix(
    tracks: Sequence["TrackedObject"],
    detections: Sequence[Dict[str, Sequence[int]]],
) -> np.ndarray:
    """Compute pairwise IoU between current tracks and detections."""

    if not tracks or not detections:
        return np.empty((0, 0))

    iou_matrix = np.zeros((len(tracks), len(detections)), dtype=np.float32)
    for t_idx, track in enumerate(tracks):
        tx1, ty1, tx2, ty2 = track.bbox
        track_area = max(0, tx2 - tx1) * max(0, ty2 - ty1)
        for d_idx, detection in enumerate(detections):
            dx1, dy1, dx2, dy2 = detection["bbox"]
            inter_x1 = max(tx1, dx1)
            inter_y1 = max(ty1, dy1)
            inter_x2 = min(tx2, dx2)
            inter_y2 = min(ty2, dy2)

            inter_w = max(0, inter_x2 - inter_x1)
            inter_h = max(0, inter_y2 - inter_y1)
            intersection = inter_w * inter_h

            det_area = max(0, dx2 - dx1) * max(0, dy2 - dy1)
            union = track_area + det_area - intersection
            iou_matrix[t_idx, d_idx] = intersection / union if union > 0 else 0.0
    return iou_matrix


def _centroid(bbox: Sequence[int]) -> Tuple[float, float]:
    """Return the centroid of a bounding box."""
    x1, y1, x2, y2 = bbox
    return (x1 + x2) / 2.0, (y1 + y2) / 2.0


@dataclass
class TrackedObject:
    """Represents a single tracked entity across frames."""

    track_id: int
    class_name: str
    bbox: Tuple[int, int, int, int]
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    hits: int = 1
    misses: int = 0
    history: List[Tuple[float, float]] = field(default_factory=list)
    velocity: Tuple[float, float] = (0.0, 0.0)
    speed: float = 0.0

    def update(self, bbox: Sequence[int], timestamp: float, *, max_history: int, class_name: Optional[str] = None) -> None:
        """Update track state with a new detection."""
        if class_name:
            self.class_name = class_name
        previous_centroid = self.history[-1] if self.history else _centroid(self.bbox)
        new_centroid = _centroid(bbox)
        dt = max(timestamp - self.last_seen, 1e-6)

        vx = (new_centroid[0] - previous_centroid[0]) / dt
        vy = (new_centroid[1] - previous_centroid[1]) / dt
        speed = math.hypot(vx, vy)

        self.velocity = (vx, vy)
        self.speed = speed
        self.bbox = tuple(int(v) for v in bbox)
        self.last_seen = timestamp
        self.hits += 1
        self.misses = 0

        self.history.append(new_centroid)
        if len(self.history) > max_history:
            self.history = self.history[-max_history:]

    def mark_missed(self) -> None:
        """Mark the track as missed for the current frame."""
        self.misses += 1

    @property
    def age(self) -> float:
        """Return how long the track has been alive in seconds."""
        return self.last_seen - self.first_seen


class MultiObjectTracker:
    """Simple IoU-based tracker that maintains stable track IDs."""

    def __init__(
        self,
        *,
        iou_threshold: float = 0.3,
        max_age: int = 15,
        min_hits: int = 1,
        max_history: int = 20,
    ) -> None:
        self.iou_threshold = iou_threshold
        self.max_age = max_age
        self.min_hits = min_hits
        self.max_history = max_history
        self._tracks: Dict[int, TrackedObject] = {}
        self._id_iter = itertools.count(1)

    def update(
        self,
        detections: Iterable[Dict[str, object]],
        *,
        timestamp: Optional[float] = None,
    ) -> List[Dict[str, object]]:
        """Update tracker with new detections and return annotated detections."""
        timestamp = timestamp or time.time()
        detections = list(detections)

        existing_tracks = list(self._tracks.values())
        iou_matrix = _compute_iou_matrix(existing_tracks, detections)

        unmatched_tracks = {track.track_id for track in existing_tracks}
        unmatched_detections = set(range(len(detections)))
        matches: List[Tuple[int, int]] = []

        if iou_matrix.size:
            # Greedy matching by highest IoU to avoid SciPy dependency.
            while True:
                idx = np.argmax(iou_matrix)
                max_iou = float(iou_matrix.flat[idx])
                if max_iou < self.iou_threshold:
                    break
                t_idx, d_idx = np.unravel_index(idx, iou_matrix.shape)
                track_id = existing_tracks[t_idx].track_id
                if track_id not in unmatched_tracks or d_idx not in unmatched_detections:
                    iou_matrix[t_idx, d_idx] = -1.0
                    continue

                matches.append((track_id, d_idx))
                unmatched_tracks.remove(track_id)
                unmatched_detections.remove(d_idx)
                iou_matrix[t_idx, :] = -1.0
                iou_matrix[:, d_idx] = -1.0

        annotated_detections: List[Dict[str, object]] = []

        for track_id, det_idx in matches:
            track = self._tracks[track_id]
            detection = detections[det_idx]
            track.update(
                detection["bbox"],  # type: ignore[arg-type]
                timestamp,
                max_history=self.max_history,
                class_name=str(detection.get("class_name", track.class_name)),
            )
            annotated_detections.append(self._build_detection_payload(track, detection))

        for det_idx in unmatched_detections:
            detection = detections[det_idx]
            track_id = next(self._id_iter)
            track = TrackedObject(
                track_id=track_id,
                class_name=str(detection.get("class_name", "unknown")),
                bbox=tuple(int(v) for v in detection["bbox"]),  # type: ignore[arg-type]
            )
            track.update(
                detection["bbox"],  # type: ignore[arg-type]
                timestamp,
                max_history=self.max_history,
            )
            self._tracks[track_id] = track
            annotated_detections.append(self._build_detection_payload(track, detection, is_new=True))

        stale_tracks = []
        for track_id in unmatched_tracks:
            track = self._tracks.get(track_id)
            if not track:
                continue
            track.mark_missed()
            if track.misses > self.max_age:
                stale_tracks.append(track_id)

        for track_id in stale_tracks:
            logger.debug("Dropping stale track %s after %s misses", track_id, self._tracks[track_id].misses)
            self._tracks.pop(track_id, None)

        return annotated_detections

    def _build_detection_payload(
        self,
        track: TrackedObject,
        detection: Dict[str, object],
        *,
        is_new: bool = False,
    ) -> Dict[str, object]:
        """Merge base detection data with track metadata."""
        payload = dict(detection)
        payload.update(
            {
                "track_id": track.track_id,
                "track_age": track.age,
                "track_hits": track.hits,
                "track_misses": track.misses,
                "velocity": {"x": track.velocity[0], "y": track.velocity[1]},
                "speed": track.speed,
                "trail": list(track.history),
                "is_new_track": is_new or track.hits <= self.min_hits,
            }
        )
        return payload

    def active_tracks(self) -> List[TrackedObject]:
        """Return currently active tracks (for diagnostics or tests)."""
        return list(self._tracks.values())

