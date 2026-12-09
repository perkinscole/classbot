"""Robot-profile camera: the Pi Camera v2 on the Jetson's CSI connector, through GStreamer.

Not yet run on the robot. It needs an OpenCV built with GStreamer (the one JetPack installs,
not the pip package), and the IMX219 enabled with the `jetson-io` tool. SPEC section 3.
"""

from __future__ import annotations

from classbot.config import VisionConfig
from classbot.vision.interface import CameraError, Frame


def gstreamer_pipeline(config: VisionConfig) -> str:
    # TODO: measure on robot. Confirm this pipeline, the sensor mode and the image orientation.
    return (
        f"nvarguscamerasrc sensor-id={config.csi_sensor_id} ! "
        f"video/x-raw(memory:NVMM), framerate={config.fps}/1 ! "
        f"nvvidconv ! video/x-raw, width={config.width}, height={config.height}, format=BGRx ! "
        "videoconvert ! video/x-raw, format=BGR ! "
        "appsink drop=true max-buffers=1"
    )


class CsiCamera:
    def __init__(self, config: VisionConfig) -> None:
        import cv2

        self._capture = cv2.VideoCapture(gstreamer_pipeline(config), cv2.CAP_GSTREAMER)
        if not self._capture.isOpened():
            self._capture.release()
            raise CameraError(f"could not open CSI camera {config.csi_sensor_id}")

    def read(self) -> Frame | None:
        ok, frame = self._capture.read()
        return frame if ok else None

    def close(self) -> None:
        self._capture.release()
