"""The vision module: finds and follows faces and tells the rest of the app. SPEC 5.3.

Frames stay in memory and are dropped as soon as they have been searched for faces (V5).
Nothing about a face is logged or stored (P6). Working out who someone is, is a separate
stage that is not part of this module yet and is off by default (V4).
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from pathlib import Path

from classbot.bus import Bus
from classbot.config import VisionConfig
from classbot.events import PersonLost, PersonSeen
from classbot.vision.detect import FaceTracker, YuNetDetector, estimate_distance_m
from classbot.vision.interface import Camera, CameraError, Detection, FaceDetector

__all__ = ["Vision", "open_camera"]

log = logging.getLogger(__name__)


def open_camera(config: VisionConfig, root: Path) -> Camera:
    """Open the camera named by `[vision] driver`."""
    if config.driver == "csi":
        from classbot.vision.csi import CsiCamera

        return CsiCamera(config)
    from classbot.vision.webcam import ImageFolderCamera, WebcamCamera

    if config.driver == "images":
        return ImageFolderCamera(config, root)
    return WebcamCamera(config)


class Vision:
    def __init__(
        self,
        bus: Bus,
        config: VisionConfig,
        root: Path,
        camera_factory: Callable[[], Camera] | None = None,
        detector: FaceDetector | None = None,
    ) -> None:
        self._bus = bus
        self._config = config
        self._open = camera_factory or (lambda: open_camera(config, root))
        self._detector = detector if detector is not None else YuNetDetector(config, root)
        self._tracker = FaceTracker(config)
        self._camera: Camera | None = None
        self._lock = threading.Lock()  # held while a worker thread is using the camera
        self._closed = False

    async def run(self) -> None:
        """Watch for faces until cancelled. A missing camera is retried, not fatal."""
        loop = asyncio.get_running_loop()
        warned = False
        while True:
            detections = await asyncio.to_thread(self._grab_and_detect)
            if detections is None:
                self._forget_everyone()
                if not warned:
                    log.warning(
                        "no working camera (driver %s). Trying again every %g s.",
                        self._config.driver,
                        self._config.retry_s,
                    )
                    warned = True
                await asyncio.sleep(self._config.retry_s)
                continue
            if warned:
                log.info("camera is working")
                warned = False
            seen, lost = self._tracker.update(detections, loop.time())
            for track in seen:
                box = track.box
                self._bus.publish(
                    PersonSeen(
                        track_id=track.id,
                        bbox=(box.x, box.y, box.w, box.h),
                        distance_m=estimate_distance_m(box.w, self._config),
                    )
                )
            for track_id in lost:
                self._bus.publish(PersonLost(track_id))

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._release()

    def _grab_and_detect(self) -> list[Detection] | None:
        """Runs in a worker thread. Returns None when there is no working camera."""
        with self._lock:
            if self._closed:
                return None
            if self._camera is None:
                try:
                    self._camera = self._open()
                except CameraError:
                    return None
            frame = self._camera.read()
            if frame is None:
                self._release()
                return None
            return self._detector.detect(frame)

    def _release(self) -> None:
        if self._camera is not None:
            self._camera.close()
            self._camera = None

    def _forget_everyone(self) -> None:
        for track_id in self._tracker.clear():
            self._bus.publish(PersonLost(track_id))
