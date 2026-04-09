"""Application configuration helpers."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

from dotenv import load_dotenv


load_dotenv()


@dataclass
class Config:
    """Runtime configuration sourced from environment variables."""

    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "postgresql://postgres:password@localhost:5432/surveillance"
    )
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379")

    APP_NAME: str = os.getenv("APP_NAME", "Smart Surveillance System")
    APP_VERSION: str = os.getenv("APP_VERSION", "1.0.0")
    DEBUG: bool = os.getenv("DEBUG", "False").lower() == "true"
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    _default_model_path = str(Path(__file__).resolve().parents[3] / "yolov8n.pt")
    MODEL_PATH: str = os.getenv("MODEL_PATH", _default_model_path)
    CONFIDENCE_THRESHOLD: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.5"))
    IOU_THRESHOLD: float = float(os.getenv("IOU_THRESHOLD", "0.45"))
    # Inference controls
    DEVICE: str = os.getenv("DEVICE", "auto")  # "auto" | "cpu" | "cuda" | "cuda:0" | "0"
    HALF_PRECISION: bool = os.getenv("HALF_PRECISION", "True").lower() == "true"
    INFER_IMG_SIZE: int = int(os.getenv("INFER_IMG_SIZE", "640"))
    PERF_LOG_INTERVAL: float = float(os.getenv("PERF_LOG_INTERVAL", "5"))

    DEFAULT_FPS: int = int(os.getenv("DEFAULT_FPS", "30"))
    MAX_FRAME_SIZE: str = os.getenv("MAX_FRAME_SIZE", "1920x1080")
    VIDEO_BUFFER_SIZE: int = int(os.getenv("VIDEO_BUFFER_SIZE", "10"))
    DEFAULT_VIDEO_SOURCE: str = os.getenv("DEFAULT_VIDEO_SOURCE", "data/videos/sample.mp4")
    LOOP_VIDEO_SOURCE: bool = os.getenv("LOOP_VIDEO_SOURCE", "False").lower() == "true"
    DETECTION_INTERVAL: int = int(os.getenv("DETECTION_INTERVAL", "3"))

    TRACKER_IOU_THRESHOLD: float = float(os.getenv("TRACKER_IOU_THRESHOLD", "0.3"))
    TRACKER_MAX_AGE: int = int(os.getenv("TRACKER_MAX_AGE", "15"))
    TRACKER_MIN_HITS: int = int(os.getenv("TRACKER_MIN_HITS", "1"))
    TRACK_HISTORY: int = int(os.getenv("TRACK_HISTORY", "20"))

    DETECTION_CLASSES: Tuple[str, ...] = tuple(
        cls.strip()
        for cls in os.getenv(
            "DETECTION_CLASSES", "person,car,truck,bus,motorcycle,bicycle"
        ).split(",")
        if cls.strip()
    )
    ALERT_ENABLED: bool = os.getenv("ALERT_ENABLED", "True").lower() == "true"
    ALERT_COOLDOWN: int = int(os.getenv("ALERT_COOLDOWN", "5"))

    BASELINE_REFRESH_SECONDS: int = int(os.getenv("BASELINE_REFRESH_SECONDS", "3"))
    BASELINE_LOOKBACK_SECONDS: int = int(os.getenv("BASELINE_LOOKBACK_SECONDS", "60"))
    CROWD_ALERT_MULTIPLIER: float = float(os.getenv("CROWD_ALERT_MULTIPLIER", "2.0"))
    CROWD_MIN_COUNT: int = int(os.getenv("CROWD_MIN_COUNT", "6"))
    LOITERING_THRESHOLD_SECONDS: float = float(os.getenv("LOITERING_THRESHOLD_SECONDS", "25"))
    STATIONARY_SPEED_THRESHOLD: float = float(os.getenv("STATIONARY_SPEED_THRESHOLD", "5"))
    VEHICLE_SPEED_LIMIT: float = float(os.getenv("VEHICLE_SPEED_LIMIT", "250"))
    PERSON_SPEED_LIMIT: float = float(os.getenv("PERSON_SPEED_LIMIT", "120"))
    RESTRICTED_ZONES: str = os.getenv("RESTRICTED_ZONES", "")

    DATA_DIR: str = os.getenv("DATA_DIR", "/app/data")
    VIDEOS_DIR: str = os.getenv("VIDEOS_DIR", "/app/data/videos")
    DATASETS_DIR: str = os.getenv("DATASETS_DIR", "/app/data/datasets")
    MODELS_DIR: str = os.getenv("MODELS_DIR", "/app/data/models")

    SECRET_KEY: str = os.getenv("SECRET_KEY", "your-secret-key-here")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

    def get_max_frame_size(self) -> Tuple[int, int]:
        """Return the maximum frame size configured for processing."""
        try:
            width_str, height_str = self.MAX_FRAME_SIZE.lower().split("x")
            return int(width_str), int(height_str)
        except ValueError:
            return 1920, 1080

    def to_dict(self) -> Dict[str, Any]:
        """Provide a serialisable view of the configuration."""
        return {
            "app_name": self.APP_NAME,
            "app_version": self.APP_VERSION,
            "debug": self.DEBUG,
            "log_level": self.LOG_LEVEL,
            "model_path": self.MODEL_PATH,
            "confidence_threshold": self.CONFIDENCE_THRESHOLD,
            "iou_threshold": self.IOU_THRESHOLD,
            "default_fps": self.DEFAULT_FPS,
            "max_frame_size": self.MAX_FRAME_SIZE,
            "default_video_source": self.DEFAULT_VIDEO_SOURCE,
            "detection_classes": list(self.DETECTION_CLASSES),
            "alert_enabled": self.ALERT_ENABLED,
            "alert_cooldown": self.ALERT_COOLDOWN,
        }

    def get_restricted_zones(self) -> List[Dict[str, Any]]:
        """Return restricted zone definitions parsed from JSON."""
        if not self.RESTRICTED_ZONES:
            return []
        try:
            zones = json.loads(self.RESTRICTED_ZONES)
        except json.JSONDecodeError:
            return []
        if isinstance(zones, list):
            return [zone for zone in zones if isinstance(zone, dict)]
        return []


config = Config()


def get_config() -> Config:
    """Expose a singleton configuration instance."""
    return config
