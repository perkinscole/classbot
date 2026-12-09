"""Vision tests. All images are synthetic (drawn or blank). No photos of people."""

import asyncio
import math
import random
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from classbot.bus import Bus
from classbot.config import load_config
from classbot.events import PersonLost, PersonSeen
from classbot.face import Face
from classbot.vision import Vision, open_camera
from classbot.vision.csi import gstreamer_pipeline
from classbot.vision.detect import FaceTracker, YuNetDetector, estimate_distance_m, iou
from classbot.vision.interface import CameraError, Detection

FULL = load_config("sim", Path(__file__).resolve().parents[1] / "config", {})
CONFIG = replace(FULL.vision, retry_s=0.01)
BLANK = np.zeros((CONFIG.height, CONFIG.width, 3), np.uint8)


def box(x, y=0.4, w=0.2, h=0.2):
    return Detection(x, y, w, h)


# --- distance (V3) ---


def test_distance_follows_camera_geometry():
    # A face as wide as the whole view is face_width / (2 tan(fov / 2)) away.
    full_view = CONFIG.face_width_m / (2 * math.tan(math.radians(CONFIG.horizontal_fov_deg) / 2))
    assert estimate_distance_m(1.0, CONFIG) == pytest.approx(full_view)
    assert estimate_distance_m(0.5, CONFIG) == pytest.approx(2 * full_view)
    assert estimate_distance_m(0.1, CONFIG) == pytest.approx(1.24, abs=0.01)  # about arm's length
    assert estimate_distance_m(0.0, CONFIG) == math.inf


# --- tracking (V2) ---


def test_iou():
    assert iou(box(0.1), box(0.1)) == pytest.approx(1.0)
    assert iou(box(0.1), box(0.5)) == 0.0
    assert iou(box(0.1), box(0.2)) == pytest.approx(1 / 3)


def test_a_moving_face_keeps_its_id_and_a_new_face_gets_a_new_one():
    tracker = FaceTracker(CONFIG)
    seen, lost = tracker.update([box(0.10)], now=0.0)
    assert [t.id for t in seen] == [1] and lost == []
    seen, _ = tracker.update([box(0.15)], now=0.1)
    assert [t.id for t in seen] == [1]
    seen, _ = tracker.update([box(0.70), box(0.20)], now=0.2)
    assert {t.id: t.box.x for t in seen} == {1: 0.20, 2: 0.70}


def test_two_faces_keep_their_ids_when_the_detector_lists_them_in_another_order():
    tracker = FaceTracker(CONFIG)
    tracker.update([box(0.1), box(0.6)], now=0.0)
    seen, _ = tracker.update([box(0.62), box(0.12)], now=0.1)
    assert {t.id: t.box.x for t in seen} == {1: 0.12, 2: 0.62}


def test_a_face_is_lost_only_after_the_timeout_and_survives_a_missed_frame():
    tracker = FaceTracker(CONFIG)
    tracker.update([box(0.1)], now=0.0)
    seen, lost = tracker.update([], now=CONFIG.lost_after_s * 0.5)
    assert seen == [] and lost == []
    seen, lost = tracker.update([box(0.1)], now=CONFIG.lost_after_s * 0.6)
    assert [t.id for t in seen] == [1]
    seen, lost = tracker.update([], now=CONFIG.lost_after_s * 1.7)
    assert seen == [] and lost == [1]
    seen, _ = tracker.update([box(0.1)], now=CONFIG.lost_after_s * 1.8)
    assert [t.id for t in seen] == [2]  # ids are never reused


def test_clear_forgets_everyone():
    tracker = FaceTracker(CONFIG)
    tracker.update([box(0.1), box(0.6)], now=0.0)
    assert tracker.clear() == [1, 2]
    assert tracker.clear() == []


# --- the module ---


class FakeCamera:
    """Hands out blank frames. `script` says how many frames before the camera fails."""

    def __init__(self, frames=None):
        self.remaining = frames
        self.closed = False

    def read(self):
        if self.remaining is not None:
            if self.remaining == 0:
                return None
            self.remaining -= 1
        return BLANK

    def close(self):
        self.closed = True


class ScriptedDetector:
    """Returns the next scripted list of faces for each frame, then repeats the last one."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls = 0

    def detect(self, frame):
        self.calls += 1
        return self.script.pop(0) if len(self.script) > 1 else self.script[0]


def run_vision(camera_factory, detector, until, config=CONFIG):
    """Run the module until `until(events)` is true, then return the events published."""

    async def main():
        bus = Bus()
        events = []

        async def record(event):
            events.append(event)

        bus.subscribe(PersonSeen, record)
        bus.subscribe(PersonLost, record)
        vision = Vision(bus, config, FULL.root, camera_factory, detector)
        task = asyncio.create_task(vision.run())
        try:
            async with asyncio.timeout(5) if hasattr(asyncio, "timeout") else _NoTimeout():
                while not until(events):
                    await asyncio.sleep(0.005)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await asyncio.to_thread(vision.close)
            await bus.stop()
        return events

    return asyncio.run(main())


class _NoTimeout:  # Python 3.10 has no asyncio.timeout
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def test_publishes_person_seen_with_position_distance_and_no_name():
    events = run_vision(FakeCamera, ScriptedDetector([box(0.3, 0.4, 0.1, 0.15)]), until=bool)
    seen = events[0]
    assert isinstance(seen, PersonSeen)
    assert seen.track_id == 1
    assert seen.bbox == (0.3, 0.4, 0.1, 0.15)
    assert seen.distance_m == pytest.approx(estimate_distance_m(0.1, CONFIG))
    assert seen.name is None  # nobody is identified (V4, P6)


def test_publishes_person_lost_when_the_face_goes_away():
    config = replace(CONFIG, lost_after_s=0.02)
    events = run_vision(
        FakeCamera,
        ScriptedDetector([box(0.3)], [box(0.3)], []),
        until=lambda events: any(isinstance(e, PersonLost) for e in events),
        config=config,
    )
    assert events[-1] == PersonLost(1)
    assert all(isinstance(e, PersonSeen) for e in events[:-1])


def test_missing_camera_is_retried_and_does_not_stop_the_app():
    attempts = []

    def factory():
        attempts.append(1)
        if len(attempts) < 3:
            raise CameraError("no camera")
        return FakeCamera()

    events = run_vision(factory, ScriptedDetector([box(0.3)]), until=bool)
    assert len(attempts) == 3
    assert isinstance(events[0], PersonSeen)


def test_camera_failure_reports_everyone_lost_and_closes_the_camera():
    cameras = []

    def factory():
        cameras.append(FakeCamera(frames=2 if not cameras else None))
        return cameras[-1]

    events = run_vision(
        factory,
        ScriptedDetector([box(0.3)]),
        until=lambda events: (
            any(isinstance(e, PersonLost) for e in events) and isinstance(events[-1], PersonSeen)
        ),
    )
    lost_at = next(i for i, e in enumerate(events) if isinstance(e, PersonLost))
    assert events[lost_at] == PersonLost(1)
    assert cameras[0].closed
    assert events[-1].track_id == 2  # seen again once the camera is back


def test_close_releases_the_camera():
    camera = FakeCamera()
    detector = ScriptedDetector([])
    run_vision(lambda: camera, detector, until=lambda events: detector.calls > 0)
    assert camera.closed


# --- real detector and cameras ---


def test_yunet_loads_from_the_repo_and_finds_no_face_in_a_blank_or_noise_frame():
    detector = YuNetDetector(CONFIG, FULL.root)
    assert detector.detect(BLANK) == []
    noise = np.random.default_rng(1).integers(0, 255, (240, 320, 3), dtype=np.uint8)
    assert detector.detect(noise) == []  # a different frame size is handled


def test_yunet_missing_model_is_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="face detector model"):
        YuNetDetector(CONFIG, tmp_path)


def test_image_folder_camera_plays_synthetic_images_in_a_loop(tmp_path):
    import cv2

    for index, shade in enumerate((10, 200)):
        cv2.imwrite(str(tmp_path / f"{index}.png"), np.full((48, 64, 3), shade, np.uint8))
    config = replace(CONFIG, driver="images", images_dir=str(tmp_path), fps=200)
    camera = open_camera(config, FULL.root)
    shades = [int(camera.read()[0, 0, 0]) for _ in range(3)]
    camera.close()
    assert shades == [10, 200, 10]


def test_image_folder_camera_needs_a_folder_with_images(tmp_path):
    with pytest.raises(CameraError):
        open_camera(replace(CONFIG, driver="images", images_dir=""), FULL.root)
    with pytest.raises(CameraError):
        open_camera(replace(CONFIG, driver="images", images_dir=str(tmp_path)), FULL.root)


def test_csi_pipeline_uses_the_configured_size_and_rate():
    pipeline = gstreamer_pipeline(replace(CONFIG, csi_sensor_id=1, width=1280, height=720, fps=30))
    assert "sensor-id=1" in pipeline
    assert "width=1280, height=720" in pipeline
    assert "framerate=30/1" in pipeline


# --- eyes follow a person (F5) ---


class NullDisplay:
    def poll(self):
        return []

    def draw(self, params, status):
        pass

    def close(self):
        pass


def gaze_after(*events):
    async def main():
        bus = Bus()
        face = Face(bus, FULL.face, NullDisplay(), random.Random(1))
        face.animator.set_expression("listening")  # no idle glances to confuse the reading
        for event in events:
            bus.publish(event)
        await bus.drain()
        for _ in range(2 * FULL.face.fps):
            face.step(1 / FULL.face.fps)
        await bus.stop()
        frame = face.animator.frame()
        return frame.gaze_x, frame.gaze_y

    return asyncio.run(main())


def person(track_id, x, y, distance_m):
    return PersonSeen(track_id, (x - 0.05, y - 0.05, 0.1, 0.1), distance_m)


def test_eyes_turn_toward_a_person_mirrored_left_to_right():
    gaze_x, gaze_y = gaze_after(person(1, x=0.2, y=0.3, distance_m=1.0))
    assert gaze_x > 0.3  # left of the camera frame is right on the screen
    assert gaze_y < -0.3  # above centre
    gaze_x, _ = gaze_after(person(1, x=0.8, y=0.5, distance_m=1.0))
    assert gaze_x < -0.3


def test_eyes_follow_the_nearest_person():
    gaze_x, _ = gaze_after(
        person(1, x=0.2, y=0.5, distance_m=2.0), person(2, x=0.8, y=0.5, distance_m=0.8)
    )
    assert gaze_x < -0.3


def test_eyes_return_to_centre_when_the_person_leaves():
    gaze_x, gaze_y = gaze_after(person(1, x=0.2, y=0.3, distance_m=1.0), PersonLost(1))
    assert abs(gaze_x) < 0.01 and abs(gaze_y) < 0.01
