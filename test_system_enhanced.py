"""Enhanced smoke tests for the smart surveillance backend."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Iterable

# Ensure the backend package is importable when invoking this script directly.
BACKEND_PATH = Path(__file__).parent / "backend"
sys.path.insert(0, str(BACKEND_PATH))

from app.init_db import init_database
from app.utils import VideoReader, get_config, get_logger, setup_logger
from app.databasemodels import DetectionEvent, DetectionRecord, SessionLocal


def test_config() -> None:
    """Print key configuration values to confirm environment loading."""
    print("=== Configuration ===")
    config = get_config()
    print(f"App name: {config.APP_NAME}")
    print(f"App version: {config.APP_VERSION}")
    print(f"Debug: {config.DEBUG}")
    print(f"Database URL: {config.DATABASE_URL}")
    print(f"Model path: {config.MODEL_PATH}")
    print(f"Detections: {config.DETECTION_CLASSES}")
    print(f"Default video source: {config.DEFAULT_VIDEO_SOURCE}")
    print(f"Max frame size: {config.get_max_frame_size()}")
    print()


def test_logger() -> None:
    """Emit a few log records to verify the logging pipeline."""
    print("=== Logger ===")
    setup_logger()
    logger = get_logger(__name__)

    logger.info("Logger info test")
    logger.warning("Logger warning test")
    logger.error("Logger error test")
    print("Log messages pushed to sink(s)")
    print()


def test_database() -> None:
    """Ensure tables can be created and basic CRUD works."""
    print("=== Database ===")
    if not init_database():
        print("Database initialisation failed; aborting DB smoke tests")
        return

    session = SessionLocal()
    try:
        record_count = session.query(DetectionRecord).count()
        event_count = session.query(DetectionEvent).count()
        print(f"Detection records present: {record_count}")
        print(f"Detection events present: {event_count}")
    except Exception as exc:
        print(f"Database interaction failed: {exc}")
    finally:
        session.close()
    print()


def test_video_reader() -> None:
    """Attempt to read a handful of frames from the configured video source."""
    print("=== Video Reader ===")
    config = get_config()
    video_path = Path(config.DEFAULT_VIDEO_SOURCE)

    if not video_path.exists():
        print(f"Video file not found: {video_path}")
        print("Place a test clip at the configured path to exercise the reader.")
        print()
        return

    try:
        with VideoReader(str(video_path), fps=config.DEFAULT_FPS) as reader:
            reader.start_reading()
            print(f"Video: {reader.width}x{reader.height} @ {reader.original_fps} fps")

            for index in range(3):
                frame = reader.read_frame(timeout=2.0)
                if frame is None:
                    print(f"Frame {index + 1}: unavailable (timeout)")
                    break
                print(f"Frame {index + 1}: {frame.shape}")
    except Exception as exc:
        print(f"Video reader test failed: {exc}")
    print()


def test_detection_record_roundtrip() -> None:
    """Insert and delete a sample detection record to validate the schema."""
    print("=== Detection Record Roundtrip ===")
    session = SessionLocal()
    try:
        record = DetectionRecord(
            video_source="test_video.mp4",
            frame_number=42,
            class_name="person",
            confidence=0.9,
            bbox_x=100.0,
            bbox_y=120.0,
            bbox_width=60.0,
            bbox_height=140.0,
            is_alert=True,
            alert_reason="Sample alert",
            extra_data={"center": [130, 190]},
        )
        session.add(record)
        session.commit()
        print(f"Inserted record ID: {record.id}")
        print(json.dumps(record.to_dict(), indent=2, ensure_ascii=False))

        session.delete(record)
        session.commit()
        print("Cleanup successful")
    except Exception as exc:
        session.rollback()
        print(f"Roundtrip test failed: {exc}")
    finally:
        session.close()
    print()


def main() -> None:
    """Run all smoke tests in sequence."""
    os.makedirs("data/videos", exist_ok=True)
    os.makedirs("data/datasets", exist_ok=True)
    os.makedirs("data/logs", exist_ok=True)

    tests: Iterable = (
        test_config,
        test_logger,
        test_database,
        test_video_reader,
        test_detection_record_roundtrip,
    )

    for func in tests:
        func()


if __name__ == "__main__":
    main()

