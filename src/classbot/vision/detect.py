"""Face detection, tracking between frames, and a rough distance estimate. SPEC V2, V3.

Detection only finds where faces are. It does not work out who anyone is.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from classbot.config import VisionConfig
from classbot.vision.interface import Detection, Frame


class YuNetDetector:
    """OpenCV's YuNet face detector. Runs on the CPU from a small model file in the repo."""

    def __init__(self, config: VisionConfig, root: Path) -> None:
        import cv2

        model = root / config.detector_model
        if not model.is_file():
            raise FileNotFoundError(f"face detector model not found: {model}")
        self._size = (config.width, config.height)
        self._detector = cv2.FaceDetectorYN.create(
            str(model), "", self._size, config.score_threshold, config.nms_threshold
        )

    def detect(self, frame: Frame) -> list[Detection]:
        height, width = frame.shape[:2]
        if (width, height) != self._size:
            self._size = (width, height)
            self._detector.setInputSize(self._size)
        _, faces = self._detector.detect(frame)
        if faces is None:
            return []
        detections = []
        for face in faces:
            x, y, w, h = (float(v) for v in face[:4])
            detections.append(
                Detection(x / width, y / height, w / width, h / height, float(face[-1]))
            )
        return detections


def estimate_distance_m(face_width_fraction: float, config: VisionConfig) -> float:
    """Rough distance to a face from how much of the frame's width it fills.

    Assumes a typical face width, so it is only good for "close enough to talk to".
    """
    if face_width_fraction <= 0:
        return math.inf
    view_width_at_1m = 2.0 * math.tan(math.radians(config.horizontal_fov_deg) / 2.0)
    return config.face_width_m / (face_width_fraction * view_width_at_1m)


def iou(a: Detection, b: Detection) -> float:
    """Overlap of two boxes: 0 when apart, 1 when identical."""
    overlap_w = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    overlap_h = min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    if overlap_w <= 0 or overlap_h <= 0:
        return 0.0
    overlap = overlap_w * overlap_h
    return overlap / (a.w * a.h + b.w * b.h - overlap)


@dataclass
class Track:
    id: int
    box: Detection
    last_seen: float


class FaceTracker:
    """Gives each face a number that stays the same from frame to frame."""

    def __init__(self, config: VisionConfig) -> None:
        self._min_iou = config.track_min_iou
        self._lost_after_s = config.lost_after_s
        self._tracks: dict[int, Track] = {}
        self._next_id = 1

    def update(self, detections: list[Detection], now: float) -> tuple[list[Track], list[int]]:
        """Match this frame's faces to known ones.

        Returns the faces seen in this frame, and the ids of faces that have now gone.
        """
        pairs = sorted(
            (
                (iou(track.box, detection), track.id, index)
                for track in self._tracks.values()
                for index, detection in enumerate(detections)
            ),
            reverse=True,
        )
        seen: dict[int, Track] = {}
        used: set[int] = set()
        for overlap, track_id, index in pairs:
            if overlap < self._min_iou:
                break
            if track_id in seen or index in used:
                continue
            track = self._tracks[track_id]
            track.box, track.last_seen = detections[index], now
            seen[track_id] = track
            used.add(index)
        for index, detection in enumerate(detections):
            if index not in used:
                track = Track(self._next_id, detection, now)
                self._next_id += 1
                self._tracks[track.id] = seen[track.id] = track

        lost = [t.id for t in self._tracks.values() if now - t.last_seen > self._lost_after_s]
        for track_id in lost:
            del self._tracks[track_id]
        return sorted(seen.values(), key=lambda t: t.id), lost

    def clear(self) -> list[int]:
        """Forget every face. Returns their ids."""
        lost = sorted(self._tracks)
        self._tracks.clear()
        return lost
