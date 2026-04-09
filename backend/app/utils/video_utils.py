"""Video streaming and recording utilities built on top of OpenCV.

中文：基于 OpenCV 的视频读取、写入与帧率控制工具集。
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from queue import Empty, Queue
from typing import Optional, Tuple, Union

import cv2
import numpy as np

from .config import get_config
from .logger import get_logger

logger = get_logger(__name__)


class VideoReader:
    """Abstraction over ``cv2.VideoCapture`` with buffered background reading.

    中文：封装 ``cv2.VideoCapture``，在后台线程中缓存视频帧，支持文件、流和摄像头。
    """

    def __init__(
        self,
        source: Union[str, int],
        fps: Optional[int] = None,
        *,
        loop: Optional[bool] = None,
    ) -> None:
        """
        Initialise the reader with an arbitrary source.

        中文：使用任意视频源初始化读取器。

        Args:
            source: 视频源，可以是文件路径、RTSP/HTTP 地址或摄像头索引。
            fps: 目标帧率；为 ``None`` 时保持原始帧率。
        """

        self.source = source
        self.fps = fps
        self.cap: Optional[cv2.VideoCapture] = None
        self.is_running = False
        self.frame_queue: "Queue[np.ndarray]" = Queue(maxsize=10)
        self.thread: Optional[threading.Thread] = None
        self.config = get_config()
        self.loop_count: int = 0

        self.width: int = 0
        self.height: int = 0
        self.original_fps: float = 0.0
        self.frame_count: int = 0
        self.loop = loop if loop is not None else self.config.LOOP_VIDEO_SOURCE

        if isinstance(self.source, str) and not self._is_stream(self.source) and not self._is_camera(self.source):
            resolved = self._resolve_source_path(self.source)
            if resolved != self.source:
                logger.info("Resolved video source %s -> %s", self.source, resolved)
            self.source = resolved

    @staticmethod
    def _is_stream(source: Union[str, int]) -> bool:
        """Check whether the source points to a network stream.

        中文：判断视频源是否为网络流（RTSP/RTMP/HTTP）。
        """

        return isinstance(source, str) and source.startswith(("rtsp://", "rtmp://", "http://", "https://"))

    @staticmethod
    def _is_camera(source: Union[str, int]) -> bool:
        """Return ``True`` when the source should be interpreted as a camera index.

        中文：判断视频源是否为摄像头索引。
        """

        return isinstance(source, int) or (isinstance(source, str) and source.isdigit())

    def open(self) -> bool:
        """Open the underlying video capture and gather metadata.

        中文：打开视频源并记录基本元数据。
        """

        try:
            if self._is_stream(self.source):
                self.cap = cv2.VideoCapture(self.source)
                self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                logger.info("打开网络视频流: %s", self.source)
            elif self._is_camera(self.source):
                camera_id = int(self.source) if isinstance(self.source, str) else self.source
                self.cap = cv2.VideoCapture(camera_id)
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
                logger.info("打开摄像头: %s", camera_id)
            else:
                path = Path(self.source)
                if not path.exists():
                    raise FileNotFoundError(f"视频文件不存在: {self.source}")
                self.cap = cv2.VideoCapture(str(path))
                logger.info("打开视频文件: %s", path)

            if not self.cap or not self.cap.isOpened():
                raise RuntimeError("无法打开视频源")

            self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            self.original_fps = float(self.cap.get(cv2.CAP_PROP_FPS) or 0.0)
            self.frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

            logger.info(
                "视频信息: %sx%s, FPS: %s, 帧数: %s",
                self.width,
                self.height,
                self.original_fps,
                self.frame_count,
            )
            return True
        except Exception as exc:
            logger.error("打开视频源失败: %s", exc)
            self.cap = None
            return False

    def start_reading(self) -> None:
        """Begin reading frames on a background daemon thread.

        中文：在后台线程中异步读取视频帧。
        """

        if not self.cap or not self.cap.isOpened():
            raise RuntimeError("视频源未打开")

        if self.is_running:
            return

        self.is_running = True
        self.thread = threading.Thread(target=self._read_frames, name="VideoReaderThread", daemon=True)
        self.thread.start()
        logger.info("开始异步读取视频帧")

    def _read_frames(self) -> None:
        """Continuously pull frames, respecting the configured target FPS.

        中文：按照目标帧率持续读取并缓存视频帧。
        """

        frame_interval = 1.0 / self.fps if self.fps else 0.0
        last_time = time.time()

        while self.is_running and self.cap and self.cap.isOpened():
            success, frame = self.cap.read()
            if not success:
                if self._should_restart_stream():
                    logger.info("视频读取完毕，重新开始: %s", self.source)
                    if not self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0):
                        logger.warning("无法重置视频位置，结束读取线程")
                        break
                    self.loop_count += 1
                    self._clear_queue()
                    last_time = time.time()
                    continue

                logger.warning("无法读取视频帧，结束读取线程")
                break

            if self.fps:
                now = time.time()
                elapsed = now - last_time
                if elapsed < frame_interval:
                    time.sleep(frame_interval - elapsed)
                last_time = time.time()

            max_width, max_height = self.config.get_max_frame_size()
            if frame.shape[1] > max_width or frame.shape[0] > max_height:
                scale = min(max_width / frame.shape[1], max_height / frame.shape[0])
                new_size = (int(frame.shape[1] * scale), int(frame.shape[0] * scale))
                frame = cv2.resize(frame, new_size)

            try:
                self.frame_queue.put_nowait(frame)
            except Exception:
                try:
                    _ = self.frame_queue.get_nowait()
                    self.frame_queue.put_nowait(frame)
                except Empty:
                    logger.debug("帧队列写入失败：队列已满")

        self.is_running = False

    def _should_restart_stream(self) -> bool:
        """Decide whether to loop the video source when EOF is reached."""

        return (
            self.loop
            and not self._is_stream(self.source)
            and not self._is_camera(self.source)
            and self.cap is not None
        )

    def _clear_queue(self) -> None:
        """Drain queued frames so the restarted stream does not mix epochs."""

        try:
            while True:
                self.frame_queue.get_nowait()
        except Empty:
            pass

    def _resolve_source_path(self, source: str) -> str:
        """Resolve relative/invalid paths against common project/data roots."""

        normalized = str(source).replace("\\", "/")
        project_root = Path(__file__).resolve().parents[3]
        backend_root = Path(__file__).resolve().parents[2]
        repo_data_dir = project_root / "data"

        base_dirs = [
            Path.cwd(),
            backend_root,
            project_root,
            repo_data_dir,
            Path(self.config.DATA_DIR),
            Path(self.config.VIDEOS_DIR),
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
        if "/app/data/" in normalized:
            _add_variant(normalized.split("/app/data/", 1)[1])
        if "/data/" in normalized:
            _add_variant(normalized.split("/data/", 1)[1])
            idx = normalized.index("/data/")
            _add_variant(normalized[idx + 1 :])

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
                    logger.info("Resolved video source %s -> %s", source, found)
                    return found

        logger.warning("Unable to resolve video source %s; using path as-is", source)
        return source

    def read_frame(self, timeout: float = 1.0) -> Optional[np.ndarray]:
        """Retrieve a frame from the internal queue.

        中文：从内部队列中获取一帧图像。
        """

        try:
            return self.frame_queue.get(timeout=timeout)
        except Empty:
            return None

    def stop(self) -> None:
        """Stop the reading loop and release resources.

        中文：停止读取线程并释放资源。
        """

        self.is_running = False
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        if self.cap and self.cap.isOpened():
            self.cap.release()
        self.cap = None
        logger.info("已停止视频读取器")

    def __enter__(self) -> "VideoReader":
        """Context manager entry hook.

        中文：上下文协议入口，返回自身实例。
        """

        if self.open():
            return self
        raise RuntimeError("无法打开视频源")

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit hook.

        中文：上下文协议出口，确保释放资源。
        """

        self.stop()


class VideoWriter:
    """Helper around ``cv2.VideoWriter`` to persist processed frames.

    中文：封装 ``cv2.VideoWriter``，用于写入处理后的视频帧。
    """

    def __init__(self, output_path: str, fps: int = 30, codec: str = "XVID") -> None:
        """
        Prepare a writer for later use.

        中文：初始化视频写入器。

        Args:
            output_path: 输出文件路径。
            fps: 写入帧率。
            codec: 四字符编码器。
        """

        self.output_path = output_path
        self.fps = fps
        self.codec = codec
        self.writer: Optional[cv2.VideoWriter] = None
        self.frame_count = 0

    def open(self, width: int, height: int) -> bool:
        """Open the writer with a frame size.

        中文：根据帧尺寸打开写入器。
        """

        try:
            fourcc = cv2.VideoWriter_fourcc(*self.codec)
            self.writer = cv2.VideoWriter(self.output_path, fourcc, self.fps, (width, height))
            if not self.writer.isOpened():
                raise RuntimeError("无法创建视频写入器")
            logger.info("创建视频写入器: %s, %sx%s, %sfps", self.output_path, width, height, self.fps)
            return True
        except Exception as exc:
            logger.error("创建视频写入器失败: %s", exc)
            self.writer = None
            return False

    def write_frame(self, frame: np.ndarray) -> bool:
        """Write a single frame to the underlying file.

        中文：写入一帧处理后的图像。
        """

        if not self.writer or not self.writer.isOpened():
            return False
        self.writer.write(frame)
        self.frame_count += 1
        return True

    def release(self) -> None:
        """Release the writer and log basic statistics.

        中文：释放写入器并打印写入统计。
        """

        if self.writer:
            self.writer.release()
            logger.info("视频写入完成: %s, 总帧数: %s", self.output_path, self.frame_count)
        self.writer = None

    def __enter__(self) -> "VideoWriter":
        """Allow usage as a context manager.

        中文：支持使用 ``with`` 语句管理资源。
        """

        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Ensure resources are freed when leaving the context.

        中文：退出上下文时自动释放资源。
        """

        self.release()


class FrameRateController:
    """Simple wall-clock frame pacing helper.

    中文：基于时间的帧率控制工具。
    """

    def __init__(self, target_fps: int) -> None:
        """
        Create a controller that enforces ``target_fps``.

        中文：创建帧率控制器以维持指定帧率。
        """

        self.target_fps = target_fps
        self.frame_interval = 1.0 / target_fps
        self.last_frame_time = 0.0

    def should_process_frame(self) -> bool:
        """Return ``True`` when the next frame should be processed.

        中文：判断当前帧是否可以被处理。
        """

        now = time.time()
        if now - self.last_frame_time >= self.frame_interval:
            self.last_frame_time = now
            return True
        return False

    def wait_for_next_frame(self) -> None:
        """Sleep until the next frame can be handled.

        中文：休眠直至到达下一帧的处理时间。
        """

        now = time.time()
        elapsed = now - self.last_frame_time
        if elapsed < self.frame_interval:
            time.sleep(self.frame_interval - elapsed)
        self.last_frame_time = time.time()


def resize_frame(frame: np.ndarray, max_size: Tuple[int, int]) -> np.ndarray:
    """Resize a frame while preserving aspect ratio if it exceeds ``max_size``.

    中文：在保持纵横比的前提下，将帧尺寸限制在 ``max_size`` 内。
    """

    height, width = frame.shape[:2]
    max_width, max_height = max_size

    if width <= max_width and height <= max_height:
        return frame

    scale = min(max_width / width, max_height / height)
    new_dimensions = (int(width * scale), int(height * scale))
    return cv2.resize(frame, new_dimensions)


def draw_detection_box(
    frame: np.ndarray,
    bbox: Tuple[int, int, int, int],
    class_name: str,
    confidence: float,
    color: Tuple[int, int, int] = (0, 255, 0),
) -> np.ndarray:
    """Draw a labelled bounding box on the frame.

    中文：在帧上绘制带标签的检测框。
    """

    x1, y1, x2, y2 = bbox
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

    label = f"{class_name}: {confidence:.2f}"
    label_size, _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)
    cv2.rectangle(frame, (x1, max(0, y1 - label_size[1] - 10)), (x1 + label_size[0], y1), color, -1)
    cv2.putText(
        frame,
        label,
        (x1, max(12, y1 - 5)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (0, 0, 0),
        2,
    )
    return frame


__all__ = [
    "VideoReader",
    "VideoWriter",
    "FrameRateController",
    "resize_frame",
    "draw_detection_box",
]
