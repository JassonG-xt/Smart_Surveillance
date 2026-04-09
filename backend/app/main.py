"""FastAPI application exposing real-time detection over WebSocket.

中文：基于 FastAPI 的实时监控后端，通过 WebSocket 输出检测结果。
"""

from __future__ import annotations

import asyncio
import base64
import json
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

import cv2
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
import uvicorn
from starlette.websockets import WebSocketState

from .databasemodels import DetectionEvent, DetectionRecord, SessionLocal
from .detection_service import DetectionService
from .utils import FrameRateController, VideoReader, get_config, get_logger, setup_logger


config = get_config()
setup_logger()
logger = get_logger(__name__)

app = FastAPI(title=config.APP_NAME, version=config.APP_VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@dataclass
class DetectionSession:
    """Stores state required to stop an ongoing detection loop cleanly.

    中文：缓存当前 WebSocket 会话的异步任务与视频源，方便安全停止。
    """

    task: asyncio.Task
    source: str


detection_service: Optional[DetectionService] = None
active_sessions: Dict[WebSocket, DetectionSession] = {}

# --- Shared video capture state ------------------------------------------------

_capture_readers: Dict[str, VideoReader] = {}
_capture_threads: Dict[str, threading.Thread] = {}
_capture_running: Dict[str, bool] = {}
_latest_frames: Dict[str, Any] = {}
_latest_frame_locks: Dict[str, threading.Lock] = {}


def _get_lock_for_source(source: str) -> threading.Lock:
    if source not in _latest_frame_locks:
        _latest_frame_locks[source] = threading.Lock()
    return _latest_frame_locks[source]


def _set_latest_frame(source: str, frame: Any) -> None:
    lock = _get_lock_for_source(source)
    with lock:
        _latest_frames[source] = frame


def _get_latest_frame(source: str) -> Optional[Any]:
    lock = _latest_frame_locks.get(source)
    if not lock:
        return None
    with lock:
        frame = _latest_frames.get(source)
        if frame is None:
            return None
        return frame.copy()


def _start_capture_for_source(source: str) -> None:
    """Ensure a background capture loop is running for the given source.

    中文：为指定视频源启动后台捕获线程，并持续更新最新帧。
    """

    existing_thread = _capture_threads.get(source)
    if existing_thread and existing_thread.is_alive() and _capture_running.get(source, False):
        return

    reader = VideoReader(source, fps=config.DEFAULT_FPS, loop=config.LOOP_VIDEO_SOURCE)
    if not reader.open():
        raise FileNotFoundError(f"Video source not found: {source}")
    reader.start_reading()

    _capture_readers[source] = reader
    _capture_running[source] = True
    _get_lock_for_source(source)

    def _capture_loop() -> None:
        logger.info("Starting capture loop for source %s", source)
        try:
            while _capture_running.get(source, False) and reader.is_running:
                frame = reader.read_frame(timeout=1.0)
                if frame is None:
                    continue
                _set_latest_frame(source, frame)
        finally:
            reader.stop()
            _capture_running[source] = False
            logger.info("Capture loop stopped for source %s", source)

    thread = threading.Thread(target=_capture_loop, name=f"Capture-{source}", daemon=True)
    _capture_threads[source] = thread
    thread.start()


@app.on_event("startup")
async def startup_event() -> None:
    """Load the YOLO model once the event loop is ready.

    中文：事件循环启动后加载 YOLO 模型，避免阻塞导入。
    """
    global detection_service
    try:
        detection_service = DetectionService(
            model_path=config.MODEL_PATH,
            default_conf=config.CONFIDENCE_THRESHOLD,
            default_iou=config.IOU_THRESHOLD,
        )
        logger.info("YOLO model loaded from %s", config.MODEL_PATH)
    except Exception as exc:
        logger.exception("Failed to load YOLO model: %s", exc)
        detection_service = None


@app.get("/")
async def root() -> Dict[str, Any]:
    """Simple probe to confirm the API is reachable.

    中文：提供基础健康探针，确认服务可访问。
    """
    return {"message": "Smart Surveillance API", "status": "running"}


@app.get("/health")
async def health_check() -> Dict[str, Any]:
    """Expose a health endpoint for automated monitoring.

    中文：对外暴露健康检查接口，方便监控系统轮询。
    """
    return {
        "status": "healthy" if detection_service else "degraded",
        "model_loaded": detection_service is not None,
        "config": config.to_dict(),
    }


@app.get("/stream")
async def stream(source: Optional[str] = None) -> StreamingResponse:
    """Expose a MJPEG stream of the latest frames.

    中文：提供 MJPEG 视频流接口，仅负责推送图像帧，不做检测。
    """

    video_source = source or config.DEFAULT_VIDEO_SOURCE
    try:
        _start_capture_for_source(video_source)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Video source not found: {video_source}")

    async def frame_generator():
        quality = 70
        frame_interval = 1.0 / max(config.DEFAULT_FPS, 1)
        while True:
            frame = _get_latest_frame(video_source)
            if frame is None:
                await asyncio.sleep(0.05)
                continue
            success, buffer = cv2.imencode(
                ".jpg",
                frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), quality],
            )
            if not success:
                await asyncio.sleep(0.01)
                continue

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n"
            )
            await asyncio.sleep(frame_interval)

    return StreamingResponse(
        frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Main WebSocket endpoint streaming detection results.

    中文：核心 WebSocket 入口，负责推送实时检测结果。
    """
    await websocket.accept()
    logger.debug("WebSocket connected: %s", websocket.client)

    try:
        while True:
            raw_message = await websocket.receive_text()
            message = json.loads(raw_message)
            message_type = message.get("type")

            if message_type == "start_detection":
                await start_detection(websocket, message)
            elif message_type == "stop_detection":
                await stop_detection(websocket, silent=False)
            else:
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "error",
                            "message": f"Unknown message type: {message_type}",
                        }
                    )
                )
    except WebSocketDisconnect:
        logger.debug("WebSocket disconnected: %s", websocket.client)
    except Exception as exc:  # unexpected runtime issues
        logger.exception("WebSocket errored: %s", exc)
        await websocket.send_text(
            json.dumps(
                {
                    "type": "error",
                    "message": "Internal server error. See server logs for details.",
                }
            )
        )
    finally:
        await stop_detection(websocket, silent=True)
        try:
            if websocket.application_state not in (WebSocketState.DISCONNECTED, WebSocketState.CLOSING):
                await websocket.close()
        except RuntimeError:
            logger.debug("WebSocket already closed for %s", websocket.client)


async def start_detection(websocket: WebSocket, message: Dict[str, Any]) -> None:
    """Start detection for the current WebSocket client.

    中文：为当前 WebSocket 客户端启动检测任务。
    """
    if detection_service is None:
        await websocket.send_text(
            json.dumps({"type": "error", "message": "Model not loaded on server"})
        )
        return

    if websocket in active_sessions:
        await websocket.send_text(
            json.dumps(
                {
                    "type": "info",
                    "message": "Detection already running",
                }
            )
        )
        return

    source = message.get("source") or config.DEFAULT_VIDEO_SOURCE
    conf = float(message.get("confidence") or config.CONFIDENCE_THRESHOLD)
    iou = float(message.get("iou") or config.IOU_THRESHOLD)

    loop = asyncio.get_running_loop()
    task = loop.create_task(run_detection_loop(websocket, source, conf=conf, iou=iou))

    session_data = DetectionSession(task=task, source=source)
    active_sessions[websocket] = session_data

    def _cleanup_task(_completed_task) -> None:
        existing = active_sessions.get(websocket)
        if existing is session_data:
            active_sessions.pop(websocket, None)

    task.add_done_callback(_cleanup_task)
    await websocket.send_text(
        json.dumps(
            {
                "type": "detection_started",
                "timestamp": datetime.utcnow().isoformat(),
                "source": source,
            }
        )
    )


async def stop_detection(websocket: WebSocket, *, silent: bool) -> None:
    """Cancel the detection loop and tidy up.

    中文：取消检测循环并清理会话资源。
    """
    session = active_sessions.pop(websocket, None)
    if not session:
        return

    session.task.cancel()
    try:
        await session.task
    except asyncio.CancelledError:
        logger.debug("Detection task cancelled for %s", websocket.client)
    except Exception as exc:
        logger.warning("Detection task raised during cancellation: %s", exc)

    if not silent:
        await websocket.send_text(
            json.dumps(
                {
                    "type": "detection_stopped",
                    "timestamp": datetime.utcnow().isoformat(),
                }
            )
        )


async def run_detection_loop(websocket: WebSocket, source: str, *, conf: float, iou: float) -> None:
    """Read frames, run detection, and push results to the WebSocket.

    中文：读取视频帧、执行检测，并通过 WebSocket 推送结果。
    """
    controller = FrameRateController(config.DEFAULT_FPS)

    assert detection_service is not None, "Detection service must be initialised before use"

    # 控制检测频率：例如每 3 帧做一次推理
    detection_interval = int(max(1, getattr(config, "DETECTION_INTERVAL", 3)))

    try:
        _start_capture_for_source(source)
        reader = _capture_readers.get(source)
        frame_index = 0
        current_loop = reader.loop_count if reader else 0

        while True:
            loop_id = reader.loop_count if reader else 0
            if loop_id != current_loop:
                current_loop = loop_id
                frame_index = 0
                controller.last_frame_time = 0.0
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "detection_reset",
                            "timestamp": datetime.utcnow().isoformat(),
                            "loop_count": current_loop,
                        }
                    )
                )

            if not controller.should_process_frame():
                await asyncio.sleep(0.001)
                continue

            frame = _get_latest_frame(source)
            if frame is None:
                await asyncio.sleep(0.05)
                continue

            # 只对部分帧做推理，减轻负载
            if frame_index % detection_interval != 0:
                frame_index += 1
                continue

            frame_copy = frame.copy()
            detection_result = await asyncio.to_thread(
                detection_service.detect_objects,
                frame_copy,
                conf=conf,
                iou=iou,
            )
            anomalies = detection_service.detect_anomalies(
                detection_result.get("detections", [])
            )

            detection_result["frame_id"] = frame_index
            detection_payload = {
                **detection_result,
                "type": "detection_result",
                "anomalies": anomalies,
                "video_source": source,
                "loop_count": current_loop,
            }

            await websocket.send_text(json.dumps(detection_payload))
            frame_index += 1

            task = asyncio.create_task(
                asyncio.to_thread(
                    persist_detection,
                    detection_payload.copy(),
                )
            )
            task.add_done_callback(_log_persistence_error)
    except asyncio.CancelledError:
        raise
    except FileNotFoundError:
        await websocket.send_text(
            json.dumps({"type": "error", "message": f"Video source not found: {source}"})
        )
    except Exception as exc:
        logger.exception("Detection loop error: %s", exc)
        await websocket.send_text(
            json.dumps(
                {
                    "type": "error",
                    "message": "Detection loop failed. See server logs for details.",
                }
            )
        )


def encode_frame_to_base64(frame: Any) -> str:
    """Encode a numpy frame to base64 JPEG for transport.

    中文：将图像帧编码为 JPEG 并转成 Base64 字符串，便于传输。
    """
    success, buffer = cv2.imencode(".jpg", frame)
    if not success:
        return ""
    return base64.b64encode(buffer.tobytes()).decode("utf-8")


def persist_detection(result: Dict[str, Any]) -> None:
    """Save detection metadata to the database (best effort).

    中文：尽力将检测与异常信息写入数据库，失败时记录调试日志。
    """
    if not result.get("detections") and not result.get("anomalies"):
        return

    session = SessionLocal()
    try:
        frame_id = result.get("frame_id", 0)
        source = result.get("video_source", "unknown")
        records_by_track: Dict[int, DetectionRecord] = {}

        for detection in result.get("detections", []):
            bbox = detection.get("bbox") or [0, 0, 0, 0]
            track_id = detection.get("track_id")
            record = DetectionRecord(
                video_source=source,
                frame_number=frame_id,
                class_name=detection.get("class_name", "unknown"),
                confidence=float(detection.get("confidence", 0.0)),
                bbox_x=float(bbox[0]),
                bbox_y=float(bbox[1]),
                bbox_width=float(max(0, bbox[2] - bbox[0])),
                bbox_height=float(max(0, bbox[3] - bbox[1])),
                is_alert=False,
                alert_reason=None,
                extra_data={
                    "center": detection.get("center"),
                    "track_id": track_id,
                    "speed": detection.get("speed"),
                    "velocity": detection.get("velocity"),
                    "trail": detection.get("trail"),
                    "is_new_track": detection.get("is_new_track"),
                },
            )
            session.add(record)
            if track_id is not None:
                records_by_track[int(track_id)] = record
        session.flush()

        for anomaly in result.get("anomalies", []):
            track_id = anomaly.get("track_id")
            linked_record = None
            if track_id is not None:
                try:
                    linked_record = records_by_track.get(int(track_id))
                except (TypeError, ValueError):
                    linked_record = None
                if linked_record:
                    linked_record.is_alert = True
                    linked_record.alert_reason = anomaly.get("type")

            event = DetectionEvent(
                event_type=anomaly.get("type", "info"),
                title="Anomaly detected",
                description=anomaly.get("description"),
                detection_record_id=linked_record.id if linked_record else None,
                video_source=source,
                event_data=anomaly,
                is_resolved=False,
            )
            session.add(event)
        session.commit()
    except Exception as exc:
        session.rollback()
        logger.debug("Persistence skipped because of error: %s", exc)
    finally:
        session.close()


def _log_persistence_error(task: asyncio.Task) -> None:
    """Log background persistence failures without disrupting streaming."""

    try:
        task.result()
    except Exception as exc:
        logger.debug("Persistence task error: %s", exc)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
