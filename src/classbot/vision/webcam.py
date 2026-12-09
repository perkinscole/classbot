"""Simulated-profile cameras: the laptop webcam, or a folder of test images. SPEC 4.2."""

from __future__ import annotations

import time
from pathlib import Path

from classbot.config import VisionConfig
from classbot.vision.interface import CameraError, Frame

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp"}


class WebcamCamera:
    def __init__(self, config: VisionConfig) -> None:
        import cv2

        self._capture = cv2.VideoCapture(config.camera_index)
        if not self._capture.isOpened():
            self._capture.release()
            raise CameraError(f"no webcam at index {config.camera_index}")
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, config.width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, config.height)
        self._capture.set(cv2.CAP_PROP_FPS, config.fps)

    def read(self) -> Frame | None:
        ok, frame = self._capture.read()
        return frame if ok else None

    def close(self) -> None:
        self._capture.release()


class ImageFolderCamera:
    """Plays the images in a folder in name order, over and over, at the configured rate."""

    def __init__(self, config: VisionConfig, root: Path) -> None:
        if not config.images_dir:
            raise CameraError("[vision] images_dir is not set")
        folder = root / config.images_dir
        self._paths = sorted(p for p in folder.glob("*") if p.suffix.lower() in IMAGE_SUFFIXES)
        if not self._paths:
            raise CameraError(f"no images in {folder}")
        self._period = 1.0 / config.fps
        self._next = 0

    def read(self) -> Frame | None:
        import cv2

        time.sleep(self._period)
        frame = cv2.imread(str(self._paths[self._next]))
        self._next = (self._next + 1) % len(self._paths)
        return frame

    def close(self) -> None:
        pass
